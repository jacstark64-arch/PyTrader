from pathlib import Path
from types import SimpleNamespace

import pandas as pd

import F_Trader_4 as trader


def test_direct_ticker_shows_indicators_and_profile_with_active_filters(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = trader.QApplication.instance() or trader.QApplication([])
    window = trader.MainWindow()
    dates = pd.date_range("2025-01-01", periods=100, freq="D")
    prices = pd.Series(range(100, 200), index=dates, dtype=float)
    history = pd.DataFrame({
        "Open": prices,
        "High": prices + 2,
        "Low": prices - 2,
        "Close": prices + 1,
        "Volume": prices * 10,
    })
    profile = {
        "longName": "Empresa de prueba",
        "sector": "Tecnología",
        "industry": "Software",
        "longBusinessSummary": "Desarrolla software para empresas.",
        "trailingEps": 2,
    }
    calls = []

    def fetch_ticker(ticker):
        calls.append(ticker)
        if ticker == "SINPERFIL":
            raise RuntimeError("Perfil temporalmente no disponible")
        return SimpleNamespace(info=profile)

    monkeypatch.setattr(trader.yf, "Ticker", fetch_ticker)
    monkeypatch.setattr(trader, "download_data_safe", lambda *a, **k: (history, None))
    monkeypatch.setattr(trader, "DELAY_BETWEEN_REQUESTS", 0)
    monkeypatch.setattr(trader, "MIN_SCORE_TO_DISPLAY", 100)
    monkeypatch.setattr(
        trader, "export_unanalyzed_tickers", lambda _: (Path("simulado.txt"), 0)
    )
    monkeypatch.setattr(trader, "send_high_score_email", lambda _: (False, "Sin correo"))
    monkeypatch.setattr(window, "_schedule_next_timed_analysis", lambda: None)

    def wait_for_analysis():
        assert window.analysis_thread.wait(5000)
        app.processEvents()

    try:
        window.show()
        window.analysis_mode = "low"
        window.set_signal_filter("vender")
        window.E_Ticker.setPlainText("NASDAQ:TEST")
        window.B_Ticker.click()
        wait_for_analysis()

        assert calls == ["TEST"]
        assert window.G_Analisis.title() == "Análisis"
        assert window.cumulative_results[0]["PER"] == 100
        assert window.cumulative_results[0]["Score"] < trader.MIN_SCORE_TO_DISPLAY
        assert window.cumulative_results[0]["Signal"] == "ESPERA"
        window.refresh_results_table()
        assert window.E_Resultados.rowCount() == 1
        assert not window.E_Resultados.isRowHidden(0)
        assert window.company_summary.isVisible()
        assert window.company_summary.geometry().bottom() < window.E_Visor.geometry().top()
        assert window.company_summary.toPlainText().splitlines() == [
            "Empresa de prueba (TEST)",
            "Sector: Tecnología",
            "Industria: Software",
            "",
            "Desarrolla software para empresas.",
        ]

        window.E_Ticker.setPlainText("SINPERFIL")
        window.B_Ticker.click()
        wait_for_analysis()
        assert window.E_Resultados.rowCount() == 1
        assert window.cumulative_results[0]["PER"] == "N/A"
        assert "Industria: No disponible" in window.company_summary.toPlainText()

        window.start_analysis(["LISTA"])
        wait_for_analysis()
        assert window.E_Resultados.rowCount() == 0
        assert window.company_summary.isHidden()
        assert window.active_signal_filter() == "vender"
    finally:
        window.close()
