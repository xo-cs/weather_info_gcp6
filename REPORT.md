# Skyline Weather: Project Report

| | |
| --- | --- |
| **Course** | Google Cloud Programming 6 |
| **Project title** | Weather Information Application (project list item 6) |
| **Author** | Khurshid Ortikov |
| **Date** | December 2026 |
| **Repository** | <https://github.com/xo-cs/weather_info_gcp6> |
| **Live application** | <https://weather-info-325944453813.us-central1.run.app> |

## Contents

1. Introduction
2. Requirements
3. System design
4. Implementation
5. Testing and results
6. Deployment and operations
7. Discussion
8. Conclusion and future work
9. References
10. Appendix A: HTTP routes

---

## 1. Introduction

### 1.1 Background and motivation

Weather information is one of the most common reasons people open a browser or a phone. Most
free weather sites are heavy with advertising, and most student weather projects stop at
printing a JSON response into a page. This project was an opportunity to build a small but
complete cloud application: a real upstream API, real persistence, real object storage, a
tested backend, and an interface that a person would actually want to use.

The project is item 6 of the course project list, "Weather Information Application: display
weather data from a public API". The implementation goes beyond the literal requirement by
adding persistence, exports and a weather-reactive visual design.

### 1.2 Problem statement

A user wants to check current conditions and a short forecast for any city, keep a list of
cities they care about, and keep a record of what they looked at. The application must work
without user accounts, must not require a paid API key, and must run entirely on managed
Google Cloud services so that there is no server to maintain.

### 1.3 Objectives

1. Consume a public weather API and present the data in a clear interface.
2. Use Python as the primary language, with Flask for the web layer.
3. Integrate at least one Google Cloud service. This project uses Firestore, Cloud Storage
   and Cloud Run.
4. Provide at least three functional features beyond a simple display.
5. Validate all user input centrally and handle upstream and storage failures gracefully.
6. Deliver source code, automated tests, deployment scripts and this report.

### 1.4 Scope and deliverables

The deliverable is a deployable web application with eight user-facing features plus a
weather-reactive theme, a 72-test suite, a container image, one-command provisioning and
release scripts, a README and this report. The application is deployed publicly on Cloud Run
and the work was verified against the live URL, not only in a local environment.

## 2. Requirements

### 2.1 Functional requirements

| ID | Requirement |
| --- | --- |
| FR-1 | Search for a city by name and choose from matching places |
| FR-2 | Show current conditions: temperature, feels-like, humidity, wind, gusts, pressure, cloud cover, precipitation and a condition label |
| FR-3 | Show a 24-hour temperature and precipitation-probability chart |
| FR-4 | Show a 7-day forecast with highs, lows, rain chance and UV index |
| FR-5 | Save and remove favourite cities, with a per-browser limit |
| FR-6 | Keep a short per-browser search history |
| FR-7 | Switch between degrees Celsius and Fahrenheit |
| FR-8 | Export the current forecast as JSON or CSV, list exports, download and delete them |
| FR-9 | Adapt the interface colours to the selected city's current sky and day or night state |

### 2.2 Non-functional requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | Python 3.12 or newer, Flask, HTML and CSS, with requests for the upstream API |
| NFR-2 | One code path locally and in production, with no mock backend at runtime |
| NFR-3 | All input validated at the HTTP boundary, with a consistent JSON error envelope |
| NFR-4 | Upstream timeouts retried once, then mapped to 502 or 504 |
| NFR-5 | Firestore and Cloud Storage failures returned as 503 without leaking stack traces |
| NFR-6 | Least-privilege service accounts, no secrets in the repository |
| NFR-7 | Anonymous ownership with no accounts and no personal data |

### 2.3 Course requirement traceability

| Course requirement | Where it is satisfied |
| --- | --- |
| Python as the primary language | Flask 3.1 backend, 100% Python server code |
| At least one Google Cloud service | Firestore, Cloud Storage and Cloud Run |
| Simple web interface | HTML, Bootstrap 5, custom CSS, vanilla JavaScript, Chart.js |
| At least three functional features | Nine, listed as FR-1 to FR-9 |
| Input validation | `app/services/validation.py`, applied on every route |
| Exception handling | `app/errors.py`, retries and status mapping |
| Source code and report | GitHub repository, `README.md` and this report |

## 3. System design

### 3.1 Architecture

