# Disease Outbreak Prediction System

An AI-powered full-stack web platform for **disease outbreak prediction, multi-source public health surveillance, geospatial risk mapping, and citizen health intelligence** with a focus on India and Karnataka.

> Detailed technical report, architecture notes, research literature review, and viva Q&A are available in [docs/PROJECT_DOCUMENTATION.md](docs/PROJECT_DOCUMENTATION.md).

---

## Features

### Citizen & Public Health Dashboard
- **Outbreak Risk Prediction**: Single-disease and multi-disease prediction for Dengue, Malaria, Cholera, Typhoid, Influenza, COVID-19, and Leptospirosis using weather, satellite, population, and historical features.
- **Interactive Risk Map (GIS)**: Leaflet-based map highlighting Karnataka and major Indian cities with live weather overlays, risk scores, and data provenance.
- **Global & India Monitor**: Real-time indicators aggregated from WHO GHO API (via backend proxy), disease.sh, and OpenWeatherMap.
- **AI Health Chatbot**: Knowledge-based NLP assistant supporting disease guidance, symptoms, prevention, and social-signal checks.
- **Nearby Hospitals & Emergency Numbers**: Overpass/OpenStreetMap lookup with fallback hospital directory.
- **Health Food Recommendations & Orders**: Disease-aware dietary guidance, cart, and order tracking.
- **Community Surveillance**: Citizen reporting, voting, vaccination schedules, and health camps.
- **Multilingual UI**: Support for English, Hindi, and Kannada, plus dark/light theme toggling.

### Admin Dashboard
- User management (view, block/unblock, update roles, remove) and activity logs.
- Disease record CRUD, CSV dataset uploads, and database seeding.
- Alert creation and broadcast notifications (optional EmailJS integration).
- Forecast, spread simulation, explainable AI (feature importance), and downloadable reports (PDF/CSV/JSON).

### ML Pipeline & Surveillance Console (`/pipeline/*`, `/surveillance`)
- **Two ML Workflows**:
  1. **Backend Random Forest Classifier** (`backend/app/ml/`): 9 environmental/demographic features for outbreak probability (`backend/app/ml/model.pkl`).
  2. **Root XGBoost Multi-Model Pipeline** (`preprocessing/`, `training/`, `models/`): Predicts disease, outbreak risk, severity, and hotspot classification from merged multi-source CSV datasets.
- **Surveillance Data Pipeline** (`utils/surveillance.py`): Validates, deduplicates, labels synthetic vs. official records, caches snapshots, and exports canonical CSVs.

---

## Technology Stack

| Layer | Technologies |
|-------|--------------|
| **Frontend** | React 18, Vite 5, Tailwind CSS 3, Material UI 5, Framer Motion, React Router 6 |
| **Maps & Charts** | Leaflet, react-leaflet, Recharts, Chart.js / react-chartjs-2 |
| **Backend** | Python (3.10–3.12 recommended), Flask 3, Flask-CORS, Flask-JWT-Extended, Gunicorn |
| **Database** | MongoDB Atlas / MongoDB via PyMongo (with automatic in-memory fallback for local testing) |
| **ML & Data** | scikit-learn, XGBoost, Pandas, NumPy, Joblib |
| **PDF & Auth** | fpdf2, bcrypt, python-dotenv |
| **External APIs** | WHO GHO API, disease.sh, OpenWeatherMap, Overpass/OpenStreetMap, Nominatim, EmailJS (optional) |

---

## Folder Structure

```text
Disease_Outbreak_Prediction_System/
├── api/                          # Flask blueprint for ML pipeline & surveillance endpoints (/api/ml/*)
│   └── pipeline_routes.py
├── backend/                      # Main Flask backend API server
│   ├── app/
│   │   ├── ml/                   # Random Forest training script & serialized artifacts (.pkl)
│   │   ├── models/               # MongoDB data models (User, Disease, Weather, etc.)
│   │   ├── routes/               # REST API blueprints (auth, prediction, weather, alerts, etc.)
│   │   └── __init__.py           # App factory, CORS, JWT, MongoDB/fallback setup, WHO/India proxies
│   ├── data/                     # Small backend sample CSV datasets
│   ├── tests/                    # Backend unit tests
│   ├── .env.example              # Backend environment variable template
│   ├── config.py                 # Flask configuration loader
│   ├── requirements.txt          # Python dependencies
│   ├── run.py                    # Development server entry point
│   ├── start_backend.bat         # Windows CMD launcher (expects backend/.venv)
│   └── start_backend.ps1         # Windows PowerShell launcher (expects backend/.venv)
├── data/                         # Processed ML pipeline datasets & validation report
├── datasets/                     # Raw/sample CSV datasets for the ML pipeline
├── docs/                         # Extended technical documentation
│   └── PROJECT_DOCUMENTATION.md
├── models/                       # Serialized XGBoost pipeline models & scalers (.pkl)
├── preprocessing/                # Dataset loading, merging, and feature engineering scripts
├── public/                       # Static public assets
├── src/                          # React frontend application
│   ├── components/               # Reusable UI, maps, chatbot, notifications, layout
│   ├── context/                  # Auth, Theme, and Language React contexts
│   ├── pages/                    # Dashboard, auth, admin, food, docs, and pipeline pages
│   ├── services/                 # Axios API clients, geolocation/EmailJS, translations
│   ├── App.jsx                   # Route definitions
│   ├── index.css                 # Global styles & Tailwind directives
│   └── main.jsx                  # Frontend entry point
├── training/                     # XGBoost training, evaluation, and inference modules
├── utils/                        # Shared paths, constants, and surveillance data engine
├── .env.example                  # Frontend environment variable template
├── .gitignore
├── CONTRIBUTING.md
├── index.html
├── LICENSE
├── package.json
├── package-lock.json
├── postcss.config.js
├── tailwind.config.js
└── vite.config.js
```

