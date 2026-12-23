"""
Feature engineering for disease outbreak prediction.
"""
import pandas as pd
import numpy as np


def get_season(month):
    if month in (12, 1, 2):
        return "Winter"
    if month in (3, 4, 5):
        return "Summer"
    if month in (6, 7, 8, 9):
        return "Monsoon"
    return "Post-Monsoon"


def categorize_rainfall(mm):
    if mm < 20:
        return "Dry"
    if mm < 80:
        return "Moderate"
    if mm < 150:
        return "Heavy"
    return "Extreme"


def categorize_temperature(temp):
    if temp < 20:
        return "Cool"
    if temp < 28:
        return "Mild"
    if temp < 35:
        return "Warm"
    return "Hot"


def categorize_aqi(aqi):
    if aqi <= 50:
        return "Good"
    if aqi <= 100:
        return "Moderate"
    if aqi <= 200:
        return "Unhealthy"
    if aqi <= 300:
        return "Very Unhealthy"
    return "Hazardous"


def compute_population_density(population, area_sq_km):
    if area_sq_km and area_sq_km > 0:
        return population / area_sq_km
    return np.nan


def compute_healthcare_score(row):
    """Composite healthcare availability score (0-100)."""
    index = row.get("healthcare_index", 50)
    hospitals = row.get("hospitals", 10)
    beds = row.get("beds", 100)
    doctors = row.get("doctors", 50)
    pop = max(row.get("population", 1), 1)
    bed_ratio = min(beds / pop * 10000, 50)
    doctor_ratio = min(doctors / pop * 10000, 30)
    hospital_ratio = min(hospitals / pop * 100000, 20)
    return round(min(100, index * 0.5 + bed_ratio * 0.2 + doctor_ratio * 0.2 + hospital_ratio * 0.1), 1)


def derive_targets(df):
    """Create ML target columns from merged features."""
    df = df.copy()
    cases = df.get("cases", pd.Series(0, index=df.index)).fillna(0)
    pop = df.get("population", pd.Series(1_000_000, index=df.index)).fillna(1_000_000)
    case_rate = cases / pop * 100_000

    df["outbreak_probability"] = np.clip(case_rate / 50, 0, 1)
    df["is_outbreak"] = (df["outbreak_probability"] >= 0.5).astype(int)

    df["severity"] = pd.cut(
        case_rate,
        bins=[-1, 5, 15, 30, np.inf],
        labels=["Low", "Moderate", "High", "Severe"],
    ).astype(str)

    df["is_hotspot"] = ((case_rate >= 20) | (df.get("flood_risk", 0) >= 0.6)).astype(int)

    if "disease_name" not in df.columns:
        df["disease_name"] = "Dengue"

    risk_score = (
        df.get("outbreak_probability", 0) * 0.4
        + (df.get("aqi", 100) / 500) * 0.15
        + df.get("flood_risk", 0) * 0.2
        + (1 - df.get("healthcare_availability_score", 50) / 100) * 0.25
    )
    df["risk_level"] = pd.cut(
        risk_score,
        bins=[-0.01, 0.35, 0.7, 1.01],
        labels=["Low", "Medium", "High"],
    ).astype(str)

    return df


def engineer_features(df):
    """Generate derived features for model training and inference."""
    df = df.copy()

    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df["month"] = df["date"].dt.month
        df["year"] = df["date"].dt.year
        df["month_year"] = df["date"].dt.to_period("M").astype(str)
        df["season"] = df["month"].apply(get_season)
    else:
        df["month"] = 6
        df["year"] = 2024
        df["month_year"] = "2024-06"
        df["season"] = "Monsoon"

    if "rainfall" in df.columns:
        df["rainfall_category"] = df["rainfall"].apply(categorize_rainfall)
    if "temperature" in df.columns:
        df["temperature_category"] = df["temperature"].apply(categorize_temperature)
    if "aqi" in df.columns:
        df["aqi_level"] = df["aqi"].apply(categorize_aqi)

    if "population" in df.columns and "area_sq_km" in df.columns:
        df["population_density"] = df.apply(
            lambda r: compute_population_density(r["population"], r.get("area_sq_km")), axis=1
        )
    elif "population" in df.columns:
        df["population_density"] = df["population"] / 500

    if "healthcare_index" in df.columns:
        df["healthcare_availability_score"] = df.apply(compute_healthcare_score, axis=1)

    return derive_targets(df)
