"""Constants used across the ML pipeline."""

DISEASES = [
    "Dengue",
    "Malaria",
    "Cholera",
    "Typhoid",
    "Influenza",
    "COVID-19",
    "Leptospirosis",
]

SEVERITY_LEVELS = ["Low", "Moderate", "High", "Severe"]

RISK_LEVELS = ["Low", "Medium", "High"]

DISTRICTS = [
    {"district": "Bangalore Urban", "state": "Karnataka"},
    {"district": "Mumbai", "state": "Maharashtra"},
    {"district": "Delhi", "state": "Delhi"},
    {"district": "Chennai", "state": "Tamil Nadu"},
    {"district": "Kolkata", "state": "West Bengal"},
    {"district": "Hyderabad", "state": "Telangana"},
    {"district": "Pune", "state": "Maharashtra"},
    {"district": "Ahmedabad", "state": "Gujarat"},
    {"district": "Jaipur", "state": "Rajasthan"},
    {"district": "Lucknow", "state": "Uttar Pradesh"},
    {"district": "Patna", "state": "Bihar"},
    {"district": "Guwahati", "state": "Assam"},
    {"district": "Kochi", "state": "Kerala"},
    {"district": "Bhopal", "state": "Madhya Pradesh"},
    {"district": "Chandigarh", "state": "Chandigarh"},
]

DATASET_FILES = {
    "weather": "weather.csv",
    "disease_history": "disease_history.csv",
    "population": "population.csv",
    "air_quality": "air_quality.csv",
    "water_quality": "water_quality.csv",
    "flood": "flood.csv",
    "healthcare": "healthcare.csv",
}

# Placeholder note shown in dataset templates
PLACEHOLDER_NOTE = (
    "PLACEHOLDER DATA — Replace with real public datasets. "
    "See README.md for recommended data sources."
)
