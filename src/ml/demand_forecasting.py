"""
Demand Forecasting Service
Main service for generating demand forecasts
"""
import os
import warnings
from datetime import datetime, timedelta
from typing import Optional
import numpy as np
import pandas as pd

from .data_preparation import get_product_sales_history, get_products_with_sales
from .feature_engineering import create_features, create_forecast_features, create_recursive_forecast_features, get_feature_columns
from .model_training import train_models_for_product, select_best_model
from .model_evaluation import evaluate_model
from .model_persistence import (
    save_model, load_model, load_model_metadata, get_best_model_for_product
)

warnings.filterwarnings('ignore')

MIN_HISTORY_DAYS = int(os.getenv('ML_MIN_HISTORY_DAYS', '14'))
DEFAULT_FORECAST_HORIZON = 30
MODEL_DIR = os.getenv('ML_MODEL_PATH', './models')


class DemandForecaster:
    """Main demand forecasting service"""

    def __init__(self, model_dir: str = MODEL_DIR):
        self.model_dir = model_dir
        self._model_cache = {}

    def _get_cached_model(self, product_id: int, model_name: str):
        """Get model from cache or load from disk"""
        cache_key = f"{product_id}_{model_name}"
        if cache_key not in self._model_cache:
            model = load_model(product_id, model_name, self.model_dir)
            if model:
                self._model_cache[cache_key] = model
        return self._model_cache.get(cache_key)

    def _prepare_product_data(self, product_id: int, days_back: int = 365) -> Optional[pd.DataFrame]:
        """Get and prepare data for a product"""
        df = get_product_sales_history(product_id, days_back)
        if df.empty or len(df) < MIN_HISTORY_DAYS:
            return None

        # Create features
        df = create_features(df)
        return df

    def train_product_model(self, product_id: int, days_back: int = 365) -> dict:
        """
        Train models for a specific product and save the best one
        """
        df = self._prepare_product_data(product_id, days_back)
        if df is None:
            return {
                'success': False,
                'error': f'Insufficient data for product {product_id}. Need at least {MIN_HISTORY_DAYS} days of history.'
            }

        # Train models
        results = train_models_for_product(df)

        if 'error' in results:
            return {
                'success': False,
                'error': results['error']
            }

        # Select best model
        best_name, best_model = select_best_model(results)

        if best_model is None:
            return {
                'success': False,
                'error': 'No model could be trained successfully'
            }

        # Save best model
        model_path = save_model(
            best_model, product_id, best_name, self.model_dir,
            metadata={
                'train_size': results['train_size'],
                'test_size': results['test_size'],
                'feature_columns': results['feature_columns'],
                'cv_scores': results['models'][best_name]['cv_scores'],
                'test_metrics': results['models'][best_name]['test_metrics']
            }
        )

        # Clear cache for this product
        cache_key = f"{product_id}_{best_name}"
        if cache_key in self._model_cache:
            del self._model_cache[cache_key]

        return {
            'success': True,
            'product_id': product_id,
            'best_model': best_name,
            'model_path': model_path,
            'cv_scores': results['models'][best_name]['cv_scores'],
            'test_metrics': results['models'][best_name]['test_metrics']
        }

    def forecast_product(
        self,
        product_id: int,
        horizon: int = DEFAULT_FORECAST_HORIZON,
        days_back: int = 365,
        use_recursive: bool = True
    ) -> dict:
        """
        Generate demand forecast for a product

        Args:
            product_id: Product to forecast
            horizon: Forecast horizon in days
            days_back: Days of history to use
            use_recursive: If True, use recursive forecasting where predictions
                          feed into future lag/rolling features. If False, use
                          static features (all future days use same historical values).
        """
        # Try to load existing model
        best_model_info = get_best_model_for_product(product_id, self.model_dir)

        if best_model_info is None:
            # No model exists, try to train
            train_result = self.train_product_model(product_id, days_back)
            if not train_result.get('success'):
                return self._fallback_forecast(product_id, horizon, days_back, train_result.get('error'))
            best_model_info = get_best_model_for_product(product_id, self.model_dir)

        if best_model_info is None:
            return self._fallback_forecast(product_id, horizon, days_back, "Model training failed")

        model_name, model = best_model_info

        # Get historical data for feature creation
        df = self._prepare_product_data(product_id, days_back)
        if df is None:
            return self._fallback_forecast(product_id, horizon, days_back, "Insufficient historical data")

        # Get feature columns used during training
        metadata = load_model_metadata(product_id, model_name, self.model_dir)
        feature_cols = metadata.get('feature_columns') if metadata else get_feature_columns(df)

        # Generate predictions using recursive or static approach
        if use_recursive:
            # Recursive forecasting: each prediction feeds into next day's features
            forecast_df = create_recursive_forecast_features(df, horizon, model, feature_cols)
            predictions = forecast_df['predicted_demand'].values
        else:
            # Static approach (original behavior)
            forecast_df = create_forecast_features(df, horizon)
            for col in feature_cols:
                if col not in forecast_df.columns:
                    forecast_df[col] = 0
            X_forecast = forecast_df[feature_cols]
            try:
                predictions = model.predict(X_forecast)
                predictions = np.maximum(predictions, 0)
            except Exception as e:
                return self._fallback_forecast(product_id, horizon, days_back, f"Prediction error: {str(e)}")

        # Get historical actuals for comparison
        historical = df[['date', 'quantity_sold']].tail(30).to_dict('records')

        # Calculate average daily demand
        avg_daily_demand = float(df['quantity_sold'].tail(30).mean())
        total_predicted = float(np.sum(predictions))

        return {
            'success': True,
            'product_id': product_id,
            'model_used': model_name,
            'forecast_horizon': horizon,
            'generated_at': datetime.utcnow().isoformat(),
            'predictions': [
                {
                    'date': forecast_df.iloc[i]['date'].strftime('%Y-%m-%d'),
                    'predicted_demand': float(predictions[i])
                }
                for i in range(len(predictions))
            ],
            'summary': {
                'total_predicted_demand': total_predicted,
                'avg_daily_predicted': float(np.mean(predictions)),
                'min_predicted': float(np.min(predictions)),
                'max_predicted': float(np.max(predictions)),
                'avg_daily_historical': avg_daily_demand,
                'historical_period_days': 30
            },
            'historical_actuals': historical,
            'confidence': self._get_confidence_level(df, model_name),
            'forecast_method': 'recursive' if use_recursive else 'static'
        }

    def forecast_all_products(
        self,
        horizon: int = DEFAULT_FORECAST_HORIZON,
        days_back: int = 365,
        min_history: int = MIN_HISTORY_DAYS
    ) -> dict:
        """
        Generate forecasts for all products with sufficient history
        """
        products = get_products_with_sales(min_sales=0)
        results = {}

        for product in products:
            product_id = product['product_id']
            total_sold = product.get('total_qty_sold', 0) or 0

            if total_sold == 0:
                results[product_id] = {
                    'success': False,
                    'product_id': product_id,
                    'product_name': product['name'],
                    'error': 'No sales history',
                    'confidence': 'none'
                }
                continue

            # Check if enough history
            history_days = 0
            if product.get('first_sale') and product.get('last_sale'):
                history_days = (product['last_sale'] - product['first_sale']).days + 1

            if history_days < min_history:
                results[product_id] = {
                    'success': False,
                    'product_id': product_id,
                    'product_name': product['name'],
                    'error': f'Insufficient history ({history_days} days, need {min_history})',
                    'confidence': 'low',
                    'history_days': history_days
                }
                continue

            forecast = self.forecast_product(product_id, horizon, days_back)
            forecast['product_name'] = product['name']
            results[product_id] = forecast

        return {
            'generated_at': datetime.utcnow().isoformat(),
            'forecast_horizon': horizon,
            'products': results
        }

    def _fallback_forecast(self, product_id: int, horizon: int, days_back: int, reason: str) -> dict:
        """Generate simple fallback forecast when ML fails"""
        # Get recent sales for simple average
        df = get_product_sales_history(product_id, days_back)
        if df.empty:
            avg_demand = 0
        else:
            avg_demand = float(df['quantity_sold'].tail(30).mean())

        predictions = [avg_demand] * horizon

        return {
            'success': True,
            'product_id': product_id,
            'model_used': 'fallback_moving_average',
            'forecast_horizon': horizon,
            'generated_at': datetime.utcnow().isoformat(),
            'predictions': [
                {
                    'date': (datetime.utcnow() + timedelta(days=i+1)).strftime('%Y-%m-%d'),
                    'predicted_demand': float(predictions[i])
                }
                for i in range(horizon)
            ],
            'summary': {
                'total_predicted_demand': float(np.sum(predictions)),
                'avg_daily_predicted': avg_demand,
                'min_predicted': avg_demand,
                'max_predicted': avg_demand,
                'avg_daily_historical': avg_demand,
                'historical_period_days': 30
            },
            'historical_actuals': [],
            'confidence': 'low',
            'fallback_reason': reason
        }

    def _get_confidence_level(self, df: pd.DataFrame, model_name: str) -> str:
        """Determine confidence level based on data quantity and model"""
        n_samples = len(df)
        if n_samples < 30:
            return 'low'
        elif n_samples < 90:
            return 'medium'
        else:
            return 'high'

    def get_model_info(self, product_id: int) -> Optional[dict]:
        """Get information about the trained model for a product"""
        return load_model_metadata(product_id, *get_best_model_for_product(product_id, self.model_dir) or (None, None))

    def retrain_all(self, days_back: int = 365) -> dict:
        """Retrain models for all products"""
        products = get_products_with_sales(min_sales=1)
        results = {}

        for product in products:
            product_id = product['product_id']
            result = self.train_product_model(product_id, days_back)
            results[product_id] = result

        return {
            'retrained_at': datetime.utcnow().isoformat(),
            'results': results
        }