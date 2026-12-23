#!/usr/bin/env python3
"""
Database Verification Script for Demo Data

This read-only script reports on the state of demo data in the database:
- Demo products count
- Demo suppliers count
- Historical sales count
- Sale item count
- Earliest and latest sale dates
- Products with at least 30, 90, and 180 days of sales history
- Products with sufficient ML training samples

Does not expose database passwords.
"""

import os
import sys
from datetime import date, datetime, timezone
from typing import Dict, List

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from src.database import Database

DEMO_PREFIX = "DEMO_"


def format_number(n: int) -> str:
    """Format number with commas."""
    return f"{n:,}"


def main():
    print("=" * 70)
    print("DEMO DATA VERIFICATION REPORT")
    print("=" * 70)
    print(f"Generated: {datetime.now(timezone.utc).isoformat()} UTC")
    print()

    db = Database()

    # 1. Demo Products Count
    print("1. DEMO PRODUCTS")
    print("-" * 40)
    query = """
        SELECT COUNT(*) as count, SUM(quantity) as total_stock
        FROM products
        WHERE name LIKE %s
    """
    result = db.execute(query, (f"{DEMO_PREFIX}%",), fetch=True)
    if result:
        print(f"   Total demo products:     {format_number(result[0]['count'])}")
        print(f"   Total demo stock:        {format_number(result[0]['total_stock'] or 0)}")
    print()

    # 2. Demo Suppliers Count
    print("2. DEMO SUPPLIERS")
    print("-" * 40)
    query = """
        SELECT COUNT(*) as count
        FROM suppliers
        WHERE name LIKE %s
    """
    result = db.execute(query, (f"{DEMO_PREFIX}%",), fetch=True)
    if result:
        print(f"   Total demo suppliers:    {format_number(result[0]['count'])}")
    print()

    # 3. Sales & Sale Items
    print("3. SALES HISTORY")
    print("-" * 40)

    # Sales count
    query = """
        SELECT COUNT(DISTINCT s.sale_id) as sales_count,
               COUNT(si.sale_item_id) as sale_items_count,
               SUM(si.quantity) as total_units_sold,
               MIN(s.sale_date) as earliest_sale,
               MAX(s.sale_date) as latest_sale
        FROM sales s
        JOIN sale_items si ON s.sale_id = si.sale_id
        JOIN products p ON si.product_id = p.product_id
        WHERE p.name LIKE %s
    """
    result = db.execute(query, (f"{DEMO_PREFIX}%",), fetch=True)
    if result and result[0]['sales_count']:
        r = result[0]
        print(f"   Demo sales transactions: {format_number(r['sales_count'])}")
        print(f"   Demo sale items:         {format_number(r['sale_items_count'])}")
        print(f"   Total units sold:        {format_number(r['total_units_sold'] or 0)}")
        if r['earliest_sale'] and r['latest_sale']:
            print(f"   Earliest sale date:      {r['earliest_sale']}")
            print(f"   Latest sale date:        {r['latest_sale']}")
            # Calculate span
            earliest = r['earliest_sale']
            latest = r['latest_sale']
            if hasattr(earliest, 'date'):
                earliest = earliest.date()
            if hasattr(latest, 'date'):
                latest = latest.date()
            span = (latest - earliest).days + 1
            print(f"   Sales history span:      {span} days")
    else:
        print("   No demo sales found")
    print()

    # 4. Products with sufficient history
    print("4. PRODUCTS BY SALES HISTORY LENGTH")
    print("-" * 40)

    query = """
        SELECT
            p.product_id,
            p.name,
            p.category,
            MIN(s.sale_date) as first_sale,
            MAX(s.sale_date) as last_sale,
            COUNT(DISTINCT s.sale_id) as sale_count,
            SUM(si.quantity) as total_qty_sold,
            COUNT(DISTINCT DATE(s.sale_date)) as active_days
        FROM products p
        LEFT JOIN sale_items si ON p.product_id = si.product_id
        LEFT JOIN sales s ON si.sale_id = s.sale_id
        WHERE p.name LIKE %s
        GROUP BY p.product_id, p.name, p.category
        ORDER BY active_days DESC
    """
    results = db.execute(query, (f"{DEMO_PREFIX}%",), fetch=True)

    if results:
        thresholds = [30, 90, 180]
        counts = {t: 0 for t in thresholds}

        print(f"   {'Product':<45} {'Category':<15} {'Active Days':>11} {'Total Sold':>11}")
        print(f"   {'-'*45} {'-'*15} {'-'*11} {'-'*11}")

        for r in results:
            active_days = r['active_days'] or 0
            for t in thresholds:
                if active_days >= t:
                    counts[t] += 1

            name_display = (r['name'][:42] + '...') if len(r['name']) > 45 else r['name']
            cat_display = (r['category'][:12] + '...') if r['category'] and len(r['category']) > 15 else (r['category'] or 'N/A')
            print(f"   {name_display:<45} {cat_display:<15} {active_days:>11} {r['total_qty_sold'] or 0:>11}")

        print()
        print("   Summary - Products with at least:")
        for t in thresholds:
            print(f"     {t:>3} days of sales history: {counts[t]} products")
    else:
        print("   No demo products found")
    print()

    # 5. Products with sufficient ML training samples
    print("5. ML TRAINING ELIGIBILITY (min 14 days history)")
    print("-" * 40)

    min_history = 14
    eligible = 0
    total = 0

    if results:
        for r in results:
            active_days = r['active_days'] or 0
            total += 1
            if active_days >= min_history:
                eligible += 1
                status = "[OK] ELIGIBLE"
            else:
                status = "[NO] INSUFFICIENT"
            name_display = (r['name'][:42] + '...') if len(r['name']) > 45 else r['name']
            print(f"   {name_display:<45} {active_days:>3} days  {status}")

    print(f"\n   Total demo products: {total}")
    print(f"   ML eligible (>=14 days): {eligible}")
    print(f"   Not eligible: {total - eligible}")
    print()

    # 6. Purchase history
    print("6. PURCHASE HISTORY")
    print("-" * 40)

    query = """
        SELECT COUNT(DISTINCT p.purchase_id) as purchase_count,
               COUNT(pi.purchase_item_id) as purchase_items_count,
               SUM(pi.quantity) as total_units_purchased,
               MIN(p.purchase_date) as earliest_purchase,
               MAX(p.purchase_date) as latest_purchase
        FROM purchases p
        JOIN purchase_items pi ON p.purchase_id = pi.purchase_id
        JOIN products pr ON pi.product_id = pr.product_id
        WHERE pr.name LIKE %s
    """
    result = db.execute(query, (f"{DEMO_PREFIX}%",), fetch=True)
    if result and result[0]['purchase_count']:
        r = result[0]
        print(f"   Demo purchases:          {format_number(r['purchase_count'])}")
        print(f"   Demo purchase items:     {format_number(r['purchase_items_count'])}")
        print(f"   Total units purchased:   {format_number(r['total_units_purchased'] or 0)}")
        if r['earliest_purchase'] and r['latest_purchase']:
            print(f"   Earliest purchase:       {r['earliest_purchase']}")
            print(f"   Latest purchase:         {r['latest_purchase']}")
    else:
        print("   No demo purchases found")
    print()

    # 7. Current stock levels
    print("7. CURRENT STOCK LEVELS")
    print("-" * 40)

    query = """
        SELECT
            name,
            category,
            quantity,
            reorder_level,
            CASE
                WHEN quantity <= 0 THEN 'OUT_OF_STOCK'
                WHEN quantity <= reorder_level THEN 'BELOW_REORDER'
                ELSE 'OK'
            END as stock_status
        FROM products
        WHERE name LIKE %s
        ORDER BY quantity ASC
    """
    results = db.execute(query, (f"{DEMO_PREFIX}%",), fetch=True)

    if results:
        out_of_stock = sum(1 for r in results if r['quantity'] <= 0)
        below_reorder = sum(1 for r in results if r['quantity'] > 0 and r['quantity'] <= r['reorder_level'])
        ok = sum(1 for r in results if r['quantity'] > r['reorder_level'])

        print(f"   {'Product':<45} {'Category':<15} {'Stock':>8} {'Reorder':>8} {'Status':>15}")
        print(f"   {'-'*45} {'-'*15} {'-'*8} {'-'*8} {'-'*15}")

        for r in results:
            name_display = (r['name'][:42] + '...') if len(r['name']) > 45 else r['name']
            cat_display = (r['category'][:12] + '...') if r['category'] and len(r['category']) > 15 else (r['category'] or 'N/A')
            print(f"   {name_display:<45} {cat_display:<15} {r['quantity']:>8} {r['reorder_level']:>8} {r['stock_status']:>15}")

        print(f"\n   Summary: Out of stock: {out_of_stock}, Below reorder: {below_reorder}, OK: {ok}")
    else:
        print("   No demo products found")
    print()

    # 8. Database info (no passwords)
    print("8. DATABASE CONNECTION INFO")
    print("-" * 40)
    import mysql.connector
    config = {
        "host": os.getenv("DB_HOST"),
        "port": int(os.getenv("DB_PORT", "4000")),
        "user": os.getenv("DB_USER"),
        "database": os.getenv("DB_NAME"),
    }
    # Mask password
    password = os.getenv("DB_PASSWORD", "")
    masked_password = "*" * len(password) if password else "(not set)"

    print(f"   Host:     {config['host']}")
    print(f"   Port:     {config['port']}")
    print(f"   User:     {config['user']}")
    print(f"   Database: {config['database']}")
    print(f"   Password: {masked_password}")
    print()

    print("=" * 70)
    print("VERIFICATION COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()