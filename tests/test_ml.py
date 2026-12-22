"""
Unit tests for ML module
"""
import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from src.ml.feature_engineering import create_features, create_forecast_features, get_feature_columns
from src.ml.model_evaluation import (
    calculate_mae, calculate_rmse, calculate_wape,
    calculate_mape, calculate_smape, evaluate_model
)
from src.ml.model_persistence import get_model_dir, save_model, load_model, load_model_metadata
from src.ml.data_preparation import get_products_with_sales
from src.ml.inventory_optimization import InventoryOptimizer


class TestFeatureEngineering:
    """Tests for feature engineering"""

    def test_create_features_basic(self):
        """Test basic feature creation"""
        dates = pd.date_range(start='2024-01-01', periods=50, freq='D')
        df = pd.DataFrame({
            'date': dates,
            'quantity_sold': np.random.poisson(5, 50)
        })

        result = create_features(df)

        # Check lag features exist
        assert 'lag_1' in result.columns
        assert 'lag_7' in result.columns
        assert 'lag_30' in result.columns

        # Check rolling features exist
        assert 'rolling_mean_7' in result.columns
        assert 'rolling_std_7' in result.columns

        # Check time features exist
        assert 'day_of_week' in result.columns
        assert 'month' in result.columns
        assert 'is_weekend' in result.columns

        # Check cyclical encoding
        assert 'day_of_week_sin' in result.columns
        assert 'day_of_week_cos' in result.columns

        # Check that NaN rows from lag_1 are dropped
        assert result['lag_1'].notna().all()

    def test_create_forecast_features(self):
        """Test forecast feature creation"""
        dates = pd.date_range(start='2024-01-01', periods=50, freq='D')
        df = pd.DataFrame({
            'date': dates,
            'quantity_sold': np.random.poisson(5, 50),
            'category': 'Electronics',
            'price': 100.0
        })
        df = create_features(df)

        future_df = create_forecast_features(df, forecast_horizon=7)

        assert len(future_df) == 7
        assert 'lag_1' in future_df.columns
        assert 'rolling_mean_7' in future_df.columns
        assert 'day_of_week' in future_df.columns
        assert future_df['category'].iloc[0] == 'Electronics'
        assert future_df['price'].iloc[0] == 100.0

    def test_get_feature_columns(self):
        """Test feature column extraction"""
        dates = pd.date_range(start='2024-01-01', periods=20, freq='D')
        df = pd.DataFrame({
            'date': dates,
            'quantity_sold': np.random.poisson(5, 20),
            'target': np.random.poisson(5, 20),
            'category': 'Electronics'
        })
        df = create_features(df)

        feature_cols = get_feature_columns(df)

        # Should not include excluded columns
        assert 'date' not in feature_cols
        assert 'target' not in feature_cols
        assert 'quantity_sold' not in feature_cols

        # Should only include numeric columns
        for col in feature_cols:
            assert pd.api.types.is_numeric_dtype(df[col])


class TestModelEvaluation:
    """Tests for model evaluation metrics"""

    def test_calculate_mae(self):
        y_true = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        y_pred = np.array([1.5, 2.5, 2.5, 4.5, 5.5])
        mae = calculate_mae(y_true, y_pred)
        assert abs(mae - 0.5) < 0.01

    def test_calculate_rmse(self):
        y_true = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        y_pred = np.array([1.5, 2.5, 2.5, 4.5, 5.5])
        rmse = calculate_rmse(y_true, y_pred)
        expected = np.sqrt(np.mean((y_true - y_pred) ** 2))
        assert abs(rmse - expected) < 0.01

    def test_calculate_wape(self):
        y_true = np.array([10.0, 20.0, 30.0, 40.0, 50.0])
        y_pred = np.array([12.0, 18.0, 33.0, 37.0, 55.0])
        wape = calculate_wape(y_true, y_pred)
        expected = np.sum(np.abs(y_true - y_pred)) / np.sum(np.abs(y_true)) * 100
        assert abs(wape - expected) < 0.01

    def test_calculate_wape_zero_denominator(self):
        """WAPE should handle zero actuals"""
        y_true = np.array([0.0, 0.0, 0.0])
        y_pred = np.array([1.0, 2.0, 3.0])
        wape = calculate_wape(y_true, y_pred)
        assert wape == 0.0

    def test_calculate_mape(self):
        y_true = np.array([10.0, 20.0, 30.0, 40.0, 50.0])
        y_pred = np.array([12.0, 18.0, 33.0, 37.0, 55.0])
        mape = calculate_mape(y_true, y_pred)
        mask = y_true != 0
        expected = np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100
        assert abs(mape - expected) < 0.01

    def test_calculate_smape(self):
        y_true = np.array([10.0, 20.0, 30.0, 40.0, 50.0])
        y_pred = np.array([12.0, 18.0, 33.0, 37.0, 55.0])
        smape = calculate_smape(y_true, y_pred)
        denominator = (np.abs(y_true) + np.abs(y_pred)) / 2
        mask = denominator != 0
        expected = np.mean(np.abs(y_true[mask] - y_pred[mask]) / denominator[mask]) * 100
        assert abs(smape - expected) < 0.01

    def test_evaluate_model(self):
        y_true = np.array([10.0, 20.0, 30.0, 40.0, 50.0])
        y_pred = np.array([12.0, 18.0, 33.0, 37.0, 55.0])
        metrics = evaluate_model(y_true, y_pred)

        assert 'mae' in metrics
        assert 'rmse' in metrics
        assert 'wape' in metrics
        assert 'mape' in metrics
        assert 'smape' in metrics
        assert metrics['n_samples'] == 5


