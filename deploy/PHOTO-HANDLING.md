# Photo and handling update

Donor: Food batches now includes consent-based photo analysis. Suggestions cover visible dishes, uncertain diet classification, portion ranges or an explicit inability to estimate, and visible observations. Donors must confirm actual meals and allergens themselves. The photo request does not create a listing or approve food. Only JPEG/PNG/WebP under 2 MB and 12 megapixels are accepted; the image is resized and reencoded to remove metadata before transmission. No image is persisted by this analysis endpoint.

Live analysis requires a fresh NVIDIA_API_KEY in Render. Never reuse an exposed key. Model: nvidia/nemotron-nano-12b-v2-vl. No alternate paid provider is used. NVIDIA quota and pricing must be checked separately; this integration does not guarantee unlimited free inference. Missing credentials, quota and provider failures are explicit errors, never fabricated suggestions.

Donor/Admin: Handling simulator shows 12-hour temperature and illustrative VOC curves, humidity/cover/category controls, a timeline and optional reheating. This is an educational scenario. Constants and category multipliers are unvalidated; outputs never authorize serving or change operational batch status.

Admin: Physical inspection records measured probe temperature, appearance/aroma, seal and notes. Failed inspection blocks the batch, cancels its active shipments and writes custody events. Existing conservative handling checks apply independently. Both pickup and drop-off reject currently blocked batches. The existing background worker checks active shipments every minute, records automatic handling-block cancellations and alerts participants/admins. Inbox supports acknowledgement.

## Outstanding from the broader proposal

- Full WebGL thali/probe scene, animated material degradation, playback speeds and audio alarms.
- Authenticated real-device ingestion, calibration, event history and measured cumulative exposure integration.
- Persistent food listing photos and admin photo result history.
- Structured diet/allergen capacity matching beyond existing category/allergen constraints.
- Actual hub entities, hub inspection workflow, area pooling forecasts and multi-leg/direct-express routing.
- A validated operational danger-clock/VOC model. Illustrative simulator thresholds are deliberately not used as operational evidence.

The deployed free service can sleep; the background worker is not an always-running safety monitor. Operational checks are repeated at allocation/handoff/receipt boundaries. A failed batch cannot be overridden by this UI.
