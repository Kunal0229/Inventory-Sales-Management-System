"""
Model Persistence Module for ML Pipeline
Handles saving and loading trained models
"""
import os
import json
import joblib
from datetime import datetime
from typing import Optional, Any
from pathlib import Path


DEFAULT_MODEL_DIR = os.getenv('ML_MODEL_PATH', './models')


def get_model_dir() -> Path:
    """Get model directory path"""
    path = Path(DEFAULT_MODEL_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_model_path(product_id: int, model_name: str) -> Path:
    """Get path for a specific product's model"""
    model_dir = get_model_dir()
    return model_dir / f"product_{product_id}_{model_name}.joblib"


def get_metadata_path(product_id: int, model_name: str) -> Path:
    """Get path for model metadata"""
    model_dir = get_model_dir()
    return model_dir / f"product_{product_id}_{model_name}_metadata.json"


def save_model(
    model: Any,
    product_id: int,
    model_name: str,
    model_dir: Optional[str] = None,
    metadata: Optional[dict] = None
) -> str:
    """
    Save trained model to disk with metadata
    Returns the model file path
    """
    if model_dir:
        path = Path(model_dir)
        path.mkdir(parents=True, exist_ok=True)
        model_path = path / f"product_{product_id}_{model_name}.joblib"
        metadata_path = path / f"product_{product_id}_{model_name}_metadata.json"
    else:
        model_path = get_model_path(product_id, model_name)
        metadata_path = get_metadata_path(product_id, model_name)

    # Save model
    joblib.dump(model, model_path)

    # Save metadata
    meta = {
        'product_id': product_id,
        'model_name': model_name,
        'saved_at': datetime.utcnow().isoformat(),
        'model_type': type(model).__name__,
        'sklearn_version': None,
    }

    # Try to get sklearn version
    try:
        import sklearn
        meta['sklearn_version'] = sklearn.__version__
    except:
        pass

    if metadata:
        meta.update(metadata)

    with open(metadata_path, 'w') as f:
        json.dump(meta, f, indent=2)

    return str(model_path)


def load_model(product_id: int, model_name: str, model_dir: Optional[str] = None) -> Optional[Any]:
    """
    Load trained model from disk
    Returns None if model not found
    """
    if model_dir:
        model_path = Path(model_dir) / f"product_{product_id}_{model_name}.joblib"
    else:
        model_path = get_model_path(product_id, model_name)

    if not model_path.exists():
        return None

    try:
        return joblib.load(model_path)
    except Exception:
        return None


def load_model_metadata(product_id: int, model_name: str, model_dir: Optional[str] = None) -> Optional[dict]:
    """Load model metadata"""
    if model_dir:
        metadata_path = Path(model_dir) / f"product_{product_id}_{model_name}_metadata.json"
    else:
        metadata_path = get_metadata_path(product_id, model_name)

    if not metadata_path.exists():
        return None

    try:
        with open(metadata_path, 'r') as f:
            return json.load(f)
    except Exception:
        return None


def list_saved_models(model_dir: Optional[str] = None) -> list[dict]:
    """List all saved models with metadata"""
    if model_dir:
        path = Path(model_dir)
    else:
        path = get_model_dir()

    models = []
    for model_file in path.glob("product_*_metadata.json"):
        try:
            with open(model_file, 'r') as f:
                meta = json.load(f)
                models.append(meta)
        except Exception:
            continue

    return models


def delete_model(product_id: int, model_name: str, model_dir: Optional[str] = None) -> bool:
    """Delete a saved model and its metadata"""
    if model_dir:
        model_path = Path(model_dir) / f"product_{product_id}_{model_name}.joblib"
        metadata_path = Path(model_dir) / f"product_{product_id}_{model_name}_metadata.json"
    else:
        model_path = get_model_path(product_id, model_name)
        metadata_path = get_metadata_path(product_id, model_name)

    deleted = False
    if model_path.exists():
        model_path.unlink()
        deleted = True
    if metadata_path.exists():
        metadata_path.unlink()
        deleted = True

    return deleted


def get_best_model_for_product(product_id: int, model_dir: Optional[str] = None) -> Optional[tuple[str, Any]]:
    """
    Find and load the best model for a product based on metadata
    Returns (model_name, model) or None
    """
    models = list_saved_models(model_dir)
    product_models = [m for m in models if m.get('product_id') == product_id]

    if not product_models:
        return None

    # For now, return the most recently saved
    product_models.sort(key=lambda x: x.get('saved_at', ''), reverse=True)
    best = product_models[0]
    model_name = best.get('model_name')

    model = load_model(product_id, model_name, model_dir)
    if model:
        return model_name, model

    return None