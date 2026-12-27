# AGENTS.md — NM-SIBI Engineering Guide

This guide documents the architecture, workflows, and invariants of **NM-SIBI** (*New Mexico Simple Indicator-Based Interface*) for AI coding agents and human contributors.

---

## Project Overview

NM-SIBI is an open-source, planner-friendly frontend and in-browser biostatistics workbench for New Mexico Department of Health's **NM-IBIS** (`https://ibis.doh.nm.gov/`) plus curated federal county-level datasets (CDC PLACES/SVI, HRSA HPSA, EPA TRI, CMS NPPES, US Census ACS).

It has three decoupled subsystems:

| Subsystem | Path | Stack | Role |
| :--- | :--- | :--- | :--- |
| **Web Workbench** | `src/`, `public/data/` | Vue 3, Vite 6, Chart.js, Lucide | Static SPA reading pre-compiled JSON shards + in-browser biostats |
| **Polite Harvester** | `harvester/` | Python 3.11+ stdlib, SQLite WAL (+ optional `pyarrow`) | Rate-limited NM-IBIS mirror & static shard/Parquet compiler |
| **Live Query Relay** | `relay/` | FastAPI, `httpx`, Uvicorn (+ optional GCS) | Hybrid-C allowlisted live proxy for custom IBIS-Q & external API queries |

---

## Repository Map

- `src/App.vue` — Top-level shell: 3-tab single-row header (`Query Studio`, `Indicators`, `Counties`), contextual indicator catalog sidebar, theme toggle, shareable URL state (`?tab=&ind=&fips=`), print brief, and universal verification drawer.
- `src/views/`
  - `QueryStudioView.vue` — Live custom IBIS-Q & external API query builder + reproducible R / Python / SAS / cURL codegen.
  - `ExploreMapView.vue` — 33-county interactive choropleth SVG map + state benchmark & 95% CIs.
  - `ComparePoolView.vue` — County/regional coalition pooling, Rate Ratios, Excess Events, and grant-ready summary text.
  - `TrendPolicyView.vue` — Time-series visualization and Annual Percent Change (APC) log-linear trend analysis.
  - `EquityDisparityView.vue` — Disparity forest plots across demographic stratifications.
  - `CountyProfileView.vue` — Single-county report card with worst-first rankings across all indicators.
  - `CorrelationLabView.vue` — 33-county cross-indicator scatter/correlation workbench (NM-IBIS + federal SDOH/workforce metrics).
- `src/stats/biostats.js` — Pure client-side biostatistics engine (Byar Poisson CIs, Rate Ratios, APC trend slopes, Student-t p-values, Pearson/Spearman correlations, RSE reliability checks, county pooling).
- `src/utils/`
  - `ibisVerify.js` — Official NM-IBIS URL builders and UTF-8 BOM CSV export utilities.
  - `queryCodegen.js` — IBIS-Q parameter normalization and R / Python / SAS / cURL snippet generators.
  - `externalSources.js` — External federal API definitions, relay URL builders, and code generators.
  - `theme.js` — Light/dark theme state and chart palette tokens.
- `src/components/` — `VerifyIbisDrawer.vue` (official NM-IBIS provenance drawer), `InfoTip.vue`.
- `harvester/`
  - `db.py` — SQLite WAL schema (`data/nm_sibi.sqlite3`).
  - `parsers.py` — NM-IBIS catalog & indicator/IBIS-Q HTML parsers, `mod_qos` detection, UTF-8/Latin-1 decoding.
  - `sync_catalog.py` — Fetches master indicator catalog (1 request) and populates SQLite queue.
  - `crawl_polite.py` / `daemon.py` — Polite rate-limited crawlers with jitter, daily caps, auto-backoff, and `ETag`/`Last-Modified`.
  - `ibisq_catalog.py`, `ibisq_schema.py`, `ibisq_harvester.py`, `check_updates.py` — Layer-2 IBIS-Q schema indexer and weekly freshness sentinel.
  - `backfill_broken_l1.py` — Polite IBIS-Q fallback backfill for Layer-1 indicators whose upstream `/indicator/view/*.html` pages truncate at 24 KB.
  - `build_web_shards.py`, `build_parquet.py`, `build_external_matrix.py` — Compilers that produce `public/data/*.json` and optional `data/parquet/*.parquet`.
- `relay/`
  - `app.py` — FastAPI live relay (`GET /api/health`, `GET /api/query`, `GET /api/external`, freshness cron).
  - `external.py` — Validated external federal API executors (with BYOK header passthrough, never logged/stored).
  - `Dockerfile`, `cloudbuild.yaml`, `requirements.txt` — Cloud Run packaging.
