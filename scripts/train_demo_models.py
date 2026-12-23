#!/usr/bin/env python3
"""
ML Training Workflow for Demo Data

This script trains ML models for demo products after data seeding.
It uses the actual ML data preparation and training code to ensure
consistency with the production pipeline.

Usage:
  python scripts/train_demo_models.py [--product-id ID] [--horizon 30] [--days-back 365]
"""

import os
import sys
import argparse
from datetime import datetime, timezone
from typing import List, Dict, Optional

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

from src.ml.demand_forecasting import DemandForecaster
from src.ml.data_preparation import get_products_with_sales, get_product_sales_history
from src.ml.model_persistence import list_saved_models
from src.database import Database


DEMO_PREFIX = "DEMO_"


def get_demo_products_with_sales(min_sales: int = 1) -> List[Dict]:
    """Get demo products that have sales history."""
    products = get_products_with_sales(min_sales=min_sales)
    # Filter for demo products only
    demo_products = [p for p in products if p.get('name', '').startswith(DEMO_PREFIX)]
    return demo_products


def check_product_training_eligibility(product_id: int, min_history_days: int = 14) -> Dict:
    """Check if a product has sufficient history for ML training."""
    df = get_product_sales_history(product_id, days_back=365)

    if df.empty:
        return {
            'eligible': False,
            'reason': 'No sales history',
            'history_days': 0,
            'total_sales': 0
        }

    history_days = (df['date'].max() - df['date'].min()).days + 1
    total_sales = df['quantity_sold'].sum()

    if history_days < min_history_days:
        return {
            'eligible': False,
            'reason': f'Insufficient history ({history_days} days, need {min_history_days})',
            'history_days': history_days,
            'total_sales': int(total_sales)
        }

    # Check if enough unique days with sales
    unique_days_with_sales = len(df[df['quantity_sold'] > 0])
    if unique_days_with_sales < min_history_days:
        return {
            'eligible': False,
            'reason': f'Insufficient active sales days ({unique_days_with_sales}, need {min_history_days})',
            'history_days': history_days,
            'total_sales': int(total_sales)
        }

    return {
        'eligible': True,
        'reason': 'Sufficient history for training',
        'history_days': history_days,
        'total_sales': int(total_sales),
        'unique_days_with_sales': unique_days_with_sales
    }


def train_demo_models(
    product_ids: Optional[List[int]] = None,
    horizon: int = 30,
    days_back: int = 365,
    min_history_days: int = 14
) -> Dict:
    """
    Train ML models for demo products.

    Args:
        product_ids: Specific product IDs to train. If None, trains all eligible demo products.
        horizon: Forecast horizon for training.
        days_back: Days of history to use for training.
        min_history_days: Minimum days of history required.

    Returns:
        Dictionary with training results and summary.
    """
    print("=" * 70)
    print("DEMO ML MODEL TRAINING")
    print("=" * 70)
    print(f"Forecast horizon: {horizon} days")
    print(f"History window: {days_back} days")
    print(f"Min history days: {min_history_days}")
    print()

    forecaster = DemandForecaster()

    # Get demo products
    if product_ids is None:
        demo_products = get_demo_products_with_sales(min_sales=1)
        product_ids = [p['product_id'] for p in demo_products]
        print(f"[INFO] Found {len(product_ids)} demo products with sales history")
    else:
        print(f"[INFO] Training specific products: {product_ids}")

    if not product_ids:
        print("[WARN] No demo products found with sales history")
        return {
            'success': False,
            'error': 'No demo products with sales history found',
            'trained': [],
            'failed': [],
            'skipped': []
        }

    results = {
        'started_at': datetime.now(timezone.utc).isoformat(),
        'trained': [],
        'failed': [],
        'skipped': [],
        'summary': {}
    }

    for product_id in product_ids:
        # Check eligibility
        eligibility = check_product_training_eligibility(product_id, min_history_days)

        if not eligibility['eligible']:
            print(f"  [SKIP] Product #{product_id}: {eligibility['reason']}")
            results['skipped'].append({
                'product_id': product_id,
                'reason': eligibility['reason'],
                'history_days': eligibility.get('history_days', 0)
            })
            continue

        print(f"  [TRAIN] Product #{product_id} (history: {eligibility['history_days']} days, "
              f"total sales: {eligibility['total_sales']})...")

        try:
            result = forecaster.train_product_model(product_id, days_back)

            if result.get('success'):
                print(f"    [OK] Success: {result['best_model']} "
                      f"(CV MAE: {result['cv_scores'].get('mae_mean', 'N/A'):.4f}, "
                      f"Test MAE: {result['test_metrics'].get('mae', 'N/A'):.4f})")
                results['trained'].append({
                    'product_id': product_id,
                    'model_name': result['best_model'],
                    'cv_scores': result['cv_scores'],
                    'test_metrics': result['test_metrics'],
                    'model_path': result.get('model_path'),
                    'history_days': eligibility['history_days']
                })
            else:
                print(f"    [FAIL] Failed: {result.get('error', 'Unknown error')}")
                results['failed'].append({
                    'product_id': product_id,
                    'error': result.get('error', 'Unknown error'),
                    'history_days': eligibility['history_days']
                })

        except Exception as e:
            print(f"    [FAIL] Exception: {e}")
            results['failed'].append({
                'product_id': product_id,
                'error': str(e),
                'history_days': eligibility['history_days']
            })

    results['completed_at'] = datetime.now(timezone.utc).isoformat()
    results['summary'] = {
        'total_products': len(product_ids),
        'trained': len(results['trained']),
        'failed': len(results['failed']),
        'skipped': len(results['skipped'])
    }

    # Print summary
    print()
    print("=" * 70)
    print("TRAINING SUMMARY")
    print("=" * 70)
    print(f"  Total products:   {results['summary']['total_products']}")
    print(f"  Successfully trained: {results['summary']['trained']}")
    print(f"  Failed:           {results['summary']['failed']}")
    print(f"  Skipped:          {results['summary']['skipped']}")
    print("=" * 70)

    # Print details of trained models
    if results['trained']:
        print("\nTRAINED MODELS:")
        for m in results['trained']:
            mae = m['test_metrics'].get('mae', 'N/A')
            rmse = m['test_metrics'].get('rmse', 'N/A')
            wape = m['test_metrics'].get('wape', 'N/A')
            print(f"  Product #{m['product_id']}: {m['model_name']} | "
                  f"Test MAE={mae:.4f} RMSE={rmse:.4f} WAPE={wape:.4f}% | "
                  f"CV MAE={m['cv_scores'].get('mae_mean', 'N/A'):.4f}")

    if results['failed']:
        print("\nFAILED:")
        for m in results['failed']:
            print(f"  Product #{m['product_id']}: {m['error']}")

    if results['skipped']:
        print("\nSKIPPED:")
        for m in results['skipped']:
            print(f"  Product #{m['product_id']}: {m['reason']} ({m.get('history_days', 0)} days)")

    return results


