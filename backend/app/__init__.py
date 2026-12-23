from flask import Flask
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from config import Config
import os
import requests as http_requests
from flask import jsonify, request

jwt = JWTManager()
mongo_client = None
db = None

class _Collection:
    def __init__(self, name, storage):
        self.name = name
        self.storage = storage

    @staticmethod
    def _matches(doc, query):
        if not query:
            return True
        for k, v in query.items():
            dv = doc.get(k)
            if isinstance(v, dict):
                if '$in' in v and dv not in v['$in']:
                    return False
                if '$ne' in v and dv == v['$ne']:
                    return False
            else:
                if str(dv) != str(v) if k == '_id' else dv != v:
                    return False
        return True

    def find_one(self, query=None, *args, **kwargs):
        if query is None:
            return None
        for doc in self.storage.get(self.name, []):
            if self._matches(doc, query):
                return doc
        return None

    def insert_one(self, document):
        docs = self.storage.setdefault(self.name, [])
        if '_id' not in document:
            document = dict(document)
            document['_id'] = str(len(docs) + 1)
        docs.append(document)
        return type('Result', (), {'inserted_id': document['_id']})()

    def update_one(self, query, update):
        docs = self.storage.setdefault(self.name, [])
        for doc in docs:
            if self._matches(doc, query):
                if '$set' in update:
                    doc.update(update['$set'])
                if '$inc' in update:
                    for field, amount in update['$inc'].items():
                        doc[field] = (doc.get(field) or 0) + amount
                return type('Result', (), {'modified_count': 1, 'matched_count': 1})()
        return type('Result', (), {'modified_count': 0, 'matched_count': 0})()

    def find(self, query=None):
        docs = self.storage.get(self.name, [])
        # Return a lightweight cursor-like wrapper so callers can use
        # `.sort(...).limit(...).skip(...)` like a PyMongo cursor.
        class _Cursor:
            def __init__(self, docs_list):
                # operate on a shallow copy to allow chaining
                self._docs = list(docs_list)

            def sort(self, key_or_list=None, direction=None):
                # Support sort('field', -1) and sort([('a', 1), ('b', -1)])
                if key_or_list is None:
                    return self
                if isinstance(key_or_list, list):
                    # apply sorts in reverse for stability
                    for k, d in reversed(key_or_list):
                        rev = d == -1
                        self._docs.sort(key=lambda x: x.get(k) or '', reverse=rev)
                    return self
                # single key
                rev = (direction == -1)
                self._docs.sort(key=lambda x: x.get(key_or_list) or '', reverse=rev)
                return self

            def limit(self, n):
                self._docs = self._docs[:n]
                return self

            def skip(self, n):
                self._docs = self._docs[n:]
                return self

            def __iter__(self):
                return iter(self._docs)

            def __len__(self):
                return len(self._docs)

            def __getitem__(self, idx):
                return self._docs[idx]

            def tolist(self):
                return list(self._docs)

        if query is None:
            return _Cursor(docs)
        return _Cursor([doc for doc in docs if self._matches(doc, query)])

    def count_documents(self, query=None):
        return len(self.find(query))

    def delete_one(self, query):
        docs = self.storage.setdefault(self.name, [])
        for idx, doc in enumerate(docs):
            if self._matches(doc, query):
                del docs[idx]
                return type('Result', (), {'deleted_count': 1})()
        return type('Result', (), {'deleted_count': 0})()

    def aggregate(self, pipeline=None, *args, **kwargs):
        docs = list(self.storage.get(self.name, []))
        if not pipeline:
            return docs
        for stage in pipeline:
            if '$match' in stage:
                docs = [d for d in docs if self._matches(d, stage['$match'])]
            elif '$group' in stage:
                spec = stage['$group']
                group_expr = spec.get('_id')
                buckets = {}
                for d in docs:
                    if isinstance(group_expr, str) and group_expr.startswith('$'):
                        key = d.get(group_expr[1:])
                    else:
                        key = group_expr
                    buckets.setdefault(key, []).append(d)
                out = []
                for key, items in buckets.items():
                    row = {'_id': key}
                    for field, agg in spec.items():
                        if field == '_id':
                            continue
                        if isinstance(agg, dict) and '$sum' in agg:
                            sval = agg['$sum']
                            if sval == 1:
                                row[field] = len(items)
                            elif isinstance(sval, str) and sval.startswith('$'):
                                row[field] = sum((it.get(sval[1:]) or 0) for it in items)
                    out.append(row)
                docs = out
        return docs

