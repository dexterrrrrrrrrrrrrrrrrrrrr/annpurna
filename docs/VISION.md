# Food photo analysis

## What runs

The deployable default is NVIDIA's hosted NIM chat completions API (`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`), with inline normalized JPEG bytes, prompt-requested JSON and independent server validation. Explicit local mode uses the separately installed Ollama/Gemma model. There is no synthetic result or automatic provider/model fallback. Model results never mutate declared quantities, allergens, handling or safety decisions.

Cloud setup, key handling, free-tier limits and deployment commands: [DEPLOYMENT.md](DEPLOYMENT.md). Current hosted API reference: https://build.nvidia.com/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning/apireference. Local API: https://docs.ollama.com/api/generate.

Pillow runs pixel-quality checks and removes EXIF/GPS before inference. SQLite records normalized images, ownership, hash, quality, provider/model consent, prompt version, result and timestamps. Existing photos migrate with their original Ollama provider, so upgrading/configuring Nemotron never sends previously local images to the cloud. The inference request uses the provider/model stored on the job, including retries.

## Endpoints

All endpoints require an active authenticated session; POSTs also require X-CSRF-Token.

- `GET /api/vision/status`: provider configuration and privacy disclosure; local mode checks model capability. Cloud mode explicitly reports `live_verified=false`: configuration is not a successful hosted inference. No endpoint performs automatic model installation.
- `POST /api/photos`: verified donor only. Multipart `photo`, `consent=true` and `provider` matching the named current service. A stale provider is rejected with 409 and missing free-tier cloud configuration returns 503 before storage. Returns 202 with opaque photo ID and pending state. Maximum 8 MB; supported single-frame JPEG, PNG, WebP; minimum 160 pixels per side; maximum 20 MP. Bytes are decoded, orientation corrected, resized to at most 1280 pixels and re-encoded to JPEG without EXIF/GPS or appended data. File extensions/MIME assertions are not trusted.
- `GET /api/photos/<id>`: current job state, image quality metrics, structured result or actionable error. Browser polls every 2.5 seconds during analysis. No fabricated success on failure.
- `GET /api/photos/<id>/image`: private normalized JPEG, no-store. Owner/admin, verified NGOs viewing available food, and assigned rescue participants only. Never exposed on public trace pages.
- `POST /api/photos/<id>/retry`: owner only; failed and unattached images only; at most three inference attempts.
- `POST /api/foods`: optional `photo_id` must identify the donor's completed, unattached analysis. Ownership check, listing insert and single attachment are transactional. Cannot reuse evidence for a second batch. Existing no-photo listings remain supported.
- `POST /api/foods/<id>/review`: photographed batches additionally require `photo_reviewed=true` on approval, alongside physical inspection and review notes. AI does not approve or certify a batch.

## Structured observations

The hosted inference request includes the JSON schema in its instructions with temperature 0.2, no internal reasoning budget and a 2,048 output-token limit; constrained structured output is unsupported by Nemotron Omni. Local Ollama uses its JSON-schema format and temperature zero. The server validates keys, enums, list lengths, bounded strings and integer counts independently. A live Nemotron response repeated the same JSON object twice; the parser accepts at most three identical validated objects and rejects conflicting answers or surrounding prose. Output includes food presence, image suitability, summary, recognizable food items, countable visible units with evidence, visible packaging, visual concerns with evidence and human reviewer checks. Unknown/bulk quantity is null. Counts refer to visible units or containers, never kilograms, safe servings or total batch yield. No model confidence percentage is presented as calibrated probability.

Image text is explicitly treated as untrusted content in the model instruction. Model strings are escaped as plain text before UI rendering. The model cannot execute tools, call URLs, approve listings, alter safety policy, infer allergens or allocate donations.

## Queue and operating limits

SQLite persists pending/running/complete/failed states. A background thread claims work with BEGIN IMMEDIATE; multiple processes cannot claim the same pending row. Inference uses a 180-second deadline checked between response chunks/polls, 15-second provider poll holds and at most 45-second socket operations. A blocked socket/DNS operation can extend elapsed wall time beyond the deadline; it is not a hard execution cancellation. NVIDIA HTTP 202 responses are polled using their validated UUID request ID at the same fixed NVIDIA host; polling does not submit another inference. Pending jobs are scanned on startup/upload/status checks. Interrupted running jobs become retryable failures after ten minutes when checked. Queue submission is limited to 30 images per donor per rolling day and two pending/running uploads per donor. Retries are bounded to three attempts per image. Retry/queue errors preserve the photo for inspection.

This is a laptop/small-instance worker, not a horizontally scaled production queue. Multiple application processes can load the model concurrently, so use a single application process for this MVP. For local mode, the model service should stay on loopback or a trusted private network. Cloud mode uses a fixed HTTPS NVIDIA endpoint, sends the key in a header, blocks redirects and never enables tools or paid fallbacks. An application-wide cloud attempt cap includes failed/retried calls. Authentication/quota/unavailable/incomplete responses fail explicitly without raw provider bodies or keys in the UI. Production operation additionally needs operator-defined retention/deletion, backups, resource limits, application/AI monitoring and evaluation on representative food photos. Images persist until an operator applies their retention policy; no automatic deletion is implemented. Do not upload people, private documents or identifying details. The local service has no paid API request charge but uses hardware resources and electricity.

## Evaluation limits

Automated tests mock provider responses to test workflow correctness, schema validation, privacy, retries and failure states. Those mocks are not evidence of recognition accuracy. Live inference is checked separately and recorded in VERIFICATION.md. One successful recognition test cannot establish accuracy across cuisines, lighting, packaging, spoilage, tampered images or pathogens. No food safety performance, medical claim or production readiness certification is made.

HTTP transport reads proxy settings from HTTP(S)_PROXY/NO_PROXY environment variables. It deliberately avoids macOS native proxy discovery, which can abort a Gunicorn child when called from the background inference thread. Configure a proxy explicitly if the network requires one; TLS verification and redirect protection remain enabled.

## Calibrated quantity planning

Prompt `food-evidence-v2` also requests a validated quantity hint: countable/bulk/uncertain, evidence, and nullable fill-fraction bounds. Only a single straight-sided bulk container with a visible rim and depth should receive a broad fill suggestion; top-down, covered or ambiguous views use null. Legacy v1 observations remain readable. The app does not request kilograms or servings from an unscaled picture. A separate authenticated calibration endpoint combines visible count or container geometry with explicit user assumptions and stores a planning range. Donor acknowledgement is required before attaching an estimate to the exact photo/listing. See [QUANTITY.md](QUANTITY.md) for arithmetic, uncertainty and limitations.


## Component photo quantities (v4)

`food-evidence-v4` requests separate visual volume/item priors. `photo_quantity.py` derives weight and serving bounds, applies server rice/dal planning conventions and limits mixed-food servings by the least available component. Automatic estimates remain low-certainty, unmeasured priors. Unavailable results contain no numeric quantities. Legacy analyses remain supported. See [QUANTITY.md](QUANTITY.md) and [real-photo evidence](COOKED_PHOTO_VALIDATION.md).
