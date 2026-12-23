"""Central path configuration for the ML pipeline."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DATASETS_DIR = os.path.join(PROJECT_ROOT, "datasets")
MODELS_DIR = os.path.join(PROJECT_ROOT, "models")
PREPROCESSING_DIR = os.path.join(PROJECT_ROOT, "preprocessing")
TRAINING_DIR = os.path.join(PROJECT_ROOT, "training")

FINAL_DATASET_PATH = os.path.join(DATA_DIR, "final_training_dataset.csv")

DISEASE_MODEL_PATH = os.path.join(MODELS_DIR, "disease_model.pkl")
OUTBREAK_MODEL_PATH = os.path.join(MODELS_DIR, "outbreak_model.pkl")
SEVERITY_MODEL_PATH = os.path.join(MODELS_DIR, "severity_model.pkl")
HOTSPOT_MODEL_PATH = os.path.join(MODELS_DIR, "hotspot_model.pkl")
FEATURE_COLUMNS_PATH = os.path.join(MODELS_DIR, "feature_columns.pkl")
LABEL_ENCODERS_PATH = os.path.join(MODELS_DIR, "label_encoders.pkl")
SCALER_PATH = os.path.join(MODELS_DIR, "scaler.pkl")
METRICS_PATH = os.path.join(MODELS_DIR, "metrics.pkl")
FEATURE_IMPORTANCE_PATH = os.path.join(MODELS_DIR, "feature_importance.pkl")


def ensure_dirs():
    """Create required pipeline directories if they do not exist."""
    for path in (DATA_DIR, DATASETS_DIR, MODELS_DIR):
        os.makedirs(path, exist_ok=True)
