"""
Merge all preprocessed datasets into a single training dataset.
"""
import os

from utils.paths import FINAL_DATASET_PATH, ensure_dirs
from preprocessing.dataset_loader import load_all_datasets
from preprocessing.preprocessing import preprocess_dataframe
from preprocessing.feature_engineering import engineer_features


def merge_datasets(save=True):
    """Load, preprocess, merge, and feature-engineer all datasets."""
    raw = load_all_datasets()

    weather = preprocess_dataframe(
        raw["weather"], outlier_cols=["temperature", "rainfall", "humidity"]
    )
    disease = preprocess_dataframe(
        raw["disease_history"], outlier_cols=["cases", "deaths"]
    )
    population = preprocess_dataframe(raw["population"])
    air_quality = preprocess_dataframe(raw["air_quality"], outlier_cols=["aqi"])
    water = preprocess_dataframe(raw["water_quality"])
    flood = preprocess_dataframe(raw["flood"], outlier_cols=["flood_risk"])
    healthcare = preprocess_dataframe(raw["healthcare"])

    merge_keys = ["district", "state", "date"]
    merged = disease.copy()
    for name, df in [
        ("weather", weather),
        ("air_quality", air_quality),
        ("water_quality", water),
        ("flood", flood),
    ]:
        cols = [c for c in df.columns if c not in ("_source_note",) or True]
        df = df.drop(columns=[c for c in df.columns if c.startswith("_")], errors="ignore")
        merged = merged.merge(
            df,
            on=merge_keys,
            how="left",
            suffixes=("", f"_{name}"),
        )

    pop_cols = [c for c in population.columns if not c.startswith("_")]
    merged = merged.merge(
        population[pop_cols],
        on=["district", "state"],
        how="left",
    )

    hc_cols = [c for c in healthcare.columns if not c.startswith("_")]
    merged = merged.merge(
        healthcare[hc_cols],
        on=["district", "state"],
        how="left",
    )

    merged = engineer_features(merged)

    if save:
        ensure_dirs()
        os.makedirs(os.path.dirname(FINAL_DATASET_PATH), exist_ok=True)
        merged.to_csv(FINAL_DATASET_PATH, index=False)

    return merged


if __name__ == "__main__":
    df = merge_datasets(save=True)
    print(f"Merged dataset saved: {FINAL_DATASET_PATH}")
    print(f"Shape: {df.shape}")
