"""
XGBoost model training for disease outbreak prediction.
Run: python training/train_model.py
"""
import os
import sys
import warnings

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler
from xgboost import XGBClassifier

warnings.filterwarnings("ignore")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from preprocessing.merge_datasets import merge_datasets
from training.evaluate_model import evaluate_classifier, get_feature_importance
from utils.paths import (
    DISEASE_MODEL_PATH,
    FEATURE_COLUMNS_PATH,
    FEATURE_IMPORTANCE_PATH,
    HOTSPOT_MODEL_PATH,
    LABEL_ENCODERS_PATH,
    METRICS_PATH,
    MODELS_DIR,
    OUTBREAK_MODEL_PATH,
    SCALER_PATH,
    SEVERITY_MODEL_PATH,
    ensure_dirs,
)

NUMERIC_FEATURES = [
    "temperature", "humidity", "rainfall", "wind_speed",
    "aqi", "pm25", "pm10",
    "water_quality_index", "ph", "turbidity",
    "flood_risk", "water_level_m",
    "population", "area_sq_km", "urbanization_rate",
    "hospitals", "beds", "doctors", "healthcare_index",
    "population_density", "healthcare_availability_score",
    "month",
]

CATEGORICAL_FEATURES = ["season", "rainfall_category", "temperature_category", "aqi_level"]


def prepare_features(df):
    df = df.copy()
    label_encoders = {}

    for col in CATEGORICAL_FEATURES:
        if col not in df.columns:
            df[col] = "Unknown"
        le = LabelEncoder()
        df[col] = le.fit_transform(df[col].astype(str))
        label_encoders[col] = le

    feature_cols = []
    for col in NUMERIC_FEATURES + CATEGORICAL_FEATURES:
        if col in df.columns:
            feature_cols.append(col)
        else:
            df[col] = 0

    X = df[feature_cols].fillna(0)
    return X, feature_cols, label_encoders


def train_xgb(X_train, y_train, task="classification", num_class=None):
    model = XGBClassifier(
        objective="binary:logistic" if task == "binary" else "multi:softprob",
        eval_metric="logloss",
        use_label_encoder=False,
        random_state=42,
        n_jobs=-1,
        num_class=num_class if task != "binary" else None,
    )
    param_grid = {
        "n_estimators": [100, 200],
        "max_depth": [4, 6],
        "learning_rate": [0.05, 0.1],
    }
    cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)
    grid = GridSearchCV(model, param_grid, cv=cv, scoring="f1_weighted", n_jobs=-1, error_score="raise")
    try:
        grid.fit(X_train, y_train)
    except Exception as e:
        print(f"      GridSearchCV failed: {e}. Falling back to default params.")
        model.fit(X_train, y_train)
        return model, {}, 0.0
    return grid.best_estimator_, grid.best_params_, grid.best_score_


def train_all_models():
    ensure_dirs()
    print("=" * 60)
    print("DISEASE OUTBREAK PREDICTION — XGBOOST TRAINING PIPELINE")
    print("=" * 60)

    print("\n[1/6] Merging datasets...")
    df = merge_datasets(save=True)
    print(f"      Final dataset shape: {df.shape}")

    print("\n[2/6] Preparing features...")
    X, feature_cols, label_encoders = prepare_features(df)
    scaler = StandardScaler()
    X_scaled = pd.DataFrame(scaler.fit_transform(X), columns=feature_cols)

    metrics_all = {}
    importance_all = {}

    targets = {
        "disease": ("disease_name", DISEASE_MODEL_PATH, "classification"),
        "outbreak": ("is_outbreak", OUTBREAK_MODEL_PATH, "binary"),
        "severity": ("severity", SEVERITY_MODEL_PATH, "classification"),
        "hotspot": ("is_hotspot", HOTSPOT_MODEL_PATH, "binary"),
    }

    for step, (name, (target_col, model_path, task)) in enumerate(targets.items(), start=3):
        print(f"\n[{step}/6] Training {name} model...")
        y_raw = df[target_col].astype(str)
        le_target = LabelEncoder()
        y = le_target.fit_transform(y_raw)

        unique_classes = np.unique(y)
        stratify_y = y if task == "binary" else (y if len(unique_classes) > 1 else None)

        # Ensure minimum samples per class for stratified split
        min_count = min(np.bincount(y)) if task == "binary" else min(np.bincount(y))
        test_size = 0.2 if min_count >= 5 else 0.1

        X_train, X_test, y_train, y_test = train_test_split(
            X_scaled, y, test_size=test_size, random_state=42, stratify=stratify_y
        )

        model, best_params, cv_score = train_xgb(
            X_train, y_train, task=task,
            num_class=len(le_target.classes_) if task != "binary" else None
        )
        y_pred = model.predict(X_test)

        y_proba = None
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(X_test)
            y_proba = proba[:, 1] if proba.shape[1] == 2 else proba

        eval_metrics = evaluate_classifier(y_test, y_pred, y_proba)
        eval_metrics["cv_f1_weighted"] = round(float(cv_score), 4)
        eval_metrics["best_params"] = best_params
        metrics_all[name] = eval_metrics
        importance_all[name] = get_feature_importance(model, feature_cols)

        joblib.dump(model, model_path)
        label_encoders[f"target_{name}"] = le_target
        print(f"      Saved: {model_path}")
        print(f"      Accuracy: {eval_metrics['accuracy']}, F1: {eval_metrics['f1_score']}")

    print("\n[6/6] Saving artifacts...")
    joblib.dump(feature_cols, FEATURE_COLUMNS_PATH)
    joblib.dump(label_encoders, LABEL_ENCODERS_PATH)
    joblib.dump(scaler, SCALER_PATH)
    joblib.dump(metrics_all, METRICS_PATH)
    joblib.dump(importance_all, FEATURE_IMPORTANCE_PATH)

    print("\nTraining complete!")
    print(f"Models saved in: {MODELS_DIR}")
    return metrics_all


if __name__ == "__main__":
    train_all_models()
