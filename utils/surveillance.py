"""
Unified disease surveillance, validation, scoring, official API integration,
and canonical CSV export engine.

Key guarantees:
- Supports ALL diseases in official APIs and uploaded CSVs.
- NEVER invents district-level values. If data exists only at state or country
  level, `geographic_level` explicitly states "state" or "country".
- Missing data is NEVER interpreted as 0 cases or "No active hotspot" — it
  returns "Insufficient data" with an explicit `insufficient_data_reason`.
- Prediction/model confidence is strictly separated from epidemiological risk
  level and clinical severity.
"""
from __future__ import annotations

import json
import math
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

from utils.paths import DATA_DIR, DATASETS_DIR, ensure_dirs

CACHE_PATH = os.path.join(DATA_DIR, "surveillance_cache.json")
CACHE_TTL_SECONDS = 1800  # 30 minutes
UPLOAD_FILENAME = "uploaded_dataset.csv"
VALIDATION_REPORT_PATH = os.path.join(DATA_DIR, "uploaded_validation_report.json")

# Exact 19-column downloadable CSV schema requested
CANONICAL_CSV_COLUMNS = [
    "country",
    "state",
    "district",
    "geographic_level",
    "disease",
    "report_date",
    "year",
    "week",
    "reported_cases",
    "confirmed_cases",
    "deaths",
    "population",
    "incidence_per_100000",
    "risk_level",
    "severity",
    "hotspot_status",
    "model_confidence",
    "source_url",
    "last_updated",
]

# Country ISO3 -> name & approximate population (used ONLY when API omits population)
COUNTRY_META: Dict[str, Dict[str, Any]] = {
    "IND": {"name": "India", "population": 1428627663, "lat": 20.5937, "lon": 78.9629},
    "USA": {"name": "United States", "population": 339996563, "lat": 37.0902, "lon": -95.7129},
    "BRA": {"name": "Brazil", "population": 216422446, "lat": -14.2350, "lon": -51.9253},
    "NGA": {"name": "Nigeria", "population": 223804632, "lat": 9.0820, "lon": 8.6753},
    "PAK": {"name": "Pakistan", "population": 240485658, "lat": 30.3753, "lon": 69.3451},
    "BGD": {"name": "Bangladesh", "population": 172954319, "lat": 23.6850, "lon": 90.3563},
    "IDN": {"name": "Indonesia", "population": 277534122, "lat": -0.7893, "lon": 113.9213},
    "ETH": {"name": "Ethiopia", "population": 126527060, "lat": 9.1450, "lon": 40.4897},
    "PHL": {"name": "Philippines", "population": 117337368, "lat": 12.8797, "lon": 121.7740},
    "GBR": {"name": "United Kingdom", "population": 67736802, "lat": 55.3781, "lon": -3.4360},
    "ZAF": {"name": "South Africa", "population": 60414495, "lat": -30.5595, "lon": 22.9375},
}

COUNTRY_NAME_TO_ISO = {v["name"].lower(): k for k, v in COUNTRY_META.items()}
COUNTRY_NAME_TO_ISO.update({"india": "IND", "us": "USA", "uk": "GBR", "usa": "USA"})

# Coordinates for all 31 Karnataka districts + 15 major Indian cities
DISTRICT_COORDS: Dict[str, Tuple[float, float]] = {
    # Karnataka (31 districts)
    "bagalkote": (16.1691, 75.6615),
    "ballari": (15.1394, 76.9214),
    "belagavi": (15.8497, 74.4977),
    "bengaluru rural": (13.2846, 77.6078),
    "bengaluru urban": (12.9716, 77.5946),
    "bangalore urban": (12.9716, 77.5946),
    "bidar": (17.9104, 77.5199),
    "chamarajanagar": (11.9261, 76.9437),
    "chikkaballapur": (13.4355, 77.7315),
    "chikkamagaluru": (13.3161, 75.7720),
    "chitradurga": (14.2251, 76.3980),
    "dakshina kannada": (12.9141, 74.8560),
    "davanagere": (14.4644, 75.9218),
    "dharwad": (15.4589, 75.0078),
    "gadag": (15.4315, 75.6355),
    "hassan": (13.0033, 76.1004),
    "haveri": (14.7951, 75.3991),
    "kalaburagi": (17.3297, 76.8343),
    "kodagu": (12.3375, 75.8069),
    "kolar": (13.1367, 78.1292),
    "koppal": (15.3500, 76.1500),
    "mandya": (12.5218, 76.8951),
    "mysuru": (12.2958, 76.6394),
    "raichur": (16.2120, 77.3439),
    "ramanagara": (12.7209, 77.2799),
    "shivamogga": (13.9299, 75.5681),
    "tumakuru": (13.3379, 77.1173),
    "udupi": (13.3409, 74.7421),
    "uttara kannada": (14.7945, 74.6869),
    "vijayanagara": (15.2689, 76.3909),
    "vijayapura": (16.8302, 75.7100),
    "yadgir": (16.7700, 77.1376),
    # Other major Indian districts/cities
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "chennai": (13.0827, 80.2707),
    "kolkata": (22.5726, 88.3639),
    "hyderabad": (17.3850, 78.4867),
    "pune": (18.5204, 73.8567),
    "ahmedabad": (23.0225, 72.5714),
    "jaipur": (26.9124, 75.7873),
    "lucknow": (26.8467, 80.9462),
    "patna": (25.5941, 85.1376),
    "guwahati": (26.1445, 91.7362),
    "kochi": (9.9312, 76.2673),
    "bhopal": (23.2599, 77.4126),
    "chandigarh": (30.7333, 76.7794),
}

