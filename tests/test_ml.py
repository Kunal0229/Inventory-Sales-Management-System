"""
Unit tests for ML module
"""
import pytest
import numpy as np
import pandas as pd
import os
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


class TestRecursiveForecasting:
    """Tests for recursive multi-step forecasting"""

    def test_create_recursive_forecast_features(self):
        """Test that recursive forecasting creates different features for each day"""
        from src.ml.feature_engineering import create_features, create_recursive_forecast_features
        from sklearn.linear_model import LinearRegression

        # Create sample historical data
        dates = pd.date_range(start='2024-01-01', periods=60, freq='D')
        df = pd.DataFrame({
            'date': dates,
            'quantity_sold': np.arange(60) % 10 + 1,  # Pattern: 1,2,3,4,5,6,7,8,9,10,1,2...
            'category': 'Electronics',
            'price': 100.0
        })
        df = create_features(df)

        # Create a simple mock model that returns predictable values
        class MockModel:
            def predict(self, X):
                # Return a value based on lag_1 to verify recursion
                return X['lag_1'].values * 1.1

        mock_model = MockModel()
        feature_cols = get_feature_columns(df)

        # Generate recursive forecast for 5 days
        forecast_df = create_recursive_forecast_features(
            df, forecast_horizon=5, model=mock_model, feature_cols=feature_cols
        )

        assert len(forecast_df) == 5
        assert 'predicted_demand' in forecast_df.columns

        # Verify predictions are different for each day (recursion working)
        preds = forecast_df['predicted_demand'].values
        assert not np.allclose(preds, preds[0]), "Recursive predictions should evolve across days"

        # Verify lag features are updated with previous predictions
        # Day 1's lag_1 should be last historical value
        # Day 2's lag_1 should be Day 1's prediction
        assert forecast_df.iloc[0]['lag_1'] == df['quantity_sold'].iloc[-1]
        assert abs(forecast_df.iloc[1]['lag_1'] - forecast_df.iloc[0]['predicted_demand']) < 0.01

        # Verify rolling features are updated
        assert forecast_df.iloc[1]['rolling_mean_7'] != forecast_df.iloc[0]['rolling_mean_7']

    def test_recursive_vs_static_difference(self):
        """Test that recursive and static forecasting produce different results"""
        from src.ml.feature_engineering import create_features, create_forecast_features, create_recursive_forecast_features, get_feature_columns
        from sklearn.linear_model import LinearRegression

        # Create sample historical data with trend
        dates = pd.date_range(start='2024-01-01', periods=60, freq='D')
        df = pd.DataFrame({
            'date': dates,
            'quantity_sold': np.linspace(10, 50, 60),  # Increasing trend
            'category': 'Electronics',
            'price': 100.0
        })
        df = create_features(df)

        # Simple model that uses lag_1
        class MockModel:
            def predict(self, X):
                return X['lag_1'].values * 1.05

        mock_model = MockModel()
        feature_cols = get_feature_columns(df)

        # Static forecast
        static_df = create_forecast_features(df, forecast_horizon=7)
        for col in feature_cols:
            if col not in static_df.columns:
                static_df[col] = 0
        static_preds = mock_model.predict(static_df[feature_cols])

        # Recursive forecast
        recursive_df = create_recursive_forecast_features(
            df, forecast_horizon=7, model=mock_model, feature_cols=feature_cols
        )
        recursive_preds = recursive_df['predicted_demand'].values

        # They should differ because recursive uses updated lag features
        assert not np.allclose(static_preds, recursive_preds), \
            "Recursive and static forecasts should differ when there's a trend"

    def test_recursive_forecast_horizon_1(self):
        """Test recursive forecast with horizon=1 works correctly"""
        from src.ml.feature_engineering import create_features, create_recursive_forecast_features, get_feature_columns

        dates = pd.date_range(start='2024-01-01', periods=30, freq='D')
        df = pd.DataFrame({
            'date': dates,
            'quantity_sold': np.random.poisson(5, 30),
            'category': 'Electronics',
            'price': 100.0
        })
        df = create_features(df)

        class MockModel:
            def predict(self, X):
                return np.full(len(X), 42.0)

        mock_model = MockModel()
        feature_cols = get_feature_columns(df)

        forecast_df = create_recursive_forecast_features(
            df, forecast_horizon=1, model=mock_model, feature_cols=feature_cols
        )

        assert len(forecast_df) == 1
        assert forecast_df.iloc[0]['predicted_demand'] == 42.0


