"""Build final merged dataset with requested columns and save as CSV.

This script uses the existing merge pipeline and then reshapes the disease
history into per-disease previous-month counts and current counts.
"""
import os
import pandas as pd

from preprocessing.merge_datasets import merge_datasets
from utils.paths import ensure_dirs, DATA_DIR


def build_final_dataset(output_path=None):
    ensure_dirs()
    merged = merge_datasets(save=False)

    # Normalize column names
    df = merged.copy()
    df['date'] = pd.to_datetime(df['date'], errors='coerce')
    df['Month'] = df['month'] if 'month' in df.columns else df['date'].dt.month
    df['Season'] = df['season'] if 'season' in df.columns else df['Month'].apply(lambda m: 'Monsoon' if m in (6,7,8,9) else ('Winter' if m in (12,1,2) else 'Summer' if m in (3,4,5) else 'Post-Monsoon'))

    # Pivot disease history into disease-specific cases per row (current row already represents a disease record)
    # First ensure we have disease_name and cases
    if 'disease_name' not in df.columns or 'cases' not in df.columns:
        # no disease data, create empty structure
        df['disease_name'] = None
        df['cases'] = 0

    # Create a wide format with counts per disease at the row date
    diseases = ['Dengue', 'Malaria', 'Chikungunya', 'Typhoid', 'Influenza']

    # Start with a base grouping by state,district,date
    base = df.groupby(['state', 'district', 'date'], as_index=False).agg({
        'temperature': 'mean',
        'humidity': 'mean',
        'rainfall': 'mean',
        'wind_speed': 'mean',
        'aqi': 'mean',
        'population': 'mean',
        'area_sq_km': 'mean',
        'population_density': 'mean',
        'hospitals': 'mean',
        'healthcare_index': 'mean',
        'flood_risk': 'mean',
    })

    # merge counts per disease
    for d in diseases:
        tmp = df[df['disease_name'] == d].groupby(['state', 'district', 'date'], as_index=False)['cases'].sum()
        tmp = tmp.rename(columns={'cases': f'{d.lower()}_cases'})
        base = base.merge(tmp, on=['state', 'district', 'date'], how='left')
        base[f'{d.lower()}_cases'] = base[f'{d.lower()}_cases'].fillna(0).astype(int)

    # Previous month counts: shift by one month per district/state
    base = base.sort_values(['state', 'district', 'date'])
    for d in diseases:
        col = f'{d.lower()}_cases'
        prev_col = f'previous_{d.lower()}'
        base[prev_col] = base.groupby(['state', 'district'])[col].shift(1).fillna(0).astype(int)

    # Vaccination rate placeholder: if not present, set NaN
    if 'vaccination_rate' not in base.columns:
        base['vaccination_rate'] = pd.NA

    # Build final columns as requested
    final_cols = [
        'date',
        'state',
        'district',
        'temperature',
        'humidity',
        'rainfall',
        'wind_speed',
        'aqi',
        'population_density',
        'hospitals',
        'vaccination_rate',
        'flood_risk',
        'previous_dengue',
        'previous_malaria',
        'previous_chikungunya',
        'previous_typhoid',
        'previous_influenza',
        'Month',
        'Season',
        'dengue_cases',
        'malaria_cases',
        'chikungunya_cases',
        'typhoid_cases',
        'influenza_cases',
    ]

    # Map columns to expected final names
    rename_map = {
        'temperature': 'Temp',
        'wind_speed': 'Wind Speed',
        'hospitals': 'Hospital Count',
        'flood_risk': 'Flood',
        'population_density': 'Population Density',
        'vaccination_rate': 'Vaccination Rate',
        'Month': 'Month',
        'Season': 'Season',
    }

    out = base.copy()
    # rename disease columns and previous columns to exact names requested
    out = out.rename(columns={
        'temperature': 'Temp',
        'humidity': 'Humidity',
        'rainfall': 'Rainfall',
        'wind_speed': 'Wind Speed',
        'aqi': 'AQI',
        'population_density': 'Population Density',
        'hospitals': 'Hospital Count',
        'vaccination_rate': 'Vaccination Rate',
        'flood_risk': 'Flood',
        'dengue_cases': 'Dengue Cases',
    })

    # ensure disease columns exist in lowercase forms and then map to final proper names
    for d in diseases:
        lc = f'{d.lower()}_cases'
        final_name = f'{d} Cases' if d != 'Chikungunya' else 'Chikungunya Cases'
        if lc not in out.columns:
            out[lc] = 0
        out[final_name] = out[lc]

    # previous columns
    for d in diseases:
        prev_col = f'previous_{d.lower()}'
        if prev_col not in out.columns:
            out[prev_col] = 0
        out[f'Previous {d}'] = out[prev_col]

    # Ensure Month and Season exist on the wide dataframe
    out['Month'] = out['date'].dt.month
    out['Season'] = out['date'].dt.month.apply(lambda m: 'Monsoon' if m in (6,7,8,9) else ('Winter' if m in (12,1,2) else 'Summer' if m in (3,4,5) else 'Post-Monsoon'))

    # Select and order columns to match user's specification
    result = out[[
        'date', 'state', 'district', 'Temp', 'Humidity', 'Rainfall', 'Wind Speed', 'AQI',
        'Population Density', 'Hospital Count', 'Vaccination Rate', 'Flood',
        'Previous Dengue', 'Previous Malaria', 'Previous Chikungunya', 'Previous Typhoid', 'Previous Influenza',
        'Month', 'Season',
        'Dengue Cases', 'Malaria Cases', 'Chikungunya Cases', 'Typhoid Cases', 'Influenza Cases'
    ]]

    # Save to CSV
    if output_path is None:
        output_path = os.path.join(DATA_DIR, 'final_dataset.csv')
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    result.to_csv(output_path, index=False)
    return output_path, result


if __name__ == '__main__':
    path, df = build_final_dataset()
    print(f'Final dataset written to: {path}\nRows: {len(df)} Columns: {list(df.columns)}')