class _LocalDB:
    def __init__(self):
        self.storage = {}

    def __getitem__(self, name):
        return _Collection(name, self.storage)

    def __getattr__(self, name):
        return _Collection(name, self.storage)

    def command(self, *args, **kwargs):
        return {'ok': 1}

class _LocalMongoClient:
    def __init__(self):
        self._db = _LocalDB()

    def get_default_database(self, default=None):
        return self._db

    def __getattr__(self, name):
        return self._db

def create_app():
    global mongo_client, db
    
    app = Flask(__name__)
    app.config.from_object(Config)
    app.url_map.strict_slashes = False  # Fix CORS trailing slash redirects
    
    # Allow common local origins (including 127.0.0.1) for frontend dev servers
    local_origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost",
        "http://127.0.0.1",
    ]
    CORS(app, resources={r"/api/*": {"origins": local_origins}}, supports_credentials=True)
    jwt.init_app(app)
    
    # Attempt to use a real MongoDB client if a non-local MONGO_URI is configured.
    mongo_uri = app.config.get('MONGO_URI', '')
    if mongo_uri and 'localhost' not in mongo_uri and '127.0.0.1' not in mongo_uri:
        try:
            from pymongo import MongoClient

            mongo_client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
            # Trigger server selection to verify connection; fall back on failure
            mongo_client.server_info()
        except Exception:
            mongo_client = _LocalMongoClient()
    else:
        mongo_client = _LocalMongoClient()

    db = mongo_client.get_default_database(default='disease_outbreak')
    app.db = db
    
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    # Ensure the shared repository root is on sys.path before importing routes
    import sys
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    
    from app.routes.auth import auth_bp
    from app.routes.disease import disease_bp
    from app.routes.weather import weather_bp
    from app.routes.prediction import prediction_bp
    from app.routes.alerts import alerts_bp
    from app.routes.admin import admin_bp
    from app.routes.reports import reports_bp
    from app.routes.data_management import data_bp
    from app.routes.satellite import satellite_bp
    from app.routes.hospitals import hospitals_bp
    from app.routes.chatbot import chatbot_bp
    from app.routes.notifications import notifications_bp
    from app.routes.advanced import advanced_bp
    from app.routes.admin_extended import admin_ext_bp
    from app.routes.food import food_bp
    from app.routes.community import community_bp
    
    # ML Pipeline blueprint (project root)
    from api.pipeline_routes import ml_pipeline_bp
    
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(disease_bp, url_prefix='/api/disease')
    app.register_blueprint(weather_bp, url_prefix='/api/weather')
    app.register_blueprint(satellite_bp, url_prefix='/api/satellite')
    app.register_blueprint(prediction_bp, url_prefix='/api/predict')
    app.register_blueprint(alerts_bp, url_prefix='/api/alerts')
    app.register_blueprint(admin_bp, url_prefix='/api/admin')
    app.register_blueprint(reports_bp, url_prefix='/api/reports')
    app.register_blueprint(data_bp, url_prefix='/api/data')
    app.register_blueprint(hospitals_bp, url_prefix='/api/hospitals')
    app.register_blueprint(chatbot_bp, url_prefix='/api/chatbot')
    app.register_blueprint(notifications_bp, url_prefix='/api/notifications')
    app.register_blueprint(advanced_bp, url_prefix='/api/advanced')
    app.register_blueprint(admin_ext_bp, url_prefix='/api/admin-ext')
    app.register_blueprint(food_bp, url_prefix='/api/food')
    app.register_blueprint(community_bp, url_prefix='/api/community')
    app.register_blueprint(ml_pipeline_bp, url_prefix='/api/ml')
    
    @app.route('/api/health')
    def health():
        try:
            db.command('ping')
            db_status = 'connected'
        except:
            db_status = 'disconnected'
        pipeline_models = os.path.join(project_root, 'models', 'disease_model.pkl')
        return {
            'status': 'healthy',
            'database': db_status,
            'ml_model': 'loaded' if os.path.exists('app/ml/model.pkl') else 'not_trained',
            'pipeline_models': 'loaded' if os.path.exists(pipeline_models) else 'not_trained'
        }
    
    # WHO GHO API Proxy (bypasses browser CORS restrictions)
    @app.route('/api/who-gho/<path:indicator>')
    def who_gho_proxy(indicator):
        """Proxy WHO GHO API requests to bypass CORS restrictions"""
        country = request.args.get('country', 'IND')
        url = f"https://ghoapi.azureedge.net/api/{indicator}?$filter=SpatialDim eq '{country}'"
        try:
            r = http_requests.get(url, timeout=15)
            if r.status_code == 200:
                data = r.json()
                values = data.get('value', [])
                # Sort by year descending and return
                values.sort(key=lambda x: x.get('TimeDim', 0), reverse=True)
                return jsonify({
                    'indicator': indicator,
                    'country': country,
                    'values': values,
                    'latest': values[0] if values else None,
                    'count': len(values),
                    'source': 'WHO GHO API (ghoapi.azureedge.net)'
                })
            return jsonify({'error': 'WHO API error', 'status': r.status_code}), 502
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    # India-specific health data endpoint (cached 15 min + parallel fetch for fast loading)
    _india_cache = {'ts': 0, 'data': None}

    @app.route('/api/india-health')
    def india_health():
        """Aggregated India health data from WHO GHO + disease.sh"""
        import time as _time
        from concurrent.futures import ThreadPoolExecutor

        now = _time.time()
        if _india_cache['data'] is not None and (now - _india_cache['ts'] < 900):
            return jsonify(_india_cache['data'])

        result = {'who': {}, 'covid': {}, 'source_info': {}}

        def fetch_who(item):
            indicator, key = item
            try:
                url = f"https://ghoapi.azureedge.net/api/{indicator}?$filter=SpatialDim eq 'IND'"
                r = http_requests.get(url, timeout=8)
                if r.status_code == 200:
                    vals = r.json().get('value', [])
                    vals.sort(key=lambda x: x.get('TimeDim', 0), reverse=True)
                    if vals:
                        return key, {
                            'value': vals[0].get('NumericValue'),
                            'year': vals[0].get('TimeDim'),
                            'history': [{'year': v['TimeDim'], 'value': v['NumericValue']} for v in vals[:8]][::-1]
                        }
            except Exception:
                pass
            return key, None

        def fetch_covid():
            try:
                r = http_requests.get('https://disease.sh/v3/covid-19/countries/india', timeout=8)
                if r.status_code == 200:
                    d = r.json()
                    return {
                        'cases': d.get('cases'), 'deaths': d.get('deaths'),
                        'recovered': d.get('recovered'), 'active': d.get('active'),
                        'critical': d.get('critical'), 'todayCases': d.get('todayCases'),
                        'todayDeaths': d.get('todayDeaths'),
                    }
            except Exception:
                pass
            return {}

        def fetch_sa():
            try:
                r = http_requests.get('https://disease.sh/v3/covid-19/countries?sort=cases', timeout=8)
                if r.status_code == 200:
                    sa = ['India', 'Pakistan', 'Bangladesh', 'Sri Lanka', 'Nepal', 'Myanmar', 'Maldives', 'Bhutan']
                    return [c for c in r.json() if c.get('country') in sa]
            except Exception:
                pass
            return []

        indicators = [
            ('MALARIA_TOTAL_CASES', 'malaria_cases'),
            ('MALARIA_EST_MORTALITY', 'malaria_mortality'),
            ('MALARIA_MICR_POS', 'malaria_confirmed'),
        ]
        with ThreadPoolExecutor(max_workers=5) as ex:
            who_futs = [ex.submit(fetch_who, item) for item in indicators]
            covid_fut = ex.submit(fetch_covid)
            sa_fut = ex.submit(fetch_sa)
            for fut in who_futs:
                k, v = fut.result()
                if v:
                    result['who'][k] = v
            result['covid'] = covid_fut.result()
            sa_res = sa_fut.result()
            if sa_res:
                result['south_asia'] = sa_res

        result['source_info'] = {
            'who_gho': {'name': 'WHO GHO API', 'url': 'ghoapi.azureedge.net', 'desc': 'World Health Organization Global Health Observatory'},
            'disease_sh': {'name': 'disease.sh', 'url': 'disease.sh', 'desc': 'Open disease data (Johns Hopkins, WHO, CDC, ECDC)'},
            'openweathermap': {'name': 'OpenWeatherMap', 'url': 'openweathermap.org', 'desc': 'Real-time weather for risk modeling'},
        }

        if result['who'] or result['covid']:
            _india_cache['ts'] = now
            _india_cache['data'] = result

        return jsonify(result)
    
    return app