- `tests/` — Vitest (`biostats.test.js`, `codegen.test.js`, `ui.test.js`) and Pytest (`test_harvester.py`, `test_relay.py`).
- `e2e/nm-sibi.spec.js` — Playwright desktop + mobile browser verification.

---

## Common Commands

```bash
# Frontend dev & build
npm install
npm run dev                  # Vite dev server on :5173 (proxies /api -> :8080)
npm run build                # Production build -> dist/

# Tests (run after any relevant change)
npm test -- --run            # Vitest unit & Vue component tests
pytest -q                    # Python harvester & relay tests (offline)
npm run test:e2e             # Playwright E2E against built dist/ (requires Chromium)

# Optional local relay
uvicorn relay.app:app --host 127.0.0.1 --port 8080 --reload

# Optional harvester steps
python3 harvester/sync_catalog.py
python3 harvester/crawl_polite.py --limit 50 --delay 4.0
python3 harvester/build_web_shards.py
```

---

## Engineering Rules & Invariants

### 1. Upstream Politeness & Offline Testing
- **Never hit `ibis.doh.nm.gov` or live external APIs in tests.** All Vitest, Pytest, and Playwright tests must remain 100% offline using fixtures or committed `public/data/` shards.
- Preserve polite crawling protections in `harvester/` and `relay/app.py`: jittered delays, `mod_qos` detection (`MOD_QOS_BLOCKED`), `MAX_CONCURRENT_UPSTREAM`, `DAILY_UPSTREAM_CAP`, `IP_HOURLY_MISS_CAP`, singleflight deduplication, and circuit breaker cooldown.
- Keep `.github/workflows/polite-harvest.yml` gated to the upstream repository so forks never run scheduled crawls automatically.

### 2. Biostatistics Accuracy & Provenance
- Any change to statistical formulas in `src/stats/biostats.js` must be accompanied by unit tests in `tests/biostats.test.js` checked against authoritative reference outputs (SciPy / R).
- Preserve official NM-IBIS provenance everywhere: every indicator/query view must link back to the exact `ibis.doh.nm.gov` URL via `VerifyIbisDrawer` and include `official_ibis_url` in exported CSVs.
- Keep UTF-8 BOM (`\uFEFF`) on CSV exports so Excel displays New Mexico county names like `Doña Ana` properly.

### 3. UI & Layout Contracts (Enforced by Playwright E2E)
- Top bar (`.top-bar`) must stay single-row (`height <= 64px`) with 3 top-level tabs (`Query Studio`, `Indicators`, `Counties`), defaulting to `Query Studio` with no sidebar visible.
- County choropleth (`[data-testid="nm-choropleth-svg"]`) must render a valid numeric `viewBox` and all 33 New Mexico counties (`g[data-fips]`).
- Preserve backwards-compatible deep-link query params (`?tab=map|compare|trend|equity|profile|correlate|studio|indicators|counties`, `&ind=`, `&fips=35xxx`).
- Maintain mobile responsiveness (no horizontal overflow at 375px width).

### 4. Relay Security & Config Hygiene
- `relay/app.py` must strictly validate `path` against `public/data/ibisq_schemas.json` (`ALLOWLIST`), validate FIPS/year/filter tokens with regexes, enforce `MAX_HTML_BYTES`, and never log user-supplied BYOK API keys (`X-Api-Key`, `X-Api-Email`).
- Never hardcode personal emails, private repo paths, or secrets in code, docs, or configs. Use environment variables (e.g., `CORS_ALLOW_ORIGINS`, `NM_SIBI_AUTO_DEPLOY`, `NM_SIBI_FIREBASE_PROJECT`, `NM_SIBI_GEO_SOURCE`, `NM_SIBI_WORKFORCE_SOURCE`, `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH`).
- Keep `auto_deploy_hosting` in `harvester/daemon.py` strictly opt-in (`--auto-deploy` or `NM_SIBI_AUTO_DEPLOY=1`).

### 5. Generated Data & Git Hygiene
- `public/data/` contains compiled static shards intended to be committed so `npm run dev` works out of the box. Do not hand-edit generated JSON shards; regenerate via `harvester/` scripts.
- Runtime state (`data/*.sqlite*`, `data/parquet/`, `data/relay_cache/`, `data/harvester_status.json`, `data/rate_limit_calibration.json`) must stay gitignored.
