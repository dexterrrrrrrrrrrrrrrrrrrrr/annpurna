# API

All endpoints except session, login, register, health and possession-based HTML trace pages require a logged-in session. All mutations, including login/register/logout, require `X-CSRF-Token` from `GET /api/session`. Authentication rotates the token; use the replacement returned by the response. Bodies are JSON except multipart photo uploads. Errors return `{ "error": "message" }` with an appropriate HTTP status. IDs and quantities are validated on the server. See [photo/vision API](VISION.md) for upload, polling, image access and retry endpoints. Food creation optionally accepts a completed `photo_id`; photo-backed approvals require `photo_reviewed: true`.

| Method and path | Access | Behavior |
| --- | --- | --- |
| GET `/api/session` | Public | User (or null), CSRF token |
| POST `/api/login` | Public + CSRF | Email/password login |
| POST `/api/register` | Public + CSRF | Name, email, password, donor/ngo/driver role, address, lat, lng |
| POST `/api/logout` | CSRF | End session |
| GET `/api/state` | All roles | Scoped foods, demands, deliveries/events, analytics; admin users/audit |
| PUT `/api/profile` | All roles | Name, address, lat, lng, capacity, available boolean, vehicle description |
| POST `/api/screen` | Donor/admin | Validate and preview current screening without saving |
| POST `/api/foods` | Verified donor | Create food declarations; pending or blocked |
| POST `/api/foods/:id/review` | Admin | `action`: approve/reject, `note`; approval needs `inspected: true` |
| POST `/api/foods/:id/cancel` | Owning donor | Cancel before allocation |
| GET `/api/foods/:id/matches` | Verified NGO/admin | Explainable eligible matches; NGO sees only its demands |
| POST `/api/demands` | Verified NGO | Title, meals, category/any, exclude_allergens, deadline |
| POST `/api/demands/:id/close` | Owning NGO | Close unreserved need |
| POST `/api/allocate` | Verified NGO/admin | food_id, demand_id; atomic whole-batch reservation |
| POST `/api/deliveries/:id/assign` | Admin | driver_id; validates complete route feasibility |
| POST `/api/deliveries/:id/action` | Participant/role | pickup/deliver/receive/cancel; state and ownership checked |
| POST `/api/deliveries/:id/location` | Assigned verified driver | lat, lng; updates all active batches in the same vehicle |
| GET `/api/routes/:driver_id` | Driver himself/admin | Current vehicle route, planner, feasibility, estimates |
| POST `/api/users/:id/verify` | Admin | verified boolean, note; active rescues prevent withdrawal |
| GET `/api/deliveries/:id/qr.svg` | Rescue participant/admin | QR SVG for opaque trace URL |
| GET `/trace/:token` | Token possession | Limited HTML batch and event record |
| GET `/api/health` | Public | Database availability |

Food creation/preview fields: `title`, `category` (vegetarian/vegan/non_vegetarian/packaged), integer `meals`, numeric `weight` in kg, `allergens` array, timezone-aware `prepared_at`, `consume_by`, `storage` (hot/chilled/ambient/unknown), numeric `temperature`, integer `ambient_minutes`, boolean `packaged`, boolean `contaminated`, `address`, numeric `lat`/`lng`, optional `notes`. The client converts local date inputs to UTC ISO timestamps. API timestamps must carry a timezone.

Allergens: milk, egg, fish, shellfish, nuts, peanuts, wheat, soy, sesame, unknown. Lists represent declared information rather than independent verification.

Pickup/deliver: `action`, `inspected: true`, optional `note`. Receive: `action: receive`, `received_meals` from zero to the batch meal count, required findings `note`, and `inspected: true` for positive acceptance. Blocked batches can only receive zero accepted meals. Cancel: `action: cancel`, required issue `note`.

Dates and audit timestamps use UTC. UI display uses the browser's local timezone. Daily analytics currently group by UTC calendar day. Active views poll `/api/state` every 20 seconds, pausing during dialogs, profile/route editing and hidden tabs.

## OpenStreetMap services

`POST /api/maps/search` requires a logged-in role, CSRF, `query` (3–180 characters) and `consent: true`. Returns `places: [{label,lat,lng}]` plus attribution; no autocomplete. `GET /api/routes/<driver_id>?roads=1` opts into OSRM matrix/geometry requests; drivers can request only their own route. Road plans add `road_routed`, `geometry`, `road_warning`, `start` and explicit assumptions to the existing route response. Empty/infeasible routes need not contain geometry. Provider failures use an explicitly labeled estimated route when possible. See MAPS.md for privacy, rate limits and caching.

## Read-only assistant

GET /api/assistant/brief and POST /api/assistant/ask require an authenticated account; POST also needs CSRF. Every rescue ID is participant-authorized. The question endpoint accepts a maximum of 500 characters and optional rescue_id, cloud and cloud_consent. Answers expose fixed-schema records/sources, timestamp and engine; there is no model SQL or workflow action. See [ASSISTANT.md](ASSISTANT.md) for limits, payloads and privacy.
