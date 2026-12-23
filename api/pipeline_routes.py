"""
ML Pipeline API routes — integrates with existing Flask backend.
Endpoints: POST /predict, GET /districts, GET /model-info, GET /feature-importance, GET /health
"""
import os
import sys

import joblib
import pandas as pd
import io
from flask import Blueprint, jsonify, request, current_app, send_file
from werkzeug.utils import secure_filename

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from preprocessing.dataset_loader import get_dataset_info, load_all_datasets
from training.predict import models_loaded, predict
from utils.constants import DISTRICTS
from utils.surveillance import (
    CANONICAL_CSV_COLUMNS,
    VALIDATION_REPORT_PATH,
    build_surveillance_dataset,
    df_to_canonical_csv,
    fetch_official_surveillance,
    generate_sample_csv,
    get_surveillance_catalog,
    predict_location_disease,
    query_surveillance_records,
    validate_and_preprocess_csv,
)
from utils.paths import (
    DATASETS_DIR,
    FEATURE_IMPORTANCE_PATH,
    FINAL_DATASET_PATH,
    METRICS_PATH,
    MODELS_DIR,
    ensure_dirs,
)
import requests
from datetime import datetime

ml_pipeline_bp = Blueprint("ml_pipeline", __name__)


@ml_pipeline_bp.route("/predict", methods=["POST"])
def pipeline_predict():
    data = request.get_json() or {}
    if not data.get("district"):
        return jsonify({"error": "district is required"}), 400
    result = predict(data)
    return jsonify(result), 200


@ml_pipeline_bp.route("/districts", methods=["GET"])
def get_districts():
    return jsonify({"districts": DISTRICTS}), 200


@ml_pipeline_bp.route("/model-info", methods=["GET"])
def get_model_info():
    info = {
        "models_loaded": models_loaded(),
        "models_directory": MODELS_DIR,
        "model_files": [],
        "metrics": None,
    }
    if os.path.exists(MODELS_DIR):
        info["model_files"] = [f for f in os.listdir(MODELS_DIR) if f.endswith(".pkl")]
    if os.path.exists(METRICS_PATH):
        info["metrics"] = joblib.load(METRICS_PATH)
    if os.path.exists(FINAL_DATASET_PATH):
        df = pd.read_csv(FINAL_DATASET_PATH)
        info["training_dataset"] = {
            "path": FINAL_DATASET_PATH,
            "rows": len(df),
            "columns": list(df.columns),
        }
    return jsonify(info), 200


@ml_pipeline_bp.route("/feature-importance", methods=["GET"])
def get_feature_importance():
    if not os.path.exists(FEATURE_IMPORTANCE_PATH):
        return jsonify({"error": "Feature importance not available. Run training first."}), 404
    importance = joblib.load(FEATURE_IMPORTANCE_PATH)
    return jsonify({"feature_importance": importance}), 200


@ml_pipeline_bp.route("/health", methods=["GET"])
def pipeline_health():
    return jsonify({
        "status": "healthy",
        "pipeline": "ml_disease_outbreak",
        "models_loaded": models_loaded(),
        "models_dir_exists": os.path.exists(MODELS_DIR),
    }), 200


@ml_pipeline_bp.route("/datasets", methods=["GET"])
def get_datasets():
    return jsonify({"datasets": get_dataset_info()}), 200


def _normalize_name(text):
    return (text or '').strip().lower()


def _lookup_city(city, state=None):
    query = _normalize_name(city)
    if not query:
        return None
    state_query = _normalize_name(state) if state else None
    matches = [d for d in DISTRICTS if _normalize_name(d['district']) == query]
    if state_query:
        matches = [d for d in matches if _normalize_name(d['state']) == state_query]
    if len(matches) == 1:
        return matches[0]

    if not matches:
        matches = [d for d in DISTRICTS if query in _normalize_name(d['district'])]
        if state_query:
            matches = [d for d in matches if _normalize_name(d['state']) == state_query]
    if len(matches) == 1:
        return matches[0]
    return None