# Documented disease-specific thresholds (per 100,000 population per reporting period)
# and clinical severity baselines.
# Thresholds are aligned with standard public health surveillance strata:
#   - High-incidence endemic/seasonal diseases (Influenza, Dengue, COVID-19, Malaria, TB)
#   - Zero/low-tolerance epidemic-prone diseases (Cholera, Measles, Diphtheria, Polio, H5N1)
DISEASE_CATALOG: Dict[str, Dict[str, Any]] = {
    "Influenza": {
        "category": "Respiratory",
        "transmission": "Respiratory droplets / aerosols",
        "incidence_thresholds": {"low": 1.0, "moderate": 5.0, "high": 15.0, "very_high": 30.0},
        "cfr_thresholds": {"moderate": 0.1, "high": 0.5, "severe": 2.0},
        "baseline_severity": "Moderate",
        "stale_days": 30,
        "who_indicator": None,
        "color": "#38bdf8",
        "prevention": [
            "Annual influenza vaccination",
            "Hand hygiene and respiratory etiquette",
            "Avoid close contact when symptomatic",
            "Seek early antiviral treatment if high-risk",
        ],
    },
    "Dengue": {
        "category": "Vector-borne",
        "transmission": "Aedes aegypti / albopictus mosquito bite",
        "incidence_thresholds": {"low": 1.0, "moderate": 5.0, "high": 15.0, "very_high": 35.0},
        "cfr_thresholds": {"moderate": 0.2, "high": 1.0, "severe": 2.5},
        "baseline_severity": "Moderate",
        "stale_days": 30,
        "who_indicator": None,
        "color": "#ef4444",
        "prevention": [
            "Eliminate standing water containers weekly",
            "Use EPA-approved mosquito repellents and nets",
            "Wear long-sleeved protective clothing",
            "Monitor warning signs (bleeding, persistent vomiting)",
        ],
    },
    "Malaria": {
        "category": "Vector-borne",
        "transmission": "Anopheles mosquito bite",
        "incidence_thresholds": {"low": 2.0, "moderate": 10.0, "high": 25.0, "very_high": 100.0},
        "cfr_thresholds": {"moderate": 0.2, "high": 1.0, "severe": 3.0},
        "baseline_severity": "High",
        "stale_days": 450,  # WHO annual indicator
        "who_indicator": "MALARIA_TOTAL_CASES",
        "color": "#f59e0b",
        "prevention": [
            "Sleep under insecticide-treated bed nets (ITNs)",
            "Indoor residual spraying in high-risk zones",
            "Prompt diagnostic testing for fever",
            "Remove stagnant breeding pools",
        ],
    },
    "COVID-19": {
        "category": "Respiratory",
        "transmission": "Airborne / respiratory droplets",
        "incidence_thresholds": {"low": 10.0, "moderate": 50.0, "high": 200.0, "very_high": 1000.0},
        "cfr_thresholds": {"moderate": 0.5, "high": 1.5, "severe": 3.0},
        "baseline_severity": "Moderate",
        "stale_days": 60,
        "who_indicator": None,
        "official_api": "https://disease.sh/v3/covid-19/countries",
        "color": "#8b5cf6",
        "prevention": [
            "Stay up to date with recommended COVID-19 vaccines",
            "Improve indoor ventilation",
            "Masking in crowded settings during surges",
            "Test and isolate if symptomatic",
        ],
    },
    "Tuberculosis": {
        "category": "Bacterial / Respiratory",
        "transmission": "Airborne droplets (Mycobacterium tuberculosis)",
        "incidence_thresholds": {"low": 10.0, "moderate": 40.0, "high": 100.0, "very_high": 300.0},
        "cfr_thresholds": {"moderate": 2.0, "high": 8.0, "severe": 15.0},
        "baseline_severity": "High",
        "stale_days": 450,
        "who_indicator": "TB_c_newinc",
        "color": "#ec4899",
        "prevention": [
            "Complete full prescribed DOTS antibiotic course",
            "Early screening for persistent cough (>2 weeks)",
            "Good ventilation and UV exposure indoors",
            "BCG vaccination in infancy per national policy",
        ],
    },
    "Cholera": {
        "category": "Waterborne",
        "transmission": "Contaminated water or food (Vibrio cholerae)",
        "incidence_thresholds": {"low": 0.1, "moderate": 1.0, "high": 5.0, "very_high": 20.0},
        "cfr_thresholds": {"moderate": 0.5, "high": 1.0, "severe": 2.0},
        "baseline_severity": "High",
        "stale_days": 450,
        "who_indicator": "WHS3_40",
        "color": "#06b6d4",
        "prevention": [
            "Drink boiled, chlorinated, or sealed safe water",
            "Strict handwashing with soap before eating",
            "Immediate oral rehydration therapy (ORS) for diarrhea",
            "Proper sanitation and sewage management",
        ],
    },
    "Typhoid": {
        "category": "Waterborne / Bacterial",
        "transmission": "Contaminated water or food (Salmonella Typhi)",
        "incidence_thresholds": {"low": 1.0, "moderate": 4.0, "high": 12.0, "very_high": 25.0},
        "cfr_thresholds": {"moderate": 0.3, "high": 1.0, "severe": 2.0},
        "baseline_severity": "Moderate",
        "stale_days": 30,
        "who_indicator": None,
        "color": "#14b8a6",
        "prevention": [
            "Typhoid conjugate vaccination",
            "Consume safe treated water and cooked food",
            "Hand hygiene after toilet use and before meals",
            "Report clusters to local health authority",
        ],
    },
    "Chikungunya": {
        "category": "Vector-borne",
        "transmission": "Aedes mosquito bite",
        "incidence_thresholds": {"low": 1.0, "moderate": 5.0, "high": 12.0, "very_high": 25.0},
        "cfr_thresholds": {"moderate": 0.1, "high": 0.5, "severe": 1.0},
        "baseline_severity": "Moderate",
        "stale_days": 30,
        "who_indicator": None,
        "color": "#f97316",
        "prevention": [
            "Remove stagnant water around homes",
            "Use mosquito repellents and window screens",
            "Supportive hydration and joint pain care",
            "Avoid mosquito bites during illness to halt spread",
        ],
    },
    "Leptospirosis": {
        "category": "Zoonotic / Waterborne",
        "transmission": "Floodwater/soil contaminated with animal urine",
        "incidence_thresholds": {"low": 0.5, "moderate": 2.0, "high": 6.0, "very_high": 15.0},
        "cfr_thresholds": {"moderate": 1.0, "high": 5.0, "severe": 10.0},
        "baseline_severity": "High",
        "stale_days": 30,
        "who_indicator": None,
        "color": "#84cc16",
        "prevention": [
            "Avoid wading in floodwater without waterproof boots",
            "Wash exposed skin thoroughly after rain/flood contact",
            "Rodent control and safe food storage",
            "Early antibiotic therapy when fever follows exposure",
        ],
    },
    "Measles": {
        "category": "Vaccine-preventable",
        "transmission": "Airborne respiratory droplets",
        "incidence_thresholds": {"low": 0.1, "moderate": 0.5, "high": 2.0, "very_high": 10.0},
        "cfr_thresholds": {"moderate": 0.2, "high": 1.0, "severe": 3.0},
        "baseline_severity": "High",
        "stale_days": 450,
        "who_indicator": "WHS3_62",
        "color": "#e11d48",
        "prevention": [
            "Two-dose MMR / MR vaccination coverage (>95%)",
            "Rapid isolation of suspected rash/fever cases",
            "Vitamin A supplementation per WHO protocol",
            "Immediate contact tracing in outbreaks",
        ],
    },
    "Diphtheria": {
        "category": "Vaccine-preventable",
        "transmission": "Respiratory droplets / close contact",
        "incidence_thresholds": {"low": 0.02, "moderate": 0.1, "high": 0.5, "very_high": 2.0},
        "cfr_thresholds": {"moderate": 2.0, "high": 5.0, "severe": 10.0},
        "baseline_severity": "High",
        "stale_days": 450,
        "who_indicator": "WHS3_41",
        "color": "#a855f7",
        "prevention": [
            "Routine DTP / Tdap vaccination & boosters",
            "Early antitoxin and antibiotic therapy",
            "Isolate confirmed cases until non-infectious",
            "Prophylaxis for close contacts",
        ],
    },
    "Pertussis": {
        "category": "Vaccine-preventable",
        "transmission": "Respiratory droplets",
        "incidence_thresholds": {"low": 0.05, "moderate": 0.3, "high": 1.5, "very_high": 5.0},
        "cfr_thresholds": {"moderate": 0.5, "high": 2.0, "severe": 5.0},
        "baseline_severity": "Moderate",
        "stale_days": 450,
        "who_indicator": "WHS3_43",
        "color": "#0ea5e9",
        "prevention": [
            "DTP childhood immunization and maternal Tdap",
            "Prompt macrolide antibiotic treatment",
            "Protect infants from symptomatic contacts",
        ],
    },
    "Leprosy": {
        "category": "Bacterial / Neglected Tropical",
        "transmission": "Prolonged close droplet contact",
        "incidence_thresholds": {"low": 0.5, "moderate": 3.0, "high": 8.0, "very_high": 20.0},
        "cfr_thresholds": {"moderate": 0.5, "high": 2.0, "severe": 5.0},
        "baseline_severity": "Moderate",
        "stale_days": 450,
        "who_indicator": "WHS3_45",
        "color": "#eab308",
        "prevention": [
            "Early detection and multi-drug therapy (MDT)",
            "Screening household contacts of confirmed cases",
            "Prevent disability through nerve-damage monitoring",
        ],
    },
    "Poliomyelitis": {
        "category": "Vaccine-preventable",
        "transmission": "Fecal-oral route",
        "incidence_thresholds": {"low": 0.001, "moderate": 0.01, "high": 0.05, "very_high": 0.2},
        "cfr_thresholds": {"moderate": 1.0, "high": 5.0, "severe": 10.0},
        "baseline_severity": "Severe",
        "stale_days": 450,
        "who_indicator": "WHS3_49",
        "color": "#dc2626",
        "prevention": [
            "Universal OPV / IPV vaccination schedule",
            "Acute flaccid paralysis (AFP) active surveillance",
            "Sanitation and safe water hygiene",
        ],
    },
}

DEFAULT_THRESHOLDS = {
    "category": "Infectious Disease",
    "transmission": "See official public health guidance",
    "incidence_thresholds": {"low": 1.0, "moderate": 5.0, "high": 15.0, "very_high": 30.0},
    "cfr_thresholds": {"moderate": 0.5, "high": 2.0, "severe": 5.0},
    "baseline_severity": "Moderate",
    "stale_days": 45,
    "who_indicator": None,
    "color": "#64748b",
    "prevention": [
        "Follow local public health department advisories",
        "Practice standard hygiene and seek timely medical evaluation",
        "Report suspected clusters to surveillance authorities",
    ],
}

DISEASE_ALIASES = {
    "flu": "Influenza",
    "h1n1": "Influenza",
    "h5n1": "Influenza",
    "covid": "COVID-19",
    "covid19": "COVID-19",
    "covid-19": "COVID-19",
    "sars-cov-2": "COVID-19",
    "tb": "Tuberculosis",
    "tuberculosis": "Tuberculosis",
    "dengue fever": "Dengue",
    "malaria": "Malaria",
    "cholera": "Cholera",
    "typhoid": "Typhoid",
    "typhoid fever": "Typhoid",
    "chikungunya": "Chikungunya",
    "leptospirosis": "Leptospirosis",
    "measles": "Measles",
    "diphtheria": "Diphtheria",
    "pertussis": "Pertussis",
    "whooping cough": "Pertussis",
    "leprosy": "Leprosy",
    "polio": "Poliomyelitis",
    "poliomyelitis": "Poliomyelitis",
}

# In-memory cache of official API fetch
_MEMORY_CACHE: Dict[str, Any] = {"timestamp": 0, "payload": None}


def normalize_disease_name(name: Any) -> str:
    if name is None or (isinstance(name, float) and math.isnan(name)):
        return "Unknown"
    raw = str(name).strip()
    if not raw:
        return "Unknown"
    low = raw.lower()
    if low in DISEASE_ALIASES:
        return DISEASE_ALIASES[low]
    for canonical in DISEASE_CATALOG:
        if canonical.lower() == low:
            return canonical
    return raw.title()


def get_disease_meta(disease: str) -> Dict[str, Any]:
    norm = normalize_disease_name(disease)
    return DISEASE_CATALOG.get(norm, DEFAULT_THRESHOLDS)


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        if math.isnan(val) or math.isinf(val):
            return None
        return float(val)
    try:
        s = str(val).strip().replace(",", "")
        if not s or s.lower() in ("nan", "none", "null", "na", "n/a", "-", "unknown"):
            return None
        f = float(s)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except Exception:
        return None


def _safe_int(val: Any) -> Optional[int]:
    f = _safe_float(val)
    if f is None:
        return None
    return int(round(f))


def _is_stale(report_date: Optional[str], disease: str) -> bool:
    if not report_date:
        return True
    try:
        dt = pd.to_datetime(report_date, errors="coerce")
        if pd.isna(dt):
            return True
        now = pd.Timestamp.utcnow().tz_localize(None)
        if getattr(dt, "tzinfo", None) is not None:
            dt = dt.tz_localize(None)
        age_days = (now - dt).days
        return age_days > int(get_disease_meta(disease).get("stale_days", 45))
    except Exception:
        return True


def compute_incidence(reported_cases: Optional[float], population: Optional[float]) -> Optional[float]:
    if reported_cases is None or population is None or population <= 0:
        return None
    return round((float(reported_cases) / float(population)) * 100000.0, 4)


