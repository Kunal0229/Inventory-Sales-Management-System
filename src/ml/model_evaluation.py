"""
Model Evaluation Module for ML Pipeline
Calculates MAE, RMSE, WAPE and provides evaluation utilities
"""
import numpy as np
import pandas as pd
from typing import Optional
from sklearn.metrics import mean_absolute_error, mean_squared_error


def calculate_mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Mean Absolute Error"""
    return float(mean_absolute_error(y_true, y_pred))


def calculate_rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Root Mean Squared Error"""
    return float(np.sqrt(mean_squared_error(y_true, y_pred)))


def calculate_wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """
    Weighted Absolute Percentage Error
    Better than MAPE for intermittent demand (handles zeros in actuals)
    """
    y_true = np.array(y_true)
    y_pred = np.array(y_pred)

    denominator = np.sum(np.abs(y_true))
    if denominator == 0:
        return 0.0

    return float(np.sum(np.abs(y_true - y_pred)) / denominator * 100)


def calculate_mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """
    Mean Absolute Percentage Error
    Only for non-zero actuals
    """
    y_true = np.array(y_true)
    y_pred = np.array(y_pred)

    mask = y_true != 0
    if not np.any(mask):
        return 0.0

    return float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100)


def calculate_smape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """
    Symmetric Mean Absolute Percentage Error
    Handles zeros better than MAPE
    """
    y_true = np.array(y_true)
    y_pred = np.array(y_pred)

    denominator = (np.abs(y_true) + np.abs(y_pred)) / 2
    mask = denominator != 0
    if not np.any(mask):
        return 0.0

    return float(np.mean(np.abs(y_true[mask] - y_pred[mask]) / denominator[mask]) * 100)


def evaluate_model(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """
    Comprehensive model evaluation
    Returns all metrics
    """
    return {
        'mae': calculate_mae(y_true, y_pred),
        'rmse': calculate_rmse(y_true, y_pred),
        'wape': calculate_wape(y_true, y_pred),
        'mape': calculate_mape(y_true, y_pred),
        'smape': calculate_smape(y_true, y_pred),
        'n_samples': len(y_true)
    }


def evaluate_forecast_horizon(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    horizons: list[int] = [1, 7, 14, 30]
) -> dict:
    """
    Evaluate model at different forecast horizons
    """
    results = {}
    for h in horizons:
        if len(y_true) >= h:
            results[f'horizon_{h}d'] = evaluate_model(y_true[:h], y_pred[:h])
    return results


def time_series_cv_evaluation(
    model,
    X: pd.DataFrame,
    y: pd.Series,
    n_splits: int = 5,
    expanding_window: bool = True
) -> dict:
    """
    Time-series cross-validation with detailed per-fold metrics
    """
    from sklearn.model_selection import TimeSeriesSplit

    tscv = TimeSeriesSplit(n_splits=n_splits)
    fold_metrics = []

    for fold, (train_idx, val_idx) in enumerate(tscv.split(X)):
        X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
        y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]

        # Clone model
        model_clone = model.__class__(**model.get_params())
        model_clone.fit(X_train, y_train)

        y_pred = model_clone.predict(X_val)

        metrics = evaluate_model(y_val.values, y_pred)
        metrics['fold'] = fold
        metrics['train_size'] = len(X_train)
        metrics['val_size'] = len(X_val)
        fold_metrics.append(metrics)

    # Aggregate
    agg_metrics = {}
    for key in ['mae', 'rmse', 'wape', 'mape', 'smape']:
        values = [m[key] for m in fold_metrics]
        agg_metrics[f'{key}_mean'] = float(np.mean(values))
        agg_metrics[f'{key}_std'] = float(np.std(values))
        agg_metrics[f'{key}_min'] = float(np.min(values))
        agg_metrics[f'{key}_max'] = float(np.max(values))

    return {
        'folds': fold_metrics,
        'aggregate': agg_metrics,
        'n_splits': n_splits
    }


def compare_models(model_results: dict) -> pd.DataFrame:
    """
    Compare multiple models' cross-validation results
    Returns DataFrame for easy comparison
    """
    rows = []
    for name, result in model_results.items():
        if 'error' in result:
            rows.append({
                'model': name,
                'status': 'failed',
                'error': result['error']
            })
            continue

        cv = result.get('cv_scores', {})
        test = result.get('test_metrics', {})

        rows.append({
            'model': name,
            'status': 'success',
            'cv_mae_mean': cv.get('mae_mean', 0),
            'cv_mae_std': cv.get('mae_std', 0),
            'cv_rmse_mean': cv.get('rmse_mean', 0),
            'cv_rmse_std': cv.get('rmse_std', 0),
            'cv_wape_mean': cv.get('wape_mean', 0),
            'cv_wape_std': cv.get('wape_std', 0),
            'test_mae': test.get('mae', 0),
            'test_rmse': test.get('rmse', 0),
            'test_wape': test.get('wape', 0),
        })

    return pd.DataFrame(rows)


def get_model_ranking(model_results: dict, metric: str = 'wape') -> list[tuple]:
    """
    Rank models by cross-validation metric
    Returns list of (model_name, score) sorted best to worst
    """
    rankings = []
    for name, result in model_results.items():
        if 'error' in result:
            continue
        cv = result.get('cv_scores', {})
        score = cv.get(f'{metric}_mean', float('inf'))
        rankings.append((name, score))

    rankings.sort(key=lambda x: x[1])
    return rankings