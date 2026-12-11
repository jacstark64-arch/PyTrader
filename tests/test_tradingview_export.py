import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import F_Trader_4 as trader


@pytest.mark.parametrize(
    ("buys_only", "expected"),
    [
        (True, "NASDAQ:AAPL,BME:SAN,AMEX:SPY"),
        (False, "NASDAQ:AAPL,NYSE:IBM,BME:SAN,NASDAQ:MSFT,AMEX:SPY"),
    ],
)
def test_watchlist_writes_one_comma_separated_line(
    monkeypatch, tmp_path, buys_only, expected
):
    monkeypatch.setattr(trader, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(trader, "ORIGINAL_TICKER_MAP", {"AAPL": "NASDAQ:AAPL"})
    monkeypatch.setattr(trader, "YAHOO_EXCHANGE_BY_TICKER", {"SPY": "PCX"})
    results = [
        {"Ticker": "AAPL", "Signal": "COMPRA FUERTE"},
        {"Ticker": "NYSE:IBM", "Signal": "VENTA"},
        {"Ticker": "SAN.MC", "Signal": "Compra temprana"},
        {"Ticker": "NASDAQ:MSFT", "Signal": "ESPERA"},
        {"Ticker": "NASDAQ:AAPL", "Signal": "COMPRA TEMPRANA"},
        {"Ticker": "SPY", "Signal": "COMPRA"},
        {"Ticker": "UNKNOWN", "Signal": "COMPRA FUERTE"},
    ]

    path, count, skipped = trader.export_tradingview_watchlist(
        results, "watchlist.txt", buys_only=buys_only
    )

    assert path.read_text(encoding="utf-8") == expected
    assert count == len(expected.split(","))
    assert skipped == ["UNKNOWN"]


def test_loop_does_not_create_empty_watchlist(monkeypatch, tmp_path):
    monkeypatch.setattr(trader, "RESULTS_DIR", tmp_path)

    result = trader.export_tradingview_watchlist(
        [{"Ticker": "NYSE:IBM", "Signal": "VENTA"}],
        "Loop.txt",
        buys_only=True,
    )

    assert result == (None, 0, [])
    assert not list(tmp_path.iterdir())