def compute_risk_level(
    disease: str,
    incidence: Optional[float],
    reported_cases: Optional[float] = None,
    baseline_ratio: Optional[float] = None,
) -> Tuple[str, str]:
    """
    Classify epidemiological risk as:
    Low | Moderate | High | Very High | Insufficient data
    Uses disease-specific incidence per 100,000 thresholds.
    """
    if reported_cases is None:
        return "Insufficient data", "Reported case count is missing."

    meta = get_disease_meta(disease)
    th = meta["incidence_thresholds"]

    if incidence is not None:
        if incidence >= th["very_high"]:
            level = "Very High"
            reason = f"Incidence {incidence:.2f}/100k ≥ {th['very_high']}/100k threshold for {disease}."
        elif incidence >= th["high"]:
            level = "High"
            reason = f"Incidence {incidence:.2f}/100k ≥ {th['high']}/100k threshold for {disease}."
        elif incidence >= th["moderate"]:
            level = "Moderate"
            reason = f"Incidence {incidence:.2f}/100k ≥ {th['moderate']}/100k threshold for {disease}."
        else:
            level = "Low"
            reason = f"Incidence {incidence:.2f}/100k < {th['moderate']}/100k threshold for {disease}."
        # Escalate by one level if sharply above historical baseline (>= 2.0x)
        if baseline_ratio is not None and baseline_ratio >= 2.0:
            order = ["Low", "Moderate", "High", "Very High"]
            idx = order.index(level)
            if idx < len(order) - 1:
                level = order[idx + 1]
                reason += f" Escalated due to {baseline_ratio:.2f}× historical baseline surge."
        return level, reason

    # No population denominator — never invent an incidence; explicitly return Insufficient data
    return (
        "Insufficient data",
        "Population denominator missing; cannot compute disease-specific incidence per 100,000.",
    )


def compute_severity(
    disease: str,
    reported_cases: Optional[float],
    confirmed_cases: Optional[float] = None,
    deaths: Optional[float] = None,
    growth_ratio: Optional[float] = None,
) -> Tuple[str, str]:
    """
    Compute clinical severity SEPARATELY from risk level and model confidence:
    Low | Moderate | High | Severe | Insufficient data
    """
    if reported_cases is None and confirmed_cases is None and deaths is None:
        return "Insufficient data", "Clinical case and mortality indicators are missing."

    meta = get_disease_meta(disease)
    cfr_th = meta["cfr_thresholds"]
    denom = confirmed_cases if (confirmed_cases is not None and confirmed_cases > 0) else reported_cases

    if deaths is not None and denom is not None and denom > 0:
        cfr_pct = (float(deaths) / float(denom)) * 100.0
        if cfr_pct >= cfr_th["severe"]:
            return "Severe", f"Case fatality ratio {cfr_pct:.2f}% ≥ {cfr_th['severe']}% ({disease} threshold)."
        if cfr_pct >= cfr_th["high"]:
            return "High", f"Case fatality ratio {cfr_pct:.2f}% ≥ {cfr_th['high']}% ({disease} threshold)."
        if cfr_pct >= cfr_th["moderate"]:
            return "Moderate", f"Case fatality ratio {cfr_pct:.2f}% ≥ {cfr_th['moderate']}% ({disease} threshold)."
        # Zero/low CFR: consider baseline clinical severity & growth surge
        if growth_ratio is not None and growth_ratio >= 2.0:
            return "High", f"Low observed CFR ({cfr_pct:.2f}%) but rapid surge ({growth_ratio:.2f}× prior period)."
        return "Low", f"Observed CFR {cfr_pct:.2f}% below {disease} moderate threshold ({cfr_th['moderate']}%)."

    # No mortality data — rely transparently on documented disease clinical baseline only if cases > 0
    if denom is not None and denom > 0:
        base = meta.get("baseline_severity", "Moderate")
        note = f"Deaths unavailable; using documented clinical baseline severity ({base}) for {disease}."
        if growth_ratio is not None and growth_ratio >= 2.0 and base in ("Low", "Moderate"):
            return "High", note + f" Escalated due to {growth_ratio:.2f}× case surge."
        return base, note

    return "Insufficient data", "Insufficient clinical indicators (confirmed cases / deaths missing)."


