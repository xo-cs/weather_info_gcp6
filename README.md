# Skyline Weather

A cloud-native weather application for the **Google Cloud Programming 6** project list
(item 6: *Weather Information Application: display weather data from a public API*).

Live conditions, a 24-hour trend chart and a 7-day outlook from
[Open-Meteo](https://open-meteo.com/), deployed on **Cloud Run**, with saved cities and
search history in **Firestore** and forecast exports in **Cloud Storage**. The interface
itself follows the selected city's sky: the flat colour palette turns warm and gold for a
clear day, blue-grey for rain, and indigo at night.

![Skyline Weather dashboard](docs/dashboard.jpg)

**Live demo:** <https://weather-info-325944453813.us-central1.run.app>
**Health:** <https://weather-info-325944453813.us-central1.run.app/health>
**Report:** [REPORT.pdf](REPORT.pdf) ([Markdown source](REPORT.md))
**Presentation:** [PRESENTATION.pdf](PRESENTATION.pdf) (7 slides)

---

## 1. Requirement coverage

| Course requirement | Where it is satisfied |
| --- | --- |
| Python as the primary language | Flask app, 100% Python backend |
| At least one Google Cloud service | **Firestore** (state) + **Cloud Storage** (exports) + **Cloud Run** (runtime) |
| Simple web interface | Bootstrap 5 + custom CSS + vanilla JS, Chart.js |
| At least three functional features | Nine (see below) |
| Input validation | `app/services/validation.py`, enforced on every route |
| Exception handling | Typed errors in `app/errors.py`, upstream retries, graceful 503s |
| Source code + short report | this repository, `REPORT.md` and `REPORT.pdf` |

**Functional features**

1. City search with debounced geocoding suggestions
2. Current conditions (temperature, feels-like, humidity, wind, gusts, pressure, cloud cover)
3. 24-hour temperature + precipitation-probability chart
4. 7-day forecast with highs, lows, rain chance and UV
5. Save / remove favourite cities (Firestore, capped at 10 per browser)
6. Recent search history (Firestore, capped at 10)
7. °C / °F toggle with server-side unit conversion
8. Export the current forecast to Cloud Storage as JSON or CSV, then list/download/delete it
9. Weather-reactive theme: the whole flat palette follows the city's current condition and
   day/night state (clear, partly cloudy, overcast, fog, drizzle, rain, snow, thunder, night)

---

## 2. Architecture

```
Browser (HTML/CSS/Bootstrap + Chart.js)
        │  fetch JSON
        ▼
Flask app on Cloud Run (gunicorn)
        │
        ├── WeatherService ──► Open-Meteo API (geocoding + forecast), 5-min TTL cache
        │
        ├── FirestoreRepository ──► Firestore Native
        │       owners/{owner_id}/favorites
        │       owners/{owner_id}/history
        │       owners/{owner_id}/exports
        │
        └── ExportStorage ──► Cloud Storage bucket
                exports/{owner_id}/{export_id}-weather-city.json|csv
```

There is **one** repository implementation and **one** storage implementation: the same
container runs locally and on Cloud Run. Only the credentials differ
(`gcloud auth application-default login` locally, the Cloud Run service account in the cloud).

### Anonymous ownership

There is no login system. The first request mints a random `HttpOnly` cookie; the app stores
`sha256(cookie + SECRET_KEY)[:32]` as the owner id. Document paths are nested under that id, so
browsers cannot read each other's data and the raw cookie is never persisted.

---

## 3. Prerequisites

- Python **3.12+** (3.13 works) and `pip`
- A Google Cloud project with **billing enabled**
- `gcloud` CLI ([install](https://cloud.google.com/sdk/docs/install)), for example `brew install --cask google-cloud-sdk`
- Docker (optional, for local containers)

### Create the project (one time, ~5 minutes)

1. <https://console.cloud.google.com/projectcreate> → create a project, e.g. `weather-info-gcp6`.
2. Copy the **project ID** (not the display name).
3. **Billing → link a billing account** (Cloud Run, Cloud Build and Firestore all need it).
4. Authenticate locally:

```bash
gcloud auth login
gcloud auth application-default login
```

Everything else (APIs, Firestore, bucket, service account, deploy) is automated.

---

## 4. Deploy to Cloud Run

```bash
./scripts/bootstrap_gcp.sh YOUR_PROJECT_ID us-central1
```

The script is idempotent and performs:

| Step | Resource |
| --- | --- |
| 1 | Enables `run`, `firestore`, `storage`, `cloudbuild`, `artifactregistry` APIs |
| 2 | Creates the Firestore Native database (`us-central1`) |
| 3 | Creates `gs://YOUR_PROJECT_ID-weather-exports` (uniform access) + 30-day delete rule |
| 4 | Creates `weather-app@…` service account with `datastore.user` + bucket `objectAdmin` |
| 5 | Generates a stable `SECRET_KEY` into `.env.deploy` (gitignored) |
| 6 | `gcloud run deploy --source .` and prints the public URL |

Redeploy after code changes:

```bash
./scripts/deploy.sh YOUR_PROJECT_ID us-central1
```

---

## 5. Run locally

Local development talks to the **real** Firestore and bucket through Application Default
Credentials only, no mock backend.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env
# edit .env: GOOGLE_CLOUD_PROJECT, EXPORT_BUCKET, SECRET_KEY ($(openssl rand -hex 32))
# keep OWNER_COOKIE_SECURE=false for http://localhost

gcloud auth application-default login
flask --app wsgi:app run --debug --port 8080
# or: ./scripts/dev.sh
```

Open <http://localhost:8080>. The account you logged in with needs the same
`datastore.user` / bucket permissions (project Owner is enough).

### Docker

```bash
docker build -t skyline-weather .
docker run --rm -p 8080:8080 \
  -e GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID \
  -e EXPORT_BUCKET=YOUR_PROJECT_ID-weather-exports \
  -e SECRET_KEY=dev-secret \
  -e OWNER_COOKIE_SECURE=false \
  -v "$HOME/.config/gcloud:/home/appuser/.config/gcloud:ro" \
  skyline-weather
```

---

## 6. Configuration

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `GOOGLE_CLOUD_PROJECT` | yes | n/a | Project for Firestore + Storage |
| `EXPORT_BUCKET` | yes | n/a | Bucket name for exports |
| `SECRET_KEY` | yes | n/a | Signs the owner cookie hash |
| `WEATHER_CACHE_TTL` | no | `300` | Forecast cache seconds |
| `WEATHER_HTTP_TIMEOUT` | no | `6` | Open-Meteo timeout (connect capped at 5 s) |
| `MAX_FAVORITES` | no | `10` | Saved cities per browser |
| `MAX_HISTORY` | no | `10` | Recent searches per browser |
| `MAX_EXPORTS` | no | `10` | Export rows returned |
| `OWNER_COOKIE_SECURE` | no | `true` | Set `false` only for local http |
| `LOG_LEVEL` | no | `INFO` | Python logging level |

The app refuses to boot if a required value is missing, and says which one.

---

## 7. API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Dashboard |
| `GET` | `/health` | Health probe; reports Firestore + Storage status (`/healthz/` alias) |
| `GET` | `/api/geocode?q=` | City lookup (max 8 results) |
| `GET` | `/api/weather?lat=&lon=&unit=&name=&country=&admin1=` | Normalised forecast |
| `GET` | `/api/favorites` | Saved cities for this browser |
| `POST` | `/api/favorites` | `{name, lat, lon, unit?, country?, admin1?}` |
| `DELETE` | `/api/favorites/<id>` | Remove a saved city |
| `GET` | `/api/history` | Recent searches |
| `GET` | `/api/exports` | Export metadata + download paths |
| `POST` | `/api/exports` | `{lat, lon, format: json\|csv, unit?, name?}` → uploads to GCS |
| `GET` | `/api/exports/<id>/download` | Streams the object from GCS |
| `DELETE` | `/api/exports/<id>` | Deletes object + metadata |

Errors always use the same envelope:

```json
{ "error": { "code": "validation_error", "message": "lat must be between -90 and 90.", "details": { "field": "lat" } } }
```

| Status | Meaning |
| --- | --- |
| 400 | Validation failure |
| 404 | Unknown city/favourite/export |
| 409 | Duplicate favourite or limit reached |
| 502 / 504 | Open-Meteo rejected the request / timed out |
| 503 | Firestore or Cloud Storage unavailable |

---

## 8. Data model

**Firestore** (`owners/{owner_id}`):

```text
favorites/{favorite_id}  name, country, admin1, latitude, longitude, unit, created_at
history/{history_id}     query, name, country, latitude, longitude, unit, created_at
exports/{export_id}      blob_name, filename, format, city, unit, size_bytes, created_at
```

**Cloud Storage**: `exports/{owner_id}/{export_id}-weather-{city}-{timestamp}.{json|csv}`
with a 30-day lifecycle delete rule.

---

## 9. Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The suite covers input validation, Open-Meteo normalisation, caching, retry/timeout
translation, every API route, favourites limits and isolation, export round-trips and
error envelopes. Google Cloud clients are replaced by test doubles; no cloud access needed.

---

## 10. Project structure

```text
app/
  __init__.py              app factory + dependency wiring
  config.py                env-driven configuration
  errors.py                typed errors + JSON/HTML error handlers
  owner.py                 anonymous owner cookie hashing
  routes/                  pages, api, health blueprints
  services/                weather client, storage, validation, WMO codes
  repositories/            Firestore repository (+ interface)
  templates/               base, index, error
  static/                  CSS, JS, favicon
tests/                     pytest suite
scripts/                   bootstrap_gcp.sh, deploy.sh, dev.sh, build_report.sh, build_slides.sh
Dockerfile, wsgi.py        Cloud Run runtime
REPORT.md, REPORT.pdf      project report (Markdown source and PDF)
docs/report.css            print stylesheet used to build the PDF
docs/slides.html, slides.css   slide deck source for PRESENTATION.pdf
```

Rebuild the PDF after editing `REPORT.md` with `./scripts/build_report.sh` (needs pandoc and
Google Chrome). Rebuild the deck with `./scripts/build_slides.sh` after editing
`docs/slides.html`.

---

## 11. Cost

For a class demo this stays inside the free tiers: Cloud Run scales to zero, Firestore's
free quota covers thousands of reads, and Cloud Storage's 5 GB free tier dwarfs a few KB of
exports. Firestore and Cloud Storage are regional (`us-central1`).

---

## 12. Troubleshooting

| Symptom | Fix |
| --- | --- |
| `Missing required configuration: …` | `.env` is incomplete; copy `.env.example` |
| `403 Permission denied` from Firestore | The identity running the app lacks `roles/datastore.user` |
| `404 The database (default) does not exist` | Run the bootstrap script (creates Firestore) |
| `/health` reports `cloud_storage: unavailable` but exports work | The probe lists objects, which only needs `roles/storage.objectAdmin` on the bucket; bucket metadata reads (`storage.buckets.get`) are not required. If the probe still fails, confirm `EXPORT_BUCKET` matches the bucket name and the runtime service account holds `roles/storage.objectAdmin` on it |
| Favourites reset after deploy | `.env.deploy` was deleted, so `SECRET_KEY` changed |
| Weather requests return 504 | Open-Meteo slow; retry, or raise `WEATHER_HTTP_TIMEOUT` |
| `gcloud: command not found` | `brew install --cask google-cloud-sdk` |
| `/healthz` returns Google's HTML 404, no request log | Cloud Run's frontend reserves exact paths ending in `z`. Use `/health` (this app's canonical route) or `/healthz/` |
| `PERMISSION_DENIED: Build failed because the default service account…` | New projects lack build permissions. Run `./scripts/bootstrap_gcp.sh` again (it now grants `cloudbuild.builds.builder`, `run.builder`, `artifactregistry.writer`) and wait ~2 min for propagation |

---

## 13. Data attribution

Weather data by [Open-Meteo](https://open-meteo.com/) (CC BY 4.0).
