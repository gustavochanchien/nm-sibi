#!/usr/bin/env python3
"""
Step 3 of NM-SIBI Harvester:
Compile harvested SQLite data into compact, zero-backend static JSON shards for the web app:
  - public/data/catalog.json          (master searchable index + clean unit & polarity metadata)
  - public/data/indicators/{name}.json (per-indicator observations, CIs, num/denom & verify URLs)
  - public/data/county_matrix.json    (33-county x latest-rate matrix for County Profile & Correlation Lab)
  - public/data/nm_geo.json           (33-county SVG paths & centroids)
"""

import json
import os
import re
from pathlib import Path
from statistics import median

from db import get_conn

ROOT = Path(__file__).resolve().parent.parent
PUB_DATA = ROOT / "public" / "data"
IND_DIR = PUB_DATA / "indicators"
IND_DIR.mkdir(parents=True, exist_ok=True)

GEO_CNTY_TO_FIPS = {
    "1": "35001", "3": "35003", "5": "35005", "6": "35006", "7": "35007",
    "9": "35009", "11": "35011", "13": "35013", "15": "35015", "17": "35017",
    "19": "35019", "21": "35021", "23": "35023", "25": "35025", "27": "35027",
    "28": "35028", "29": "35029", "31": "35031", "33": "35033", "35": "35035",
    "37": "35037", "39": "35039", "41": "35041", "43": "35043", "45": "35045",
    "47": "35047", "49": "35049", "51": "35051", "53": "35053", "55": "35055",
    "57": "35057", "59": "35059", "61": "35061",
}

SYNONYMS = {
    "alcohol": ["drinking", "binge", "liver", "cirrhosis", "dwi", "substance"],
    "drug": ["overdose", "opioid", "fentanyl", "heroin", "meth", "substance", "poisoning"],
    "suicide": ["mental health", "behavioral", "depression", "self-harm"],
    "birth": ["maternal", "prenatal", "pregnancy", "teen", "ob", "infant", "baby"],
    "infmort": ["infant mortality", "baby", "maternal", "neonatal"],
    "diab": ["diabetes", "blood sugar", "a1c", "chronic"],
    "acscond": ["er visits", "emergency room", "hospitalization", "preventable", "primary care"],
    "syphilis": ["std", "sti", "infectious", "congenital"],
    "cancer": ["tumor", "oncology", "screening", "mammogram"],
    "heart": ["cardiovascular", "chd", "stroke", "hypertension", "blood pressure"],
    "firearm": ["gun", "violence", "injury", "homicide"],
}

# Positive-polarity indicator name/title patterns (higher value = better public health outcome)
POSITIVE_PATTERNS = (
    "lifeexpect",
    "cancerscr",
    "mammo",
    "pap",
    "prenatal",
    "immun",
    "vacc",
    "breastfeed",
    "physact",
    "fruitveg",
    "dental",
    "checkup",
    "seatbelt",
    "hsgrad",
    "educ",
    "bachelor",
    "diploma",
    "income",
    "pcprov",
    "dentist",
)

NEGATIVE_OVERRIDE = (
    "unins",
    "noins",
    "hlthins",
    "health insurance",
    "noprenatal",
    "lateprenatal",
    "notscreen",
    "pov",
    "death",
    "dth",
    "mort",
    "hosp",
    "acsconded",
    "emergency",
    "incid",
    "prevl",
    "obes",
    "smok",
    "binge",
    "overdose",
    "suicide",
    "injury",
    "firearm",
    "syphilis",
    "chlam",
    "gonorr",
    "hiv",
    "lowbirth",
    "preterm",
    "teen",
    "adol",
)


def infer_higher_is_better(name: str, title: str) -> bool:
    hay = f"{name} {title}".lower()
    # Explicit positive indicators (screening, life expectancy, education attainment, median income)
    if any(p in hay for p in ("lifeexpect", "cancerscr", "mammo", "pap", "prenatal", "immun", "vacc", "breastfeed", "bachelor", "hsgrad", "high school", "median household income", "per capita income")):
        if not any(neg in hay for neg in ("no prenatal", "late prenatal", "less than high school", "no diploma")):
            return True
    if any(tok in hay for tok in NEGATIVE_OVERRIDE) or re.search(r"\bed\b", hay):
        return False
    return any(tok in hay for tok in POSITIVE_PATTERNS)


