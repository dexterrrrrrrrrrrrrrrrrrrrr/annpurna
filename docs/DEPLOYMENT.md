# Running and deployment

## Settings

`DATA_DIR` defaults to `instance/`; keep the SQLite database and `evidence/` directory together in backups. `DATABASE_URL` optionally selects `postgresql+psycopg://...`. `HOST` defaults to 127.0.0.1, `PORT` to 5055. `COOKIE_SECURE=1` is mandatory behind HTTPS. `ALLOWED_HOSTS` is a comma-separated hostname list. `ALLOW_PUBLIC_MAPS` and `ALLOW_PUBLIC_WEATHER` default off. No API keys or billing credentials are needed.

`python run.py` runs one Uvicorn worker. The persistent-alert scheduler runs every 60 seconds within it; forecast notifications are deduplicated in the database. It does not run while the application is stopped and cannot send an offline push message. A late restart within the three-hour pre-closing window catches up. It does not retroactively confirm food. `python -m desurplus.cli worker-once` runs a manual tick.

SQLite uses BEGIN IMMEDIATE; PostgreSQL uses a shared locked mutex row to serialize allocation, custody and budget-changing transactions across requests. The first release uses simple global serialization rather than high-throughput per-kitchen locks. There is no general schema migration mechanism; back up and add Alembic migrations before changing a real installation's schema. Keep using this replacement application’s existing database; the older Flask ANNAPURNA schema is incompatible. Public branding does not require a database rename.

## Docker and PostGIS

```sh
cp .env.example .env
# Set a long random POSTGRES_PASSWORD in .env.
docker compose up --build -d
docker compose exec app python -m desurplus.cli create-admin
docker compose exec -T db psql -U desurplus -d desurplus < deploy/index-postgis.sql
```

The database service is not exposed on a host port. PostGIS is installed by the image; the read-only bootstrap SQL adds a geospatial expression index. `GET /api/receivers/nearby` uses ST_DWithin on PostgreSQL and haversine filtering on SQLite. The frontend uses direct organization coordinates for route planning. Compose uses a named database volume and app-evidence volume; nothing contacts paid hosting. The app listens on localhost:5055. Add a reverse proxy and HTTPS for remote access; set COOKIE_SECURE=1 and ALLOWED_HOSTS to your real domain. Never publish demo credentials.

The PostGIS deployment path is provided but was not executed during this build. Validate extension availability, permissions, backups, restores and network policy in your environment. One-time schema creation is suitable for this MVP, not a rolling multi-version deployment.

## External services and actual operations

Public weather is optional and restricted to Open-Meteo's non-commercial free terms: https://open-meteo.com/en/terms . Route matrices optionally use the public OSRM endpoint backed by OpenStreetMap; it has no SLA, no live traffic feed and may be unavailable/rate limited. Self-host routing data/services for production volume; no automatic paid fallback is configured. OSM external navigation links clearly leave the app.

Before public operation: configure central reverse-proxy abuse limits, HTTPS, session/evidence retention and deletion procedures, backups, and real-world handling responsibilities. The app includes password hashing, HttpOnly/SameSite cookies, per-account/IP login-attempt throttling, CSRF, restrictive CSP, input/body limits, authorization and private evidence access. It has no password recovery or external email verification. Local evidence files and application custody chains are not immutable archival storage. Automatic reassignment only applies before pickup and only when the bounded re-solve proves a feasible improvement. Failed onboard plans need human intervention.

For low storage use, create the virtual environment under a temporary path and install with `pip --no-cache-dir`. Keep it while the app runs; remove only that environment when finished. Preserve your real database/evidence. The build's test environment is removed after verification; setup is reproducible from requirements.

Map discovery and tiles require explicit consent. See IMPLEMENTATION for cache limits and public service usage. Local ML needs no API key. No paid fallback is configured.

Conversational drafts reside in the new additive `intake_conversations` table. Private CSV snapshots reside in DATA_DIR/exports and are reproducible from history. Existing schemas are preserved; startup only creates this new table. Continue using one worker. No public deployment or paid provider was configured for this update.
