"""Unit tests for NM-SIBI polite NM-IBIS parsers & SQLite shard builder."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "harvester"))

from parsers import classify_view_dimension, parse_catalog_html, parse_view_html


def test_parse_catalog_html_extracts_views_and_metadata():
    sample = '''
    <script>
    var data = [
      {
        "name": "AlcoholRelatedDth",
        "title": "Alcohol - Alcohol-Related Death",
        "orgUnitName": "BVRHS",
        "orgUnitTitle": "Bureau of Vital Records &amp; Health Statistics",
        "dataSourceNames": "<ul><li>BVRHS_Dth</li></ul>",
        "dataSourceTitles": "<ul><li>NM Death Certificate Database</li></ul>",
        "publishedDate": "2025-03-14",
        "viewNames": "<ul><li>AlcoholRelatedDth.Cnty</li><li>AlcoholRelatedDth.Year.NM_US</li><li>AlcoholRelatedDth.RacEth</li></ul>"
      }
    ];
    </script>
    '''
    items = parse_catalog_html(sample)
    assert len(items) == 1
    assert items[0]["name"] == "AlcoholRelatedDth"
    assert items[0]["org_unit_title"] == "Bureau of Vital Records & Health Statistics"
    assert items[0]["views"] == [
        "AlcoholRelatedDth.Cnty",
        "AlcoholRelatedDth.Year.NM_US",
        "AlcoholRelatedDth.RacEth",
    ]


def test_classify_view_dimension():
    assert classify_view_dimension("AlcoholRelatedDth.Cnty") == "county"
    assert classify_view_dimension("AlcoholRelatedDth.Year.NM_US") == "year"
    assert classify_view_dimension("AlcoholRelatedDth.RacEth") == "raceth"
    assert classify_view_dimension("DrugOverdoseDth.UrbanRur") == "urban_rural"


def test_parse_view_html_extracts_records_measure_and_notes():
    sample = '''
    <html><body>
    <h1>Alcohol-related Deaths by County, New Mexico, 2019-2023</h1>
    <section><h2>Data Notes</h2>Rates have been age-adjusted to the 2000 US standard population.</section>
    <script>
      var cols = [{"field": "MeasureValue", "title": "Deaths per 100,000 Population, Age-adjusted"}];
      AlcoholRelatedDth_Cnty_DataViz.records = [
        {
          "rowID": "1",
          "Category": "GeoCnty.11",
          "CategoryTitle": "De Baca",
          "CategorySortOrder": "6",
          "Constant": "YearGrp5Yrs.2023",
          "ConstantTitle": "2019-2023",
          "MeasureValue": "100.1",
          "LowerConfidenceLimit": "26.5",
          "UpperConfidenceLimit": "173.8",
          "Numerator": "9",
          "Denominator": "8445",
          "ValueAttributeName": "Unstable",
          "Note": "#"
        }
      ];
    </script>
    </body></html>
    '''
    parsed = parse_view_html(sample)
    assert parsed["view_title"] == "Alcohol-related Deaths by County, New Mexico, 2019-2023"
    assert parsed["measure_title"] == "Deaths per 100,000 Population, Age-adjusted"
    assert parsed["rate_base"] == 100_000
    assert "age-adjusted" in parsed["data_notes"]
    assert len(parsed["records"]) == 1
    r = parsed["records"][0]
    assert r["category_code"] == "GeoCnty.11"
    assert r["measure_value"] == 100.1
    assert r["value_attr"] == "Unstable"
    assert r["numerator"] == 9.0


def test_inspect_builder_form_handles_checkbox_and_select_years():
    from backfill_broken_l1 import FALLBACK_BUILDERS, inspect_builder_form

    assert len(FALLBACK_BUILDERS) == 17
    acs_html = '''
    <form>
      <input name="Year" type="checkbox" value="2019" checked>
      <input name="Year" type="checkbox" value="2018">
      <select name="GeoCnty"><option value="1">Bernalillo</option></select>
      <select name="_CategoryGroupByDimensionName">
        <option value="GeoProxy">Geo</option>
        <option value="Year">Year</option>
      </select>
    </form>
    '''
    meta = inspect_builder_form(acs_html)
    assert meta["year_dim"] == "Year"
    assert meta["years"] == ["2019", "2018"]
    assert "GeoCnty" in meta["geo_proxies"]
    assert not meta["has_year_proxy"]

    brfss_html = '''
    <form id="form">
      <input id="selection.1.1" name="AlcoholChrnHvy" type="radio" value="1" checked>
      <input name="YearProxy" type="radio" value="Year11_All" checked>
      <select name="Year11_All">
        <option value="2023">2023</option>
        <option value="2022">(no 2022 data)</option>
        <option value="2021">2021</option>
      </select>
    </form>
    '''
    bmeta = inspect_builder_form(brfss_html)
    assert bmeta["year_dim"] == "Year11_All"
    assert bmeta["years"] == ["2023", "2021"]
    assert bmeta["has_year_proxy"]
    assert ("AlcoholChrnHvy", "1") in bmeta["default_checked"]

