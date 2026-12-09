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
writes downloadable forecast exports to Cloud Storage. The project demonstrates a complete
cloud development workflow: a Python/Flask service, two managed Google Cloud services, input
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
| ≥ 3 features | 8 features (search, current, hourly chart, 7-day, favourites, history, unit toggle, cloud export) | section 4 |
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

## 5. Architecture

```
Browser
  │  HTML/CSS/Bootstrap + Chart.js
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

## 6. Google Cloud integration

| Service | Role | Configuration |
| --- | --- | --- |
| **Firestore (Native)** | Favourites, history, export metadata | Database in `us-central1`; documents nested under a hashed owner id |
| **Cloud Storage** | JSON/CSV forecast exports | Bucket `PROJECT_ID-weather-exports`, uniform access, 30-day lifecycle delete |
| **Cloud Run** | Hosts the container | 512 MiB, 1 vCPU, scales 0 → 3, public HTTPS, `/health` probe |
| **Cloud Build / Artifact Registry** | Container build for `gcloud run deploy --source .` | Enabled by the bootstrap script |

**Least privilege.** The runtime uses a dedicated `weather-app` service account with only
`roles/datastore.user` on the project and `roles/storage.objectAdmin` on the exports bucket.
The app never uses the default compute service account.

**One-command provisioning.** `scripts/bootstrap_gcp.sh PROJECT_ID REGION` enables APIs,
creates the Firestore database, the bucket with its lifecycle rule, the service account and
its IAM bindings, then deploys. `scripts/deploy.sh` performs subsequent code-only releases.
The cookie signing key is generated once into a gitignored `.env.deploy`, so redeploying does
not orphan a visitor's saved cities.

## 7. Validation and exception handling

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

## 8. Testing

`pytest` runs 40+ assertions without any cloud access. Test doubles are injected through the
app factory, while validation, the HTTP client, serialisation and routing remain the real
production code.

| Area | Cases |
| --- | --- |
| Validation | whitespace, length, markup, newlines, coordinate bounds, NaN/infinity, units, formats, ids |
| Weather service | geocoding normalisation, 24-hour slicing, imperial parameters, cache hit/miss, timeout retry, 5xx retry, HTTP error, connection error, malformed JSON |
| API | dashboard render, health, geocode, forecast, favourites CRUD + limit + isolation, history trimming, export JSON/CSV round-trip, delete, 404/400 envelopes |
| Error handling | degraded health check, HTML vs JSON 404 |

![Live dashboard](docs/dashboard.jpg)

*Figure 1 — The deployed dashboard: live current conditions, the 24-hour chart, the 7-day
forecast, a saved city in Firestore and a JSON export written to Cloud Storage.*

The exported object can be inspected in the Cloud Storage console under
`exports/<owner-hash>/`. A console screenshot of the bucket can be added for the
presentation if the marker requires one.

## 9. Deployment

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

## 10. Cost

The demo fits comfortably in free tiers: Cloud Run scales to zero and bills per request,
Firestore's free quota covers daily reads/writes many times over, and exports are a few
kilobytes against a 5 GB free Storage allowance. No paid API key is required because
Open-Meteo is free for non-commercial use.

## 11. Limitations and future work

- Ownership is per browser, not per account. Adding Google Sign-In would let favourites
  follow a user across devices (and would be the natural next GCP integration).
- The cache is in-process, so each Cloud Run instance warms independently. A shared
  Memorystore/Redis cache would help at higher traffic.
- Firestore writes for favourites are not transactional; a double-click could theoretically
  race the duplicate check. A transaction or a composite unique key would close that gap.
- Forecast accuracy and coverage are inherited from Open-Meteo.

## 12. Conclusion

Skyline Weather satisfies every course requirement and goes beyond the minimum: two Google
Cloud services instead of one, eight features instead of three, centralised validation,
typed exception handling, an automated test suite, least-privilege IAM, and reproducible
one-command deployment. The result is a small but complete example of a Python application
that is designed for the cloud rather than adapted to it afterwards.

## 13. References

1. Open-Meteo API documentation — <https://open-meteo.com/en/docs>
2. Cloud Run documentation — <https://cloud.google.com/run/docs>
3. Firestore documentation — <https://cloud.google.com/firestore/docs>
4. Cloud Storage documentation — <https://cloud.google.com/storage/docs>
5. Flask documentation — <https://flask.palletsprojects.com/>
6. WMO weather interpretation codes — <https://open-meteo.com/en/docs#weathervariables>
