# Architecture, API and verification

## Architecture

`desurplus/models.py`: SQLAlchemy schema, serialized transactions, sessions, persistent alerts, custody hashing. A batch owns unallocated supply; a demand owns unreserved need; a shipment owns an integer meal reservation between them. One batch can have multiple shipments. Only accepted receipt counts as impact. Outstanding commitments reserve receiver intake; accepted receipts count on their receipt date (UTC capacity day).

`forecast.py`: chronological feature construction and model evaluation. No provider/model API is used. At each historical feature row, only preceding days supply consumption lags. Rain, event scale and footfall are external inputs; expected rather than unknowable future realized footfall must be supplied at forecast time. Missing historical signal quality affects real performance. Same-weekday baseline is preferred when its holdout MAE is better than boosting. The nominal error interval is empirical, not a formal coverage guarantee.

`optimize.py`: CP-SAT joint integer supply/demand matching and multi-vehicle pickup/delivery routing. Allocation maximizes delivered meals first, then urgency/zero-recent-fulfillment/distance scores. Receiving capacity is a hard shared constraint across demands. Routing allows dropping uncollected pickup/drop pairs together with penalties proportional to meals. Picked-up food is mandatory, tied to its actual driver and counted as initial load. A failed onboard plan is never hidden by dropping that food. Routing search has a one-second budget; no proof of global route optimality is claimed. Allocation has a two-second budget. The MVP limits route planning to 100 active shipments.

`api.py`: typed FastAPI endpoints, persistent authentication/CSRF, participant-scoped data and private photo access. Route updates run after location sharing and handoff/cancellation transitions. A bounded improvement search tries at most three dropped shipments and two closer candidates each. It only reassigns untouched food when another fleet solve proves the job is served and fewer jobs are dropped; a transaction savepoint rejects unsuccessful changes. Changed organization QR secrets rotate. Old demand reservations are released; new ones are reserved. Remaining failures create a coordinator inbox alert.

The background task checks kitchen timezones/closing hours and near-expiry shipments each minute. Forecast alerts deduplicate by donor/local date. It stores no invented donation and does not run while the server is off. WebSocket clients receive role-scoped refreshed records every three seconds, rechecking their session each tick. Draft forms are not rerendered by ticks, and client account checks reject late cross-account payloads. WebSockets are same-origin and read-only; mutations use CSRF-protected HTTP.

`static/`: original responsive browser client, no build process. Supports role registration/login, CSV kitchen history, forecasts and actual confirmation, receiving conditions/demands, batch inspection, allocation, fleet stops/navigation, optional geolocation, private QR/evidence workflows, actual receipts and operations inbox. Browser BarcodeDetector support is optional; a typed organization code provides an explicit fallback. Real device camera/geolocation permission behavior needs device testing.

## Main API contracts

- POST `/api/register`, POST `/api/login`; GET `/api/session`; POST `/api/logout`.
- GET `/api/state`: role-scoped workspace. PUT `/api/profile`: whitelisted capacity/location/conditions. POST `/api/people/{id}/verify`: admin only.
- POST `/api/history`: array of validated past daily totals; duplicate days in one request fail, stored days replace. GET `/api/history.csv`: own totals.
- POST `/api/forecast`: day, planned, footfall, rain_mm, event_scale, holiday. Returns report/backtest/range. POST `/api/batches`: actual quantity and declared handling plus optional own forecast_id.
- POST `/api/batches/{id}/review`: admin-approved flag and physical findings. POST `/api/demands`: verified receiver demand/category/excluded allergens/urgency/deadline.
- POST `/api/allocate`: admin split reservations. POST `/api/routes` with roads flag: admin fleet optimization and bounded automatic closer reassignment. POST `/api/location`: driver fix; at most one per 15 seconds; triggers replanning.
- GET `/api/shipments/{id}/qr/{pickup|dropoff}` or `/handoff-code/{pickup|dropoff}`: only corresponding organization/admin. POST `/api/shipments/{id}/handoff/{pickup|dropoff}`: assigned verified driver, correct one-time stage/token, measured temperature, inspection and base64 photo.
- POST `/api/shipments/{id}/receipt`: actual accepted meals and inspection; receiver only. POST `/api/shipments/{id}/cancel`: participant issue reason. GET `/api/shipments/{id}/custody`: participant hash verification/evidence history. GET `/api/evidence/{hash}.jpg`: participants only.
- GET `/api/receivers/nearby?lat=&lng=&radius_km=`: verified open receiver directory, donor/admin only. PostgreSQL uses PostGIS; SQLite uses haversine.
- GET `/api/weather?lat=&lng=`: optional non-commercial provider, disabled by default. `/ws`: authenticated same-origin updates. `/health`: readiness identity. `/openapi.json`: machine-readable API schema; CDN-dependent Swagger UI is intentionally disabled.

