#!/usr/bin/env python3
"""
Step 1 of NM-SIBI Harvester:
Fetch the complete 200+ official NM-IBIS indicator catalog in a single polite request
from https://ibis.doh.nm.gov/indicator/index/Table.html and enqueue all views into SQLite.
"""

import datetime as dt
import json
import os
import urllib.request

from db import get_conn
from parsers import classify_view_dimension, parse_catalog_html

CATALOG_URL = "https://ibis.doh.nm.gov/indicator/index/Table.html"
UA = os.environ.get(
    "NM_SIBI_UA",
    "NM-SIBI-OpenSource-Harvester/0.2 (+https://github.com/gustavochanchien/nm-sibi; polite rate-limited)",
)

# High-priority flagship indicators for initial seed harvest (covering core mortality,
# substance use, maternal/infant, chronic disease, ED/hospitalization, infectious & SDOH)
PRIORITY_KEYWORDS = (
    "alcoholrelateddth",
    "drugoverdosedth",
    "suicidedth",
    "infmort",
    "prenatal",
    "birthadol",
    "lowbirthwt",
    "diab",
    "heartdis",
    "cancer",
    "acsconded",
    "acscondhosp",
    "syphilis",
    "lifeexpect",
    "obesity",
    "mentalhlth",
    "firearm",
    "mvcdth",
    "unins",
    "pov",
)


def compute_priority(ind_name: str, view_name: str, dim: str) -> int:
    nl = ind_name.lower()
    is_flagship = any(k in nl for k in PRIORITY_KEYWORDS)
    if is_flagship and dim in ("county", "year", "raceth", "urban_rural"):
        return 1
    if dim in ("county", "year", "raceth"):
        return 2
    return 3


def main():
    print(f"Fetching NM-IBIS master indicator catalog from {CATALOG_URL} ...")
    req = urllib.request.Request(
        CATALOG_URL,
        headers={"User-Agent": UA},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw_html = resp.read().decode("latin1", errors="replace")

    indicators = parse_catalog_html(raw_html)
    print(f"Parsed {len(indicators)} official NM-IBIS indicators.")

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    conn = get_conn()
    cur = conn.cursor()

    n_views = 0
    n_p1 = 0
    for ind in indicators:
        p_ind = 1 if any(k in ind["name"].lower() for k in PRIORITY_KEYWORDS) else 2
        cur.execute(
            """
            INSERT INTO indicators (
                name, title, org_unit_name, org_unit_title,
                data_source_names, data_source_titles, published_date,
                summary_url, priority, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                title=excluded.title,
                org_unit_name=excluded.org_unit_name,
                org_unit_title=excluded.org_unit_title,
                data_source_names=excluded.data_source_names,
                data_source_titles=excluded.data_source_titles,
                published_date=excluded.published_date,
                priority=excluded.priority,
                updated_at=excluded.updated_at
            """,
            (
                ind["name"],
                ind["title"],
                ind["org_unit_name"],
                ind["org_unit_title"],
                json.dumps(ind["data_source_names"]),
                json.dumps(ind["data_source_titles"]),
                ind["published_date"],
                ind["summary_url"],
                p_ind,
                now,
            ),
        )
        for vname in ind["views"]:
            dim = classify_view_dimension(vname)
            vp = compute_priority(ind["name"], vname, dim)
            if vp == 1:
                n_p1 += 1
            vurl = f"https://ibis.doh.nm.gov/indicator/view/{vname}.html"
            cur.execute(
                """
                INSERT INTO views (view_name, indicator_name, dimension_type, source_url, priority)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(view_name) DO UPDATE SET
                    dimension_type=excluded.dimension_type,
                    priority=excluded.priority
                """,
                (vname, ind["name"], dim, vurl, vp),
            )
            n_views += 1

    conn.commit()
    conn.close()
    print(f"Catalog synced into SQLite: {len(indicators)} indicators, {n_views} views queued ({n_p1} Priority-1 flagship views).")


if __name__ == "__main__":
    main()
