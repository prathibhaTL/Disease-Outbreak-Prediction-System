"""
Inference utilities for trained XGBoost models.
"""
import os
import sys

import joblib
import numpy as np
import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from preprocessing.feature_engineering import (
    categorize_aqi,
    categorize_rainfall,
    categorize_temperature,
    compute_healthcare_score,
    get_season,
)
from utils.paths import (
    DISEASE_MODEL_PATH,
    FEATURE_COLUMNS_PATH,
    HOTSPOT_MODEL_PATH,
    LABEL_ENCODERS_PATH,
    OUTBREAK_MODEL_PATH,
    SCALER_PATH,
    SEVERITY_MODEL_PATH,
)

_models_cache = None


def _load_artifacts():
    global _models_cache
    if _models_cache is not None:
        return _models_cache

    required = [
        DISEASE_MODEL_PATH, OUTBREAK_MODEL_PATH, SEVERITY_MODEL_PATH,
        HOTSPOT_MODEL_PATH, FEATURE_COLUMNS_PATH, LABEL_ENCODERS_PATH, SCALER_PATH,
    ]
    if not all(os.path.exists(p) for p in required):
        return None

    _models_cache = {
        "disease": joblib.load(DISEASE_MODEL_PATH),
        "outbreak": joblib.load(OUTBREAK_MODEL_PATH),
        "severity": joblib.load(SEVERITY_MODEL_PATH),
        "hotspot": joblib.load(HOTSPOT_MODEL_PATH),
        "feature_columns": joblib.load(FEATURE_COLUMNS_PATH),
        "label_encoders": joblib.load(LABEL_ENCODERS_PATH),
        "scaler": joblib.load(SCALER_PATH),
    }
    return _models_cache


def models_loaded():
    return _load_artifacts() is not None


def build_feature_row(input_data):
    """Convert API input dict into a feature row for inference."""
    month = input_data.get("month", 6)
    temp = float(input_data.get("temperature", 28))
    rainfall = float(input_data.get("rainfall", 10))
    aqi = float(input_data.get("aqi", 100))
    population = float(input_data.get("population", 1_000_000))

    row = {
        "temperature": temp,
        "humidity": float(input_data.get("humidity", 70)),
        "rainfall": rainfall,
        "wind_speed": float(input_data.get("wind_speed", 5)),
        "aqi": aqi,
        "pm25": float(input_data.get("pm25", aqi * 0.4)),
        "pm10": float(input_data.get("pm10", aqi * 0.6)),
        "water_quality_index": float(input_data.get("water_quality", 75)),
        "ph": float(input_data.get("ph", 7.2)),
        "turbidity": float(input_data.get("turbidity", 3)),
        "flood_risk": float(input_data.get("flood_risk", 0.2)),
        "water_level_m": float(input_data.get("water_level_m", 2)),
        "population": population,
        "area_sq_km": float(input_data.get("area_sq_km", 500)),
        "urbanization_rate": float(input_data.get("urbanization_rate", 0.6)),
        "hospitals": float(input_data.get("hospitals", 30)),
        "beds": float(input_data.get("beds", 1000)),
        "doctors": float(input_data.get("doctors", 200)),
        "healthcare_index": float(input_data.get("healthcare_index", 70)),
        "population_density": population / max(float(input_data.get("area_sq_km", 500)), 1),
        "healthcare_availability_score": float(input_data.get("healthcare_index", 70)),
        "month": month,
        "season": get_season(month),
        "rainfall_category": categorize_rainfall(rainfall),
        "temperature_category": categorize_temperature(temp),
        "aqi_level": categorize_aqi(aqi),
    }
    row["healthcare_availability_score"] = compute_healthcare_score(row)
    return row


def _get_top_disease_predictions(disease_model, disease_le, X_scaled, top_n=5):
    if not hasattr(disease_model, "predict_proba"):
        return []

    probabilities = disease_model.predict_proba(X_scaled)[0]
    labels = None
    if disease_le is not None:
        labels = disease_le.inverse_transform(np.arange(len(probabilities)))
    else:
        labels = [f"Disease {i + 1}" for i in range(len(probabilities))]

    ordered = sorted(
        enumerate(probabilities), key=lambda item: item[1], reverse=True
    )[:top_n]
    return [
        {
            "disease": str(labels[idx]),
            "probability": round(float(score) * 100, 1),
        }
        for idx, score in ordered
    ]


