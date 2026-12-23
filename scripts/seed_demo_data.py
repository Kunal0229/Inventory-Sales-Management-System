#!/usr/bin/env python3
"""
Synthetic Demo Data Seeding Script for AI Inventory Intelligence

This script creates realistic demo data for testing the ML pipeline:
- Demo suppliers (identifiable by DEMO_ prefix)
- Demo products across categories (DEMO_ prefix)
- ~180 days of historical sales data with realistic patterns
- Corresponding purchase history to maintain stock consistency

SAFETY FEATURES:
- Defaults to --dry-run mode (no data written)
- Requires explicit --apply flag to insert data
- Requires ALLOW_DEMO_DATA_SEED=true environment variable
- Uses single transaction for complete seed process (rollback on failure)
- Idempotent: prevents duplicate insertion
- Never deletes or modifies existing real data
- Uses parameterized SQL queries
"""

import os
import sys
import argparse
import random
from datetime import datetime, timedelta, date
from decimal import Decimal
from typing import List, Dict, Tuple, Optional
import mysql.connector
from mysql.connector import Error

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Deterministic seed for reproducible results
DEFAULT_SEED = 42

# Demo data identifiers
DEMO_PREFIX = "DEMO_"
DEMO_BATCH_TAG = f"{DEMO_PREFIX}BATCH_{DEFAULT_SEED}"