class TestForecastFallback:
    """Tests for forecast fallback behavior"""

    def test_fallback_forecast_no_history(self):
        """Test fallback when no sales history exists"""
        from src.ml.demand_forecasting import DemandForecaster

        forecaster = DemandForecaster(model_dir='./test_models_nonexistent')
        # Product with no history should use fallback
        result = forecaster.forecast_product(product_id=99999, horizon=7, days_back=365)

        assert result['success'] is True
        assert result['model_used'] == 'fallback_moving_average'
        assert result['fallback_reason'] is not None
        assert len(result['predictions']) == 7
        # All predictions should be the same (average of empty = 0)
        assert all(p['predicted_demand'] == 0 for p in result['predictions'])

    def test_fallback_forecast_with_some_history(self):
        """Test fallback uses recent average when history exists but model fails"""
        from src.ml.demand_forecasting import DemandForecaster
        from unittest.mock import patch, MagicMock

        forecaster = DemandForecaster(model_dir='./test_models_nonexistent')

        # Mock get_product_sales_history to return some data
        with patch('src.ml.demand_forecasting.get_product_sales_history') as mock_get_history:
            mock_get_history.return_value = pd.DataFrame({
                'date': pd.date_range(start='2024-01-01', periods=20, freq='D'),
                'quantity_sold': [10.0] * 20
            })

            # Mock get_best_model_for_product to return None (no model)
            with patch('src.ml.demand_forecasting.get_best_model_for_product') as mock_get_model:
                mock_get_model.return_value = None

                # Mock train_product_model to fail
                with patch.object(forecaster, 'train_product_model') as mock_train:
                    mock_train.return_value = {'success': False, 'error': 'Training failed'}

                    result = forecaster.forecast_product(product_id=1, horizon=7, days_back=365)

                    assert result['success'] is True
                    assert result['model_used'] == 'fallback_moving_average'
                    assert result['fallback_reason'] is not None
                    # Should use average of 10.0
                    assert all(abs(p['predicted_demand'] - 10.0) < 0.01 for p in result['predictions'])


class TestModelPersistence:
    """Tests for model persistence"""

    def test_save_and_load_model(self, tmp_path):
        """Test saving and loading a model"""
        from src.ml.model_persistence import save_model, load_model, load_model_metadata
        from sklearn.linear_model import LinearRegression

        model = LinearRegression()
        model.coef_ = np.array([1.0, 2.0])
        model.intercept_ = 0.5

        model_path = save_model(
            model, product_id=1, model_name='test_model',
            model_dir=str(tmp_path),
            metadata={'test_key': 'test_value', 'cv_scores': {'mae_mean': 0.5}}
        )

        assert os.path.exists(model_path)
        assert os.path.exists(model_path.replace('.joblib', '_metadata.json'))

        # Load model
        loaded_model = load_model(1, 'test_model', str(tmp_path))
        assert loaded_model is not None
        assert np.allclose(loaded_model.coef_, model.coef_)
        assert loaded_model.intercept_ == model.intercept_

        # Load metadata
        metadata = load_model_metadata(1, 'test_model', str(tmp_path))
        assert metadata is not None
        assert metadata['test_key'] == 'test_value'
        assert metadata['cv_scores']['mae_mean'] == 0.5

    def test_load_nonexistent_model(self, tmp_path):
        """Test loading a model that doesn't exist returns None"""
        from src.ml.model_persistence import load_model, load_model_metadata

        loaded_model = load_model(999, 'nonexistent', str(tmp_path))
        assert loaded_model is None

        metadata = load_model_metadata(999, 'nonexistent', str(tmp_path))
        assert metadata is None

    def test_list_saved_models(self, tmp_path):
        """Test listing saved models"""
        from src.ml.model_persistence import save_model, list_saved_models
        from sklearn.linear_model import LinearRegression

        model = LinearRegression()
        model.coef_ = np.array([1.0])
        model.intercept_ = 0.0

        # Save two models
        save_model(model, 1, 'model_a', str(tmp_path))
        save_model(model, 2, 'model_b', str(tmp_path))

        models = list_saved_models(str(tmp_path))
        assert len(models) == 2
        product_ids = {m['product_id'] for m in models}
        assert product_ids == {1, 2}


