# Real cooked-food photo validation — 10 December 2026

**The real photo-to-estimate workflow works without entered dimensions. Weight accuracy and actual people fed remain unverified: these source photos have no weighed ground truth.** This is a small integration/repeatability check, not a trained mass-regression benchmark.

## Inputs and method

Three publicly licensed real photographs were visually inspected, then each uploaded twice independently through the running Flask/Gunicorn HTTP API to NVIDIA Nemotron (`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`). The estimate request contained only `{"mode":"photo"}`. No dimensions, density, item weights or portion sizes were entered. The server uses explicit planning conventions. All six completed in approximately 10–13 seconds including polling, and returned HTTP 201 estimates. No donation listing was created from these stock photos.

| Photo | Run | Weight, kg | Whole food portions |
| --- | --- | --- | --- |
| Rice | 1 | 0.077–0.249 | 0–1 |
| Rice | 2 | 0.077–0.249 | 0–1 |
| Dal | 1 | 0.095–0.357 | 0–2 |
| Dal | 2 | 0.095–0.357 | 0–2 |
| Rice with dal | 1 | 0.184–0.760 | 0–1 |
| Rice with dal | 2 | 0.184–0.579 | 0–1 |

Displayed weights here are rounded to three decimals. Rice/dal numeric outputs repeated in this sample; the mixed-photo upper mass varied by about 24%. Recognition correctly identified rice and dal, but the model sometimes described the rice plate as a bowl and assumed a typical 250 mL vessel. This is a material scale error risk. A successful API response does not establish that its visual volume is right.

A zero lower serving bound means there may be less than one full planning portion, not that nobody can eat any of the food. The interface explains that the upper count is possible rather than guaranteed and requires review. A further browser upload of the mixed photo rendered 0.168–0.598 kg and 0–1 portions with no dimensions, further illustrating variability.

## Defects found and fixed

Earlier live attempts exposed bowl counts being treated as food-unit counts, schema rejection from irrelevant fields, and direct weight guesses inconsistent with the model's own volume explanation. One old dal response suggested 0.5–1 kg and 5–10 portions despite a 300–500 mL assumption. Intermediate component attempts also failed validation. Those failures are not included in the six successful final runs above.

The v4 model supplies separate component volume/item priors. Server arithmetic controls rice/dal densities and portion conventions, discards irrelevant overrides, adds an explicit heuristic scale allowance and prevents container counts being used as individual food counts. Rice and dal portions are combined using the limiting component, not addition. Revalidating stored output recomputes the conversion to detect numeric tampering. Legacy analyses remain supported.

The six saved results were independently recomputed from their component volumes using a separate offline calculation, without importing application conversion code. This checks arithmetic, not the accuracy of model perceptions. The smoke runner's `arithmetic_matches` field itself is only an API/normalized-output consistency check.

## Evidence and reproduction

- [Saved six live responses](evidence/cooked-food-runs.json), [independent arithmetic checks](evidence/cooked-food-arithmetic.json), [source hashes and licenses](evidence/cooked-food-sources.json).
- Full core suite: 125 tests passed; final relevant subset after prompt/claim-filter/UI changes: 52 passed. Current native-browser test passed; current v4 Docker execution was not repeated.
- On an isolated seeded local demo: `python scripts/photo-smoke.py rice.jpg dal.jpg rice-dal.jpg --repeat 2 --consent-cloud-upload --report photo-report.json`. This uploads actual images to the configured provider. It creates no listings. Inspect each run status and estimate HTTP status in the report; the script records failures rather than treating every invocation as success.
- The app's persistent daily cap defaults to 20 cloud attempts and was reached during development. No paid fallback or cap increase was used. NVIDIA's prototype service is not a promise of unlimited free production inference.

## Photo attribution

Images are linked, not bundled in the code archive. Input SHA-256 values are recorded in the source manifest.

- [A bowl of rice](https://commons.wikimedia.org/wiki/File:A_bowl_of_rice.jpg), Douglas Perkins, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
- [Daal after Tadka Pulse Soup India](https://commons.wikimedia.org/wiki/File:Daal_after_Tadka_Pulse_Soup_India.jpg), aimee rivers, [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/).
- [Daal Tadka with Steamed Rice](https://commons.wikimedia.org/wiki/File:Daal_Tadka_with_Steamed_Rice.jpg), CookNJoy, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## What is still needed

For an accuracy claim, collect representative rice/dal batches with weighed edible mass, documented serving conventions and photos across vessels, camera angles, lighting and quantities. Evaluate held-out mass error, interval coverage, retakes and serving error. The current ±30% volume allowance and density presets are engineering heuristics, not validated uncertainty intervals. Single images cannot reveal hidden depth, all food, pathogens or storage history. Human quantity verification and separate handling/safety review remain necessary.
