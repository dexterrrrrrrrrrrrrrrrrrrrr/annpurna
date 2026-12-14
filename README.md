# ANNAPURNA

A working, software-only food rescue and redistribution MVP for **dexterrrrrrrrrrrrrrrrrrrrr**. Donors, NGOs, drivers and administrators coordinate surplus food with transparent screening, matching, capacity-aware routes and accountable delivery handoffs. Hosted NVIDIA Nemotron vision through its free developer API, or explicitly selected local Ollama inference. No IoT, paid maps or hardware.

## Ask ANNAPURNA

A read-only assistant answers from fresh, role-authorized rescue records: pickup status/timestamps, receiving NGO/address, assigned driver/vehicle, last shared position and next responsibilities. Open **Ask ANNAPURNA** or **Ask about this rescue** in a rescue detail. An on-page inbox highlights deadline/screening attention. Answers include checked-at times and source buttons; no chat action allocates, approves or marks delivery.

Local record lookup works without a key. Explicitly opted-in NVIDIA interpretation uses the existing server-side key to classify the question; rescue records stay on the app server, and server code supplies the facts. Missing/failed/cloud-limited interpretation falls back transparently. A separate ASSISTANT_DAILY_LIMIT defaults to 20 cloud attempts/UTC day. No paid fallback is configured. See [assistant setup, privacy and verification limits](docs/ASSISTANT.md). Live chatbot inference and visual browser verification remain to be checked on a configured working machine.

## Run locally

Python **3.9–3.12**; Python **3.11** recommended. Run from this directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app run seed
cp .env.example .env  # add your free NVIDIA key and confirmation when available
python run.py
```

Open **http://127.0.0.1:5055**. The server serves both the UI and REST API. Persistent SQLite data and a generated session key live in `instance/`, excluded from Git. No frontend build or database service is needed. The app is styled with local CSS, vanilla JavaScript and SVG icons; vendored Leaflet; map tiles load from OpenStreetMap only when requested.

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

## Real hosted food photo API and future deployment

The default provider is **NVIDIA Nemotron**, using the real hosted NVIDIA NIM image API. The pinned model is `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`; NVIDIA's [model page](https://build.nvidia.com/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning/build) lists an available free prototype endpoint. Configure `VISION_PROVIDER=nvidia`, the server-only `NVIDIA_API_KEY`, and `NVIDIA_FREE_TIER_ONLY=1` after enabling free developer access. No key is bundled; missing credentials produce an honest unavailable state.

NVIDIA provides free hosted access for prototyping/development under its API trial terms. This is **not a guarantee of free production hosting or unlimited future inference**. No paid subscription, paid model fallback or automatic provider switch is configured. A persistent cap defaults to 20 cloud attempts per UTC day; NVIDIA quotas can stop requests sooner. The model does not support constrained structured output: the app requests JSON and validates it independently, rejecting incomplete/invalid output.

In **Donor → Share surplus**, review the named provider/privacy disclosure, choose a food photo, confirm permission and click **Analyze photo**. Actual image bytes are analyzed; recognizable food, countable visible units, packaging, concerns and reviewer checks are stored with the batch. Photo-only quantity estimates are labeled approximate; declared handling remains separate. Admins must acknowledge photo observations and physically inspect before approving. AI cannot certify safety, infer pathogens/allergens or measure weight from a photograph.

For an explicit local option, install [Ollama](https://ollama.com/), run `ollama pull gemma3:4b`, and set `VISION_PROVIDER=ollama`. No API key is needed for local inference. The model download is about 3.3 GB and uses the server's own hardware/electricity. No automatic fallback silently changes where photos are sent.

**Deployment files are included:** non-root Docker image, persistent Compose data volume and Gunicorn configuration. No paid hosting is provisioned. See [DEPLOYMENT.md](docs/DEPLOYMENT.md) for free-tier setup, commands, privacy, persistent storage and verification limits. See [VISION.md](docs/VISION.md) for the photo/queue contract.

## Find restaurants near your location

Open **Nearby network → Use my current location**, allow browser location access, choose a 1–10 km radius, confirm map-search permission and click **Find nearby places**. Or search your town/landmark, choose the correct result and search around it. Restaurants and cafés are shown nearest first; category buttons also show mapped shelters and community places. Location needs HTTPS or localhost; manual search works if permission is unavailable. This does not change your profile or track you in the background. See [nearby search details](docs/COMMUNITY.md).

## Try a complete rescue

1. **Donor:** Share surplus. Upload/analyze a batch photo if available, then enter meals, weight, preparation/consumption times, declared storage temperature, total ambient exposure, allergens, packaging and pickup coordinates. Preview screening, then submit. Blocked declarations are recorded but cannot enter matching.
2. **Admin:** Open a pending batch. Record a human inspection with findings; approve or reject. Approval never overrides a blocked current screening result.
3. **NGO:** Post a community need: meal count, accepted category, excluded allergens and receiving deadline. Set the organization's concurrent receiving capacity and address in Profile.
4. **NGO or admin:** Open an available batch, choose Find matching needs and reserve a compatible whole batch. Matching explains distance, demand fit and past fulfillment. Reservation is atomic and prevents duplicate claims.
5. **Admin:** In Rescues, assign a verified, available driver with vehicle details. The server checks all assigned stops for that vehicle against capacity and deadlines. Use Route planner to view ordered stops, stop order and ETAs. Optionally enable OSRM road planning and load the OpenStreetMap map.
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
- **OpenStreetMap + OSRM:** explicit public-place search fills pickup/profile coordinates; opt-in maps show stops and the last shared vehicle position. Optional road planning feeds real OSRM duration/distance matrices into OR-Tools and overlays road geometry. Offline fallback is labeled haversine × 1.3 at 25 km/h. All modes add five minutes per stop; no live traffic or optimality guarantee. Assignment/matching use the baseline estimate; request road planning and recheck before departure. See [MAPS.md](docs/MAPS.md) for service policies and deployment limits.
- Delivery state and location update through the server. Workspaces poll every 20 seconds while visible and idle. Location requires voluntary sharing and is accessible to rescue participants. No background sensor collection.
- QR codes link to high-entropy, possession-based trace pages with food metadata and handoff timestamps, excluding private contacts and precise locations. With loopback URLs, a phone cannot reach your laptop: for cross-device testing run on a trusted reachable host and set `TRUSTED_HOSTS` accordingly. QR codes are trace links, not authentication or safety certificates.
- Analytics count only accepted meals, including partial receipts. No invented environmental savings, meal estimates from images, or fabricated impact history.

## Tests

To verify an explicitly seeded running localhost demo across all four roles, run `python scripts/smoke.py --url http://127.0.0.1:5056` (use your actual local port). This creates labeled test records and verifies partial receipt, reservations, analytics, routes and public trace privacy through real HTTP. Photo inference is checked separately and requires provider credentials. Real cooked-rice/dal uploads and their limitations are documented in [the cooked-food test report](docs/COOKED_PHOTO_VALIDATION.md). To repeat on an isolated seeded demo with explicit cloud-upload consent: `python scripts/photo-smoke.py rice.jpg dal.jpg --repeat 2 --consent-cloud-upload --report photo-report.json`. Cloud limits apply; no food listing is created.