UTC epoch seconds are used for workflow timestamps; the client converts local datetime input. Sessions expire after eight hours and are stored by token digest. Business mutation requests require `X-CSRF` from login/session. Private contacts, QR secrets and unrelated stops are excluded from shared state. All input schemas reject extra keys and nonfinite numbers. Body limit is 3.5 MB; photos are limited to 2 MB and 12 megapixels, re-encoded without original metadata. Credentials are scrypt-hashed; session cookies are HttpOnly/SameSite Strict and optionally Secure behind HTTPS.

## Prediction, analysis and discovery update

Forecast v3 uses independent chronological training, selection and final-test blocks. See README and VERIFICATION for measured results; model selection never uses final-test targets. Row features use prior consumption only. Metrics evaluate daily one-step forecasts with prior actual history, not an untested long-range multi-day rollout.

`analysis.py` reads donor-scoped live totals and trends. For feedback, the earliest saved forecast per date matching actual preparation quantity is compared with later actuals. It does not select the best prediction retrospectively.

`network.py` uses fixed Nominatim and regional Overpass URLs, serialized public queries, bounded response size and a 100-entry cache. Primary and fallback Overpass failures produce an explicit unavailable response. Place results are unverified leads. India town search is currently the supported geocoder scope.

Additional authenticated endpoints:
- GET `/api/history`, POST `/api/history`: donor completed daily actuals, validated in kitchen timezone.
- GET `/api/analysis`: donor totals, daily trends, weekday means and matched forecast feedback.
- GET `/api/places/search?q=&consent=true`: explicit area choices, cached disclosure.
- GET `/api/places/nearby?lat=&lng=&radius_km=&category=&consent=true`: restaurants or shelters within 1–10 km.
- GET `/api/map-tiles/{z}/{x}/{y}.png?consent=true`: fixed-host OSM PNG relay. Seven-day local/browser caching, maximum 128 tiles (16 MB), maximum 60 uncached requests per minute, no bulk prefetch. Cache saturation is explicit; external place links remain usable. Tile requests identify this project and forward the app base URL as Referer. Public services have no SLA; use an appropriate provider or self-host for deployment scale. [OSM tile policy](https://operations.osmfoundation.org/policies/tiles/).

## Observed verification

See [VERIFICATION.md](VERIFICATION.md) for the 15 December 2026 run, exact synthetic-data metrics, observed network checks and boundaries. Current tests cover real SQLite, scikit-learn, OR-Tools, authorization, custody, history, forecast scoring, profile updates, map consent/caching/failures and controlled GPS callbacks. Chrome tests use an isolated profile and synthetic records, not the user's browser account.

## Donor conversational intake

`IntakeConversation` is a new additive table keyed by donor ID. Startup creates the missing table without rewriting existing tables or operational history. Its JSON draft and last 80 messages persist with an optimistic revision number; normal serialized transactions protect concurrent updates. No cloud LLM, speech service or API key is involved. Explicit labels, numeric single-field answers, supported relative/absolute dates, English/Hinglish aliases and limited Hindi script are parsed locally. This is a guided data assistant, not general language understanding. Unclear units, approximate ranges, conflicting values, invalid dates and impossible totals are not silently filled. No default rain/event/holiday values are invented.

Authenticated donor-only endpoints:
- GET `/api/intake`: current draft, bounded transcript, revision, missing field and existing-day flag.
- POST `/api/intake/messages`: `{revision, message}`; validation replies retain the previous valid draft.
- POST `/api/intake/reset`: `{revision}`; clears the conversation, retaining saved history.
- POST `/api/intake/save`: `{revision, replace_existing:false}`; requires all seven valid fields and a completed date in kitchen timezone. Existing daily records require explicit `replace_existing:true`.
- GET `/api/history.csv`: regenerates and downloads only the signed-in donor's committed history. CSV imports and confirmed chat saves also update the private disk copy. Atomic replacement and a process lock prevent partial files; one API worker remains the supported runtime. The database is the source of truth, CSV a reproducible materialized export. The directory is not exposed through static hosting. Files are created private (0600), folder 0700.

History and CSV are separate persistence mechanisms; a disk failure after a committed history transaction returns `csv_ready:false` plus a warning rather than pretending that the file was written. Retry download rebuilds it without duplicate entry. Include `exports/` with backups if retaining CSV copies, or regenerate them from the database. `IntakeConversation` messages are included in database backups; clear the conversation using Start another record when no longer required. Current application has no account deletion workflow; deployment retention policy remains required.
