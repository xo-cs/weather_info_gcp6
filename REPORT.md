# Skyline Weather — Project Report

**Course:** Google Cloud Programming 6
**Project title:** Weather Information Application (project list item 6)
**Author:** Khurshid Ortikov
**Repository:** <https://github.com/xo-cs/weather_info_gcp6>
**Live URL:** <https://weather-info-325944453813.us-central1.run.app>

---

## 1. Abstract

Skyline Weather is a web application that displays current weather and a seven-day forecast
for any city in the world. Weather data comes from the public Open-Meteo API. The app runs on
Google Cloud Run, stores each visitor's saved cities and search history in Firestore, and
writes downloadable forecast exports to Cloud Storage. Beyond the basic requirements, the
interface repaints itself to match the sky of the selected city — a sunny city turns the page
warm and gold, drizzle turns it blue-grey, night turns it indigo. The project demonstrates a
complete cloud workflow: a Python/Flask service, two managed Google Cloud services, input
validation, exception handling, automated tests and container-based deployment.

## 2. Objectives

1. Consume a public weather API and present the data in a usable interface.
2. Use Python as the primary language with Flask for the web layer.
3. Integrate at least one Google Cloud service — this project uses two, plus Cloud Run.
4. Provide at least three functional features beyond simple display.
5. Validate all user input and handle failures gracefully.
6. Deliver source code, tests and this report.

## 3. Requirements traceability

| Requirement | Implementation | Evidence |
| --- | --- | --- |
| Python primary language | Flask 3.1, 100% Python server | `app/`, `wsgi.py` |
| ≥ 1 GCP service | Firestore + Cloud Storage + Cloud Run | `app/repositories/firestore_repo.py`, `app/services/storage.py` |
| Simple web interface | Bootstrap 5, custom CSS, Chart.js | `app/templates/`, `app/static/` |
| ≥ 3 features | 9 features (search, current, hourly chart, 7-day, favourites, history, unit toggle, cloud export, weather-reactive theme) | section 4 |
| Input validation | `validation.py`, applied on every route | `tests/test_validation.py` |
| Exception handling | Typed errors, retries, 4xx/5xx mapping | `app/errors.py`, `tests/test_weather_service.py` |
| Source + report | this repository | `README.md`, `REPORT.md` |

## 4. Implemented functionality

1. **City search** — debounced autocomplete backed by the Open-Meteo geocoding API.
2. **Current conditions** — temperature, feels-like, humidity, wind speed and direction,
   gusts, pressure, cloud cover, precipitation and a WMO-based condition label.
3. **24-hour trend** — Chart.js line/bar combination of hourly temperature and
   precipitation probability.
4. **7-day forecast** — daily cards with highs, lows, rain probability and UV index.
5. **Saved cities** — stored in Firestore per anonymous browser, deduplicated, capped at 10.
6. **Search history** — the last 10 lookups per browser, written to Firestore.
7. **°C / °F toggle** — the unit choice is sent to Open-Meteo, so conversions happen at the
   source instead of in the browser.
8. **Cloud export** — a snapshot of the forecast is serialised to JSON or CSV, uploaded to
   Cloud Storage, listed in the UI, downloadable through a streaming route, and deletable.
9. **Weather-reactive interface** — the whole colour system follows the selected city's
   current WMO weather code and day/night flag (section 5).

## 5. Interface and visual design

The UI is a flat, single-palette design: solid fills, 1 px borders, no gradients and no glow
effects. Every colour is a CSS custom property, so the page can be repainted by changing one
attribute on `<body>` rather than editing components.

When a forecast arrives, the browser maps the current WMO code and `is_day` flag to one of
nine weather families and sets `data-sky` on the body. Panels, borders, muted text, focus
rings and the chart are all derived from that family's background, text and accent tokens.

| Weather family | Codes | Background | Accent |
| --- | --- | --- | --- |
| Clear (day) | 0 | `#171208` | `#f3b94a` |
| Partly cloudy (day) | 1–2 | `#11151a` | `#e6c67a` |
| Overcast | 3 | `#14171b` | `#c2cad4` |
| Fog | 45, 48 | `#14181a` | `#b8cac7` |
| Drizzle | 51–57, 77 | `#0d141b` | `#8ec8e6` |
| Rain | 61–67, 80–82 | `#0a1119` | `#6fb3e0` |
| Snow | 71–75, 85–86 | `#101820` | `#cfe4f4` |
| Thunderstorm | 95–99 | `#0c0a14` | `#b3a1f0` |
| Clear night | 0–2 at night | `#080b16` | `#9db4ff` |

