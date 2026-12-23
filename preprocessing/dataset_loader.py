"""
Load public datasets from datasets/ directory.
If placeholder files are missing, sample data is generated automatically.
"""
import os
import numpy as np
import pandas as pd

from utils.paths import DATASETS_DIR, ensure_dirs
from utils.constants import DATASET_FILES, DISTRICTS, DISEASES, PLACEHOLDER_NOTE


def _generate_sample_weather(months=24):
    rows = []
    rng = np.random.default_rng(42)
    for year in [2020, 2021, 2022, 2023, 2024]:
        for month in range(1, 13):
            if year == 2024 and month > 6:
                break
            for loc in DISTRICTS:
                temp_base = 22 if month in (12, 1, 2) else 28 if month in (3, 4, 5) else 32 if month in (6, 7, 8, 9) else 26
                rows.append({
                    "district": loc["district"],
                    "state": loc["state"],
                    "date": f"{year}-{month:02d}-15",
                    "temperature": round(rng.normal(temp_base, 3), 1),
                    "humidity": round(rng.uniform(55, 98), 1),
                    "rainfall": round(rng.exponential(15) if month not in (6, 7, 8, 9) else rng.exponential(80), 1),
                    "wind_speed": round(rng.uniform(2, 25), 1),
                    "_source_note": PLACEHOLDER_NOTE,
                })
    return pd.DataFrame(rows)


def _generate_sample_disease_history(months=24):
    rows = []
    rng = np.random.default_rng(43)
    for year in [2023, 2024]:
        for month in range(1, 13):
            if year == 2024 and month > 6:
                break
            for loc in DISTRICTS:
                disease = rng.choice(DISEASES)
                hot_months = [6, 7, 8, 9]
                month_factor = 2.5 if month in hot_months else 1.0
                cases = int(rng.gamma(2, 40) * month_factor)
                cases = max(cases, 0)
                rows.append({
                    "district": loc["district"],
                    "state": loc["state"],
                    "date": f"{year}-{month:02d}-15",
                    "disease_name": disease,
                    "cases": cases,
                    "deaths": max(0, int(cases * rng.uniform(0, 0.05))),
                    "recovered": max(0, cases - int(cases * rng.uniform(0, 0.1))),
                    "_source_note": PLACEHOLDER_NOTE,
                })
    return pd.DataFrame(rows)


def _generate_sample_population():
    rows = []
    rng = np.random.default_rng(44)
    for loc in DISTRICTS:
        pop = int(rng.uniform(50_000, 500_000))
        area = rng.uniform(50, 500)
        rows.append({
            "district": loc["district"],
            "state": loc["state"],
            "population": pop,
            "area_sq_km": round(area, 1),
            "urbanization_rate": round(rng.uniform(0.3, 0.95), 2),
            "_source_note": PLACEHOLDER_NOTE,
        })
    return pd.DataFrame(rows)


def _generate_sample_air_quality(months=24):
    rows = []
    rng = np.random.default_rng(45)
    for year in [2020, 2021, 2022, 2023, 2024]:
        for month in range(1, 13):
            if year == 2024 and month > 6:
                break
            for loc in DISTRICTS:
                aqi_base = 120 if month in (10, 11, 12, 1) else 80
                rows.append({
                    "district": loc["district"],
                    "state": loc["state"],
                    "date": f"{year}-{month:02d}-15",
                    "aqi": int(rng.normal(aqi_base, 30)),
                    "pm25": round(rng.gamma(2, 15), 1),
                    "pm10": round(rng.gamma(2, 25), 1),
                    "_source_note": PLACEHOLDER_NOTE,
                })
    return pd.DataFrame(rows)


def _generate_sample_water_quality(months=24):
    rows = []
    rng = np.random.default_rng(46)
    for year in [2020, 2021, 2022, 2023, 2024]:
        for month in range(1, 13):
            if year == 2024 and month > 6:
                break
            for loc in DISTRICTS:
                rows.append({
                    "district": loc["district"],
                    "state": loc["state"],
                    "date": f"{year}-{month:02d}-15",
                    "water_quality_index": round(rng.beta(8, 2) * 100, 1),
                    "ph": round(rng.normal(7.2, 0.4), 2),
                    "turbidity": round(rng.gamma(2, 2), 2),
                    "_source_note": PLACEHOLDER_NOTE,
                })
    return pd.DataFrame(rows)


def _generate_sample_flood(months=24):
    rows = []
    rng = np.random.default_rng(47)
    for year in [2020, 2021, 2022, 2023, 2024]:
        for month in range(1, 13):
            if year == 2024 and month > 6:
                break
            for loc in DISTRICTS:
                flood_base = 0.7 if month in (7, 8, 9) else 0.2
                rows.append({
                    "district": loc["district"],
                    "state": loc["state"],
                    "date": f"{year}-{month:02d}-15",
                    "flood_risk": round(rng.beta(2, 5) * flood_base + rng.uniform(0, 0.2), 2),
                    "water_level_m": round(rng.gamma(2, 1.5), 2),
                    "_source_note": PLACEHOLDER_NOTE,
                })
    return pd.DataFrame(rows)


def _generate_sample_healthcare():
    rows = []
    rng = np.random.default_rng(48)
    for loc in DISTRICTS:
        rows.append({
            "district": loc["district"],
            "state": loc["state"],
            "hospitals": int(rng.integers(5, 120)),
            "beds": int(rng.integers(200, 8000)),
            "doctors": int(rng.integers(50, 2000)),
            "healthcare_index": round(rng.uniform(45, 95), 1),
            "_source_note": PLACEHOLDER_NOTE,
        })
    return pd.DataFrame(rows)


GENERATORS = {
    "weather": _generate_sample_weather,
    "disease_history": _generate_sample_disease_history,
    "population": _generate_sample_population,
    "air_quality": _generate_sample_air_quality,
    "water_quality": _generate_sample_water_quality,
    "flood": _generate_sample_flood,
    "healthcare": _generate_sample_healthcare,
}


def _ensure_dataset(name, filename):
    """Load CSV or generate and save placeholder sample data."""
    ensure_dirs()
    path = os.path.join(DATASETS_DIR, filename)
    if os.path.exists(path):
        df = pd.read_csv(path)
        if len(df) >= 10:
            return df
    df = GENERATORS[name]()
    df.to_csv(path, index=False)
    return df


def load_all_datasets():
    """Load all seven public datasets."""
    datasets = {}
    for name, filename in DATASET_FILES.items():
        datasets[name] = _ensure_dataset(name, filename)
    return datasets


def get_dataset_info():
    """Return metadata about loaded datasets for the API."""
    info = []
    for name, filename in DATASET_FILES.items():
        path = os.path.join(DATASETS_DIR, filename)
        if os.path.exists(path):
            df = pd.read_csv(path)
            info.append({
                "name": name,
                "file": filename,
                "rows": len(df),
                "columns": list(df.columns),
                "is_placeholder": "_source_note" in df.columns,
                "note": PLACEHOLDER_NOTE if "_source_note" in df.columns else "Real dataset",
            })
        else:
            info.append({
                "name": name,
                "file": filename,
                "rows": 0,
                "columns": [],
                "is_placeholder": True,
                "note": PLACEHOLDER_NOTE,
            })
    return info
