#!/usr/bin/env python3
"""
Lightweight IBIS-Q Builder Schema Harvester & Static Compiler for NM-SIBI Query Studio.
- Reads ONLY the lightweight GET builder HTML (ZERO heavy SAS queries run on NMDOH!).
- Extracts clean titles, available years (>= 2000), geographic proxies, demographic
  dimensions & options, and cross-tab choices for all 594 official NM-IBIS query builders.
- Compiles public/data/ibisq_schemas.json (< 500 KB) to power the Visual Query Studio
  (Python / R / SAS / cURL code generator).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import ROOT, get_conn
from parsers import strip_html

PUB_DATA = ROOT / "public" / "data"
PUB_DATA.mkdir(parents=True, exist_ok=True)
UA = "NM-SIBI-OpenSource-SchemaIndexer/0.3 (+lightweight form schema reader)"
MIN_YEAR = 2000

SKIP_SELECTS = {
    "_CategoryGroupByDimensionName",
    "_SeriesGroupByDimensionName",
    "_ConstantGroupByDimensionName",
    "_ChartName",
    "_MapName",
}

DEMO_LABELS = {
    "Sex": "Sex",
    "RacEthDOH": "Race / Ethnicity (NMDOH 5-Group)",
    "Race4": "Race (4-Group)",
    "HispEthnicity": "Hispanic / Latino Ethnicity",
    "AgeGrp11": "Age Group (11-Bracket)",
    "AgeGrp18": "Age Group (18-Bracket)",
    "AgeGrp4": "Age Group (4-Bracket)",
    "AgeGrp7": "Age Group (7-Bracket)",
    "AgeGrpProxy": "Age Group",
    "Edu": "Education Level",
    "Income": "Household Income",
}


def clean_builder_title(h1_title: str, fallback_title: str, builder_path: str) -> str:
    cand = re.sub(r"^Query Builder for\s+", "", h1_title or "", flags=re.I)
    cand = re.sub(r"^New Mexico\s+", "", cand, flags=re.I).strip()
    if cand and cand.lower() not in ("customize", "query", "builder", "select") and len(cand) > 5:
        return cand
    fb = (fallback_title or "").strip()
    if fb and fb.lower() not in ("customize", "query", "builder", "select") and len(fb) > 4:
        return fb
    stem = builder_path.split("/")[-1].replace(".html", "")
    pretty = re.sub(r"([a-z])([A-Z])", r"\1 \2", stem).replace("_", " ").strip()
    return pretty


def parse_builder_schema(html_text: str, builder_path: str, fallback_title: str = "") -> dict:
    """Extract clean form parameters, years (>=2000), geographies & demographics from builder HTML."""
    h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", html_text, re.S | re.I)
    h1_title = strip_html(h1_m.group(1)) if h1_m else ""
    title = clean_builder_title(h1_title, fallback_title, builder_path)

    selects: dict[str, list[list[str]]] = {}
    for name, inner in re.findall(
        r'<select[^>]*name=["\']([^"\']+)["\'][^>]*>(.*?)</select>', html_text, re.S | re.I
    ):
        opts = [
            [v, strip_html(lbl)]
            for v, lbl in re.findall(r'value=["\']([^"\']+)["\'][^>]*>([^<]+)', inner)
            if v.strip()
        ]
        if opts:
            selects[name] = opts

    # Discover GeoProxy options from inputs & selects
    geo_proxies = [k for k in selects if k.startswith("Geo")]
    for val in re.findall(r'name=["\']GeoProxy["\'][^>]*value=["\']([^"\']+)["\']', html_text, re.I):
        if val not in geo_proxies:
            geo_proxies.append(val)
    for val in re.findall(r'value=["\']([^"\']+)["\'][^>]*name=["\']GeoProxy["\']', html_text, re.I):
        if val not in geo_proxies:
            geo_proxies.append(val)
    if "GeoState" not in geo_proxies:
        geo_proxies.append("GeoState")

    # Discover year dimension & years >= 2000
    year_dim = None
    raw_years: list[list[str]] = []
    for cand in ("Year", "YearAll", "Year11_", "YearGrp", "Year3Yr", "Year5Yr"):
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

    def year_num(val: str) -> int:
        ms = re.findall(r"(?:19|20)\d{2}", val)
        return int(ms[-1]) if ms else 0

    years = []
    seen_y = set()
    for v, lbl in raw_years:
        yn = year_num(v) or year_num(lbl)
        if yn == 0 or yn >= MIN_YEAR:
            if v not in seen_y:
                seen_y.add(v)
                years.append([v, lbl])
    years.sort(key=lambda pair: year_num(pair[0]) or year_num(pair[1]), reverse=True)

    # Extract demographic / stratification filters (capped to reasonable option lists)
    demographics = []
    for name, opts in selects.items():
        if name in SKIP_SELECTS or name.startswith("Geo") or name == year_dim or name.lower().startswith("year"):
            continue
        if len(opts) > 40:
            continue
        demographics.append({
            "name": name,
            "label": DEMO_LABELS.get(name, re.sub(r"([a-z])([A-Z])", r"\1 \2", name)),
            "options": opts[:25],
        })

    cat_dims = selects.get("_CategoryGroupByDimensionName", [])
    ser_dims = selects.get("_SeriesGroupByDimensionName", [])

    # Geo lists (only include compact lookup lists like GeoRegion / GeoUrbanRur; counties come from nm_geo.json)
    geo_options = {}
    for g in ("GeoRegion", "GeoUrbanRur", "GeoSarea"):
        if g in selects:
            geo_options[g] = selects[g]

    return {
        "title": title,
        "year_dim": year_dim or "Year",
        "years": years,
        "geo_proxies": geo_proxies,
        "geo_options": geo_options,
        "demographics": demographics[:10],
        "cat_dims": cat_dims,
        "ser_dims": ser_dims,
    }


def inspect_next_builder(conn) -> dict | None:
    row = conn.execute(
        """
        SELECT builder_path, module_key, title, builder_url
        FROM ibisq_builders
        WHERE schema_json IS NULL OR schema_json = ''
        ORDER BY priority ASC,
                 CASE module_key
                   WHEN 'mort' THEN 1
                   WHEN 'birth' THEN 2
                   WHEN 'pop' THEN 3
                   WHEN 'ed' THEN 4
                   WHEN 'hidd' THEN 5
                   WHEN 'brfss' THEN 6
                   WHEN 'cancer' THEN 7
                   WHEN 'infmort' THEN 8
                   WHEN 'acs' THEN 9
                   ELSE 10
                 END ASC,
                 builder_path ASC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return None

    bpath = row["builder_path"]
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    req = urllib.request.Request(row["builder_url"], headers={"User-Agent": UA})
    try:
        html_text = urllib.request.urlopen(req, timeout=20).read().decode("latin1", errors="replace")
        schema = parse_builder_schema(html_text, bpath, row["title"])
        conn.execute(
            """
            UPDATE ibisq_builders
            SET title=?,
                available_years_json=?,
                geo_dims_json=?,
                demo_dims_json=?,
                schema_json=?,
                inspected_at=?
            WHERE builder_path=?
            """,
            (
                schema["title"],
                json.dumps([y[0] for y in schema["years"]]),
                json.dumps(schema["geo_proxies"]),
                json.dumps([d["name"] for d in schema["demographics"]]),
                json.dumps(schema, separators=(",", ":")),
                now,
                bpath,
            ),
        )
        conn.commit()
        return {"builder_path": bpath, "module_key": row["module_key"], "status": "ok", "title": schema["title"], "years": len(schema["years"])}
    except urllib.error.HTTPError as e:
        if e.code in (429, 503):
            raise
        conn.execute(
            "UPDATE ibisq_builders SET schema_json=?, inspected_at=? WHERE builder_path=?",
            (json.dumps({"error": f"HTTP {e.code}"}), now, bpath),
        )
        conn.commit()
        return {"builder_path": bpath, "module_key": row["module_key"], "status": f"http_{e.code}", "title": row["title"], "years": 0}


