#!/usr/bin/env python3
"""
Long-running polite NM-IBIS harvester daemon.
- Phase 1: Harvests Layer-1 Indicator Report views.
- Phase 2: Seamlessly transitions to Layer-2 IBIS-Q builder schema indexing
  across NM-IBIS modules.
- Automatically compiles both JSON web shards and Zstd Parquet archives.
- Periodically runs the low-cost freshness sentinel (<27 requests) to catch
  new annual releases or retroactive population/provisional revisions.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harvester"))

from check_updates import run_sentinel  # noqa: E402
from db import DATA_DIR, get_conn  # noqa: E402
from ibisq_schema import build_schema_index, inspect_next_builder  # noqa: E402
from parsers import parse_view_html  # noqa: E402

STATUS_FILE = DATA_DIR / "harvester_status.json"
STOP_REQUESTED = False
UA = os.environ.get(
    "NM_SIBI_UA",
    "NM-SIBI-OpenSource-Harvester/0.2 (+https://github.com/gustavochanchien/nm-sibi; polite rate-limited civic data mirror)",
)


def _handle_stop(signum, _frame):
    global STOP_REQUESTED
    STOP_REQUESTED = True
    print(f"[nm-sibi] Received signal {signum}; finishing current step and saving cleanly...", flush=True)


def write_status(payload: dict) -> None:
    payload["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    tmp = STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2))
    tmp.replace(STATUS_FILE)


def fetch_view(url: str, etag: str | None = None, last_modified: str | None = None):
    headers = {"User-Agent": UA}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as resp:
        return (
            resp.status,
            resp.headers.get("ETag"),
            resp.headers.get("Last-Modified"),
            resp.read().decode("latin1", errors="replace"),
        )


def rebuild_outputs() -> bool:
    ok_all = True
    for script in ("build_web_shards.py", "build_parquet.py"):
        try:
            res = subprocess.run(
                [sys.executable, str(ROOT / "harvester" / script)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=180,
            )
            if res.returncode == 0:
                print(f"[nm-sibi] {res.stdout.strip()}", flush=True)
            else:
                ok_all = False
                print(f"[nm-sibi] {script} error: {res.stderr.strip()}", flush=True)
        except Exception as exc:
            ok_all = False
            print(f"[nm-sibi] {script} exception: {exc}", flush=True)
    try:
        build_schema_index()
    except Exception as exc:
        ok_all = False
        print(f"[nm-sibi] build_schema_index exception: {exc}", flush=True)
    return ok_all


def auto_deploy_hosting(state: dict) -> bool:
    """Build Vite bundle and deploy fresh shards to Firebase Hosting (opt-in)."""
    project = os.environ.get("NM_SIBI_FIREBASE_PROJECT", "").strip()
    account = os.environ.get("NM_SIBI_FIREBASE_ACCOUNT", "").strip()
    deploy_url = os.environ.get("NM_SIBI_DEPLOY_URL", "").strip()
    target_label = deploy_url or (f"Firebase project '{project}'" if project else "Firebase Hosting")

    npm_bin = shutil.which("npm") or "npm"
    npx_bin = shutil.which("npx") or "npx"

    print(f"[nm-sibi] Auto-deploying freshly harvested shards to {target_label} ...", flush=True)
    state["state"] = "deploying"
    state["current_view"] = "firebase hosting"
    write_status(state)
    try:
        b = subprocess.run(
            [npm_bin, "run", "build"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=180,
        )
        if b.returncode != 0:
            err = (b.stderr or b.stdout or "vite build failed").strip().splitlines()[-1][:180]
            state["last_deploy_status"] = "error"
            state["last_deploy_error"] = f"build: {err}"
            print(f"[nm-sibi] Auto-deploy build failed: {err}", flush=True)
            return False

        deploy_cmd = [
            npx_bin,
            "--yes",
            "firebase-tools",
            "deploy",
            "--only",
            "hosting",
            "--non-interactive",
        ]
        if project:
            deploy_cmd.extend(["--project", project])
        if account:
            deploy_cmd.extend(["--account", account])

        d = subprocess.run(
            deploy_cmd,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=240,
        )
        out_all = f"{d.stdout}\n{d.stderr}"
        if d.returncode == 0:
            now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
            state["last_deploy_at"] = now_iso
            state["last_deploy_status"] = "ok"
            state["last_deploy_error"] = ""
            print(f"[nm-sibi] Auto-deploy complete -> {target_label} ({now_iso})", flush=True)
            return True

        if "Authentication Error" in out_all or "login --reauth" in out_all or "invalid_grant" in out_all:
            state["last_deploy_status"] = "auth_expired"
            state["last_deploy_error"] = "Firebase OAuth expired — run: npx firebase-tools login --reauth"
            print("[nm-sibi] Auto-deploy paused: Firebase OAuth expired (run login --reauth).", flush=True)
        else:
            last_line = [ln for ln in out_all.strip().splitlines() if ln.strip()][-1:]
            msg = (last_line[0] if last_line else "deploy failed")[:180]
            state["last_deploy_status"] = "error"
            state["last_deploy_error"] = msg
            print(f"[nm-sibi] Auto-deploy error: {msg}", flush=True)
        return False
    except Exception as exc:
        state["last_deploy_status"] = "error"
        state["last_deploy_error"] = str(exc)[:180]
        print(f"[nm-sibi] Auto-deploy exception: {exc}", flush=True)
        return False


def polite_sleep(seconds: float) -> None:
    end = time.monotonic() + seconds
    while not STOP_REQUESTED and time.monotonic() < end:
        time.sleep(min(0.5, max(0.05, end - time.monotonic())))


def next_pending_view(conn):
    return conn.execute(
        """
        SELECT view_name, indicator_name, dimension_type, source_url, etag, last_modified
        FROM views
        WHERE status = 'pending'
        ORDER BY priority ASC,
                 CASE dimension_type
                   WHEN 'county' THEN 1
                   WHEN 'year' THEN 2
                   WHEN 'raceth' THEN 3
                   WHEN 'urban_rural' THEN 4
                   WHEN 'sex' THEN 5
                   ELSE 6
                 END ASC,
                 indicator_name ASC,
                 view_name ASC
        LIMIT 1
        """
    ).fetchone()


def maybe_run_weekly_freshness(conn) -> bool:
    row = conn.execute("SELECT checked_at FROM freshness_checks ORDER BY id DESC LIMIT 1").fetchone()
    if row and row["checked_at"]:
        try:
            last_dt = dt.datetime.fromisoformat(row["checked_at"].replace("Z", "+00:00"))
            if (dt.datetime.now(dt.timezone.utc) - last_dt).days < 7:
                return False
        except Exception:
            pass
    print("[nm-sibi] Running weekly low-cost NM-IBIS freshness verification...", flush=True)
    run_sentinel(run_canary=True, delay=1.5)
    return True


def main():
    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    ap = argparse.ArgumentParser(description="NM-SIBI polite continuous harvester daemon (Layer 1 + IBIS-Q Cubes)")
    ap.add_argument("--delay", type=float, default=4.5, help="Base delay in seconds between requests")
    ap.add_argument("--rebuild-every", type=int, default=10, help="Rebuild JSON shards + Parquet every N items")
    ap.add_argument("--daily-cap", type=int, default=120, help="Starting max items harvested per 24h window")
    ap.add_argument("--ramp-step", type=int, default=10, help="Increase daily cap by N after each clean day/batch (0 = fixed)")
    ap.add_argument("--max-daily-cap", type=int, default=350, help="Polite upper ceiling for auto-calibrated daily cap")
    ap.add_argument(
        "--auto-deploy",
        action="store_true",
        default=os.environ.get("NM_SIBI_AUTO_DEPLOY", "").lower() in ("1", "true", "yes"),
        help="Automatically run `npm run build` and `firebase deploy --only hosting` after shard rebuilds (or set NM_SIBI_AUTO_DEPLOY=1)",
    )
    args = ap.parse_args()

    rate_file = DATA_DIR / "rate_limit_calibration.json"
    cal = {"effective_cap": args.daily_cap, "ceiling_hit": None, "locked": False, "history": []}
    if rate_file.exists():
        try:
            cal.update(json.loads(rate_file.read_text()))
        except Exception:
            pass
    effective_cap = int(cal.get("effective_cap") or args.daily_cap)
    if effective_cap < args.daily_cap and not cal.get("locked"):
        effective_cap = args.daily_cap
    effective_cap = min(effective_cap, args.max_daily_cap)

    def save_cal():
        cal["effective_cap"] = effective_cap
        cal["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        rate_file.write_text(json.dumps(cal, indent=2))

    def lock_ceiling(http_code: int, current_day_count: int):
        nonlocal effective_cap
        safe_cap = max(80, current_day_count - 20)
        cal["ceiling_hit"] = current_day_count
        cal["locked"] = True
        cal["history"].append({
            "day": day_key,
            "fetched": current_day_count,
            "result": f"http_{http_code}_ceiling",
            "locked_cap": safe_cap,
        })
        effective_cap = safe_cap
        save_cal()
        state["daily_cap"] = effective_cap
        state["cap_locked"] = True
        state["ceiling_hit"] = current_day_count
        print(
            f"[nm-sibi] Hit HTTP {http_code} at {current_day_count} reqs today — locking safe daily cap to {effective_cap}!",
            flush=True,
        )

    save_cal()
    print(
        f"[nm-sibi] Polite harvester daemon started (delay={args.delay}s, cap={effective_cap}, ramp=+{args.ramp_step}/step up to {args.max_daily_cap}, locked={cal.get('locked')})",
        flush=True,
    )

    session_fetched = 0
    since_rebuild = 0
    day_key = dt.date.today().isoformat()
    day_fetched = 0

    # Resume today's counter and last deploy/build timestamps if daemon restarted
    prev_build_at = None
    prev_deploy_at = None
    prev_deploy_status = ""
    prev_deploy_err = ""
    if STATUS_FILE.exists():
        try:
            prev = json.loads(STATUS_FILE.read_text())
            if prev.get("day_key") == day_key:
                day_fetched = int(prev.get("day_fetched") or 0)
            prev_build_at = prev.get("last_shard_build_at")
            prev_deploy_at = prev.get("last_deploy_at")
            prev_deploy_status = prev.get("last_deploy_status") or ""
            prev_deploy_err = prev.get("last_deploy_error") or ""
        except Exception:
            pass

    deploy_dirty = bool(prev_build_at and (not prev_deploy_at or prev_build_at > prev_deploy_at))

    state = {
        "state": "running",
        "phase": "layer1",
        "delay_s": args.delay,
        "daily_cap": effective_cap,
        "cap_locked": bool(cal.get("locked")),
        "ceiling_hit": cal.get("ceiling_hit"),
        "session_fetched": 0,
        "day_key": day_key,
        "day_fetched": day_fetched,
        "current_view": "",
        "last_view": "",
        "last_ok_at": None,
        "last_shard_build_at": prev_build_at,
        "last_deploy_at": prev_deploy_at,
        "last_deploy_status": prev_deploy_status,
        "last_deploy_error": prev_deploy_err,
        "backoff_until": None,
        "last_error": "",
    }
    write_status(state)

    while not STOP_REQUESTED:
        today = dt.date.today().isoformat()
        if today != day_key:
            # Clean day rollover: if yesterday finished cleanly without rate-limit, ramp up by +ramp_step
            if args.ramp_step > 0 and not cal.get("locked") and day_fetched >= effective_cap and effective_cap < args.max_daily_cap:
                effective_cap = min(args.max_daily_cap, effective_cap + args.ramp_step)
                cal["history"].append({"day": day_key, "fetched": day_fetched, "result": "clean_ramp", "next_cap": effective_cap})
                save_cal()
                print(f"[nm-sibi] Clean day ({day_fetched} reqs) — politely ramping daily cap to {effective_cap}", flush=True)
            day_key = today
            day_fetched = 0
            state["day_key"] = day_key
            state["day_fetched"] = 0
            state["daily_cap"] = effective_cap

        if day_fetched >= effective_cap:
            if since_rebuild > 0:
                if rebuild_outputs():
                    state["last_shard_build_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
                    deploy_dirty = True
                since_rebuild = 0
            if deploy_dirty and args.auto_deploy:
                auto_deploy_hosting(state)
                deploy_dirty = False
            state["state"] = "daily_cap"
            state["current_view"] = ""
            write_status(state)
            polite_sleep(300)
            continue

        conn = get_conn()
        row = next_pending_view(conn)

        # ── Phase 1: Layer 1 Indicator Views ──
        if row is not None:
            vname = row["view_name"]
            ind = row["indicator_name"]
            url = row["source_url"]
            now = dt.datetime.now(dt.timezone.utc).isoformat()
            state["phase"] = "layer1"
            state["state"] = "fetching"
            state["current_view"] = vname
            state["backoff_until"] = None
            write_status(state)

            try:
                status, etag, lm, body = fetch_view(url, row["etag"], row["last_modified"])
                parsed = parse_view_html(body)
                if parsed.get("parse_status") == "MOD_QOS_BLOCKED":
                    lock_ceiling(503, day_fetched)
                    day_fetched = effective_cap
                    state["state"] = "backoff"
                    state["day_fetched"] = day_fetched
                    state["last_error"] = f"Soft mod_qos ceiling at {cal['ceiling_hit']} — cap locked to {effective_cap}/day"
                    write_status(state)
                    conn.close()
                    polite_sleep(300)
                    continue
                recs = parsed["records"]

                cur = conn.cursor()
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
                session_fetched += 1
                day_fetched += 1
                since_rebuild += 1
                state["session_fetched"] = session_fetched
                state["day_fetched"] = day_fetched
                state["last_view"] = vname
                state["last_ok_at"] = now
                state["last_error"] = ""
                print(f"[nm-sibi] L1 OK {vname} ({row['dimension_type']}): {len(recs)} rows [today {day_fetched}/{effective_cap}]", flush=True)
            except urllib.error.HTTPError as e:
                if e.code == 304:
                    conn.execute("UPDATE views SET status='done', http_status=304, fetched_at=? WHERE view_name=?", (now, vname))
                    conn.commit()
                elif e.code in (429, 503):
                    lock_ceiling(e.code, day_fetched)
                    day_fetched = effective_cap
                    state["state"] = "backoff"
                    state["day_fetched"] = day_fetched
                    state["last_error"] = f"HTTP {e.code} ceiling at {cal['ceiling_hit']} — cap locked to {effective_cap}/day"
                    write_status(state)
                    conn.close()
                    polite_sleep(300)
                    continue
                else:
                    conn.execute(
                        "UPDATE views SET status='error', http_status=?, fetched_at=?, error_message=? WHERE view_name=?",
                        (e.code, now, str(e), vname),
                    )
                    conn.commit()
                    state["last_error"] = f"{vname}: HTTP {e.code}"
            except Exception as e:
                conn.execute(
                    "UPDATE views SET status='error', fetched_at=?, error_message=? WHERE view_name=?",
                    (now, str(e), vname),
                )
                conn.commit()
                state["last_error"] = f"{vname}: {e}"
            finally:
                conn.close()

        # ── Phase 2: Lightweight IBIS-Q Builder Form Schema Indexing (Zero Heavy SAS Queries!) ──
        else:
            state["phase"] = "layer2_schemas"
            state["state"] = "fetching"
            write_status(state)
            try:
                out = inspect_next_builder(conn)
                if out is None:
                    if since_rebuild > 0:
                        if rebuild_outputs():
                            state["last_shard_build_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
                            deploy_dirty = True
                        since_rebuild = 0
                    if deploy_dirty and args.auto_deploy:
                        auto_deploy_hosting(state)
                        deploy_dirty = False
                    maybe_run_weekly_freshness(conn)
                    conn.close()
                    state["state"] = "complete"
                    state["current_view"] = ""
                    write_status(state)
                    polite_sleep(600)
                    continue

                now = dt.datetime.now(dt.timezone.utc).isoformat()
                session_fetched += 1
                day_fetched += 1
                if out["status"] == "ok":
                    since_rebuild += 1
                state["session_fetched"] = session_fetched
                state["day_fetched"] = day_fetched
                state["last_view"] = out["builder_path"]
                state["last_ok_at"] = now
                state["last_error"] = ""
                print(
                    f"[nm-sibi] SCHEMA {out['status'].upper()} [{out['module_key']}] {out['title']} ({out['years']} yrs) [today {day_fetched}/{effective_cap}]",
                    flush=True,
                )
            except urllib.error.HTTPError as e:
                if e.code in (429, 503):
                    lock_ceiling(e.code, day_fetched)
                    day_fetched = effective_cap
                    state["state"] = "backoff"
                    state["day_fetched"] = day_fetched
                    state["last_error"] = f"HTTP {e.code} ceiling at {cal['ceiling_hit']} — cap locked to {effective_cap}/day"
                    write_status(state)
                    conn.close()
                    polite_sleep(300)
                    continue
                state["last_error"] = f"Schema HTTP {e.code}"
            except Exception as exc:
                state["last_error"] = f"Schema err: {exc}"
            finally:
                try:
                    conn.close()
                except Exception:
                    pass

        if since_rebuild >= args.rebuild_every:
            if rebuild_outputs():
                state["last_shard_build_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
                deploy_dirty = True
            since_rebuild = 0

        state["state"] = "sleeping"
        state["current_view"] = ""
        write_status(state)
        polite_sleep(args.delay * random.uniform(0.8, 1.25))

    if since_rebuild > 0:
        if rebuild_outputs():
            state["last_shard_build_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    state["state"] = "stopped"
    state["current_view"] = ""
    write_status(state)
    print("[nm-sibi] Harvester daemon stopped cleanly.", flush=True)


if __name__ == "__main__":
    main()
