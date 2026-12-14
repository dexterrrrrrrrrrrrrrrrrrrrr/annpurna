# Architecture

ANNAPURNA is a single deployable Flask application. It serves a responsive HTML/CSS/JavaScript client and a same-origin JSON API, backed by SQLite. The optimizer is an imported Python module, not a network service. QR generation uses a local SVG library. Food photo analysis uses the hosted NVIDIA Nemotron API or an explicitly selected local Ollama API. Core rescue coordination works without it. No paid external API is required.

```mermaid
flowchart LR
  UI[Role-specific browser workspace] --> API[Flask API: sessions, CSRF, ownership]
  API --> DB[(SQLite: users, food, needs, deliveries, events)]
  API --> S[Declared-detail screening]
  API --> M[Eligibility filters and match ranking]
  API --> R[OR-Tools route feasibility]
  API --> Q[QR SVG and public trace pages]
  API --> P[Image validation and persistent photo queue]
  P --> V[Hosted Nemotron or explicit local Ollama inference]
  V --> DB
```

## Domain and lifecycle

`users` stores role, verification, address/coordinates, concurrent meal capacity and driver availability/vehicle details. Admin users can only be bootstrapped through the CLI or explicit demo seed. Passwords are PBKDF2-SHA256 hashes with random salts and 1,000,000 iterations.

`foods` records immutable submitted handling declarations, donor ownership, quantity, allergens, initial screening snapshot and current lifecycle state. The current screening is recomputed for reads, approval, matching, assignment, pickup and receipt, so expired declarations cannot remain eligible just because a review happened earlier.

```text
submitted -> pending human review -> available -> allocated -> assigned
              |                       |                         |
              +-> rejected            +-> cancelled             +-> picked_up
submitted -> blocked                                             |
                                                               delivered
                                                                  |
                                                               received
```

The initial server status is `pending` or `blocked`; `submitted` is descriptive rather than a stored status. An NGO or admin can cancel any active rescue with a reason, releasing its demand reservation and permanently closing the batch. A donor can cancel an unallocated pending/available/blocked batch. Editing/reopening closed batches is intentionally unsupported; corrected declarations use a new listing and review.

`demands` stores requested meals, reserved meals, accepted meals, category, excluded allergens and receiving deadline. `reserved + fulfilled <= meals` and non-negative counts are enforced at the database level. Organization capacity covers the sum of its concurrent reservations across all demands. Accepted meals reduce demand permanently; rejected portions do not.

`deliveries` stores one whole-batch allocation per food listing, receiving demand, assigned driver, state, opaque trace token, accepted quantity and last voluntary vehicle position. `events` records each handoff with actor and timestamp; `audit` records administrative and other mutations. Both are insert-only through application endpoints; they are not cryptographically tamper-evident against a database administrator.

All multi-record allocation/handoff mutations use `BEGIN IMMEDIATE`. Concurrent requests serialize before eligibility/state validation. The unique food-to-delivery key provides another duplicate-allocation guard. Cancellation and receipt atomically release reservations. Requests that fail validation roll back when their database connection closes. Profile/location changes cannot silently invalidate active destinations or vehicle capacity.

## SAFPRO demonstration screening

The deterministic `demo-v1` policy blocks future preparation, invalid/passed consumption deadlines, preparation age of at least 24 hours, uncovered packaging, reported contamination/uncertain handling, unknown storage, chilled temperature above 5°C, hot holding below 60°C and ambient exposure of at least 120 minutes. For ambient food, elapsed time since preparation provides a lower bound on exposure; the server does not accept an implausibly small declared ambient duration as a way to reset the clock.

The effective deadline is the earliest of the declared consumption deadline and policy preparation-age limit; ambient batches also use the remaining exposure budget. Routes combine this with the receiving demand deadline. Current blocking has no admin override.

Meeting these rules produces **review_required**, never a “safe” result. These demonstration cutoffs are not food-specific shelf-life advice or proof of compliance. The app cannot independently validate a temperature, continuous holding, cross-contamination, allergens or a donor's claims. Real operations require an appropriate local procedure and trained human decisions. No model certifies safety.

## Matching

Hard filters: available listing; current screening; open demand; active verified NGO; enough unreserved demand and concurrent receiving capacity; exact category or `any`; no overlap between declared allergens and exclusions; estimated travel fitting the earliest deadline. Unknown allergen declarations can be explicitly excluded by an NGO.

Ranking: `100 - min(2 * estimated_km, 35) - 20 * fulfillment_fraction + min(15 * batch_meals / remaining_demand, 15)`. Higher is better; ties use distance and stable demand ID. This heuristic favors proximity, demand fit and needs that have received less food. It does not claim city-wide fairness, nutritional optimization or learned intelligence. Whole-batch matching avoids distributed ownership in the MVP.

## Routing

An administrator chooses a vehicle for a rescue. Before assignment, OR-Tools checks a route containing all its assigned and picked-up jobs, including the new batch. Pickup nodes add meal load, delivery nodes remove it; picked-up batches contribute initial onboard load. Pickup precedes drop-off, cumulative load stays within the vehicle's meal capacity, and stop arrival must fit effective consumption/receiving deadlines. Actual pickup actions separately verify current onboard load, even if the driver deviates from the suggested order.

The solver uses a one-second guided local search. A zero-cost dummy end models an open route. A labeled greedy fallback is used only if OR-Tools cannot import. Either planner may report no route found; this is not a proof that no feasible solution exists. There is no automatic fleet-wide assignment, route commitment/reservation, live traffic, refrigeration-capability model, departure schedule, driver shifts or road network. Estimates assume haversine distance × 1.3, 25 km/h and 5 minutes per stop. ETAs are arrival estimates; the displayed final duration excludes unloading after the final arrival.

## Security and privacy boundaries

Signed HttpOnly/SameSite sessions, CSRF on all mutations, no cross-origin API access, strict role/record checks, server validation, CSP, host allowlist, escaped user content, and no external scripts/assets. Non-admin workspaces receive only their allowed food and delivery records. Admin account lists exclude password hashes. Locations are visible only to rescue participants and the admin. Public trace URLs use 192-bit random tokens and omit precise positions, contact details, actor names and private notes. Anyone possessing a token can read its limited record; link rotation/revocation is not implemented.

SQLite plus the Flask development server suits a small local demonstration. Public operation requires HTTPS/production serving, durable backups, a central rate limiter, access/recovery procedures, retention controls, operational food policies and further security review. Local signing keys and runtime records must never be committed. Demo authentication credentials are documented and must not be seeded into a public production instance.

## Photo evidence and vision

`food_photos` stores normalized private image bytes, ownership, an optional unique batch attachment, image hash, quality metrics, queue state and structured model results. Photo-backed approvals require separate acknowledgement of the image/model findings as well as physical inspection. See [VISION.md](VISION.md) for the inference contract, security boundaries, worker recovery and evaluation limits.

## Operational assistant

assistant.py provides role-scoped live retrieval and deterministic fact/next-step answers. Optional NVIDIA intent interpretation receives only a consented question, returns an allowlisted intent/explicit ID and cannot mutate business records. assistant_requests persists timestamp-only request quotas; local lookup continues when cloud interpretation is unavailable. static/assistant.js adds source-linked conversation and a deadline/responsibility inbox. See ASSISTANT.md for verification and current limits.
