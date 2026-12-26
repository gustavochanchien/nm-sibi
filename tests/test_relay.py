"""Unit & validation tests for the Hybrid C NM-SIBI Live Query Relay (relay/app.py)."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "harvester"))
sys.path.insert(0, str(ROOT))

from parsers import decode_ibis_html, infer_measure_type_and_base, parse_view_html
from relay.app import app, normalize_and_validate_query

client = TestClient(app)


def test_decode_ibis_html_preserves_utf8_accents():
    raw = "Doña Ana County — ≥ 30%".encode("utf-8")
    assert decode_ibis_html(raw, "text/html;charset=ISO-8859-1") == "Doña Ana County — ≥ 30%"


def test_parsers_explicit_statuses_and_count_rate_base():
    mt, rb = infer_measure_type_and_base("Population Count", "Estimated Population Counts", "pop", "pop/PopCnty/Count.html")
    assert mt == "count"
    assert rb is None

    mt2, rb2 = infer_measure_type_and_base("Drank Any Alcohol", "", "brfss", "brfss/AlcoholAny/AA11_.html")
    assert mt2 == "survey_weighted"
    assert rb2 == 100

    blocked = parse_view_html("<html><body>503 Service Temporarily Unavailable mod_qos</body></html>")
    assert blocked["parse_status"] == "MOD_QOS_BLOCKED"

    broken = parse_view_html("<html><body>Broken page without records</body></html>")
    assert broken["parse_status"] == "PARSE_ERROR"

    valid_empty = parse_view_html("<html><script>foo_DataViz.records = [];</script></html>")
    assert valid_empty["parse_status"] == "VALID_EMPTY"

    suppressed = parse_view_html(
        '<html><script>x_DataViz.records = [{"Category":"GeoCnty.21","CategoryTitle":"Harding","MeasureValue":"**","MeasureValueTitle":"**","ValueAttributeName":"Suppressed"}];</script></html>'
    )
    assert suppressed["parse_status"] == "OK"
    assert suppressed["records"][0]["measure_value"] is None
    assert suppressed["records"][0]["suppression_state"] == "suppressed"


def test_relay_allowlist_canonical_key_and_sas_bomb_guard():
    # Reject SSRF / unknown path
    res = client.get("/api/query", params={"path": "../../etc/passwd", "years": "2025"})
    assert res.status_code == 400

    # Reject pre-2000 years
    res = client.get("/api/query", params={"path": "mort/Indicator/Alcohol.html", "years": "1998,2025"})
    assert res.status_code == 400

    # Reject Small Area combinatorial SAS bomb (>10 years)
    yrs = ",".join(str(y) for y in range(2010, 2026))
    res = client.get("/api/query", params={"path": "mort/Indicator/Alcohol.html", "geo": "GeoSarea", "years": yrs})
    assert res.status_code == 400

    # Canonical key matches regardless of parameter ordering or all-33 vs empty cnty
    _, _, h1 = normalize_and_validate_query("mort/Indicator/Alcohol.html", "GeoCnty", "31,1", "Year", "2023,2025", "GeoProxy", "YearProxy", ["Sex:1"])
    _, _, h2 = normalize_and_validate_query("mort/Indicator/Alcohol.html", "GeoCnty", "1,31", "Year", "2025,2023", "GeoProxy", "YearProxy", ["Sex:1"])
    assert h1 == h2


def test_relay_health_endpoint():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["builders_allowlisted"] > 500


def test_external_query_allowlist_byok_and_nppes_workforce():
    # Reject unknown source & metric
    assert client.get("/api/external/query", params={"source": "bogus", "metric": "x"}).status_code == 400
    assert client.get("/api/external/query", params={"source": "census", "metric": "DROP_TABLE"}).status_code == 400

    # Census requires BYOK API key on cache miss -> friendly 401 with signup URL
    r_census = client.get("/api/external/query", params={"source": "census", "metric": "DP03_0062E", "years": "2023"})
    assert r_census.status_code == 401
    assert "api.census.gov/data/key_signup.html" in r_census.json()["detail"]

    # EPA AQS requires email + API key -> friendly 401 with signup URL
    r_epa = client.get("/api/external/query", params={"source": "epa", "metric": "aqs_88101", "years": "2024"})
    assert r_epa.status_code == 401
    assert "aqs.epa.gov/data/api/signup" in r_epa.json()["detail"]

    # CMS NPPES verified workforce serves all 33 NM counties cleanly with zero key
    r_wf = client.get("/api/external/query", params={"source": "hrsa", "metric": "pcp_per100k"})
    assert r_wf.status_code == 200
    body = r_wf.json()
    assert body["parse_status"] == "OK"
    assert body["record_count"] == 33
    assert any(rec["fips"] == "35001" for rec in body["records"])