def _build_full_prediction_response(data):
    district = data.get('district')
    state = data.get('state')
    if not district or not state:
        return jsonify({"error": "state and district are required"}), 400

    weather = _fetch_weather_for_location(district, state) or {}
    aqi_data = _fetch_aqi_for_coords(weather.get('lat'), weather.get('lon')) or {}
    datasets = load_all_datasets()

    def latest_value(df, col, default=None):
        if df is None or col not in df.columns:
            return default
        sub = df[(df['district'] == district) & (df['state'] == state)]
        if sub.empty:
            return default
        if 'date' in sub.columns:
            sub = sub.sort_values('date', ascending=False)
        return sub.iloc[0].get(col, default)

    population_df = datasets.get('population')
    healthcare_df = datasets.get('healthcare')
    flood_df = datasets.get('flood')
    water_df = datasets.get('water_quality')

    input_row = {
        'district': district,
        'state': state,
        'temperature': weather.get('temperature') or latest_value(datasets.get('weather'), 'temperature', 28),
        'humidity': weather.get('humidity') or latest_value(datasets.get('weather'), 'humidity', 70),
        'rainfall': weather.get('rainfall') or latest_value(datasets.get('weather'), 'rainfall', 5),
        'wind_speed': weather.get('wind_speed') or latest_value(datasets.get('weather'), 'wind_speed', 5),
        'aqi': aqi_data.get('aqi') or latest_value(datasets.get('air_quality'), 'aqi', 100),
        'pm25': aqi_data.get('pm25') or latest_value(datasets.get('air_quality'), 'pm25', 20),
        'pm10': aqi_data.get('pm10') or latest_value(datasets.get('air_quality'), 'pm10', 40),
        'water_quality': latest_value(water_df, 'water_quality_index', 75),
        'ph': latest_value(water_df, 'ph', 7.2),
        'turbidity': latest_value(water_df, 'turbidity', 3),
        'flood_risk': latest_value(flood_df, 'flood_risk', 0.1),
        'water_level_m': latest_value(flood_df, 'water_level_m', 1.0),
        'population': latest_value(population_df, 'population', 1000000),
        'area_sq_km': latest_value(population_df, 'area_sq_km', 500),
        'urbanization_rate': latest_value(population_df, 'urbanization_rate', 0.6),
        'hospitals': latest_value(healthcare_df, 'hospitals', 10),
        'beds': latest_value(healthcare_df, 'beds', 200),
        'doctors': latest_value(healthcare_df, 'doctors', 50),
        'healthcare_index': latest_value(healthcare_df, 'healthcare_index', 70),
        'month': int(data.get('month') or datetime.utcnow().month),
    }

    result = predict(input_row)

    stored_id = None
    try:
        db = current_app.db
        doc = dict(result)
        doc.update({
            'district': district,
            'state': state,
            'input': input_row,
            'created_at': datetime.utcnow(),
        })
        insert_res = db.predictions.insert_one(doc)
        stored_id = getattr(insert_res, 'inserted_id', None)
    except Exception:
        stored_id = None

    return jsonify({'prediction': result, 'stored': bool(stored_id), 'record_id': str(stored_id) if stored_id is not None else None}), 200


UPLOAD_DATASET_FILENAME = 'uploaded_dataset.csv'
ALLOWED_DATASET_EXTENSIONS = {'csv'}


def _uploaded_dataset_path():
    ensure_dirs()
    return os.path.join(DATASETS_DIR, UPLOAD_DATASET_FILENAME)


def _allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_DATASET_EXTENSIONS