def infer_rate_base_and_unit(name: str, title: str, raw_measure: str, sample_rows: list[dict]) -> tuple[int, str, str]:
    """
    Empirically verify rate_base from numerator/denominator ratios and produce a clean,
    concise unit_label (never a verbose chart headline like 'Diabetes Death Rates by County, 2018-2020').
    Returns: (rate_base, unit_label, short_unit)
    """
    # 1. Empirical check from actual rows: value ≈ (numerator / denominator) * rate_base
    ratios = []
    for r in sample_rows:
        v = r.get("value")
        n = r.get("numerator")
        d = r.get("denominator")
        if v and n and d and v > 0 and n > 0 and d > 0:
            ratios.append(v * d / n)

    empirical_base = None
    if ratios:
        med = median(ratios)
        # Snap to nearest standard epidemiology multiplier (1, 100, 1000, 10000, 100000)
        candidates = [1, 100, 1_000, 10_000, 100_000]
        nearest = min(candidates, key=lambda c: abs(med - c) / c)
        if abs(med - nearest) / nearest < 0.35:
            empirical_base = nearest

    hay = f"{name} {title} {raw_measure}".lower()

    # Detect non-rate units first
    if "lifeexpect" in hay or "life expectancy" in hay:
        return 1, "years of life expectancy", "yrs"
    if "income" in hay and "median" in hay:
        return 1, "USD (median)", "USD"
    if "population count" in hay or ("popcnty" in hay and "count" in hay):
        return 1, "residents", "residents"

    if empirical_base is not None:
        rate_base = empirical_base
    elif "%" in hay or "percent" in hay or "prevl" in hay or "scr" in hay or "pov" in hay or "obes" in hay or "unins" in hay:
        rate_base = 100
    elif "per 1,000" in hay or "per 1000" in hay or "infmort" in hay or "birthrate" in hay or "fertrate" in hay or "birthadol" in hay:
        rate_base = 1_000
    elif "per 10,000" in hay or "per 10000" in hay or "acscond" in hay or "hosp" in hay or re.search(r"\bed\b", hay):
        rate_base = 10_000
    else:
        rate_base = 100_000

    # Determine clean noun for unit_label
    if rate_base == 100:
        return 100, "% of population", "%"
    if rate_base == 1:
        if "pop" in hay or "count" in hay:
            return 1, "residents", "residents"
        return 1, "count", "count"

    noun = "events"
    if any(k in hay for k in ("death", "dth", "mort", "suicide")):
        noun = "deaths"
    elif "hosp" in hay:
        noun = "hospitalizations"
    elif "acsconded" in hay or "emergency" in hay or re.search(r"\bed\b", hay):
        noun = "ED visits"
    elif "birth" in hay or "fert" in hay:
        noun = "births"
    elif "incid" in hay or "case" in hay or "syphilis" in hay or "chlam" in hay or "gonorr" in hay or "hiv" in hay:
        noun = "cases"

    base_str = f"{rate_base:,}"
    short_map = {1_000: "per 1k", 10_000: "per 10k", 100_000: "per 100k"}
    return rate_base, f"{noun} per {base_str}", short_map.get(rate_base, f"per {base_str}")


def build_keywords(name: str, title: str, org: str) -> str:
    base = f"{name} {title} {org}".lower()
    extra = []
    for k, syns in SYNONYMS.items():
        if k in base:
            extra.extend(syns)
    return " ".join(sorted(set(extra)))


def extract_fips(code: str) -> str | None:
    m = re.match(r"GeoCnty\.(\d+)", str(code or ""))
    if m:
        return GEO_CNTY_TO_FIPS.get(m.group(1))
    return None


