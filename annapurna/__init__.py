"""ANNAPURNA: a software-only food rescue coordinator."""
import os
import secrets
import sqlite3
from pathlib import Path
from flask import Flask, g, jsonify, request, session, current_app
from werkzeug.exceptions import HTTPException

SCHEMA = '''
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
 password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('donor','ngo','driver','admin')),
 verified INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,
 address TEXT NOT NULL, lat REAL NOT NULL, lng REAL NOT NULL,
 capacity INTEGER NOT NULL DEFAULT 100, available INTEGER NOT NULL DEFAULT 1,
 vehicle TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS foods (
 id INTEGER PRIMARY KEY, donor_id INTEGER NOT NULL REFERENCES users(id),
 title TEXT NOT NULL, category TEXT NOT NULL, meals INTEGER NOT NULL CHECK(meals>0),
 weight REAL NOT NULL, allergens TEXT NOT NULL, prepared_at TEXT NOT NULL,
 consume_by TEXT NOT NULL, storage TEXT NOT NULL, temperature REAL NOT NULL,
 ambient_minutes INTEGER NOT NULL, packaged INTEGER NOT NULL, contaminated INTEGER NOT NULL,
 address TEXT NOT NULL, lat REAL NOT NULL, lng REAL NOT NULL, notes TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'pending', screening TEXT NOT NULL,
 review_note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS demands (
 id INTEGER PRIMARY KEY, ngo_id INTEGER NOT NULL REFERENCES users(id),
 title TEXT NOT NULL, meals INTEGER NOT NULL CHECK(meals>0), reserved INTEGER NOT NULL DEFAULT 0,
 fulfilled INTEGER NOT NULL DEFAULT 0, category TEXT NOT NULL, exclude_allergens TEXT NOT NULL,
 deadline TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL,
 CHECK(reserved>=0 AND fulfilled>=0 AND reserved+fulfilled<=meals));
CREATE TABLE IF NOT EXISTS deliveries (
 id INTEGER PRIMARY KEY, food_id INTEGER UNIQUE NOT NULL REFERENCES foods(id),
 demand_id INTEGER NOT NULL REFERENCES demands(id), driver_id INTEGER REFERENCES users(id),
 status TEXT NOT NULL DEFAULT 'allocated', token TEXT UNIQUE NOT NULL,
 received_meals INTEGER, note TEXT NOT NULL DEFAULT '', lat REAL, lng REAL,
 location_at TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY, delivery_id INTEGER NOT NULL REFERENCES deliveries(id),
 actor_id INTEGER NOT NULL REFERENCES users(id), action TEXT NOT NULL, detail TEXT NOT NULL,
 created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY, actor_id INTEGER NOT NULL REFERENCES users(id),
 action TEXT NOT NULL, entity TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS food_status ON foods(status);
CREATE INDEX IF NOT EXISTS event_delivery ON events(delivery_id);
CREATE TABLE IF NOT EXISTS food_photos (
 id TEXT PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id),
 food_id INTEGER UNIQUE REFERENCES foods(id), image BLOB NOT NULL,
 sha256 TEXT NOT NULL, quality TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
 analysis TEXT, error TEXT NOT NULL DEFAULT '', attempts INTEGER NOT NULL DEFAULT 0,
 started_at TEXT, completed_at TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS photo_queue ON food_photos(status,created_at);
'''


def db():
    if 'db' not in g:
        g.db = sqlite3.connect(current_app.config['DATABASE'], timeout=15)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys=ON')
    return g.db


