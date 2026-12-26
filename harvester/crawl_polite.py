#!/usr/bin/env python3
"""
Step 2 of NM-SIBI Harvester:
Polite, resumable, checkpointed NM-IBIS view crawler respecting Apache mod_qos.
Run incrementally (e.g. nightly cron `--limit 60 --delay 4.5`) to harvest all
200+ indicators over weeks without stressing NMDOH infrastructure.
"""

import argparse
import datetime as dt
import random
import time
import urllib.error
import urllib.request

from db import get_conn
from parsers import parse_view_html


def fetch_view(url: str, etag: str | None = None, last_modified: str | None = None):
    headers = {"User-Agent": "NM-SIBI-OpenSource-Harvester/0.1 (polite rate-limited civic data mirror)"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return (
            resp.status,
            resp.headers.get("ETag"),
            resp.headers.get("Last-Modified"),
            resp.read().decode("latin1", errors="replace"),
        )


def main():
    ap = argparse.ArgumentParser(description="Polite resumable NM-IBIS harvester")
    ap.add_argument("--limit", type=int, default=45, help="Max views to fetch in this run (default: 45)")
    ap.add_argument("--delay", type=float, default=3.5, help="Base delay in seconds between requests (jittered ±25%%)")
    ap.add_argument("--priority", type=int, default=0, help="Filter by priority (1, 2, 3; 0 = all ordered by priority)")
    ap.add_argument("--dimension", type=str, default="", help="Filter by dimension_type (county, year, raceth, urban_rural, sex)")
    ap.add_argument("--indicator", type=str, default="", help="Harvest only views for a specific indicator name")
    ap.add_argument("--max-per-indicator", type=int, default=4, help="Max views per indicator in a single run (spreads breadth)")
    args = ap.parse_args()

    conn = get_conn()
    cur = conn.cursor()

    where = ["status = 'pending'"]
    params = []
    if args.priority in (1, 2, 3):
        where.append("priority = ?")
        params.append(args.priority)
    if args.dimension:
        where.append("dimension_type = ?")
        params.append(args.dimension)
    if args.indicator:
        where.append("indicator_name = ?")
        params.append(args.indicator)

    # Order to prefer diverse flagship indicators across county, year, raceth first
    sql = f"""
        SELECT view_name, indicator_name, dimension_type, source_url, etag, last_modified
        FROM views
        WHERE {' AND '.join(where)}
        ORDER BY priority ASC,
                 CASE dimension_type
                   WHEN 'county' THEN 1
                   WHEN 'year' THEN 2
                   WHEN 'raceth' THEN 3
                   WHEN 'urban_rural' THEN 4
                   ELSE 5
                 END ASC,
                 indicator_name ASC,
                 view_name ASC
    """
    candidates = cur.execute(sql, params).fetchall()

    # Apply max-per-indicator breadth cap so seed runs cover many distinct health topics
    selected = []
    per_ind = {}
    for row in candidates:
        ind = row["indicator_name"]
        if not args.indicator and per_ind.get(ind, 0) >= args.max_per_indicator:
            continue
        selected.append(row)
        per_ind[ind] = per_ind.get(ind, 0) + 1
        if len(selected) >= args.limit:
            break

    print(f"Queued {len(selected)} views for polite harvest (base delay {args.delay}s)...")
    done_cnt = 0
    obs_total = 0

    for idx, row in enumerate(selected, 1):
        vname = row["view_name"]
        ind = row["indicator_name"]
        url = row["source_url"]
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        try:
            status, etag, lm, body = fetch_view(url, row["etag"], row["last_modified"])
            parsed = parse_view_html(body)
            recs = parsed["records"]

            cur.execute("DELETE FROM observations WHERE view_name = ?", (vname,))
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
                        vname, ind, r["row_id"],
                        r["category_code"], r["category_title"], r["category_sort"],
                        r["series_code"], r["series_title"], r["series_sort"],
                        r["constant_code"], r["constant_title"], r["constant_sort"],
                        r["measure_value"], r["measure_title"], r["lcl"], r["ucl"],
                        r["numerator"], r["denominator"], r["value_attr"], r["note"],
                    )
                    for r in recs
                ],
            )
            cur.execute(
                """
                UPDATE views
                SET status='done', http_status=?, etag=?, last_modified=?, fetched_at=?, record_count=?, error_message=NULL
                WHERE view_name=?
                """,
                (status, etag, lm, now, len(recs), vname),
            )
            if parsed["measure_title"] or parsed["data_notes"]:
                cur.execute(
                    """
                    UPDATE indicators
                    SET measure_title = CASE WHEN ? != '' THEN ? ELSE COALESCE(measure_title, '') END,
                        rate_base = CASE WHEN ? != '' THEN ? ELSE COALESCE(rate_base, ?) END,
                        data_notes = CASE WHEN ? != '' THEN ? ELSE COALESCE(data_notes, '') END
                    WHERE name = ?
                    """,
                    (
                        parsed["measure_title"], parsed["measure_title"],
                        parsed["measure_title"], parsed["rate_base"], parsed["rate_base"],
                        parsed["data_notes"], parsed["data_notes"],
                        ind,
                    ),
                )
            conn.commit()
            done_cnt += 1
            obs_total += len(recs)
            print(f"  [{idx}/{len(selected)}] OK {vname} ({row['dimension_type']}): {len(recs)} rows")
        except urllib.error.HTTPError as e:
            if e.code == 304:
                cur.execute("UPDATE views SET status='done', http_status=304, fetched_at=? WHERE view_name=?", (now, vname))
                conn.commit()
                print(f"  [{idx}/{len(selected)}] 304 Not Modified {vname}")
            elif e.code in (429, 503):
                print(f"  [{idx}/{len(selected)}] Rate-limited ({e.code}) on {vname} — pausing 30s and stopping run politely.")
                time.sleep(30)
                break
            else:
                cur.execute(
                    "UPDATE views SET status='error', http_status=?, fetched_at=?, error_message=? WHERE view_name=?",
                    (e.code, now, str(e), vname),
                )
                conn.commit()
                print(f"  [{idx}/{len(selected)}] HTTP {e.code} {vname}")
        except Exception as e:
            cur.execute(
                "UPDATE views SET status='error', fetched_at=?, error_message=? WHERE view_name=?",
                (now, str(e), vname),
            )
            conn.commit()
            print(f"  [{idx}/{len(selected)}] ERR {vname}: {e}")

        if idx < len(selected):
            jitter = args.delay * random.uniform(0.75, 1.25)
            time.sleep(jitter)

    remaining = cur.execute("SELECT COUNT(*) FROM views WHERE status = 'pending'").fetchone()[0]
    conn.close()
    print(f"Run complete: {done_cnt} views harvested ({obs_total} observations). {remaining} views still pending in queue.")


if __name__ == "__main__":
    main()