def build_prediction_explanation(row, result, top_diseases):
    explanation = []
    temp = row.get("temperature", 0)
    humidity = row.get("humidity", 0)
    rainfall = row.get("rainfall", 0)
    aqi = row.get("aqi", 0)
    water_quality = row.get("water_quality_index", 0)
    flood_risk = row.get("flood_risk", 0)
    health_index = row.get("healthcare_availability_score", 0)

    if rainfall >= 80 and humidity >= 70:
        explanation.append(
            "Heavy rainfall and high humidity are strong drivers for mosquito-borne diseases in this region."
        )
    if aqi >= 150:
        explanation.append(
            "Poor air quality raises respiratory disease risk and can worsen outbreak severity."
        )
    if flood_risk >= 0.5:
        explanation.append(
            "Elevated flood risk increases exposure to contaminated water and waterborne illnesses."
        )
    if water_quality < 60:
        explanation.append(
            "Lower water quality may contribute to waterborne infections and environmental stress."
        )
    if health_index < 60:
        explanation.append(
            "Healthcare availability is below optimal levels, increasing vulnerability to severe outcomes."
        )
    if temp >= 32 and result.get("predicted_disease") in ["Dengue", "Malaria", "Leptospirosis"]:
        explanation.append(
            "Warm temperatures favor the spread of mosquito- and water-related diseases."
        )

    if not explanation:
        explanation.append(
            "The model combines weather, air quality, water quality, healthcare capacity, and population risk factors to estimate community disease risk."
        )

    if top_diseases:
        top_names = [item["disease"] for item in top_diseases[:2]]
        explanation.append(
            f"Top candidate diseases are {', '.join(top_names)}, with the leading prediction being {result.get('predicted_disease')}."
        )

    explanation.append(f"Overall outbreak risk is classified as {result.get('risk_level')}."
    )
    return explanation


def build_prevention_advice(disease_name):
    advice_map = {
        "Dengue": [
            "Remove standing water from around the home.",
            "Use mosquito repellents and nets, especially at dawn and dusk.",
            "Wear long sleeves and full-coverage clothing outdoors.",
            "Keep doors and windows screened to reduce mosquito entry.",
        ],
        "Malaria": [
            "Sleep under insecticide-treated mosquito nets.",
            "Get tested quickly if fever or chills appear.",
            "Use repellents and avoid mosquito-prone areas at night.",
            "Keep water sources covered and clear of debris.",
        ],
        "Cholera": [
            "Drink only boiled or purified water.",
            "Wash hands frequently with soap and safe water.",
            "Avoid raw or street food unless it is freshly prepared.",
            "Use oral rehydration solutions at the first sign of diarrhea.",
        ],
        "Typhoid": [
            "Drink clean, filtered water and avoid unsafe food.",
            "Practice strict hand hygiene before eating.",
            "Avoid raw salads, uncooked vegetables, and street food.",
            "Seek medical attention for prolonged fever and abdominal pain.",
        ],
        "Influenza": [
            "Stay home if you feel unwell and limit exposure to others.",
            "Wear a mask in crowded indoor settings.",
            "Wash hands frequently and disinfect shared surfaces.",
            "Get an annual flu vaccine if available.",
        ],
        "COVID-19": [
            "Maintain physical distance and wear masks in crowded places.",
            "Wash hands regularly and avoid touching your face.",
            "Test if symptoms develop and isolate promptly.",
            "Follow local vaccination and booster guidance.",
        ],
        "Leptospirosis": [
            "Avoid wading in floodwater or stagnant water.",
            "Wear protective footwear and cover cuts or abrasions.",
            "Keep animal waste away from water sources.",
            "Seek medical care if fever and muscle pain develop after exposure.",
        ],
    }
    return advice_map.get(disease_name, [
        "Maintain good hygiene and clean water access.",
        "Avoid contaminated water and crowded areas.",
        "Use insect protection if mosquitoes are active.",
        "Seek medical help early if symptoms worsen.",
    ])


