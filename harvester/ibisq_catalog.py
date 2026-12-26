#!/usr/bin/env python3
"""
Phase 2 Step 1: Discover all 13 official NM-IBIS IBIS-Q query modules and their
builder endpoints in 13 polite requests, enqueueing Tier-0 Population and Tier-1
Hierarchical Margin Cubes (County x Year, Small Area, County x Race/Eth, County x Sex).
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
import urllib.request
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import get_conn
from parsers import strip_html

BASE = "https://ibis.doh.nm.gov/"

IBISQ_MODULES = [
    ("pop", "Population Estimates", "query/selection/pop/_PopSelection.html", 1),
    ("mort", "Mortality (Deaths)", "query/selection/mort/_MortSelection.html", 1),
    ("birth", "Births (Natality)", "query/selection/birth/_BirthSelection.html", 1),
    ("infmort", "Infant Mortality", "query/selection/infmort/_InfMortSelection.html", 1),
    ("ed", "Emergency Department Visits", "query/selection/ed/_EDSelection.html", 1),
    ("hidd", "Hospital Inpatient Discharges", "query/selection/hidd/_HIDDSelection.html", 1),
    ("brfss", "Adult BRFSS Survey", "query/selection/brfss/_BRFSSSelection11_.html", 1),
    ("yrrs", "Youth Risk & Resiliency (YRRS)", "query/selection/yrrs/_YRRSSelection.html", 2),
    ("cancer", "Cancer Registry", "query/selection/cancer/_CancerSelection.html", 2),
    ("idepi", "Infectious Diseases", "query/selection/idepi/_IDEpiSelection.html", 2),
    ("matMorb", "Severe Maternal Morbidity", "query/selection/matMorb/_MatMorbSelection.html", 2),
    ("prams", "PRAMS Maternal Survey", "query/selection/prams/_PRAMSSelection.html", 2),
    ("acs", "ACS Socioeconomic / Census", "query/selection/acs/_ACSSelection.html", 2),
]

# High-value flagship builders prioritized first within each module
FLAGSHIP_TOKENS = (
    "alcohol", "drug", "overdose", "suicide", "diab", "heart", "cancer", "firearm",
    "injury", "despair", "mental", "asthma", "copd", "clrd", "stroke", "obesity",
    "prenatal", "lbw", "preterm", "teen", "syphilis", "pop", "poverty", "unins",
    "cruderate", "aarat", "ageadj", "all", "total", "acsc", "ed", "hosp",
)


def fetch_html(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "NM-SIBI-OpenSource-Harvester/0.2 (+polite IBIS-Q catalog sync)"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read().decode("latin1", errors="replace")


def parse_selection_builders(html_text: str, module_key: str) -> list[dict]:
    """Extract all unique query/builder/... links and their human titles from a Selection page."""
    found: dict[str, str] = {}
    # Match <a href="query/builder/...">Title</a>
    for href, inner in re.findall(
        r'<a[^>]+href=["\']([^"\']*query/builder/[^"\']+\.html)["\'][^>]*>(.*?)</a>',
        html_text,
        re.S | re.I,
    ):
        clean_href = href.lstrip("/")
        if clean_href.startswith("http"):
            idx = clean_href.find("query/builder/")
            if idx != -1:
                clean_href = clean_href[idx:]
        path = clean_href.replace("query/builder/", "", 1)
        title = strip_html(inner)
        if not path or "#" in path:
            continue
        if path not in found or (len(title) > len(found[path]) and len(title) < 180):
            found[path] = title or path.split("/")[-1].replace(".html", "")

    out = []
    for path, title in sorted(found.items()):
        pl = f"{path} {title}".lower()
        prio = 1 if any(tok in pl for tok in FLAGSHIP_TOKENS) else 2
        out.append({
            "builder_path": path,
            "module_key": module_key,
            "title": title,
            "builder_url": f"{BASE}query/builder/{path}",
            "submit_url": f"{BASE}query/submit/{path}",
            "result_url": f"{BASE}query/result/{path}",
            "priority": prio,
        })
    return out


def default_slices_for_builder(builder_path: str, module_key: str, base_prio: int) -> list[dict]:
    """
    Generate optimal 2D Hierarchical Margin Cube specs for a builder.
    Exact Year / Geo / Demo parameter names are auto-verified when the builder page
    is inspected right before execution by ibisq_harvester.py.
    """
    slices = [
        ("cnty_year", base_prio, {"geo": "GeoCnty", "cat": "GeoProxy", "ser": "YearProxy", "years": "recent_15"}),
        ("cnty_raceth", base_prio + 1, {"geo": "GeoCnty", "cat": "GeoProxy", "ser": "RacEthDOH", "years": "recent_5"}),
        ("state_year_raceth", base_prio + 1, {"geo": "GeoState", "cat": "YearProxy", "ser": "RacEthDOH", "years": "recent_15"}),
        ("sarea_latest", base_prio + 1, {"geo": "GeoSarea", "cat": "GeoProxy", "ser": "YearProxy", "years": "recent_5"}),
    ]
    if module_key == "pop":
        slices = [
            ("cnty_year", 1, {"geo": "GeoCnty", "cat": "GeoProxy", "ser": "YearProxy", "years": "all"}),
            ("cnty_raceth", 1, {"geo": "GeoCnty", "cat": "GeoProxy", "ser": "RacEthDOH", "years": "recent_5"}),
            ("sarea_latest", 1, {"geo": "GeoSarea", "cat": "GeoProxy", "ser": "YearProxy", "years": "recent_5"}),
        ]
    out = []
    for sname, sprio, spec in slices:
        out.append({
            "cube_id": f"{builder_path}::{sname}",
            "builder_path": builder_path,
            "module_key": module_key,
            "slice_name": sname,
            "priority": sprio,
            "params_json": json.dumps(spec, sort_keys=True),
        })
    return out


def sync_all_modules(delay: float = 1.5) -> dict:
    conn = get_conn()
    cur = conn.cursor()
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    summary = {"modules": 0, "builders": 0, "cubes": 0, "by_module": {}}

    for idx, (mkey, mtitle, rel_url, mprio) in enumerate(IBISQ_MODULES, 1):
        url = BASE + rel_url
        try:
            html_text = fetch_html(url)
            builders = parse_selection_builders(html_text, mkey)
            canary = builders[0]["builder_path"] if builders else ""
            cur.execute(
                """
                INSERT INTO ibisq_modules (module_key, title, selection_url, builder_count, canary_builder, last_checked_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(module_key) DO UPDATE SET
                    title=excluded.title,
                    selection_url=excluded.selection_url,
                    builder_count=excluded.builder_count,
                    canary_builder=COALESCE(NULLIF(ibisq_modules.canary_builder, ''), excluded.canary_builder),
                    last_checked_at=excluded.last_checked_at
                """,
                (mkey, mtitle, url, len(builders), canary, now),
            )
            c_added = 0
            for b in builders:
                eff_prio = 1 if (mprio == 1 and b["priority"] == 1) else (2 if mprio == 1 else 3)
                cur.execute(
                    """
                    INSERT INTO ibisq_builders (
                        builder_path, module_key, title, builder_url, submit_url, result_url, priority
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(builder_path) DO UPDATE SET
                        title=excluded.title,
                        priority=excluded.priority
                    """,
                    (
                        b["builder_path"], mkey, b["title"],
                        b["builder_url"], b["submit_url"], b["result_url"], eff_prio,
                    ),
                )
                for cube in default_slices_for_builder(b["builder_path"], mkey, eff_prio):
                    cur.execute(
                        """
                        INSERT OR IGNORE INTO ibisq_cubes (
                            cube_id, builder_path, module_key, slice_name, params_json, priority
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            cube["cube_id"], cube["builder_path"], cube["module_key"],
                            cube["slice_name"], cube["params_json"], cube["priority"],
                        ),
                    )
                    c_added += 1
            conn.commit()
            summary["modules"] += 1
            summary["builders"] += len(builders)
            summary["cubes"] += c_added
            summary["by_module"][mkey] = len(builders)
            print(f"  [{idx}/{len(IBISQ_MODULES)}] {mkey:8s} ({mtitle}): {len(builders)} builders ({c_added} cube slices)", flush=True)
        except Exception as exc:
            print(f"  [{idx}/{len(IBISQ_MODULES)}] ERR {mkey}: {exc}", flush=True)

        if idx < len(IBISQ_MODULES) and delay > 0:
            time.sleep(delay)

    conn.close()
    print(
        f"IBIS-Q catalog synced: {summary['modules']} modules, {summary['builders']} builders, {summary['cubes']} margin cubes queued."
    )
    return summary


if __name__ == "__main__":
    sync_all_modules()