def build_schema_index() -> dict:
    """Compile all 594 builders + their lightweight form schemas into public/data/ibisq_schemas.json."""
    conn = get_conn()
    mods = conn.execute("SELECT * FROM ibisq_modules ORDER BY module_key").fetchall()
    builders = conn.execute(
        """
        SELECT builder_path, module_key, title, builder_url, submit_url, result_url,
               priority, schema_json, inspected_at
        FROM ibisq_builders
        ORDER BY priority ASC, module_key ASC, title ASC
        """
    ).fetchall()
    latest_check = conn.execute("SELECT * FROM freshness_checks ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()

    items = []
    inspected_cnt = 0
    for b in builders:
        schema = None
        if b["schema_json"]:
            try:
                parsed = json.loads(b["schema_json"])
                if not parsed.get("error"):
                    schema = parsed
                    inspected_cnt += 1
                else:
                    continue  # Hide broken 404 NM-IBIS links from Query Studio
            except Exception:
                pass

        clean_t = (schema["title"] if schema else clean_builder_title("", b["title"], b["builder_path"]))
        entry = {
            "path": b["builder_path"],
            "module": b["module_key"],
            "title": clean_t,
            "builder_url": b["builder_url"],
            "submit_url": b["submit_url"],
            "result_url": b["result_url"],
            "verified_schema": bool(schema),
        }
        if schema:
            entry["year_dim"] = schema["year_dim"]
            entry["years"] = schema["years"][:26]
            entry["geo_proxies"] = schema["geo_proxies"]
            entry["demographics"] = schema["demographics"]
            entry["cat_dims"] = schema["cat_dims"]
            entry["ser_dims"] = schema["ser_dims"]
        items.append(entry)

    payload = {
        "total_builders": len(items),
        "inspected_schemas": inspected_cnt,
        "last_freshness_check": dict(latest_check) if latest_check else None,
        "modules": [
            {
                "key": m["module_key"],
                "title": m["title"],
                "selection_url": m["selection_url"],
                "builder_count": m["builder_count"],
                "max_year": m["max_year"] or "",
                "needs_update": bool(m["needs_update"]),
                "update_reason": m["update_reason"] or "",
            }
            for m in mods
            if m["builder_count"] > 0
        ],
        "builders": items,
    }
    out_path = PUB_DATA / "ibisq_schemas.json"
    out_path.write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False))
    print(f"Built ibisq_schemas.json: {inspected_cnt}/{len(items)} verified builder schemas ({out_path.stat().st_size / 1024:.1f} KB)")
    return payload


