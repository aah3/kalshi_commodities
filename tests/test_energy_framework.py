"""Energy framework tests. No network."""

from __future__ import annotations

from energy.agents.news import tag_headline
from energy.agents.oil_expert import assess_oil
from energy.data.cftc import parse_cot_rows
from energy.data.eia import parse_eia_rows
from energy.data.fred import parse_fred_csv
from energy.data.gdelt import parse_gdelt
from energy.data.snapshot import load_offline_snapshot
from energy.features.regime import detect_regime
from energy.strategies.router import route_strategy
from energy.venues.kalshi import KALSHI_SYMBOLS
from energy.venues.registry import get_venue, list_venues


def test_venues_include_kalshi_default():
    assert "kalshi" in list_venues()
    venue = get_venue("kalshi")
    symbols = {item.symbol: item.venue_symbol for item in venue.list_instruments()}
    assert symbols["BRENT"] == "KXBRENTFUTURE"
    assert KALSHI_SYMBOLS["WTI"] == "KXWTIFUTURE"
    quote = venue.get_quote("BRENT")
    assert quote.venue_symbol == "KXBRENTFUTURE"
    assert quote.mid is not None


def test_paper_venue_quotes():
    venue = get_venue("paper")
    assert venue.get_quote("WTI").last == 81.25


def test_parse_fred_csv():
    text = "observation_date,DCOILBRENTEU\n2026-12-16,86.18\n2026-12-17,89.66\n2026-12-18,.\n"
    rows = parse_fred_csv(text)
    assert rows[-1] == {"date": "2026-12-17", "value": 89.66}


def test_parse_eia_rows():
    payload = {
        "response": {
            "data": [
                {"period": "2026-12-11", "series": "WCESTUS1", "value": "417800", "units": "MBBL"}
            ]
        }
    }
    rows = parse_eia_rows(payload)
    assert rows[0]["value"] == 417800.0


def test_parse_cot_and_gdelt():
    cot = parse_cot_rows(
        [
            {
                "report_date_as_yyyy_mm_dd": "2026-12-15",
                "market_and_exchange_names": "CRUDE OIL, LIGHT SWEET - NEW YORK MERCANTILE EXCHANGE",
                "open_interest_all": "1800000",
                "m_money_positions_long_all": "280000",
                "m_money_positions_short_all": "120000",
            }
        ]
    )
    assert cot[0]["managed_money_net"] == 160000
    news = parse_gdelt({"articles": [{"title": "Hormuz tanker risk", "url": "https://example.test"}]})
    assert news[0]["title"].startswith("Hormuz")


def test_offline_regime_and_assessment():
    snap = load_offline_snapshot()
    regime = detect_regime(snap)
    assert regime.shock
    assert regime.name == "shock"
    assessment = assess_oil(snap, regime, use_llm=False)
    assert assessment.source == "rules"
    assert assessment.pricing_gap == "underpriced_scarcity"
    assert assessment.recommended_posture == "long_prompt"
    assert "hormuz" in tag_headline(snap.news["articles"][0]["title"]) or "freight" in tag_headline(
        snap.news["articles"][0]["title"]
    )


def test_router_uses_slow_momentum_on_confirmed_shock():
    snap = load_offline_snapshot()
    regime = detect_regime(snap)
    assessment = assess_oil(snap, regime, use_llm=False)
    decision = route_strategy(regime, assessment)
    assert decision.sleeve == "slow_momentum"
    assert decision.size_haircut == 0.35


def test_router_flats_without_prices():
    snap = load_offline_snapshot()
    regime = detect_regime(snap)
    assessment = assess_oil(snap, regime, use_llm=False)
    decision = route_strategy(regime, assessment, prices_ok=False)
    assert decision.sleeve == "flat"