def compute_hotspot_status(
    recent_cases: Optional[float],
    baseline_mean: Optional[float],
    baseline_std: Optional[float] = None,
    risk_level: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Hotspot status:
    Active | Emerging | No active hotspot | Insufficient data
    Uses historical baseline comparison (ratio / z-score). NEVER treats missing
    data as 'No active hotspot'.
    """
    if recent_cases is None:
        return "Insufficient data", "Current case count is missing; cannot assess hotspot status."

    if baseline_mean is None or baseline_mean <= 0:
        return (
            "Insufficient data",
            "Historical baseline unavailable for this location and disease; cannot classify hotspot.",
        )

    ratio = float(recent_cases) / float(baseline_mean)
    z_score = None
    if baseline_std is not None and baseline_std > 0:
        z_score = (float(recent_cases) - float(baseline_mean)) / float(baseline_std)

    if ratio >= 1.5 or (z_score is not None and z_score >= 2.0) or (risk_level == "Very High" and ratio >= 1.2):
        z_txt = f", z={z_score:.2f}" if z_score is not None else ""
        return "Active", f"Recent cases ({recent_cases:.0f}) are {ratio:.2f}× historical baseline ({baseline_mean:.1f}{z_txt})."

    if ratio >= 1.15 or (z_score is not None and z_score >= 1.0):
        z_txt = f", z={z_score:.2f}" if z_score is not None else ""
        return "Emerging", f"Recent cases ({recent_cases:.0f}) are {ratio:.2f}× historical baseline ({baseline_mean:.1f}{z_txt})."

    return "No active hotspot", f"Recent cases ({recent_cases:.0f}) are within baseline ({baseline_mean:.1f}, {ratio:.2f}×)."


def compute_model_confidence(
    source_type: str,
    geographic_level: str,
    has_population: bool,
    has_confirmed: bool,
    has_deaths: bool,
    has_baseline: bool,
    is_stale: bool,
    sample_size: int = 1,
) -> Tuple[float, Dict[str, Any]]:
    """
    Estimate data/prediction confidence (0–100) from data quality, specificity,
    sample size, freshness, and source authority.
    Kept strictly separate from disease risk and clinical severity.
    """
    source_weights = {
        "official_api": 42,
        "official_who": 45,
        "official_diseasesh": 40,
        "uploaded_csv": 26,
        "synthetic_demo": 18,
        "local_history": 22,
    }
    base = source_weights.get(source_type, 20)

    completeness = 0
    if has_population:
        completeness += 10
    if has_confirmed:
        completeness += 10
    if has_deaths:
        completeness += 8
    if has_baseline:
        completeness += 10

    geo_bonus = {"district": 10, "city": 10, "state": 6, "country": 4}.get(geographic_level, 0)
    sample_bonus = min(10, int(round(math.log1p(max(0, sample_size)) * 2.5)))
    stale_penalty = -15 if is_stale else 0

    score = max(10.0, min(98.0, float(base + completeness + geo_bonus + sample_bonus + stale_penalty)))
    breakdown = {
        "source_authority": base,
        "data_completeness": completeness,
        "geographic_specificity": geo_bonus,
        "sample_size_bonus": sample_bonus,
        "freshness_penalty": stale_penalty,
        "note": "Confidence reflects data reliability and coverage — NOT disease risk or severity.",
    }
    return round(score, 1), breakdown


def _find_col(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    low_map = {str(c).strip().lower(): c for c in df.columns}
    for cand in candidates:
        if cand.lower() in low_map:
            return low_map[cand.lower()]
    return None


def validate_and_preprocess_csv(
    source: Any,
    source_name: str = "uploaded_dataset.csv",
    source_url: Optional[str] = None,
    source_type: str = "uploaded_csv",
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Validate, clean, deduplicate, and score any disease surveillance CSV.
    Returns (canonical_df, validation_report).
    """
    if isinstance(source, pd.DataFrame):
        raw = source.copy()
    else:
        raw = pd.read_csv(source)

    rows_input = int(len(raw))
    raw_cols = [str(c) for c in raw.columns]

    # Map flexible input column names
    country_col = _find_col(raw, ["country", "nation"])
    state_col = _find_col(raw, ["state", "province", "region"])
    district_col = _find_col(raw, ["district", "city", "location", "county"])
    geo_col = _find_col(raw, ["geographic_level", "geo_level", "level"])
    disease_col = _find_col(raw, ["disease", "disease_name", "disease_type", "illness"])
    date_col = _find_col(raw, ["report_date", "date", "reported_date"])
    year_col = _find_col(raw, ["year"])
    week_col = _find_col(raw, ["week", "epi_week"])
    reported_col = _find_col(raw, ["reported_cases", "suspected_cases", "cases", "count", "occurrences"])
    confirmed_col = _find_col(raw, ["confirmed_cases", "lab_confirmed"])
    deaths_col = _find_col(raw, ["deaths", "fatalities", "mortality"])
    pop_col = _find_col(raw, ["population", "pop"])
    prev_week_col = _find_col(raw, ["previous_week_cases", "prev_week_cases"])
    prev_month_col = _find_col(raw, ["previous_month_cases", "prev_month_cases"])
    src_url_col = _find_col(raw, ["source_url", "source"])
    updated_col = _find_col(raw, ["last_updated", "updated_at"])

    errors: List[str] = []
    warnings: List[str] = []
    if disease_col is None:
        errors.append("Missing required column: disease / disease_name.")
    if reported_col is None and confirmed_col is None:
        errors.append("Missing case count column (reported_cases / suspected_cases / confirmed_cases / cases).")

    exact_dups = int(raw.duplicated().sum())
    df = raw.drop_duplicates().copy()

    # Build normalized working frame
    norm = pd.DataFrame(index=df.index)
    norm["country"] = (
        df[country_col].astype(str).str.strip().replace({"nan": "India", "": "India"})
        if country_col else "India"
    )
    norm["state"] = (
        df[state_col].astype(str).str.strip().replace({"nan": "", "None": ""})
        if state_col else ""
    )
    norm["district"] = (
        df[district_col].astype(str).str.strip().replace({"nan": "", "None": ""})
        if district_col else ""
    )
    if geo_col:
        norm["geographic_level"] = df[geo_col].astype(str).str.strip().str.lower().replace({"nan": "", "none": ""})
    else:
        norm["geographic_level"] = np.where(
            norm["district"] != "",
            "district",
            np.where(norm["state"] != "", "state", "country"),
        )
    norm["disease"] = df[disease_col].apply(normalize_disease_name) if disease_col else "Unknown"

    if date_col:
        parsed_dt = pd.to_datetime(df[date_col], errors="coerce")
        invalid_dates = int(parsed_dt.isna().sum())
        if invalid_dates > 0:
            warnings.append(f"{invalid_dates} row(s) had invalid or missing dates.")
        norm["report_date"] = parsed_dt.dt.strftime("%Y-%m-%d").where(parsed_dt.notna(), None)
        norm["year"] = parsed_dt.dt.year.where(parsed_dt.notna(), None)
        norm["week"] = parsed_dt.dt.isocalendar().week.astype("Int64").where(parsed_dt.notna(), None)
    else:
        invalid_dates = rows_input
        norm["report_date"] = None
        norm["year"] = df[year_col].apply(_safe_int) if year_col else None
        norm["week"] = df[week_col].apply(_safe_int) if week_col else None

    if year_col:
        norm["year"] = norm["year"].fillna(df[year_col].apply(_safe_int))
    if week_col:
        norm["week"] = norm["week"].fillna(df[week_col].apply(_safe_int))

    # Numeric coercion preserving NaN (never silently zero-fill missing data)
    norm["reported_cases"] = df[reported_col].apply(_safe_float) if reported_col else np.nan
    norm["confirmed_cases"] = df[confirmed_col].apply(_safe_float) if confirmed_col else np.nan
    # If only confirmed_cases present, set reported_cases = confirmed_cases only where missing
    norm["deaths"] = df[deaths_col].apply(_safe_float) if deaths_col else np.nan
    norm["population"] = df[pop_col].apply(_safe_float) if pop_col else np.nan
    norm["prev_week_cases"] = df[prev_week_col].apply(_safe_float) if prev_week_col else np.nan
    norm["prev_month_cases"] = df[prev_month_col].apply(_safe_float) if prev_month_col else np.nan
    norm["source_url"] = (
        df[src_url_col].astype(str).str.strip().replace({"nan": source_url or f"local://{source_name}"})
        if src_url_col else (source_url or f"local://{source_name}")
    )
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    norm["last_updated"] = (
        df[updated_col].astype(str).str.strip().replace({"nan": now_iso, "": now_iso})
        if updated_col else now_iso
    )

    # Detect synthetic/inconsistent population per district (e.g., random pop values)
    synthetic_detected = False
    if pop_col and "district" in norm.columns:
        pop_check = norm[norm["district"] != ""].groupby("district")["population"].agg(["nunique", "min", "max"])
        inconsistent = pop_check[(pop_check["nunique"] > 3) & (pop_check["max"] > pop_check["min"] * 2.0)]
        if len(inconsistent) > 0:
            synthetic_detected = True
            warnings.append(
                f"Detected inconsistent population values across rows for {len(inconsistent)} district(s) "
                f"(e.g. {inconsistent.index[0]}: {int(inconsistent.iloc[0]['min']):,}–{int(inconsistent.iloc[0]['max']):,}). "
                "Dataset appears to contain synthetic/randomized rows; labeled accordingly."
            )

    effective_source_type = "synthetic_demo" if synthetic_detected and source_type == "uploaded_csv" else source_type

    # Detect & aggregate duplicate (country, state, district, disease, report_date) keys
    key_cols = ["country", "state", "district", "geographic_level", "disease", "report_date"]
    key_dups = int(norm.duplicated(subset=key_cols).sum())
    if key_dups > 0:
        warnings.append(
            f"Merged {key_dups} duplicate record(s) sharing the same (country, state, district, disease, report_date)."
        )
        agg_spec = {
            "year": "first",
            "week": "first",
            "reported_cases": lambda s: s.sum(min_count=1),
            "confirmed_cases": lambda s: s.sum(min_count=1),
            "deaths": lambda s: s.sum(min_count=1),
            "population": "median",
            "prev_week_cases": lambda s: s.mean(),
            "prev_month_cases": lambda s: s.mean(),
            "source_url": "first",
            "last_updated": "max",
        }
        norm = norm.groupby(key_cols, dropna=False, as_index=False).agg(agg_spec)

    # Historical baselines per (country, state, district, disease)
    group_key = ["country", "state", "district", "disease"]
    stats = (
        norm.groupby(group_key, dropna=False)["reported_cases"]
        .agg(["mean", "std", "count"])
        .reset_index()
        .rename(columns={"mean": "baseline_mean_tmp", "std": "baseline_std_tmp", "count": "baseline_count_tmp"})
    )
    norm = norm.merge(stats, on=group_key, how="left")

    # Precompute report age once (vectorized!) instead of calling pd.to_datetime per row
    now_naive = pd.Timestamp.utcnow().tz_localize(None)
    rep_dts = pd.to_datetime(norm["report_date"], errors="coerce")
    age_days_series = (now_naive - rep_dts).dt.days
    norm["age_days_tmp"] = age_days_series

    # Row-level scoring
    out_rows = []
    stale_count = 0
    insufficient_count = 0
    for row in norm.itertuples(index=False):
        r_cases = _safe_float(row.reported_cases)
        c_cases = _safe_float(row.confirmed_cases)
        d_count = _safe_float(row.deaths)
        pop = _safe_float(row.population)
        pw = _safe_float(row.prev_week_cases)
        pm = _safe_float(row.prev_month_cases)
        b_mean = _safe_float(row.baseline_mean_tmp)
        b_std = _safe_float(row.baseline_std_tmp)
        b_count = int(row.baseline_count_tmp) if row.baseline_count_tmp is not None and not pd.isna(row.baseline_count_tmp) else 0

        # Choose best available baseline: historical group mean (>=3 rows), else prev_week/prev_month
        eff_baseline = b_mean if (b_count >= 3 and b_mean is not None and b_mean > 0) else (pw or pm)
        growth_ratio = (r_cases / eff_baseline) if (r_cases is not None and eff_baseline and eff_baseline > 0) else None
        inc = compute_incidence(r_cases, pop)
        age_val = row.age_days_tmp
        stale = True if (age_val is None or pd.isna(age_val)) else (int(age_val) > int(get_disease_meta(row.disease).get("stale_days", 45)))
        if stale:
            stale_count += 1

        risk_level, risk_reason = compute_risk_level(row.disease, inc, r_cases, baseline_ratio=growth_ratio)
        severity, sev_reason = compute_severity(row.disease, r_cases, c_cases, d_count, growth_ratio=growth_ratio)
        hotspot_status, hotspot_reason = compute_hotspot_status(
            r_cases, eff_baseline, b_std if b_count >= 3 else None, risk_level=risk_level
        )
        conf, _ = compute_model_confidence(
            source_type=effective_source_type,
            geographic_level=row.geographic_level or "district",
            has_population=pop is not None and pop > 0,
            has_confirmed=c_cases is not None,
            has_deaths=d_count is not None,
            has_baseline=eff_baseline is not None and eff_baseline > 0,
            is_stale=stale,
            sample_size=b_count,
        )

        reasons = []
        if risk_level == "Insufficient data":
            reasons.append(risk_reason)
        if severity == "Insufficient data":
            reasons.append(sev_reason)
        if hotspot_status == "Insufficient data":
            reasons.append(hotspot_reason)
        if reasons:
            insufficient_count += 1

        yr = _safe_int(row.year)
        wk = _safe_int(row.week)
        dist_key = str(row.district or "").strip().lower()
        coords = DISTRICT_COORDS.get(dist_key)
        if coords is None:
            iso = COUNTRY_NAME_TO_ISO.get(str(row.country or "").strip().lower())
            if iso:
                coords = (COUNTRY_META[iso]["lat"], COUNTRY_META[iso]["lon"])

        out_rows.append({
            "country": row.country or "India",
            "state": row.state or "",
            "district": row.district or "",
            "geographic_level": row.geographic_level or ("district" if row.district else ("state" if row.state else "country")),
            "disease": row.disease,
            "report_date": row.report_date or "",
            "year": yr if yr is not None else "",
            "week": wk if wk is not None else "",
            "reported_cases": _safe_int(r_cases) if r_cases is not None else None,
            "confirmed_cases": _safe_int(c_cases) if c_cases is not None else None,
            "deaths": _safe_int(d_count) if d_count is not None else None,
            "population": _safe_int(pop) if pop is not None else None,
            "incidence_per_100000": inc,
            "risk_level": risk_level,
            "severity": severity,
            "hotspot_status": hotspot_status,
            "model_confidence": conf,
            "source_url": row.source_url,
            "last_updated": row.last_updated,
            # Extra internal metadata (stripped on canonical CSV export)
            "source_type": effective_source_type,
            "source_name": source_name,
            "is_stale": stale,
            "risk_reason": risk_reason,
            "severity_reason": sev_reason,
            "hotspot_reason": hotspot_reason,
            "insufficient_data_reason": " ".join(reasons) if reasons else "",
            "lat": coords[0] if coords else None,
            "lon": coords[1] if coords else None,
        })

    clean_df = pd.DataFrame(out_rows)
    missing_summary = {}
    for col in ("reported_cases", "confirmed_cases", "deaths", "population", "report_date"):
        if col in clean_df.columns:
            miss = int(clean_df[col].isna().sum() + (clean_df[col] == "").sum()) if clean_df[col].dtype == object else int(clean_df[col].isna().sum())
            if miss > 0:
                missing_summary[col] = miss

    report = {
        "source_name": source_name,
        "source_type": effective_source_type,
        "synthetic_data_detected": synthetic_detected,
        "rows_input": rows_input,
        "rows_after_cleaning": int(len(clean_df)),
        "exact_duplicates_removed": exact_dups,
        "key_duplicates_merged": key_dups,
        "invalid_dates": invalid_dates,
        "stale_records": stale_count,
        "insufficient_data_records": insufficient_count,
        "missing_values": missing_summary,
        "original_columns": raw_cols,
        "diseases_found": sorted(clean_df["disease"].dropna().unique().tolist()) if not clean_df.empty else [],
        "countries_found": sorted(clean_df["country"].dropna().unique().tolist()) if not clean_df.empty else [],
        "states_found": sorted([s for s in clean_df["state"].dropna().unique().tolist() if s]) if not clean_df.empty else [],
        "districts_found": sorted([d for d in clean_df["district"].dropna().unique().tolist() if d]) if not clean_df.empty else [],
        "date_range": {
            "min": str(clean_df["report_date"].replace("", np.nan).dropna().min()) if not clean_df.empty and clean_df["report_date"].replace("", np.nan).notna().any() else None,
            "max": str(clean_df["report_date"].replace("", np.nan).dropna().max()) if not clean_df.empty and clean_df["report_date"].replace("", np.nan).notna().any() else None,
        },
        "errors": errors,
        "warnings": warnings,
        "validated_at": now_iso,
    }
    return clean_df, report


def _who_fetch_indicator(indicator_code: str, disease_name: str, countries: List[str]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    url = f"https://ghoapi.azureedge.net/api/{indicator_code}"
    status = {
        "source": f"WHO GHO ({indicator_code})",
        "disease": disease_name,
        "url": url,
        "status": "error",
        "records": 0,
        "latest_year": None,
        "error": None,
    }
    rows: List[Dict[str, Any]] = []
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        filter_expr = " or ".join(f"SpatialDim eq '{c}'" for c in countries)
        r = requests.get(url, params={"$filter": filter_expr}, timeout=12, headers={"User-Agent": "DiseaseOutbreakSurveillance/2.0"})
        r.raise_for_status()
        values = [v for v in r.json().get("value", []) if v.get("NumericValue") is not None]
        # Group by country -> keep last 5 years for trend & baseline!
        by_country: Dict[str, List[Dict[str, Any]]] = {}
        for v in values:
            iso = v.get("SpatialDim")
            if iso in COUNTRY_META:
                by_country.setdefault(iso, []).append(v)

        latest_year_all = None
        for iso, items in by_country.items():
            # Deduplicate per year (keep max/latest entry)
            per_year: Dict[int, float] = {}
            for it in items:
                try:
                    yr = int(it.get("TimeDim"))
                    val = float(it.get("NumericValue"))
                    if yr not in per_year or val > per_year[yr]:
                        per_year[yr] = val
                except Exception:
                    continue
            sorted_years = sorted(per_year.keys(), reverse=True)[:5]
            if not sorted_years:
                continue
            if latest_year_all is None or sorted_years[0] > latest_year_all:
                latest_year_all = sorted_years[0]

            meta_c = COUNTRY_META[iso]
            pop = meta_c["population"]
            vals_arr = [per_year[y] for y in sorted_years]
            b_mean = float(np.mean(vals_arr[1:])) if len(vals_arr) >= 2 else None
            b_std = float(np.std(vals_arr[1:])) if len(vals_arr) >= 3 else None

            for idx, yr in enumerate(sorted_years):
                cases = vals_arr[idx]
                report_date = f"{yr}-12-31"
                inc = compute_incidence(cases, pop)
                growth = (cases / b_mean) if (idx == 0 and b_mean and b_mean > 0) else None
                risk_level, risk_reason = compute_risk_level(disease_name, inc, cases, baseline_ratio=growth)
                severity, sev_reason = compute_severity(disease_name, cases, cases, None, growth_ratio=growth)
                hotspot_status, hotspot_reason = compute_hotspot_status(
                    cases, b_mean if idx == 0 else None, b_std if idx == 0 else None, risk_level=risk_level
                )
                stale = _is_stale(report_date, disease_name)
                conf, _ = compute_model_confidence(
                    source_type="official_who",
                    geographic_level="country",
                    has_population=True,
                    has_confirmed=True,
                    has_deaths=False,
                    has_baseline=b_mean is not None and b_mean > 0,
                    is_stale=stale,
                    sample_size=len(sorted_years),
                )
                reasons = []
                if severity == "Insufficient data":
                    reasons.append(sev_reason)
                if hotspot_status == "Insufficient data":
                    reasons.append(hotspot_reason)

                rows.append({
                    "country": meta_c["name"],
                    "state": "",
                    "district": "",
                    "geographic_level": "country",
                    "disease": disease_name,
                    "report_date": report_date,
                    "year": yr,
                    "week": 52,
                    "reported_cases": int(round(cases)),
                    "confirmed_cases": int(round(cases)),
                    "deaths": None,
                    "population": pop,
                    "incidence_per_100000": inc,
                    "risk_level": risk_level,
                    "severity": severity,
                    "hotspot_status": hotspot_status,
                    "model_confidence": conf,
                    "source_url": f"https://www.who.int/data/gho/data/indicators/indicator-details/GHO/{indicator_code}",
                    "last_updated": now_iso,
                    "source_type": "official_who",
                    "source_name": f"WHO GHO ({indicator_code})",
                    "is_stale": stale,
                    "risk_reason": risk_reason,
                    "severity_reason": sev_reason,
                    "hotspot_reason": hotspot_reason,
                    "insufficient_data_reason": " ".join(reasons) if reasons else "",
                    "lat": meta_c["lat"],
                    "lon": meta_c["lon"],
                })
        status["status"] = "ok" if rows else "no_data"
        status["records"] = len(rows)
        status["latest_year"] = latest_year_all
    except Exception as exc:
        status["error"] = str(exc)
    return rows, status


def _diseasesh_fetch_covid() -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    url = "https://disease.sh/v3/covid-19/countries?sort=cases"
    status = {
        "source": "disease.sh (COVID-19)",
        "disease": "COVID-19",
        "url": url,
        "status": "error",
        "records": 0,
        "latest_year": None,
        "error": None,
    }
    rows: List[Dict[str, Any]] = []
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    wanted_names = {v["name"].lower() for v in COUNTRY_META.values()}
    wanted_names.update({"usa", "uk", "us"})
    try:
        r = requests.get(url, timeout=12, headers={"User-Agent": "DiseaseOutbreakSurveillance/2.0"})
        r.raise_for_status()
        data = r.json()
        for item in data:
            cname = str(item.get("country") or "").strip()
            iso3 = (item.get("countryInfo") or {}).get("iso3")
            if iso3 not in COUNTRY_META and cname.lower() not in wanted_names:
                continue
            cases = _safe_float(item.get("cases"))
            deaths = _safe_float(item.get("deaths"))
            pop = _safe_float(item.get("population")) or (COUNTRY_META.get(iso3, {}).get("population"))
            upd_ms = item.get("updated")
            if upd_ms:
                dt = datetime.fromtimestamp(upd_ms / 1000.0, tz=timezone.utc)
                report_date = dt.strftime("%Y-%m-%d")
                yr = dt.year
                wk = int(dt.isocalendar()[1])
                last_upd = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            else:
                report_date = now_iso[:10]
                yr = datetime.now(timezone.utc).year
                wk = int(datetime.now(timezone.utc).isocalendar()[1])
                last_upd = now_iso

            inc = compute_incidence(cases, pop)
            risk_level, risk_reason = compute_risk_level("COVID-19", inc, cases)
            severity, sev_reason = compute_severity("COVID-19", cases, cases, deaths)
            # disease.sh country summary gives cumulative totals without rolling baseline
            active = _safe_float(item.get("active"))
            today_cases = _safe_float(item.get("todayCases"))
            if today_cases is not None and today_cases > 0:
                hotspot_status = "Active" if (inc and inc >= 50) else "Emerging"
                hotspot_reason = f"Live daily report shows {int(today_cases):,} new case(s) reported."
            elif active is not None and active > 0:
                hotspot_status = "No active hotspot" if (pop and active / pop * 100000 < 10) else "Emerging"
                hotspot_reason = f"{int(active):,} active cases reported."
            else:
                hotspot_status = "Insufficient data"
                hotspot_reason = "Daily/rolling baseline unavailable from cumulative summary endpoint."

            stale = _is_stale(report_date, "COVID-19")
            conf, _ = compute_model_confidence(
                source_type="official_diseasesh",
                geographic_level="country",
                has_population=pop is not None and pop > 0,
                has_confirmed=cases is not None,
                has_deaths=deaths is not None,
                has_baseline=today_cases is not None and today_cases > 0,
                is_stale=stale,
                sample_size=5,
            )
            info = item.get("countryInfo") or {}
            rows.append({
                "country": COUNTRY_META[iso3]["name"] if iso3 in COUNTRY_META else cname,
                "state": "",
                "district": "",
                "geographic_level": "country",
                "disease": "COVID-19",
                "report_date": report_date,
                "year": yr,
                "week": wk,
                "reported_cases": _safe_int(cases),
                "confirmed_cases": _safe_int(cases),
                "deaths": _safe_int(deaths),
                "population": _safe_int(pop),
                "incidence_per_100000": inc,
                "risk_level": risk_level,
                "severity": severity,
                "hotspot_status": hotspot_status,
                "model_confidence": conf,
                "source_url": "https://disease.sh/v3/covid-19/countries",
                "last_updated": last_upd,
                "source_type": "official_diseasesh",
                "source_name": "disease.sh (JHU / WHO / CDC)",
                "is_stale": stale,
                "risk_reason": risk_reason,
                "severity_reason": sev_reason,
                "hotspot_reason": hotspot_reason,
                "insufficient_data_reason": hotspot_reason if hotspot_status == "Insufficient data" else "",
                "lat": _safe_float(info.get("lat")) or (COUNTRY_META.get(iso3, {}).get("lat")),
                "lon": _safe_float(info.get("long")) or (COUNTRY_META.get(iso3, {}).get("lon")),
            })
        status["status"] = "ok" if rows else "no_data"
        status["records"] = len(rows)
        status["latest_year"] = max((r["year"] for r in rows), default=None)
    except Exception as exc:
        status["error"] = str(exc)
    return rows, status


def fetch_official_surveillance(force_refresh: bool = False) -> Dict[str, Any]:
    """Fetch & cache official WHO GHO + disease.sh country-level surveillance records.
    Uses stale-while-revalidate disk cache so dashboard loads never block on external APIs!
    """
    from concurrent.futures import ThreadPoolExecutor

    now = time.time()
    if not force_refresh and _MEMORY_CACHE["payload"] and (now - _MEMORY_CACHE["timestamp"] < CACHE_TTL_SECONDS):
        return _MEMORY_CACHE["payload"]

    if not force_refresh and os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if cached.get("rows"):
                # Serve cached official snapshot immediately (< 10 ms) instead of blocking the UI!
                _MEMORY_CACHE["timestamp"] = now
                _MEMORY_CACHE["payload"] = cached
                return cached
        except Exception:
            pass

    countries = list(COUNTRY_META.keys())
    all_rows: List[Dict[str, Any]] = []
    sources_status: List[Dict[str, Any]] = []

    who_indicators = [
        ("MALARIA_TOTAL_CASES", "Malaria"),
        ("WHS3_62", "Measles"),
        ("WHS3_41", "Diphtheria"),
        ("WHS3_43", "Pertussis"),
        ("WHS3_45", "Leprosy"),
        ("WHS3_40", "Cholera"),
        ("TB_c_newinc", "Tuberculosis"),
        ("WHS3_49", "Poliomyelitis"),
    ]
    with ThreadPoolExecutor(max_workers=6) as ex:
        who_futs = [ex.submit(_who_fetch_indicator, code, disease, countries) for code, disease in who_indicators]
        covid_fut = ex.submit(_diseasesh_fetch_covid)
        for fut in who_futs:
            rows, st = fut.result()
            all_rows.extend(rows)
            sources_status.append(st)
        covid_rows, covid_st = covid_fut.result()
        all_rows.extend(covid_rows)
        sources_status.append(covid_st)

    payload = {
        "rows": all_rows,
        "sources_status": sources_status,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    # If live fetch completely failed and we have an older disk snapshot, fall back transparently
    if not all_rows and os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                old = json.load(f)
            old["sources_status"] = sources_status
            old["fallback_cache_used"] = True
            _MEMORY_CACHE["timestamp"] = now
            _MEMORY_CACHE["payload"] = old
            return old
        except Exception:
            pass

    try:
        ensure_dirs()
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f)
    except Exception:
        pass

    _MEMORY_CACHE["timestamp"] = now
    _MEMORY_CACHE["payload"] = payload
    return payload


# Cache preprocessed local CSVs keyed by mtime
_LOCAL_CSV_CACHE: Dict[str, Tuple[float, pd.DataFrame, Dict[str, Any]]] = {}


def load_local_surveillance_data() -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    """Load, validate, and preprocess uploaded_dataset.csv and disease_history.csv."""
    frames: List[pd.DataFrame] = []
    reports: List[Dict[str, Any]] = []

    uploaded_path = os.path.join(DATASETS_DIR, UPLOAD_FILENAME)
    if os.path.exists(uploaded_path):
        mt = os.path.getmtime(uploaded_path)
        cached = _LOCAL_CSV_CACHE.get(uploaded_path)
        if cached and cached[0] == mt:
            df_u, rep_u = cached[1], cached[2]
        else:
            df_u, rep_u = validate_and_preprocess_csv(
                uploaded_path,
                source_name="uploaded_dataset.csv",
                source_url="local://datasets/uploaded_dataset.csv",
                source_type="uploaded_csv",
            )
            _LOCAL_CSV_CACHE[uploaded_path] = (mt, df_u, rep_u)
            try:
                ensure_dirs()
                with open(VALIDATION_REPORT_PATH, "w", encoding="utf-8") as f:
                    json.dump(rep_u, f, indent=2)
            except Exception:
                pass
        frames.append(df_u)
        reports.append(rep_u)

    hist_path = os.path.join(DATASETS_DIR, "disease_history.csv")
    if os.path.exists(hist_path):
        mt = os.path.getmtime(hist_path)
        cached = _LOCAL_CSV_CACHE.get(hist_path)
        if cached and cached[0] == mt:
            df_h, rep_h = cached[1], cached[2]
        else:
            raw_h = pd.read_csv(hist_path)
            # Attach population from datasets/population.csv so incidence can be computed honestly
            pop_path = os.path.join(DATASETS_DIR, "population.csv")
            if os.path.exists(pop_path):
                pop_df = pd.read_csv(pop_path)[["district", "state", "population"]]
                raw_h = raw_h.merge(pop_df, on=["district", "state"], how="left")
            df_h, rep_h = validate_and_preprocess_csv(
                raw_h,
                source_name="disease_history.csv (placeholder)",
                source_url="synthetic://datasets/disease_history.csv",
                source_type="synthetic_demo",
            )
            _LOCAL_CSV_CACHE[hist_path] = (mt, df_h, rep_h)
        frames.append(df_h)
        reports.append(rep_h)

    if not frames:
        return pd.DataFrame(columns=CANONICAL_CSV_COLUMNS), reports
    return pd.concat(frames, ignore_index=True), reports


def build_surveillance_dataset(include_official: bool = True, include_local: bool = True, force_refresh: bool = False) -> Dict[str, Any]:
    frames: List[pd.DataFrame] = []
    sources_status: List[Dict[str, Any]] = []
    validation_reports: List[Dict[str, Any]] = []

    if include_official:
        official = fetch_official_surveillance(force_refresh=force_refresh)
        sources_status.extend(official.get("sources_status", []))
        if official.get("rows"):
            frames.append(pd.DataFrame(official["rows"]))

    if include_local:
        local_df, val_reps = load_local_surveillance_data()
        validation_reports.extend(val_reps)
        if not local_df.empty:
            frames.append(local_df)
        for rep in val_reps:
            sources_status.append({
                "source": rep["source_name"],
                "disease": f"{len(rep['diseases_found'])} diseases",
                "url": f"local://{rep['source_name']}",
                "status": "synthetic_warning" if rep.get("synthetic_data_detected") or rep.get("source_type") == "synthetic_demo" else "ok",
                "records": rep["rows_after_cleaning"],
                "latest_year": (rep["date_range"]["max"] or "")[:4] or None,
                "error": "; ".join(rep["warnings"][:1]) if rep["warnings"] else None,
            })

    combined = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=CANONICAL_CSV_COLUMNS)
    return {
        "df": combined,
        "sources_status": sources_status,
        "validation_reports": validation_reports,
        "last_updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _clean_record(rec: Dict[str, Any]) -> Dict[str, Any]:
    out = {}
    for k, v in rec.items():
        if isinstance(v, (np.integer,)):
            out[k] = int(v)
        elif isinstance(v, (np.floating, float)):
            out[k] = None if (math.isnan(v) or math.isinf(v)) else round(float(v), 4)
        elif isinstance(v, (np.bool_,)):
            out[k] = bool(v)
        else:
            try:
                if pd.isna(v):
                    out[k] = None
                    continue
            except Exception:
                pass
            out[k] = v
    return out


def query_surveillance_records(
    country: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    disease: Optional[str] = None,
    geographic_level: Optional[str] = None,
    risk_level: Optional[str] = None,
    hotspot_status: Optional[str] = None,
    source_filter: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 200,
) -> Dict[str, Any]:
    bundle = build_surveillance_dataset(include_official=True, include_local=True)
    df = bundle["df"].copy()

    if df.empty:
        return {
            "records": [],
            "total_matching": 0,
            "summary": {"diseases_count": 0, "active_hotspots": 0, "emerging_hotspots": 0, "high_very_high": 0, "insufficient_data": 0},
            "trends": [],
            "disease_comparison": [],
            "risk_distribution": [],
            "map_markers": [],
            "sources_status": bundle["sources_status"],
            "validation_reports": bundle["validation_reports"],
            "last_updated": bundle["last_updated"],
            "insufficient_data_reason": "No surveillance records available from official APIs or uploaded CSVs.",
        }

    # Exact/substring case-insensitive filters
    def apply_eq(col, val):
        nonlocal df
        if val and val.lower() not in ("all", "") and col in df.columns:
            df = df[df[col].astype(str).str.lower() == val.strip().lower()]

    def apply_contains(col, val):
        nonlocal df
        if val and val.lower() not in ("all", "") and col in df.columns:
            df = df[df[col].astype(str).str.lower().str.contains(val.strip().lower(), na=False)]

    apply_contains("country", country)
    apply_contains("state", state)
    apply_contains("district", district)
    if disease and disease.lower() not in ("all", ""):
        apply_eq("disease", normalize_disease_name(disease))
    apply_eq("geographic_level", geographic_level)
    apply_eq("risk_level", risk_level)
    apply_eq("hotspot_status", hotspot_status)
    if source_filter and source_filter.lower() == "official":
        df = df[df["source_type"].isin(["official_who", "official_diseasesh", "official_api"])]
    elif source_filter and source_filter.lower() == "uploaded":
        df = df[df["source_type"].isin(["uploaded_csv", "synthetic_demo"])]
    elif source_filter and source_filter.lower() not in ("all", ""):
        apply_contains("source_name", source_filter)

    if search and search.strip():
        q = search.strip().lower()
        mask = (
            df["disease"].astype(str).str.lower().str.contains(q, na=False)
            | df["district"].astype(str).str.lower().str.contains(q, na=False)
            | df["state"].astype(str).str.lower().str.contains(q, na=False)
            | df["country"].astype(str).str.lower().str.contains(q, na=False)
            | df["source_name"].astype(str).str.lower().str.contains(q, na=False)
        )
        df = df[mask]

    total_matching = int(len(df))
    insufficient_reason = ""
    if df.empty:
        insufficient_reason = "No verified or uploaded surveillance records match the selected filters."

    # Sort newest first
    if "report_date" in df.columns:
        df = df.sort_values("report_date", ascending=False, na_position="last")

    # Summary KPIs
    summary = {
        "total_records": total_matching,
        "diseases_count": int(df["disease"].nunique()) if not df.empty else 0,
        "districts_count": int(df[df["district"].astype(str) != ""]["district"].nunique()) if not df.empty else 0,
        "countries_count": int(df["country"].nunique()) if not df.empty else 0,
        "active_hotspots": int((df["hotspot_status"] == "Active").sum()) if not df.empty else 0,
        "emerging_hotspots": int((df["hotspot_status"] == "Emerging").sum()) if not df.empty else 0,
        "high_very_high": int(df["risk_level"].isin(["High", "Very High"]).sum()) if not df.empty else 0,
        "insufficient_data": int(
            ((df["risk_level"] == "Insufficient data") | (df["severity"] == "Insufficient data") | (df["hotspot_status"] == "Insufficient data")).sum()
        ) if not df.empty else 0,
        "stale_records": int(df["is_stale"].sum()) if (not df.empty and "is_stale" in df.columns) else 0,
    }

    # Time-series trend (grouped by report_date)
    trends = []
    if not df.empty:
        tdf = df[df["report_date"].astype(str) != ""].copy()
        if not tdf.empty:
            tdf["period"] = tdf["report_date"].astype(str).str[:7] if tdf["report_date"].nunique() > 60 else tdf["report_date"].astype(str)
            grp = tdf.groupby("period", as_index=False).agg(
                reported_cases=("reported_cases", lambda s: s.sum(min_count=1)),
                confirmed_cases=("confirmed_cases", lambda s: s.sum(min_count=1)),
                deaths=("deaths", lambda s: s.sum(min_count=1)),
            ).sort_values("period")
            trends = [_clean_record(r) for r in grp.tail(36).to_dict(orient="records")]

    # Disease comparison bar chart
    disease_comparison = []
    if not df.empty:
        dg = df.groupby("disease", as_index=False).agg(
            reported_cases=("reported_cases", lambda s: s.sum(min_count=1)),
            confirmed_cases=("confirmed_cases", lambda s: s.sum(min_count=1)),
            deaths=("deaths", lambda s: s.sum(min_count=1)),
            records=("disease", "count"),
        ).sort_values("reported_cases", ascending=False, na_position="last")
        disease_comparison = [_clean_record(r) for r in dg.head(15).to_dict(orient="records")]

    # Risk distribution pie/bar
    risk_distribution = []
    if not df.empty:
        rg = df["risk_level"].value_counts().reset_index()
        rg.columns = ["risk_level", "count"]
        risk_distribution = [_clean_record(r) for r in rg.to_dict(orient="records")]

    # Map markers — latest record per unique (country, state, district, geographic_level)
    map_markers = []
    if not df.empty:
        mdf = df.dropna(subset=["lat", "lon"]).copy()
        if not mdf.empty:
            latest_loc = mdf.drop_duplicates(subset=["country", "state", "district", "geographic_level"])
            map_markers = [_clean_record(r) for r in latest_loc.head(80).to_dict(orient="records")]

    records = [_clean_record(r) for r in df.head(max(1, min(limit, 2000))).to_dict(orient="records")]

    return {
        "records": records,
        "total_matching": total_matching,
        "summary": summary,
        "trends": trends,
        "disease_comparison": disease_comparison,
        "risk_distribution": risk_distribution,
        "map_markers": map_markers,
        "sources_status": bundle["sources_status"],
        "validation_reports": bundle["validation_reports"],
        "last_updated": bundle["last_updated"],
        "insufficient_data_reason": insufficient_reason,
    }


def predict_location_disease(
    city: Optional[str] = None,
    district: Optional[str] = None,
    state: Optional[str] = None,
    country: Optional[str] = "India",
    disease: Optional[str] = None,
    month: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Accurate, honest location + disease prediction/surveillance assessment.
    NEVER returns hardcoded 'Unknown' or '75%' confidence.
    NEVER silently invents district-level values from country/state data.
    """
    loc_query = (district or city or "").strip()
    state_query = (state or "").strip()
    country_query = (country or "India").strip()
    disease_query = normalize_disease_name(disease) if (disease and disease.lower() not in ("all", "")) else None

    bundle = build_surveillance_dataset(include_official=True, include_local=True)
    df = bundle["df"]

    matched_df = pd.DataFrame()
    matched_geo_level = "unavailable"
    geo_note = ""

    if not df.empty:
        base = df.copy()
        if disease_query:
            base = base[base["disease"].str.lower() == disease_query.lower()]

        # 1. Exact district match
        if loc_query:
            cand = base[base["district"].astype(str).str.lower() == loc_query.lower()]
            if state_query and not cand.empty:
                sc = cand[cand["state"].astype(str).str.lower() == state_query.lower()]
                if not sc.empty:
                    cand = sc
            if cand.empty:
                cand = base[base["district"].astype(str).str.lower().str.contains(loc_query.lower(), na=False)]
            if not cand.empty:
                matched_df = cand
                matched_geo_level = "district"
                geo_note = f"Matched verified/uploaded records at district level for '{loc_query}'."

        # 2. Explicit state-level fallback (clearly labeled!)
        if matched_df.empty and state_query:
            cand = base[
                (base["geographic_level"] == "state")
                & (base["state"].astype(str).str.lower().str.contains(state_query.lower(), na=False))
            ]
            if not cand.empty:
                matched_df = cand
                matched_geo_level = "state"
                geo_note = (
                    f"No district-level data found for '{loc_query or 'selected district'}'. "
                    f"Displaying state-level data for '{state_query}' — district values are NOT fabricated."
                )

        # 3. Explicit country-level fallback (clearly labeled!)
        if matched_df.empty and country_query:
            cand = base[
                (base["geographic_level"] == "country")
                & (base["country"].astype(str).str.lower().str.contains(country_query.lower(), na=False))
            ]
            if not cand.empty:
                matched_df = cand
                matched_geo_level = "country"
                geo_note = (
                    f"No district- or state-level data found for '{loc_query or state_query or country_query}'. "
                    f"Displaying official country-level data for '{country_query}' — district values are NOT fabricated."
                )

    if matched_df.empty:
        return {
            "predicted_disease": disease_query or "Insufficient data",
            "top_diseases": [],
            "country": country_query,
            "state": state_query or "Unknown",
            "district": loc_query or "Unknown",
            "city": city or loc_query or None,
            "geographic_level": "unavailable",
            "geographic_coverage_note": (
                f"No verified surveillance data available for '{loc_query or state_query or country_query}'"
                + (f" ({disease_query})" if disease_query else "")
                + ". Missing data is NOT treated as zero cases or no hotspot."
            ),
            "risk_level": "Insufficient data",
            "risk_reason": "No matching surveillance records found.",
            "severity": "Insufficient data",
            "severity_reason": "No clinical case or mortality data available.",
            "hotspot": False,
            "hotspot_status": "Insufficient data",
            "hotspot_reason": "No historical baseline available.",
            "reported_cases": None,
            "confirmed_cases": None,
            "deaths": None,
            "population": None,
            "incidence_per_100000": None,
            "outbreak_probability": None,
            "confidence": 0.0,
            "model_confidence": 0.0,
            "confidence_breakdown": {"note": "No supporting data available."},
            "model_used": "surveillance_engine_v2",
            "source_name": "None",
            "source_url": "",
            "source_type": "unavailable",
            "report_date": "",
            "last_updated": bundle["last_updated"],
            "is_stale": True,
            "insufficient_data_reason": (
                f"No surveillance records cover {loc_query or state_query or country_query}"
                + (f" for {disease_query}" if disease_query else "")
                + ". Upload a validated CSV or select a supported district/country."
            ),
            "prevention": get_disease_meta(disease_query or "").get("prevention", []),
            "explanation": [
                "No matching records found; refusing to invent district-level values.",
                "Select a supported district/country or upload a surveillance CSV.",
            ],
        }

    # Pick top diseases ranked by actual reported cases (NOT row count!)
    matched_df = matched_df.sort_values("report_date", ascending=False, na_position="last")
    # Latest 30 days / most recent entries per disease
    grp = matched_df.groupby("disease", as_index=False).agg(
        reported_cases=("reported_cases", lambda s: s.sum(min_count=1)),
        confirmed_cases=("confirmed_cases", lambda s: s.sum(min_count=1)),
        deaths=("deaths", lambda s: s.sum(min_count=1)),
        records=("disease", "count"),
        latest_date=("report_date", "max"),
    ).sort_values("reported_cases", ascending=False, na_position="last")

    total_cases = grp["reported_cases"].dropna().sum()
    top_diseases = []
    for _, r in grp.head(8).iterrows():
        rc = _safe_float(r["reported_cases"])
        share = round((rc / total_cases) * 100.0, 1) if (rc is not None and total_cases and total_cases > 0) else None
        top_diseases.append({
            "disease": r["disease"],
            "count": _safe_int(rc),
            "confirmed_cases": _safe_int(_safe_float(r["confirmed_cases"])),
            "deaths": _safe_int(_safe_float(r["deaths"])),
            "records": int(r["records"]),
            "share_pct": share,
            "probability": share if share is not None else 0.0,
            "latest_date": r["latest_date"] or "",
        })

    # Focus disease = explicitly selected or highest-case disease
    target_disease = disease_query or (top_diseases[0]["disease"] if top_diseases else matched_df.iloc[0]["disease"])
    d_df = matched_df[matched_df["disease"].str.lower() == target_disease.lower()].sort_values("report_date", ascending=False, na_position="last")
    latest_row = d_df.iloc[0]

    # Compute rolling baseline from older records of same disease & location
    r_cases = _safe_float(latest_row["reported_cases"])
    c_cases = _safe_float(latest_row["confirmed_cases"])
    deaths = _safe_float(latest_row["deaths"])
    pop = _safe_float(latest_row["population"])
    inc = _safe_float(latest_row["incidence_per_100000"]) or compute_incidence(r_cases, pop)

    hist_vals = pd.to_numeric(d_df["reported_cases"].iloc[1:], errors="coerce").dropna()
    b_mean = float(hist_vals.mean()) if len(hist_vals) >= 2 else None
    b_std = float(hist_vals.std()) if len(hist_vals) >= 3 else None
    growth_ratio = (r_cases / b_mean) if (r_cases is not None and b_mean and b_mean > 0) else None

    risk_level, risk_reason = compute_risk_level(target_disease, inc, r_cases, baseline_ratio=growth_ratio)
    severity, sev_reason = compute_severity(target_disease, r_cases, c_cases, deaths, growth_ratio=growth_ratio)
    hotspot_status, hotspot_reason = compute_hotspot_status(r_cases, b_mean, b_std, risk_level=risk_level)

    src_type = str(latest_row.get("source_type") or "uploaded_csv")
    stale = bool(latest_row.get("is_stale"))
    conf, conf_breakdown = compute_model_confidence(
        source_type=src_type,
        geographic_level=matched_geo_level,
        has_population=pop is not None and pop > 0,
        has_confirmed=c_cases is not None,
        has_deaths=deaths is not None,
        has_baseline=b_mean is not None and b_mean > 0,
        is_stale=stale,
        sample_size=int(len(d_df)),
    )

    # Convert risk level to an outbreak probability indicator (separate from model confidence!)
    risk_prob_map = {"Low": 20.0, "Moderate": 48.0, "High": 74.0, "Very High": 90.0}
    outbreak_prob = risk_prob_map.get(risk_level)
    if outbreak_prob is not None and growth_ratio is not None:
        outbreak_prob = round(min(98.0, max(5.0, outbreak_prob + (growth_ratio - 1.0) * 10.0)), 1)

    reasons = []
    if risk_level == "Insufficient data":
        reasons.append(risk_reason)
    if severity == "Insufficient data":
        reasons.append(sev_reason)
    if hotspot_status == "Insufficient data":
        reasons.append(hotspot_reason)

    meta = get_disease_meta(target_disease)
    explanation = [
        geo_note,
        f"Risk ({risk_level}): {risk_reason}",
        f"Clinical Severity ({severity}): {sev_reason}",
        f"Hotspot ({hotspot_status}): {hotspot_reason}",
        f"Data Confidence ({conf}%): Separate from risk & severity — based on source ({latest_row.get('source_name')}), "
        f"{len(d_df)} record(s), geographic level ({matched_geo_level}), and freshness.",
    ]
    if stale:
        explanation.append(f"Warning: Latest report date ({latest_row.get('report_date')}) exceeds freshness window for {target_disease}.")
    if src_type == "synthetic_demo":
        explanation.append("Warning: Source contains synthetic/placeholder data — verify against official ministry bulletins.")

    return _clean_record({
        "predicted_disease": target_disease,
        "top_diseases": top_diseases,
        "country": str(latest_row.get("country") or country_query),
        "state": str(latest_row.get("state") or state_query or ""),
        "district": str(latest_row.get("district") or loc_query or ""),
        "city": city or loc_query or None,
        "geographic_level": matched_geo_level,
        "geographic_coverage_note": geo_note,
        "risk_level": risk_level,
        "risk_reason": risk_reason,
        "severity": severity,
        "severity_reason": sev_reason,
        "hotspot": hotspot_status in ("Active", "Emerging"),
        "hotspot_status": hotspot_status,
        "hotspot_reason": hotspot_reason,
        "reported_cases": _safe_int(r_cases),
        "confirmed_cases": _safe_int(c_cases),
        "deaths": _safe_int(deaths),
        "population": _safe_int(pop),
        "incidence_per_100000": inc,
        "baseline_mean": round(b_mean, 2) if b_mean is not None else None,
        "outbreak_probability": outbreak_prob,
        "confidence": conf,
        "model_confidence": conf,
        "confidence_breakdown": conf_breakdown,
        "model_used": f"surveillance_engine_v2 ({latest_row.get('source_name')})",
        "source_name": str(latest_row.get("source_name") or ""),
        "source_url": str(latest_row.get("source_url") or ""),
        "source_type": src_type,
        "report_date": str(latest_row.get("report_date") or ""),
        "last_updated": str(latest_row.get("last_updated") or bundle["last_updated"]),
        "is_stale": stale,
        "records_analyzed": int(len(d_df)),
        "insufficient_data_reason": " ".join(reasons) if reasons else "",
        "prevention": meta.get("prevention", []),
        "thresholds": meta.get("incidence_thresholds", {}),
        "explanation": explanation,
    })


def get_surveillance_catalog() -> Dict[str, Any]:
    bundle = build_surveillance_dataset(include_official=True, include_local=True)
    df = bundle["df"]

    diseases = sorted(set(DISEASE_CATALOG.keys()) | (set(df["disease"].dropna().unique()) if not df.empty else set()))
    disease_details = [
        {
            "name": d,
            "category": get_disease_meta(d).get("category"),
            "transmission": get_disease_meta(d).get("transmission"),
            "incidence_thresholds": get_disease_meta(d).get("incidence_thresholds"),
            "cfr_thresholds": get_disease_meta(d).get("cfr_thresholds"),
            "who_indicator": get_disease_meta(d).get("who_indicator"),
            "color": get_disease_meta(d).get("color"),
            "records_available": int((df["disease"] == d).sum()) if not df.empty else 0,
        }
        for d in diseases
    ]

    countries = sorted([c for c in df["country"].dropna().unique().tolist() if c]) if not df.empty else ["India"]
    states = sorted([s for s in df["state"].dropna().unique().tolist() if s]) if not df.empty else []
    districts_by_state: Dict[str, List[str]] = {}
    all_districts: List[Dict[str, str]] = []
    if not df.empty:
        ddf = df[df["district"].astype(str) != ""][["country", "state", "district"]].drop_duplicates().sort_values(["state", "district"])
        for row in ddf.itertuples(index=False):
            districts_by_state.setdefault(row.state, []).append(row.district)
            all_districts.append({"country": row.country, "state": row.state, "district": row.district})

    return {
        "diseases": disease_details,
        "countries": countries,
        "states": states,
        "districts": all_districts,
        "districts_by_state": districts_by_state,
        "csv_columns": CANONICAL_CSV_COLUMNS,
        "sources_status": bundle["sources_status"],
        "validation_reports": bundle["validation_reports"],
        "last_updated": bundle["last_updated"],
    }


def df_to_canonical_csv(df: pd.DataFrame) -> str:
    """Export any surveillance DataFrame using the exact 19 canonical CSV columns."""
    out = pd.DataFrame()
    for col in CANONICAL_CSV_COLUMNS:
        out[col] = df[col] if col in df.columns else ""
    return out.to_csv(index=False)


def generate_sample_csv() -> str:
    """
    Generate a downloadable sample CSV combining:
    - Verified official country-level rows (WHO GHO / disease.sh)
    - Clearly labeled synthetic district-level template examples
    """
    official = fetch_official_surveillance(force_refresh=False)
    off_rows = official.get("rows", [])
    sample_rows: List[Dict[str, Any]] = []

    # Include up to 10 verified official India/global rows (latest per disease)
    seen = set()
    for r in sorted(off_rows, key=lambda x: str(x.get("report_date", "")), reverse=True):
        key = (r.get("country"), r.get("disease"))
        if r.get("country") == "India" and key not in seen:
            sample_rows.append(r)
            seen.add(key)
    for r in sorted(off_rows, key=lambda x: str(x.get("report_date", "")), reverse=True):
        if len(sample_rows) >= 10:
            break
        key = (r.get("country"), r.get("disease"))
        if key not in seen:
            sample_rows.append(r)
            seen.add(key)

    # Append clearly labeled synthetic district-level template rows
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    synthetic_examples = [
        ("India", "Karnataka", "Bengaluru Urban", "Influenza", "2026-12-14", 2026, 51, 820, 340, 2, 12627000),
        ("India", "Karnataka", "Mysuru", "Dengue", "2026-12-14", 2026, 51, 210, 95, 1, 3001127),
        ("India", "Karnataka", "Udupi", "Malaria", "2026-12-14", 2026, 51, 48, 22, 0, 1177361),
        ("India", "Karnataka", "Dakshina Kannada", "Typhoid", "2026-12-14", 2026, 51, 65, 31, 0, 2089649),
        ("India", "Maharashtra", "Mumbai", "Cholera", "2026-12-14", 2026, 51, 18, 12, 1, 12442373),
    ]
    for c, s, d, dis, dt, yr, wk, rep, conf, dth, pop in synthetic_examples:
        inc = compute_incidence(rep, pop)
        risk, _ = compute_risk_level(dis, inc, rep)
        sev, _ = compute_severity(dis, rep, conf, dth)
        hs, _ = compute_hotspot_status(rep, None, None, risk_level=risk)
        mc, _ = compute_model_confidence("synthetic_demo", "district", True, True, True, False, False, 1)
        sample_rows.append({
            "country": c,
            "state": s,
            "district": d,
            "geographic_level": "district",
            "disease": dis,
            "report_date": dt,
            "year": yr,
            "week": wk,
            "reported_cases": rep,
            "confirmed_cases": conf,
            "deaths": dth,
            "population": pop,
            "incidence_per_100000": inc,
            "risk_level": risk,
            "severity": sev,
            "hotspot_status": hs,
            "model_confidence": mc,
            "source_url": "synthetic://example-template (NOT official surveillance data)",
            "last_updated": now_iso,
        })

    return df_to_canonical_csv(pd.DataFrame(sample_rows))
