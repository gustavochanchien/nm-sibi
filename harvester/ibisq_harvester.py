#!/usr/bin/env python3
"""
Phase 2 Step 2: Polite, self-adapting IBIS-Q Hierarchical Margin Cube harvester.
Each single 2D cross-tab query retrieves hundreds of cells (e.g. 33 counties x 15 years)
with _ChartName=None & _MapName=None so NMDOH's server does zero chart/map rendering.
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.cookiejar
import json
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_web_shards import extract_fips
from db import get_conn
from parsers import parse_view_html, strip_html

UA = "NM-SIBI-OpenSource-Harvester/0.2 (+polite IBIS-Q margin cube mirror)"
MIN_YEAR = 2000


def inspect_builder_html(html_text: str) -> dict:
    """Auto-discover exact form select/input names & available values on any IBIS-Q builder."""
    selects: dict[str, list[tuple[str, str]]] = {}
    for name, inner in re.findall(r'<select[^>]*name=["\']([^"\']+)["\'][^>]*>(.*?)</select>', html_text, re.S | re.I):
        opts = [(v, strip_html(lbl)) for v, lbl in re.findall(r'value=["\']([^"\']+)["\'][^>]*>([^<]+)', inner)]
        if opts:
            selects[name] = opts

    # Also detect radio/checkbox options for GeoProxy, YearProxy, etc.
    inputs: dict[str, list[str]] = {}
    for name, val in re.findall(
        r'<input[^>]*name=["\']([^"\']+)["\'][^>]*value=["\']([^"\']+)["\']', html_text, re.I
    ):
        inputs.setdefault(name, [])
        if val not in inputs[name]:
            inputs[name].append(val)
    for val, name in re.findall(
        r'<input[^>]*value=["\']([^"\']+)["\'][^>]*name=["\']([^"\']+)["\']', html_text, re.I
    ):
        inputs.setdefault(name, [])
        if val not in inputs[name]:
            inputs[name].append(val)

    # Identify year dimension select (Year, Year3Yr, Year5Yr, YearAll, etc.)
    year_dim = None
    year_vals: list[str] = []
    for cand in ("Year", "YearAll", "Year11_", "YearGrp", "Year3Yr", "Year5Yr"):
        if cand in selects:
            year_dim = cand
            year_vals = [v for v, _ in selects[cand]]
            break
    if not year_dim:
        for k, opts in selects.items():
            if k.lower().startswith("year") and opts:
                year_dim = k
                year_vals = [v for v, _ in opts]
                break

    # Extract available numeric years (>= MIN_YEAR=2000) sorted newest-first
    def year_key(val: str) -> int:
        ms = re.findall(r"(?:19|20)\d{2}", val)
        return int(ms[-1]) if ms else 0

    year_vals_sorted = sorted(
        {v for v in year_vals if year_key(v) == 0 or year_key(v) >= MIN_YEAR},
        key=year_key,
        reverse=True,
    )

    # Available geography proxies
    geo_proxies = [k for k in selects if k.startswith("Geo")]
    for v in inputs.get("GeoProxy", []):
        if v not in geo_proxies:
            geo_proxies.append(v)

    # Available group-by dimensions
    cat_dims = [v for v, _ in selects.get("_CategoryGroupByDimensionName", [])]
    ser_dims = [v for v, _ in selects.get("_SeriesGroupByDimensionName", [])]

    # Measure title from H1
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html_text, re.S | re.I)
    title = strip_html(h1.group(1)) if h1 else ""

    # Extract population/data revision notices for change-detection hashing
    vintage_chunks = re.findall(
        r"(?:POPULATION ESTIMATES|population estimates|Data Notes|Modified Date)[^<]{0,280}",
        html_text,
        re.I,
    )
    vintage_text = " | ".join(strip_html(c) for c in vintage_chunks[:4])

    return {
        "title": title,
        "year_dim": year_dim,
        "years": year_vals_sorted,
        "max_year": year_vals_sorted[0] if year_vals_sorted else "",
        "geo_proxies": geo_proxies,
        "cat_dims": cat_dims,
        "ser_dims": ser_dims,
        "select_names": sorted(selects.keys()),
        "vintage_text": vintage_text,
    }


def build_query_params(spec: dict, meta: dict) -> tuple[list[tuple[str, str]] | None, str]:
    """Translate a logical margin cube spec into exact IBIS-Q POST form pairs."""
    geo_req = spec.get("geo", "GeoCnty")
    cat_req = spec.get("cat", "GeoProxy")
    ser_req = spec.get("ser", "YearProxy")
    years_mode = spec.get("years", "recent_15")

    # Verify geography support
    geo_proxies = meta.get("geo_proxies") or []
    if geo_req != "GeoState" and geo_req not in geo_proxies:
        return None, f"Unsupported geography {geo_req} (available: {', '.join(geo_proxies)})"

    # Verify demographic series support if requested
    ser_dims = meta.get("ser_dims") or []
    ser_dim = ser_req
    if ser_req == "RacEthDOH" and ser_dims and "RacEthDOH" not in ser_dims:
        for alt in ("Race4", "RacEth", "Race", "HispEthnicity", "Sex"):
            if alt in ser_dims:
                ser_dim = alt
                break
        else:
            return None, f"No race/ethnicity dimension available (dims: {', '.join(ser_dims[:6])})"

    params: list[tuple[str, str]] = []
    if geo_req == "GeoState":
        params.append(("GeoProxy", "GeoState"))
        params.append(("GeoState", "1"))
    else:
        params.append(("GeoProxy", geo_req))

    # Year selection
    ydim = meta.get("year_dim")
    years = meta.get("years") or []
    if ydim and years:
        params.append(("YearProxy", ydim))
        if years_mode == "all":
            chosen = years
        elif years_mode == "recent_5":
            chosen = years[:5]
        elif years_mode == "recent_3":
            chosen = years[:3]
        else:
            # All available years from 2000 onward (e.g. 2000-2025)
            chosen = years
        for y in chosen:
            params.append((ydim, y))

    # Group-by dimensions
    cat_dims = meta.get("cat_dims") or []
    cat_dim = cat_req
    if cat_req == "YearProxy" and cat_dims and "YearProxy" not in cat_dims and ydim in cat_dims:
        cat_dim = ydim
    if ser_dim == "YearProxy" and ser_dims and "YearProxy" not in ser_dims and ydim in ser_dims:
        ser_dim = ydim

    if cat_dim:
        params.append(("_CategoryGroupByDimensionName", cat_dim))
    if ser_dim and ser_dim != cat_dim:
        params.append(("_SeriesGroupByDimensionName", ser_dim))

    params.append(("_ChartName", "None"))
    params.append(("_MapName", "None"))
    return params, ""


def execute_ibisq_cube(builder_url: str, submit_url: str, result_url: str, spec: dict, delay_step: float = 0.6) -> dict:
    """Run polite 3-step session-cookie IBIS-Q query and return parsed records + metadata."""
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    opener.addheaders = [("User-Agent", UA)]

    b_html = opener.open(builder_url, timeout=25).read().decode("latin1", errors="replace")
    meta = inspect_builder_html(b_html)
    params, skip_reason = build_query_params(spec, meta)
    if params is None:
        return {"skipped": True, "reason": skip_reason, "meta": meta, "records": []}

    time.sleep(delay_step)
    encoded = urllib.parse.urlencode(params).encode("utf-8")
    opener.open(submit_url, data=encoded, timeout=35).read()

    time.sleep(delay_step)
    res_html = opener.open(result_url, timeout=45).read().decode("latin1", errors="replace")
    parsed = parse_view_html(res_html)
    return {
        "skipped": False,
        "meta": meta,
        "params": params,
        "records": parsed["records"],
        "measure_title": parsed["measure_title"] or meta.get("title") or "",
        "rate_base": parsed["rate_base"],
        "data_notes": parsed["data_notes"],
    }


def harvest_next_cube(conn, delay_step: float = 0.6) -> dict | None:
    """Fetch and store the single highest-priority pending/stale IBIS-Q margin cube."""
    row = conn.execute(
        """
        SELECT c.cube_id, c.builder_path, c.module_key, c.slice_name, c.params_json,
               b.builder_url, b.submit_url, b.result_url
        FROM ibisq_cubes c
        JOIN ibisq_builders b ON b.builder_path = c.builder_path
        WHERE c.status IN ('pending', 'stale')
        ORDER BY
          CASE c.status WHEN 'stale' THEN 0 ELSE 1 END ASC,
          c.priority ASC,
          CASE c.slice_name
            WHEN 'cnty_year' THEN 1
            WHEN 'cnty_raceth' THEN 2
            WHEN 'state_year_raceth' THEN 3
            WHEN 'sarea_latest' THEN 4
            ELSE 5
          END ASC,
          c.cube_id ASC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return None

    cube_id = row["cube_id"]
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    spec = json.loads(row["params_json"])

    try:
        res = execute_ibisq_cube(
            row["builder_url"], row["submit_url"], row["result_url"], spec, delay_step=delay_step
        )
    except urllib.error.HTTPError as e:
        if e.code in (429, 503):
            raise
        conn.execute(
            "UPDATE ibisq_cubes SET status='error', fetched_at=?, error_message=? WHERE cube_id=?",
            (now, f"HTTP {e.code}", cube_id),
        )
        conn.commit()
        return {"cube_id": cube_id, "status": "error", "reason": f"HTTP {e.code}", "rows": 0}
    meta = res["meta"]

    # Cache builder metadata
    conn.execute(
        """
        UPDATE ibisq_builders
        SET available_years_json=?, geo_dims_json=?, demo_dims_json=?, inspected_at=?
        WHERE builder_path=?
        """,
        (
            json.dumps(meta.get("years", [])),
            json.dumps(meta.get("geo_proxies", [])),
            json.dumps(meta.get("ser_dims", [])),
            now,
            row["builder_path"],
        ),
    )

    if res["skipped"]:
        conn.execute(
            "UPDATE ibisq_cubes SET status='skipped', fetched_at=?, error_message=? WHERE cube_id=?",
            (now, res["reason"], cube_id),
        )
        conn.commit()
        return {"cube_id": cube_id, "status": "skipped", "reason": res["reason"], "rows": 0}

    recs = res["records"]
    cur = conn.cursor()
    cur.execute("DELETE FROM ibisq_observations WHERE cube_id = ?", (cube_id,))
    cur.executemany(
        """
        INSERT INTO ibisq_observations (
            cube_id, module_key, builder_path, slice_name,
            category_code, category_title, fips,
            series_code, series_title, constant_code, constant_title,
            measure_value, lcl, ucl, numerator, denominator, value_attr, note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                cube_id, row["module_key"], row["builder_path"], row["slice_name"],
                r["category_code"], r["category_title"], extract_fips(r["category_code"]),
                r["series_code"], r["series_title"], r["constant_code"], r["constant_title"],
                r["measure_value"], r["lcl"], r["ucl"], r["numerator"], r["denominator"],
                r["value_attr"], r["note"],
            )
            for r in recs
        ],
    )
    cur.execute(
        """
        UPDATE ibisq_cubes
        SET status='done', record_count=?, measure_title=?, rate_base=?, data_notes=?, fetched_at=?, error_message=NULL
        WHERE cube_id=?
        """,
        (len(recs), res["measure_title"], res["rate_base"], res["data_notes"], now, cube_id),
    )
    conn.commit()
    return {"cube_id": cube_id, "status": "done", "rows": len(recs), "module_key": row["module_key"]}


def main():
    ap = argparse.ArgumentParser(description="Polite IBIS-Q Margin Cube harvester")
    ap.add_argument("--limit", type=int, default=10, help="Max cubes to harvest in this run")
    ap.add_argument("--delay", type=float, default=4.5, help="Base delay between cubes")
    args = ap.parse_args()

    conn = get_conn()
    done = 0
    total_rows = 0
    for idx in range(1, args.limit + 1):
        try:
            out = harvest_next_cube(conn)
            if out is None:
                print("All IBIS-Q margin cubes completed.")
                break
            done += 1
            total_rows += out["rows"]
            print(f"  [{idx}/{args.limit}] {out['status'].upper()} {out['cube_id']}: {out['rows']} rows {out.get('reason', '')}", flush=True)
        except urllib.error.HTTPError as e:
            print(f"  [{idx}/{args.limit}] HTTP {e.code} — stopping politely.", flush=True)
            if e.code in (429, 503):
                break
        except Exception as exc:
            print(f"  [{idx}/{args.limit}] ERR: {exc}", flush=True)
        if idx < args.limit:
            time.sleep(args.delay * random.uniform(0.85, 1.25))
    conn.close()
    print(f"IBIS-Q run complete: {done} cubes processed ({total_rows} observations).")


if __name__ == "__main__":
    main()