def main():
    ap = argparse.ArgumentParser(description="Polite IBIS-Q builder form schema indexer")
    ap.add_argument("--limit", type=int, default=20, help="Max builder schemas to inspect")
    ap.add_argument("--delay", type=float, default=1.5, help="Delay in seconds between requests")
    ap.add_argument("--spread", action="store_true", help="Inspect across all modules evenly for seed run")
    args = ap.parse_args()

    conn = get_conn()
    if args.spread:
        # Pick up to 2 flagship builders per module for rich Day-1 studio coverage
        mods = [r[0] for r in conn.execute("SELECT module_key FROM ibisq_modules WHERE builder_count > 0 ORDER BY module_key").fetchall()]
        picked = []
        for mk in mods:
            rows = conn.execute(
                "SELECT builder_path FROM ibisq_builders WHERE module_key=? AND (schema_json IS NULL OR schema_json='') ORDER BY priority ASC, builder_path ASC LIMIT 2",
                (mk,),
            ).fetchall()
            for r in rows:
                picked.append(r[0])
        for idx, bpath in enumerate(picked[: args.limit], 1):
            row = conn.execute("SELECT builder_path, module_key, title, builder_url FROM ibisq_builders WHERE builder_path=?", (bpath,)).fetchone()
            now = dt.datetime.now(dt.timezone.utc).isoformat()
            try:
                html_text = urllib.request.urlopen(urllib.request.Request(row["builder_url"], headers={"User-Agent": UA}), timeout=20).read().decode("latin1", errors="replace")
                schema = parse_builder_schema(html_text, bpath, row["title"])
                conn.execute(
                    "UPDATE ibisq_builders SET title=?, available_years_json=?, geo_dims_json=?, demo_dims_json=?, schema_json=?, inspected_at=? WHERE builder_path=?",
                    (schema["title"], json.dumps([y[0] for y in schema["years"]]), json.dumps(schema["geo_proxies"]), json.dumps([d["name"] for d in schema["demographics"]]), json.dumps(schema, separators=(",", ":")), now, bpath),
                )
                conn.commit()
                print(f"  [{idx}/{min(len(picked), args.limit)}] OK [{row['module_key']}] {schema['title']} ({len(schema['years'])} yrs, {len(schema['demographics'])} demos)", flush=True)
            except Exception as exc:
                print(f"  [{idx}/{min(len(picked), args.limit)}] ERR {bpath}: {exc}", flush=True)
            if idx < min(len(picked), args.limit):
                time.sleep(args.delay * random.uniform(0.8, 1.2))
    else:
        for idx in range(1, args.limit + 1):
            out = inspect_next_builder(conn)
            if out is None:
                print("All IBIS-Q builder schemas indexed!")
                break
            print(f"  [{idx}/{args.limit}] {out['status'].upper()} [{out['module_key']}] {out['title']} ({out['years']} yrs)", flush=True)
            if idx < args.limit:
                time.sleep(args.delay * random.uniform(0.8, 1.2))
    conn.close()
    build_schema_index()


if __name__ == "__main__":
    main()
