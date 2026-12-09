# OpenStreetMap locations and road planning

This app uses OpenStreetMap data with locally vendored Leaflet 1.9.4 (BSD-2-Clause), Nominatim place lookup and OSRM road routing. No paid map API or key is required. OpenStreetMap is the data source; OSRM is a separate open-source routing engine. Public services have no availability guarantee and are not unlimited free infrastructure.

## User flow

- **Profile / Share surplus:** enter a public place or landmark, confirm permission and click Search places. Select a result to fill address/latitude/longitude, then check the actual entrance before saving. Queries never run on typing or periodically. Manual coordinates remain supported.
- **Route planner:** optionally check “Use OSRM road planning” and click Plan route. Stop coordinates are sent to the configured OSRM server. Its duration/distance matrix supplies the OR-Tools objective and deadline constraints; the optimized stop order is then requested as road geometry. Road geometry failure does not turn straight connections into roads: dashed lines remain explicitly estimates.
- **Load OpenStreetMap:** tiles load only on request, with visible attribution. Routes show numbered popups and stops; rescue details show pickup, destination and the last voluntarily shared driver coordinate with timestamp. This is not continuous GPS tracking.
- Assignment and NGO matching continue to use the conservative baseline estimate (haversine × 1.3, 25 km/h). Road planning is a separate feasibility check before departure; it can identify a route that the baseline could not. Five-minute service time is added at each stop after the vehicle start. No live traffic is included.

## Public-service rules — read before deployment

The [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) permits moderate, user-triggered requests with identifying User-Agent, caching and an application-wide maximum of one request per second. Autocomplete, bulk scraping and sending personal/confidential information are prohibited. Some uses, including services primarily providing vehicle tracking or generic geocoding, require a separately hosted provider. ANNAPURNA uses this only for occasional food-rescue public-place selection; if deployment scope or volume changes, switch to a self-hosted Nominatim instance rather than treating the public endpoint as an unrestricted production dependency.

The [FOSSGIS OSRM policy](https://routing.openstreetmap.de/about.html) also requires at most one request per second, correct attribution/User-Agent, no scraping/heavy use. Routing requests disclose coordinates to that provider. The [OSM tile policy](https://operations.osmfoundation.org/policies/tiles/) requires visible attribution, normal browser caching, a valid Referer, no bulk/offline tile downloads and no cache bypass. Leaflet requests standard HTTPS tiles directly, honors normal browser caching and displays copyright/Fix the map links. The app uses strict-origin-when-cross-origin Referrer-Policy so map requests carry the site origin without private page paths.

`map_cache` stores search responses seven days and road responses five minutes. `map_throttle` reserves requests using a SQLite write transaction, shared by all application threads/processes using that database; too-fast requests fail visibly instead of sleeping or bypassing limits. Cached requests do not consume network quota. The one-replica SQLite deployment is required; multiple deployments sharing public-service quotas would need centralized throttling. Routing is limited to 24 active stops. Server timeouts are eight seconds and response sizes are bounded.

## Configuration

```
NOMINATIM_URL=https://nominatim.openstreetmap.org
OSRM_URL=https://routing.openstreetmap.de/routed-car
MAP_USER_AGENT=ANNAPURNA/1.0 (https://your-real-site.example; operator contact)
```

Replace the example User-Agent with your real deployment URL/contact. Endpoints are operator-controlled environment values, never donor-supplied URLs. Both services may be disabled with an empty value. Self-host [Nominatim](https://nominatim.org/release-docs/latest/admin/Installation/) and [OSRM](https://github.com/Project-OSRM/osrm-backend) with an appropriate OSM regional extract for larger deployments; their software/data are free, but hosting/compute/storage costs depend on your infrastructure. Tile URL remains the standard OSM raster service in this MVP; use an appropriately licensed tile provider or extend configuration before high-volume public launch.

OSM data attribution: © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). Search/route results can be incomplete; humans must verify pickup entrances, road access and food-handling deadlines.
