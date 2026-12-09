# ANNAPURNA

A working, software-only food rescue and redistribution MVP for **dexterrrrrrrrrrrrrrrrrrrrr**. Donors, NGOs, drivers and administrators coordinate surplus food with transparent screening, matching, capacity-aware routes and accountable delivery handoffs. Real local vision inference through Ollama, with no API key or per-request API fee. No IoT, paid maps or hardware.

## Run locally

Python **3.9–3.12**; Python **3.11** recommended. Run from this directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app run seed
python run.py
```

Open **http://127.0.0.1:5055**. The server serves both the UI and REST API. Persistent SQLite data and a generated session key live in `instance/`, excluded from Git. No frontend build or database service is needed. The app is styled with local CSS, vanilla JavaScript and SVG icons; no remote assets or CDNs.

The demo seed is additive and never resets existing accounts, passwords or workflow records. Seed dates are relative to the time of first initialization; food genuinely expires, so submit a new batch if revisiting the demo later. To start a separate fresh demo without deleting records, set `DATABASE` to a new SQLite filename before seeding and running.

| Workspace | Email | Password |
| --- | --- | --- |
| Donor | donor@annapurna.local | RescueDemo!2026 |
| NGO | ngo@annapurna.local | RescueDemo!2026 |
| Driver | driver@annapurna.local | RescueDemo!2026 |
| Admin | admin@annapurna.local | RescueDemo!2026 |

Extra accounts: `ngo2@annapurna.local` and `driver2@annapurna.local`, same demo password. Demo buttons perform ordinary password authentication. They only work if demo users have been explicitly seeded. New NGO/driver accounts require admin verification; donor accounts can submit immediately. Administrator registration is never public.

For an empty instance without demo records:

```sh
python -m flask --app run create-admin
```

This prompts for an email, name and hidden password. Then register donors, NGOs and drivers through the UI. Set organization locations and capacity in Profile; verify NGOs and drivers in People.

## Enable real food photo analysis (free local API)

Install [Ollama](https://ollama.com/), start its local service, then download the vision model:

```sh
ollama pull gemma3:4b
# If Ollama is not already running as an app/service:
ollama serve
```

The model download is about 3.3 GB. The Flask server calls `http://127.0.0.1:11434` using Ollama's actual multimodal inference API. No API key or paid subscription is used; inference consumes your server's RAM/CPU/GPU and electricity. Text-only models cannot analyze images. On another server install Ollama there too, or configure a trusted private `VISION_URL`. Do not expose the unauthenticated Ollama service publicly. `VISION_MODEL` defaults to `gemma3:4b`.

In **Donor → Share surplus**, choose a photograph of the actual batch, confirm permission and click **Analyze photo**. Fill in measured quantities/handling while it runs. Results persist in SQLite and include recognizable food, distinct visible units (not meals), evidence, packaging observations, concerns and a human reviewer checklist. Image brightness/detail checks run on decoded pixels before model inference. Submit after analysis completes; the photo and result become immutable evidence on that batch. Admins must view and acknowledge it as well as inspect the food before approving. NGO/driver participants can view the same evidence, but public QR pages do not reveal photographs.

Photos cannot establish pathogens, allergens, time/temperature history, freshness or kilograms. Quantity remains donor-measured. The model is a general vision model, not a validated food inspection model. It can misidentify food or miss visible problems. Human review remains mandatory. No provider connection, invalid output or timeout produces a fake result: the UI shows a failed state with a bounded retry option.

See [photo analysis details](docs/VISION.md) for the API, queue, privacy, evaluation and operating limits.

## Try a complete rescue

1. **Donor:** Share surplus. Upload/analyze a batch photo if available, then enter meals, weight, preparation/consumption times, declared storage temperature, total ambient exposure, allergens, packaging and pickup coordinates. Preview screening, then submit. Blocked declarations are recorded but cannot enter matching.
2. **Admin:** Open a pending batch. Record a human inspection with findings; approve or reject. Approval never overrides a blocked current screening result.
3. **NGO:** Post a community need: meal count, accepted category, excluded allergens and receiving deadline. Set the organization's concurrent receiving capacity and address in Profile.
4. **NGO or admin:** Open an available batch, choose Find matching needs and reserve a compatible whole batch. Matching explains distance, demand fit and past fulfillment. Reservation is atomic and prevents duplicate claims.
5. **Admin:** In Rescues, assign a verified, available driver with vehicle details. The server checks all assigned stops for that vehicle against capacity and deadlines. Use Route planner to view ordered stops, estimated distance/ETAs and the schematic.
6. **Driver:** Confirm pickup after checking handling and packaging, optionally share coordinates manually or via browser geolocation, then mark delivered. Actual onboard quantities cannot exceed vehicle capacity even if stops are performed out of the suggested order.
7. **NGO:** Inspect and confirm actual accepted meals. Partial acceptance is supported. Record zero for unsuitable/expired food. Unaccepted quantities reopen remaining demand; the food batch itself stays closed.
8. **Everyone involved:** Track events and shared location, open QR trace records, and inspect confirmed-meal analytics. Admins also get verification and audit history.

