# ANNAPURNA

A software-only food rescue application with kitchen forecasting, live analysis, nearby discovery and accountable redistribution. The earlier green ANNAPURNA visual style is restored. Existing workflow data is preserved; the internal Python package and database filename remain `desurplus` for compatibility. No cloud AI, billing account, paid map key, SMS service or deployment subscription is used.

## Run (Python 3.12, tested)

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m desurplus.cli seed
python run.py
```

Open http://127.0.0.1:5055. For an explicitly seeded local instance, sign in with `donor@annapurna.local`, `receiver@annapurna.local`, `driver@annapurna.local` or `admin@annapurna.local`; password `DemoRescue!2026`. Additional accounts: `receiver2` and `driver2` at the same domain/password. The seed refuses a nonempty database. All seeded history, food and organizations are synthetic; times are relative to initialization and genuinely expire. Use a new `DATA_DIR` for another demo rather than deleting operational data.

For real empty use, run `python -m desurplus.cli create-admin` instead of seeding. Register donors, receivers and drivers in the UI. An admin must verify receivers/drivers. Configure address, coordinates, capacity, holding equipment, opening status, kitchen closing hour and timezone in Profile.

## Kitchen assistant: chat to CSV

Sign in as a donor and open **Kitchen assistant**. Send daily actuals in English or Hinglish, in one message or one field at a time. Example: `yesterday prepared 250, consumed 210, footfall 220, no rain, normal day, holiday no`. The assistant asks for missing fields, accepts corrections such as `consumed 205`, and shows all seven fields for review. It uses local guided parsing, not a cloud LLM or unrestricted natural-language reasoning. Numeric values and explicit labels work best; unsupported or ambiguous answers prompt clarification.

Click **Save record & CSV** to confirm. It saves donor-scoped history, atomically writes the private CSV under `DATA_DIR/exports/kitchen-<user-id>.csv`, and makes those actuals available to forecasting and analysis. Download your complete history in the same import-ready format. Drafts survive refresh/sign-out and are account-scoped; starting another record discards only the current conversation. Replacing an existing day requires explicit confirmation. A stale tab cannot overwrite a newer chat revision. On disk-write failure, saved history is retained and a clear retryable CSV warning appears; downloading regenerates the export from committed data.

[Presentation CSV](examples/kitchen-history.csv) contains 90 **generated illustrative** daily records, ready to import; [presentation steps](examples/README.md) explain the workflow and provenance. Do not treat these as actual kitchen observations. They are not imported automatically or mixed into operational records. The normal login uses account credentials, with no quick-role presentation controls. The signup and existing role permissions remain functional.

## Complete workflow

1. **Donor / Forecast:** import past daily kitchen totals as CSV (`day,prepared,consumed,footfall,rain_mm,event_scale,holiday`). Forecast from planned production, expected footfall, rain, event scale and holidays. Review the surplus range, held-out error and synthetic-data label.
2. The local minute worker produces an inbox prompt within three hours before configured closing. Automatic inputs use disclosed recent averages, not invented live weather/attendance. No donation is created automatically.
3. **Confirm actual surplus:** choose a forecast and enter actual food quantities, preparation time, handling details, allergens, coordinates and declared consumption deadline. Only today's available forecast can be confirmed, once. Independent food entry also works.
4. **Admin / Food batches:** record physical inspection findings and approve/reject. Current blocking rules cannot be overridden. **Receiver / Demand:** post meal needs, allergen exclusions, category, urgency and deadline. Set daily intake and storage/immediate-consumption capabilities in Profile; toggle closed/full when needed.
5. **Admin / Rescues:** allocate confirmed surplus. OR-Tools CP-SAT splits integer meals across receivers. Allocation atomically reserves batch quantity, demand and daily intake. Capacity accounts for accepted receipts today plus all outstanding commitments.
6. **Admin / Routes:** optimize across the available verified fleet. OR-Tools enforces vehicle load, pickup precedence, onboard driver identity, delivery windows, five-minute service and a ten-minute handoff buffer. Unreachable uncollected pickup/drop pairs are dropped together. Up to three dropped jobs are automatically tried against closer compatible receivers; reassignment commits only when the new fleet solve improves feasibility. Otherwise the inbox requests intervention. Onboard expired food causes an explicit failure, never silent reassignment or positive acceptance.
7. **Driver:** see ordered stops and ETAs; open navigation in OpenStreetMap. Share a current location voluntarily to replan. Coordinates plus timestamp are streamed to authorized participants through WebSockets. There is no live traffic feed, continuous GPS collection or guaranteed ETA.
8. **Donor:** open a rescue and display pickup QR. **Receiver:** display drop-off QR. The driver scans the organization's QR (supported `BarcodeDetector` browsers), uploads a QR image, or enters the fallback handoff code. Both stages require physical inspection notes, a manually measured temperature and an actual uploaded photo. The server checks assignment, stage, token, current rules and actual onboard load. Replays fail.
9. **Receiver:** record accepted meals after delivery, including partial or zero. Only accepted meals count in analytics. Unaccepted demand reopens; cancelled food is not returned to supply. Issues can be reported through the participant cancellation flow.
10. **Custody:** authorized participants inspect timestamped evidence and hash-chain verification. Photos are private, normalized to JPEG and stripped of original metadata. The chain is tamper-evident in the application, not immutable against a database administrator.

## Forecast implementation

Local scikit-learn gradient boosting uses day-of-week, production/footfall, weather/event/holiday inputs and prior-only lag, rolling-seven-day and previous-same-weekday consumption. The target is consumption; surplus is planned meals minus predicted consumption. At least 14 past daily rows are required; at least 42 enable boosting. A chronological 65% training / 20% selection / 15% untouched test split compares boosting against the weekday baseline using only the selection block. The chosen method is refitted on training plus selection for final test scoring. The final planning model uses all prior history. Selection residuals supply an empirical planning range; final-test MAE, RMSE, WAPE, bias, coverage and per-day comparisons are shown. This is not a production accuracy guarantee. The latest 730 rows are used; future rows are excluded. Real future pilots are required to evaluate reliability.

## Analysis and nearby discovery

Record completed-day actuals directly or import CSV; Analysis reads current kitchen records, trends and saved-forecast versus later-actual errors. No feedback is invented before later actuals exist. Forecasts expose data fingerprints, input ranges and warnings for sparse/stale or unfamiliar inputs.

Nearby network supports browser position, manual coordinates and town search with explicit public-service consent. Select the intended area, then search restaurants or shelters. Common Hunusmaranahalli spelling is normalized to Hunasamaranahalli and disclosed. Results are mapped leads, not enrolled donors or confirmed food. Load the map separately on demand. Legacy demo emails remain accepted with existing databases.

## Stack and costs

- FastAPI, SQLAlchemy, SQLite for a single-machine demo, PostgreSQL/PostGIS Compose option for deployment.
- Original responsive HTML/CSS/JavaScript client. No frontend build, React dependency tree or native mobile app is required; this keeps disk use and setup small.
- Local scikit-learn, OR-Tools and a lightweight persistent inbox scheduler inside the single API process. No LLM/model download, Celery/Redis or paid notification provider.
- Weather input works manually. Optional `ALLOW_PUBLIC_WEATHER=1` calls the fixed Open-Meteo free **non-commercial** API after an explicit UI click; provider terms apply. It is not OpenWeatherMap, which would require account/key setup. There is no paid fallback.
- Default route distances are labeled haversine x1.3 at 25 km/h. Optional `ALLOW_PUBLIC_MAPS=1` permits explicit OSRM road matrix requests. Public API availability/usage policies apply; self-host OSRM for independent operation. An OpenStreetMap navigation link opens an external site only when clicked.
- Local execution incurs no API/service charges configured by this project. Your own hardware, internet, electricity and any hosting you separately choose remain your responsibility. No promise of permanently free commercial hosting.

## Food-handling policy

See [policy sources and limits](docs/POLICY.md). The app deliberately does not assign unsupported universal "rice = 3 hours / bread = 12 hours" safety claims. It constrains declared windows using conservative demonstration rules and cumulative ambient exposure. User-entered temperatures and photos cannot prove pathogen absence or certify safety. Train operators and have local approved procedures reviewed before actual redistribution.

## Tests and deployment

```sh
python -m pytest -q tests
node --test tests/location.test.cjs
node --check desurplus/static/app.js
node --check desurplus/static/insights.js
node --check desurplus/static/intake.js
```

[Measured working-status report](docs/VERIFICATION.md) records actual checks and limitations. [Architecture, API and verification](docs/IMPLEMENTATION.md) explain current boundaries. [Deployment](docs/DEPLOYMENT.md) covers Docker/PostGIS, persistence, backups, HTTPS and operating limits. `scripts/browser_smoke.py` is optional: install Playwright separately and provide your existing Chrome executable; it needs no browser download. Run against an isolated, freshly seeded localhost instance only. It changes synthetic demo records.

The application is deployed on the existing free Render service with private Supabase PostgreSQL persistence. PostGIS is not required by the current geospatial adapter. Optional NVIDIA photo suggestions need a fresh server API key and provider quota; they never certify safety or supply exact quantities. No SMS/WhatsApp/push service, native turn-by-turn voice navigation or live traffic feed is configured. Local kitchen and receiver delivery assistants are grounded in stored records.

The new chat browser check is `scripts/verify_intake_ui.py` using the same optional Playwright/existing Chrome setup and an isolated freshly seeded localhost instance. It registers its own test donor, then exercises confirmation, CSV, persistence, correction, replacement, ML and mobile layout. No deployment was performed.

## Digital food twin, telemetry and hubs

Handling simulator includes an interactive WebGL tray, sensor OLED, animated scenario cues and 12-hour playback. Telemetry supports batch-bound device secrets, measured readings, escalation-only handling checks and critical alerts. Area pool projects declared handling deadlines separately from reserved hub inventory. Hubs supports constrained two-leg routes, physical inspection holds and a new QR for the second pickup. Donor intake checks and receiver dietary preferences are enforced on the server. See [setup, API and operational limits](deploy/PHOTO-HANDLING.md).

The free service can sleep; monitoring is not continuously guaranteed. No photo, simulated curve or uncalibrated gas value certifies food safety.