def create_app(config=None):
    from .configuration import environment
    env=environment()
    app = Flask(__name__, instance_relative_config=True,
                instance_path=env.get('INSTANCE_PATH') or None)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    secret_path = Path(app.instance_path) / 'session.key'
    if not secret_path.exists():
        try:
            with secret_path.open('x') as f:
                f.write(secrets.token_hex(32))
            secret_path.chmod(0o600)
        except FileExistsError:
            pass
    app.config.update(SECRET_KEY=env.get('SECRET_KEY') or secret_path.read_text(),
                      DATABASE=env.get('DATABASE') or str(Path(app.instance_path)/'annapurna.sqlite'),
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      SESSION_COOKIE_SECURE=env.get('COOKIE_SECURE') == '1',
                      MAX_CONTENT_LENGTH=9*1024*1024,
                      VISION_URL=env.get('VISION_URL','http://127.0.0.1:11434'),
                      VISION_MODEL=env.get('VISION_MODEL','gemma3:4b'),
                      VISION_PROVIDER=env.get('VISION_PROVIDER','nvidia'),
                      NVIDIA_API_KEY=env.get('NVIDIA_API_KEY',''),
                      NVIDIA_MODEL='nvidia/nemotron-3-nano-omni-30b-a3b-reasoning',
                      NVIDIA_FREE_TIER_ONLY=env.get('NVIDIA_FREE_TIER_ONLY')=='1',
                      CLOUD_VISION_DAILY_LIMIT=min(100,max(0,int(env.get('CLOUD_VISION_DAILY_LIMIT','20')))),
                      OVERPASS_URL=env.get('OVERPASS_URL','https://ovp.dresel.systems/api-as/interpreter'),
                      NOMINATIM_URL=env.get('NOMINATIM_URL','https://nominatim.openstreetmap.org'),
                      OSRM_URL=env.get('OSRM_URL','https://routing.openstreetmap.de/routed-car'),
                      MAP_USER_AGENT=env.get('MAP_USER_AGENT','ANNAPURNA/1.0 (https://github.com/dexterrrrrrrrrrrrrrrrrrrrr/annpurna)'),
                      ASSISTANT_DAILY_LIMIT=min(50,max(0,int(env.get('ASSISTANT_DAILY_LIMIT','20')))),
                      VISION_TIMEOUT=180, VISION_WORKER=True,
                      TRUSTED_HOSTS=env.get('TRUSTED_HOSTS','localhost,127.0.0.1').split(','))
    if config:
        app.config.update(config)
    with app.app_context():
        db().executescript(SCHEMA)
        from .community import SCHEMA as COMMUNITY_SCHEMA
        db().executescript(COMMUNITY_SCHEMA)
        from .quantity import SCHEMA as QUANTITY_SCHEMA
        db().executescript(QUANTITY_SCHEMA)
        from .assistant import SCHEMA as ASSISTANT_SCHEMA
        db().executescript(ASSISTANT_SCHEMA)
        db().execute('BEGIN IMMEDIATE')
        # Existing photos retain their original local consent and provider after upgrading.
        photo_columns={row['name'] for row in db().execute('PRAGMA table_info(food_photos)')}
        for name, declaration in (('provider',"TEXT NOT NULL DEFAULT 'ollama'"),
                                  ('model',"TEXT NOT NULL DEFAULT 'gemma3:4b'")):
            if name not in photo_columns:
                db().execute(f'ALTER TABLE food_photos ADD COLUMN {name} {declaration}')
        db().execute('''CREATE TABLE IF NOT EXISTS cloud_vision_budget (
            day TEXT PRIMARY KEY, attempts INTEGER NOT NULL DEFAULT 0)''')
        db().execute('CREATE TABLE IF NOT EXISTS map_cache (key TEXT PRIMARY KEY, body TEXT NOT NULL, expires REAL NOT NULL)')
        db().execute('CREATE TABLE IF NOT EXISTS map_throttle (service TEXT PRIMARY KEY, last REAL NOT NULL)')
        db().commit()

    @app.teardown_appcontext
    def close(_error):
        conn = g.pop('db', None)
        if conn:
            conn.close()

    @app.before_request
    def protect():
        if request.path.startswith('/api/') and request.is_json and (request.content_length or 0)>64*1024:
            return jsonify(error='JSON request is too large.'),413
        if request.path.startswith('/api/') and request.method not in ('GET','HEAD','OPTIONS'):
            token = request.headers.get('X-CSRF-Token', '')
            if not token or not secrets.compare_digest(token, session.get('csrf', '')):
                return jsonify(error='Refresh the page before trying again.'), 403

    @app.after_request
    def headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Content-Security-Policy'] = "default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; style-src 'self' 'unsafe-inline'; script-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        if request.path.startswith(('/api/', '/trace/')):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith('/api/'):
            return jsonify(error=error.description), error.code
        return error

    @app.errorhandler(sqlite3.IntegrityError)
    def integrity_error(_error):
        db().rollback()
        return jsonify(error='This record conflicts with an existing reservation. Refresh and try again.'), 409

    from .api import bp
    app.register_blueprint(bp)
    from .vision import photos, start_worker
    app.register_blueprint(photos)
    from .maps import maps
    app.register_blueprint(maps)
    from .community import community
    app.register_blueprint(community)
    from .quantity import quantity
    app.register_blueprint(quantity)
    from .assistant import assistant
    app.register_blueprint(assistant)
    start_worker(app)
    from .seed import seed_command, admin_command
    app.cli.add_command(seed_command)
    app.cli.add_command(admin_command)
    return app
