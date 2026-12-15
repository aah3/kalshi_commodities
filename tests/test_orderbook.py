"""Order book Decimal handling and REST/WS parsers."""

from decimal import Decimal

from margin.orderbook import (
    OrderBook,
    apply_ws_delta,
    parse_rest_orderbook,
    parse_ws_snapshot_msg,
)


def test_negative_prices_and_fractional_sizes():
    book = OrderBook(ticker="KXHHGASFUTURE")
    book.apply_snapshot(
        bids=[(Decimal("-0.50"), Decimal("10.50")), (Decimal("-0.40"), Decimal("1.00"))],
        asks=[(Decimal("-0.30"), Decimal("2.25")), (Decimal("-0.20"), Decimal("3.00"))],
    )
    assert book.best_bid == Decimal("-0.40")
    assert book.best_ask == Decimal("-0.30")
    assert book.bid_levels()[0].quantity == Decimal("1.00")


def test_parse_rest_orderbook_sorts_best_first():
    payload = {
        "orderbook": {
            # unsorted / worst-first as seen on live API
            "bids": [["0.10", "1.00"], ["0.50", "2.00"], ["0.40", "3.00"]],
            "asks": [["0.90", "1.00"], ["0.60", "2.00"], ["0.70", "3.00"]],
        }
    }
    book = parse_rest_orderbook("KXWTIFUTURE", payload)
    assert [lvl.price for lvl in book.bid_levels()] == [
        Decimal("0.50"),
        Decimal("0.40"),
        Decimal("0.10"),
    ]
    assert [lvl.price for lvl in book.ask_levels()] == [
        Decimal("0.60"),
        Decimal("0.70"),
        Decimal("0.90"),
    ]


def test_ws_snapshot_and_delta():
    snap = parse_ws_snapshot_msg(
        {
            "market_ticker": "KXWTIFUTURE",
            "bid": [["0.70", "10.00"]],
            "ask": [["0.71", "5.00"]],
        },
        seq=1,
    )
    assert snap.best_bid == Decimal("0.70")
    apply_ws_delta(
        snap,
        {"market_ticker": "KXWTIFUTURE", "side": "bid", "price": "0.70", "delta": "-10.00"},
        seq=2,
    )
    assert snap.best_bid is None
    apply_ws_delta(
        snap,
        {"market_ticker": "KXWTIFUTURE", "side": "ask", "price": "0.71", "delta": "1.50"},
        seq=3,
    )
    assert snap.asks[Decimal("0.71")] == Decimal("6.50")


def test_empty_ws_snapshot_sides_omitted():
    book = parse_ws_snapshot_msg({"market_ticker": "T"}, seq=1)
    assert book.is_empty()
