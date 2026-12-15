# ANNAPURNA - observed working status

Verified locally on 15 December 2026. These are executed checks, not projected results. Tests used isolated synthetic demo databases; existing user records were preserved.

| Area | Observed result | Evidence / boundary |
| --- | --- | --- |
| Backend, algorithms and access controls | PASS: 28 tests | SQLite, actual sklearn and OR-Tools; split allocation, fleet, custody, receipt, expiry, concurrency, profile, forecasting, maps and permissions. |
| Location and CSV input logic | PASS: 9 Node tests | Success, denied/unavailable/timeout/invalid coordinates, independent deadline and strict CSV validation. |
| Installed Chrome workflow | PASS: 16 checks, zero page JavaScript errors | Actual CSV upload, two model runs, analysis, live discovery, map images, admin split/routes, dialog, People/Inbox/Profile, mobile layout and WebSocket draft persistence. |
| Public geocoder and nearby search | PASS during live checks | Hunusmaranahalli -> disclosed Hunasamaranahalli query. Explicit selection; 24 mapped restaurant results returned. Includes Cafe Coffee Day, Maa Bhagwati Hotel and Adyar Ananda Bhavan. These are map leads, not confirmed partners. |
| Map background | PASS | Six visible OpenStreetMap PNG images loaded at 256 px each, inspected in Chrome. Fixed-host cached relay resolves the failed direct-browser tile connection. |
| Weather and road routing | PASS during live requests | Open-Meteo HTTP 200; route response HTTP 200 with road_matrix=true and no provider warning. Public availability is not guaranteed. |
| Physical device GPS / camera / field deliveries | NOT VERIFIED | Browser position was supplied by the test framework; denial was a controlled callback. Test photos and handoffs are synthetic. |
| PostgreSQL/PostGIS, Docker and public deployment | NOT RUN | Configuration is supplied; local verification used SQLite. |
| Real kitchen forecast accuracy | NOT ESTABLISHED | Requires timestamped predictions followed by independently collected actual consumption. |

## Measured prediction experiment

Entered 180 controlled synthetic daily observations through the real CSV upload screen. Inputs varied production, footfall, rainfall, events and holidays. A deterministic seed makes this experiment reproducible; its simple consumption relationship is easier than a real kitchen.

- Model: local gradient boosting, daily-consumption-v3; no cloud key or paid inference.
- Chronological split: 117 training days, 36 selection days, 27 untouched final-test days. Selection chooses between boosting and a weekday baseline; final-test targets do not choose the model.
- Final-test MAE: **2.935 meals**; baseline MAE: **33.981 meals**.
- Final-test RMSE: **3.672 meals**; WAPE: **2.448%**; bias: **0.152 meals**.
- Empirical planning-band coverage on final test: **92.59%**. Future coverage is not guaranteed.
- Planned production fixed at 260: changing expected footfall from 80 to 200 changed predicted surplus from **185 to 97 meals**. The UI actually called the model twice; these were not hardcoded counters.

Evaluation is one-step daily forecasting with previous observed history. These values do not establish multi-day rollout reliability or real-world accuracy. Future footfall/weather inputs may themselves be wrong. Sparse history uses a disclosed baseline/unavailable state rather than fabricated predictions. Out-of-range and stale history warnings are shown.

## What changed

Restored ANNAPURNA branding and the earlier forest-green/sage/ivory visual language while retaining the working replacement backend. Added completed-day entry, independently scored ML predictions, actual-versus-predicted tables, feature importance, database analysis, future feedback and live nearby discovery. Existing DeSurplus email aliases and database filenames remain internally compatible; saved records are not reset.

Fixed real issues found during verification: geocoder spelling mismatch, the unavailable original Overpass endpoint, swallowed direct tile connection failure and test polling blocked by restrictive page policy. Public service failures now remain visible rather than becoming empty success.

One restricted automated Chrome launch aborted during macOS application registration (process 17114), before opening the website. Its permitted retry ran successfully in an isolated profile. The crash is not evidence that the website process failed; the exact OS cause is not established.

## Reproduce

Follow README setup. Run `python -m pytest -q tests`, `node --test tests/location.test.cjs`, and JavaScript syntax checks. For UI verification install Playwright 1.52.0 separately, use an existing Chrome binary, seed a fresh DATA_DIR, start that instance on port 5056 with optional maps/weather enabled, and run `CHROME_EXECUTABLE=/path/to/chrome python scripts/verify_ui.py`. It changes synthetic records; never target operational data.

Local detailed results and inspected screenshots are in `output/verification/` (excluded from Git/source package). The report describes actual run scope; it is not a claim that every possible browser, device, failure mode or deployment has been verified. Safety screening uses declared handling plus human inspection; it does not certify food safety. No paid provider or billing fallback is configured.
