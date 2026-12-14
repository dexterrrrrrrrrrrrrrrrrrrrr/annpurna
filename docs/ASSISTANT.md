# Ask ANNAPURNA: read-only rescue assistant

Open **Ask ANNAPURNA** in any signed-in role. Select a rescue or name its number, then ask about its status/pickup, receiving NGO/address, assigned driver/vehicle/last shared position or next responsibility. Suggested questions and **Ask about this rescue** in each rescue detail provide direct entry points. Answers show their read timestamp, interpretation engine and buttons to open the authorized source record.

## What is implemented

- Fresh role/participant-scoped database queries on every request. Admins see their operational scope; donor/NGO/driver accounts see only rescues they participate in. Explicit question/context IDs are authorized before cloud interpretation. More than one possible rescue requires selection; the assistant never chooses an arbitrary NGO or driver.
- Grounded answer templates: actual handoff timestamps, status, accepted meals, NGO address and assigned vehicle. Model prose is never used as an operational fact.
- Timestamped last shared driver position with a stale warning at ten minutes. An unshared location is unavailable; this is not continuous GPS or a promised ETA.
- Next steps derived from actual rescue stage. Current blocked screening overrides normal progress guidance. The sidebar shows active responsibilities, pending-review counts and deadline/screening attention within the latest 100 authorized rescues. This is an on-page operations inbox, not push notifications or an automated escalation service.
- Session-memory conversation (last six question/answer pairs), explicit clear, account/logout reset, escaped text and source buttons. Polling does not overwrite questions being typed. Conversation bodies are not persisted on the server.

## NVIDIA versus local lookup

The default local English keyword interpretation requires no API, model or cloud quota. It handles the suggested operational question types, not unrestricted general conversation.

When a server-only NVIDIA_API_KEY and NVIDIA_FREE_TIER_ONLY=1 are configured, users may explicitly opt in to NVIDIA interpreting a question. The real pinned Nemotron API receives only the question and an allowlisted intent schema, not database rescue records, images, driver positions or credentials in message content. Users should avoid personal information in their question; any details they type into an opted-in question are transmitted to NVIDIA.

NVIDIA returns an intent and an explicitly named rescue ID. The server validates the tiny JSON response, rejects invented IDs and executes fixed authorized queries. There is no arbitrary SQL, model tool execution or model-generated action. Record facts and responsibility text are supplied by trusted server code. The same configured NVIDIA free prototype integration is used; no new paid fallback or subscription is enabled. Provider/account limits and future terms still apply.

ASSISTANT_DAILY_LIMIT defaults to 20 cloud attempts per UTC day, separate from the image-analysis cap. Attempts include provider failures. An additional persistent per-user cap of 20 requests per ten minutes survives session resets. SQLite reserves quota before the request. A missing key, exhausted assistant cloud budget, timeout, refusal, malformed/incomplete output or authentication error yields an explicitly labeled local lookup fallback. No automatic provider switching occurs. Remote response bodies and keys are never shown in fallback messages.

## API

- GET /api/assistant/brief: authentication required; current scoped rescues, alerts, pending review count, read timestamp, configuration flag and cap. At most 100 rescues, with truncation disclosed.
- POST /api/assistant/ask: authentication and CSRF required. JSON: question (1-500 chars), optional positive integer rescue_id; optional cloud=true AND cloud_consent=true. Returns answer, intent, engine, warning, as_of, records, sources and read_only=true. No business mutation endpoint is exposed through chat.
- assistant_requests stores only user ID, timestamp and cloud-attempt flag for limits; records older than two days are pruned when reserving a new request. No question, provider answer or conversation transcript is stored there. Browser memory disappears on reload/sign-out; provider processing follows provider policy.

## Verification on 14 December 2026

Full Python suite: **141 passed in 33.84 seconds**, including 16 assistant cases for role access, actual state changes, positions, stages, blocked overrides, ambiguity, cloud schema/payload, consent, errors, budget and session-independent throttling. JavaScript: **14 passed**, including six assistant UI tests and eight existing location tests. All four application JavaScript files pass syntax checks.

Real localhost scripts/smoke.py passed the complete rescue flow using OR-Tools, partial accepted receipt and reservation release. scripts/assistant-smoke.py then queried that actual rescue via HTTP for pickup, NGO, driver and responsibilities; it confirmed source records and denied another driver. The cloud adapter is contract-tested with mocked responses; no live chatbot inference was performed because a server key was not present in the restored checkout. Do not confuse earlier live image inference with this new chat-inference check.

The browser-control helper failed to launch in the current environment. Therefore actual visual/browser interaction is **not verified in this change**; pure rendering/interaction functions are tested in Node. Verify desktop/mobile appearance, keyboard navigation, source-button opening and cloud opt-in on a working browser before public deployment.

Reproduce:

    python -m pytest -q
    node --test tests/assistant-ui.test.cjs tests/nearby-location.test.cjs
    python scripts/smoke.py --url http://127.0.0.1:5056
    python scripts/assistant-smoke.py --url http://127.0.0.1:5056

HTTP scripts require an isolated explicitly seeded localhost demo; the first creates labeled demo records. The assistant script is read-only and does not call NVIDIA. Use your actual local port.

## Product boundaries

This change improves useful coordination and auditability. It does not establish a 9/10 production rating, food safety, calibrated photo quantities, a public deployment, push alerts, recurring pickups, automatic replacement drivers or completed real-world pilot evidence. Existing explicit workflow actions remain mandatory. Review the production hardening and evaluation work in DEPLOYMENT.md and QUANTITY.md before operating with real donations.
