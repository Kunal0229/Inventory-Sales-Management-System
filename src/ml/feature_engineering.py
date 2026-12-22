"""
Feature Engineering Module for ML Pipeline
Creates lag features, rolling averages, and time-based features
"""
import pandas as pd
import numpy as np
from typing import Optional, List, Dict, Any


def create_features(df: pd.DataFrame, target_col: str = 'quantity_sold') -> pd.DataFrame:
    """
    Create features for demand forecasting.
    Expects DataFrame with columns: date, quantity_sold, and optionally product_id, category, price, etc.
    """
    df = df.copy()
    df = df.sort_values('date').reset_index(drop=True)

    # Ensure date is datetime
    df['date'] = pd.to_datetime(df['date'])

    # Target variable
    df['target'] = df[target_col]

    # === Lag Features ===
    lag_periods = [1, 2, 3, 7, 14, 30]
    for lag in lag_periods:
        df[f'lag_{lag}'] = df['target'].shift(lag)

    # === Rolling Window Features ===
    windows = [7, 14, 30]
    for window in windows:
        df[f'rolling_mean_{window}'] = df['target'].shift(1).rolling(window=window, min_periods=1).mean()
        df[f'rolling_std_{window}'] = df['target'].shift(1).rolling(window=window, min_periods=1).std()
        df[f'rolling_min_{window}'] = df['target'].shift(1).rolling(window=window, min_periods=1).min()
        df[f'rolling_max_{window}'] = df['target'].shift(1).rolling(window=window, min_periods=1).max()

    # === Exponential Weighted Moving Average ===
    for span in [7, 14, 30]:
        df[f'ewm_{span}'] = df['target'].shift(1).ewm(span=span, adjust=False).mean()

    # === Time-based Features ===
    df['day_of_week'] = df['date'].dt.dayofweek  # 0=Monday
    df['day_of_month'] = df['date'].dt.day
    df['week_of_year'] = df['date'].dt.isocalendar().week
    df['month'] = df['date'].dt.month
    df['quarter'] = df['date'].dt.quarter
    df['is_weekend'] = (df['day_of_week'] >= 5).astype(int)
    df['is_month_start'] = (df['day_of_month'] <= 5).astype(int)
    df['is_month_end'] = (df['day_of_month'] >= 25).astype(int)

    # Cyclical encoding for periodic features
    df['day_of_week_sin'] = np.sin(2 * np.pi * df['day_of_week'] / 7)
    df['day_of_week_cos'] = np.cos(2 * np.pi * df['day_of_week'] / 7)
    df['month_sin'] = np.sin(2 * np.pi * df['month'] / 12)
    df['month_cos'] = np.cos(2 * np.pi * df['month'] / 12)

    # === Trend Features ===
    df['trend'] = np.arange(len(df))
    df['trend_squared'] = df['trend'] ** 2

    # === Product Static Features (if available) ===
    static_features = ['category', 'price', 'reorder_level', 'current_stock']
    for feat in static_features:
        if feat in df.columns:
            # Forward fill to handle any NaN
            df[feat] = df[feat].ffill()

    # === Target Encoding for Category ===
    if 'category' in df.columns:
        # Use expanding mean of target per category (avoid leakage)
        df['category_target_mean'] = df.groupby('category')['target'].transform(
            lambda x: x.expanding().mean().shift(1)
        )
        # Fill NaN with global mean
        global_mean = df['target'].expanding().mean().shift(1).iloc[-1]
        df['category_target_mean'] = df['category_target_mean'].fillna(global_mean)

    # Drop rows where target is NaN (first rows after shifting)
    # Keep rows where we have at least lag_1
    df = df.dropna(subset=['lag_1'])

    return df


