"""
Data Preparation Module for ML Pipeline
Fetches and prepares historical sales data for training
"""
from datetime import datetime, timedelta
from typing import Optional
import pandas as pd
import numpy as np
from src.database import Database


def get_product_sales_history(product_id: int, days_back: int = 365) -> pd.DataFrame:
    """
    Get daily sales history for a specific product.
    Returns DataFrame with columns: date, quantity_sold
    """
    db = Database()

    query = """
        SELECT
            DATE(s.sale_date) as sale_date,
            SUM(si.quantity) as quantity_sold
        FROM sales s
        JOIN sale_items si ON s.sale_id = si.sale_id
        WHERE si.product_id = %s
          AND s.sale_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
        GROUP BY DATE(s.sale_date)
        ORDER BY DATE(s.sale_date)
    """

    rows = db.execute(query, (product_id, days_back), fetch=True)

    if not rows:
        return pd.DataFrame(columns=['date', 'quantity_sold'])

    df = pd.DataFrame(rows)
    df['date'] = pd.to_datetime(df['sale_date'])
    df = df.rename(columns={'quantity_sold': 'quantity_sold'})
    df = df[['date', 'quantity_sold']]
    df['quantity_sold'] = df['quantity_sold'].astype(float)

    # Create complete date range (fill missing dates with 0)
    if not df.empty:
        date_range = pd.date_range(start=df['date'].min(), end=df['date'].max(), freq='D')
        df = df.set_index('date').reindex(date_range, fill_value=0).reset_index()
        df = df.rename(columns={'index': 'date'})

    return df


def get_all_products_sales_history(days_back: int = 365) -> pd.DataFrame:
    """
    Get daily sales history for all products.
    Returns DataFrame with columns: product_id, date, quantity_sold
    """
    db = Database()

    query = """
        SELECT
            si.product_id,
            DATE(s.sale_date) as sale_date,
            SUM(si.quantity) as quantity_sold
        FROM sales s
        JOIN sale_items si ON s.sale_id = si.sale_id
        WHERE s.sale_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
        GROUP BY si.product_id, DATE(s.sale_date)
        ORDER BY si.product_id, DATE(s.sale_date)
    """

    rows = db.execute(query, (days_back,), fetch=True)

    if not rows:
        return pd.DataFrame(columns=['product_id', 'date', 'quantity_sold'])

    df = pd.DataFrame(rows)
    df['date'] = pd.to_datetime(df['sale_date'])
    df = df.rename(columns={'quantity_sold': 'quantity_sold'})
    df = df[['product_id', 'date', 'quantity_sold']]
    df['quantity_sold'] = df['quantity_sold'].astype(float)

    return df


def prepare_training_data(
    min_history_days: int = 14,
    days_back: int = 365
) -> dict[int, pd.DataFrame]:
    """
    Prepare training data for all products with sufficient history.
    Returns dict mapping product_id to feature DataFrame.
    """
    # Get all sales history
    all_sales = get_all_products_sales_history(days_back)

    if all_sales.empty:
        return {}

    # Get product info
    db = Database()
    products = db.execute("""
        SELECT product_id, name, category, price, reorder_level, quantity
        FROM products
    """, fetch=True)

    products_df = pd.DataFrame(products) if products else pd.DataFrame()

    training_data = {}

    for product_id in all_sales['product_id'].unique():
        product_sales = all_sales[all_sales['product_id'] == product_id].copy()
        product_sales = product_sales.sort_values('date')

        # Check if sufficient history
        if len(product_sales) < min_history_days:
            continue

        # Get product static features
        product_info = products_df[products_df['product_id'] == product_id]
        if not product_info.empty:
            product_info = product_info.iloc[0]
        else:
            product_info = None

        # Create complete date range
        date_range = pd.date_range(
            start=product_sales['date'].min(),
            end=product_sales['date'].max(),
            freq='D'
        )
        product_sales = product_sales.set_index('date').reindex(date_range, fill_value=0).reset_index()
        product_sales = product_sales.rename(columns={'index': 'date'})
        product_sales['product_id'] = product_id

        # Add static product features
        if product_info is not None:
            product_sales['category'] = product_info.get('category', 'Unknown')
            product_sales['price'] = float(product_info.get('price', 0))
            product_sales['reorder_level'] = int(product_info.get('reorder_level', 10))
            product_sales['current_stock'] = int(product_info.get('quantity', 0))

        training_data[product_id] = product_sales

    return training_data


def get_products_with_sales(min_sales: int = 1) -> list[dict]:
    """Get list of products that have sales history (or all products if min_sales=0)"""
    db = Database()

    if min_sales > 0:
        query = """
            SELECT
                p.product_id,
                p.name,
                p.category,
                p.price,
                p.quantity as current_stock,
                p.reorder_level,
                COUNT(si.sale_item_id) as sale_count,
                SUM(si.quantity) as total_qty_sold,
                MIN(s.sale_date) as first_sale,
                MAX(s.sale_date) as last_sale
            FROM products p
            LEFT JOIN sale_items si ON p.product_id = si.product_id
            LEFT JOIN sales s ON si.sale_id = s.sale_id
            GROUP BY p.product_id, p.name, p.category, p.price, p.quantity, p.reorder_level
            HAVING total_qty_sold >= %s
            ORDER BY total_qty_sold DESC
        """
        rows = db.execute(query, (min_sales,), fetch=True)
    else:
        # Return all products, including those with no sales
        query = """
            SELECT
                p.product_id,
                p.name,
                p.category,
                p.price,
                p.quantity as current_stock,
                p.reorder_level,
                COUNT(si.sale_item_id) as sale_count,
                COALESCE(SUM(si.quantity), 0) as total_qty_sold,
                MIN(s.sale_date) as first_sale,
                MAX(s.sale_date) as last_sale
            FROM products p
            LEFT JOIN sale_items si ON p.product_id = si.product_id
            LEFT JOIN sales s ON si.sale_id = s.sale_id
            GROUP BY p.product_id, p.name, p.category, p.price, p.quantity, p.reorder_level
            ORDER BY total_qty_sold DESC
        """
        rows = db.execute(query, fetch=True)
    return rows or []


def get_latest_sales_date() -> Optional[datetime]:
    """Get the most recent sale date in the database"""
    db = Database()
    result = db.execute("SELECT MAX(sale_date) as max_date FROM sales", fetch=True)
    if result and result[0]['max_date']:
        return result[0]['max_date']
    return None