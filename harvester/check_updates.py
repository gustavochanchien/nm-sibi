#!/usr/bin/env python3
"""
Low-Cost NM-IBIS Change-Detection & Update Verification Sentinel (< 27 polite requests).
Detects exactly what changed on official ibis.doh.nm.gov without re-harvesting everything:
  1. Layer 1 (1 request): diffs publishedDate across all 153 Indicator Reports -> re-queues ONLY changed indicators.
  2. Layer 2 (13 requests): inspects each IBIS-Q module's canary builder for new Max Year or Population Vintage revision.
  3. Provisional Canary (optional --canary, 13 tiny state-total queries): hashes latest 3 years' (num, denom, val)
     to catch silent retroactive revisions to provisional 2024-2025 vital/ED counts.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db import get_conn
from ibisq_harvester import execute_ibisq_cube, inspect_builder_html
from parsers import parse_catalog_html

CATALOG_URL = "https://ibis.doh.nm.gov/indicator/index/Table.html"
UA = "NM-SIBI-OpenSource-Sentinel/0.2 (+low-cost freshness verifier)"


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()[:16]


def check_layer1_updates(conn) -> dict:
    """1-request check against Table.html publishedDate across all 153 indicators."""
    req = urllib.request.Request(CATALOG_URL, headers={"User-Agent": UA})
    html_text = urllib.request.urlopen(req, timeout=25).read().decode("latin1", errors="replace")
    live_items = parse_catalog_html(html_text)
    existing = {
        r["name"]: (r["published_date"] or "")
        for r in conn.execute("SELECT name, published_date FROM indicators").fetchall()
    }
    changed = []
    added = []
    for it in live_items:
        name = it["name"]
        pub = it["published_date"] or ""
        if name not in existing:
            added.append(name)
        elif pub and pub != existing[name]:
            changed.append({"name": name, "old": existing[name], "new": pub})
            conn.execute("UPDATE indicators SET published_date = ? WHERE name = ?", (pub, name))
            conn.execute("UPDATE views SET status = 'pending' WHERE indicator_name = ?", (name,))
    conn.commit()
    return {"checked": len(live_items), "changed": changed, "added": added}


def check_layer2_updates(conn, run_canary: bool = True, delay: float = 1.5) -> dict:
    """Inspect each IBIS-Q module's canary builder for new years, pop-vintage notes, or provisional revisions."""
    mods = conn.execute("SELECT * FROM ibisq_modules ORDER BY module_key").fetchall()
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    changed_mods = []

    for idx, m in enumerate(mods, 1):
        mkey = m["module_key"]
        canary_path = m["canary_builder"]
        if not canary_path:
            continue
        b = conn.execute(
            "SELECT builder_url, submit_url, result_url FROM ibisq_builders WHERE builder_path = ?",
            (canary_path,),
        ).fetchone()
        if not b:
            continue

        reasons = []
        new_max_year = m["max_year"] or ""
        new_vintage_hash = m["pop_vintage_hash"] or ""
        new_canary_hash = m["canary_hash"] or ""

        try:
            if run_canary:
                res = execute_ibisq_cube(
                    b["builder_url"],
                    b["submit_url"],
                    b["result_url"],
                    {"geo": "GeoState", "cat": "YearProxy", "ser": "", "years": "recent_3"},
                    delay_step=0.5,
                )
                meta = res["meta"]
                sig_rows = [
                    (r["category_title"], r["measure_value"], r["numerator"], r["denominator"])
                    for r in res.get("records", [])
                ]
                new_canary_hash = sha16(json.dumps(sig_rows, sort_keys=True)) if sig_rows else new_canary_hash
            else:
                req = urllib.request.Request(b["builder_url"], headers={"User-Agent": UA})
                html_text = urllib.request.urlopen(req, timeout=25).read().decode("latin1", errors="replace")
                meta = inspect_builder_html(html_text)

            new_max_year = meta.get("max_year") or new_max_year
            new_vintage_hash = sha16(meta.get("vintage_text") or "")

            if m["max_year"] and new_max_year and new_max_year != m["max_year"]:
                reasons.append(f"New year available ({m['max_year']} -> {new_max_year})")
            if m["pop_vintage_hash"] and new_vintage_hash != m["pop_vintage_hash"]:
                reasons.append("Population/data vintage notice revised")
            if run_canary and m["canary_hash"] and new_canary_hash and new_canary_hash != m["canary_hash"]:
                reasons.append("Recent 3-yr provisional state counts/rates revised")

            if reasons:
                changed_mods.append({"module": mkey, "reasons": reasons})
                conn.execute(
                    "UPDATE ibisq_cubes SET status='stale' WHERE module_key=? AND status='done'",
                    (mkey,),
                )
            conn.execute(
                """
                UPDATE ibisq_modules
                SET max_year=?, pop_vintage_hash=?, canary_hash=?, last_checked_at=?,
                    needs_update=?, update_reason=?
                WHERE module_key=?
                """,
                (
                    new_max_year, new_vintage_hash, new_canary_hash, now,
                    1 if reasons else 0, "; ".join(reasons), mkey,
                ),
            )
            conn.commit()
            status_lbl = f"UPDATE ({'; '.join(reasons)})" if reasons else f"Fresh (max_year={new_max_year or 'n/a'})"
            print(f"  [{idx}/{len(mods)}] {mkey:8s}: {status_lbl}", flush=True)
        except Exception as exc:
            print(f"  [{idx}/{len(mods)}] {mkey:8s}: check warning ({exc})", flush=True)

        if idx < len(mods) and delay > 0:
            time.sleep(delay)

    return {"checked_modules": len(mods), "changed_modules": changed_mods}


def run_sentinel(run_canary: bool = True, delay: float = 1.5) -> dict:
    conn = get_conn()
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    print("[sentinel] Checking Layer 1 Indicator Report publishedDates (1 request)...", flush=True)
    l1 = check_layer1_updates(conn)
    print(f"[sentinel] Layer 1: {l1['checked']} checked, {len(l1['changed'])} updated, {len(l1['added'])} new.", flush=True)

    print(f"[sentinel] Checking Layer 2 IBIS-Q modules (canary={run_canary})...", flush=True)
    l2 = check_layer2_updates(conn, run_canary=run_canary, delay=delay)

    l1_n = len(l1["changed"]) + len(l1["added"])
    l2_n = len(l2["changed_modules"])
    if l1_n == 0 and l2_n == 0:
        summary = f"Up to date ({l1['checked']} indicators, {l2['checked_modules']} IBIS-Q modules verified)"
    else:
        summary = f"Updates queued: {l1_n} indicators, {l2_n} IBIS-Q modules"

    details = {"layer1": l1, "layer2": l2}
    conn.execute(
        """
        INSERT INTO freshness_checks (checked_at, layer1_changed, layer2_modules_changed, summary, details_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (now, l1_n, l2_n, summary, json.dumps(details)),
    )
    conn.commit()
    conn.close()
    print(f"[sentinel] Complete: {summary}", flush=True)
    return {"summary": summary, **details}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="NM-IBIS low-cost freshness & change-detection sentinel")
    ap.add_argument("--no-canary", action="store_true", help="Skip 3-year state canary queries (HTML metadata only)")
    ap.add_argument("--delay", type=float, default=1.5, help="Delay between module checks")
    args = ap.parse_args()
    run_sentinel(run_canary=not args.no_canary, delay=args.delay)
