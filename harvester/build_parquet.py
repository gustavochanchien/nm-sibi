#!/usr/bin/env python3
"""
Compile NM-SIBI SQLite archives (Layer 1 Indicator Reports + Layer 2 IBIS-Q Margin Cubes)
into ultra-compact Zstd-compressed Apache Parquet files (data/parquet/*.parquet)
AND build a lightweight browser-ready IBIS-Q cube index (public/data/ibisq_index.json
+ compact columnar JSON shards in public/data/cubes/) with empirically verified
rate_base, clean unit_label, higher_is_better polarity, and human-readable titles.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_web_shards import infer_higher_is_better, infer_rate_base_and_unit
from db import DATA_DIR, ROOT, get_conn

PARQUET_DIR = DATA_DIR / "parquet"
PARQUET_DIR.mkdir(parents=True, exist_ok=True)
PUB_DATA = ROOT / "public" / "data"
CUBES_DIR = PUB_DATA / "cubes"
CUBES_DIR.mkdir(parents=True, exist_ok=True)

SLICE_LABELS = {
    "cnty_year": "County × Year (2000–Present)",
    "cnty_raceth": "County × Race/Ethnicity",
    "state_year_raceth": "Statewide × Year × Race/Ethnicity",
    "sarea_latest": "108 NM Small Areas",
}


def humanize_cube_title(raw_title: str, builder_path: str, measure_title: str) -> str:
    """Replace scraped placeholder titles like 'customize' with clean human-readable names."""
    cand = (measure_title or "").strip()
    cand = re.sub(r"^Query Builder for\s+", "", cand, flags=re.I)
    cand = re.sub(r"^New Mexico\s+", "", cand, flags=re.I)
    if cand and cand.lower() not in ("customize", "query", "builder", "select") and len(cand) > 6:
        return cand
    rt = (raw_title or "").strip()
    if rt and rt.lower() not in ("customize", "query", "builder", "select") and len(rt) > 4:
        return rt
    # Fallback: parse builder_path e.g. birth/BirthCntyPop/BirthRate.html -> Birth Rate
    stem = builder_path.split("/")[-1].replace(".html", "")
    pretty = re.sub(r"([a-z])([A-Z])", r"\1 \2", stem)
    pretty = pretty.replace("_", " ").strip()
    mod = builder_path.split("/")[0].upper()
    return f"{pretty} ({mod})"


def write_parquet_table(out_path: Path, columns: dict[str, list]) -> int:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        return 0
    if not columns or not next(iter(columns.values())):
        return 0
    table = pa.table(columns)
    pq.write_table(table, str(out_path), compression="zstd", compression_level=9)
    return out_path.stat().st_size


def slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()


def build_all() -> dict:
    conn = get_conn()
    stats = {"parquet_files": {}, "cubes_ready": 0, "cube_obs": 0}

    # 1. Layer 1 Indicator Observations -> Zstd Parquet
    l1_rows = conn.execute(
        """
        SELECT o.indicator_name, o.view_name, v.dimension_type,
               o.category_code, o.category_title, o.series_title, o.constant_title,
               o.measure_value, o.lcl, o.ucl, o.numerator, o.denominator, o.value_attr
        FROM observations o
        JOIN views v ON v.view_name = o.view_name
        """
    ).fetchall()
    if l1_rows:
        cols = {
            "indicator_name": [r["indicator_name"] for r in l1_rows],
            "view_name": [r["view_name"] for r in l1_rows],
            "dimension": [r["dimension_type"] for r in l1_rows],
            "category_code": [r["category_code"] or "" for r in l1_rows],
            "category_title": [r["category_title"] or "" for r in l1_rows],
            "series_title": [r["series_title"] or "" for r in l1_rows],
            "period": [r["constant_title"] or "" for r in l1_rows],
            "value": [r["measure_value"] for r in l1_rows],
            "lcl": [r["lcl"] for r in l1_rows],
            "ucl": [r["ucl"] for r in l1_rows],
            "numerator": [r["numerator"] for r in l1_rows],
            "denominator": [r["denominator"] for r in l1_rows],
            "attr": [r["value_attr"] or "" for r in l1_rows],
        }
        sz = write_parquet_table(PARQUET_DIR / "layer1_indicators.parquet", cols)
        if sz:
            stats["parquet_files"]["layer1_indicators.parquet"] = sz

    # 2. Layer 2 IBIS-Q Observations per module -> Zstd Parquet + columnar web shards
    modules = conn.execute("SELECT * FROM ibisq_modules ORDER BY module_key").fetchall()
    cubes_done = conn.execute(
        """
        SELECT c.*, b.title AS builder_title, b.builder_url, b.result_url
        FROM ibisq_cubes c
        JOIN ibisq_builders b ON b.builder_path = c.builder_path
        WHERE c.status = 'done' AND c.record_count > 0
        ORDER BY c.module_key, c.builder_path, c.slice_name
        """
    ).fetchall()

    by_mod: dict[str, list] = {}
    index_cubes = []
    for c in cubes_done:
        obs = conn.execute(
            """
            SELECT category_code, category_title, fips, series_code, series_title,
                   constant_title, measure_value, lcl, ucl, numerator, denominator, value_attr
            FROM ibisq_observations
            WHERE cube_id = ?
            ORDER BY id ASC
            """,
            (c["cube_id"],),
        ).fetchall()
        if not obs:
            continue
        by_mod.setdefault(c["module_key"], []).extend(
            [(c["cube_id"], c["builder_path"], c["slice_name"], o) for o in obs]
        )

        sample = [
            {"value": o["measure_value"], "numerator": o["numerator"], "denominator": o["denominator"]}
            for o in obs[:120]
        ]
        clean_title = humanize_cube_title(c["builder_title"], c["builder_path"], c["measure_title"] or "")
        rate_base, unit_label, short_unit = infer_rate_base_and_unit(
            c["builder_path"], clean_title, c["measure_title"] or "", sample
        )
        higher_is_better = infer_higher_is_better(c["builder_path"], clean_title)
        slice_label = SLICE_LABELS.get(c["slice_name"], c["slice_name"])

        slug = slugify(c["cube_id"])
        shard = {
            "cube_id": c["cube_id"],
            "module_key": c["module_key"],
            "builder_path": c["builder_path"],
            "title": clean_title,
            "slice_name": c["slice_name"],
            "slice_label": slice_label,
            "measure_title": unit_label,
            "unit_label": unit_label,
            "short_unit": short_unit,
            "rate_base": rate_base,
            "higher_is_better": higher_is_better,
            "builder_url": c["builder_url"],
            "fetched_at": c["fetched_at"],
            "cols": ["cat_code", "cat", "fips", "ser", "period", "val", "lcl", "ucl", "num", "den", "attr"],
            "rows": [
                [
                    o["category_code"] or "",
                    o["category_title"] or "",
                    o["fips"] or "",
                    o["series_title"] or "",
                    o["constant_title"] or "",
                    o["measure_value"],
                    o["lcl"],
                    o["ucl"],
                    o["numerator"],
                    o["denominator"],
                    o["value_attr"] or "",
                ]
                for o in obs
            ],
        }
        (CUBES_DIR / f"{slug}.json").write_text(json.dumps(shard, separators=(",", ":"), allow_nan=False))
        index_cubes.append({
            "cube_id": c["cube_id"],
            "slug": slug,
            "module_key": c["module_key"],
            "title": clean_title,
            "slice_name": c["slice_name"],
            "slice_label": slice_label,
            "rows": len(obs),
            "unit_label": unit_label,
            "short_unit": short_unit,
            "rate_base": rate_base,
            "higher_is_better": higher_is_better,
            "builder_url": c["builder_url"],
            "fetched_at": c["fetched_at"],
        })
        stats["cubes_ready"] += 1
        stats["cube_obs"] += len(obs)

    for mkey, entries in by_mod.items():
        cols = {
            "cube_id": [e[0] for e in entries],
            "builder_path": [e[1] for e in entries],
            "slice_name": [e[2] for e in entries],
            "category_code": [e[3]["category_code"] or "" for e in entries],
            "category_title": [e[3]["category_title"] or "" for e in entries],
            "fips": [e[3]["fips"] or "" for e in entries],
            "series_title": [e[3]["series_title"] or "" for e in entries],
            "period": [e[3]["constant_title"] or "" for e in entries],
            "value": [e[3]["measure_value"] for e in entries],
            "lcl": [e[3]["lcl"] for e in entries],
            "ucl": [e[3]["ucl"] for e in entries],
            "numerator": [e[3]["numerator"] for e in entries],
            "denominator": [e[3]["denominator"] for e in entries],
            "attr": [e[3]["value_attr"] or "" for e in entries],
        }
        sz = write_parquet_table(PARQUET_DIR / f"ibisq_{mkey}.parquet", cols)
        if sz:
            stats["parquet_files"][f"ibisq_{mkey}.parquet"] = sz

    total_cubes = conn.execute("SELECT COUNT(*) FROM ibisq_cubes WHERE status != 'skipped'").fetchone()[0]
    latest_check = conn.execute("SELECT * FROM freshness_checks ORDER BY id DESC LIMIT 1").fetchone()

    ibisq_index = {
        "total_modules": len(modules),
        "total_cubes_queued": total_cubes,
        "ready_cubes": stats["cubes_ready"],
        "total_cube_observations": stats["cube_obs"],
        "last_freshness_check": dict(latest_check) if latest_check else None,
        "modules": [
            {
                "module_key": m["module_key"],
                "title": m["title"],
                "selection_url": m["selection_url"],
                "builder_count": m["builder_count"],
                "max_year": m["max_year"] or "",
                "needs_update": bool(m["needs_update"]),
                "update_reason": m["update_reason"] or "",
            }
            for m in modules
        ],
        "cubes": index_cubes,
    }
    (PUB_DATA / "ibisq_index.json").write_text(json.dumps(ibisq_index, indent=2, allow_nan=False))
    conn.close()

    pq_summary = ", ".join(f"{k}={v/1024:.1f}KB" for k, v in stats["parquet_files"].items()) or "pyarrow not installed"
    print(f"Built Parquet & IBIS-Q shards: {stats['cubes_ready']}/{total_cubes} cubes ({stats['cube_obs']:,} obs) | Parquet: {pq_summary}")
    return stats


if __name__ == "__main__":
    build_all()
