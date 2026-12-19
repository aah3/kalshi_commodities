"""Phase 1 ingest parsers and event-study tests. No network."""

from __future__ import annotations

from energy.data.eia_hist import parse_eia_hist_html
from energy.data.gdelt import parse_timeline
from energy.data.rss import parse_rss
from energy.research.event_study import run_event_study
from energy.research.loaders import load_eia_hist_fixture, load_fixture_study_inputs
from pathlib import Path


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "energy"


def test_parse_eia_hist_fixture():
    rows = load_eia_hist_fixture()
    assert rows[0]["period"] == "2026-02-06"
    assert rows[-1]["value"] == 459495
    html = (FIXTURES / "eia_wcestus1_2026.html").read_text(encoding="utf-8")
    assert parse_eia_hist_html(html, year=2025) == []
    table = (FIXTURES / "eia_wcestus1_sample.html").read_text(encoding="utf-8")
    parsed = parse_eia_hist_html(table, year=2026)
    assert parsed[0] == {
        "period": "2026-03-06",
        "series": "WCESTUS1",
        "value": 443103.0,
        "units": "MBBL",
    }
    assert parsed[-1]["period"] == "2026-04-10"


def test_parse_rss_fixture():
    xml_text = (FIXTURES / "rss_sample.xml").read_text(encoding="utf-8")
    items = parse_rss(xml_text, source="sample")
    assert items[0]["title"].startswith("Hormuz")
    assert items[0]["source"] == "sample"


def test_parse_gdelt_timeline():
    points = parse_timeline(
        {"timeline": [{"date": "20260302", "value": 1.8}, {"date": "2026-03-16", "norm": 2.1}]}
    )
    assert points[0] == {"date": "2026-03-02", "intensity": 1.8}
    assert points[1]["intensity"] == 2.1


def test_event_study_finds_underpriced_first_print():
    inputs = load_fixture_study_inputs()
    study = run_event_study(
        brent_rows=inputs["brent_rows"],
        wti_rows=inputs["wti_rows"],
        inventory_rows=inputs["inventory_rows"],
        news_intensity=inputs["news_intensity"],
    )
    assert study["first_print_share_of_peak_move"] < 0.25
    assert "did not finish" in study["pricing_gap_conclusion"]
    march = next(w for w in study["windows"] if w["name"] == "first_print_to_march_end")
    assert march["brent"]["end_price"] == 126.69
    assert study["inventory"]["n"] >= 1
    assert any(f["feature"] == "brent_wti_spread" and f["led_price"] for f in study["leading_features"])
