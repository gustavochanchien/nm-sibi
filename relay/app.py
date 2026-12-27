"""
NM-SIBI Live Query Relay (Hybrid C Architecture)
Single-instance async FastAPI service for Google Cloud Run (maxInstances=1, concurrency=80)
with Firebase Hosting CDN-friendly canonical GET /api/query, GCS gzipped JSON cache,
singleflight deduplication, polite mod_qos semaphore + fail-fast queue, circuit breaker,
stale-while-revalidate outage fallback, and weekly freshness epoch checks.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "harvester") not in sys.path:
    sys.path.insert(0, str(ROOT / "harvester"))

from parsers import decode_ibis_html, parse_view_html  # noqa: E402
from relay.external import execute_external_query, validate_external_request  # noqa: E402

# ── Configuration ──
IBIS_BASE = "https://ibis.doh.nm.gov/"
UA = os.environ.get(
    "NM_SIBI_UA",
    "NM-SIBI-LiveRelay/1.0 (+https://github.com/gustavochanchien/nm-sibi; open-source civic data mirror)",
)
DEFAULT_CORS_ORIGINS = [
    "https://nm-sibi.web.app",
    "https://nm-sibi.firebaseapp.com",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:4173",
    "http://localhost:4173",
]
CORS_ALLOW_ORIGINS = [
    o.strip()
    for o in os.environ.get("CORS_ALLOW_ORIGINS", "").split(",")
    if o.strip()
] or DEFAULT_CORS_ORIGINS
CACHE_BUCKET = os.environ.get("CACHE_BUCKET", "").strip()
LOCAL_CACHE_DIR = Path(os.environ.get("LOCAL_CACHE_DIR", str(ROOT / "data" / "relay_cache")))
MAX_CONCURRENT_UPSTREAM = int(os.environ.get("MAX_CONCURRENT_UPSTREAM", "2"))
MAX_QUEUE_WAITERS = int(os.environ.get("MAX_QUEUE_WAITERS", "2"))
DAILY_UPSTREAM_CAP = int(os.environ.get("DAILY_UPSTREAM_CAP", "250"))
IP_HOURLY_MISS_CAP = int(os.environ.get("IP_HOURLY_MISS_CAP", "15"))
UPSTREAM_DEADLINE_S = float(os.environ.get("UPSTREAM_DEADLINE_S", "46.0"))
CACHE_TTL_OK_S = int(os.environ.get("CACHE_TTL_OK_S", str(7 * 86400)))
CACHE_TTL_EMPTY_S = int(os.environ.get("CACHE_TTL_EMPTY_S", "1800"))
CIRCUIT_COOLDOWN_S = int(os.environ.get("CIRCUIT_COOLDOWN_S", "300"))
MAX_HTML_BYTES = 5 * 1024 * 1024  # 5 MB upstream safety cap
CRON_SECRET = os.environ.get("CRON_SECRET", "").strip()

VALID_CNTY_CODES = {
    "1", "3", "5", "6", "7", "9", "11", "13", "15", "17", "19", "21", "23", "25", "27",
    "28", "29", "31", "33", "35", "37", "39", "41", "43", "45", "47", "49", "51", "53",
    "55", "57", "59", "61",
}
CNTY_CODE_TO_FIPS = {k: f"35{int(k):03d}" for k in VALID_CNTY_CODES}
ALLOWED_GEO_MODES = {"GeoCnty", "GeoRegion", "GeoUrbanRur", "GeoSarea", "GeoState"}
ALLOWED_ROW_COL_RE = re.compile(r"^[A-Za-z0-9_]{1,40}$")
ALLOWED_TOKEN_RE = re.compile(r"^[A-Za-z0-9._-]{1,48}$")

# ── Load Strict Builder Allowlist from Compiled Schema Catalog ──
SCHEMA_FILE = Path(os.environ.get("SCHEMA_FILE", str(ROOT / "public" / "data" / "ibisq_schemas.json")))
ALLOWLIST: dict[str, dict[str, Any]] = {}
MODULES_META: dict[str, dict[str, Any]] = {}


def load_allowlist() -> None:
    if not SCHEMA_FILE.exists():
        return
    data = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    for m in data.get("modules", []):
        MODULES_META[m["key"]] = m
    for b in data.get("builders", []):
        ALLOWLIST[b["path"]] = b


load_allowlist()


# ── Storage Abstraction (GCS in Cloud Run, Local Disk in Dev) ──
class CacheStore:
    def __init__(self, bucket_name: str, local_dir: Path):
        self.bucket_name = bucket_name
        self.local_dir = local_dir
        self._bucket = None
        if bucket_name:
            from google.cloud import storage

            client = storage.Client()
            self._bucket = client.bucket(bucket_name)
        else:
            self.local_dir.mkdir(parents=True, exist_ok=True)

    def _local_path(self, key: str) -> Path:
        p = self.local_dir / key
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def get_json(self, key: str) -> dict | None:
        try:
            if self._bucket is not None:
                blob = self._bucket.blob(key)
                if not blob.exists():
                    return None
                raw = blob.download_as_bytes()
            else:
                p = self._local_path(key)
                if not p.exists():
                    return None
                raw = p.read_bytes()
            if key.endswith(".gz"):
                raw = gzip.decompress(raw)
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return None

    def put_json(self, key: str, payload: dict) -> None:
        raw = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("utf-8")
        if key.endswith(".gz"):
            raw = gzip.compress(raw, compresslevel=6)
        if self._bucket is not None:
            blob = self._bucket.blob(key)
            blob.upload_from_string(
                raw,
                content_type="application/gzip" if key.endswith(".gz") else "application/json",
            )
        else:
            p = self._local_path(key)
            tmp = p.with_suffix(p.suffix + ".tmp")
            tmp.write_bytes(raw)
            tmp.replace(p)


cache_store = CacheStore(CACHE_BUCKET, LOCAL_CACHE_DIR)


# ── Single-Instance Coordination State (100% Exact on maxInstances=1) ──
_upstream_sem = asyncio.Semaphore(MAX_CONCURRENT_UPSTREAM)
_waiting_count = 0
_inflight: dict[str, asyncio.Future] = {}
_circuit_open_until: float = 0.0
_daily_key: str = dt.date.today().isoformat()
_daily_misses: int = 0
_ip_salt: str = secrets.token_hex(16)
_ip_misses: dict[str, list[float]] = {}
_epochs_cache: tuple[float, dict[str, str]] = (0.0, {})


def get_module_epochs() -> dict[str, str]:
    global _epochs_cache
    now = time.monotonic()
    if now - _epochs_cache[0] < 300 and _epochs_cache[1]:
        return _epochs_cache[1]
    data = cache_store.get_json("meta/epochs.json")
    if isinstance(data, dict) and data:
        _epochs_cache = (now, data)
        return data
    default_ep = {mk: "v1" for mk in MODULES_META} or {"default": "v1"}
    _epochs_cache = (now, default_ep)
    return default_ep


def _maybe_rollover_day() -> None:
    global _daily_key, _daily_misses, _ip_salt, _ip_misses
    today = dt.date.today().isoformat()
    if today != _daily_key:
        _daily_key = today
        _daily_misses = 0
        _ip_salt = secrets.token_hex(16)
        _ip_misses.clear()


def client_ip_hash(request: Request) -> str:
    _maybe_rollover_day()
    xff = request.headers.get("x-forwarded-for", "")
    raw_ip = xff.split(",")[0].strip() if xff else (request.client.host if request.client else "unknown")
    return hashlib.sha256(f"{_ip_salt}:{raw_ip}".encode()).hexdigest()[:16]


def check_and_record_ip_miss(ip_h: str) -> bool:
    now = time.time()
    cutoff = now - 3600.0
    hist = [t for t in _ip_misses.get(ip_h, []) if t > cutoff]
    if len(hist) >= IP_HOURLY_MISS_CAP:
        _ip_misses[ip_h] = hist
        return False
    hist.append(now)
    _ip_misses[ip_h] = hist
    return True


def parse_end_year(val: str) -> int | None:
    ms = re.findall(r"(?:19|20)\d{2}", val)
    return int(ms[-1]) if ms else None


def normalize_and_validate_query(
    path: str,
    geo: str,
    cnty: str,
    ydim: str,
    years: str,
    row: str,
    col: str,
    filters: list[str],
) -> tuple[dict, list[tuple[str, str]], str]:
    """
    Validate against strict builder allowlist, enforce >=2000 years and combinatorial
    cell-cardinality ceiling (<=1,500 cells), and return canonical POST params + cache hash.
    """
    builder = ALLOWLIST.get(path)
    if not builder:
        raise HTTPException(status_code=400, detail=f"Unknown or unsupported NM-IBIS builder path: {path}")

    if geo not in ALLOWED_GEO_MODES:
        raise HTTPException(status_code=400, detail=f"Invalid geography proxy: {geo}")

    if not ALLOWED_ROW_COL_RE.match(ydim):
        raise HTTPException(status_code=400, detail="Invalid year dimension")
    if row and not ALLOWED_ROW_COL_RE.match(row):
        raise HTTPException(status_code=400, detail="Invalid row dimension")
    if col and col != "None" and not ALLOWED_ROW_COL_RE.match(col):
        raise HTTPException(status_code=400, detail="Invalid column dimension")

    # Canonical county codes (0 or all 33 -> canonical empty list = All 33 Counties)
    cnty_list = sorted({c.strip() for c in cnty.split(",") if c.strip()}, key=lambda x: int(x) if x.isdigit() else 999)
    for c in cnty_list:
        if c not in VALID_CNTY_CODES:
            raise HTTPException(status_code=400, detail=f"Invalid NM county code: {c}")
    if len(cnty_list) >= 33:
        cnty_list = []

    # Canonical years (>= 2000 strictly enforced)
    year_list = sorted(
        {y.strip() for y in years.split(",") if y.strip()},
        key=lambda y: (parse_end_year(y) or 0, y),
        reverse=True,
    )
    if len(year_list) > 26:
        raise HTTPException(status_code=400, detail="Too many year values requested (max 26).")
    for y in year_list:
        if not ALLOWED_TOKEN_RE.match(y):
            raise HTTPException(status_code=400, detail=f"Invalid year token: {y}")
        ey = parse_end_year(y)
        if ey is not None and ey < 2000:
            raise HTTPException(status_code=400, detail=f"Pre-2000 years are excluded by policy ({y}).")

    # Optional demographic filters (format: DimName:Val)
    demo_pairs: list[tuple[str, str]] = []
    for raw_f in filters[:20]:
        if ":" not in raw_f:
            continue
        dk, dv = raw_f.split(":", 1)
        dk, dv = dk.strip(), dv.strip()
        if not ALLOWED_ROW_COL_RE.match(dk) or not ALLOWED_TOKEN_RE.match(dv):
            raise HTTPException(status_code=400, detail=f"Invalid filter token: {raw_f}")
        if dk in ("_ChartName", "_MapName", "GeoProxy", "YearProxy"):
            continue
        demo_pairs.append((dk, dv))
    demo_pairs = sorted(set(demo_pairs))

    # Combinatorial SAS bomb protection (before touching NMDOH!)
    if geo == "GeoSarea":
        if len(year_list) > 10:
            raise HTTPException(
                status_code=400,
                detail="Small Area (108-zone) queries are limited to ≤ 10 years to protect NMDOH SAS capacity.",
            )
        if col not in ("", "None", "YearProxy", ydim, "Sex"):
            raise HTTPException(
                status_code=400,
                detail="Small Area queries cannot be cross-tabbed with high-cardinality demographic columns.",
            )

    est_rows = 108 if geo == "GeoSarea" else (len(cnty_list) or 33 if geo == "GeoCnty" else 5)
    est_cols = max(1, len(year_list)) if col in ("YearProxy", ydim) else (1 if col in ("", "None") else 10)
    if est_rows * est_cols > 1500:
        raise HTTPException(
            status_code=400,
            detail=f"Estimated query grid (~{est_rows * est_cols} cells) exceeds the 1,500-cell polite relay limit. Narrow years or use the Python/R/SAS script.",
        )

    # Build canonical ordered POST params
    params: list[tuple[str, str]] = []
    if geo == "GeoState":
        params.append(("GeoProxy", "GeoState"))
        params.append(("GeoState", "1"))
    else:
        params.append(("GeoProxy", geo))
        if geo == "GeoCnty":
            for c in cnty_list:
                params.append(("GeoCnty", c))

    if year_list:
        params.append(("YearProxy", ydim))
        for y in year_list:
            params.append((ydim, y))

    for dk, dv in demo_pairs:
        params.append((dk, dv))

    if row:
        params.append(("_CategoryGroupByDimensionName", row))
    if col and col != "None" and col != row:
        params.append(("_SeriesGroupByDimensionName", col))

    params.append(("_ChartName", "None"))
    params.append(("_MapName", "None"))

    canonical_str = f"{path}|" + "&".join(f"{k}={v}" for k, v in params)
    query_hash = hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()[:32]
    return builder, params, query_hash


async def execute_upstream_ibisq(builder: dict, params: list[tuple[str, str]]) -> dict:
    """
    Execute polite 3-step JSESSIONID IBIS-Q query with zero double-fetch (inspecting
    Step 2 redirect cleanly), strict 48s total deadline, and 5 MB HTML read cap.
    """
    headers = {"User-Agent": UA}
    timeout = httpx.Timeout(connect=10.0, read=24.0, write=10.0, pool=10.0)

    async with httpx.AsyncClient(headers=headers, timeout=timeout, follow_redirects=False) as client:
        # Step 1: Initialize fresh JSESSIONID session cookie
        r1 = await client.get(builder["builder_url"])
        if r1.status_code in (429, 503):
            return {"upstream_status": r1.status_code, "parse_status": "MOD_QOS_BLOCKED"}
        if r1.status_code >= 400:
            return {"upstream_status": r1.status_code, "parse_status": "UPSTREAM_ERROR"}

        # Auto-include required default checked measure radio/checkbox inputs (e.g. BRFSS/YRRS)
        submit_params = list(params)
        existing_keys = {k for k, _ in submit_params}
        b_html = decode_ibis_html(r1.content, r1.headers.get("content-type", ""))
        form_m = re.search(r'<form\b[^>]*id=["\']form["\'][^>]*>(.*?)</form>', b_html, re.S | re.I)
        form_html = form_m.group(1) if form_m else ""
        default_extras: list[tuple[str, str]] = []
        for tag in re.findall(r"<input\b[^>]*>", form_html, re.I):
            if not re.search(r"\bchecked\b", tag, re.I):
                continue
            nm = re.search(r'name=["\']([^"\']+)["\']', tag, re.I)
            vm = re.search(r'value=["\']([^"\']+)["\']', tag, re.I)
            if not (nm and vm):
                continue
            k, v = nm.group(1).strip(), vm.group(1).strip()
            if not k or not v or k in existing_keys:
                continue
            if k in ("GeoProxy", "YearProxy") or k.startswith(("Geo", "Year", "siteMenu", "expandable")):
                continue
            if (k, v) not in default_extras:
                default_extras.append((k, v))
        if default_extras:
            submit_params = default_extras + submit_params

        # Step 2: Submit form params (do NOT auto-follow redirects to prevent double-fetch!)
        encoded_body = urlencode(submit_params).encode("utf-8")
        r2 = await client.post(
            builder["submit_url"],
            content=encoded_body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if r2.status_code in (429, 503):
            return {"upstream_status": r2.status_code, "parse_status": "MOD_QOS_BLOCKED"}

        # Check if Step 2 already returned results inline vs. redirecting/needing Step 3
        res_resp = None
        if r2.status_code == 200 and b"DataViz.records" in r2.content[:250_000]:
            res_resp = r2
        else:
            # Step 3: Fetch results HTML once using the exact session cookie
            target_url = builder["result_url"]
            if r2.status_code in (301, 302, 303, 307) and r2.headers.get("location"):
                loc = r2.headers["location"]
                if loc.startswith(IBIS_BASE) or loc.startswith("/"):
                    target_url = loc if loc.startswith("http") else IBIS_BASE.rstrip("/") + loc
            r3 = await client.get(target_url, follow_redirects=True)
            if r3.status_code in (429, 503):
                return {"upstream_status": r3.status_code, "parse_status": "MOD_QOS_BLOCKED"}
            if r3.status_code >= 400:
                return {"upstream_status": r3.status_code, "parse_status": "UPSTREAM_ERROR"}
            res_resp = r3

        raw_bytes = res_resp.content
        if len(raw_bytes) > MAX_HTML_BYTES:
            return {"upstream_status": 413, "parse_status": "OVERSIZED_RESPONSE"}

        html_text = decode_ibis_html(raw_bytes, res_resp.headers.get("content-type", ""))
        parsed = parse_view_html(
            html_text,
            module_key=builder.get("module", ""),
            builder_path=builder.get("path", ""),
        )

        # Normalize FIPS on GeoCnty records
        clean_records = []
        for r in parsed["records"]:
            fips = None
            for code_field in (r["category_code"], r["series_code"]):
                m = re.match(r"GeoCnty\.(\d+)", str(code_field or ""))
                if m and m.group(1) in CNTY_CODE_TO_FIPS:
                    fips = CNTY_CODE_TO_FIPS[m.group(1)]
                    break
            clean_records.append({
                "category_code": r["category_code"],
                "category_title": r["category_title"],
                "series_code": r["series_code"],
                "series_title": r["series_title"],
                "constant_title": r["constant_title"],
                "fips": fips,
                "value": r["measure_value"],
                "value_title": r["measure_title"],
                "lcl": r["lcl"],
                "ucl": r["ucl"],
                "numerator": r["numerator"],
                "denominator": r["denominator"],
                "attr": r["value_attr"],
                "note": r["note"],
                "suppression_state": r["suppression_state"],
            })

        return {
            "upstream_status": res_resp.status_code,
            "parse_status": parsed["parse_status"],
            "view_title": parsed["view_title"] or builder.get("title", ""),
            "measure_title": parsed["measure_title"],
            "measure_type": parsed["measure_type"],
            "rate_base": parsed["rate_base"],
            "data_notes": parsed["data_notes"],
            "records": clean_records,
        }


# ── FastAPI App ──
app = FastAPI(title="NM-SIBI Live Query Relay (Hybrid C)", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOW_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-Api-Key", "X-Api-Email", "X-Cron-Secret"],
)


@app.get("/api/health")
async def health():
    _maybe_rollover_day()
    now = time.time()
    return {
        "ok": True,
        "builders_allowlisted": len(ALLOWLIST),
        "cache_backend": f"gcs:{CACHE_BUCKET}" if CACHE_BUCKET else "local_disk",
        "daily_upstream_misses": _daily_misses,
        "daily_upstream_cap": DAILY_UPSTREAM_CAP,
        "inflight_queries": len(_inflight),
        "circuit_open_seconds": max(0, int(_circuit_open_until - now)),
    }


@app.get("/api/query")
async def run_query(
    request: Request,
    response: Response,
    path: str = Query(..., description="Allowlisted NM-IBIS builder path"),
    geo: str = Query("GeoCnty"),
    cnty: str = Query(""),
    ydim: str = Query("Year"),
    years: str = Query(""),
    row: str = Query("GeoProxy"),
    col: str = Query("YearProxy"),
    f: list[str] = Query(default=[]),
):
    global _waiting_count, _circuit_open_until, _daily_misses

    _maybe_rollover_day()
    builder, params, query_hash = normalize_and_validate_query(
        path=path, geo=geo, cnty=cnty, ydim=ydim, years=years, row=row, col=col, filters=f
    )
    epochs = await asyncio.to_thread(get_module_epochs)
    mod_epoch = epochs.get(builder["module"], "v1")
    cache_key = f"cache/{builder['module']}/{mod_epoch}_{query_hash}.json.gz"
    fallback_key = f"cache/{builder['module']}/latest_{query_hash}.json.gz"

    # L2 Check: GCS / Local Cache Hit
    cached = await asyncio.to_thread(cache_store.get_json, cache_key)
    if cached:
        age_s = time.time() - float(cached.get("fetched_epoch_s", 0))
        ttl = CACHE_TTL_EMPTY_S if cached.get("parse_status") == "VALID_EMPTY" else CACHE_TTL_OK_S
        if age_s < ttl:
            max_cdn = 1800 if cached.get("parse_status") == "VALID_EMPTY" else CACHE_TTL_OK_S
            response.headers["Cache-Control"] = f"public, max-age=300, s-maxage={max_cdn}, stale-while-revalidate=86400"
            return {**cached, "cache_status": "HIT"}

    # Circuit Breaker / Daily Budget Check -> Serve STALE cache if available before failing over!
    now = time.time()
    stale = cached or await asyncio.to_thread(cache_store.get_json, fallback_key)
    if now < _circuit_open_until:
        if stale:
            response.headers["Cache-Control"] = "public, max-age=60"
            return {**stale, "cache_status": "STALE", "stale_reason": "NM-IBIS cooling down (mod_qos protection)"}
        retry_s = max(15, int(_circuit_open_until - now))
        raise HTTPException(
            status_code=503,
            detail="NM-IBIS upstream is temporarily rate-limiting requests. Use the Python/R/SAS script or try again shortly.",
            headers={"Retry-After": str(retry_s)},
        )

    if _daily_misses >= DAILY_UPSTREAM_CAP:
        if stale:
            response.headers["Cache-Control"] = "public, max-age=300"
            return {**stale, "cache_status": "STALE", "stale_reason": "Daily polite NMDOH query cap reached"}
        raise HTTPException(
            status_code=503,
            detail="NM-SIBI reached its polite daily live-query limit to protect NMDOH servers. Copy the generated Python/R/SAS script or open official NM-IBIS directly.",
            headers={"Retry-After": "3600"},
        )

    # Singleflight Deduplication (attach to identical in-flight query without burning IP quota!)
    existing_fut = _inflight.get(cache_key)
    if existing_fut is not None:
        result = await asyncio.shield(existing_fut)
        response.headers["Cache-Control"] = "public, max-age=300, s-maxage=86400"
        return {**result, "cache_status": "COALESCED"}

    # Per-IP-Hash Miss Rate Limit
    ip_h = client_ip_hash(request)
    if not check_and_record_ip_miss(ip_h):
        if stale:
            return {**stale, "cache_status": "STALE", "stale_reason": "Hourly live-query quota reached"}
        raise HTTPException(
            status_code=429,
            detail=f"You reached the {IP_HOURLY_MISS_CAP} uncached live queries/hour limit. Cached queries remain unlimited, or use the Python/R/SAS scripts.",
            headers={"Retry-After": "900"},
        )

    # Fail-Fast Admission Control (avoid 60s Firebase Hosting 504 timeouts!)
    if _upstream_sem.locked() and _waiting_count >= MAX_QUEUE_WAITERS:
        if stale:
            return {**stale, "cache_status": "STALE", "stale_reason": "Live relay queue busy"}
        raise HTTPException(
            status_code=503,
            detail="Live NM-IBIS relay queue is currently busy. Retry in 15 seconds or copy the generated script.",
            headers={"Retry-After": "15"},
        )

    loop = asyncio.get_running_loop()
    fut: asyncio.Future = loop.create_future()
    _inflight[cache_key] = fut
    _waiting_count += 1
    acquired = False
    try:
        async with _upstream_sem:
            acquired = True
            _waiting_count = max(0, _waiting_count - 1)
            _daily_misses += 1
            up = await asyncio.wait_for(
                execute_upstream_ibisq(builder, params),
                timeout=UPSTREAM_DEADLINE_S,
            )

        pstatus = up.get("parse_status", "PARSE_ERROR")
        if pstatus == "MOD_QOS_BLOCKED":
            _circuit_open_until = time.time() + CIRCUIT_COOLDOWN_S
            if stale:
                out = {**stale, "cache_status": "STALE", "stale_reason": "NM-IBIS mod_qos throttle"}
                if not fut.done():
                    fut.set_result(out)
                return out
            raise HTTPException(
                status_code=503,
                detail="NM-IBIS temporarily throttled live queries (mod_qos). Try again in 5 minutes or use the generated Python/R/SAS script.",
                headers={"Retry-After": str(CIRCUIT_COOLDOWN_S)},
            )

        if pstatus not in ("OK", "VALID_EMPTY"):
            if stale:
                out = {**stale, "cache_status": "STALE", "stale_reason": f"Upstream returned {pstatus}"}
                if not fut.done():
                    fut.set_result(out)
                return out
            raise HTTPException(
                status_code=502,
                detail=f"NM-IBIS did not return a parseable result table ({pstatus}). Try narrowing parameters or opening the official NM-IBIS builder.",
            )

        payload = {
            "builder_path": builder["path"],
            "module": builder["module"],
            "title": builder["title"],
            "official_builder_url": builder["builder_url"],
            "parse_status": pstatus,
            "view_title": up["view_title"],
            "measure_title": up["measure_title"],
            "measure_type": up["measure_type"],
            "rate_base": up["rate_base"],
            "data_notes": up["data_notes"],
            "record_count": len(up["records"]),
            "records": up["records"],
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "fetched_epoch_s": time.time(),
            "module_epoch": mod_epoch,
            "query_hash": query_hash,
        }

        # Persist ONLY valid OK / VALID_EMPTY results (NEVER cache errors!)
        await asyncio.to_thread(cache_store.put_json, cache_key, payload)
        if pstatus == "OK":
            await asyncio.to_thread(cache_store.put_json, fallback_key, payload)

        if not fut.done():
            fut.set_result(payload)

        max_cdn = CACHE_TTL_EMPTY_S if pstatus == "VALID_EMPTY" else CACHE_TTL_OK_S
        response.headers["Cache-Control"] = f"public, max-age=300, s-maxage={max_cdn}, stale-while-revalidate=86400"
        return {**payload, "cache_status": "MISS"}

    except asyncio.TimeoutError:
        if stale:
            out = {**stale, "cache_status": "STALE", "stale_reason": "NM-IBIS query exceeded 46s deadline"}
            if not fut.done():
                fut.set_result(out)
            return out
        err = HTTPException(
            status_code=504,
            detail="NM-IBIS SAS query exceeded 46s deadline. Narrow years/dimensions or run the generated Python/R/SAS script locally.",
        )
        if not fut.done():
            fut.set_exception(err)
        raise err
    except HTTPException as exc:
        if not fut.done():
            fut.set_exception(exc)
        raise
    except Exception as exc:
        err = HTTPException(status_code=502, detail=f"Upstream relay error: {str(exc)[:180]}")
        if not fut.done():
            fut.set_exception(err)
        raise err
    finally:
        if not acquired:
            _waiting_count = max(0, _waiting_count - 1)
        _inflight.pop(cache_key, None)


@app.get("/api/external/query")
async def run_external_query(
    request: Request,
    response: Response,
    source: str = Query(..., description="External database: census | cdc_places | cdc_svi | hrsa | epa"),
    metric: str = Query(..., description="Allowlisted external metric code"),
    years: str = Query("", description="Comma-separated years (for Census / EPA AQS)"),
    cnty: str = Query("", description="Optional comma-separated NM county FIPS or codes"),
    value_type: str = Query("age_adj", description="Optional value type (age_adj | crude for CDC PLACES)"),
):
    spec = validate_external_request(
        source=source, metric=metric, years=years, cnty=cnty, value_type=value_type
    )
    canonical = json.dumps(spec, sort_keys=True, separators=(",", ":"))
    qhash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
    cache_key = f"cache/ext/{spec['source']}/{qhash}.json.gz"

    cached = await asyncio.to_thread(cache_store.get_json, cache_key)
    if cached:
        age_s = time.time() - float(cached.get("fetched_epoch_s", 0))
        ttl = CACHE_TTL_EMPTY_S if cached.get("parse_status") == "VALID_EMPTY" else CACHE_TTL_OK_S
        if age_s < ttl:
            max_cdn = 1800 if cached.get("parse_status") == "VALID_EMPTY" else CACHE_TTL_OK_S
            response.headers["Cache-Control"] = f"public, max-age=300, s-maxage={max_cdn}, stale-while-revalidate=86400"
            return {**cached, "cache_status": "HIT"}

    # Read optional BYOK credentials strictly from headers (never cached, never logged)
    api_key = request.headers.get("x-api-key", "")
    api_email = request.headers.get("x-api-email", "")

    up = await asyncio.wait_for(
        execute_external_query(spec, api_key=api_key, api_email=api_email),
        timeout=UPSTREAM_DEADLINE_S,
    )
    payload = {
        **up,
        "record_count": len(up.get("records", [])),
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "fetched_epoch_s": time.time(),
        "query_hash": qhash,
    }
    if payload["parse_status"] in ("OK", "VALID_EMPTY"):
        await asyncio.to_thread(cache_store.put_json, cache_key, payload)

    max_cdn = CACHE_TTL_EMPTY_S if payload["parse_status"] == "VALID_EMPTY" else CACHE_TTL_OK_S
    response.headers["Cache-Control"] = f"public, max-age=300, s-maxage={max_cdn}, stale-while-revalidate=86400"
    return {**payload, "cache_status": "MISS"}


@app.post("/internal/check-freshness")
async def internal_check_freshness(request: Request):
    """
    Weekly Cloud Scheduler endpoint: inspects 1 canary builder per module (12 GETs)
    and bumps GCS meta/epochs.json ONLY for modules whose max_year changed.
    """
    if CRON_SECRET and request.headers.get("x-cron-secret") != CRON_SECRET:
        raise HTTPException(status_code=403, detail="Unauthorized freshness trigger")

    global _epochs_cache
    epochs = dict(get_module_epochs())
    today_tag = dt.date.today().isoformat()
    bumped = []

    async with httpx.AsyncClient(headers={"User-Agent": UA}, timeout=20.0) as client:
        for mk, meta in MODULES_META.items():
            # Pick first allowlisted builder for module
            cand = next((b for b in ALLOWLIST.values() if b["module"] == mk), None)
            if not cand:
                continue
            try:
                r = await client.get(cand["builder_url"])
                if r.status_code != 200:
                    continue
                html_text = decode_ibis_html(r.content, r.headers.get("content-type", ""))
                yrs = sorted({int(y) for y in re.findall(r'value=["\'](20\d{2})["\']', html_text)})
                live_max = str(yrs[-1]) if yrs else ""
                prev_tag = epochs.get(mk, "v1")
                if live_max and live_max not in prev_tag:
                    epochs[mk] = f"{today_tag}_y{live_max}"
                    bumped.append({"module": mk, "max_year": live_max, "new_epoch": epochs[mk]})
            except Exception:
                continue
            await asyncio.sleep(1.0)

    cache_store.put_json("meta/epochs.json", epochs)
    _epochs_cache = (time.monotonic(), epochs)
    return {"ok": True, "checked_modules": len(MODULES_META), "bumped": bumped, "epochs": epochs}