def create_forecast_features(
    df: pd.DataFrame,
    forecast_horizon: int,
    target_col: str = 'quantity_sold'
) -> pd.DataFrame:
    """
    Create features for future dates for forecasting (static approach).
    Uses the last known historical values for all future dates.
    Note: This does not perform recursive forecasting - all predictions use the same lag/rolling features.
    For recursive forecasting, use create_recursive_forecast_features.
    """
    df = df.copy()
    df = df.sort_values('date').reset_index(drop=True)
    df['date'] = pd.to_datetime(df['date'])

    last_date = df['date'].max()
    future_dates = pd.date_range(
        start=last_date + pd.Timedelta(days=1),
        periods=forecast_horizon,
        freq='D'
    )

    future_df = pd.DataFrame({'date': future_dates})

    # Get the last known values for static features
    static_features = ['product_id', 'category', 'price', 'reorder_level', 'current_stock']
    last_row = df.iloc[-1]

    for feat in static_features:
        if feat in df.columns:
            future_df[feat] = last_row[feat]

    # For lag features, we need to simulate them using the last known target values
    # This is a simplified approach - in production, you'd use recursive forecasting
    last_targets = df[target_col].tail(30).values

    # Create lag features for future dates
    lag_periods = [1, 2, 3, 7, 14, 30]
    for lag in lag_periods:
        if lag <= len(last_targets):
            future_df[f'lag_{lag}'] = last_targets[-lag]
        else:
            future_df[f'lag_{lag}'] = 0

    # Rolling features - use last computed values
    windows = [7, 14, 30]
    for window in windows:
        if window <= len(last_targets):
            future_df[f'rolling_mean_{window}'] = np.mean(last_targets[-window:])
            future_df[f'rolling_std_{window}'] = np.std(last_targets[-window:])
            future_df[f'rolling_min_{window}'] = np.min(last_targets[-window:])
            future_df[f'rolling_max_{window}'] = np.max(last_targets[-window:])
        else:
            future_df[f'rolling_mean_{window}'] = np.mean(last_targets)
            future_df[f'rolling_std_{window}'] = np.std(last_targets)
            future_df[f'rolling_min_{window}'] = np.min(last_targets)
            future_df[f'rolling_max_{window}'] = np.max(last_targets)

    # EWM features
    for span in [7, 14, 30]:
        if span <= len(last_targets):
            weights = np.exp(np.arange(span) / span)
            weights = weights / weights.sum()
            future_df[f'ewm_{span}'] = np.sum(last_targets[-span:] * weights)
        else:
            future_df[f'ewm_{span}'] = np.mean(last_targets)

    # Time features
    future_df['day_of_week'] = future_df['date'].dt.dayofweek
    future_df['day_of_month'] = future_df['date'].dt.day
    future_df['week_of_year'] = future_df['date'].dt.isocalendar().week
    future_df['month'] = future_df['date'].dt.month
    future_df['quarter'] = future_df['date'].dt.quarter
    future_df['is_weekend'] = (future_df['day_of_week'] >= 5).astype(int)
    future_df['is_month_start'] = (future_df['day_of_month'] <= 5).astype(int)
    future_df['is_month_end'] = (future_df['day_of_month'] >= 25).astype(int)

    future_df['day_of_week_sin'] = np.sin(2 * np.pi * future_df['day_of_week'] / 7)
    future_df['day_of_week_cos'] = np.cos(2 * np.pi * future_df['day_of_week'] / 7)
    future_df['month_sin'] = np.sin(2 * np.pi * future_df['month'] / 12)
    future_df['month_cos'] = np.cos(2 * np.pi * future_df['month'] / 12)

    # Trend
    future_df['trend'] = np.arange(len(df), len(df) + len(future_df))
    future_df['trend_squared'] = future_df['trend'] ** 2

    # Category target mean - use last known
    if 'category_target_mean' in df.columns:
        future_df['category_target_mean'] = df['category_target_mean'].iloc[-1]

    return future_df


