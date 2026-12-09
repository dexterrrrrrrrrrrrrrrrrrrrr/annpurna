# Verification

Verified December 9, 2026 on macOS arm64, Python 3.9.6, Flask 3.1.2, OR-Tools 9.10.4067 and Node 22.23.5.

## Automated checks

`python -m pytest -q` exercises isolated SQLite instances using real HTTP handlers through Flask's test client and the actual OR-Tools solver. Test coverage includes:

- Full donor submission, admin review, match, reservation, assignment, driver pickup/delivery, NGO partial receipt and analytics.
- QR SVG generation, unauthenticated QR access rejection and public trace output excluding addresses/contacts.
- CSRF, role boundaries, ownership, no administrator escalation through registration and NGO verification gating.
- Future/old preparation, unsuitable hot/chilled temperatures, unknown handling, packaging/contamination, declared and elapsed ambient exposure, and expiry at pickup/receipt.
- Duplicate allocation and concurrent claims using separate clients/threads; reservation release and no batch reopening after cancellation.
- NGO capacity, category, allergen, remaining-demand and travel-deadline constraints.
- Actual pickup load enforcement, impossible routes, pickup precedence, deadline bounds, jobs already on board, and explicitly forced fallback routing.
- Invalid quantities, coordinates, dates, booleans/allergens, non-finite numbers, seed idempotence and password-hash privacy.

`node --check annapurna/static/app.js` verifies client syntax.

## Observed browser checks

Used the running app at http://127.0.0.1:5055 in the in-app browser, with desktop (1440 × 1000) and mobile (390 × 844) breakpoints:

1. Signed into Admin with ordinary demo authentication.
2. Opened a real available batch; viewed current declarations, review notes and screening reasons.
3. Displayed two ranked NGO matches with distance/need/fulfillment explanations.
4. Reserved 60 meals for Asha Community Kitchen and assigned Arjun's 120-meal van.
5. Generated an OR-Tools route with pickup/drop-off order, distance/ETA and a labeled journey schematic.
6. Signed into Driver, confirmed inspected pickup and delivery.
7. Signed into NGO, accepted 58 meals and recorded rejection of two damaged portions. Impact showed exactly 58 confirmed meals and the correct daily total.
8. Opened and submitted an NGO need on mobile; exercised mobile navigation.
9. Signed into Donor, entered a new dal/rice batch, previewed declarations and submitted it for review.
10. Inspected browser warning/error logs: none reported during these checks.

The browser session used explicitly seeded local demonstration data and produced persistent demo records. These records, session keys and databases are excluded from Git and the source archive. Automated tests independently initialize all their own data.

## Boundaries

No real food was handled. No external routing, GPS accuracy, food microbiology, jurisdiction-specific compliance, large-fleet scale or production security certification was tested. Routes remain estimates and screening remains a demonstration policy. Browser checks were observed interactions; they are documented here, not an added Playwright automation dependency.