```
Browser (HTML, CSS, vanilla JS, Chart.js)
   |
   | fetch JSON
   v
Flask app on Cloud Run (gunicorn)
   |
   +-- WeatherService  --> Open-Meteo geocoding and forecast (5 minute TTL cache)
   |
   +-- FirestoreRepository --> Firestore Native
   |      owners/{owner_id}/favorites
   |      owners/{owner_id}/history
   |      owners/{owner_id}/exports
   |
   +-- ExportStorage --> Cloud Storage bucket
          exports/{owner_id}/{export_id}-weather-city.json|csv
```

The browser never talks to Firestore or Cloud Storage directly. Every read and write passes
through Flask, which applies validation, ownership checks and error handling in one place.

### 3.2 Data model

Firestore documents are nested under a hashed owner identifier:

- `owners/{owner_id}/favorites/{favorite_id}` holds the city name, country, region,
  coordinates, unit and creation time.
- `owners/{owner_id}/history/{history_id}` holds the last ten lookups, newest first.
- `owners/{owner_id}/exports/{export_id}` holds the export metadata: city, format, filename,
  object path, size and creation time.

Exports are stored in a Cloud Storage bucket as
`exports/{owner_id}/{export_id}-weather-{city}.{json|csv}`. A lifecycle rule deletes objects
after 30 days. Downloads are streamed through Flask instead of using signed URLs, so the
bucket can stay private.

### 3.3 Anonymous ownership and isolation

There is no login system. On the first request the application mints a random `HttpOnly`
cookie and stores only `sha256(cookie + SECRET_KEY)[:32]` as the owner identifier. Document
paths are built from that hash, so one browser cannot guess or read another browser's data,
and the raw cookie is never persisted. A rotated secret key would start a new owner, which
is why the deployment keeps the key in a gitignored `.env.deploy` file.

### 3.4 Visual system and weather theming

The interface uses a flat design: solid fills, one-pixel borders, no gradients and no glow
effects. Every colour is a CSS custom property, so a component never needs to know which
weather is active.

When a forecast arrives, the browser maps the current WMO weather code and the `is_day` flag
to one of nine weather families and sets `data-sky` on the body element. Panels, borders,
secondary text, focus rings and the chart derive their colours from that family's background,
text and accent tokens.

| Weather family | WMO codes | Background | Accent |
| --- | --- | --- | --- |
| Clear, day | 0 | `#171208` | `#f3b94a` |
| Partly cloudy, day | 1-2 | `#11151a` | `#e6c67a` |
| Overcast | 3 | `#14171b` | `#c2cad4` |
| Fog | 45, 48 | `#14181a` | `#b8cac7` |
| Drizzle | 51-57, 77 | `#0d141b` | `#8ec8e6` |
| Rain | 61-67, 80-82 | `#0a1119` | `#6fb3e0` |
| Snow | 71-75, 85-86 | `#101820` | `#cfe4f4` |
| Thunderstorm | 95-99 | `#0c0a14` | `#b3a1f0` |
| Clear night | 0-2 at night | `#080b16` | `#9db4ff` |

Panel tints, borders and the rain bars are computed from those three tokens with `color-mix`,
which keeps contrast consistent across themes. The chart reads the same tokens on every
render, and the browser `theme-color` meta tag is updated so mobile browser chrome matches the
page. Switching cities cross-fades the palette over half a second. The transition is disabled
when the visitor prefers reduced motion.

### 3.5 Key design decisions

- **Cloud-first, single code path.** The local server and the container use the same
  Firestore and Cloud Storage clients. Only the credentials differ. There is no mock backend
  that could behave differently from production.
- **Server-side normalisation.** Open-Meteo returns parallel arrays and numeric WMO codes.
  The service converts them once into a stable shape with `current`, 24 hourly entries and
  7 daily entries. This keeps browser code small and makes the API easy to test.
- **Cache before retry.** Identical coordinates and units are served from a five-minute
  in-process cache, which protects the free upstream API and makes saved-city navigation feel
  instant.
- **Tokens instead of overrides.** The theme layer only swaps variables. Any new component
  inherits the correct palette without additional work.

## 4. Implementation

### 4.1 Technology stack

