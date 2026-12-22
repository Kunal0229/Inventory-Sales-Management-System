"""
ML API Routes for FastAPI
"""
from fastapi import APIRouter, HTTPException, Query, Depends
from typing import Optional
from pydantic import BaseModel, Field

from .demand_forecasting import DemandForecaster
from .inventory_optimization import InventoryOptimizer
from .model_persistence import list_saved_models
from backend.src.auth import get_current_user

router = APIRouter(prefix="/api/ml", tags=["ML Inventory Intelligence"])

# Initialize services
forecaster = DemandForecaster()
optimizer = InventoryOptimizer()


# === Request/Response Models ===

class ForecastRequest(BaseModel):
    product_id: int = Field(..., description="Product ID to forecast")
    horizon: int = Field(30, ge=1, le=90, description="Forecast horizon in days")
    days_back: int = Field(365, ge=30, le=730, description="Days of history to use")


class ForecastResponse(BaseModel):
    success: bool
    product_id: int
    model_used: Optional[str] = None
    forecast_horizon: int
    generated_at: str
    predictions: list
    summary: dict
    historical_actuals: list
    confidence: str
    fallback_reason: Optional[str] = None


class AllForecastsResponse(BaseModel):
    generated_at: str
    forecast_horizon: int
    products: dict


class InventoryAnalysisRequest(BaseModel):
    product_id: int
    current_stock: int
    reorder_level: int
    lead_time_days: Optional[int] = Field(None, ge=1, le=365, description="Lead time in days (1-365)")
    forecast_horizon: int = Field(30, ge=7, le=90)


class InventoryAnalysisResponse(BaseModel):
    product_id: int
    success: bool
    current_stock: int
    reorder_level: int
    lead_time_days: int
    demand_forecast: dict
    calculations: dict
    recommendation: dict
    assumptions: dict
    product_name: Optional[str] = None
    error: Optional[str] = None


class AllInventoryAnalysisResponse(BaseModel):
    generated_at: str
    forecast_horizon: int
    summary: dict
    products: dict


class ModelMetricsResponse(BaseModel):
    product_id: int
    model_name: str
    cv_scores: dict
    test_metrics: dict
    train_size: int
    test_size: int


class RetrainRequest(BaseModel):
    days_back: int = Field(365, ge=30, le=730)


class RetrainResponse(BaseModel):
    retrained_at: str
    results: dict


# === Helper to get product info ===
def get_product_info(product_id: int) -> dict:
    from src.database import Database
    db = Database()
    result = db.execute(
        "SELECT product_id, name, category, price, quantity, reorder_level FROM products WHERE product_id = %s",
        (product_id,), fetch=True
    )
    return result[0] if result else {}


# === Forecast Endpoints ===

@router.get("/forecast/{product_id}", response_model=ForecastResponse)
async def get_product_forecast(
    product_id: int,
    horizon: int = Query(30, ge=1, le=90),
    days_back: int = Query(365, ge=30, le=730),
    current_user: dict = Depends(get_current_user)
):
    """Get demand forecast for a specific product"""
    result = forecaster.forecast_product(product_id, horizon, days_back)

    if not result.get('success') and 'error' in result:
        raise HTTPException(status_code=404, detail=result['error'])

    return result


@router.get("/forecasts", response_model=AllForecastsResponse)
async def get_all_forecasts(
    horizon: int = Query(30, ge=1, le=90),
    days_back: int = Query(365, ge=30, le=730),
    min_history: int = Query(14, ge=7, le=90),
    current_user: dict = Depends(get_current_user)
):
    """Get demand forecasts for all products with sufficient history"""
    result = forecaster.forecast_all_products(horizon, days_back, min_history)
    return result


# === Inventory Optimization Endpoints ===

