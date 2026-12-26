"""
Fetch and compile verified external federal county-level datasets for all 33 New Mexico counties:
  - CDC PLACES (chronic disease, preventive care & Health-Related Social Needs)
  - CDC / ATSDR Social Vulnerability Index (SVI 2022) & Census-derived SDOH percentages
  - HRSA Health Professional Shortage Area (HPSA) scores (Primary Care, Mental Health, Dental)
  - EPA Envirofacts Toxic Release Inventory (TRI) active facilities
  - CMS NPPES Provider Workforce & Census Economic Baseline

Outputs:
  - public/data/external_county_matrix.json  (merged into county_matrix.json for Correlation Lab & County Profile)
  - public/data/external_workforce.json      (standalone verified CMS NPPES / Census baseline for Query Studio)
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PUB_DATA = ROOT / "public" / "data"
GEO_FILE = PUB_DATA / "nm_geo.json"
OUT_MATRIX = PUB_DATA / "external_county_matrix.json"
OUT_WORKFORCE = PUB_DATA / "external_workforce.json"
COUNTY_MATRIX_FILE = PUB_DATA / "county_matrix.json"

UA = os.environ.get("NM_SIBI_UA", "NM-SIBI/1.0 (+https://github.com/gustavochanchien/nm-sibi)")


def http_get_text(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8-sig", errors="replace")


def http_get_json(url: str, timeout: int = 25) -> Any:
    return json.loads(http_get_text(url, timeout=timeout))


def load_nm_counties() -> dict[str, dict[str, Any]]:
    geo = json.loads(GEO_FILE.read_text(encoding="utf-8"))
    return {c["fips"]: c for c in geo.get("counties", [])}


def build_cdc_places(counties: dict[str, dict[str, Any]]) -> dict[str, Any]:
    measures = [
        ("FOODINSECU", "Food Insecurity (Past 12 Mo)", "% of adults", False),
        ("HOUSINSECU", "Housing Insecurity (Past 12 Mo)", "% of adults", False),
        ("LACKTRPT", "Lack of Reliable Transportation", "% of adults", False),
        ("SHUTUTILITY", "Utility Shut-Off Threat", "% of adults", False),
        ("FOODSTAMP", "SNAP / Food Stamps Receipt", "% of adults", False),
        ("DEPRESSION", "Depression Prevalence (Adults)", "% of adults (age-adj)", False),
        ("MHLTH", "Frequent Mental Distress (14+ Days)", "% of adults (age-adj)", False),
        ("DIABETES", "Diagnosed Diabetes (Adults)", "% of adults (age-adj)", False),
        ("OBESITY", "Adult Obesity Prevalence", "% of adults (age-adj)", False),
        ("BINGE", "Adult Binge Drinking", "% of adults (age-adj)", False),
        ("ACCESS2", "Uninsured Adults (Age 18-64)", "% of adults 18-64", False),
        ("CHECKUP", "Annual Routine Doctor Checkup", "% of adults (age-adj)", True),
        ("DENTAL", "Annual Dental Visit", "% of adults (age-adj)", True),
        ("MAMMOUSE", "Mammography Screening (Women 50-74)", "% of women 50-74", True),
        ("COLON_SCREEN", "Colorectal Cancer Screening (45-75)", "% of adults 45-75", True),
    ]
    wanted = {m[0]: m for m in measures}
    url = (
        "https://data.cdc.gov/resource/swc5-untb.json"
        "?stateabbr=NM&data_value_type=Age-adjusted%20prevalence&$limit=5000"
    )
    rows = http_get_json(url)
    grouped: dict[str, dict[str, Any]] = {}
    years_seen: dict[str, str] = {}

    for r in rows:
        mid = r.get("measureid")
        if mid not in wanted:
            continue
        fips = str(r.get("locationid") or "").zfill(5)
        if fips not in counties:
            continue
        try:
            val = float(r["data_value"])
        except (TypeError, ValueError, KeyError):
            continue
        lcl = float(r["low_confidence_limit"]) if r.get("low_confidence_limit") not in (None, "") else None
        ucl = float(r["high_confidence_limit"]) if r.get("high_confidence_limit") not in (None, "") else None
        yr = str(r.get("year") or "2023")
        # Keep most recent year if multiple exist
        if mid not in grouped:
            grouped[mid] = {}
        prev = grouped[mid].get(fips)
        if prev is None or yr >= prev.get("_yr", ""):
            grouped[mid][fips] = {
                "value": round(val, 2),
                "lcl": round(lcl, 2) if lcl is not None else None,
                "ucl": round(ucl, 2) if ucl is not None else None,
                "numerator": None,
                "denominator": int(float(r["totalpopulation"])) if r.get("totalpopulation") else counties[fips].get("pop"),
                "attr": "",
                "_yr": yr,
            }
            years_seen[mid] = max(years_seen.get(mid, ""), yr)

    out = {}
    for mid, title, unit, hib in measures:
        by_fips = {}
        for fips, rec in grouped.get(mid, {}).items():
            clean = {k: v for k, v in rec.items() if k != "_yr"}
            by_fips[fips] = clean
        if len(by_fips) < 10:
            continue
        vals = sorted(v["value"] for v in by_fips.values() if v["value"] is not None)
        state_val = round(sum(vals) / len(vals), 2) if vals else None
        out[f"EXT_PLACES_{mid}"] = {
            "title": f"{title} [CDC PLACES]",
            "measure_title": unit,
            "unit_label": unit,
            "short_unit": "%",
            "rate_base": 100,
            "higher_is_better": hib,
            "period": years_seen.get(mid, "2023"),
            "view_name": f"CDC_PLACES_{mid}",
            "state_value": state_val,
            "source": "CDC PLACES",
            "source_url": "https://data.cdc.gov/500-Cities-Places/PLACES-Local-Data-for-Better-Health-County-Data-20/swc5-untb",
            "by_fips": by_fips,
        }
    return out


def build_cdc_svi(counties: dict[str, dict[str, Any]]) -> dict[str, Any]:
    fields = [
        ("RPL_THEMES", "Overall Social Vulnerability Index (SVI)", "percentile (0-100)", "%", 100.0, False),
        ("RPL_THEME1", "SVI Socioeconomic Vulnerability", "percentile (0-100)", "%", 100.0, False),
        ("RPL_THEME2", "SVI Household & Disability Vulnerability", "percentile (0-100)", "%", 100.0, False),
        ("RPL_THEME3", "SVI Racial & Ethnic Minority Theme", "percentile (0-100)", "%", 100.0, False),
        ("RPL_THEME4", "SVI Housing Type & Transportation", "percentile (0-100)", "%", 100.0, False),
        ("EP_POV150", "Below 150% Federal Poverty Level", "% of residents", "%", 1.0, False),
        ("EP_HBURD", "Housing Cost Burdened Households", "% of households", "%", 1.0, False),
        ("EP_NOVEH", "Households Without a Vehicle", "% of households", "%", 1.0, False),
        ("EP_LIMENG", "Limited English Proficiency", "% of residents 5+", "%", 1.0, False),
        ("EP_DISABL", "Civilian Population with a Disability", "% of residents", "%", 1.0, False),
    ]
    out_fields = ",".join(["FIPS", "E_TOTPOP"] + [f[0] for f in fields])
    url = (
        "https://services3.arcgis.com/ZvidGQkLaDJxRSJ2/arcgis/rest/services/"
        "CDC_ATSDR_Social_Vulnerability_Index_2022_USA/FeatureServer/1/query"
        f"?where=ST_ABBR%3D%27NM%27&outFields={out_fields}&returnGeometry=false&f=json"
    )
    data = http_get_json(url)
    feats = data.get("features", [])
    out = {}
    for col, title, unit, short_u, mult, hib in fields:
        by_fips = {}
        for feat in feats:
            a = feat.get("attributes", {})
            fips = str(a.get("FIPS") or "").zfill(5)
            if fips not in counties:
                continue
            raw = a.get(col)
            if raw is None or raw < 0:
                continue
            by_fips[fips] = {
                "value": round(float(raw) * mult, 2),
                "lcl": None,
                "ucl": None,
                "numerator": None,
                "denominator": a.get("E_TOTPOP") or counties[fips].get("pop"),
                "attr": "",
            }
        if len(by_fips) < 10:
            continue
        vals = [v["value"] for v in by_fips.values()]
        out[f"EXT_SVI_{col}"] = {
            "title": f"{title} [CDC SVI]",
            "measure_title": unit,
            "unit_label": unit,
            "short_unit": short_u,
            "rate_base": 100,
            "higher_is_better": hib,
            "period": "2022",
            "view_name": f"CDC_SVI_{col}",
            "state_value": round(sum(vals) / len(vals), 1),
            "source": "CDC SVI",
            "source_url": "https://www.atsdr.cdc.gov/placeandhealth/svi/index.html",
            "by_fips": by_fips,
        }
    return out


def build_hrsa_hpsa(counties: dict[str, dict[str, Any]]) -> dict[str, Any]:
    disciplines = [
        ("PC", "Primary Care HPSA Shortage Score (Max)", "https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_PC.csv"),
        ("MH", "Mental Health HPSA Shortage Score (Max)", "https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_MH.csv"),
        ("DH", "Dental Health HPSA Shortage Score (Max)", "https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_DH.csv"),
    ]
    out = {}
    for code, title, url in disciplines:
        text = http_get_text(url, timeout=45)
        reader = csv.DictReader(io.StringIO(text))
        max_scores: dict[str, float] = {}
        shortage_fte: dict[str, float] = {}
        for row in reader:
            if row.get("Primary State Abbreviation") != "NM":
                continue
            if row.get("HPSA Status") != "Designated":
                continue
            fips = str(row.get("Common State County FIPS Code") or "").strip().zfill(5)
            if fips not in counties:
                continue
            try:
                sc = float(row.get("HPSA Score") or 0)
            except ValueError:
                continue
            if sc > max_scores.get(fips, -1):
                max_scores[fips] = sc
            try:
                fte = float(row.get("HPSA Shortage") or 0)
                if fte > 0:
                    shortage_fte[fips] = shortage_fte.get(fips, 0.0) + fte
            except ValueError:
                pass
        by_fips = {}
        for fips, c in counties.items():
            sc = max_scores.get(fips, 0.0)
            by_fips[fips] = {
                "value": round(sc, 1),
                "lcl": None,
                "ucl": None,
                "numerator": round(shortage_fte.get(fips, 0.0), 2) if fips in shortage_fte else None,
                "denominator": c.get("pop"),
                "attr": "",
            }
        vals = [v["value"] for v in by_fips.values()]
        out[f"EXT_HRSA_HPSA_{code}"] = {
            "title": f"{title} [HRSA]",
            "measure_title": "HPSA score (0-25, higher = more severe)",
            "unit_label": "HPSA score (0-25)",
            "short_unit": "score",
            "rate_base": None,
            "higher_is_better": False,
            "period": dt.date.today().strftime("%Y"),
            "view_name": f"HRSA_HPSA_{code}",
            "state_value": round(sum(vals) / len(vals), 1),
            "source": "HRSA HPSA",
            "source_url": "https://data.hrsa.gov/topics/health-workforce/shortage-areas",
            "by_fips": by_fips,
        }
    return out


def build_epa_tri(counties: dict[str, dict[str, Any]]) -> dict[str, Any]:
    url = "https://data.epa.gov/efservice/TRI_FACILITY/STATE_ABBR/NM/JSON"
    rows = http_get_json(url, timeout=30)
    counts: dict[str, int] = {f: 0 for f in counties}
    name_to_fips = {c["name"].upper(): f for f, c in counties.items()}
    name_to_fips["DONA ANA"] = "35013"
    name_to_fips["DOÑA ANA"] = "35013"
    for r in rows:
        if str(r.get("fac_closed_ind") or "").strip() == "1":
            continue
        fips = str(r.get("state_county_fips_code") or "").strip().zfill(5)
        if fips not in counties:
            cn = str(r.get("county_name") or "").strip().upper().replace(" COUNTY", "")
            fips = name_to_fips.get(cn, "")
        if fips in counts:
            counts[fips] += 1

    by_fips_rate = {}
    for fips, c in counties.items():
        pop = c.get("pop") or 1
        cnt = counts[fips]
        by_fips_rate[fips] = {
            "value": round((cnt / pop) * 100000.0, 2),
            "lcl": None,
            "ucl": None,
            "numerator": cnt,
            "denominator": pop,
            "attr": "",
        }
    total_cnt = sum(counts.values())
    total_pop = sum((c.get("pop") or 0) for c in counties.values()) or 1
    return {
        "EXT_EPA_TRI_RATE": {
            "title": "Active Toxic Release (TRI) Facilities per 100k [EPA]",
            "measure_title": "active TRI facilities per 100,000 population",
            "unit_label": "facilities per 100,000",
            "short_unit": "per 100k",
            "rate_base": 100000,
            "higher_is_better": False,
            "period": dt.date.today().strftime("%Y"),
            "view_name": "EPA_TRI_FACILITIES",
            "state_value": round((total_cnt / total_pop) * 100000.0, 2),
            "source": "EPA TRI",
            "source_url": "https://www.epa.gov/toxics-release-inventory-tri-program",
            "by_fips": by_fips_rate,
        }
    }


def build_nppes_and_census_baseline(counties: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    source_override = os.environ.get("NM_SIBI_WORKFORCE_SOURCE", "").strip()
    src_path = Path(source_override) if source_override else OUT_WORKFORCE
    if not src_path.exists():
        return {}, {}
    raw = json.loads(src_path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        clist = raw
    else:
        raw_counties = raw.get("counties", [])
        clist = list(raw_counties.values()) if isinstance(raw_counties, dict) else raw_counties
    by_f = {str(c.get("fips", "")).zfill(5): c for c in clist if str(c.get("fips", "")).zfill(5) in counties}

    specs = [
        ("EXT_NPPES_DOCS", "doctors_per100k", "doctors", "Active Physicians (MD/DO) per 100k [CMS NPPES]", "physicians per 100,000", "per 100k", 100000, True, "CMS NPPES", "https://npiregistry.cms.hhs.gov/"),
        ("EXT_NPPES_PCP", "pcp_per100k", "pcp", "Primary Care Physicians per 100k [CMS NPPES]", "PCPs per 100,000", "per 100k", 100000, True, "CMS NPPES", "https://npiregistry.cms.hhs.gov/"),
        ("EXT_NPPES_NPPA", "np_pa_per100k", None, "Nurse Practitioners & PAs per 100k [CMS NPPES]", "NPs & PAs per 100,000", "per 100k", 100000, True, "CMS NPPES", "https://npiregistry.cms.hhs.gov/"),
        ("EXT_NPPES_BH", "behavioral_per100k", "behavioral", "Behavioral Health Providers per 100k [CMS NPPES]", "BH providers per 100,000", "per 100k", 100000, True, "CMS NPPES", "https://npiregistry.cms.hhs.gov/"),
        ("EXT_NPPES_DENT", "dentists_per100k", "dentists", "Active Dentists per 100k [CMS NPPES]", "dentists per 100,000", "per 100k", 100000, True, "CMS NPPES", "https://npiregistry.cms.hhs.gov/"),
        ("EXT_CMS_BEDS", "beds_per100k", "beds", "Hospital Beds per 100k [CMS/HRSA]", "hospital beds per 100,000", "per 100k", 100000, True, "CMS/HRSA", "https://data.cms.gov/"),
        ("EXT_CENSUS_INCOME", "median_income", None, "Median Household Income ($) [US Census ACS]", "dollars ($)", "$", None, True, "US Census ACS", "https://data.census.gov/"),
        ("EXT_CENSUS_CHILD_POV", "child_poverty_pct", None, "Child Poverty Rate (%) [US Census ACS]", "% of children", "%", 100, False, "US Census ACS", "https://data.census.gov/"),
        ("EXT_CMS_DUAL", "dual_eligible_pct", None, "Medicare-Medicaid Dual Eligible (%) [CMS]", "% of Medicare enrollees", "%", 100, False, "CMS", "https://data.cms.gov/"),
    ]

    matrix_out = {}
    workforce_export = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(), "counties": {}}
    for fips, c in by_f.items():
        workforce_export["counties"][fips] = {
            "fips": fips,
            "name": counties[fips]["name"],
            "pop": c.get("pop") or counties[fips].get("pop"),
            "doctors": c.get("doctors"),
            "pcp": c.get("pcp"),
            "np": c.get("np"),
            "pa": c.get("pa"),
            "behavioral": c.get("behavioral"),
            "dentists": c.get("dentists"),
            "pharmacists": c.get("pharmacists"),
            "beds": c.get("beds"),
            "fqhc_count": c.get("fqhc_count"),
            "doctors_per100k": c.get("doctors_per100k"),
            "pcp_per100k": c.get("pcp_per100k"),
            "np_pa_per100k": c.get("np_pa_per100k"),
            "behavioral_per100k": c.get("behavioral_per100k"),
            "dentists_per100k": c.get("dentists_per100k"),
            "pharmacists_per100k": c.get("pharmacists_per100k"),
            "beds_per100k": c.get("beds_per100k"),
            "median_income": c.get("median_income"),
            "child_poverty_pct": c.get("child_poverty_pct"),
            "uninsured_pct": c.get("uninsured_pct"),
            "dual_eligible_pct": c.get("dual_eligible_pct"),
        }

    for key, val_col, num_col, title, unit, short_u, rb, hib, src, url in specs:
        by_fips = {}
        for fips, c in by_f.items():
            v = c.get(val_col)
            if v is None:
                continue
            by_fips[fips] = {
                "value": round(float(v), 2),
                "lcl": None,
                "ucl": None,
                "numerator": c.get(num_col) if num_col else None,
                "denominator": c.get("pop") or counties[fips].get("pop"),
                "attr": "",
            }
        if len(by_fips) < 10:
            continue
        vals = [r["value"] for r in by_fips.values()]
        matrix_out[key] = {
            "title": title,
            "measure_title": unit,
            "unit_label": unit,
            "short_unit": short_u,
            "rate_base": rb,
            "higher_is_better": hib,
            "period": "2024",
            "view_name": key,
            "state_value": round(sum(vals) / len(vals), 1),
            "source": src,
            "source_url": url,
            "by_fips": by_fips,
        }
    return matrix_out, workforce_export


def merge_into_county_matrix(ext_matrix: dict[str, Any]) -> int:
    if COUNTY_MATRIX_FILE.exists():
        cur = json.loads(COUNTY_MATRIX_FILE.read_text(encoding="utf-8"))
    else:
        cur = {}
    # Remove any stale EXT_* keys then merge fresh ones
    merged = {k: v for k, v in cur.items() if not k.startswith("EXT_")}
    merged.update(ext_matrix)
    COUNTY_MATRIX_FILE.write_text(json.dumps(merged, separators=(",", ":")), encoding="utf-8")
    return len(merged)


def main() -> None:
    counties = load_nm_counties()
    ext_matrix: dict[str, Any] = {}

    print("1/5 Fetching CDC PLACES NM county measures...")
    places = build_cdc_places(counties)
    ext_matrix.update(places)
    print(f"    -> {len(places)} CDC PLACES indicators")

    print("2/5 Fetching CDC/ATSDR SVI 2022 NM county themes...")
    svi = build_cdc_svi(counties)
    ext_matrix.update(svi)
    print(f"    -> {len(svi)} CDC SVI indicators")

    print("3/5 Fetching HRSA HPSA official feeds (PC / MH / DH)...")
    hrsa = build_hrsa_hpsa(counties)
    ext_matrix.update(hrsa)
    print(f"    -> {len(hrsa)} HRSA HPSA indicators")

    print("4/5 Fetching EPA Envirofacts TRI active facilities...")
    epa = build_epa_tri(counties)
    ext_matrix.update(epa)
    print(f"    -> {len(epa)} EPA TRI indicators")

    print("5/5 Compiling CMS NPPES provider workforce & Census baseline...")
    nppes, workforce_export = build_nppes_and_census_baseline(counties)
    ext_matrix.update(nppes)
    print(f"    -> {len(nppes)} CMS NPPES / Census baseline indicators")

    OUT_MATRIX.write_text(json.dumps(ext_matrix, separators=(",", ":")), encoding="utf-8")
    if workforce_export:
        OUT_WORKFORCE.write_text(json.dumps(workforce_export, separators=(",", ":")), encoding="utf-8")

    total = merge_into_county_matrix(ext_matrix)
    print(f"DONE: {len(ext_matrix)} external indicators written; county_matrix.json now has {total} total cross-correlatable indicators.")


if __name__ == "__main__":
    main()
