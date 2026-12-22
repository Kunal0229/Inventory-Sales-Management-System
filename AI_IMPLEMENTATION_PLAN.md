# AI/ML Implementation Plan for Inventory-Sales-Management-System

## Current State Analysis
- **Database**: 5 products, 2 sales, 1 purchase (limited demo data)
- **Backend**: FastAPI with MySQL/TiDB
- **Frontend**: React 19 + TypeScript + Vite + Tailwind CSS
- **Auth**: JWT-based authentication

## Implementation Order

### Phase 1: Backend ML Infrastructure
1. **Add ML dependencies** to requirements.txt
2. **Create ML module structure** in `src/ml/`
   - `data_preparation.py` - Fetch and prepare training data from sales/sale_items
   - `feature_engineering.py` - Create lag features, rolling averages, time features
   - `model_training.py` - Train Random Forest, Gradient Boosting, (optional XGBoost)
   - `model_evaluation.py` - Time-series cross-validation, MAE, RMSE, WAPE
   - `model_persistence.py` - Save/load models with joblib
   - `demand_forecasting.py` - Main forecasting service
   - `inventory_optimization.py` - Stock optimization recommendations
3. **Create API routes** in `src/ml/routes.py` or add to `api.py`

### Phase 2: FastAPI Endpoints
- `GET /api/ml/forecast/{product_id}` - Get demand forecast for a product
- `GET /api/ml/forecasts` - Get all product forecasts with filters
- `GET /api/ml/inventory-risk` - Get stockout risk analysis
- `GET /api/ml/reorder-recommendations` - Get intelligent reorder suggestions
- `GET /api/ml/model-metrics` - Get model evaluation metrics
- `POST /api/ml/train` - Trigger model retraining (admin only)

### Phase 3: Frontend AI Dashboard
1. **Add charting library** (Recharts or Chart.js) to frontend
2. **Create AI Dashboard page** at `frontend/src/pages/AIInventory.tsx`
3. **Add to navigation** in App.tsx
4. **Components**:
   - Forecast charts (actual vs predicted)
   - Product-wise forecast table
   - Stockout risk indicators
   - Reorder recommendation cards
   - Model metrics display
   - Filters for product and forecast period

### Phase 4: Testing & Validation
- Python syntax checks
- Backend tests
- Frontend TypeScript checks
- Production build
- Test insufficient-data scenarios

### Phase 5: Documentation & Deployment
- Update README
- Document new environment variables
- Deployment instructions

## ML Algorithm Design

### Data Preparation
- Join `sales` + `sale_items` + `products` to get daily product-level sales
- Aggregate by product_id and date
- Create time series for each product

### Feature Engineering (per product)
- **Lag features**: sales_{t-1}, sales_{t-7}, sales_{t-14}, sales_{t-30}
- **Rolling averages**: 7-day, 14-day, 30-day
- **Time features**: day_of_week, month, quarter, is_weekend
- **Product features**: category, price, reorder_level (static)

### Models to Evaluate
1. **Random Forest Regressor** - Robust, handles non-linear patterns
2. **Gradient Boosting Regressor** - Often better for tabular data
3. **XGBoost** (optional) - If compatible with deployment environment

### Validation Strategy
- **Time-series split**: Train on earlier dates, validate on later dates
- **Expanding window** or **sliding window** cross-validation
- **Metrics**: MAE, RMSE, WAPE (Weighted Absolute Percentage Error)

### Handling Insufficient Data
- Minimum threshold: 14 days of sales history for training
- Fallback: Simple moving average or exponential smoothing
- Clearly label as "low confidence" or "insufficient data"

### Inventory Optimization
- **Days until stockout**: current_quantity / predicted_daily_demand
- **Recommended reorder quantity**: (predicted_demand * lead_time_days) + safety_stock - current_quantity
- **Safety stock**: z_score * std_demand * sqrt(lead_time)
- **Stockout risk levels**: HIGH (<7 days), MEDIUM (7-14), LOW (14-30), NONE (>30)
- **Default lead time**: 7 days (configurable)

## Database Changes
- **No breaking changes** to existing tables
- **Optional**: Add `lead_time_days` column to `products` or `suppliers` table
- **Optional**: Create `ml_models` table for model metadata
- **Optional**: Create `forecasts` table for caching predictions

## New Environment Variables
- `ML_MODEL_PATH` - Path to save/load models (default: ./models/)
- `ML_RETRAIN_DAYS` - Days between retraining (default: 7)
- `ML_MIN_HISTORY_DAYS` - Minimum history for training (default: 14)
- `DEFAULT_LEAD_TIME_DAYS` - Default supplier lead time (default: 7)
- `SAFETY_STOCK_Z_SCORE` - Z-score for safety stock (default: 1.65 for 95% service level)

## File Structure After Implementation
```
src/
├── ml/
│   ├── __init__.py
│   ├── data_preparation.py
│   ├── feature_engineering.py
│   ├── model_training.py
│   ├── model_evaluation.py
│   ├── model_persistence.py
│   ├── demand_forecasting.py
│   ├── inventory_optimization.py
│   └── routes.py
├── api.py (updated with ML routes)
├── auth.py
├── database.py
├── product.py
├── supplier.py
├── purchase.py
├── sales.py
└── main.py

frontend/src/
├── pages/
│   ├── AIInventory.tsx (NEW)
│   ├── Dashboard.tsx (existing)
│   └── ... other pages
├── services/
│   ├── dashboard.ts (existing)
│   └── ml.ts (NEW - ML API client)
└── ...
```

## Risk Mitigation
- **Graceful degradation**: If ML fails, return cached/fallback predictions
- **Model persistence**: Save trained models to disk, load on startup
- **Caching**: Cache forecasts for 1 hour to avoid repeated computation
- **Async training**: Retrain in background, don't block API
- **Error handling**: Never crash the main API if ML fails