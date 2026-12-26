# NM-SIBI

**New Mexico Simple Indicator-Based Interface** — an open-source modern frontend, verifiable public health data mirror, and in-browser biostatistics workbench for the New Mexico Department of Health's **NM-IBIS** (`https://ibis.doh.nm.gov/`).

- **Live App:** [nm-sibi.web.app](https://nm-sibi.web.app)
- **License:** MIT (code); public health datasets remain the property of their respective public agencies (see [Data Attribution & Disclaimer](#data-attribution--disclaimer)).

---

## Features

- **Query Studio & Reproducible Codegen:** Build live custom queries against allowlisted NM-IBIS IBIS-Q modules and external federal APIs (US Census ACS, CDC PLACES/SODA, HRSA, EPA, CMS) with one-click reproducible **R**, **Python**, **SAS**, and **cURL** scripts.
- **Interactive Indicator Workbench:** Plain-English topic search across 200+ NM-IBIS indicators with:
  - **Explore & Map:** 33-county interactive choropleth map, state benchmarks, and 95% confidence intervals.
  - **Compare & Pool:** Rate ratios, excess events, regional coalition pooling, and grant-ready summary paragraphs.
  - **Trend & Policy:** Annual Percent Change (APC) log-linear trend slopes and multi-year comparisons.
  - **Equity Lens:** Disparity forest plots and rate-ratio comparisons across race/ethnicity, urban/rural, and sex breakdowns.
- **33-County Profiles & Correlation Lab:** Full county report cards (worst-first state rankings, priority gaps) and cross-indicator correlation plots combining NM-IBIS indicators with federal SDOH, workforce, and environmental metrics.
- **100% Verifiable Back to Official NM-IBIS:** Every chart, map, and statistical test includes a **Verify on Official NM-IBIS ↗** audit drawer with the exact `ibis.doh.nm.gov` source URL, data notes, numerator/denominator counts, and raw UTF-8 CSV exports.

---

## Architecture

NM-SIBI is split into three clean layers:

1. **Static Frontend (`src/`, `public/data/`)** — Vue 3 + Vite + Chart.js app with pure client-side biostatistics (`src/stats/biostats.js`). Pre-compiled static JSON shards in `public/data/` mean normal browsing never touches NMDOH servers.
2. **Polite Harvester (`harvester/`)** — Resumable Python stdlib + SQLite WAL crawler that respects Apache `mod_qos` via jittered delays, daily caps, auto-backoff, and `ETag`/`Last-Modified` conditional requests, compiling compact web shards (`public/data/`) and optional Zstd Parquet files (`data/parquet/`).
3. **Optional Live Query Relay (`relay/`)** — Single-instance async FastAPI service (designed for Google Cloud Run behind Firebase Hosting) providing strict schema-allowlisted `/api/query` and `/api/external` proxying with singleflight deduplication, circuit breaker, daily upstream caps, and GCS/local disk caching.

---

## Quickstart

### 1. Run the Web App (no backend or harvesting needed)

Compiled static data shards are committed in `public/data/`, so you can run the workbench immediately:

```bash
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

### 2. Optional: Run the Local Live Query Relay

Vite automatically proxies `/api/*` to `http://127.0.0.1:8080` in development:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn relay.app:app --host 127.0.0.1 --port 8080 --reload
```

### 3. Optional: Refresh Data with the Polite Harvester

Core harvester scripts run on Python 3.11+ standard library alone (install `pyarrow` only if you want Parquet output):

```bash
# 1. Sync the 200+ NM-IBIS indicator catalog (1 polite request)
python3 harvester/sync_catalog.py

# 2. Gently harvest indicator views (jittered delays, daily caps)
python3 harvester/crawl_polite.py --limit 60 --delay 4.0 --priority 1

# 3. Compile static browser JSON shards into public/data/
python3 harvester/build_web_shards.py
```

Example nightly cron entry (60 views/night at 2:15 AM local time):

```cron
15 2 * * * cd /path/to/nm-sibi && python3 harvester/crawl_polite.py --limit 60 --delay 5.0 && python3 harvester/build_web_shards.py >> harvest.log 2>&1
```

---

## Testing

```bash
# Frontend unit & component tests (Vitest)
npm test -- --run

# Python harvester & relay tests (Pytest — 100% offline/mocked)
pytest -q

# End-to-end browser tests (Playwright; builds & previews dist/)
npm run build
npm run test:e2e
```

---

## Self-Hosting & Configuration

### Frontend (Firebase Hosting or any static host)

`npm run build` outputs a static bundle to `dist/`. You can serve `dist/` from Firebase Hosting (`firebase.json`), GitHub Pages, Netlify, or Cloudflare Pages. Without the relay deployed, all static indicator/county/correlation/biostats views work offline; only live custom queries in Query Studio require `/api/*`.

### Relay Environment Variables (`relay/app.py`)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `CORS_ALLOW_ORIGINS` | `nm-sibi.web.app`, localhost | Comma-separated allowed browser origins |
| `CACHE_BUCKET` | *(empty = local disk)* | GCS bucket name for gzipped JSON cache |
| `LOCAL_CACHE_DIR` | `data/relay_cache` | Local cache directory when `CACHE_BUCKET` is unset |
| `MAX_CONCURRENT_UPSTREAM` | `2` | Polite concurrency semaphore for upstream NM-IBIS |
| `DAILY_UPSTREAM_CAP` | `250` | Daily cap on upstream cache misses |
| `IP_HOURLY_MISS_CAP` | `15` | Per-IP hourly cache-miss cap |
| `CRON_SECRET` | *(empty)* | Shared secret header (`X-Cron-Secret`) for freshness cron endpoint |
| `NM_SIBI_UA` | `NM-SIBI-LiveRelay/1.0 ...` | Custom User-Agent string |

### Harvester Daemon Environment Variables (`harvester/daemon.py`)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `NM_SIBI_AUTO_DEPLOY` | `0` | Set to `1` (or pass `--auto-deploy`) to run `npm run build` + Firebase deploy after shard rebuilds |
| `NM_SIBI_FIREBASE_PROJECT` | *(from `.firebaserc`)* | Override Firebase project ID for auto-deploy |
| `NM_SIBI_FIREBASE_ACCOUNT` | *(active CLI account)* | Optional Firebase CLI account email |
| `NM_SIBI_DEPLOY_URL` | *(empty)* | Display URL printed in deploy logs |
| `NM_SIBI_GEO_SOURCE` | *(optional)* | External `nm_counties.json` path to regenerate `public/data/nm_geo.json` |
| `NM_SIBI_WORKFORCE_SOURCE` | `public/data/external_workforce.json` | Source JSON for CMS NPPES / Census workforce baseline |

---

## Polite Harvesting Policy

NM-IBIS is a public state health resource protected by Apache `mod_qos`. Please:

- Keep delays ≥ 4 seconds and daily caps conservative when harvesting.
- Never run automated crawls or load tests against `ibis.doh.nm.gov` in CI or unit tests.
- Note that `.github/workflows/polite-harvest.yml` is intentionally gated to the upstream repository so forks do not schedule duplicate nightly crawls.

---

## Data Attribution & Disclaimer

- **Unofficial Community Tool:** NM-SIBI is an independent open-source project and is **not** affiliated with, endorsed by, or maintained by the New Mexico Department of Health (NMDOH).
- **Upstream Public Data Sources:**
  - New Mexico Department of Health — [NM-IBIS](https://ibis.doh.nm.gov/)
  - CDC — [PLACES Local Data for Better Health](https://www.cdc.gov/places/) & [CDC/ATSDR Social Vulnerability Index (SVI)](https://www.atsdr.cdc.gov/placeandhealth/svi/)
  - HRSA — [Health Professional Shortage Areas (HPSA)](https://data.hrsa.gov/topics/health-workforce/shortage-areas)
  - US EPA — [Toxics Release Inventory (TRI) / Envirofacts](https://www.epa.gov/toxics-release-inventory-tri-program)
  - CMS — [NPPES NPI Registry](https://npiregistry.cms.hhs.gov/) & US Census Bureau ACS
- Always verify critical figures for official publications or grant submissions using the built-in **Verify on Official NM-IBIS ↗** link.