@router.post("/inventory-risk", response_model=InventoryAnalysisResponse)
async def analyze_product_inventory(
    request: InventoryAnalysisRequest,
    current_user: dict = Depends(get_current_user)
):
    """Analyze inventory risk and get reorder recommendations for a product"""
    try:
        result = optimizer.analyze_product(
            product_id=request.product_id,
            current_stock=request.current_stock,
            reorder_level=request.reorder_level,
            lead_time_days=request.lead_time_days,
            forecast_horizon=request.forecast_horizon
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Add product name
    product_info = get_product_info(request.product_id)
    if product_info:
        result['product_name'] = product_info.get('name')

    return result


@router.get("/inventory-risk", response_model=AllInventoryAnalysisResponse)
async def analyze_all_inventory(
    forecast_horizon: int = Query(30, ge=7, le=90),
    current_user: dict = Depends(get_current_user)
):
    """Analyze inventory risk for all products"""
    result = optimizer.analyze_all_products(forecast_horizon)
    return result


@router.get("/reorder-recommendations")
async def get_reorder_recommendations(
    forecast_horizon: int = Query(30, ge=7, le=90),
    risk_levels: str = Query("critical,high,medium"),
    current_user: dict = Depends(get_current_user)
):
    """Get prioritized reorder recommendations"""
    risk_filter = [r.strip() for r in risk_levels.split(',')]

    analysis = optimizer.analyze_all_products(forecast_horizon)

    recommendations = []
    for product_id, product in analysis['products'].items():
        if not product.get('success'):
            continue

        risk = product['calculations']['risk_level']
        if risk in risk_filter:
            recommendations.append({
                'product_id': product_id,
                'product_name': product.get('product_name'),
                'category': product.get('category'),
                'current_stock': product['current_stock'],
                'risk_level': risk,
                'days_until_stockout': product['calculations']['days_until_stockout'],
                'recommended_quantity': product['recommendation']['recommended_reorder_quantity'],
                'reasoning': product['recommendation']['reasoning'],
                'avg_daily_demand': product['demand_forecast']['avg_daily_demand'],
                'price': float(product.get('price') or 0),
                'estimated_cost': round(product['recommendation']['recommended_reorder_quantity'] * float(product.get('price') or 0), 2)
            })

    # Sort by risk level priority and days until stockout
    risk_priority = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
    recommendations.sort(key=lambda x: (risk_priority.get(x['risk_level'], 99), x['days_until_stockout'] or 999))

    return {
        'generated_at': analysis['generated_at'],
        'total_recommendations': len(recommendations),
        'recommendations': recommendations
    }


# === Model Management Endpoints ===

@router.get("/models")
async def list_models(current_user: dict = Depends(get_current_user)):
    """List all saved ML models"""
    models = list_saved_models()
    return {'models': models}


@router.get("/model-metrics/{product_id}")
async def get_model_metrics(
    product_id: int,
    current_user: dict = Depends(get_current_user)
):
    """Get model evaluation metrics for a product"""
    from .model_persistence import get_best_model_for_product, load_model_metadata

    best = get_best_model_for_product(product_id)
    if not best:
        raise HTTPException(status_code=404, detail="No trained model found for this product")

    model_name, _ = best
    metadata = load_model_metadata(product_id, model_name)

    if not metadata:
        raise HTTPException(status_code=404, detail="Model metadata not found")

    return {
        'product_id': product_id,
        'model_name': model_name,
        'cv_scores': metadata.get('cv_scores', {}),
        'test_metrics': metadata.get('test_metrics', {}),
        'train_size': metadata.get('train_size', 0),
        'test_size': metadata.get('test_size', 0),
        'saved_at': metadata.get('saved_at')
    }


@router.post("/train", response_model=RetrainResponse)
async def retrain_models(
    request: RetrainRequest,
    current_user: dict = Depends(get_current_user)
):
    """Trigger retraining of all models (admin only)"""
    # Check if user is admin
    if current_user.get('role') != 'Administrator':
        raise HTTPException(status_code=403, detail="Admin access required")

    result = forecaster.retrain_all(request.days_back)
    return result


@router.post("/train/{product_id}")
async def train_product_model(
    product_id: int,
    days_back: int = Query(365, ge=30, le=730),
    current_user: dict = Depends(get_current_user)
):
    """Train model for a specific product"""
    if current_user.get('role') != 'Administrator':
        raise HTTPException(status_code=403, detail="Admin access required")

    result = forecaster.train_product_model(product_id, days_back)
    if not result.get('success'):
        raise HTTPException(status_code=400, detail=result.get('error', 'Training failed'))
    return result


# === Health Check ===

@router.get("/health")
async def ml_health_check():
    """Check ML service health - verifies actual dependency availability"""
    import os
    import importlib.util

    model_dir = os.getenv('ML_MODEL_PATH', './models')
    models_exist = os.path.exists(model_dir) and len(os.listdir(model_dir)) > 0

    # Actually verify dependencies can be imported
    def check_import(module_name: str) -> bool:
        return importlib.util.find_spec(module_name) is not None

    dependencies = {
        'scikit_learn': check_import('sklearn'),
        'xgboost': check_import('xgboost'),
        'pandas': check_import('pandas'),
        'numpy': check_import('numpy'),
        'joblib': check_import('joblib'),
    }

    all_healthy = all(dependencies.values())
    status = 'healthy' if all_healthy else 'degraded'

    return {
        'status': status,
        'model_directory': model_dir,
        'models_available': models_exist,
        'dependencies': dependencies
    }