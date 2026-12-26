"""
NM-SIBI External Public Database Adapters (Strict Allowlist + Zero-Leak BYOK)
Supports:
  - census     : U.S. Census Bureau ACS 5-Year API (api.census.gov) — BYOK required
  - cdc_places : CDC PLACES Socrata Open Data API (data.cdc.gov)   — Keyless (optional BYOK App Token)
  - cdc_svi    : CDC/ATSDR Social Vulnerability Index 2022 (ArcGIS)— Keyless
  - hrsa       : HRSA HPSA Shortage Feeds (data.hrsa.gov) & CMS NPPES Workforce — Keyless
  - epa        : EPA Envirofacts TRI (Keyless) & EPA AQS Air Quality (BYOK email+key)

Security invariants:
  1. User API keys arrive ONLY via HTTP headers (X-Api-Key, X-Api-Email) — NEVER query strings.
  2. Keys are NEVER logged, NEVER stored in GCS/local cache, and NEVER echoed in responses.
  3. Keys are forwarded ONLY to the exact hardcoded official .gov hostname for each source.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
from pathlib import Path
from typing import Any

import httpx
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent.parent
GEO_FILE = Path(os.environ.get("GEO_FILE", str(ROOT / "public" / "data" / "nm_geo.json")))
WORKFORCE_FILE = Path(os.environ.get("WORKFORCE_FILE", str(ROOT / "public" / "data" / "external_workforce.json")))

UA = "NM-SIBI/1.0"

# Load 33 NM counties lookup
NM_COUNTIES: dict[str, dict[str, Any]] = {}
if GEO_FILE.exists():
    _geo = json.loads(GEO_FILE.read_text(encoding="utf-8"))
    for _c in _geo.get("counties", []):
        NM_COUNTIES[_c["fips"]] = _c

WORKFORCE_DATA: dict[str, dict[str, Any]] = {}
if WORKFORCE_FILE.exists():
    WORKFORCE_DATA = json.loads(WORKFORCE_FILE.read_text(encoding="utf-8")).get("counties", {})

# ── Strict Allowlists per External Source ──
CENSUS_METRICS: dict[str, dict[str, Any]] = {
    "DP03_0062E": {"title": "Median Household Income ($)", "dataset": "acs/acs5/profile", "moe": "DP03_0062M", "unit": "dollars ($)", "rate_base": None},
    "DP03_0128PE": {"title": "All People Below Poverty Level (%)", "dataset": "acs/acs5/profile", "moe": "DP03_0128PM", "unit": "% of residents", "rate_base": 100},
    "DP03_0129PE": {"title": "Children Under 18 Below Poverty (%)", "dataset": "acs/acs5/profile", "moe": "DP03_0129PM", "unit": "% of children", "rate_base": 100},
    "DP03_0119PE": {"title": "Families Below Poverty Level (%)", "dataset": "acs/acs5/profile", "moe": "DP03_0119PM", "unit": "% of families", "rate_base": 100},
    "DP03_0099PE": {"title": "No Health Insurance Coverage (%)", "dataset": "acs/acs5/profile", "moe": "DP03_0099PM", "unit": "% uninsured", "rate_base": 100},
    "DP03_0098PE": {"title": "Public Health Insurance Coverage (%)", "dataset": "acs/acs5/profile", "moe": "DP03_0098PM", "unit": "% public coverage", "rate_base": 100},
    "DP03_0009PE": {"title": "Civilian Unemployment Rate (%)", "dataset": "acs/acs5/profile", "moe": "DP03_0009PM", "unit": "% unemployed", "rate_base": 100},
    "DP03_0074PE": {"title": "Households Receiving SNAP / Food Stamps (%)", "dataset": "acs/acs5/profile", "moe": "DP03_0074PM", "unit": "% of households", "rate_base": 100},
    "DP02_0154PE": {"title": "Households with Broadband Internet (%)", "dataset": "acs/acs5/profile", "moe": "DP02_0154PM", "unit": "% of households", "rate_base": 100},
    "DP02_0153PE": {"title": "Households with a Computer (%)", "dataset": "acs/acs5/profile", "moe": "DP02_0153PM", "unit": "% of households", "rate_base": 100},
    "DP04_0058PE": {"title": "Occupied Housing Units with No Vehicle (%)", "dataset": "acs/acs5/profile", "moe": "DP04_0058PM", "unit": "% of households", "rate_base": 100},
    "DP04_0142PE": {"title": "Severe Rent Burden (Rent >=35% of Income)", "dataset": "acs/acs5/profile", "moe": "DP04_0142PM", "unit": "% of renters", "rate_base": 100},
    "DP02_0072PE": {"title": "Population with a Disability (%)", "dataset": "acs/acs5/profile", "moe": "DP02_0072PM", "unit": "% of residents", "rate_base": 100},
    "DP02_0114PE": {"title": "Non-English Language Spoken at Home (%)", "dataset": "acs/acs5/profile", "moe": "DP02_0114PM", "unit": "% age 5+", "rate_base": 100},
    "DP02_0115PE": {"title": "Speaks English Less Than Very Well (%)", "dataset": "acs/acs5/profile", "moe": "DP02_0115PM", "unit": "% age 5+", "rate_base": 100},
    "DP02_0068PE": {"title": "Bachelor's Degree or Higher (%)", "dataset": "acs/acs5/profile", "moe": "DP02_0068PM", "unit": "% age 25+", "rate_base": 100},
    "DP05_0024PE": {"title": "Population Age 65 and Older (%)", "dataset": "acs/acs5/profile", "moe": "DP05_0024PM", "unit": "% of population", "rate_base": 100},
    "DP05_0071PE": {"title": "Hispanic or Latino Population (%)", "dataset": "acs/acs5/profile", "moe": "DP05_0071PM", "unit": "% of population", "rate_base": 100},
    "B19083_001E": {"title": "Gini Index of Income Inequality (0-1)", "dataset": "acs/acs5", "moe": "B19083_001M", "unit": "Gini index (0-1)", "rate_base": None},
}

CDC_PLACES_METRICS: dict[str, str] = {
    "FOODINSECU": "Food Insecurity (Past 12 Mo)",
    "HOUSINSECU": "Housing Insecurity (Past 12 Mo)",
    "LACKTRPT": "Lack of Reliable Transportation",
    "SHUTUTILITY": "Utility Services Shut-Off Threat",
    "FOODSTAMP": "Received Food Stamps / SNAP",
    "LONELINESS": "Social Isolation / Loneliness",
    "EMOTIONSPT": "Lack of Social & Emotional Support",
    "DEPRESSION": "Depression Among Adults",
    "MHLTH": "Frequent Mental Distress (>=14 Days)",
    "DIABETES": "Diagnosed Diabetes Among Adults",
    "OBESITY": "Obesity Among Adults",
    "BINGE": "Binge Drinking Among Adults",
    "CSMOKING": "Current Smoking Among Adults",
    "LPA": "No Leisure-Time Physical Activity",
    "SLEEP": "Short Sleep Duration (<7 Hours)",
    "BPHIGH": "High Blood Pressure Among Adults",
    "CASTHMA": "Current Asthma Among Adults",
    "CHD": "Coronary Heart Disease Among Adults",
    "COPD": "COPD Among Adults",
    "CANCER": "Cancer (Non-Skin) Among Adults",
    "STROKE": "Stroke Among Adults",
    "ARTHRITIS": "Arthritis Among Adults",
    "ACCESS2": "Uninsured Adults (Age 18-64)",
    "CHECKUP": "Annual Routine Doctor Checkup",
    "DENTAL": "Annual Dental Visit",
    "MAMMOUSE": "Mammography Screening (Women 50-74)",
    "COLON_SCREEN": "Colorectal Cancer Screening (45-75)",
    "CHOLSCREEN": "Cholesterol Screening Among Adults",
    "BPMED": "Taking BP Medication (Adults w/ High BP)",
    "GHLTH": "Fair or Poor Self-Rated Health",
    "PHLTH": "Frequent Physical Distress (>=14 Days)",
    "DISABILITY": "Any Disability Among Adults",
    "COGNITION": "Cognitive Disability Among Adults",
    "MOBILITY": "Mobility Disability Among Adults",
    "HEARING": "Hearing Disability Among Adults",
    "VISION": "Vision Disability Among Adults",
}

CDC_SVI_METRICS: dict[str, tuple[str, str, float]] = {
    "RPL_THEMES": ("Overall Social Vulnerability Index (SVI)", "percentile (0-100)", 100.0),
    "RPL_THEME1": ("SVI Theme 1: Socioeconomic Status", "percentile (0-100)", 100.0),
    "RPL_THEME2": ("SVI Theme 2: Household & Disability", "percentile (0-100)", 100.0),
    "RPL_THEME3": ("SVI Theme 3: Racial & Ethnic Minority Status", "percentile (0-100)", 100.0),
    "RPL_THEME4": ("SVI Theme 4: Housing Type & Transportation", "percentile (0-100)", 100.0),
    "EP_POV150": ("Below 150% Federal Poverty Level (%)", "% of residents", 1.0),
    "EP_UNEMP": ("Unemployment Rate (SVI ACS, %)", "% of labor force", 1.0),
    "EP_HBURD": ("Housing Cost Burdened Households (%)", "% of households", 1.0),
    "EP_UNINSUR": ("Uninsured Population (SVI ACS, %)", "% of residents", 1.0),
    "EP_NOHSDP": ("No High School Diploma (Age 25+, %)", "% of adults 25+", 1.0),
    "EP_DISABL": ("Civilian Population with a Disability (%)", "% of residents", 1.0),
    "EP_NOVEH": ("Households Without a Vehicle (%)", "% of households", 1.0),
    "EP_LIMENG": ("Limited English Proficiency (%)", "% of residents 5+", 1.0),
    "EP_CROWD": ("Crowded Housing Units (%)", "% of households", 1.0),
    "EP_MOBILE": ("Mobile Home Housing Units (%)", "% of housing units", 1.0),
    "EP_MINRTY": ("Racial & Ethnic Minority Population (%)", "% of residents", 1.0),
}

HRSA_METRICS: dict[str, dict[str, Any]] = {
    "hpsa_pc": {"title": "Primary Care HPSA Shortage Score (Max)", "mode": "hrsa_csv", "url": "https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_PC.csv", "unit": "HPSA score (0-25)"},
    "hpsa_mh": {"title": "Mental Health HPSA Shortage Score (Max)", "mode": "hrsa_csv", "url": "https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_MH.csv", "unit": "HPSA score (0-25)"},
    "hpsa_dh": {"title": "Dental Health HPSA Shortage Score (Max)", "mode": "hrsa_csv", "url": "https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_DH.csv", "unit": "HPSA score (0-25)"},
    "doctors_per100k": {"title": "Active Physicians (MD/DO) per 100k", "mode": "nppes", "num_col": "doctors", "unit": "physicians per 100,000"},
    "pcp_per100k": {"title": "Primary Care Physicians per 100k", "mode": "nppes", "num_col": "pcp", "unit": "PCPs per 100,000"},
    "np_pa_per100k": {"title": "Nurse Practitioners & PAs per 100k", "mode": "nppes", "num_col": None, "unit": "NPs & PAs per 100,000"},
    "behavioral_per100k": {"title": "Behavioral Health Providers per 100k", "mode": "nppes", "num_col": "behavioral", "unit": "BH providers per 100,000"},
    "dentists_per100k": {"title": "Active Dentists per 100k", "mode": "nppes", "num_col": "dentists", "unit": "dentists per 100,000"},
    "pharmacists_per100k": {"title": "Active Pharmacists per 100k", "mode": "nppes", "num_col": "pharmacists", "unit": "pharmacists per 100,000"},
    "beds_per100k": {"title": "Hospital Beds per 100k", "mode": "nppes", "num_col": "beds", "unit": "beds per 100,000"},
}

EPA_METRICS: dict[str, dict[str, Any]] = {
    "tri_rate": {"title": "Active Toxic Release (TRI) Facilities per 100k", "mode": "tri", "unit": "facilities per 100,000"},
    "tri_count": {"title": "Active Toxic Release (TRI) Facility Count", "mode": "tri", "unit": "active facilities"},
    "aqs_88101": {"title": "PM2.5 Fine Particulate Matter (Annual Mean)", "mode": "aqs", "param": "88101", "unit": "µg/m³ (LC)"},
    "aqs_44201": {"title": "Ground-Level Ozone (Annual Mean)", "mode": "aqs", "param": "44201", "unit": "ppm"},
    "aqs_81102": {"title": "PM10 Coarse Particulate Matter (Annual Mean)", "mode": "aqs", "param": "81102", "unit": "µg/m³"},
    "aqs_42602": {"title": "Nitrogen Dioxide — NO2 (Annual Mean)", "mode": "aqs", "param": "42602", "unit": "ppb"},
    "aqs_42401": {"title": "Sulfur Dioxide — SO2 (Annual Mean)", "mode": "aqs", "param": "42401", "unit": "ppb"},
    "aqs_42101": {"title": "Carbon Monoxide — CO (Annual Mean)", "mode": "aqs", "param": "42101", "unit": "ppm"},
}


def filter_county_fips(cnty_str: str) -> set[str]:
    if not cnty_str.strip():
        return set()
    out = set()
    for tok in cnty_str.split(","):
        t = tok.strip()
        if t.isdigit():
            f = t if len(t) == 5 else f"35{int(t):03d}"
            if f in NM_COUNTIES:
                out.add(f)
    return out


def validate_external_request(source: str, metric: str, years: str, cnty: str, value_type: str) -> dict[str, Any]:
    source = source.strip().lower()
    metric = metric.strip()
    if source == "census":
        if metric not in CENSUS_METRICS:
            raise HTTPException(status_code=400, detail=f"Census metric '{metric}' is not in the allowlist.")
        yr_list = sorted({int(y) for y in years.split(",") if y.strip().isdigit() and 2012 <= int(y) <= 2024}, reverse=True)[:5] or [2023]
        return {"source": source, "metric": metric, "years": [str(y) for y in yr_list], "fips": sorted(filter_county_fips(cnty)), "value_type": "acs5"}
    if source == "cdc_places":
        if metric not in CDC_PLACES_METRICS:
            raise HTTPException(status_code=400, detail=f"CDC PLACES metric '{metric}' is not in the allowlist.")
        vt = "Crude prevalence" if value_type == "crude" else "Age-adjusted prevalence"
        return {"source": source, "metric": metric, "years": ["latest"], "fips": sorted(filter_county_fips(cnty)), "value_type": vt}
    if source == "cdc_svi":
        if metric not in CDC_SVI_METRICS:
            raise HTTPException(status_code=400, detail=f"CDC SVI metric '{metric}' is not in the allowlist.")
        return {"source": source, "metric": metric, "years": ["2022"], "fips": sorted(filter_county_fips(cnty)), "value_type": "svi2022"}
    if source == "hrsa":
        if metric not in HRSA_METRICS:
            raise HTTPException(status_code=400, detail=f"HRSA/NPPES metric '{metric}' is not in the allowlist.")
        return {"source": source, "metric": metric, "years": ["latest"], "fips": sorted(filter_county_fips(cnty)), "value_type": HRSA_METRICS[metric]["mode"]}
    if source == "epa":
        if metric not in EPA_METRICS:
            raise HTTPException(status_code=400, detail=f"EPA metric '{metric}' is not in the allowlist.")
        yr_list = sorted({int(y) for y in years.split(",") if y.strip().isdigit() and 2000 <= int(y) <= 2025}, reverse=True)[:3] or [2024]
        return {"source": source, "metric": metric, "years": [str(y) for y in yr_list], "fips": sorted(filter_county_fips(cnty)), "value_type": EPA_METRICS[metric]["mode"]}
    raise HTTPException(status_code=400, detail=f"Unsupported external source '{source}'.")


async def execute_external_query(
    spec: dict[str, Any],
    api_key: str = "",
    api_email: str = "",
) -> dict[str, Any]:
    source = spec["source"]
    metric = spec["metric"]
    fips_filter = set(spec["fips"])
    timeout = httpx.Timeout(connect=10.0, read=25.0, write=10.0, pool=10.0)

    if source == "census":
        if not api_key.strip():
            raise HTTPException(
                status_code=401,
                detail="U.S. Census API requires a free API key. Click the info button (?) next to the API Key field to get a free key instantly at api.census.gov/data/key_signup.html.",
            )
        meta = CENSUS_METRICS[metric]
        moe_var = meta["moe"]
        records = []
        async with httpx.AsyncClient(headers={"User-Agent": UA}, timeout=timeout) as client:
            for yr in spec["years"]:
                url = f"https://api.census.gov/data/{yr}/{meta['dataset']}"
                r = await client.get(
                    url,
                    params={
                        "get": f"NAME,{metric},{moe_var}",
                        "for": "county:*",
                        "in": "state:35",
                        "key": api_key.strip(),
                    },
                )
                if r.status_code in (401, 403) or b"Invalid Key" in r.content or b"Missing Key" in r.content:
                    raise HTTPException(
                        status_code=401,
                        detail="U.S. Census rejected the API key. Double-check your key or request a free one at api.census.gov/data/key_signup.html.",
                    )
                if r.status_code >= 400:
                    continue
                try:
                    rows = r.json()
                except Exception:
                    raise HTTPException(status_code=502, detail="Census API returned non-JSON response (verify API key activation).")
                if not rows or len(rows) < 2:
                    continue
                hdr = rows[0]
                idx_est = hdr.index(metric)
                idx_moe = hdr.index(moe_var) if moe_var in hdr else -1
                idx_st = hdr.index("state")
                idx_cty = hdr.index("county")
                for row in rows[1:]:
                    fips = f"{row[idx_st]}{row[idx_cty]}"
                    if fips not in NM_COUNTIES or (fips_filter and fips not in fips_filter):
                        continue
                    try:
                        val = float(row[idx_est])
                        if val < -100000:
                            val = None
                    except (TypeError, ValueError):
                        val = None
                    lcl = ucl = None
                    if val is not None and idx_moe >= 0:
                        try:
                            moe90 = abs(float(row[idx_moe]))
                            if moe90 < 1e8:
                                # Keep exact 90% MOE bounds
                                lcl = round(val - moe90, 2)
                                ucl = round(val + moe90, 2)
                        except (TypeError, ValueError):
                            pass
                    cname = NM_COUNTIES[fips]["name"]
                    records.append({
                        "category_code": f"GeoCnty.{int(fips[2:])}",
                        "category_title": cname,
                        "series_code": f"Year.{yr}",
                        "series_title": yr,
                        "constant_title": yr,
                        "fips": fips,
                        "value": round(val, 2) if val is not None else None,
                        "value_title": f"{val:.1f}" if val is not None else "NA",
                        "lcl": lcl,
                        "ucl": ucl,
                        "numerator": None,
                        "denominator": NM_COUNTIES[fips].get("pop"),
                        "attr": "",
                        "note": "Bounds show Census 90% Margin of Error (MOE)",
                        "suppression_state": "ok" if val is not None else "missing",
                    })
        return {
            "builder_path": f"census/{metric}",
            "module": "census",
            "title": f"U.S. Census ACS 5-Year — {meta['title']}",
            "official_builder_url": "https://api.census.gov/data/key_signup.html",
            "parse_status": "OK" if records else "VALID_EMPTY",
            "view_title": f"ACS 5-Year ({', '.join(spec['years'])})",
            "measure_title": meta["unit"],
            "measure_type": "acs",
            "rate_base": meta["rate_base"],
            "data_notes": "Source: U.S. Census Bureau American Community Survey 5-Year Estimates. Lower/upper columns represent official 90% Margins of Error (Estimate ± MOE).",
            "records": sorted(records, key=lambda x: (x["category_title"], x["series_title"])),
        }

    if source == "cdc_places":
        title = CDC_PLACES_METRICS[metric]
        headers = {"User-Agent": UA}
        if api_key.strip():
            headers["X-App-Token"] = api_key.strip()
        async with httpx.AsyncClient(headers=headers, timeout=timeout) as client:
            r = await client.get(
                "https://data.cdc.gov/resource/swc5-untb.json",
                params={
                    "stateabbr": "NM",
                    "measureid": metric,
                    "data_value_type": spec["value_type"],
                    "$limit": "200",
                },
            )
            if r.status_code >= 400:
                raise HTTPException(status_code=502, detail=f"CDC PLACES API returned HTTP {r.status_code}.")
            rows = r.json()
        records = []
        for row in rows:
            fips = str(row.get("locationid") or "").zfill(5)
            if fips not in NM_COUNTIES or (fips_filter and fips not in fips_filter):
                continue
            try:
                val = float(row["data_value"])
            except (TypeError, ValueError, KeyError):
                val = None
            lcl = float(row["low_confidence_limit"]) if row.get("low_confidence_limit") not in (None, "") else None
            ucl = float(row["high_confidence_limit"]) if row.get("high_confidence_limit") not in (None, "") else None
            yr = str(row.get("year") or "2023")
            records.append({
                "category_code": f"GeoCnty.{int(fips[2:])}",
                "category_title": NM_COUNTIES[fips]["name"],
                "series_code": f"Year.{yr}",
                "series_title": yr,
                "constant_title": yr,
                "fips": fips,
                "value": round(val, 2) if val is not None else None,
                "value_title": f"{val:.1f}%" if val is not None else "NA",
                "lcl": round(lcl, 2) if lcl is not None else None,
                "ucl": round(ucl, 2) if ucl is not None else None,
                "numerator": None,
                "denominator": int(float(row["totalpopulation"])) if row.get("totalpopulation") else NM_COUNTIES[fips].get("pop"),
                "attr": "",
                "note": row.get("category", ""),
                "suppression_state": "ok" if val is not None else "missing",
            })
        return {
            "builder_path": f"cdc_places/{metric}",
            "module": "cdc_places",
            "title": f"CDC PLACES — {title} ({spec['value_type']})",
            "official_builder_url": "https://data.cdc.gov/500-Cities-Places/PLACES-Local-Data-for-Better-Health-County-Data-20/swc5-untb",
            "parse_status": "OK" if records else "VALID_EMPTY",
            "view_title": f"CDC PLACES County Estimates ({spec['value_type']})",
            "measure_title": "% of adults",
            "measure_type": "survey_weighted",
            "rate_base": 100,
            "data_notes": "Source: CDC PLACES Local Data for Better Health (small-area BRFSS model-based estimates with 95% confidence intervals).",
            "records": sorted(records, key=lambda x: x["category_title"]),
        }

    if source == "cdc_svi":
        title, unit, mult = CDC_SVI_METRICS[metric]
        async with httpx.AsyncClient(headers={"User-Agent": UA}, timeout=timeout) as client:
            r = await client.get(
                "https://services3.arcgis.com/ZvidGQkLaDJxRSJ2/arcgis/rest/services/"
                "CDC_ATSDR_Social_Vulnerability_Index_2022_USA/FeatureServer/1/query",
                params={
                    "where": "ST_ABBR='NM'",
                    "outFields": f"FIPS,COUNTY,E_TOTPOP,{metric}",
                    "returnGeometry": "false",
                    "f": "json",
                },
            )
            if r.status_code >= 400:
                raise HTTPException(status_code=502, detail=f"CDC SVI service returned HTTP {r.status_code}.")
            feats = r.json().get("features", [])
        records = []
        for feat in feats:
            a = feat.get("attributes", {})
            fips = str(a.get("FIPS") or "").zfill(5)
            if fips not in NM_COUNTIES or (fips_filter and fips not in fips_filter):
                continue
            raw = a.get(metric)
            val = round(float(raw) * mult, 2) if raw is not None and raw >= 0 else None
            records.append({
                "category_code": f"GeoCnty.{int(fips[2:])}",
                "category_title": NM_COUNTIES[fips]["name"],
                "series_code": "Year.2022",
                "series_title": "2022",
                "constant_title": "2022",
                "fips": fips,
                "value": val,
                "value_title": f"{val:.1f}" if val is not None else "NA",
                "lcl": None,
                "ucl": None,
                "numerator": None,
                "denominator": a.get("E_TOTPOP") or NM_COUNTIES[fips].get("pop"),
                "attr": "",
                "note": "CDC/ATSDR SVI 2022",
                "suppression_state": "ok" if val is not None else "missing",
            })
        return {
            "builder_path": f"cdc_svi/{metric}",
            "module": "cdc_svi",
            "title": f"CDC/ATSDR SVI 2022 — {title}",
            "official_builder_url": "https://www.atsdr.cdc.gov/placeandhealth/svi/index.html",
            "parse_status": "OK" if records else "VALID_EMPTY",
            "view_title": "CDC/ATSDR Social Vulnerability Index (2022)",
            "measure_title": unit,
            "measure_type": "acs",
            "rate_base": 100,
            "data_notes": "Source: CDC/ATSDR Social Vulnerability Index (SVI 2022) derived from U.S. Census ACS 5-Year county estimates. Higher percentiles indicate greater social vulnerability.",
            "records": sorted(records, key=lambda x: x["category_title"]),
        }

    if source == "hrsa":
        meta = HRSA_METRICS[metric]
        records = []
        if meta["mode"] == "hrsa_csv":
            async with httpx.AsyncClient(headers={"User-Agent": UA}, timeout=httpx.Timeout(40.0)) as client:
                r = await client.get(meta["url"])
                if r.status_code >= 400:
                    raise HTTPException(status_code=502, detail=f"HRSA HPSA feed returned HTTP {r.status_code}.")
                text = r.content.decode("utf-8-sig", errors="replace")
            reader = csv.DictReader(io.StringIO(text))
            max_sc: dict[str, float] = {}
            fte_sum: dict[str, float] = {}
            hpsa_cnt: dict[str, int] = {}
            for row in reader:
                if row.get("Primary State Abbreviation") != "NM" or row.get("HPSA Status") != "Designated":
                    continue
                fips = str(row.get("Common State County FIPS Code") or "").strip().zfill(5)
                if fips not in NM_COUNTIES:
                    continue
                hpsa_cnt[fips] = hpsa_cnt.get(fips, 0) + 1
                try:
                    sc = float(row.get("HPSA Score") or 0)
                    if sc > max_sc.get(fips, -1):
                        max_sc[fips] = sc
                except ValueError:
                    pass
                try:
                    fte = float(row.get("HPSA Shortage") or 0)
                    if fte > 0:
                        fte_sum[fips] = fte_sum.get(fips, 0.0) + fte
                except ValueError:
                    pass
            yr_now = dt.date.today().strftime("%Y")
            for fips, c in sorted(NM_COUNTIES.items(), key=lambda kv: kv[1]["name"]):
                if fips_filter and fips not in fips_filter:
                    continue
                val = round(max_sc.get(fips, 0.0), 1)
                records.append({
                    "category_code": f"GeoCnty.{int(fips[2:])}",
                    "category_title": c["name"],
                    "series_code": f"Year.{yr_now}",
                    "series_title": yr_now,
                    "constant_title": yr_now,
                    "fips": fips,
                    "value": val,
                    "value_title": f"{val:.0f}",
                    "lcl": None,
                    "ucl": None,
                    "numerator": round(fte_sum[fips], 2) if fips in fte_sum else hpsa_cnt.get(fips, 0),
                    "denominator": c.get("pop"),
                    "attr": "",
                    "note": f"{hpsa_cnt.get(fips, 0)} active HPSA designations",
                    "suppression_state": "ok",
                })
            return {
                "builder_path": f"hrsa/{metric}",
                "module": "hrsa",
                "title": f"HRSA — {meta['title']}",
                "official_builder_url": "https://data.hrsa.gov/topics/health-workforce/shortage-areas",
                "parse_status": "OK",
                "view_title": "Live HRSA Designated HPSA County Summary",
                "measure_title": meta["unit"],
                "measure_type": "count",
                "rate_base": None,
                "data_notes": "Source: HRSA Bureau of Health Workforce live HPSA designation feed. Scores range 0-25 (higher = greater clinical shortage). Numerator shows estimated shortage FTEs (or designation count).",
                "records": records,
            }
        else:
            for fips, c in sorted(NM_COUNTIES.items(), key=lambda kv: kv[1]["name"]):
                if fips_filter and fips not in fips_filter:
                    continue
                wf = WORKFORCE_DATA.get(fips, {})
                v = wf.get(metric)
                records.append({
                    "category_code": f"GeoCnty.{int(fips[2:])}",
                    "category_title": c["name"],
                    "series_code": "Year.2024",
                    "series_title": "2024",
                    "constant_title": "2024",
                    "fips": fips,
                    "value": round(float(v), 2) if v is not None else None,
                    "value_title": f"{float(v):.1f}" if v is not None else "NA",
                    "lcl": None,
                    "ucl": None,
                    "numerator": wf.get(meta["num_col"]) if meta["num_col"] else None,
                    "denominator": wf.get("pop") or c.get("pop"),
                    "attr": "",
                    "note": "CMS NPPES / HRSA Verified NM Workforce",
                    "suppression_state": "ok" if v is not None else "missing",
                })
            return {
                "builder_path": f"hrsa/{metric}",
                "module": "hrsa",
                "title": f"CMS NPPES Workforce — {meta['title']}",
                "official_builder_url": "https://npiregistry.cms.hhs.gov/",
                "parse_status": "OK",
                "view_title": "NM County Clinical Workforce Density",
                "measure_title": meta["unit"],
                "measure_type": "crude_rate",
                "rate_base": 100000,
                "data_notes": "Source: CMS National Plan & Provider Enumeration System (NPPES) active NM clinicians & HRSA/CMS facility counts normalized per 100,000 county residents.",
                "records": records,
            }

    if source == "epa":
        meta = EPA_METRICS[metric]
        if meta["mode"] == "tri":
            async with httpx.AsyncClient(headers={"User-Agent": UA}, timeout=timeout) as client:
                r = await client.get("https://data.epa.gov/efservice/TRI_FACILITY/STATE_ABBR/NM/JSON")
                if r.status_code >= 400:
                    raise HTTPException(status_code=502, detail=f"EPA Envirofacts TRI returned HTTP {r.status_code}.")
                rows = r.json()
            counts: dict[str, int] = {f: 0 for f in NM_COUNTIES}
            name_map = {c["name"].upper(): f for f, c in NM_COUNTIES.items()}
            name_map["DONA ANA"] = "35013"
            name_map["DOÑA ANA"] = "35013"
            for row in rows:
                if str(row.get("fac_closed_ind") or "").strip() == "1":
                    continue
                fips = str(row.get("state_county_fips_code") or "").strip().zfill(5)
                if fips not in counts:
                    cn = str(row.get("county_name") or "").strip().upper().replace(" COUNTY", "")
                    fips = name_map.get(cn, "")
                if fips in counts:
                    counts[fips] += 1
            yr_now = dt.date.today().strftime("%Y")
            records = []
            for fips, c in sorted(NM_COUNTIES.items(), key=lambda kv: kv[1]["name"]):
                if fips_filter and fips not in fips_filter:
                    continue
                pop = c.get("pop") or 1
                cnt = counts[fips]
                val = round((cnt / pop) * 100000.0, 2) if metric == "tri_rate" else float(cnt)
                records.append({
                    "category_code": f"GeoCnty.{int(fips[2:])}",
                    "category_title": c["name"],
                    "series_code": f"Year.{yr_now}",
                    "series_title": yr_now,
                    "constant_title": yr_now,
                    "fips": fips,
                    "value": val,
                    "value_title": f"{val:.1f}" if metric == "tri_rate" else str(cnt),
                    "lcl": None,
                    "ucl": None,
                    "numerator": cnt,
                    "denominator": pop,
                    "attr": "",
                    "note": "EPA Envirofacts TRI",
                    "suppression_state": "ok",
                })
            return {
                "builder_path": f"epa/{metric}",
                "module": "epa",
                "title": f"EPA Envirofacts — {meta['title']}",
                "official_builder_url": "https://www.epa.gov/enviro/envirofacts-data-service-api",
                "parse_status": "OK",
                "view_title": "Active Toxic Release Inventory Facilities",
                "measure_title": meta["unit"],
                "measure_type": "crude_rate" if metric == "tri_rate" else "count",
                "rate_base": 100000 if metric == "tri_rate" else None,
                "data_notes": "Source: U.S. EPA Envirofacts Toxic Release Inventory (TRI) active reporting industrial facilities in New Mexico.",
                "records": records,
            }
        else:
            if not api_key.strip() or not api_email.strip():
                raise HTTPException(
                    status_code=401,
                    detail="EPA AQS Air Quality API requires both your registered email and free API key. Click the info button (?) to register instantly at aqs.epa.gov/data/api/signup.",
                )
            records = []
            async with httpx.AsyncClient(headers={"User-Agent": UA}, timeout=timeout) as client:
                for yr in spec["years"]:
                    r = await client.get(
                        "https://aqs.epa.gov/data/api/annualData/byState",
                        params={
                            "email": api_email.strip(),
                            "key": api_key.strip(),
                            "param": meta["param"],
                            "bdate": f"{yr}0101",
                            "edate": f"{yr}1231",
                            "state": "35",
                        },
                    )
                    if r.status_code in (401, 403):
                        raise HTTPException(status_code=401, detail="EPA AQS rejected your email/API key.")
                    data = r.json()
                    header = (data.get("Header") or [{}])[0]
                    if header.get("status") == "Failed":
                        raise HTTPException(status_code=401, detail=f"EPA AQS API error: {header.get('error', 'Check email & API key')}")
                    by_county: dict[str, list[float]] = {}
                    for row in data.get("Data", []):
                        c_code = str(row.get("county_code") or "").zfill(3)
                        fips = f"35{c_code}"
                        if fips not in NM_COUNTIES or (fips_filter and fips not in fips_filter):
                            continue
                        try:
                            am = float(row["arithmetic_mean"])
                            by_county.setdefault(fips, []).append(am)
                        except (TypeError, ValueError, KeyError):
                            pass
                    for fips, vals in sorted(by_county.items()):
                        mean_v = round(sum(vals) / len(vals), 4)
                        records.append({
                            "category_code": f"GeoCnty.{int(fips[2:])}",
                            "category_title": NM_COUNTIES[fips]["name"],
                            "series_code": f"Year.{yr}",
                            "series_title": yr,
                            "constant_title": yr,
                            "fips": fips,
                            "value": mean_v,
                            "value_title": f"{mean_v:.2f}",
                            "lcl": round(min(vals), 4) if len(vals) > 1 else None,
                            "ucl": round(max(vals), 4) if len(vals) > 1 else None,
                            "numerator": len(vals),
                            "denominator": NM_COUNTIES[fips].get("pop"),
                            "attr": "",
                            "note": f"Mean across {len(vals)} EPA AQS monitor records",
                            "suppression_state": "ok",
                        })
            return {
                "builder_path": f"epa/{metric}",
                "module": "epa",
                "title": f"EPA AQS Air Quality — {meta['title']}",
                "official_builder_url": "https://aqs.epa.gov/aqsweb/documents/data_api.html",
                "parse_status": "OK" if records else "VALID_EMPTY",
                "view_title": f"EPA AQS Annual Summary ({', '.join(spec['years'])})",
                "measure_title": meta["unit"],
                "measure_type": "crude_rate",
                "rate_base": None,
                "data_notes": "Source: U.S. EPA Air Quality System (AQS) monitoring stations in New Mexico. Counties without active federal monitors for this pollutant are omitted.",
                "records": sorted(records, key=lambda x: (x["category_title"], x["series_title"])),
            }

    raise HTTPException(status_code=400, detail="Unsupported source")
