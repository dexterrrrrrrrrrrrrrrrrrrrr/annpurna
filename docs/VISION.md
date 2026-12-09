# Food photo analysis

## What runs

A real Gemma 3 4B multimodal model receives the decoded food photograph through Ollama's local HTTP API, not a filename, guessed label or canned response. Pillow performs deterministic pixel checks first. The application stores the image, SHA-256, pixel metrics, model name, prompt version, inference duration, structured observations, timestamps and job state in SQLite. Model results do not mutate declared quantities, allergens, handling or the safety-screening decision.

API references used: https://docs.ollama.com/api/generate and https://docs.ollama.com/capabilities/vision. Model: https://ollama.com/library/gemma3:4b. Model weights are downloaded separately and their terms apply; they are not included in this repository.

## Endpoints

All endpoints require an active authenticated session; POSTs also require X-CSRF-Token.

- `GET /api/vision/status`: actual configured model capability/readiness check. No endpoint performs automatic model installation.
- `POST /api/photos`: verified donor only. Multipart `photo` and `consent=true`. Returns 202 with opaque photo ID and pending state. Maximum 8 MB; supported single-frame JPEG, PNG, WebP; minimum 160 pixels per side; maximum 20 MP. Bytes are decoded, orientation corrected, resized to at most 1280 pixels and re-encoded to JPEG without EXIF/GPS or appended data. File extensions/MIME assertions are not trusted.
- `GET /api/photos/<id>`: current job state, image quality metrics, structured result or actionable error. Browser polls every 2.5 seconds during analysis. No fabricated success on failure.
- `GET /api/photos/<id>/image`: private normalized JPEG, no-store. Owner/admin, verified NGOs viewing available food, and assigned rescue participants only. Never exposed on public trace pages.
- `POST /api/photos/<id>/retry`: owner only; failed and unattached images only; at most three inference attempts.
- `POST /api/foods`: optional `photo_id` must identify the donor's completed, unattached analysis. Ownership check, listing insert and single attachment are transactional. Cannot reuse evidence for a second batch. Existing no-photo listings remain supported.
- `POST /api/foods/<id>/review`: photographed batches additionally require `photo_reviewed=true` on approval, alongside physical inspection and review notes. AI does not approve or certify a batch.

## Structured observations

The inference request uses an explicit JSON schema and temperature zero. The server validates keys, enums, list lengths, bounded strings and integer counts independently. Output includes food presence, image suitability, summary, recognizable food items, countable visible units with evidence, visible packaging, visual concerns with evidence and human reviewer checks. Unknown/bulk quantity is null. Counts refer to visible units or containers, never kilograms, safe servings or total batch yield. No model confidence percentage is presented as calibrated probability.

Image text is explicitly treated as untrusted content in the model instruction. Model strings are escaped as plain text before UI rendering. The model cannot execute tools, call URLs, approve listings, alter safety policy, infer allergens or allocate donations.

## Queue and operating limits

SQLite persists pending/running/complete/failed states. A background thread claims work with BEGIN IMMEDIATE; multiple processes cannot claim the same pending row. Each inference has a 180-second HTTP timeout. Pending jobs are scanned on startup/upload/status checks. Interrupted running jobs become retryable failures after ten minutes when checked. Queue submission is limited to 30 images per donor per rolling day and two pending/running uploads per donor. Retries are bounded to three attempts per image. Retry/queue errors preserve the photo for inspection.

This is a laptop/small-instance worker, not a horizontally scaled production queue. Multiple application processes can load the model concurrently, so use a single application process for this MVP. The model service should stay on loopback or a trusted private network. Production operation additionally needs operator-defined retention/deletion, backups, resource limits, application/AI monitoring and evaluation on representative food photos. Images persist until an operator applies their retention policy; no automatic deletion is implemented. Do not upload people, private documents or identifying details. The local service has no paid API request charge but uses hardware resources and electricity.

## Evaluation limits

Automated tests mock provider responses to test workflow correctness, schema validation, privacy, retries and failure states. Those mocks are not evidence of recognition accuracy. Live inference is checked separately and recorded in VERIFICATION.md. One successful recognition test cannot establish accuracy across cuisines, lighting, packaging, spoilage, tampered images or pathogens. No food safety performance, medical claim or production readiness certification is made.
