# Free ANN​APURNA hosting

The Python web service runs on Render Free; PostgreSQL runs in the dedicated Supabase annpurna project. Application tables live in a private annpurna schema with a dedicated login, not the Supabase public Data API. Do not publish DATABASE_URL or commit .env.

New normalized JPEG handoff evidence is stored in the same database transaction as its custody event. Authenticated evidence retrieval still checks shipment visibility. Existing local evidence remains readable locally; it is not automatically migrated. Total new evidence is capped at 64 MiB to leave space under the free database quota; administrators must monitor usage and retain backups. CSV files are regenerable snapshots, not the source of truth.

Render start: python run.py. Build: pip install --no-cache-dir -r requirements.txt. Runtime Python 3.12. Bind HOST=0.0.0.0; Render supplies PORT. Set COOKIE_SECURE=1 and ALLOWED_HOSTS to the exact service hostname. HTTP health check: /health (includes a database query). Use one process for the in-process scheduler.

Free services can sleep; closing-time alerts do not run while Render is asleep. Supabase Free can pause after inactivity. Neither provider's free tier supplies an uptime guarantee. No paid resource or automatic paid fallback is intended. Public maps are optional and require per-action consent.

No synthetic accounts or shared demo passwords should be seeded into the public application. Create the administrator privately and register normal donor/receiver/driver accounts through the UI.