> **Note:** `src/components/HospitalMap.jsx` is currently kept in the repository for reference but is not imported by any active route.

---

## Prerequisites

- **Node.js** 18+ and **npm**
- **Python** 3.10–3.12 (recommended for compatibility with pinned scientific packages in `backend/requirements.txt`)
- *(Optional)* **MongoDB Atlas** cluster or local MongoDB instance. If `MONGO_URI` is local or unreachable, the backend automatically falls back to an in-memory database so you can still test the app.
- *(Optional)* **OpenWeatherMap API key** for live weather data.
- *(Optional)* **EmailJS** account for browser-side email alert notifications.

---

## Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/<your-username>/<your-repo-name>.git
cd <your-repo-name>
```

### 2. Configure environment variables

**Frontend (root `.env.local`):**
```bash
cp .env.example .env.local
```
Fill in values as needed (leave `VITE_API_URL` empty to use the Vite proxy to `http://localhost:5000`, or set `VITE_API_URL=http://localhost:5000`).

**Backend (`backend/.env`):**
```bash
cp backend/.env.example backend/.env
```
Update `SECRET_KEY`, `JWT_SECRET_KEY`, `MONGO_URI`, `OPENWEATHER_API_KEY`, and optional EmailJS keys in `backend/.env`.

### 3. Install backend dependencies

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:
- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **Windows (CMD):** `.venv\Scripts\activate.bat`
- **macOS / Linux:** `source .venv/bin/activate`

Install packages:
```bash
pip install -r requirements.txt
```

### 4. Install frontend dependencies

From the repository root:
```bash
npm install
```

---

## Running the Project

### Start the Backend (Terminal 1)

Run from inside `backend/` so relative paths (`app/ml/model.pkl` and `.env`) resolve properly:

```bash
cd backend
python run.py
```

The API server starts at `http://localhost:5000`. Verify health at:
- `GET http://localhost:5000/api/health`

*(On Windows with `backend/.venv` already created, you can also run `backend\start_backend.ps1` or `backend\start_backend.bat`.)*

### Start the Frontend (Terminal 2)

From the repository root:
```bash
npm run dev
```

The app runs at `http://localhost:3000` (with `/api` proxied to `http://localhost:5000`).

### Production Frontend Build

```bash
npm run build
npm run preview
```

---

## ML Model Training (Optional)

Pre-trained `.pkl` models are already included in `backend/app/ml/` and `models/`. To retrain them:

```bash
# Random Forest model (from backend/)
cd backend
python app/ml/train_model.py

# XGBoost multi-model pipeline (from repository root)
python training/train_model.py
```

---

## Testing

```bash
# Backend unit tests (from backend/)
cd backend
python -m unittest discover -s tests -v
```

---

## API Overview

| Prefix | Blueprint | Description |
|--------|-----------|-------------|
| `/api/auth` | `auth` | Register, login, profile (plus optional dev login when `ALLOW_DEV_LOGIN=1`) |
| `/api/predict` | `prediction` | Random Forest outbreak prediction & health advisories |
| `/api/ml` | `ml_pipeline` | XGBoost pipeline, dataset upload, analytics & surveillance endpoints |
| `/api/disease` | `disease` | Disease record management & statistics |
| `/api/weather` | `weather` | Live OpenWeatherMap weather & forecasts (with fallback) |
| `/api/satellite` | `satellite` | Satellite environmental data |
| `/api/alerts` | `alerts` | Outbreak alerts CRUD |
| `/api/notifications` | `notifications` | User popup notifications |
| `/api/hospitals` | `hospitals` | Nearby hospitals (Overpass/OSM) & emergency contacts |
| `/api/chatbot` | `chatbot` | Health chatbot & outbreak signal analysis |
| `/api/food` | `food` | Health-aware food catalog, recommendations, cart & orders |
| `/api/community` | `community` | Citizen reports, vaccinations & health camps |
| `/api/reports` | `reports` | Summary & downloadable PDF/report generation |
| `/api/data` | `data_management` | Dataset upload, CRUD & seeding |
| `/api/advanced` | `advanced` | Forecasting, spread simulation & explainable AI |
| `/api/admin` | `admin` | Admin dashboard stats & system status |
| `/api/admin-ext` | `admin_extended` | Extended user management & activity logs |
| `/api/health` | app | Service health check |
| `/api/who-gho/<indicator>` | app | WHO GHO API CORS proxy |
| `/api/india-health` | app | Aggregated WHO + disease.sh India data |

---

## Datasets & Demo Data Notice

- `datasets/` contains sample/synthetic CSV files (including `datasets/uploaded_dataset.csv`, flagged as synthetic demo data in `data/uploaded_validation_report.json`) so the pipeline and surveillance views can be tested immediately.
- Replace placeholder datasets with verified public health datasets (e.g., WHO GHO, IDSP, data.gov.in) before any real-world or production use.

---

## Security Notes

- Never commit `.env`, `.env.local`, database URIs with passwords, or API keys.
- Set strong `SECRET_KEY` and `JWT_SECRET_KEY` values in production.
- Keep `ALLOW_DEV_LOGIN=0` (or unset) outside local development.
- Disable Flask `debug=True` and serve the backend with Gunicorn in production.

---

## Contributing & License

- See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.
- Licensed under the [MIT License](LICENSE).