def predict(input_data):
    """Run full multi-model prediction pipeline."""
    artifacts = _load_artifacts()
    if artifacts is None:
        return heuristic_predict(input_data)

    row = build_feature_row(input_data)
    encoders = artifacts["label_encoders"]
    feature_cols = artifacts["feature_columns"]

    for col in ["season", "rainfall_category", "temperature_category", "aqi_level"]:
        if col in encoders and col in row:
            le = encoders[col]
            val = str(row[col])
            if val in le.classes_:
                row[col] = le.transform([val])[0]
            else:
                row[col] = 0

    X = pd.DataFrame([{c: row.get(c, 0) for c in feature_cols}])
    X_scaled = artifacts["scaler"].transform(X)

    disease_model = artifacts["disease"]
    outbreak_model = artifacts["outbreak"]
    severity_model = artifacts["severity"]
    hotspot_model = artifacts["hotspot"]

    disease_le = encoders.get("target_disease")
    severity_le = encoders.get("target_severity")

    disease_idx = int(disease_model.predict(X_scaled)[0])
    predicted_disease = disease_le.inverse_transform([disease_idx])[0] if disease_le else "Dengue"

    disease_top = _get_top_disease_predictions(disease_model, disease_le, X_scaled)
    outbreak_proba = float(outbreak_model.predict_proba(X_scaled)[0][1]) * 100

    severity_idx = int(severity_model.predict(X_scaled)[0])
    severity = severity_le.inverse_transform([severity_idx])[0] if severity_le else "Moderate"

    hotspot = bool(int(hotspot_model.predict(X_scaled)[0]))

    confidences = []
    for model in (disease_model, outbreak_model, severity_model, hotspot_model):
        if hasattr(model, "predict_proba"):
            confidences.append(float(np.max(model.predict_proba(X_scaled)[0])))
    confidence = round(np.mean(confidences) * 100, 1) if confidences else 75.0

    if outbreak_proba >= 70:
        risk_level = "High"
    elif outbreak_proba >= 40:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    result = {
        "predicted_disease": predicted_disease,
        "risk_level": risk_level,
        "outbreak_probability": round(outbreak_proba, 1),
        "severity": severity,
        "hotspot": hotspot,
        "confidence": confidence,
        "model_used": "xgboost",
        "district": input_data.get("district", "Unknown"),
        "top_diseases": disease_top,
    }

    result["explanation"] = build_prediction_explanation(row, result, disease_top)
    result["prevention"] = build_prevention_advice(predicted_disease)

    return result


def heuristic_predict(input_data):
    """Fallback when models are not trained."""
    temp = float(input_data.get("temperature", 28))
    humidity = float(input_data.get("humidity", 70))
    rainfall = float(input_data.get("rainfall", 10))
    aqi = float(input_data.get("aqi", 100))
    flood = float(input_data.get("flood_risk", 0.2))
    hc = float(input_data.get("healthcare_index", 70))

    score = 0
    if temp > 30:
        score += 20
    if humidity > 75:
        score += 20
    if rainfall > 50:
        score += 25
    if aqi > 150:
        score += 10
    if flood > 0.5:
        score += 15
    if hc < 60:
        score += 10

    outbreak_prob = min(score + 15, 95)
    risk_level = "High" if outbreak_prob >= 70 else "Medium" if outbreak_prob >= 40 else "Low"
    predicted_disease = "Dengue" if rainfall > 40 else "Influenza"
    rough_top = [
        {"disease": predicted_disease, "probability": round(min(outbreak_prob + 10, 95), 1)},
        {"disease": "Malaria", "probability": round(max(40.0, outbreak_prob - 10), 1)},
        {"disease": "Cholera", "probability": round(max(20.0, outbreak_prob - 20), 1)},
        {"disease": "Typhoid", "probability": round(max(15.0, outbreak_prob - 25), 1)},
        {"disease": "Influenza" if predicted_disease != "Influenza" else "COVID-19", "probability": round(max(10.0, outbreak_prob - 30), 1)},
    ]

    result = {
        "predicted_disease": predicted_disease,
        "risk_level": risk_level,
        "outbreak_probability": outbreak_prob,
        "severity": "Moderate" if outbreak_prob >= 50 else "Low",
        "hotspot": outbreak_prob >= 70,
        "confidence": 72.0,
        "model_used": "heuristic",
        "district": input_data.get("district", "Unknown"),
        "top_diseases": rough_top,
    }
    result["explanation"] = build_prediction_explanation(input_data, result, rough_top)
    result["prevention"] = build_prevention_advice(predicted_disease)

    return result
