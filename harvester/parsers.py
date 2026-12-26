"""Parsers for official NM-IBIS (ibis.doh.nm.gov) HTML pages & embedded Kendo DataViz JSON."""

import html
import json
import re
from typing import Any


def strip_html(text: str) -> str:
    if not text:
        return ""
    s = re.sub(r"<[^>]+>", " ", text)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def extract_li_items(fragment: str) -> list[str]:
    if not fragment:
        return []
    return [strip_html(m) for m in re.findall(r"<li[^>]*>(.*?)</li>", fragment, re.S | re.I) if strip_html(m)]


def extract_js_array(raw_html: str, start_idx: int) -> str | None:
    """Bracket-balanced extractor for an embedded JS array starting at '['."""
    idx = raw_html.find("[", start_idx)
    if idx == -1:
        return None
    depth = 0
    in_str = False
    str_ch = ""
    esc = False
    for i in range(idx, len(raw_html)):
        ch = raw_html[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == str_ch:
                in_str = False
        else:
            if ch in ('"', "'"):
                in_str = True
                str_ch = ch
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return raw_html[idx : i + 1]
    return None


def parse_catalog_html(raw_html: str) -> list[dict[str, Any]]:
    """Parse master indicator catalog from https://ibis.doh.nm.gov/indicator/index/Table.html."""
    anchor = raw_html.find('"name"')
    if anchor == -1:
        anchor = raw_html.find("ACSCondED")
    if anchor == -1:
        return []
    # Walk backwards to find the opening '[' of the Kendo data array
    arr_start = raw_html.rfind("[", 0, anchor)
    if arr_start == -1:
        return []
    arr_text = extract_js_array(raw_html, arr_start)
    if not arr_text:
        return []
    # Clean trailing commas before ] or }
    cleaned = re.sub(r",\s*([}\]])", r"\1", arr_text)
    items = json.loads(cleaned)

    out = []
    for it in items:
        name = str(it.get("name", "")).strip()
        if not name or name.startswith("#"):
            continue
        views = extract_li_items(it.get("viewNames", ""))
        ds_names = extract_li_items(it.get("dataSourceNames", ""))
        ds_titles = extract_li_items(it.get("dataSourceTitles", ""))
        out.append({
            "name": name,
            "title": strip_html(str(it.get("title", name))),
            "org_unit_name": str(it.get("orgUnitName", "")).strip(),
            "org_unit_title": strip_html(str(it.get("orgUnitTitle", ""))),
            "data_source_names": ds_names,
            "data_source_titles": ds_titles,
            "published_date": str(it.get("publishedDate", "")).strip(),
            "views": views,
            "summary_url": f"https://ibis.doh.nm.gov/indicator/summary/{name}.html",
        })
    return out


def classify_view_dimension(view_name: str) -> str:
    v = view_name.lower()
    if ".cnty" in v or "county" in v:
        return "county"
    if ".raceth" in v or "raceth" in v:
        return "raceth"
    if ".year" in v or "nm_us" in v:
        return "year"
    if ".region" in v:
        return "region"
    if ".urbanrur" in v or "urban" in v:
        return "urban_rural"
    if ".sex" in v:
        return "sex"
    if ".age" in v:
        return "age"
    return "other"


def decode_ibis_html(raw_bytes: bytes, content_type: str = "") -> str:
    """Decode NM-IBIS HTML cleanly without corrupting UTF-8 accents (e.g. Doña Ana)."""
    ct_m = re.search(r"charset=([a-zA-Z0-9_-]+)", content_type or "", re.I)
    if ct_m and ct_m.group(1).lower().replace("_", "-") in ("utf-8", "utf8"):
        return raw_bytes.decode("utf-8", errors="replace")
    # Try strict UTF-8 first (handles modern NM-IBIS UTF-8 bytes even when Apache header claims ISO-8859-1)
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return raw_bytes.decode("latin1", errors="replace")


def to_float(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        s = str(v).replace(",", "").replace("%", "").strip()
        if s in ("", "*", "**", "#", "NA", "N/A", "null", "Suppressed"):
            return None
        return float(s)
    except (ValueError, TypeError):
        return None


def classify_suppression(val: float | None, value_title: str, value_attr: str, note: str) -> str:
    """Preserve public-health distinction between suppressed (**), unstable (#), missing, and valid values."""
    attr_l = (value_attr or "").lower()
    vt = (value_title or "").strip()
    nt = (note or "").strip()
    if "suppress" in attr_l or vt in ("*", "**") or "**" in nt:
        return "suppressed"
    if "unstable" in attr_l or "#" in nt or "#" in vt:
        return "unstable"
    if val is None:
        return "missing"
    return "ok"


def infer_measure_type_and_base(
    measure_title: str,
    view_title: str = "",
    module_key: str = "",
    builder_path: str = "",
) -> tuple[str, int | None]:
    """
    Distinguish count, age_adjusted, crude_rate, survey_weighted, and acs measures cleanly.
    Never silently default raw Counts to rate_base = 100,000.
    """
    mk = (module_key or "").lower()
    bp = (builder_path or "").lower()
    hay = f"{measure_title} {view_title} {bp}".lower()

    if mk in ("brfss", "yrrs", "prams"):
        return "survey_weighted", 100
    if mk == "acs":
        return "acs", 100 if ("percent" in hay or "%" in hay) else None

    # Raw count detection (must precede default 100,000 rate fallback!)
    is_count = (
        re.search(r"\b(count|number of|total population|residents|incidents|deaths|births|visits)\b", hay)
        and not re.search(r"\b(per\s+[\d,]+|rate|percent|%|ratio|proportion)\b", hay)
    ) or bp.endswith(("count.html", "num.html", "number.html"))
    if is_count:
        return "count", None

    if "percent" in hay or "%" in hay:
        rate_base: int | None = 100
    elif "1,000" in hay or "1000" in hay:
        rate_base = 1_000
    elif "10,000" in hay or "10000" in hay:
        rate_base = 10_000
    elif "years" in hay and "per " not in hay:
        rate_base = 1
    else:
        rate_base = 100_000

    if "age-adjust" in hay or "age adjust" in hay or "aarat" in bp or "agerate" in bp:
        return "age_adjusted", rate_base
    return "crude_rate", rate_base


def parse_view_html(
    raw_html: str,
    module_key: str = "",
    builder_path: str = "",
) -> dict[str, Any]:
    """
    Parse embedded *_DataViz.records JSON, measure metadata, NMDOH data notes,
    and an explicit parse_status (OK | VALID_EMPTY | MOD_QOS_BLOCKED | SESSION_EXPIRED | PARSE_ERROR).
    """
    records = []
    parse_status = "PARSE_ERROR"

    low_head = raw_html[:6000].lower()
    if "mod_qos" in low_head or "too many requests" in low_head or "service temporarily unavailable" in low_head:
        return {
            "parse_status": "MOD_QOS_BLOCKED",
            "view_title": "",
            "records": [],
            "measure_title": "",
            "measure_type": "unknown",
            "rate_base": None,
            "data_notes": "",
        }

    m = re.search(r"DataViz\.records\s*=", raw_html) or re.search(r'"records"\s*:\s*\[', raw_html)
    if m:
        arr_text = extract_js_array(raw_html, m.start())
        if arr_text is not None:
            cleaned = re.sub(r",\s*([}\]])", r"\1", arr_text)
            try:
                raw_recs = json.loads(cleaned)
                for r in raw_recs:
                    mv = to_float(r.get("MeasureValue"))
                    mvt = strip_html(str(r.get("MeasureValueTitle", "")))
                    vattr = strip_html(str(r.get("ValueAttributeName", "")))
                    note = strip_html(str(r.get("Note", "")))
                    records.append({
                        "row_id": str(r.get("rowID", "")),
                        "category_code": str(r.get("Category", "")),
                        "category_title": strip_html(str(r.get("CategoryTitle", ""))),
                        "category_sort": int(r["CategorySortOrder"]) if str(r.get("CategorySortOrder", "")).isdigit() else None,
                        "series_code": str(r.get("Series", "")),
                        "series_title": strip_html(str(r.get("SeriesTitle", ""))),
                        "series_sort": int(r["SeriesSortOrder"]) if str(r.get("SeriesSortOrder", "")).isdigit() else None,
                        "constant_code": str(r.get("Constant", "")),
                        "constant_title": strip_html(str(r.get("ConstantTitle", ""))),
                        "constant_sort": int(r["ConstantSortOrder"]) if str(r.get("ConstantSortOrder", "")).isdigit() else None,
                        "measure_value": mv,
                        "measure_title": mvt,
                        "lcl": to_float(r.get("LowerConfidenceLimit")),
                        "ucl": to_float(r.get("UpperConfidenceLimit")),
                        "numerator": to_float(r.get("Numerator")),
                        "denominator": to_float(r.get("Denominator")),
                        "value_attr": vattr,
                        "note": note,
                        "suppression_state": classify_suppression(mv, mvt, vattr, note),
                    })
                parse_status = "OK" if len(records) > 0 else "VALID_EMPTY"
            except json.JSONDecodeError:
                parse_status = "PARSE_ERROR"
    else:
        if "query definition" in low_head or "session" in low_head and "expired" in low_head:
            parse_status = "SESSION_EXPIRED"
        elif "no data" in raw_html.lower() and "query results" in raw_html.lower():
            parse_status = "VALID_EMPTY"

    # Extract view title from <h1>
    view_title = ""
    h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", raw_html, re.S | re.I)
    if h1_m:
        view_title = strip_html(h1_m.group(1))

    # Extract measure title / y-axis unit from Kendo grid column or chart valueAxis
    measure_title = ""
    mt_patterns = [
        r'"field"\s*:\s*"MeasureValue"[^\}]{0,400}"title"\s*:\s*"([^"]+)"',
        r'"title"\s*:\s*"([^"]+)"[^\}]{0,400}"field"\s*:\s*"MeasureValue"',
        r'valueAxis\s*:\s*\{.{0,400}"text"\s*:\s*"([^"]+)"',
        r'"valueAxis"\s*:\s*\{.{0,400}"text"\s*:\s*"([^"]+)"',
        r'"text"\s*:\s*"([^"]*(?:per\s+[\d,]+|Percent|%|Rate|Years|Ratio|Number|Count)[^"]*)"',
    ]
    for pat in mt_patterns:
        m_mt = re.search(pat, raw_html, re.S | re.I)
        if m_mt:
            cand = strip_html(m_mt.group(1))
            if cand and len(cand) < 160:
                measure_title = cand
                break

    measure_type, rate_base = infer_measure_type_and_base(
        measure_title, view_title, module_key=module_key, builder_path=builder_path
    )

    # Extract official NMDOH definition, data notes & population estimate vintage notices
    notes = []
    for sec_head, sec_body in re.findall(
        r"<h2[^>]*>\s*(Definition|Data Notes|How the Measure is Calculated)\s*</h2>(.*?)</section>",
        raw_html,
        re.S | re.I,
    ):
        body = strip_html(sec_body)
        if body and len(body) > 15:
            notes.append(f"{strip_html(sec_head)}: {body[:380]}")
    for nm in re.findall(r"<h4[^>]*>([^<]+)</h4>\s*<p>(.*?)</p>", raw_html, re.S | re.I):
        head = strip_html(nm[0])
        body = strip_html(nm[1])
        if body and len(body) > 20 and len(notes) < 6:
            notes.append(f"{head}: {body[:380]}")

    return {
        "parse_status": parse_status,
        "view_title": view_title,
        "records": records,
        "measure_title": measure_title,
        "measure_type": measure_type,
        "rate_base": rate_base,
        "data_notes": " | ".join(notes),
    }