class DemoDataSeeder:
    """Seeds synthetic demo data for ML pipeline testing."""

    def __init__(
        self,
        seed: int = DEFAULT_SEED,
        dry_run: bool = True,
        days_back: int = 180,
        confirm_db: bool = False,
    ):
        self.seed = seed
        self.dry_run = dry_run
        self.days_back = days_back
        self.confirm_db = confirm_db
        self.rng = random.Random(seed)
        self.conn = None
        self.cursor = None

        # Track inserted IDs for summary
        self.inserted = {
            "suppliers": [],
            "products": [],
            "sales": [],
            "sale_items": [],
            "purchases": [],
            "purchase_items": [],
        }

        # Dry-run counter for simulating auto-increment IDs
        self._dry_run_counter = 0

        # Demo product definitions
        self.demo_products = self._define_demo_products()
        self.demo_suppliers = self._define_demo_suppliers()

    def _define_demo_suppliers(self) -> List[Dict]:
        """Define demo suppliers."""
        return [
            {
                "name": f"{DEMO_PREFIX}TechSupply Co.",
                "company": "TechSupply Global Inc.",
                "phone": "+1-555-0101",
                "email": "orders@techsupply-demo.com",
            },
            {
                "name": f"{DEMO_PREFIX}GroceryWholesale Ltd.",
                "company": "GroceryWholesale Distribution",
                "phone": "+1-555-0102",
                "email": "sales@grocerywholesale-demo.com",
            },
            {
                "name": f"{DEMO_PREFIX}OfficePro Distributors",
                "company": "OfficePro Supply Chain",
                "phone": "+1-555-0103",
                "email": "procurement@officepro-demo.com",
            },
            {
                "name": f"{DEMO_PREFIX}HomeEssentials Inc.",
                "company": "HomeEssentials Wholesale",
                "phone": "+1-555-0104",
                "email": "orders@homeessentials-demo.com",
            },
            {
                "name": f"{DEMO_PREFIX}AccessoriesHub",
                "company": "AccessoriesHub International",
                "phone": "+1-555-0105",
                "email": "wholesale@accessorieshub-demo.com",
            },
        ]

    def _define_demo_products(self) -> List[Dict]:
        """Define demo products with realistic attributes and demand patterns."""
        return [
            # Electronics - High value, variable demand
            {
                "name": f"{DEMO_PREFIX}Wireless Bluetooth Headphones",
                "category": "Electronics",
                "price": 89.99,
                "initial_stock": 45,
                "reorder_level": 15,
                "supplier_idx": 0,
                "demand_pattern": "variable_high",
                "base_demand": 2.5,
                "weekend_boost": 1.5,
                "spike_prob": 0.08,
                "spike_multiplier": 3.0,
            },
            {
                "name": f"{DEMO_PREFIX}USB-C Hub 7-in-1 Adapter",
                "category": "Electronics",
                "price": 42.50,
                "initial_stock": 60,
                "reorder_level": 20,
                "supplier_idx": 0,
                "demand_pattern": "stable_medium",
                "base_demand": 3.0,
                "weekend_boost": 1.2,
                "spike_prob": 0.03,
                "spike_multiplier": 2.0,
            },
            {
                "name": f"{DEMO_PREFIX}Portable Power Bank 20000mAh",
                "category": "Electronics",
                "price": 34.99,
                "initial_stock": 35,
                "reorder_level": 12,
                "supplier_idx": 0,
                "demand_pattern": "seasonal",
                "base_demand": 1.8,
                "weekend_boost": 1.4,
                "spike_prob": 0.10,
                "spike_multiplier": 4.0,
            },
            # Grocery - Stable, high frequency
            {
                "name": f"{DEMO_PREFIX}Organic Whole Milk 1L",
                "category": "Grocery",
                "price": 3.49,
                "initial_stock": 120,
                "reorder_level": 40,
                "supplier_idx": 1,
                "demand_pattern": "stable_high",
                "base_demand": 15.0,
                "weekend_boost": 1.1,
                "spike_prob": 0.02,
                "spike_multiplier": 1.5,
            },
            {
                "name": f"{DEMO_PREFIX}Artisan Sourdough Bread",
                "category": "Grocery",
                "price": 5.99,
                "initial_stock": 30,
                "reorder_level": 10,
                "supplier_idx": 1,
                "demand_pattern": "weekday_heavy",
                "base_demand": 8.0,
                "weekend_boost": 0.7,
                "spike_prob": 0.05,
                "spike_multiplier": 2.0,
            },
            {
                "name": f"{DEMO_PREFIX}Free-Range Eggs 12-pack",
                "category": "Grocery",
                "price": 4.99,
                "initial_stock": 80,
                "reorder_level": 25,
                "supplier_idx": 1,
                "demand_pattern": "stable_high",
                "base_demand": 12.0,
                "weekend_boost": 1.3,
                "spike_prob": 0.03,
                "spike_multiplier": 1.8,
            },
            # Stationery - Low value, steady demand
            {
                "name": f"{DEMO_PREFIX}A4 Premium Notebook 200p",
                "category": "Stationery",
                "price": 8.99,
                "initial_stock": 100,
                "reorder_level": 30,
                "supplier_idx": 2,
                "demand_pattern": "stable_low",
                "base_demand": 4.0,
                "weekend_boost": 0.8,
                "spike_prob": 0.04,
                "spike_multiplier": 2.5,
            },
            {
                "name": f"{DEMO_PREFIX}Gel Pen Set 12 Colors",
                "category": "Stationery",
                "price": 12.99,
                "initial_stock": 75,
                "reorder_level": 20,
                "supplier_idx": 2,
                "demand_pattern": "back_to_school",
                "base_demand": 2.5,
                "weekend_boost": 1.1,
                "spike_prob": 0.12,
                "spike_multiplier": 5.0,
            },
            {
                "name": f"{DEMO_PREFIX}Sticky Notes Cube 400 Sheets",
                "category": "Stationery",
                "price": 6.49,
                "initial_stock": 90,
                "reorder_level": 25,
                "supplier_idx": 2,
                "demand_pattern": "stable_medium",
                "base_demand": 5.0,
                "weekend_boost": 0.9,
                "spike_prob": 0.02,
                "spike_multiplier": 1.5,
            },
            # Home & Kitchen - Variable
            {
                "name": f"{DEMO_PREFIX}Stainless Steel Water Bottle 500ml",
                "category": "Home & Kitchen",
                "price": 18.99,
                "initial_stock": 55,
                "reorder_level": 18,
                "supplier_idx": 3,
                "demand_pattern": "variable_medium",
                "base_demand": 3.5,
                "weekend_boost": 1.3,
                "spike_prob": 0.06,
                "spike_multiplier": 3.0,
            },
            {
                "name": f"{DEMO_PREFIX}Bamboo Cutting Board Set",
                "category": "Home & Kitchen",
                "price": 24.99,
                "initial_stock": 40,
                "reorder_level": 12,
                "supplier_idx": 3,
                "demand_pattern": "holiday_spikes",
                "base_demand": 1.5,
                "weekend_boost": 1.2,
                "spike_prob": 0.15,
                "spike_multiplier": 6.0,
            },
            {
                "name": f"{DEMO_PREFIX}Microfiber Cleaning Cloths 12-pack",
                "category": "Home & Kitchen",
                "price": 9.99,
                "initial_stock": 85,
                "reorder_level": 30,
                "supplier_idx": 3,
                "demand_pattern": "stable_high",
                "base_demand": 7.0,
                "weekend_boost": 1.1,
                "spike_prob": 0.03,
                "spike_multiplier": 2.0,
            },
            # Accessories - Fashion-driven, seasonal
            {
                "name": f"{DEMO_PREFIX}Leather Wallet RFID Blocking",
                "category": "Accessories",
                "price": 29.99,
                "initial_stock": 50,
                "reorder_level": 15,
                "supplier_idx": 4,
                "demand_pattern": "variable_low",
                "base_demand": 1.2,
                "weekend_boost": 1.4,
                "spike_prob": 0.08,
                "spike_multiplier": 4.0,
            },
            {
                "name": f"{DEMO_PREFIX}Minimalist Watch Strap 22mm",
                "category": "Accessories",
                "price": 15.99,
                "initial_stock": 65,
                "reorder_level": 20,
                "supplier_idx": 4,
                "demand_pattern": "stable_low",
                "base_demand": 2.0,
                "weekend_boost": 1.0,
                "spike_prob": 0.04,
                "spike_multiplier": 2.5,
            },
        ]

    def _get_db_config(self) -> Dict:
        """Get database configuration from environment."""
        return {
            "host": os.getenv("DB_HOST"),
            "port": int(os.getenv("DB_PORT", "4000")),
            "user": os.getenv("DB_USER"),
            "password": os.getenv("DB_PASSWORD"),
            "database": os.getenv("DB_NAME"),
            "use_pure": True,
            "connection_timeout": 15,
        }

    def _verify_db_safety(self) -> bool:
        """Verify we're not targeting production database."""
        if not self.confirm_db:
            print("\n" + "=" * 70)
            print("SAFETY CHECK: Target Database Verification")
            print("=" * 70)
            config = self._get_db_config()
            print(f"Target Database: {config['host']}:{config['port']}/{config['database']}")
            print(f"User: {config['user']}")
            print("\n[WARNING] This script will INSERT demo data into the above database.")
            print("   Ensure this is a TEST/STAGING database, NOT production.")
            print("\nTo proceed, you MUST:")
            print("  1. Set environment variable: ALLOW_DEMO_DATA_SEED=true")
            print("  2. Run with --apply flag (default is --dry-run)")
            print("=" * 70)
            return False

        allow_seed = os.getenv("ALLOW_DEMO_DATA_SEED", "").lower() == "true"
        if not allow_seed:
            print("\n[ERROR] ALLOW_DEMO_DATA_SEED=true environment variable not set.")
            print("   This is a safety measure to prevent accidental production seeding.")
            print("   Set ALLOW_DEMO_DATA_SEED=true to confirm you're targeting a test database.")
            return False

        config = self._get_db_config()
        print(f"\n[OK] Safety check passed. Targeting: {config['host']}:{config['port']}/{config['database']}")
        return True

    def connect(self) -> bool:
        """Establish database connection."""
        try:
            config = self._get_db_config()
            ca_path = os.getenv("DB_SSL_CA")
            if ca_path:
                config["ssl_ca"] = ca_path
                config["ssl_verify_cert"] = True
                config["ssl_verify_identity"] = True

            self.conn = mysql.connector.connect(**config)
            self.cursor = self.conn.cursor(dictionary=True)
            print(f"[OK] Connected to database: {config['database']}@{config['host']}")
            return True
        except Error as e:
            print(f"[ERROR] Database connection failed: {e}")
            return False

    def close(self):
        """Close database connection."""
        if self.cursor:
            self.cursor.close()
        if self.conn:
            self.conn.close()

    def _execute(self, query: str, params: Tuple = None, fetch: bool = False):
        """Execute a query with proper error handling.

        In dry-run mode: simulates execution without database changes.
        In apply mode: executes within the transaction (no auto-commit).
        """
        if self.dry_run:
            print(f"[DRY-RUN] {query % params if params else query}")
            if fetch:
                # For SELECT queries in dry-run, return empty result (simulate not found)
                return []
            # For INSERT queries in dry-run, simulate auto-increment IDs
            self._dry_run_counter += 1
            return self._dry_run_counter

        try:
            self.cursor.execute(query, params)
            if fetch:
                return self.cursor.fetchall()
            # NO commit here - all commits happen in run() after all operations succeed
            return self.cursor.lastrowid
        except Error as e:
            # Rollback will be handled by run()
            raise

    def _check_existing_demo_data(self) -> bool:
        """Check if demo data already exists (idempotency)."""
        query = """
            SELECT COUNT(*) as count FROM products
            WHERE name LIKE %s
        """
        result = self._execute(query, (f"{DEMO_PREFIX}%",), fetch=True)
        if result and result[0]["count"] > 0:
            print(f"[WARN] Found {result[0]['count']} existing demo products. Skipping insertion (idempotent).")
            return True
        return False

    def seed_suppliers(self) -> List[int]:
        """Seed demo suppliers."""
        print("\n[INFO] Seeding demo suppliers...")
        supplier_ids = []

        for supplier in self.demo_suppliers:
            # Check if already exists
            query = "SELECT supplier_id FROM suppliers WHERE name = %s"
            result = self._execute(query, (supplier["name"],), fetch=True)

            if result:
                supplier_id = result[0]["supplier_id"]
                print(f"  [EXISTS] Supplier exists: {supplier['name']} (ID: {supplier_id})")
                supplier_ids.append(supplier_id)
                continue

            query = """
                INSERT INTO suppliers (name, company, phone, email)
                VALUES (%s, %s, %s, %s)
            """
            params = (supplier["name"], supplier["company"], supplier["phone"], supplier["email"])

            supplier_id = self._execute(query, params)
            if supplier_id:
                supplier_ids.append(supplier_id)
                self.inserted["suppliers"].append(supplier_id)
                print(f"  [INSERTED] {supplier['name']} (ID: {supplier_id})")

        return supplier_ids

    def seed_products(self, supplier_ids: List[int]) -> List[int]:
        """Seed demo products."""
        print("\n[INFO] Seeding demo products...")
        product_ids = []

        for idx, product in enumerate(self.demo_products):
            # Check if already exists
            query = "SELECT product_id FROM products WHERE name = %s"
            result = self._execute(query, (product["name"],), fetch=True)

            if result:
                product_id = result[0]["product_id"]
                print(f"  [EXISTS] Product exists: {product['name']} (ID: {product_id})")
                product_ids.append(product_id)
                continue

            supplier_id = supplier_ids[product["supplier_idx"]]
            query = """
                INSERT INTO products
                (name, category, price, quantity, reorder_level, supplier_id)
                VALUES (%s, %s, %s, %s, %s, %s)
            """
            params = (
                product["name"],
                product["category"],
                product["price"],
                product["initial_stock"],
                product["reorder_level"],
                supplier_id,
            )

            product_id = self._execute(query, params)
            if product_id:
                product_ids.append(product_id)
                self.inserted["products"].append(product_id)
                print(f"  [INSERTED] {product['name']} (ID: {product_id}, Stock: {product['initial_stock']})")

        return product_ids

    def _generate_daily_demand(
        self,
        product: Dict,
        current_date: date,
        day_index: int,
    ) -> int:
        """Generate realistic daily demand for a product."""
        base = product["base_demand"]
        pattern = product["demand_pattern"]

        # Weekday/weekend effect
        is_weekend = current_date.weekday() >= 5  # 5=Sat, 6=Sun
        weekend_mult = product["weekend_boost"] if is_weekend else 1.0

        # Seasonal/pattern effects
        seasonal_mult = 1.0
        if pattern == "seasonal":
            # Higher in summer (around day 90-150 of 180)
            day_of_year = day_index % 365
            if 90 <= day_of_year <= 150:
                seasonal_mult = 1.5
        elif pattern == "back_to_school":
            # Spikes around August (day ~60-90) and January (day ~150-180)
            day_of_year = day_index % 365
            if (60 <= day_of_year <= 90) or (150 <= day_of_year <= 180):
                seasonal_mult = 3.0
        elif pattern == "holiday_spikes":
            # November-December spike (day ~120-180)
            day_of_year = day_index % 365
            if 120 <= day_of_year <= 180:
                seasonal_mult = 2.5
        elif pattern == "weekday_heavy":
            if is_weekend:
                seasonal_mult = 0.5

        # Random variation
        noise = self.rng.gauss(1.0, 0.2)  # 20% CV
        noise = max(0.3, min(2.0, noise))  # Clamp

        # Occasional demand spikes
        spike_mult = 1.0
        if self.rng.random() < product["spike_prob"]:
            spike_mult = product["spike_multiplier"]

        demand = base * weekend_mult * seasonal_mult * noise * spike_mult
        return max(0, int(round(demand)))

    def _get_current_stock(self, product_id: int) -> int:
        """Get current stock level for a product."""
        query = "SELECT quantity FROM products WHERE product_id = %s"
        result = self._execute(query, (product_id,), fetch=True)
        return result[0]["quantity"] if result else 0

    def _update_stock(self, product_id: int, delta: int):
        """Update product stock."""
        query = "UPDATE products SET quantity = quantity + %s WHERE product_id = %s"
        self._execute(query, (delta, product_id))

    def seed_sales_and_purchases(self, product_ids: List[int], supplier_ids: List[int]):
        """Generate ~180 days of historical sales and corresponding purchases."""
        print(f"\n[INFO] Generating {self.days_back} days of historical sales & purchases...")

        end_date = date.today() - timedelta(days=1)  # Yesterday
        start_date = end_date - timedelta(days=self.days_back - 1)

        # Track stock levels for each product
        current_stock = {}
        for pid in product_ids:
            current_stock[pid] = self._get_current_stock(pid)

        # Map product_id to product definition
        product_map = {pid: self.demo_products[i] for i, pid in enumerate(product_ids)}

        # Track when we need to reorder (for purchase generation)
        last_purchase_day = {pid: -999 for pid in product_ids}

        sales_count = 0
        sale_items_count = 0
        purchases_count = 0
        purchase_items_count = 0

        for day_idx in range(self.days_back):
            current_date = start_date + timedelta(days=day_idx)

            # Generate sales for each product
            daily_sales = []  # List of (product_id, quantity, unit_price)

            for pid in product_ids:
                product = product_map[pid]
                demand = self._generate_daily_demand(product, current_date, day_idx)

                if demand > 0 and current_stock[pid] >= demand:
                    # Can fulfill full demand
                    qty = demand
                elif demand > 0 and current_stock[pid] > 0:
                    # Partial fulfillment
                    qty = current_stock[pid]
                else:
                    qty = 0

                if qty > 0:
                    daily_sales.append((pid, qty, product["price"]))
                    current_stock[pid] -= qty

            # Create sales records (can have multiple sales per day)
            if daily_sales:
                # Group into 1-3 sales transactions per day
                self.rng.shuffle(daily_sales)
                num_transactions = self.rng.randint(1, min(3, len(daily_sales)))

                for t in range(num_transactions):
                    # Distribute items across transactions
                    items_for_tx = daily_sales[t::num_transactions]
                    if not items_for_tx:
                        continue

                    customer_name = f"Customer_{self.rng.randint(1000, 9999)}"
                    total_amount = sum(qty * price for _, qty, price in items_for_tx)

                    # Insert sale
                    query = """
                        INSERT INTO sales (customer_name, total_amount, sale_date)
                        VALUES (%s, %s, %s)
                    """
                    sale_datetime = datetime.combine(
                        current_date,
                        datetime.min.time().replace(
                            hour=self.rng.randint(9, 20),
                            minute=self.rng.randint(0, 59),
                        ),
                    )
                    sale_id = self._execute(
                        query, (customer_name, total_amount, sale_datetime)
                    )

                    if sale_id:
                        self.inserted["sales"].append(sale_id)
                        sales_count += 1

                        # Insert sale items
                        for pid, qty, price in items_for_tx:
                            subtotal = qty * price
                            query = """
                                INSERT INTO sale_items
                                (sale_id, product_id, quantity, unit_price, subtotal)
                                VALUES (%s, %s, %s, %s, %s)
                            """
                            self._execute(query, (sale_id, pid, qty, price, subtotal))
                            self.inserted["sale_items"].append(
                                self.cursor.lastrowid if not self.dry_run else 0
                            )
                            sale_items_count += 1

            # Generate purchases (restocking) - check if any product needs reorder
            for pid in product_ids:
                product = product_map[pid]
                reorder_level = product["reorder_level"]

                # Check if stock is at or below reorder level
                # and we haven't purchased recently (min 7 days between purchases)
                if (
                    current_stock[pid] <= reorder_level
                    and day_idx - last_purchase_day[pid] >= 7
                ):
                    # Determine purchase quantity (order up to 2-3x reorder level)
                    target_stock = reorder_level * self.rng.randint(2, 4)
                    purchase_qty = target_stock - current_stock[pid]
                    purchase_qty = max(purchase_qty, reorder_level)  # At least reorder level

                    supplier_idx = product["supplier_idx"]
                    supplier_id = supplier_ids[supplier_idx]

                    # Unit cost is typically 50-70% of retail price
                    unit_cost = round(product["price"] * self.rng.uniform(0.45, 0.65), 2)
                    subtotal = purchase_qty * unit_cost

                    # Insert purchase
                    query = """
                        INSERT INTO purchases (supplier_id, total_amount, purchase_date)
                        VALUES (%s, %s, %s)
                    """
                    purchase_datetime = datetime.combine(
                        current_date,
                        datetime.min.time().replace(
                            hour=self.rng.randint(9, 16),
                            minute=self.rng.randint(0, 59),
                        ),
                    )
                    purchase_id = self._execute(
                        query, (supplier_id, subtotal, purchase_datetime)
                    )

                    if purchase_id:
                        self.inserted["purchases"].append(purchase_id)
                        purchases_count += 1

                        # Insert purchase item
                        query = """
                            INSERT INTO purchase_items
                            (purchase_id, product_id, quantity, unit_cost, subtotal)
                            VALUES (%s, %s, %s, %s, %s)
                        """
                        self._execute(query, (purchase_id, pid, purchase_qty, unit_cost, subtotal))
                        self.inserted["purchase_items"].append(
                            self.cursor.lastrowid if not self.dry_run else 0
                        )
                        purchase_items_count += 1

                        # Update stock
                        current_stock[pid] += purchase_qty
                        last_purchase_day[pid] = day_idx

        # Final stock update in database
        if not self.dry_run:
            for pid, stock in current_stock.items():
                query = "UPDATE products SET quantity = %s WHERE product_id = %s"
                self._execute(query, (stock, pid))

        print(f"\n  Summary for {self.days_back} days:")
        print(f"    Sales transactions: {sales_count}")
        print(f"    Sale items: {sale_items_count}")
        print(f"    Purchases: {purchases_count}")
        print(f"    Purchase items: {purchase_items_count}")

    def run(self) -> bool:
        """Run the complete seeding process."""
        print("=" * 70)
        print("DEMO DATA SEEDER - AI Inventory Intelligence")
        print("=" * 70)
        print(f"Mode: {'DRY-RUN' if self.dry_run else 'APPLY'}")
        print(f"Seed: {self.seed}")
        print(f"Historical days: {self.days_back}")
        print(f"Demo products: {len(self.demo_products)}")
        print(f"Demo suppliers: {len(self.demo_suppliers)}")

        # Safety check
        if not self._verify_db_safety():
            return False

        # Connect
        if not self.connect():
            return False

        try:
            if not self.dry_run:
                self.conn.autocommit = False

            # Check idempotency
            if self._check_existing_demo_data():
                if not self.dry_run:
                    print("[INFO] Demo data already exists. Use a different seed or clean first.")
                return True

            # Seed in order: suppliers -> products -> sales/purchases
            supplier_ids = self.seed_suppliers()
            if not supplier_ids:
                print("[ERROR] No suppliers inserted. Aborting.")
                return False

            product_ids = self.seed_products(supplier_ids)
            if not product_ids:
                print("[ERROR] No products inserted. Aborting.")
                return False

            self.seed_sales_and_purchases(product_ids, supplier_ids)

            if not self.dry_run:
                self.conn.commit()
                print("\n[SUCCESS] All changes committed successfully!")
            else:
                print("\n[INFO] DRY-RUN complete. No changes made.")
                print("   Run with --apply to insert data.")

            self._print_summary()
            return True

        except Exception as e:
            if not self.dry_run:
                self.conn.rollback()
                print(f"\n[ERROR] Error occurred. Transaction rolled back: {e}")
            else:
                print(f"\n[ERROR] Error in dry-run: {e}")
            return False

        finally:
            if not self.dry_run:
                self.conn.autocommit = True
            self.close()

    def _print_summary(self):
        """Print summary of inserted records."""
        print("\n" + "=" * 70)
        print("SEEDING SUMMARY")
        print("=" * 70)
        for table, ids in self.inserted.items():
            print(f"  {table:20s}: {len(ids)} records")
        print("=" * 70)