NGOs/admins can report an issue and cancel an active rescue, releasing the demand reservation. Donors can cancel unallocated batches. Cancellation never returns a potentially mishandled batch to the available pool.

## Features and practical limits

- Four role-specific workspaces with login/registration, verification, profile management and ownership checks.
- Food listings, declared allergens and actual quantities; NGO demands with reservations and fulfillment accounting. Whole-batch matching avoids ambiguous split ownership in this MVP.
- SAFPRO-style rule screening, with reasons and current remaining window. **This application cannot certify safety, detect pathogens, or infer handling history from a photo.** Inputs are self-reported. Human inspection is mandatory before approval, pickup and positive receipt. The demonstration policy is not a validated shelf-life model or jurisdiction-specific operating procedure.
- Explainable matching filters verified organizations by capacity, demand, category, allergen conflicts and estimated travel feasibility. It ranks distance, meal fit and prior fulfillment. The matching rank is deterministic; vision observations are kept separate from dietary declarations and safety screening.
- **OR-Tools** single-vehicle pickup/delivery optimization across all assigned jobs. Includes pickup precedence, onboard meal capacity and delivery time windows. Vehicle assignment is selected by an admin and feasibility-checked; this is not global multi-vehicle fleet optimization. If OR-Tools cannot be imported, an explicitly labeled greedy fallback still enforces those constraints, but can miss feasible routes.
- Distance estimates use haversine × 1.3, 25 km/h and five minutes per stop. No live traffic, road geometry, map navigation, routing API, ongoing GPS service, or optimality guarantee within the one-second solver limit. The schematic intentionally does not present straight lines as roads.
- Delivery state and location update through the server. Workspaces poll every 20 seconds while visible and idle. Location requires voluntary sharing and is accessible to rescue participants. No background sensor collection.
- QR codes link to high-entropy, possession-based trace pages with food metadata and handoff timestamps, excluding private contacts and precise locations. With loopback URLs, a phone cannot reach your laptop: for cross-device testing run on a trusted reachable host and set `TRUSTED_HOSTS` accordingly. QR codes are trace links, not authentication or safety certificates.
- Analytics count only accepted meals, including partial receipts. No invented environmental savings, meal estimates from images, or fabricated impact history.

## Tests

```sh
python -m pytest -q
node --check annapurna/static/app.js   # optional: needs Node.js
```

Tests use isolated temporary SQLite databases. Coverage includes full role handoff, partial/zero receipts, dynamic expiry, blocked overrides, CSRF, authorization, public trace privacy, duplicate/concurrent claims, capacity and dietary/allergen/deadline filters, actual vehicle load, verification, input validation, OR-Tools routing and the fallback. See [verification notes](docs/VERIFICATION.md) for observed browser checks.

## Configuration

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE` | `instance/annapurna.sqlite` | SQLite filename. Parent directory must exist. |
| `SECRET_KEY` | generated private `instance/session.key` | Stable signing key; set a strong random value for hosted use. |
| `COOKIE_SECURE` | unset | Set `1` when served over HTTPS. |
| `TRUSTED_HOSTS` | `localhost,127.0.0.1` | Comma-separated accepted hostnames; add your own host for network use. |
| `HOST` | `127.0.0.1` | Development-server bind interface. |
| `PORT` | `5055` | Development-server port. |

The development server is for local use. Hosting requires a production WSGI server, HTTPS, backups of SQLite and the signing key, an appropriate reverse-proxy rate limit, logging/retention policy, and a reviewed food handling procedure. The app has signed HttpOnly/SameSite cookies, CSRF protection, PBKDF2 hashes, input checks, CSP and role/record authorization. The session-based retry limiter is only a demo measure and can be bypassed by clearing cookies; apply a central IP/account limiter before public exposure. Photo uploads and local vision analysis are implemented. Password recovery, email delivery, a general schema migration framework and production hosting are not configured in this MVP. New photo tables are added idempotently when the application starts.

## Reference and provenance

The actual [Zeeshan-X11/Ann-Seva repository](https://github.com/Zeeshan-X11/Ann-Seva) was inspected at commit `a3200deee7999785e17f686ef8008af08ef615ec` on December 9, 2026. It uses React/Vite, Express/TypeScript and MongoDB transactions, and implements manual donation/verification/allocation/delivery flows. Its optimizer and vision directories are reserved stubs. At inspection, GitHub returned `license: null` and the recursive tree contained no LICENSE file.

This repository contains an **original implementation informed by those workflows**. No upstream source code, styling or assets have been copied, vendored or relicensed. The third-party repository was not modified. SQLite and Flask replace the multi-service setup to make a functional local MVP reproducible without MongoDB/Docker. The useful role, review, allocation, driver handoff, NGO receipt and audit concepts are retained. See [architecture](docs/ARCHITECTURE.md), [API](docs/API.md) and [provenance](docs/PROVENANCE.md).