```sh
python -m pytest -q
node --check annapurna/static/app.js   # optional: needs Node.js
node --test tests/nearby-location.test.cjs tests/assistant-ui.test.cjs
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

The development server is for local use. Hosting requires a production WSGI server, HTTPS, backups of SQLite and the signing key, an appropriate reverse-proxy rate limit, logging/retention policy, and a reviewed food handling procedure. The app has signed HttpOnly/SameSite cookies, CSRF protection, PBKDF2 hashes, input checks, CSP and role/record authorization. The session-based retry limiter is only a demo measure and can be bypassed by clearing cookies; apply a central IP/account limiter before public exposure. Photo uploads, hosted Nemotron/local Ollama analysis and a Docker/Gunicorn deployment configuration are implemented. Password recovery, email delivery, a general schema migration framework and live public hosting are not configured in this MVP. New photo tables are added idempotently when the application starts.

## Reference and provenance

The actual [Zeeshan-X11/Ann-Seva repository](https://github.com/Zeeshan-X11/Ann-Seva) was inspected at commit `a3200deee7999785e17f686ef8008af08ef615ec` on December 9, 2026. It uses React/Vite, Express/TypeScript and MongoDB transactions, and implements manual donation/verification/allocation/delivery flows. Its optimizer and vision directories are reserved stubs. At inspection, GitHub returned `license: null` and the recursive tree contained no LICENSE file.

This repository contains an **original implementation informed by those workflows**. No upstream source code, styling or assets have been copied, vendored or relicensed. The third-party repository was not modified. SQLite and Flask replace the multi-service setup to make a functional local MVP reproducible without MongoDB/Docker. The useful role, review, allocation, driver handoff, NGO receipt and audit concepts are retained. See [architecture](docs/ARCHITECTURE.md), [API](docs/API.md) and [provenance](docs/PROVENANCE.md).

## Nearby organizations and food events

Open **Nearby network** to find mapped restaurants, cafés, shelter homes, food banks and community facilities by distance. Save public leads and use their published contact information. Verified organizations can opt into the member directory, send/accept in-app connection requests and post food collection events with interest tracking. Map leads remain unverified, events are member-posted, and actual food still follows human review and the rescue workflow. See [Community setup and use](docs/COMMUNITY.md) and [map provider configuration](docs/MAPS.md). No new API key or paid service is required.

## Estimate portions from a food photo

After analyzing a batch photo, **Automatic · photo only, no measurements** displays an approximate weight and people-serving range automatically. Nemotron supplies broad weight bounds, visible-size assumptions and grams of that food per person; the server computes whole servings. Unclear photos return an explanation rather than fabricated numbers. Optional count and measured-container calibration remain available. Review the range before copying it into the listing; the saved evidence remains explicitly estimated and needs human review. See [quantity estimation methods and limitations](docs/QUANTITY.md).
