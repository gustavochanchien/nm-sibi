"""SQLite WAL canonical storage for NM-SIBI polite NM-IBIS harvester."""

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "nm_sibi.sqlite3"

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS indicators (
    name TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    org_unit_name TEXT,
    org_unit_title TEXT,
    data_source_names TEXT,
    data_source_titles TEXT,
    published_date TEXT,
    summary_url TEXT NOT NULL,
    priority INTEGER DEFAULT 2,
    measure_title TEXT,
    measure_unit TEXT,
    rate_base INTEGER,
    data_notes TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS views (
    view_name TEXT PRIMARY KEY,
    indicator_name TEXT NOT NULL REFERENCES indicators(name) ON DELETE CASCADE,
    dimension_type TEXT NOT NULL,
    source_url TEXT NOT NULL,
    priority INTEGER DEFAULT 2,
    status TEXT DEFAULT 'pending',
    http_status INTEGER,
    etag TEXT,
    last_modified TEXT,
    fetched_at TEXT,
    record_count INTEGER DEFAULT 0,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    view_name TEXT NOT NULL REFERENCES views(view_name) ON DELETE CASCADE,
    indicator_name TEXT NOT NULL,
    row_id TEXT,
    category_code TEXT,
    category_title TEXT,
    category_sort INTEGER,
    series_code TEXT,
    series_title TEXT,
    series_sort INTEGER,
    constant_code TEXT,
    constant_title TEXT,
    constant_sort INTEGER,
    measure_value REAL,
    measure_title TEXT,
    lcl REAL,
    ucl REAL,
    numerator REAL,
    denominator REAL,
    value_attr TEXT,
    note TEXT
);

CREATE INDEX IF NOT EXISTS idx_obs_view ON observations(view_name);
CREATE INDEX IF NOT EXISTS idx_obs_ind ON observations(indicator_name);
CREATE INDEX IF NOT EXISTS idx_views_status_prio ON views(status, priority, indicator_name);

CREATE TABLE IF NOT EXISTS ibisq_jobs (
    job_id TEXT PRIMARY KEY,
    dataset TEXT NOT NULL,
    builder_url TEXT NOT NULL,
    params_json TEXT NOT NULL,
    status TEXT DEFAULT 'pending',
    fetched_at TEXT,
    notes TEXT
);

-- Phase 2: Full IBIS-Q Cube Replication & Change-Detection Tables
CREATE TABLE IF NOT EXISTS ibisq_modules (
    module_key TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    selection_url TEXT NOT NULL,
    builder_count INTEGER DEFAULT 0,
    max_year TEXT,
    pop_vintage_hash TEXT,
    canary_builder TEXT,
    canary_hash TEXT,
    last_checked_at TEXT,
    needs_update INTEGER DEFAULT 0,
    update_reason TEXT
);

CREATE TABLE IF NOT EXISTS ibisq_builders (
    builder_path TEXT PRIMARY KEY,
    module_key TEXT NOT NULL REFERENCES ibisq_modules(module_key) ON DELETE CASCADE,
    title TEXT NOT NULL,
    builder_url TEXT NOT NULL,
    submit_url TEXT NOT NULL,
    result_url TEXT NOT NULL,
    priority INTEGER DEFAULT 2,
    available_years_json TEXT,
    geo_dims_json TEXT,
    demo_dims_json TEXT,
    inspected_at TEXT
);

CREATE TABLE IF NOT EXISTS ibisq_cubes (
    cube_id TEXT PRIMARY KEY,
    builder_path TEXT NOT NULL REFERENCES ibisq_builders(builder_path) ON DELETE CASCADE,
    module_key TEXT NOT NULL,
    slice_name TEXT NOT NULL,
    params_json TEXT NOT NULL,
    priority INTEGER DEFAULT 2,
    status TEXT DEFAULT 'pending',
    record_count INTEGER DEFAULT 0,
    measure_title TEXT,
    rate_base INTEGER,
    data_notes TEXT,
    fetched_at TEXT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS ibisq_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cube_id TEXT NOT NULL REFERENCES ibisq_cubes(cube_id) ON DELETE CASCADE,
    module_key TEXT NOT NULL,
    builder_path TEXT NOT NULL,
    slice_name TEXT NOT NULL,
    category_code TEXT,
    category_title TEXT,
    fips TEXT,
    series_code TEXT,
    series_title TEXT,
    constant_code TEXT,
    constant_title TEXT,
    measure_value REAL,
    lcl REAL,
    ucl REAL,
    numerator REAL,
    denominator REAL,
    value_attr TEXT,
    note TEXT
);

CREATE INDEX IF NOT EXISTS idx_ibisq_cubes_status ON ibisq_cubes(status, priority, module_key);
CREATE INDEX IF NOT EXISTS idx_ibisq_obs_cube ON ibisq_observations(cube_id);
CREATE INDEX IF NOT EXISTS idx_ibisq_obs_mod ON ibisq_observations(module_key, builder_path);

CREATE TABLE IF NOT EXISTS freshness_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    checked_at TEXT NOT NULL,
    layer1_changed INTEGER DEFAULT 0,
    layer2_modules_changed INTEGER DEFAULT 0,
    summary TEXT,
    details_json TEXT
);
"""


def get_conn(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    # Safe additive migration for lightweight Query Studio builder schema JSON
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ibisq_builders)").fetchall()}
    if "schema_json" not in cols:
        conn.execute("ALTER TABLE ibisq_builders ADD COLUMN schema_json TEXT")
        conn.commit()
    return conn