Panel tints, borders, secondary text and the precipitation bars are computed from those three
tokens with `color-mix`, which keeps contrast consistent across themes. The chart re-reads the
same tokens on every render, and the browser `theme-color` meta tag is updated too, so mobile
browser chrome matches the page. Switching cities cross-fades the colours over half a second;
the transition is disabled for visitors who prefer reduced motion.

## 6. Architecture

```
Browser
  │  HTML/CSS/Bootstrap + Chart.js; CSS variables for the sky palette
  ▼
Flask (gunicorn) on Cloud Run
  ├── WeatherService ──► Open-Meteo geocoding + forecast (5-minute TTL cache)
  ├── FirestoreRepository ──► Firestore: owners/{owner}/favorites|history|exports
  └── ExportStorage ──► Cloud Storage: exports/{owner}/{id}-weather-city.json|csv
```

**Design decisions**

- *Cloud-first, single code path.* The local server and the deployed container use the same
  Firestore and Cloud Storage clients; only credentials differ (ADC locally, service account
  on Cloud Run). There is no mock backend that could diverge from production behaviour.
- *Anonymous ownership.* Without a login system, browsers are identified by a random
  `HttpOnly` cookie. Only `sha256(cookie + SECRET_KEY)[:32]` is stored, so document paths
  cannot be enumerated and no personal data is kept. No accounts, no emails, no passwords.
- *Server-side normalisation.* Open-Meteo returns parallel arrays and WMO codes. The service
  converts them once into a stable JSON shape (`current`, `hourly[24]`, `daily[7]`), which
  keeps the browser logic simple and makes the API testable.
- *Cache before retry.* Identical coordinates and units are served from a five-minute
  in-process cache. This protects the upstream free API and keeps the UI instant while
  navigating between saved cities.
- *Tokens instead of overrides.* The theme layer only changes variables; no component knows
  which weather is active, so new components inherit the correct palette automatically.

## 7. Google Cloud integration

| Service | Role | Configuration |
| --- | --- | --- |
| **Firestore (Native)** | Favourites, history, export metadata | Database in `us-central1`; documents nested under a hashed owner id |
| **Cloud Storage** | JSON/CSV forecast exports | Bucket `PROJECT_ID-weather-exports`, uniform access, 30-day lifecycle delete |
| **Cloud Run** | Hosts the container | 512 MiB, 1 vCPU, scales 0 → 3, public HTTPS, `/health` probe |
| **Cloud Build / Artifact Registry** | Container build for `gcloud run deploy --source .` | Enabled by the bootstrap script |

**Health endpoint.** `GET /health` checks both dependencies and returns
`{"status":"ok|degraded","checks":{"firestore":…,"cloud_storage":…},"project":…}`. The
storage probe lists a single object, because the runtime service account intentionally holds
only object permissions on the bucket and cannot read bucket metadata. Cloud Run reserves
front-end paths ending in `z`, so the canonical route is `/health` (`/healthz/` also works).

**Least privilege.** The runtime uses a dedicated `weather-app` service account with only
`roles/datastore.user` on the project and `roles/storage.objectAdmin` on the exports bucket.
The app never uses the default compute service account.

**One-command provisioning.** `scripts/bootstrap_gcp.sh PROJECT_ID REGION` enables APIs,
creates the Firestore database, the bucket with its lifecycle rule, the service account and
its IAM bindings, grants the build identities required by source deploys, then releases the
service. `scripts/deploy.sh` performs subsequent code-only releases. The cookie signing key
is generated once into a gitignored `.env.deploy`, so redeploying does not orphan a visitor's
saved cities.

## 8. Validation and exception handling

Validation is centralised and applied at the HTTP boundary:

- city names: trimmed, 1–80 characters, no control characters or markup;
- coordinates: numeric, finite, latitude −90…90, longitude −180…180, rounded to 4 decimals;
- units and export formats: whitelisted (`metric|imperial`, `json|csv`);
- document ids: 8–64 alphanumerics, which also blocks path traversal attempts;
- favourites: maximum 10, duplicate detection by coordinates;
- request body: capped at 256 KB by Flask.