def _normalize_text(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ''
    return str(value).strip().lower()


def _find_column(df, candidates):
    lower_to_orig = {c.lower(): c for c in df.columns}
    for candidate in candidates:
        if candidate.lower() in lower_to_orig:
            return lower_to_orig[candidate.lower()]
    return None


def _load_uploaded_dataset():
    path = _uploaded_dataset_path()
    if not os.path.exists(path):
        return None
    try:
        return pd.read_csv(path)
    except Exception:
        return None


def _filter_dataset_by_location(df, state=None, district=None, city=None):
    filtered = df.copy()
    if state:
        state_col = _find_column(filtered, ['state', 'province', 'region'])
        if state_col is not None:
            filtered = filtered[filtered[state_col].astype(str).str.lower().str.contains(_normalize_text(state))]
    if district:
        district_col = _find_column(filtered, ['district', 'city', 'location'])
        if district_col is not None:
            filtered = filtered[filtered[district_col].astype(str).str.lower().str.contains(_normalize_text(district))]
    if city:
        if district is None or _normalize_text(city) != _normalize_text(district):
            city_col = _find_column(filtered, ['city', 'district', 'location'])
            if city_col is not None:
                filtered = filtered[filtered[city_col].astype(str).str.lower().str.contains(_normalize_text(city))]
    return filtered


def _compute_top_diseases_by_location(df, state=None, district=None, city=None, top_n=5):
    if df is None or df.empty:
        return []

    disease_col = _find_column(df, ['disease_name', 'disease', 'disease_type', 'illness'])
    if disease_col is None:
        return []

    count_col = _find_column(df, ['cases', 'count', 'occurrences', 'frequency'])
    filtered = _filter_dataset_by_location(df, state=state, district=district, city=city)
    if filtered.empty and district:
        filtered = _filter_dataset_by_location(df, state=state, district=district, city=None)
    if filtered.empty and state:
        filtered = _filter_dataset_by_location(df, state=state, district=None, city=None)
    if filtered.empty:
        filtered = df.copy()

    if count_col is not None:
        filtered['_count'] = pd.to_numeric(filtered[count_col], errors='coerce').fillna(1)
    else:
        filtered['_count'] = 1

    grouped = (
        filtered.groupby(disease_col)['_count']
        .sum()
        .reset_index()
        .sort_values('_count', ascending=False)
    )
    total = grouped['_count'].sum() if not grouped.empty else 0
    if total <= 0:
        return []

    records = []
    for _, row in grouped.head(top_n).iterrows():
        disease = str(row[disease_col])
        count = int(row['_count'])
        records.append({
            'disease': disease,
            'count': count,
            'probability': round(float(count) / total * 100, 1),
        })
    return records


def _build_invalid_city_response(city, state=None):
    valid_cities = [f"{d['district']}, {d['state']}" for d in DISTRICTS]
    message = "City not recognized. Provide a valid city and optionally the state."
    if city:
        message = f"City '{city}' not recognized. Provide a valid city and optionally the state."
    return jsonify({
        'error': message,
        'valid_cities': valid_cities[:20],
    }), 400


def _fetch_weather_for_location(district, state):
    """Fetch live weather from OpenWeatherMap by city name (district,state)."""
    api_key = current_app.config.get('OPENWEATHER_API_KEY', '')
    if not api_key:
        return None
    q = f"{district},{state},IN"
    url = "https://api.openweathermap.org/data/2.5/weather"
    try:
        r = requests.get(url, params={"q": q, "appid": api_key, "units": "metric"}, timeout=8)
        r.raise_for_status()
        j = r.json()
        coord = j.get('coord', {})
        main = j.get('main', {})
        wind = j.get('wind', {})
        rain = j.get('rain', {})
        weather = {
            "temperature": main.get('temp'),
            "humidity": main.get('humidity'),
            "wind_speed": wind.get('speed', 0),
            "rainfall": rain.get('1h', 0) if isinstance(rain, dict) else 0,
            "lat": coord.get('lat'),
            "lon": coord.get('lon'),
        }
        return weather
    except Exception:
        return None

def _fetch_aqi_for_coords(lat, lon):
    """Fetch nearest air quality measurements from OpenAQ using coordinates."""
    if lat is None or lon is None:
        return None
    try:
        url = "https://api.openaq.org/v2/latest"
        r = requests.get(url, params={"coordinates": f"{lat},{lon}", "radius": 10000, "limit": 5}, timeout=8)
        r.raise_for_status()
        j = r.json()
        results = j.get('results', [])
        # Aggregate pm25 and pm10 if present
        pm25 = None
        pm10 = None
        for res in results:
            for m in res.get('measurements', []):
                if m.get('parameter') == 'pm25' and pm25 is None:
                    pm25 = m.get('value')
                if m.get('parameter') == 'pm10' and pm10 is None:
                    pm10 = m.get('value')
        # Simple AQI proxy when official AQI is not available
        aqi = None
        if pm25 is not None:
            aqi = min(max(int(pm25 * 4), 0), 500)
        elif pm10 is not None:
            aqi = min(max(int(pm10 * 2), 0), 500)
        return {"aqi": aqi, "pm25": pm25, "pm10": pm10}
    except Exception:
        return None

@ml_pipeline_bp.route("/predict/full", methods=["POST"])
def pipeline_predict_full():
    """Full pipeline: fetch live data, merge datasets, predict, store result."""
    return _build_full_prediction_response(request.get_json() or {})


@ml_pipeline_bp.route("/upload-dataset", methods=["POST"])
def upload_dataset():
    if 'file' not in request.files:
        return jsonify({'error': 'No dataset file provided'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    if not _allowed_file(file.filename):
        return jsonify({'error': 'Only CSV files are allowed'}), 400

    filename = secure_filename(file.filename)
    target_path = _uploaded_dataset_path()
    os.makedirs(DATASETS_DIR, exist_ok=True)
    # Save temporarily to validate before replacing active uploaded dataset
    tmp_path = target_path + '.tmp'
    file.save(tmp_path)

    try:
        clean_df, report = validate_and_preprocess_csv(
            tmp_path,
            source_name=filename or UPLOAD_DATASET_FILENAME,
            source_url=f"local://datasets/{filename or UPLOAD_DATASET_FILENAME}",
            source_type="uploaded_csv",
        )
    except Exception as exc:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return jsonify({'error': f'Uploaded CSV could not be parsed: {exc}'}), 400

    if report.get('errors'):
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return jsonify({
            'error': 'CSV validation failed: ' + ' '.join(report['errors']),
            'validation_report': report,
        }), 400

    os.replace(tmp_path, target_path)
    try:
        import json
        os.makedirs(os.path.dirname(VALIDATION_REPORT_PATH), exist_ok=True)
        with open(VALIDATION_REPORT_PATH, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2)
    except Exception:
        pass

    return jsonify({
        'message': f"Dataset validated & uploaded ({report['rows_after_cleaning']} cleaned rows from {report['rows_input']} input rows).",
        'dataset': {
            'file': filename,
            'rows': report['rows_after_cleaning'],
            'columns': report['original_columns'],
            'canonical_columns': CANONICAL_CSV_COLUMNS,
        },
        'validation_report': report,
    }), 200


@ml_pipeline_bp.route("/uploaded-dataset", methods=["GET"])
def get_uploaded_dataset():
    df = _load_uploaded_dataset()
    if df is None:
        return jsonify({'uploaded': False}), 200

    validation_report = None
    if os.path.exists(VALIDATION_REPORT_PATH):
        try:
            import json
            with open(VALIDATION_REPORT_PATH, 'r', encoding='utf-8') as f:
                validation_report = json.load(f)
        except Exception:
            validation_report = None

    return jsonify({
        'uploaded': True,
        'rows': len(df),
        'columns': list(df.columns),
        'validation_report': validation_report,
    }), 200


@ml_pipeline_bp.route("/predict/city", methods=["POST"])
def pipeline_predict_city():
    """Honest, threshold-backed city/district/state/country disease prediction."""
    data = request.get_json() or {}
    city = data.get('city')
    district = data.get('district') or city
    state = data.get('state')
    country = data.get('country') or 'India'
    disease = data.get('disease')
    month = data.get('month')

    prediction = predict_location_disease(
        city=city,
        district=district,
        state=state,
        country=country,
        disease=disease,
        month=month,
    )

    try:
        db = current_app.db
        db.predictions.insert_one({
            'country': prediction.get('country'),
            'state': prediction.get('state'),
            'district': prediction.get('district'),
            'geographic_level': prediction.get('geographic_level'),
            'disease_name': prediction.get('predicted_disease'),
            'risk_level': prediction.get('risk_level'),
            'severity': prediction.get('severity'),
            'hotspot_status': prediction.get('hotspot_status'),
            'probability': round((prediction.get('outbreak_probability') or 0.0) / 100.0, 4),
            'confidence': float(prediction.get('model_confidence') or 0.0),
            'risk_score': prediction.get('outbreak_probability'),
            'features': {
                'source': prediction.get('source_name'),
                'source_url': prediction.get('source_url'),
                'city': city,
                'disease_filter': disease,
            },
            'explanation': ' | '.join(prediction.get('explanation') or []),
            'created_at': datetime.utcnow(),
        })
    except Exception:
        pass

    return jsonify({'prediction': prediction}), 200


@ml_pipeline_bp.route("/surveillance/catalog", methods=["GET"])
def surveillance_catalog():
    """Return all tracked diseases, countries, states, districts, thresholds & source health."""
    return jsonify(get_surveillance_catalog()), 200


@ml_pipeline_bp.route("/surveillance/records", methods=["GET"])
def surveillance_records():
    """Searchable surveillance endpoint across ALL diseases & geographic levels."""
    args = request.args
    limit_raw = args.get('limit', '200')
    try:
        limit = max(1, min(int(limit_raw), 2000))
    except ValueError:
        limit = 200

    res = query_surveillance_records(
        country=args.get('country'),
        state=args.get('state'),
        district=args.get('district'),
        disease=args.get('disease'),
        geographic_level=args.get('geographic_level'),
        risk_level=args.get('risk_level'),
        hotspot_status=args.get('hotspot_status'),
        source_filter=args.get('source'),
        search=args.get('q'),
        limit=limit,
    )
    return jsonify(res), 200


@ml_pipeline_bp.route("/surveillance/export-csv", methods=["GET"])
def surveillance_export_csv():
    """Download filtered surveillance dataset in the exact 19-column canonical CSV format."""
    args = request.args
    res = query_surveillance_records(
        country=args.get('country'),
        state=args.get('state'),
        district=args.get('district'),
        disease=args.get('disease'),
        geographic_level=args.get('geographic_level'),
        risk_level=args.get('risk_level'),
        hotspot_status=args.get('hotspot_status'),
        source_filter=args.get('source'),
        search=args.get('q'),
        limit=2000,
    )
    df = pd.DataFrame(res.get('records', []))
    csv_text = df_to_canonical_csv(df)
    tag = (args.get('disease') or 'all_diseases').lower().replace(' ', '_')
    filename = f"surveillance_{tag}_{datetime.utcnow().strftime('%Y%m%d')}.csv"
    return send_file(
        io.BytesIO(csv_text.encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename,
    )


@ml_pipeline_bp.route("/surveillance/sample-csv", methods=["GET"])
def surveillance_sample_csv():
    """Download sample CSV combining verified official rows + clearly labeled synthetic examples."""
    csv_text = generate_sample_csv()
    return send_file(
        io.BytesIO(csv_text.encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name='surveillance_sample_verified_and_template.csv',
    )


@ml_pipeline_bp.route("/surveillance/refresh", methods=["POST"])
def surveillance_refresh():
    """Force-refresh official WHO GHO and disease.sh surveillance feeds."""
    payload = fetch_official_surveillance(force_refresh=True)
    return jsonify({
        'message': 'Official surveillance feeds refreshed.',
        'records_fetched': len(payload.get('rows', [])),
        'sources_status': payload.get('sources_status', []),
        'fetched_at': payload.get('fetched_at'),
    }), 200


@ml_pipeline_bp.route("/surveillance/validation-report", methods=["GET"])
def surveillance_validation_report():
    """Return validation & preprocessing reports for all loaded local CSV files."""
    bundle = build_surveillance_dataset(include_official=False, include_local=True)
    return jsonify({
        'reports': bundle.get('validation_reports', []),
        'last_updated': bundle.get('last_updated'),
    }), 200


@ml_pipeline_bp.route("/analytics", methods=["GET"])
def get_analytics():
    """Return chart data from the final training dataset."""
    if not os.path.exists(FINAL_DATASET_PATH):
        return jsonify({"error": "Training dataset not found. Run training first."}), 404

    df = pd.read_csv(FINAL_DATASET_PATH)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    disease_trend = (
        df.groupby("disease_name")["cases"]
        .sum()
        .reset_index()
        .rename(columns={"cases": "total_cases"})
        .to_dict(orient="records")
    )

    monthly_cases = (
        df.groupby("month")["cases"]
        .sum()
        .reset_index()
        .to_dict(orient="records")
    )

    def scatter(col):
        if col not in df.columns:
            return []
        sample = df[[col, "cases"]].dropna().head(200)
        return sample.to_dict(orient="records")

    district_trends = (
        df.groupby(["district", "month"])["cases"]
        .sum()
        .reset_index()
        .to_dict(orient="records")
    )

    return jsonify({
        "disease_trend": disease_trend,
        "monthly_cases": monthly_cases,
        "weather_vs_disease": scatter("temperature"),
        "aqi_vs_disease": scatter("aqi"),
        "rainfall_vs_disease": scatter("rainfall"),
        "population_vs_disease": scatter("population"),
        "district_trends": district_trends,
    }), 200