def humanize_view_label(view_name: str, dim: str) -> str:
    """Turn raw NM-IBIS view codes like DiabDeath.Cnty into clean human labels."""
    parts = view_name.split(".")[1:]
    mapping = {
        "cnty": "By County",
        "cntytrend": "County Trend",
        "year": "By Year",
        "nm_us": "NM vs. U.S.",
        "raceth": "By Race/Ethnicity",
        "sex": "By Sex",
        "sexraceth": "By Sex & Race/Ethnicity",
        "age": "By Age Group",
        "urbanrur": "Urban vs. Rural",
        "region": "By Health Region",
        "acute": "Acute Conditions",
        "chronic": "Chronic Conditions",
        "acutechron": "Acute vs. Chronic",
        "pridiagnosis": "Primary Diagnosis",
        "alldiagnoses": "All Diagnoses",
        "spannoen": "Spanish (< Very Well)",
        "othrnoen": "Other / Indigenous (< Very Well)",
        "asianoen": "Asian / Pacific Isl. (< Very Well)",
        "euronoen": "Indo-European (< Very Well)",
        "verylow": "Very Low (<1,500g)",
        "pa7": "Active 7 Days/Wk",
        "pa0": "Active 0 Days/Wk",
    }
    labels = []
    for p in parts:
        pl = p.lower()
        if pl in mapping:
            labels.append(mapping[pl])
        elif re.match(r"^\d+yrmov$", pl):
            labels.append(f"{pl[0]}-Yr Moving Avg")
        else:
            labels.append(re.sub(r"([a-z])([A-Z])", r"\1 \2", p))
    return " · ".join(labels) if labels else dim.replace("_", " ").title()