class TestReorderCalculations:
    """Tests for reorder quantity calculations"""

    def test_calculate_reorder_quantity_basic(self):
        """Test basic reorder quantity calculation"""
        optimizer = InventoryOptimizer()

        # avg_daily_demand=10, lead_time=7, forecast_horizon=30, safety_stock=5, current_stock=50
        # order_up_to = 10 * (30 + 7) + 5 = 375
        # reorder_qty = 375 - 50 = 325
        qty = optimizer.calculate_reorder_quantity(
            avg_daily_demand=10.0,
            lead_time_days=7,
            safety_stock=5.0,
            current_stock=50,
            forecast_horizon_days=30
        )
        assert abs(qty - 325.0) < 0.01

    def test_calculate_reorder_quantity_zero_demand(self):
        """Test reorder quantity is zero when demand is zero"""
        optimizer = InventoryOptimizer()

        qty = optimizer.calculate_reorder_quantity(
            avg_daily_demand=0.0,
            lead_time_days=7,
            safety_stock=5.0,
            current_stock=50,
            forecast_horizon_days=30
        )
        assert qty == 0.0

    def test_calculate_reorder_quantity_negative_stock(self):
        """Test reorder quantity when current stock is negative"""
        optimizer = InventoryOptimizer()

        # order_up_to = 10 * 37 + 5 = 375
        # reorder_qty = 375 - (-10) = 385
        qty = optimizer.calculate_reorder_quantity(
            avg_daily_demand=10.0,
            lead_time_days=7,
            safety_stock=5.0,
            current_stock=-10,
            forecast_horizon_days=30
        )
        assert abs(qty - 385.0) < 0.01

    def test_calculate_reorder_quantity_exceeds_stock(self):
        """Test reorder quantity doesn't go negative when stock exceeds order-up-to level"""
        optimizer = InventoryOptimizer()

        # order_up_to = 10 * 37 + 5 = 375
        # current_stock = 500 > 375, so reorder_qty = max(0, 375 - 500) = 0
        qty = optimizer.calculate_reorder_quantity(
            avg_daily_demand=10.0,
            lead_time_days=7,
            safety_stock=5.0,
            current_stock=500,
            forecast_horizon_days=30
        )
        assert qty == 0.0


class TestLeadTimeValidation:
    """Tests for lead time validation"""

    def test_analyze_product_valid_lead_time(self):
        """Test analyze_product accepts valid lead time"""
        optimizer = InventoryOptimizer()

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

        optimizer.forecaster.forecast_product = mock_forecast

        result = optimizer.analyze_product(
            product_id=1,
            current_stock=20,
            reorder_level=10,
            lead_time_days=14,
            forecast_horizon=30
        )

        assert result['success'] is True
        assert result['lead_time_days'] == 14
        assert result['assumptions']['lead_time_source'] == 'provided'

    def test_analyze_product_invalid_lead_time_zero(self):
        """Test analyze_product rejects zero lead time"""
        optimizer = InventoryOptimizer()

        with pytest.raises(ValueError, match="lead_time_days must be a positive integer"):
            optimizer.analyze_product(
                product_id=1,
                current_stock=20,
                reorder_level=10,
                lead_time_days=0,
                forecast_horizon=30
            )

    def test_analyze_product_invalid_lead_time_negative(self):
        """Test analyze_product rejects negative lead time"""
        optimizer = InventoryOptimizer()

        with pytest.raises(ValueError, match="lead_time_days must be a positive integer"):
            optimizer.analyze_product(
                product_id=1,
                current_stock=20,
                reorder_level=10,
                lead_time_days=-5,
                forecast_horizon=30
            )

    def test_analyze_product_invalid_lead_time_exceeds_max(self):
        """Test analyze_product rejects lead time > 365"""
        optimizer = InventoryOptimizer()

        with pytest.raises(ValueError, match="lead_time_days cannot exceed 365 days"):
            optimizer.analyze_product(
                product_id=1,
                current_stock=20,
                reorder_level=10,
                lead_time_days=400,
                forecast_horizon=30
            )

    def test_analyze_product_default_lead_time(self):
        """Test analyze_product uses default when lead_time_days is None"""
        optimizer = InventoryOptimizer()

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

        optimizer.forecaster.forecast_product = mock_forecast

        result = optimizer.analyze_product(
            product_id=1,
            current_stock=20,
            reorder_level=10,
            lead_time_days=None,
            forecast_horizon=30
        )

        assert result['success'] is True
        assert result['lead_time_days'] == optimizer.default_lead_time
        assert result['assumptions']['lead_time_source'] == 'default'


