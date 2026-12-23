"""
Inventory Optimization Service
Generates intelligent reorder recommendations based on demand forecasts
"""
import os
import math
from datetime import datetime
from typing import Optional
import numpy as np

from .demand_forecasting import DemandForecaster
from .data_preparation import get_products_with_sales

DEFAULT_LEAD_TIME_DAYS = int(os.getenv('DEFAULT_LEAD_TIME_DAYS', '7'))
SAFETY_STOCK_Z_SCORE = float(os.getenv('SAFETY_STOCK_Z_SCORE', '1.65'))  # 95% service level
MODEL_DIR = os.getenv('ML_MODEL_PATH', './models')


class InventoryOptimizer:
    """Service for generating inventory optimization recommendations"""

    def __init__(self, model_dir: str = MODEL_DIR):
        self.forecaster = DemandForecaster(model_dir)
        self.default_lead_time = DEFAULT_LEAD_TIME_DAYS

    def calculate_safety_stock(
        self,
        daily_demand_std: float,
        lead_time_days: int
    ) -> float:
        """
        Calculate safety stock using standard formula:
        Safety Stock = Z * σ_d * sqrt(L)
        Where:
        - Z = service level z-score (1.65 for 95%)
        - σ_d = standard deviation of daily demand
        - L = lead time in days
        """
        if daily_demand_std <= 0 or lead_time_days <= 0:
            return 0.0

        return SAFETY_STOCK_Z_SCORE * daily_demand_std * math.sqrt(lead_time_days)

    def calculate_reorder_point(
        self,
        avg_daily_demand: float,
        lead_time_days: int,
        safety_stock: float
    ) -> float:
        """
        Calculate reorder point:
        Reorder Point = (Average Daily Demand × Lead Time) + Safety Stock
        """
        return (avg_daily_demand * lead_time_days) + safety_stock

    def calculate_reorder_quantity(
        self,
        avg_daily_demand: float,
        lead_time_days: int,
        safety_stock: float,
        current_stock: int,
        forecast_horizon_days: int = 30
    ) -> float:
        """
        Calculate recommended reorder quantity using periodic review (R, S) policy:
        - Review period = forecast_horizon_days (how often we review inventory)
        - Order-up-to level = Demand during (Review Period + Lead Time) + Safety Stock
        - Reorder Quantity = Order-up-to level - Current Stock

        This ensures we order enough to cover demand until the next review + lead time,
        plus safety stock for variability.
        """
        if avg_daily_demand <= 0:
            return 0.0

        # Order-up-to level: demand during (review period + lead time) + safety stock
        order_up_to_level = avg_daily_demand * (forecast_horizon_days + lead_time_days) + safety_stock

        # Reorder quantity = order-up-to level - current stock
        reorder_qty = order_up_to_level - current_stock

        return max(0.0, reorder_qty)

    def calculate_days_until_stockout(
        self,
        current_stock: int,
        avg_daily_demand: float
    ) -> Optional[int]:
        """Calculate estimated days until stockout"""
        if avg_daily_demand <= 0:
            return None
        if current_stock <= 0:
            return 0
        return int(current_stock / avg_daily_demand)

    def get_risk_level(self, days_until_stockout: Optional[int]) -> str:
        """Determine stockout risk level"""
        if days_until_stockout is None:
            return 'unknown'
        if days_until_stockout <= 0:
            return 'critical'
        elif days_until_stockout <= 7:
            return 'high'
        elif days_until_stockout <= 14:
            return 'medium'
        elif days_until_stockout <= 30:
            return 'low'
        else:
            return 'none'

    def analyze_product(
        self,
        product_id: int,
        current_stock: int,
        reorder_level: int,
        lead_time_days: Optional[int] = None,
        forecast_horizon: int = 30
    ) -> dict:
        """
        Analyze a single product and generate recommendations
        """
        # Get demand forecast
        forecast = self.forecaster.forecast_product(product_id, forecast_horizon)

        if not forecast.get('success'):
            return {
                'product_id': product_id,
                'success': False,
                'error': forecast.get('error', 'Forecast failed'),
                'fallback_reason': forecast.get('fallback_reason')
            }

        # Extract forecast metrics
        summary = forecast.get('summary', {})
        avg_daily_demand = summary.get('avg_daily_predicted', 0)

        # Get historical demand variability
        historical = forecast.get('historical_actuals', [])
        if historical:
            historical_demands = [h['quantity_sold'] for h in historical]
            daily_demand_std = float(np.std(historical_demands)) if len(historical_demands) > 1 else 0
        else:
            daily_demand_std = 0

        # Validate and use lead time
        if lead_time_days is not None:
            if not isinstance(lead_time_days, int) or lead_time_days <= 0:
                raise ValueError(f"lead_time_days must be a positive integer, got: {lead_time_days}")
            if lead_time_days > 365:
                raise ValueError(f"lead_time_days cannot exceed 365 days, got: {lead_time_days}")
            lead_time = lead_time_days
            lead_time_source = 'provided'
        else:
            lead_time = self.default_lead_time
            lead_time_source = 'default'

        # Calculate safety stock
        safety_stock = self.calculate_safety_stock(daily_demand_std, lead_time)

        # Calculate reorder point
        reorder_point = self.calculate_reorder_point(avg_daily_demand, lead_time, safety_stock)

        # Calculate days until stockout
        days_until_stockout = self.calculate_days_until_stockout(current_stock, avg_daily_demand)

        # Determine risk level
        risk_level = self.get_risk_level(days_until_stockout)

        # Calculate recommended reorder quantity
        reorder_qty = self.calculate_reorder_quantity(
            avg_daily_demand, lead_time, safety_stock, current_stock, forecast_horizon
        )

        # Determine if reorder is needed
        needs_reorder = current_stock <= reorder_level or (days_until_stockout is not None and days_until_stockout <= lead_time)

        # Build recommendation
        recommendation = {
            'product_id': product_id,
            'success': True,
            'current_stock': current_stock,
            'reorder_level': reorder_level,
            'lead_time_days': lead_time,
            'forecast_horizon_days': forecast_horizon,
            'demand_forecast': {
                'avg_daily_demand': round(avg_daily_demand, 2),
                'daily_demand_std': round(daily_demand_std, 2),
                'total_predicted_30d': round(summary.get('total_predicted_demand', 0), 2),
                'model_used': forecast.get('model_used'),
                'confidence': forecast.get('confidence')
            },
            'calculations': {
                'safety_stock': round(safety_stock, 2),
                'reorder_point': round(reorder_point, 2),
                'days_until_stockout': days_until_stockout,
                'risk_level': risk_level
            },
            'recommendation': {
                'needs_reorder': needs_reorder,
                'recommended_reorder_quantity': round(reorder_qty, 2),
                'suggested_order_date': datetime.utcnow().strftime('%Y-%m-%d') if needs_reorder else None,
                'reasoning': self._generate_reasoning(
                    current_stock, reorder_level, days_until_stockout,
                    risk_level, avg_daily_demand, lead_time, safety_stock
                )
            },
            'assumptions': {
                'lead_time_days': lead_time,
                'lead_time_source': lead_time_source,
                'safety_stock_z_score': SAFETY_STOCK_Z_SCORE,
                'service_level': '95%' if SAFETY_STOCK_Z_SCORE == 1.65 else f'{int(SAFETY_STOCK_Z_SCORE * 100)}%'
            }
        }

        return recommendation

    def analyze_all_products(self, forecast_horizon: int = 30) -> dict:
        """
        Analyze all products and generate recommendations
        """
        products = get_products_with_sales(min_sales=0)
        results = {}

        for product in products:
            product_id = product['product_id']
            current_stock = product.get('current_stock', 0) or 0
            reorder_level = product.get('reorder_level', 10) or 10

            # Try to get lead time from supplier (if available)
            lead_time = product.get('lead_time_days')

            try:
                result = self.analyze_product(
                    product_id=product_id,
                    current_stock=current_stock,
                    reorder_level=reorder_level,
                    lead_time_days=lead_time,
                    forecast_horizon=forecast_horizon
                )
            except ValueError as e:
                # Invalid lead time - mark product as failed
                result = {
                    'product_id': product_id,
                    'success': False,
                    'error': str(e),
                    'current_stock': current_stock,
                    'reorder_level': reorder_level
                }

            result['product_name'] = product['name']
            result['category'] = product.get('category')
            result['price'] = product.get('price')
            results[product_id] = result

        # Summary statistics
        successful = [r for r in results.values() if r.get('success')]
        high_risk = [r for r in successful if r['calculations']['risk_level'] in ['critical', 'high']]
        needs_reorder = [r for r in successful if r['recommendation']['needs_reorder']]

        return {
            'generated_at': datetime.utcnow().isoformat(),
            'forecast_horizon': forecast_horizon,
            'summary': {
                'total_products_analyzed': len(results),
                'products_with_forecasts': len(successful),
                'high_risk_products': len(high_risk),
                'products_needing_reorder': len(needs_reorder),
                'total_reorder_value': sum(
                    float(r['recommendation']['recommended_reorder_quantity']) * float(r.get('price', 0))
                    for r in needs_reorder if r.get('price')
                )
            },
            'products': results
        }

    def _generate_reasoning(
        self,
        current_stock: int,
        reorder_level: int,
        days_until_stockout: Optional[int],
        risk_level: str,
        avg_daily_demand: float,
        lead_time: int,
        safety_stock: float
    ) -> str:
        """Generate human-readable reasoning for the recommendation"""
        reasons = []

        if current_stock <= 0:
            reasons.append("Product is currently out of stock.")
        elif current_stock <= reorder_level:
            reasons.append(f"Current stock ({current_stock}) is at or below reorder level ({reorder_level}).")

        if days_until_stockout is not None:
            if days_until_stockout <= 0:
                reasons.append("Stock is already depleted.")
            elif days_until_stockout <= lead_time:
                reasons.append(f"Stock will run out in ~{days_until_stockout} days, which is less than the {lead_time}-day lead time.")
            elif days_until_stockout <= 14:
                reasons.append(f"Stock will run out in ~{days_until_stockout} days.")

        if avg_daily_demand > 0:
            reasons.append(f"Predicted average daily demand: {avg_daily_demand:.1f} units.")

        if safety_stock > 0:
            reasons.append(f"Safety stock of {safety_stock:.1f} units recommended for 95% service level.")

        if not reasons:
            reasons.append("Stock levels are healthy.")

        return " ".join(reasons)


def get_risk_color(risk_level: str) -> str:
    """Get color for risk level display"""
    colors = {
        'critical': 'red',
        'high': 'orange',
        'medium': 'yellow',
        'low': 'blue',
        'none': 'green',
        'unknown': 'gray'
    }
    return colors.get(risk_level, 'gray')


def get_risk_label(risk_level: str) -> str:
    """Get display label for risk level"""
    labels = {
        'critical': 'CRITICAL - Out of Stock',
        'high': 'HIGH - Stockout within 7 days',
        'medium': 'MEDIUM - Stockout within 14 days',
        'low': 'LOW - Stockout within 30 days',
        'none': 'NONE - Adequate stock',
        'unknown': 'UNKNOWN - Insufficient data'
    }
    return labels.get(risk_level, risk_level)