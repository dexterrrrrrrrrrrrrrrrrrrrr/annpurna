# Photo analysis, digital twin, telemetry, area pool and hubs

## Where to find the features

- **Donor / Admin → Handling simulator:** an interactive Three.js thali with rice, dal, vegetables, rotis, cover, probe, sensor OLED and LED. Drag to rotate. Scrub 0–12 hours, play at 1×/60×/300×, change room temperature, humidity, cover and dish scenario, and schedule a reheat. Steam, illustrative odor particles and simulation-only surface/mould cues respond to the scenario. Temperature/VOC chart and remaining scenario minutes are educational; they never authorize serving or update operational records. Reheating never resets the scenario exposure clock.
- **Donor → Food batches:** consent-based NVIDIA photo suggestions, declared diet, allergens, mandatory preparation time, known handling and packaging. The live preview uses the same screening rules as submission. Blocked listings are rejected by the server. Photos cannot establish safety, exact mass, all ingredients or allergens; portions may be unavailable when scale/depth is ambiguous. Suggestions never automatically create or approve listings.
- **Admin → Telemetry:** register a batch-bound device, copy its one-time secret, and send genuine measured JSON. Donors can read their own devices/readings. The scene source selector separates reported readings from simulation presets. Presets do not write telemetry or change batches. The scene does not pretend measured gases establish mould or food appearance. An authenticated API supports rotation and revocation.
- **Donor / Admin / Receiver → Area pool:** choose a location or use GPS, radius and handling-window filter. Now/+1/+2/+3/+4h totals project the current declared deadline. Unallocated meals and reserved meals held at hubs are counted separately. Receiver results are aggregates; they do not expose unrelated batch records. This is an area inventory view, not a guarantee of future shelf life or automatic physical consolidation.
- **Admin → Hubs:** register actual hub location, capacity, hot/chilled facilities and open status. Choose a path for an allocated shipment. Compatible long-window jobs get a hub check stop and 12-minute buffer in the OR-Tools route. If less than 85 minutes remain, or hub travel/checks violate the deadline, use Direct Express; if direct is infeasible, reject it. Dietary requirements, allergens, storage, capacity and open receiving rules cannot be overridden.
- **Driver → Hubs:** after donor pickup, scan/paste the hub arrival QR/code and record actual measured temperature, inspection notes and photo. The job is held at the hub and removed from the vehicle's onboard load. Admin must record a physical inspection; a 12-minute buffer must elapse before clearance. Concern, damaged seal, wrong holding temperature or failed onward deadline blocks the entire batch. Clearance creates a NEW pickup code and replans the second leg from the hub. The original donor code cannot pick up the second leg. The driver then completes the receiver drop-off QR and receiver receipt.
- **Inbox:** critical alerts can be acknowledged. Visual banners are enabled automatically; sound requires a user click in Telemetry and runs only while the app is open. The receiver delivery assistant explains the held-at-hub status in English, Hindi and Kannada without inventing a driver location.

## Device API

1. Admin `POST /api/devices` with `{ "name": "Kitchen probe", "batch_id": 123 }`, authenticated session and X-CSRF. Copy `device_token` once; only its SHA-256 hash is stored.
2. A device sends `POST /api/telemetry` using `Authorization: Bearer DEVICE_SECRET`, JSON content type:

```json
{"deviceId":1,"batchId":123,"tempC":65,"humidity":60,"gasIndex":10,"timestamp":1797480000}
```

Use the actual current Unix-seconds timestamp, actual device ID/batch binding and measured values; the values above illustrate the schema only. Temperature bounds are -10..130 °C, humidity/gas index 0..100. A packet must be at most five minutes old and no more than 30 seconds ahead. At most one sample per second is accepted. Identical timestamp/value retries are idempotent; conflicting or out-of-order packets fail. Secrets must never appear in query strings, logs, CSV or source control.

Dispatch is blocked until the first fresh reading. Provisioning has a 60-second grace before the watchdog permanently blocks missing first readings. Continued monitoring needs samples at least every five minutes. History gaps and stale data block dispatch. Last 2,000 measurements per batch are retained; API returns the latest 120. Admin can rotate `POST /api/devices/{id}/rotate` or revoke `POST /api/devices/{id}/disable`; revocation blocks the associated batch instead of silently disabling required monitoring.

Cumulative exposure starts with declared prior ambient minutes and integrates elapsed intervals when the preceding reported temperature is between 5 and 60 °C. Reheating does not erase exposure. First measurements do not reconstruct past handling, and sparse samples do not prove continuous temperatures. Reported gas >=38 escalates urgent review; >=65 or exposure >=240 minutes blocks. These requested gas thresholds are a conservative application policy, **not a calibrated or validated spoilage detector**. Existing stricter ambient screening still applies. Device readings can escalate risk, never clear a failed physical check or previous critical block.

## Photo API configuration

`POST /api/food-photo` accepts a JPEG/PNG/WebP under 2 MB and 12 megapixels with explicit consent. Images are resized and reencoded to strip metadata. Analysis photos are not persisted. `GET /api/photo-status` reports only whether the provider is configured, never its key.

Live analysis requires a **fresh NVIDIA_API_KEY** in Render. Never reuse an exposed key. Model: `nvidia/nemotron-nano-12b-v2-vl`, endpoint `https://integrate.api.nvidia.com/v1/chat/completions`. Official model reference: https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-nano-12b-v2-vl . No paid alternate provider/fallback is configured; quotas and availability depend on the NVIDIA account. Missing key, denied credentials and exhausted quota produce explicit errors. An unlimited free quota is not promised. Live inference cannot be verified without a usable fresh key.

## Persistence and operational limits

New additive tables: sensor_devices, sensor_readings, hubs, hub_transfers and demand_preferences. Existing records remain intact. SQLAlchemy's existing startup bootstrap creates missing tables in the app role's private `annpurna` search path; no public Data API grants are added. API authorization scopes participants, device binding and admin-only secrets. Photos of actual handovers remain in private database evidence storage. Hub inspection, both pickup events, arrival, drop-off, cancellation and receipt use the existing tamper-evident custody chain.

The watchdog reevaluates eligible batches every 1.5 seconds while the service is awake, cancelling active jobs, restoring unmet demand and raising critical alerts. Allocation, routing, physical inspection, handoff and receipt repeat their own handling checks. The free Render service can sleep; it is **not an always-on safety monitor**. Calibration, real hardware, real kitchen validation, physical mobile camera permissions and a staffed hub are outside the software tests. Map routing has no live traffic. The Three.js library (0.160.1, MIT) is hosted with the application, without CDN or recurring service charges.

## Verification

`python -m pytest -q` covers model/history, roles, device authentication/replay/gaps, non-resetting exposure, critical cancellation, area scope, hub capacity/storage, Direct Express, hub inspection holds, fresh second-leg QR, custody chain, actual receipt, dietary restrictions and intake screening. `node --test tests/*.test.cjs` covers phone CSV parsing, location/weather, voice, delivery assistant and offline privacy. Browser checks cover the actual WebGL canvas, simulated source separation, area/hub screens and narrow layouts. Synthetic test packets and photos are fixtures, not physical-device validation.