| Layer | Choice |
| --- | --- |
| Language and runtime | Python 3.12, gunicorn |
| Web framework | Flask 3.1 with an application factory and blueprints |
| Templates and assets | Jinja2, Bootstrap 5, custom CSS, vanilla JavaScript |
| Charts | Chart.js 4 |
| Weather data | Open-Meteo geocoding and forecast APIs, no key required |
| Persistence | Google Cloud Firestore in Native mode |
| Object storage | Google Cloud Storage |
| Hosting | Google Cloud Run, region `us-central1` |
| Tests and quality | pytest, ruff |

### 4.2 Weather data pipeline

The weather service is a thin wrapper around two HTTP endpoints with a small amount of
production behaviour:

1. City search sends the trimmed query to the geocoding endpoint with a result limit of 8.
2. Forecast requests ask for current, hourly and daily fields in a single call, with
   `timezone=auto` so local times are returned by the provider.
3. Normalisation produces the WMO condition label and emoji, a 24-hour window that starts at
   the current hour, and 7 daily summaries.
4. Responses are cached in process memory for 300 seconds, keyed by rounded coordinates and
   unit.
5. Timeouts and 5xx responses are retried once. A second failure becomes a typed
   `UpstreamTimeout` or `UpstreamError`, which the error layer maps to 504 or 502.

### 4.3 Favourites, history and exports

Favourites and history share one repository interface with a single Firestore implementation.
Adding a favourite checks the per-browser limit of 10 and rejects duplicates by rounded
coordinates. Removing a favourite verifies ownership through the document path. History
writes are best-effort and never block the forecast response.

Exports are produced from the already normalised forecast, not by calling Open-Meteo again.
The JSON export contains the full payload. The CSV export contains one row per day with the
date, condition, highs, lows, rain chance and UV index. After the object is uploaded, its
metadata is written to Firestore. Downloads stream the object back through Flask. Deletes
remove both the object and the Firestore record.

### 4.4 Interface behaviour

The page is a single dashboard. Search suggestions are debounced and keyboard accessible.
The current-conditions card shows the city, local time, condition, temperature and six
metrics. Below it, the 24-hour chart and the 7-day cards update from the same response. The
dashboard also shows saved cities, exports and recent searches, each with its own empty state
and inline actions.

Failures surface as small toasts. The page never shows a raw exception or a stack trace.

## 5. Testing and results

### 5.1 Strategy

The backend is tested with pytest and test doubles injected through the application factory.
Validation, routing, serialisation, the HTTP client and error mapping remain the real
production code. No test requires cloud credentials or network access, so the suite runs in
under a second and can gate every release.

### 5.2 Automated coverage

The suite contains **72 tests**.

| Area | Cases covered |
| --- | --- |
| Validation | whitespace, length, markup, newlines, coordinate bounds, NaN and infinity, units, formats, document ids |
| Weather service | geocoding normalisation, 24-hour slicing, imperial parameters, cache hit and miss, timeout retry, 5xx retry, HTTP error, connection error, malformed JSON |
| API | dashboard render, health, geocode, forecast, favourites create, list, limit and isolation, history trimming, JSON and CSV export round-trip, delete, 400 and 404 envelopes |
| Storage | health probe uses object listing, degraded probe when the call is rejected |
| Error handling | degraded health report, HTML error page versus JSON error envelope |

`ruff` reports no lint issues and the JavaScript passes `node --check`.

### 5.3 Manual and live verification

The deployed application was exercised end to end: page load, geocoding, forecast, saving and
removing a city, creating a JSON export, downloading it, deleting it, and confirming that a
second browser cannot see the first browser's data. The weather-reactive theme was checked in
a real browser against clear, drizzle and night payloads, with no console errors and readable
contrast in every family. The live health endpoint reports both dependencies as available.

### 5.4 Results

![The clear-sky palette for Sydney](docs/dashboard.jpg){width=5.8in}

*Figure 1. The deployed dashboard for Sydney on a clear day. The warm background and gold
accent come from the clear-sky palette; the same tokens colour the buttons, the star and the
chart.*

![The drizzle palette for Daejeon](docs/dashboard-drizzle.jpg){width=5.8in}

*Figure 2. The same page for Daejeon during drizzle. Only the palette tokens changed: the
background is blue-grey and the accent is rain blue.*

The exported objects can be inspected in the Cloud Storage console under `exports/` and in
the Cloud Run logs.

## 6. Deployment and operations

### 6.1 Provisioning

`scripts/bootstrap_gcp.sh PROJECT_ID REGION` enables the required APIs, creates the
Firestore database, creates the exports bucket with its lifecycle rule, creates the runtime
service account, grants the build identities the permissions they need for a source deploy,
injects the environment variables and releases the first revision. The script is idempotent
and safe to rerun.