def main():
    geo_override = os.environ.get("NM_SIBI_GEO_SOURCE", "").strip()
    geo_src = Path(geo_override) if geo_override else None
    if geo_src and geo_src.exists():
        src = json.loads(geo_src.read_text())
        geo_out = {
            "viewbox": src["viewbox"],
            "counties": [
                {
                    "fips": c["fips"],
                    "name": c["name"],
                    "region": c["region"],
                    "pop": c["pop"],
                    "is_metro": c["is_metro"],
                    "is_frontier": c["is_frontier"],
                    "path": c["path"],
                    "cx": c["cx"],
                    "cy": c["cy"],
                }
                for c in src["counties"]
            ],
        }
        (PUB_DATA / "nm_geo.json").write_text(json.dumps(geo_out, separators=(",", ":")))

    conn = get_conn()
    cur = conn.cursor()

    inds = cur.execute("SELECT * FROM indicators ORDER BY priority ASC, title ASC").fetchall()
    total_views = cur.execute("SELECT COUNT(*) FROM views").fetchone()[0]
    done_views = cur.execute("SELECT COUNT(*) FROM views WHERE status = 'done'").fetchone()[0]

    catalog_items = []
    county_matrix = {}

    for ind in inds:
        name = ind["name"]
        vrows = cur.execute(
            "SELECT * FROM views WHERE indicator_name = ? ORDER BY dimension_type, LENGTH(view_name), view_name",
            (name,),
        ).fetchall()
        harvested_views = [v for v in vrows if v["status"] == "done" and v["record_count"] > 0]
        higher_is_better = infer_higher_is_better(name, ind["title"])

        views_payload = []
        all_sample_rows = []
        best_county_map = None
        best_county_period = ""
        best_state_val = None

        for v in harvested_views:
            obs = cur.execute(
                "SELECT * FROM observations WHERE view_name = ? ORDER BY constant_sort ASC, category_sort ASC, id ASC",
                (v["view_name"],),
            ).fetchall()
            rows = []
            for o in obs:
                fips = extract_fips(o["category_code"])
                r = {
                    "category_code": o["category_code"],
                    "category_title": o["category_title"],
                    "fips": fips,
                    "series_code": o["series_code"],
                    "series_title": o["series_title"],
                    "constant_code": o["constant_code"],
                    "constant_title": o["constant_title"],
                    "value": o["measure_value"],
                    "value_title": o["measure_title"],
                    "lcl": o["lcl"],
                    "ucl": o["ucl"],
                    "numerator": o["numerator"],
                    "denominator": o["denominator"],
                    "attr": o["value_attr"],
                    "note": o["note"],
                }
                rows.append(r)
                if len(all_sample_rows) < 120:
                    all_sample_rows.append(r)

            views_payload.append({
                "view_name": v["view_name"],
                "view_label": humanize_view_label(v["view_name"], v["dimension_type"]),
                "dimension": v["dimension_type"],
                "source_url": v["source_url"],
                "fetched_at": v["fetched_at"],
                "rows": rows,
            })

            if v["dimension_type"] == "county" and best_county_map is None:
                c_rows = [r for r in rows if r["fips"]]
                if c_rows:
                    periods = sorted({r["constant_title"] for r in c_rows if r["constant_title"]})
                    target_period = periods[-1] if periods else ""
                    sub = [r for r in rows if (not target_period or r["constant_title"] == target_period)]
                    s_list = sorted({r["series_title"] for r in sub if r["series_title"]})
                    if len(s_list) > 1:
                        sub = [r for r in sub if r["series_title"] == s_list[0]]
                    by_f = {}
                    for r in sub:
                        if r["fips"] and r["value"] is not None:
                            by_f[r["fips"]] = {
                                "value": r["value"],
                                "lcl": r["lcl"],
                                "ucl": r["ucl"],
                                "numerator": r["numerator"],
                                "denominator": r["denominator"],
                                "attr": r["attr"],
                            }
                        elif not r["fips"] and r["value"] is not None and re.search(
                            r"new mexico|state|total", f"{r['category_title']} {r['category_code']}", re.I
                        ):
                            best_state_val = r["value"]
                    if len(by_f) >= 15:
                        best_county_map = by_f
                        best_county_period = target_period

        rate_base, unit_label, short_unit = infer_rate_base_and_unit(
            name, ind["title"], ind["measure_title"] or "", all_sample_rows
        )

        cat_entry = {
            "name": name,
            "title": ind["title"],
            "org_unit": ind["org_unit_title"] or ind["org_unit_name"] or "",
            "data_sources": json.loads(ind["data_source_titles"] or "[]"),
            "published_date": ind["published_date"] or "",
            "summary_url": ind["summary_url"],
            "measure_title": unit_label,
            "unit_label": unit_label,
            "short_unit": short_unit,
            "rate_base": rate_base,
            "higher_is_better": higher_is_better,
            "keywords": build_keywords(name, ind["title"], ind["org_unit_title"] or ""),
            "total_views": len(vrows),
            "harvested_views": len(harvested_views),
            "dimensions": sorted({v["dimension_type"] for v in harvested_views}),
            "is_ready": len(harvested_views) > 0,
            "upstream_unavailable": (not harvested_views and len(vrows) > 0 and all(v["status"] == "done" for v in vrows)),
        }
        catalog_items.append(cat_entry)

        if not harvested_views:
            continue

        shard = {
            "name": name,
            "title": ind["title"],
            "org_unit": ind["org_unit_title"] or "",
            "data_sources": json.loads(ind["data_source_titles"] or "[]"),
            "published_date": ind["published_date"] or "",
            "summary_url": ind["summary_url"],
            "measure_title": unit_label,
            "unit_label": unit_label,
            "short_unit": short_unit,
            "rate_base": rate_base,
            "higher_is_better": higher_is_better,
            "data_notes": ind["data_notes"] or "",
            "views": views_payload,
        }
        (IND_DIR / f"{name}.json").write_text(json.dumps(shard, separators=(",", ":"), allow_nan=False))

        if best_county_map:
            county_matrix[name] = {
                "name": name,
                "title": ind["title"],
                "measure_title": unit_label,
                "unit_label": unit_label,
                "short_unit": short_unit,
                "rate_base": rate_base,
                "higher_is_better": higher_is_better,
                "period": best_county_period,
                "state_value": best_state_val,
                "summary_url": ind["summary_url"],
                "by_fips": best_county_map,
            }

    catalog_out = {
        "source": "NM-IBIS (https://ibis.doh.nm.gov/)",
        "total_indicators": len(catalog_items),
        "ready_indicators": sum(1 for x in catalog_items if x["is_ready"]),
        "total_views": total_views,
        "harvested_views": done_views,
        "indicators": catalog_items,
    }
    ext_matrix_path = PUB_DATA / "external_county_matrix.json"
    if ext_matrix_path.exists():
        try:
            ext_data = json.loads(ext_matrix_path.read_text(encoding="utf-8"))
            if isinstance(ext_data, dict):
                county_matrix.update(ext_data)
        except Exception:
            pass

    (PUB_DATA / "catalog.json").write_text(json.dumps(catalog_out, indent=2, allow_nan=False))
    (PUB_DATA / "county_matrix.json").write_text(json.dumps(county_matrix, separators=(",", ":"), allow_nan=False))

    conn.close()
    print(
        f"Built web shards: {catalog_out['ready_indicators']}/{catalog_out['total_indicators']} indicators ready, "
        f"{len(county_matrix)} county-comparable indicators in county_matrix.json ({done_views}/{total_views} views harvested)."
    )


if __name__ == "__main__":
    main()
