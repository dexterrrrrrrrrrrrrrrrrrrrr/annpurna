# DeSurplus

A new software-only surplus forecasting and redistribution application. This replaces the earlier ANNAPURNA application in the same repository; the prior implementation remains in Git history. No prior database is migrated or overwritten. No cloud AI, billing account, paid map key, SMS service or deployment subscription is used.

## Run (Python 3.12, tested)

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m desurplus.cli seed
python run.py
```

Open http://127.0.0.1:5055. Click a demo role, or sign in with `donor@desurplus.local`, `receiver@desurplus.local`, `driver@desurplus.local` or `admin@desurplus.local`; password `DemoRescue!2026`. Additional accounts: `receiver2` and `driver2` at the same domain/password. The seed refuses a nonempty database. All seeded history, food and organizations are synthetic; times are relative to initialization and genuinely expire. Use a new `DATA_DIR` for another demo rather than deleting operational data.

For real empty use, run `python -m desurplus.cli create-admin` instead of seeding. Register donors, receivers and drivers in the UI. An admin must verify receivers/drivers. Configure address, coordinates, capacity, holding equipment, opening status, kitchen closing hour and timezone in Profile.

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

Local scikit-learn gradient boosting uses day-of-week, production/footfall, weather/event/holiday inputs and prior-only lag, rolling-seven-day and previous-same-weekday consumption. The target is consumption; surplus is planned meals minus predicted consumption. At least 14 past daily rows are required; at least 42 enable boosting. A chronological 80/20 backtest compares boosting against the weekday baseline. The better held-out method is selected; the empirical 90th-percentile held-out absolute error supplies a planning range, not a calibrated confidence probability or production accuracy guarantee. The latest 730 rows are used; future rows are excluded. Real future pilots are required to evaluate reliability.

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
node --check desurplus/static/app.js
```

[Architecture, API and verification](docs/IMPLEMENTATION.md) explain current boundaries. [Deployment](docs/DEPLOYMENT.md) covers Docker/PostGIS, persistence, backups, HTTPS and operating limits. `scripts/browser_smoke.py` is optional: install Playwright separately and provide your existing Chrome executable; it needs no browser download. Run against an isolated, freshly seeded localhost instance only. It changes synthetic demo records.

No public deployment has been purchased/provisioned. PostgreSQL/PostGIS configuration is included but was not executed in the build verification. No SMS/WhatsApp/push service, native turn-by-turn voice navigation, live traffic integration, AI food-photo quantity model or general chatbot is included in this replacement.
