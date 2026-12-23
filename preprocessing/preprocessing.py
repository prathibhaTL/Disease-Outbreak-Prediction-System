"""
Data cleaning and preprocessing for disease outbreak datasets.
"""
import pandas as pd
import numpy as np

from utils.constants import DISTRICTS

STATE_ALIASES = {
    "bangalore urban": "Karnataka",
    "bengaluru urban": "Karnataka",
    "bombay": "Maharashtra",
    "calcutta": "West Bengal",
    "madras": "Tamil Nadu",
}

DISTRICT_ALIASES = {
    "bengaluru urban": "Bangalore Urban",
    "bangalore": "Bangalore Urban",
    "bombay": "Mumbai",
    "calcutta": "Kolkata",
    "madras": "Chennai",
}


def standardize_name(value):
    if pd.isna(value):
        return value
    return str(value).strip().title()


def standardize_district(district):
    if pd.isna(district):
        return district
    key = str(district).strip().lower()
    return DISTRICT_ALIASES.get(key, standardize_name(district))


def standardize_state(state, district=None):
    if pd.isna(state) and district:
        for loc in DISTRICTS:
            if loc["district"].lower() == str(district).strip().lower():
                return loc["state"]
    if pd.isna(state):
        return state
    key = str(state).strip().lower()
    return STATE_ALIASES.get(key, standardize_name(state))


def convert_date_columns(df, date_cols=None):
    df = df.copy()
    if date_cols is None:
        date_cols = [c for c in df.columns if "date" in c.lower()]
    for col in date_cols:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def remove_duplicates(df, subset=None):
    if subset is None:
        subset = [c for c in ["district", "state", "date", "disease_name"] if c in df.columns]
    if not subset:
        return df.drop_duplicates()
    return df.drop_duplicates(subset=subset, keep="last")


def handle_missing_values(df, numeric_strategy="median", categorical_strategy="mode"):
    df = df.copy()
    for col in df.select_dtypes(include=[np.number]).columns:
        if df[col].isna().any():
            fill = df[col].median() if numeric_strategy == "median" else df[col].mean()
            df[col] = df[col].fillna(fill)
    for col in df.select_dtypes(include=["object"]).columns:
        if col.startswith("_"):
            continue
        if df[col].isna().any():
            mode = df[col].mode()
            fill = mode.iloc[0] if len(mode) else "Unknown"
            df[col] = df[col].fillna(fill)
    return df


def normalize_units(df):
    """Normalize common unit inconsistencies."""
    df = df.copy()
    if "temperature" in df.columns:
        mask = df["temperature"] > 60  # likely Fahrenheit
        df.loc[mask, "temperature"] = (df.loc[mask, "temperature"] - 32) * 5 / 9
    if "rainfall" in df.columns:
        df["rainfall"] = df["rainfall"].clip(lower=0)
    if "aqi" in df.columns:
        df["aqi"] = df["aqi"].clip(lower=0, upper=500)
    if "water_quality_index" in df.columns:
        df["water_quality_index"] = df["water_quality_index"].clip(lower=0, upper=100)
    if "flood_risk" in df.columns:
        df["flood_risk"] = df["flood_risk"].clip(lower=0, upper=1)
    return df


def remove_outliers_iqr(df, columns, factor=1.5):
    df = df.copy()
    for col in columns:
        if col not in df.columns:
            continue
        q1 = df[col].quantile(0.25)
        q3 = df[col].quantile(0.75)
        iqr = q3 - q1
        lower = q1 - factor * iqr
        upper = q3 + factor * iqr
        df = df[(df[col] >= lower) & (df[col] <= upper)]
    return df


def preprocess_dataframe(df, date_cols=None, outlier_cols=None):
    """Run full preprocessing pipeline on a single dataframe."""
    df = df.copy()
    meta_cols = [c for c in df.columns if c.startswith("_")]
    df = remove_duplicates(df)
    df = convert_date_columns(df, date_cols)
    if "district" in df.columns:
        df["district"] = df["district"].apply(standardize_district)
    if "state" in df.columns:
        df["state"] = df.apply(lambda r: standardize_state(r.get("state"), r.get("district")), axis=1)
    df = normalize_units(df)
    df = handle_missing_values(df)
    if outlier_cols:
        df = remove_outliers_iqr(df, outlier_cols)
    return df