Failures are translated into a single JSON envelope with an HTTP status and a field name.
Weather calls retry once on timeout or 5xx and then map to 504/502. Firestore and Cloud
Storage errors map to 503 without leaking stack traces; the original exception is logged with
its stack. Unexpected exceptions are caught globally and rendered as JSON for `/api/*` and as
an HTML error page for routes. History writes are best-effort: a history failure never blocks
the forecast the user asked for.

## 9. Testing

`pytest` runs **72 tests** without any cloud access. Test doubles are injected through the app
factory, while validation, the HTTP client, serialisation and routing remain the real
production code.

| Area | Cases |
| --- | --- |
| Validation | whitespace, length, markup, newlines, coordinate bounds, NaN/infinity, units, formats, ids |
| Weather service | geocoding normalisation, 24-hour slicing, imperial parameters, cache hit/miss, timeout retry, 5xx retry, HTTP error, connection error, malformed JSON |
| API | dashboard render, health, geocode, forecast, favourites CRUD + limit + isolation, history trimming, export JSON/CSV round-trip, delete, 404/400 envelopes |
| Storage | health probe uses object listing, degraded probe when the call is rejected |
| Error handling | degraded health check, HTML vs JSON 404 |

The weather-reactive palette was verified in a real browser against drizzle, clear-sky and
night payloads: no console errors, correct `data-sky` value, and readable contrast in every
family.

![Live dashboard](docs/dashboard.jpg)

*Figure 1 — The deployed dashboard showing Sydney on a clear-sky day: the warm background and
gold accent are the `clear` palette, and the chart uses the same tokens. The panel also shows
two saved cities in Firestore and a JSON export written to Cloud Storage.*

The exported object can be inspected in the Cloud Storage console under
`exports/<owner-hash>/`. A console screenshot of the bucket can be added for the
presentation if the marker requires one.

## 10. Deployment

```bash
# once, after creating the project and linking billing
gcloud auth login
gcloud auth application-default login
./scripts/bootstrap_gcp.sh YOUR_PROJECT_ID us-central1
# → https://weather-info-325944453813.us-central1.run.app

# later, code changes only
./scripts/deploy.sh YOUR_PROJECT_ID us-central1
```

`gcloud run deploy --source .` builds the Dockerfile with Cloud Build, pushes to Artifact
Registry and releases a new revision. Environment variables are injected by the script; no
secrets exist in the repository.

## 11. Cost

The demo fits comfortably in free tiers: Cloud Run scales to zero and bills per request,
Firestore's free quota covers daily reads/writes many times over, and exports are a few
kilobytes against a 5 GB free Storage allowance. No paid API key is required because
Open-Meteo is free for non-commercial use.

## 12. Limitations and future work

- Ownership is per browser, not per account. Adding Google Sign-In would let favourites
  follow a user across devices (and would be the natural next GCP integration).
- The cache is in-process, so each Cloud Run instance warms independently. A shared
  Memorystore/Redis cache would help at higher traffic.
- Firestore writes for favourites are not transactional; a double-click could theoretically
  race the duplicate check. A transaction or a composite unique key would close that gap.
- The sky palette is driven by the current condition. Interpolating between families for
  hourly changes, or layering a city photograph behind the hero card, are natural next steps
  for the visual layer.
- Forecast accuracy and coverage are inherited from Open-Meteo.

## 13. Conclusion

Skyline Weather satisfies every course requirement and goes beyond the minimum: two Google
Cloud services instead of one, nine features instead of three, centralised validation, typed
exception handling, a 72-test suite, least-privilege IAM, reproducible one-command deployment,
and an interface that treats the weather itself as a design input. The result is a small but
complete example of a Python application that is designed for the cloud rather than adapted
to it afterwards.

## 14. References

1. Open-Meteo API documentation — <https://open-meteo.com/en/docs>
2. Cloud Run documentation — <https://cloud.google.com/run/docs>
3. Firestore documentation — <https://cloud.google.com/firestore/docs>
4. Cloud Storage documentation — <https://cloud.google.com/storage/docs>
5. Flask documentation — <https://flask.palletsprojects.com/>
6. WMO weather interpretation codes — <https://open-meteo.com/en/docs#weathervariables>