def verify_saved_models() -> Dict:
    """Verify that trained models can be loaded."""
    print("\n" + "=" * 70)
    print("MODEL VERIFICATION")
    print("=" * 70)

    models = list_saved_models()
    demo_models = [m for m in models if m.get('product_id') and
                   m.get('model_name')]

    # Filter for demo products by checking database
    db = Database()
    demo_product_ids = set()
    if demo_models:
        product_ids = [m['product_id'] for m in demo_models]
        placeholders = ','.join(['%s'] * len(product_ids))
        query = f"SELECT product_id FROM products WHERE product_id IN ({placeholders}) AND name LIKE %s"
        params = tuple(product_ids) + (f"{DEMO_PREFIX}%",)
        result = db.execute(query, params, fetch=True)
        if result:
            demo_product_ids = {r['product_id'] for r in result}

    verified_models = [m for m in demo_models if m['product_id'] in demo_product_ids]

    print(f"Total saved models: {len(models)}")
    print(f"Demo product models: {len(verified_models)}")

    verification_results = {
        'total_models': len(models),
        'demo_models': len(verified_models),
        'models': []
    }

    for model in verified_models:
        try:
            from src.ml.model_persistence import load_model, load_model_metadata
            loaded = load_model(model['product_id'], model['model_name'])
            metadata = load_model_metadata(model['product_id'], model['model_name'])

            if loaded and metadata:
                print(f"  [OK] Product #{model['product_id']} ({model['model_name']}): "
                      f"Load OK, saved at {metadata.get('saved_at', 'unknown')}")
                verification_results['models'].append({
                    'product_id': model['product_id'],
                    'model_name': model['model_name'],
                    'status': 'verified',
                    'saved_at': metadata.get('saved_at')
                })
            else:
                print(f"  [FAIL] Product #{model['product_id']} ({model['model_name']}): "
                      f"Load FAILED (model or metadata missing)")
                verification_results['models'].append({
                    'product_id': model['product_id'],
                    'model_name': model['model_name'],
                    'status': 'failed',
                    'error': 'Model or metadata not loadable'
                })
        except Exception as e:
            print(f"  [FAIL] Product #{model['product_id']} ({model['model_name']}): "
                  f"Load EXCEPTION: {e}")
            verification_results['models'].append({
                'product_id': model['product_id'],
                'model_name': model['model_name'],
                'status': 'error',
                'error': str(e)
            })

    print("=" * 70)
    return verification_results