class TestInventoryOptimization:
    """Tests for inventory optimization"""

    def test_calculate_safety_stock(self):
        optimizer = InventoryOptimizer()

        # Normal case
        ss = optimizer.calculate_safety_stock(daily_demand_std=2.0, lead_time_days=7)
        expected = 1.65 * 2.0 * np.sqrt(7)
        assert abs(ss - expected) < 0.01

        # Edge cases
        assert optimizer.calculate_safety_stock(0, 7) == 0
        assert optimizer.calculate_safety_stock(2.0, 0) == 0
        assert optimizer.calculate_safety_stock(-1, 7) == 0

    def test_calculate_reorder_point(self):
        optimizer = InventoryOptimizer()

        rop = optimizer.calculate_reorder_point(avg_daily_demand=5.0, lead_time_days=7, safety_stock=10.0)
        expected = 5.0 * 7 + 10.0
        assert abs(rop - expected) < 0.01

    def test_calculate_days_until_stockout(self):
        optimizer = InventoryOptimizer()

        assert optimizer.calculate_days_until_stockout(100, 10) == 10
        assert optimizer.calculate_days_until_stockout(0, 10) == 0
        assert optimizer.calculate_days_until_stockout(100, 0) is None
        assert optimizer.calculate_days_until_stockout(100, -5) is None

    def test_get_risk_level(self):
        optimizer = InventoryOptimizer()

        assert optimizer.get_risk_level(None) == 'unknown'
        assert optimizer.get_risk_level(0) == 'critical'
        assert optimizer.get_risk_level(5) == 'high'
        assert optimizer.get_risk_level(10) == 'medium'
        assert optimizer.get_risk_level(20) == 'low'
        assert optimizer.get_risk_level(45) == 'none'

    def test_analyze_product_with_mock(self, monkeypatch):
        """Test product analysis with mocked forecaster"""
        optimizer = InventoryOptimizer()

        # Mock the forecaster
        def mock_forecast(product_id, horizon, days_back=365):
            return {
                'success': True,
                'product_id': product_id,
                'model_used': 'test_model',
                'forecast_horizon': horizon,
                'generated_at': datetime.utcnow().isoformat(),
                'predictions': [{'date': '2024-01-01', 'predicted_demand': 5.0}] * horizon,
                'summary': {
                    'total_predicted_demand': 5.0 * horizon,
                    'avg_daily_predicted': 5.0,
                    'avg_daily_historical': 5.0,
                    'historical_period_days': 30
                },
                'historical_actuals': [{'date': '2023-12-01', 'quantity_sold': 5.0}] * 30,
                'confidence': 'high',
                'fallback_reason': None
            }

        monkeypatch.setattr(optimizer.forecaster, 'forecast_product', mock_forecast)

        result = optimizer.analyze_product(
            product_id=1,
            current_stock=20,
            reorder_level=10,
            lead_time_days=7,
            forecast_horizon=30
        )

        assert result['success'] is True
        assert result['product_id'] == 1
        assert result['calculations']['days_until_stockout'] == 4  # 20/5 = 4
        assert result['calculations']['risk_level'] == 'high'  # 4 days <= 7
        assert result['recommendation']['needs_reorder'] is True


class TestDataPreparation:
    """Tests for data preparation (integration tests requiring database)"""

    def test_get_products_with_sales(self):
        """Test that function returns products (may be empty in test env)"""
        products = get_products_with_sales(min_sales=0)
        assert isinstance(products, list)
        # In test environment, may return empty list


if __name__ == '__main__':
    pytest.main([__file__, '-v'])