class TestZeroSalesHandling:
    """Tests for handling products with zero sales"""

    def test_get_products_with_sales_min_sales_zero(self):
        """Test get_products_with_sales includes zero-sales products when min_sales=0"""
        products = get_products_with_sales(min_sales=0)
        assert isinstance(products, list)
        # Should include all products regardless of sales

    def test_forecast_all_products_zero_sales(self):
        """Test forecast_all_products handles zero-sales products"""
        from src.ml.demand_forecasting import DemandForecaster
        from unittest.mock import patch

        forecaster = DemandForecaster()

        with patch('src.ml.demand_forecasting.get_products_with_sales') as mock_get_products:
            mock_get_products.return_value = [
                {'product_id': 1, 'name': 'Product A', 'total_qty_sold': 0, 'first_sale': None, 'last_sale': None, 'category': 'Electronics'},
                {'product_id': 2, 'name': 'Product B', 'total_qty_sold': 100, 'first_sale': datetime(2024, 1, 1), 'last_sale': datetime(2024, 6, 1), 'category': 'Electronics'},
            ]

            with patch.object(forecaster, 'forecast_product') as mock_forecast:
                mock_forecast.return_value = {
                    'success': True,
                    'product_id': 2,
                    'model_used': 'test',
                    'forecast_horizon': 30,
                    'generated_at': datetime.utcnow().isoformat(),
                    'predictions': [{'date': '2024-01-01', 'predicted_demand': 5.0}] * 30,
                    'summary': {'total_predicted_demand': 150, 'avg_daily_predicted': 5.0, 'min_predicted': 5.0, 'max_predicted': 5.0, 'avg_daily_historical': 5.0, 'historical_period_days': 30},
                    'historical_actuals': [],
                    'confidence': 'high',
                    'fallback_reason': None
                }

                result = forecaster.forecast_all_products(horizon=30, min_history=14)

                # Product 1 should be marked as no sales history
                assert result['products'][1]['success'] is False
                assert result['products'][1]['error'] == 'No sales history'
                # Product 2 should have forecast
                assert result['products'][2]['success'] is True


class TestHealthCheck:
    """Tests for ML health check"""

    def test_health_check_dependencies(self):
        """Test health check reports actual dependency availability"""
        from src.ml.routes import ml_health_check
        import asyncio

        result = asyncio.run(ml_health_check())

        assert 'status' in result
        assert result['status'] in ['healthy', 'degraded']
        assert 'model_directory' in result
        assert 'models_available' in result
        assert 'dependencies' in result
        assert 'scikit_learn' in result['dependencies']
        assert 'xgboost' in result['dependencies']
        assert 'pandas' in result['dependencies']
        assert 'numpy' in result['dependencies']
        assert 'joblib' in result['dependencies']
        # All should be True in test environment
        assert all(result['dependencies'].values())


if __name__ == '__main__':
    pytest.main([__file__, '-v'])