def generate_forecasts_and_analysis(horizon: int = 30) -> Dict:
    """Generate forecasts, inventory risk analysis, and reorder recommendations for demo products."""
    print("\n" + "=" * 70)
    print("GENERATING FORECASTS & ANALYSIS")
    print("=" * 70)

    forecaster = DemandForecaster()
    from src.ml.inventory_optimization import InventoryOptimizer
    optimizer = InventoryOptimizer()

    demo_products = get_demo_products_with_sales(min_sales=0)
    product_ids = [p['product_id'] for p in demo_products]

    results = {
        'forecasts': {},
        'inventory_risk': {},
        'reorder_recommendations': {}
    }

    # Generate forecasts
    print("\n[INFO] Generating forecasts...")
    for pid in product_ids:
        forecast = forecaster.forecast_product(pid, horizon=horizon, use_recursive=True)
        results['forecasts'][pid] = {
            'success': forecast.get('success'),
            'model_used': forecast.get('model_used'),
            'total_predicted': forecast.get('summary', {}).get('total_predicted_demand', 0),
            'avg_daily': forecast.get('summary', {}).get('avg_daily_predicted', 0),
            'confidence': forecast.get('confidence'),
            'fallback': forecast.get('fallback_reason')
        }
        status = "[OK]" if forecast.get('success') else "[FAIL]"
        print(f"  {status} Product #{pid}: {forecast.get('model_used', 'N/A')} | "
              f"Total={results['forecasts'][pid]['total_predicted']:.1f} | "
              f"Conf={results['forecasts'][pid]['confidence']}")

    # Generate inventory risk analysis
    print("\n[INFO] Generating inventory risk analysis...")
    risk_result = optimizer.analyze_all_products(forecast_horizon=horizon)
    results['inventory_risk'] = risk_result

    successful = [p for p in risk_result['products'].values() if p.get('success')]
    high_risk = [p for p in successful if p['calculations']['risk_level'] in ['critical', 'high']]
    needs_reorder = [p for p in successful if p['recommendation']['needs_reorder']]

    print(f"  Analyzed: {len(risk_result['products'])} products")
    print(f"  With forecasts: {len(successful)}")
    print(f"  High risk (critical/high): {len(high_risk)}")
    print(f"  Needs reorder: {len(needs_reorder)}")

    for pid, p in risk_result['products'].items():
        if p.get('success'):
            r = p['calculations']
            print(f"  Product #{pid}: Risk={r['risk_level']}, "
                  f"DaysUntilStockout={r['days_until_stockout']}, "
                  f"ReorderQty={p['recommendation']['recommended_reorder_quantity']:.1f}")

    # Generate reorder recommendations
    print("\n[INFO] Generating reorder recommendations...")
    from src.ml.routes import get_reorder_recommendations
    import asyncio

    # Call the actual route function
    reorder_result = asyncio.run(get_reorder_recommendations(
        forecast_horizon=horizon,
        risk_levels="critical,high,medium,low",
        current_user={'role': 'Administrator'}  # Mock admin for script
    ))
    results['reorder_recommendations'] = reorder_result

    print(f"  Recommendations: {reorder_result['total_recommendations']}")
    for rec in reorder_result['recommendations'][:5]:  # Show first 5
        print(f"  Product #{rec['product_id']}: Qty={rec['recommended_quantity']:.1f}, "
              f"Cost={rec['estimated_cost']:.2f}, Risk={rec['risk_level']}")

    print("=" * 70)
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Train ML models for demo products",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Train all demo products
  python scripts/train_demo_models.py

  # Train specific product
  python scripts/train_demo_models.py --product-id 10

  # Custom training parameters
  python scripts/train_demo_models.py --horizon 30 --days-back 365 --min-history 14

  # Verify existing models
  python scripts/train_demo_models.py --verify-only

  # Full pipeline: train + verify + generate forecasts
  python scripts/train_demo_models.py --full-pipeline
        """,
    )

    parser.add_argument(
        "--product-id",
        type=int,
        help="Train specific product ID only",
    )
    parser.add_argument(
        "--horizon",
        type=int,
        default=30,
        help="Forecast horizon in days (default: 30)",
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=365,
        help="Days of history for training (default: 365)",
    )
    parser.add_argument(
        "--min-history",
        type=int,
        default=14,
        help="Minimum history days required (default: 14)",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Only verify existing models, don't train",
    )
    parser.add_argument(
        "--full-pipeline",
        action="store_true",
        help="Run full pipeline: train -> verify -> generate forecasts/analysis",
    )

    args = parser.parse_args()

    if args.verify_only:
        verify_saved_models()
        return

    # Prepare product IDs
    product_ids = [args.product_id] if args.product_id else None

    # Train models
    training_results = train_demo_models(
        product_ids=product_ids,
        horizon=args.horizon,
        days_back=args.days_back,
        min_history_days=args.min_history
    )

    if args.full_pipeline:
        # Verify saved models
        verify_saved_models()

        # Generate forecasts and analysis
        generate_forecasts_and_analysis(horizon=args.horizon)

    # Exit with error code if any training failed
    if training_results['failed']:
        sys.exit(1)


if __name__ == "__main__":
    main()