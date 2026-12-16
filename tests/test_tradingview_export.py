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


def test_timed_analysis_exports_buys_and_manual_export_uses_visible_rows(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = trader.QApplication.instance() or trader.QApplication([])
    window = trader.MainWindow()
    results = [
        {"Ticker": ticker, "Signal": signal, "Score": score, "Fecha": "2025-01-02"}
        for ticker, signal, score in (
            ("NASDAQ:AAPL", "COMPRA FUERTE", 99),
            ("BME:SAN", "COMPRA TEMPRANA", 95),
            ("NYSE:IBM", "VENTA", 90),
            ("NASDAQ:MSFT", "ESPERA", 85),
        )
    ]
    monkeypatch.setattr(trader, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(trader, "MIN_SCORE_TO_DISPLAY", 80)
    monkeypatch.setattr(trader, "send_high_score_email", lambda _: (False, "Sin correo"))
    monkeypatch.setattr(
        trader.AnalysisThread, "run", lambda thread: thread.finished.emit(results)
    )
    monkeypatch.setattr(window, "_is_loop_time_allowed", lambda: True)
    monkeypatch.setattr(
        window, "_load_loop_tickers", lambda: [row["Ticker"] for row in results]
    )
    monkeypatch.setattr(window, "_schedule_next_timed_analysis", lambda: None)

    try:
        window.C_Tiempo.blockSignals(True)
        window.C_Tiempo.setChecked(True)
        window.C_Tiempo.blockSignals(False)
        window.set_signal_filter("vender")

        window.on_loop_timer_timeout()
        assert window.analysis_thread.wait(5000)
        app.processEvents()

        (loop_file,) = tmp_path.glob("Loop_*.txt")
        assert loop_file.read_text(encoding="utf-8") == "NASDAQ:AAPL,BME:SAN"
        loop_file.unlink()

        window.on_b_reiniciar()
        assert window.analysis_thread.wait(5000)
        app.processEvents()

        assert not list(tmp_path.glob("Loop_*.txt"))
        window.on_b_generar_lista()
        assert (tmp_path / "Mi_Screener.txt").read_text(encoding="utf-8") == (
            "###Vender,NYSE:IBM\n"
        )
    finally:
        window.close()