def create_recursive_forecast_features(
    df: pd.DataFrame,
    forecast_horizon: int,
    model: Any,
    feature_cols: List[str],
    target_col: str = 'quantity_sold'
) -> pd.DataFrame:
    """
    Create features for future dates using recursive forecasting.
    Each day's prediction is fed back to compute the next day's lag/rolling features.
    This correctly models the multi-step forecasting where future features depend on predictions.

    Args:
        df: Historical DataFrame with features already created (output of create_features)
        forecast_horizon: Number of days to forecast
        model: Trained model with predict method
        feature_cols: List of feature column names used by the model
        target_col: Name of target column

    Returns:
        DataFrame with forecast_horizon rows, each containing features for that day
        and a 'predicted_demand' column with the model's prediction
    """
    df = df.copy()
    df = df.sort_values('date').reset_index(drop=True)
    df['date'] = pd.to_datetime(df['date'])

    # Get static feature values from last row
    static_features = ['product_id', 'category', 'price', 'reorder_level', 'current_stock']
    last_row = df.iloc[-1]
    static_values = {feat: last_row[feat] for feat in static_features if feat in df.columns}

    # Get category target mean if available
    category_target_mean = None
    if 'category_target_mean' in df.columns:
        category_target_mean = df['category_target_mean'].iloc[-1]

    # Initialize with last known target values (for lag/rolling features)
    # We'll maintain a rolling window of actual + predicted values
    historical_targets = df[target_col].values.tolist()

    # Result list
    forecast_rows = []
    last_date = df['date'].max()
    current_trend = len(df)

    for day_idx in range(forecast_horizon):
        forecast_date = last_date + pd.Timedelta(days=day_idx + 1)

        # Build feature row for this day
        row = {'date': forecast_date}

        # Static features
        for feat, val in static_values.items():
            row[feat] = val

        # Time features
        row['day_of_week'] = forecast_date.dayofweek
        row['day_of_month'] = forecast_date.day
        row['week_of_year'] = forecast_date.isocalendar().week
        row['month'] = forecast_date.month
        row['quarter'] = forecast_date.quarter
        row['is_weekend'] = 1 if forecast_date.dayofweek >= 5 else 0
        row['is_month_start'] = 1 if forecast_date.day <= 5 else 0
        row['is_month_end'] = 1 if forecast_date.day >= 25 else 0

        row['day_of_week_sin'] = np.sin(2 * np.pi * row['day_of_week'] / 7)
        row['day_of_week_cos'] = np.cos(2 * np.pi * row['day_of_week'] / 7)
        row['month_sin'] = np.sin(2 * np.pi * row['month'] / 12)
        row['month_cos'] = np.cos(2 * np.pi * row['month'] / 12)

        # Trend features
        row['trend'] = current_trend + day_idx
        row['trend_squared'] = row['trend'] ** 2

        # Category target mean
        if category_target_mean is not None:
            row['category_target_mean'] = category_target_mean

        # Lag features - use historical + previously predicted values
        all_targets = historical_targets + [r.get('predicted_demand', 0) for r in forecast_rows]
        lag_periods = [1, 2, 3, 7, 14, 30]
        for lag in lag_periods:
            if lag <= len(all_targets):
                row[f'lag_{lag}'] = all_targets[-lag]
            else:
                row[f'lag_{lag}'] = 0

        # Rolling features - compute from available targets
        windows = [7, 14, 30]
        for window in windows:
            if window <= len(all_targets):
                window_vals = all_targets[-window:]
                row[f'rolling_mean_{window}'] = np.mean(window_vals)
                row[f'rolling_std_{window}'] = np.std(window_vals, ddof=1) if len(window_vals) > 1 else 0
                row[f'rolling_min_{window}'] = np.min(window_vals)
                row[f'rolling_max_{window}'] = np.max(window_vals)
            else:
                window_vals = all_targets
                row[f'rolling_mean_{window}'] = np.mean(window_vals) if window_vals else 0
                row[f'rolling_std_{window}'] = np.std(window_vals, ddof=1) if len(window_vals) > 1 else 0
                row[f'rolling_min_{window}'] = np.min(window_vals) if window_vals else 0
                row[f'rolling_max_{window}'] = np.max(window_vals) if window_vals else 0

        # EWM features
        for span in [7, 14, 30]:
            if span <= len(all_targets):
                window_vals = np.array(all_targets[-span:])
                weights = np.exp(np.arange(len(window_vals)) / span)
                weights = weights / weights.sum()
                row[f'ewm_{span}'] = np.sum(window_vals * weights)
            else:
                window_vals = np.array(all_targets)
                if len(window_vals) > 0:
                    weights = np.exp(np.arange(len(window_vals)) / span)
                    weights = weights / weights.sum()
                    row[f'ewm_{span}'] = np.sum(window_vals * weights)
                else:
                    row[f'ewm_{span}'] = 0

        # Create feature vector for prediction
        # Ensure all feature columns are present
        for col in feature_cols:
            if col not in row:
                row[col] = 0

        # Make prediction
        X = pd.DataFrame([row])[feature_cols]
        try:
            pred = model.predict(X)[0]
            pred = max(0, float(pred))  # No negative demand
        except Exception:
            pred = 0.0

        row['predicted_demand'] = pred
        forecast_rows.append(row)

    return pd.DataFrame(forecast_rows)


def get_feature_columns(df: pd.DataFrame, exclude_cols: Optional[list] = None) -> list[str]:
    """Get list of feature columns for modeling"""
    if exclude_cols is None:
        exclude_cols = ['date', 'target', 'quantity_sold', 'product_id', 'sale_date']

    feature_cols = [c for c in df.columns if c not in exclude_cols]
    # Only numeric features
    feature_cols = [c for c in feature_cols if pd.api.types.is_numeric_dtype(df[c])]

    return feature_cols