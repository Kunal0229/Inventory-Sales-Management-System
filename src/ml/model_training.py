"""
Model Training Module for ML Pipeline
Trains and compares multiple models for demand forecasting
"""
import warnings
from typing import Optional
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_absolute_error, mean_squared_error

try:
    from xgboost import XGBRegressor
    XGBOOST_AVAILABLE = True
except ImportError:
    XGBOOST_AVAILABLE = False

from .feature_engineering import get_feature_columns
from .model_persistence import save_model

warnings.filterwarnings('ignore', category=UserWarning)


def get_models() -> dict:
    """Get dictionary of models to train"""
    models = {
        'random_forest': RandomForestRegressor(
            n_estimators=200,
            max_depth=10,
            min_samples_split=5,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1
        ),
        'gradient_boosting': GradientBoostingRegressor(
            n_estimators=200,
            max_depth=5,
            learning_rate=0.1,
            min_samples_split=5,
            min_samples_leaf=2,
            random_state=42
        ),
        'ridge': Ridge(alpha=1.0, random_state=42),
    }

    if XGBOOST_AVAILABLE:
        models['xgboost'] = XGBRegressor(
            n_estimators=200,
            max_depth=5,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            n_jobs=-1,
            verbosity=0
        )

    return models


def train_model(model, X_train: pd.DataFrame, y_train: pd.Series) -> object:
    """Train a single model"""
    model.fit(X_train, y_train)
    return model


def evaluate_model_on_split(model, X_train: pd.DataFrame, y_train: pd.Series,
                            X_val: pd.DataFrame, y_val: pd.Series) -> dict:
    """Evaluate model on validation split"""
    y_pred = model.predict(X_val)

    mae = mean_absolute_error(y_val, y_pred)
    rmse = np.sqrt(mean_squared_error(y_val, y_pred))
    wape = np.sum(np.abs(y_val - y_pred)) / np.sum(np.abs(y_val)) * 100 if np.sum(np.abs(y_val)) > 0 else 0

    return {
        'mae': float(mae),
        'rmse': float(rmse),
        'wape': float(wape),
        'predictions': y_pred.tolist(),
        'actuals': y_val.tolist()
    }


def time_series_cv_score(model, X: pd.DataFrame, y: pd.Series,
                         n_splits: int = 5) -> dict:
    """Perform time-series cross-validation"""
    tscv = TimeSeriesSplit(n_splits=n_splits)
    scores = {'mae': [], 'rmse': [], 'wape': []}

    for train_idx, val_idx in tscv.split(X):
        X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
        y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]

        # Clone and train model
        model_clone = model.__class__(**model.get_params())
        model_clone.fit(X_train, y_train)

        y_pred = model_clone.predict(X_val)

        mae = mean_absolute_error(y_val, y_pred)
        rmse = np.sqrt(mean_squared_error(y_val, y_pred))
        wape = np.sum(np.abs(y_val - y_pred)) / np.sum(np.abs(y_val)) * 100 if np.sum(np.abs(y_val)) > 0 else 0

        scores['mae'].append(float(mae))
        scores['rmse'].append(float(rmse))
        scores['wape'].append(float(wape))

    return {
        'mae_mean': float(np.mean(scores['mae'])),
        'mae_std': float(np.std(scores['mae'])),
        'rmse_mean': float(np.mean(scores['rmse'])),
        'rmse_std': float(np.std(scores['rmse'])),
        'wape_mean': float(np.mean(scores['wape'])),
        'wape_std': float(np.std(scores['wape'])),
        'folds': len(scores['mae'])
    }


def train_models_for_product(
    df: pd.DataFrame,
    target_col: str = 'target',
    test_size: float = 0.2,
    min_train_size: int = 30
) -> dict:
    """
    Train multiple models for a single product and return results.
    """
    # Prepare features
    feature_cols = get_feature_columns(df)
    X = df[feature_cols]
    y = df[target_col]

    if len(X) < min_train_size:
        return {
            'error': f'Insufficient data: {len(X)} samples, minimum {min_train_size} required',
            'models': {}
        }

    # Time-series split (no shuffle)
    split_idx = int(len(X) * (1 - test_size))
    X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
    y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]

    if len(X_train) < 10 or len(X_test) < 1:
        return {
            'error': 'Insufficient data for train/test split',
            'models': {}
        }

    models = get_models()
    results = {}

    for name, model in models.items():
        try:
            # Train on full training set
            trained_model = train_model(model, X_train, y_train)

            # Evaluate on test set
            test_metrics = evaluate_model_on_split(trained_model, X_train, y_train, X_test, y_test)

            # Cross-validation
            cv_scores = time_series_cv_score(model, X_train, y_train, n_splits=min(3, len(X_train) // 10))

            results[name] = {
                'model': trained_model,
                'test_metrics': test_metrics,
                'cv_scores': cv_scores,
                'feature_columns': feature_cols
            }

        except Exception as e:
            results[name] = {
                'error': str(e)
            }

    return {
        'models': results,
        'train_size': len(X_train),
        'test_size': len(X_test),
        'feature_columns': feature_cols
    }


def select_best_model(results: dict, metric: str = 'wape') -> tuple[str, object]:
    """
    Select best model based on cross-validation metric.
    Returns (model_name, trained_model)
    """
    best_score = float('inf')
    best_name = None
    best_model = None

    for name, result in results.get('models', {}).items():
        if 'error' in result:
            continue

        cv_score = result['cv_scores'].get(f'{metric}_mean', float('inf'))
        if cv_score < best_score:
            best_score = cv_score
            best_name = name
            best_model = result['model']

    return best_name, best_model


def train_and_save_best_model(
    product_id: int,
    df: pd.DataFrame,
    model_dir: str = './models'
) -> dict:
    """
    Train models for a product and save the best one.
    """
    from .model_persistence import save_model

    results = train_models_for_product(df)

    if 'error' in results:
        return results

    best_name, best_model = select_best_model(results)

    if best_model is None:
        return {
            'error': 'No model could be trained successfully',
            'models': results.get('models', {})
        }

    # Save the best model
    model_path = save_model(best_model, product_id, best_name, model_dir)

    return {
        'best_model': best_name,
        'model_path': model_path,
        'results': results
    }