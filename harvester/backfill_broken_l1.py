#!/usr/bin/env python3
"""
Polite IBIS-Q fallback backfill for Layer-1 NM-IBIS indicators whose
`/indicator/view/*.html` pages truncate upstream at 24,576 bytes on ibis.doh.nm.gov.

Queries each indicator's exact matching Layer-2 IBIS-Q builder (County, Year trend,
and Race/Ethnicity when supported), stores normalized observations in SQLite with
official IBIS-Q builder URL provenance, and respects Apache mod_qos delays.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harvester"))

from db import get_conn  # noqa: E402
from parsers import decode_ibis_html, parse_view_html, strip_html  # noqa: E402

IBIS_BASE = "https://ibis.doh.nm.gov/"
UA = os.environ.get(
    "NM_SIBI_UA",
    "NM-SIBI-OpenSource-Harvester/0.2 (+https://github.com/gustavochanchien/nm-sibi; polite IBIS-Q fallback)",
)

# Exact 1-to-1 mapping from broken Layer-1 indicators to working NM-IBIS IBIS-Q builders.
# Each entry specifies:
#   builder: IBIS-Q builder path
#   county_years: how many recent years to pool for the county map (1 = single latest year)
#   raceth_years: how many recent years to pool for Race/Ethnicity breakdown
#   unit_hint: optional measure_title fallback if IBIS-Q omits axis title
FALLBACK_BUILDERS: dict[str, dict[str, Any]] = {
    "LowBirthWt": {
        "builder": "birth/BirthCntyBrthWt/BirthWtLowVLow.html",
        "county_years": 3,
        "raceth_years": 3,
        "unit_hint": "Percentage of Live Births (<2,500g)",
    },
    "AlcoholChrHvyDrinkAdult": {
        "builder": "brfss/AlcoholChrnHvy/Crude11_.html",
        "county_years": 3,
        "raceth_years": 3,
        "unit_hint": "Percentage of Adults",
    },
    "AlcoholDrinkDriveAdult": {
        "builder": "brfss/AlcoholDrive/Crude11_.html",
        "county_years": 3,
        "raceth_years": 3,
        "unit_hint": "Percentage of Adults",
    },
    "HlthInsurBRFSS": {
        "builder": "brfss/Uninsured/Crude11_.html",
        "county_years": 3,
        "raceth_years": 3,
        "unit_hint": "Percentage of Adults Without Health Care Coverage",
    },
    "TobaccoSmokelessAdult": {
        "builder": "brfss/Smokeless/Crude11_.html",
        "county_years": 3,
        "raceth_years": 3,
        "unit_hint": "Percentage of Adults",
    },
    "AlcoholDrinkDriveYouth": {
        "builder": "yrrs/InjDroveDui/InjDroveDui.html",
        "county_years": 1,
        "raceth_years": 1,
        "unit_hint": "Percentage of High School Students",
    },
    "BingeDrinkYouth": {
        "builder": "yrrs/AlcBinge/AlcBinge.html",
        "county_years": 1,
        "raceth_years": 1,
        "unit_hint": "Percentage of High School Students",
    },
    "InjuryYouthHxForceSex": {
        "builder": "yrrs/InjForceSex/InjForceSex.html",
        "county_years": 1,
        "raceth_years": 1,
        "unit_hint": "Percentage of High School Students",
    },
    "InjuryYouthPhysDatingViol": {
        "builder": "yrrs/InjHurtDate/InjHurtDate.html",
        "county_years": 1,
        "raceth_years": 1,
        "unit_hint": "Percentage of High School Students",
    },
    "PhysicalActYouth": {
        "builder": "yrrs/PhysPA5/PhysPA5.html",
        "county_years": 1,
        "raceth_years": 1,
        "unit_hint": "Percentage of High School Students",
    },
    "PhysicalActYouthPEDaily": {
        "builder": "yrrs/PhysDlyPE/PhysDlyPE.html",
        "county_years": 1,
        "raceth_years": 1,
        "unit_hint": "Percentage of High School Students",
    },
    "PhysicalActYouthTV": {
        "builder": "yrrs/PhysTV3/PhysTV3.html",
        "county_years": 1,
        "raceth_years": 1,
        "unit_hint": "Percentage of High School Students",
    },
    "PopDemoAge5": {
        "builder": "pop/PopCnty/Pct4.html",
        "county_years": 1,
        "raceth_years": 1,
        "unit_hint": "Percentage of Total Population (Age 0-4)",
    },
    "PopDemoAge65": {
        "builder": "pop/PopCnty/Pct65.html",
        "county_years": 1,
        "raceth_years": 1,
        "unit_hint": "Percentage of Total Population (Age 65+)",
    },
    "PopDemoEduc": {
        "builder": "acs/ACSSocial/EduNoHS.html",
        "county_years": 1,
        "raceth_years": 0,
        "unit_hint": "Percentage of Adults Age 25+ (No High School Diploma)",
    },
    "PopDemoEngNoWell": {
        "builder": "acs/ACSSocial/EngNoWel.html",
        "county_years": 1,
        "raceth_years": 0,
        "unit_hint": "Percentage of Population Age 5+ (Speak English Less Than Very Well)",
    },
    "PopDemoWrkngParent": {
        "builder": "acs/ACSEconomic/PrntEmp6.html",
        "county_years": 1,
        "raceth_years": 0,
        "unit_hint": "Percentage of Children Under Age 6 With Employed Parents",
    },
}

# Related sibling sub-measure views attached to parent Indicators as extra county tabs
# (e.g. breaking "Speak English Less than Very Well" into language-group sub-measures).
SIBLING_SUBMEASURES: list[dict[str, Any]] = [
    {
        "indicator": "PopDemoEngNoWell",
        "view_name": "PopDemoEngNoWell.SpanNoEn.Cnty",
        "builder": "acs/ACSSocial/SpanNoEn.html",
        "county_years": 1,
        "unit_hint": "Percentage Age 5+ (Spanish & English < Very Well)",
    },
    {
        "indicator": "PopDemoEngNoWell",
        "view_name": "PopDemoEngNoWell.OthrNoEn.Cnty",
        "builder": "acs/ACSSocial/OthrNoEn.html",
        "county_years": 1,
        "unit_hint": "Percentage Age 5+ (Other / Indigenous & English < Very Well)",
    },
    {
        "indicator": "PopDemoEngNoWell",
        "view_name": "PopDemoEngNoWell.AsiaNoEn.Cnty",
        "builder": "acs/ACSSocial/AsiaNoEn.html",
        "county_years": 1,
        "unit_hint": "Percentage Age 5+ (Asian / Pacific Isl. & English < Very Well)",
    },
    {
        "indicator": "PopDemoEngNoWell",
        "view_name": "PopDemoEngNoWell.EuroNoEn.Cnty",
        "builder": "acs/ACSSocial/EuroNoEn.html",
        "county_years": 1,
        "unit_hint": "Percentage Age 5+ (Other Indo-European & English < Very Well)",
    },
    {
        "indicator": "LowBirthWt",
        "view_name": "LowBirthWt.VeryLow.Cnty",
        "builder": "birth/BirthCntyBrthWt/BirthWtVeryLow.html",
        "county_years": 3,
        "unit_hint": "Percentage of Live Births (<1,500g)",
    },
    {
        "indicator": "PhysicalActYouth",
        "view_name": "PhysicalActYouth.PA7.Cnty",
        "builder": "yrrs/PhysPA7/PhysPA7.html",
        "county_years": 1,
        "unit_hint": "Percentage of High School Students (Active 7 Days/Wk)",
    },
    {
        "indicator": "PhysicalActYouth",
        "view_name": "PhysicalActYouth.PA0.Cnty",
        "builder": "yrrs/PhysPA0/PhysPA0.html",
        "county_years": 1,
        "unit_hint": "Percentage of High School Students (Active 0 Days/Wk)",
    },
]


def inspect_builder_form(html_text: str) -> dict[str, Any]:
    """Parse live IBIS-Q builder form inputs (handling both <select> and checkbox years)."""
    selects: dict[str, list[tuple[str, str]]] = {}
    for name, inner in re.findall(
        r'<select[^>]*name=["\']([^"\']+)["\'][^>]*>(.*?)</select>', html_text, re.S | re.I
    ):
        opts = [
            (v.strip(), strip_html(lbl))
            for v, lbl in re.findall(r'value=["\']([^"\']+)["\'][^>]*>([^<]+)', inner)
            if v.strip()
        ]
        if opts:
            selects[name] = opts

    # Also capture checkbox/radio inputs (e.g. ACS <input name="Year" type="checkbox" value="2019">)
    checkbox_vals: dict[str, list[tuple[str, str]]] = {}
    for tag in re.findall(r"<input\b[^>]*>", html_text, re.I):
        nm = re.search(r'name=["\']([^"\']+)["\']', tag, re.I)
        vm = re.search(r'value=["\']([^"\']+)["\']', tag, re.I)
        if nm and vm:
            k, v = nm.group(1).strip(), vm.group(1).strip()
            if k and v:
                checkbox_vals.setdefault(k, [])
                if all(existing[0] != v for existing in checkbox_vals[k]):
                    checkbox_vals[k].append((v, v))

    year_dim = None
    raw_years: list[tuple[str, str]] = []
    for cand in ("Year", "Year11_All", "YearAll", "Year11_", "YearGrp", "Year3Yr", "Year5Yr"):
        if cand in selects:
            year_dim = cand
            raw_years = selects[cand]
            break
    if not year_dim:
        for k, opts in selects.items():
            if k.lower().startswith("year") and opts:
                year_dim = k
                raw_years = opts
                break
    if not year_dim:
        for cand in ("Year", "Year5Yr", "Year3Yr", "YearAll"):
            if cand in checkbox_vals:
                year_dim = cand
                raw_years = checkbox_vals[cand]
                break

    def year_num(val: str) -> int:
        ms = re.findall(r"(?:19|20)\d{2}", val)
        return int(ms[-1]) if ms else 0

    # Exclude "(no YYYY data)" placeholder entries and keep >= 2000 sorted newest-first
    valid_years: list[str] = []
    seen = set()
    for v, lbl in raw_years:
        if "no " in lbl.lower() and "data" in lbl.lower():
            continue
        yn = year_num(v)
        if yn and yn < 2000:
            continue
        if v not in seen:
            seen.add(v)
            valid_years.append(v)
    valid_years.sort(key=year_num, reverse=True)

    cat_dims = [v for v, _ in selects.get("_CategoryGroupByDimensionName", [])]
    ser_dims = [v for v, _ in selects.get("_SeriesGroupByDimensionName", [])]
    geo_proxies = [k for k in selects if k.startswith("Geo")]
    for v, _ in checkbox_vals.get("GeoProxy", []):
        if v not in geo_proxies:
            geo_proxies.append(v)

    # Capture default checked form inputs inside the main query form
    # (e.g. BRFSS/YRRS required measure radio like AlcoholChrnHvy=1, RaceType=RacEthDOH, AgeGrpProxy=Age4Cat)
    form_m = re.search(r'<form\b[^>]*id=["\']form["\'][^>]*>(.*?)</form>', html_text, re.S | re.I)
    form_html = form_m.group(1) if form_m else html_text
    default_checked: list[tuple[str, str]] = []
    for tag in re.findall(r"<input\b[^>]*>", form_html, re.I):
        if not re.search(r"\bchecked\b", tag, re.I):
            continue
        nm = re.search(r'name=["\']([^"\']+)["\']', tag, re.I)
        vm = re.search(r'value=["\']([^"\']+)["\']', tag, re.I)
        if not (nm and vm):
            continue
        k, v = nm.group(1).strip(), vm.group(1).strip()
        if not k or not v:
            continue
        if k in ("GeoProxy", "YearProxy") or k.startswith(("Geo", "Year", "siteMenu", "expandable")):
            continue
        if (k, v) not in default_checked:
            default_checked.append((k, v))

    # Check whether YearProxy input exists on the form
    has_year_proxy = ("YearProxy" in checkbox_vals) or ("YearProxy" in selects)

    return {
        "year_dim": year_dim,
        "years": valid_years,
        "has_year_proxy": has_year_proxy,
        "default_checked": default_checked,
        "cat_dims": cat_dims,
        "ser_dims": ser_dims,
        "geo_proxies": geo_proxies,
    }


def pick_dim(preferred: list[str], available: list[str]) -> str:
    for cand in preferred:
        if cand in available:
            return cand
    return preferred[0] if preferred else ""


def execute_slice(
    client: httpx.Client,
    builder_path: str,
    meta: dict[str, Any],
    geo: str,
    cat_dim: str,
    years: list[str],
    delay_step: float = 0.8,
    ser_dim: str = "",
    extra_params: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Execute one polite 3-step IBIS-Q query using a fresh session cookie."""
    builder_url = f"{IBIS_BASE}query/builder/{builder_path}"
    submit_url = f"{IBIS_BASE}query/submit/{builder_path}"
    result_url = f"{IBIS_BASE}query/result/{builder_path}"
    mod_key = builder_path.split("/")[0]

    # Step 1: Fresh session cookie
    r1 = client.get(builder_url)
    if r1.status_code in (429, 503):
        return {"status": "MOD_QOS_BLOCKED", "http": r1.status_code, "records": []}
    if r1.status_code >= 400:
        return {"status": f"HTTP_{r1.status_code}", "http": r1.status_code, "records": []}

    params: list[tuple[str, str]] = []
    for dk, dv in meta.get("default_checked") or []:
        params.append((dk, dv))

    if geo == "GeoState":
        params.append(("GeoProxy", "GeoState"))
        params.append(("GeoState", "1"))
    else:
        params.append(("GeoProxy", geo))

    for ek, ev in extra_params or []:
        params.append((ek, ev))

    ydim = meta.get("year_dim")
    if ydim and years:
        if meta.get("has_year_proxy"):
            params.append(("YearProxy", ydim))
        for y in years:
            params.append((ydim, y))

    if cat_dim:
        params.append(("_CategoryGroupByDimensionName", cat_dim))
    if ser_dim and ser_dim != cat_dim:
        params.append(("_SeriesGroupByDimensionName", ser_dim))
    params.append(("_ChartName", "None"))
    params.append(("_MapName", "None"))

    time.sleep(delay_step)
    r2 = client.post(
        submit_url,
        content=urlencode(params).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if r2.status_code in (429, 503):
        return {"status": "MOD_QOS_BLOCKED", "http": r2.status_code, "records": []}

    if r2.status_code == 200 and b"DataViz.records" in r2.content:
        res_resp = r2
    else:
        target = result_url
        if r2.status_code in (301, 302, 303, 307) and r2.headers.get("location"):
            loc = r2.headers["location"]
            if loc.startswith(IBIS_BASE) or loc.startswith("/"):
                target = loc if loc.startswith("http") else IBIS_BASE.rstrip("/") + loc
        time.sleep(delay_step)
        res_resp = client.get(target, follow_redirects=True)
        if res_resp.status_code in (429, 503):
            return {"status": "MOD_QOS_BLOCKED", "http": res_resp.status_code, "records": []}
        if res_resp.status_code >= 400:
            return {"status": f"HTTP_{res_resp.status_code}", "http": res_resp.status_code, "records": []}

    html_text = decode_ibis_html(res_resp.content, res_resp.headers.get("content-type", ""))
    parsed = parse_view_html(html_text, module_key=mod_key, builder_path=builder_path)
    return {
        "status": parsed["parse_status"],
        "http": res_resp.status_code,
        "records": parsed["records"],
        "measure_title": parsed["measure_title"],
        "rate_base": parsed["rate_base"],
        "data_notes": parsed["data_notes"],
        "builder_url": builder_url,
    }


def format_period_label(years: list[str]) -> str:
    if not years:
        return ""
    if len(years) == 1:
        return years[0]
    nums = sorted(years)
    return f"{nums[0]}-{nums[-1]}"


def find_target_view(conn, ind_name: str, dimension: str, default_suffix: str) -> str:
    """Reuse the canonical Layer-1 view_name for a dimension when present."""
    rows = conn.execute(
        "SELECT view_name FROM views WHERE indicator_name = ? AND dimension_type = ? ORDER BY LENGTH(view_name) ASC, view_name ASC",
        (ind_name, dimension),
    ).fetchall()
    if rows:
        return rows[0]["view_name"]
    return f"{ind_name}.{default_suffix}"


def store_view_records(
    conn,
    ind_name: str,
    view_name: str,
    dimension: str,
    builder_url: str,
    records: list[dict[str, Any]],
    period_label: str,
    measure_title: str,
    rate_base: int | None,
    data_notes: str,
    default_series_code: str = "",
    default_series_title: str = "",
) -> int:
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    cur = conn.cursor()

    # Ensure view row exists and points to the working official IBIS-Q builder URL
    cur.execute(
        """
        INSERT INTO views (view_name, indicator_name, dimension_type, source_url, priority, status, http_status, fetched_at, record_count)
        VALUES (?, ?, ?, ?, 1, 'done', 200, ?, ?)
        ON CONFLICT(view_name) DO UPDATE SET
            source_url=excluded.source_url,
            status='done',
            http_status=200,
            fetched_at=excluded.fetched_at,
            record_count=excluded.record_count,
            error_message=NULL
        """,
        (view_name, ind_name, dimension, builder_url, now, len(records)),
    )

    cur.execute("DELETE FROM observations WHERE view_name = ?", (view_name,))
    cur.executemany(
        """
        INSERT INTO observations (
            view_name, indicator_name, row_id,
            category_code, category_title, category_sort,
            series_code, series_title, series_sort,
            constant_code, constant_title, constant_sort,
            measure_value, measure_title, lcl, ucl,
            numerator, denominator, value_attr, note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                view_name,
                ind_name,
                r["row_id"],
                r["category_code"],
                r["category_title"],
                r["category_sort"],
                r["series_code"] or default_series_code,
                r["series_title"] or default_series_title,
                r["series_sort"],
                r["constant_code"] or (f"Year.{period_label}" if period_label and dimension != "year" else ""),
                r["constant_title"] or (period_label if dimension != "year" else ""),
                r["constant_sort"],
                r["measure_value"],
                r["measure_title"],
                r["lcl"],
                r["ucl"],
                r["numerator"],
                r["denominator"],
                r["value_attr"],
                r["note"],
            )
            for r in records
        ],
    )

    note_prefix = (
        f"Data sourced from official NM-IBIS IBIS-Q query builder ({builder_url}) "
        "because the upstream Layer-1 indicator HTML page currently truncates at 24 KB."
    )
    full_notes = f"{note_prefix} | {data_notes}" if data_notes else note_prefix
    cur.execute(
        """
        UPDATE indicators
        SET measure_title = CASE WHEN ? != '' THEN ? ELSE COALESCE(measure_title, '') END,
            rate_base = CASE WHEN ? IS NOT NULL THEN ? ELSE rate_base END,
            data_notes = ?,
            updated_at = ?
        WHERE name = ?
        """,
        (measure_title, measure_title, rate_base, rate_base, full_notes, now, ind_name),
    )
    conn.commit()
    return len(records)


def backfill_indicator(
    conn,
    ind_name: str,
    cfg: dict[str, Any],
    delay: float = 3.0,
    force: bool = False,
) -> dict[str, Any]:
    existing_rows = conn.execute(
        "SELECT COALESCE(SUM(record_count), 0) FROM views WHERE indicator_name = ? AND status = 'done'",
        (ind_name,),
    ).fetchone()[0]
    if existing_rows > 0 and not force:
        return {"indicator": ind_name, "skipped": True, "reason": f"already has {existing_rows} rows"}

    builder_path = cfg["builder"]
    builder_url = f"{IBIS_BASE}query/builder/{builder_path}"
    timeout = httpx.Timeout(connect=12.0, read=30.0, write=12.0, pool=12.0)

    # First inspect the live builder form so we get exact year params & dimensions
    with httpx.Client(headers={"User-Agent": UA}, timeout=timeout, follow_redirects=False) as client:
        r_meta = client.get(builder_url)
        if r_meta.status_code in (429, 503):
            return {"indicator": ind_name, "blocked": True, "reason": f"HTTP {r_meta.status_code}"}
        if r_meta.status_code >= 400:
            return {"indicator": ind_name, "error": f"builder HTTP {r_meta.status_code}"}
        meta = inspect_builder_form(decode_ibis_html(r_meta.content, r_meta.headers.get("content-type", "")))

    years = meta["years"]
    cat_dims = meta["cat_dims"]
    ydim = meta["year_dim"]
    summary: dict[str, Any] = {"indicator": ind_name, "builder": builder_path, "slices": {}}

    # 1. County slice
    if "GeoCnty" in meta["geo_proxies"] and years:
        n_yr = max(1, int(cfg.get("county_years", 1)))
        cnty_years = years[:n_yr]
        time.sleep(delay * random.uniform(0.85, 1.2))
        with httpx.Client(headers={"User-Agent": UA}, timeout=timeout, follow_redirects=False) as client:
            res = execute_slice(client, builder_path, meta, "GeoCnty", "GeoProxy", cnty_years)
        if res["status"] == "MOD_QOS_BLOCKED":
            return {"indicator": ind_name, "blocked": True, "reason": "MOD_QOS_BLOCKED on county"}
        if res["records"]:
            vname = find_target_view(conn, ind_name, "county", "Cnty")
            mt = res["measure_title"] or cfg.get("unit_hint", "")
            n = store_view_records(
                conn, ind_name, vname, "county", builder_url, res["records"],
                format_period_label(cnty_years), mt, res["rate_base"], res["data_notes"],
            )
            summary["slices"]["county"] = n
        else:
            summary["slices"]["county"] = f"0 ({res['status']})"

    # 2. Year trend slice (statewide across up to 15 most recent years)
    if years and ydim:
        trend_years = years[:15]
        year_cat = pick_dim(["YearProxy", ydim, "Year"], cat_dims)
        time.sleep(delay * random.uniform(0.85, 1.2))
        is_acs = builder_path.startswith("acs/")
        with httpx.Client(headers={"User-Agent": UA}, timeout=timeout, follow_redirects=False) as client:
            if is_acs:
                # ACS builders represent NM Overall as GeoCnty=35000 and US as GeoCnty=1000
                res = execute_slice(
                    client,
                    builder_path,
                    meta,
                    "GeoCnty",
                    year_cat,
                    trend_years,
                    ser_dim="GeoProxy",
                    extra_params=[("GeoCnty", "35000"), ("GeoCnty", "1000")],
                )
            else:
                res = execute_slice(client, builder_path, meta, "GeoState", year_cat, trend_years)
        if res["status"] == "MOD_QOS_BLOCKED":
            return {"indicator": ind_name, "blocked": True, "reason": "MOD_QOS_BLOCKED on year"}
        if res["records"]:
            vname = find_target_view(conn, ind_name, "year", "Year.NM_US")
            mt = res["measure_title"] or cfg.get("unit_hint", "")
            n = store_view_records(
                conn, ind_name, vname, "year", builder_url, res["records"],
                "", mt, res["rate_base"], res["data_notes"],
                default_series_code="" if is_acs else "State.NM",
                default_series_title="" if is_acs else "New Mexico",
            )
            summary["slices"]["year"] = n
        else:
            summary["slices"]["year"] = f"0 ({res['status']})"

    # 3. Race/Ethnicity equity slice (statewide, when supported)
    raceth_years_n = int(cfg.get("raceth_years", 0))
    race_dim = next((d for d in ("RacEthDOH", "RacEth", "Race4", "Race") if d in cat_dims), "")
    if raceth_years_n > 0 and race_dim and years:
        re_years = years[:raceth_years_n]
        time.sleep(delay * random.uniform(0.85, 1.2))
        with httpx.Client(headers={"User-Agent": UA}, timeout=timeout, follow_redirects=False) as client:
            res = execute_slice(client, builder_path, meta, "GeoState", race_dim, re_years)
        if res["status"] == "MOD_QOS_BLOCKED":
            return {"indicator": ind_name, "blocked": True, "reason": "MOD_QOS_BLOCKED on raceth"}
        if res["records"]:
            vname = find_target_view(conn, ind_name, "raceth", "RacEth")
            mt = res["measure_title"] or cfg.get("unit_hint", "")
            n = store_view_records(
                conn, ind_name, vname, "raceth", builder_url, res["records"],
                format_period_label(re_years), mt, res["rate_base"], res["data_notes"],
            )
            summary["slices"]["raceth"] = n
        else:
            summary["slices"]["raceth"] = f"0 ({res['status']})"

    return summary


def backfill_sibling_submeasure(
    conn,
    spec: dict[str, Any],
    delay: float = 2.5,
    force: bool = False,
) -> dict[str, Any]:
    ind_name = spec["indicator"]
    vname = spec["view_name"]
    existing = conn.execute(
        "SELECT COALESCE(record_count, 0) FROM views WHERE view_name = ? AND status = 'done'",
        (vname,),
    ).fetchone()
    if existing and existing[0] > 0 and not force:
        return {"view_name": vname, "skipped": True, "reason": f"already has {existing[0]} rows"}

    builder_path = spec["builder"]
    builder_url = f"{IBIS_BASE}query/builder/{builder_path}"
    timeout = httpx.Timeout(connect=12.0, read=30.0, write=12.0, pool=12.0)

    with httpx.Client(headers={"User-Agent": UA}, timeout=timeout, follow_redirects=False) as client:
        r_meta = client.get(builder_url)
        if r_meta.status_code in (429, 503):
            return {"view_name": vname, "blocked": True, "reason": f"HTTP {r_meta.status_code}"}
        if r_meta.status_code >= 400:
            return {"view_name": vname, "error": f"builder HTTP {r_meta.status_code}"}
        meta = inspect_builder_form(decode_ibis_html(r_meta.content, r_meta.headers.get("content-type", "")))

    years = meta["years"]
    n_yr = max(1, int(spec.get("county_years", 1)))
    cnty_years = years[:n_yr]
    time.sleep(delay * random.uniform(0.85, 1.2))
    with httpx.Client(headers={"User-Agent": UA}, timeout=timeout, follow_redirects=False) as client:
        res = execute_slice(client, builder_path, meta, "GeoCnty", "GeoProxy", cnty_years)
    if res["status"] == "MOD_QOS_BLOCKED":
        return {"view_name": vname, "blocked": True, "reason": "MOD_QOS_BLOCKED"}
    if not res["records"]:
        return {"view_name": vname, "rows": 0, "status": res["status"]}

    n = store_view_records(
        conn,
        ind_name,
        vname,
        "county",
        builder_url,
        res["records"],
        format_period_label(cnty_years),
        "",
        None,
        "",
    )
    return {"view_name": vname, "builder": builder_path, "rows": n}


def main() -> None:
    ap = argparse.ArgumentParser(description="Polite IBIS-Q fallback backfill for upstream-broken Layer-1 indicators")
    ap.add_argument("--indicator", type=str, default="", help="Only backfill a single indicator name")
    ap.add_argument("--siblings", action="store_true", help="Backfill sibling sub-measure county views (e.g. language groups)")
    ap.add_argument("--delay", type=float, default=3.0, help="Base delay in seconds between IBIS-Q requests")
    ap.add_argument("--force", action="store_true", help="Re-fetch even if indicator already has rows")
    args = ap.parse_args()

    conn = get_conn()
    try:
        if args.siblings:
            specs = [
                s for s in SIBLING_SUBMEASURES
                if not args.indicator or s["indicator"] == args.indicator
            ]
            for idx, spec in enumerate(specs, 1):
                print(f"[{idx}/{len(specs)}] {spec['view_name']} -> {spec['builder']} ...", flush=True)
                out = backfill_sibling_submeasure(conn, spec, delay=args.delay, force=args.force)
                print(f"    {json.dumps(out)}", flush=True)
                if out.get("blocked"):
                    print("Hit mod_qos rate limit — stopping politely.", flush=True)
                    break
                if idx < len(specs) and not out.get("skipped"):
                    time.sleep(args.delay * random.uniform(0.9, 1.25))
            return

        targets = (
            {args.indicator: FALLBACK_BUILDERS[args.indicator]}
            if args.indicator
            else FALLBACK_BUILDERS
        )
        for idx, (ind, cfg) in enumerate(targets.items(), 1):
            print(f"[{idx}/{len(targets)}] {ind} -> {cfg['builder']} ...", flush=True)
            out = backfill_indicator(conn, ind, cfg, delay=args.delay, force=args.force)
            print(f"    {json.dumps(out)}", flush=True)
            if out.get("blocked"):
                print("Hit mod_qos rate limit — stopping politely.", flush=True)
                break
            if idx < len(targets) and not out.get("skipped"):
                time.sleep(args.delay * random.uniform(0.9, 1.25))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
