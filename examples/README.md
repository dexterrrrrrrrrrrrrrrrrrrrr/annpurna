# Presentation kitchen history

`kitchen-history.csv` has 90 generated daily records with valid import columns. These are illustrative presentation inputs, not actual restaurant observations, donations or evidence of forecast accuracy. The application does not import this file automatically. Import it only into a presentation account/isolated instance; a repeated date replaces that account's previous daily record.

For a presentation: sign in to a donor account, open Forecast, import this CSV, set planned production and expected footfall, and run a forecast. Inspect its actual final-test error, then change expected footfall and run again. Open Analysis to see the imported daily history. For a separate day, open Kitchen assistant and type a past date plus meal counts; supply missing fields, review and Save record & CSV. Download kitchen CSV to inspect the new row.

Example conversation (replace the date with a completed day outside your imported range to avoid replacement):
- `2026-09-01 prepared 250, consumed 210, footfall 220, no rain, normal day, holiday no`
- `consumed 205` corrects the draft before saving.

To regenerate dates: `python scripts/create_presentation_csv.py --end-date YYYY-MM-DD`. Use actual kitchen records for a field pilot. A single chat entry contributes one day, not an instantly trained reliable forecasting model; at least 14 prior days are required, 42 for boosting.