### 6.2 Release process

`scripts/deploy.sh PROJECT_ID REGION` performs a code-only release. Cloud Build builds the
Dockerfile, pushes the image to Artifact Registry and Cloud Run rolls out a new revision with
traffic. Environment variables come from `.env.deploy`, which is gitignored and is not copied
into the image.

### 6.3 Health and monitoring

`GET /health` checks Firestore and Cloud Storage and returns a small JSON document with an
overall status of `ok` or `degraded`. The storage probe lists one object instead of reading
bucket metadata, because the runtime identity intentionally holds only object permissions on
the bucket. Cloud Run reserves front-end paths that end in the letter `z`, so the canonical
route is `/health`; `/healthz/` also works.

### 6.4 Security and least privilege

The runtime uses a dedicated `weather-app` service account with `roles/datastore.user` on the
project and `roles/storage.objectAdmin` on the exports bucket. It does not use the default
compute service account. The bucket is private, uniform access is enabled, and the container
receives secrets only as environment variables at deploy time.

### 6.5 Cost

The application fits inside free tiers. Cloud Run scales to zero and bills per request,
Firestore's free quota covers the expected reads and writes many times over, and exports are
a few kilobytes against the 5 GB free Storage allowance. Open-Meteo is free for
non-commercial use, so no paid API key is involved.

## 7. Discussion

### 7.1 Limitations

- Ownership is per browser, not per account. Clearing cookies loses the saved cities.
- The cache is in process, so each Cloud Run instance warms independently.
- Favourite creation is not transactional, so a theoretical double-click race could pass the
  duplicate check.
- Forecast accuracy and coverage are inherited from Open-Meteo.
- The palette follows the current condition. Hourly interpolation and city photography are
  not implemented.

### 7.2 Lessons learned

- Cloud Run reserves some front-end paths. A health route that works locally can return a
  Google-branded 404 in production if its name ends in `z`.
- A health check should exercise the permission the application actually uses. Checking
  bucket metadata produced a false alarm while uploads and downloads were working.
- New Google Cloud projects do not grant the default build identity all the permissions that
  a source deploy needs. The provisioning script now grants them explicitly.
- Keeping the cookie signing key outside the image is what makes redeploys invisible to
  returning visitors.

## 8. Conclusion and future work

Skyline Weather meets every course requirement and goes beyond the minimum: three Google
Cloud services instead of one, nine features instead of three, centralised validation, typed
exception handling, a 72-test suite, least-privilege IAM, reproducible deployment, and an
interface that treats the weather itself as a design input.

The clearest next steps are Google Sign-In so favourites follow a user across devices, a
shared cache for multi-instance traffic, a transaction around favourite creation, and city
imagery layered behind the current-conditions card. Each of these extends the same
architecture rather than replacing it.

## 9. References

1. Open-Meteo. API documentation. <https://open-meteo.com/en/docs>
2. Google Cloud. Cloud Run documentation. <https://cloud.google.com/run/docs>
3. Google Cloud. Firestore documentation. <https://cloud.google.com/firestore/docs>
4. Google Cloud. Cloud Storage documentation. <https://cloud.google.com/storage/docs>
5. Pallets Projects. Flask documentation. <https://flask.palletsprojects.com/>
6. Open-Meteo. WMO weather interpretation codes.
   <https://open-meteo.com/en/docs#weathervariables>
7. World Wide Web Consortium. CSS Color Module Level 5, `color-mix()`.
   <https://www.w3.org/TR/css-color-5/>

## 10. Appendix A: HTTP routes

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Dashboard |
| GET | `/health` | Firestore and Cloud Storage health report |
| GET | `/api/geocode?q=` | City lookup, maximum 8 results |
| GET | `/api/weather?lat=&lon=&unit=&name=&country=&admin1=` | Normalised forecast |
| GET | `/api/favorites` | Saved cities for this browser |
| POST | `/api/favorites` | Save a city |
| DELETE | `/api/favorites/<id>` | Remove a saved city |
| GET | `/api/history` | Recent searches |
| GET | `/api/exports` | Export metadata and download paths |
| POST | `/api/exports` | Create a JSON or CSV export in Cloud Storage |
| GET | `/api/exports/<id>/download` | Stream an export |
| DELETE | `/api/exports/<id>` | Delete an export and its object |