def main():
    parser = argparse.ArgumentParser(
        description="Seed synthetic demo data for ML pipeline testing",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Dry-run (default, safe)
  python scripts/seed_demo_data.py

  # Apply to test database (requires ALLOW_DEMO_DATA_SEED=true)
  ALLOW_DEMO_DATA_SEED=true python scripts/seed_demo_data.py --apply

  # Custom seed and days
  python scripts/seed_demo_data.py --seed 123 --days 365 --apply

  # Verify target database before applying
  ALLOW_DEMO_DATA_SEED=true python scripts/seed_demo_data.py --apply --confirm-db
        """,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually insert data (default is dry-run)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry-run mode (default)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Random seed for reproducibility (default: {DEFAULT_SEED})",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=180,
        help="Days of historical data to generate (default: 180)",
    )
    parser.add_argument(
        "--confirm-db",
        action="store_true",
        help="Confirm target database (required for --apply)",
    )

    args = parser.parse_args()

    # Default to dry-run unless --apply is explicitly given
    dry_run = not args.apply

    if args.apply and not args.confirm_db:
        print("❌ ERROR: --apply requires --confirm-db flag")
        print("   This confirms you have verified the target database.")
        sys.exit(1)

    seeder = DemoDataSeeder(
        seed=args.seed,
        dry_run=dry_run,
        days_back=args.days,
        confirm_db=args.confirm_db,
    )

    success = seeder.run()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()