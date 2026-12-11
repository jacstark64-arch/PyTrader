"""Interfaz de Mi Screener y motor de análisis de cotizaciones."""

# ***********************************************************
#
#            11/12/2026
#            Mi Screener V8.03
#
# ***********************************************************
import contextlib
import io
import os
import smtplib
import sys
import time
from datetime import datetime, time as dt_time
from email.message import EmailMessage
from pathlib import Path
from textwrap import shorten
from urllib.parse import quote

from PyQt6 import uic
from PyQt6.QtCore import (  # pylint: disable=no-name-in-module
    QObject,
    Qt,
    QEvent,
    QUrl,
    QPoint,
    QPointF,
    QThread,
    QTimer,
    QTime,
    QSettings,
    pyqtSignal,
    QStringListModel,
)
from PyQt6.QtGui import (  # pylint: disable=no-name-in-module
    QAction,
    QBrush,
    QColor,
    QDesktopServices,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QTextCursor,
    QPainter,
    QPen,
    QPolygonF,
)
from PyQt6.QtWidgets import (  # pylint: disable=no-name-in-module
    QApplication,
    QMainWindow,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGroupBox,
    QLCDNumber,
    QListView,
    QMenu,
    QButtonGroup,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QMessageBox,
    QAbstractItemView,
    QHeaderView,
    QTextEdit,
    QFormLayout,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QComboBox,
    QSpinBox,
    QDoubleSpinBox,
    QCheckBox,
    QLineEdit,
    QWidget,
    QLabel,
    QFrame,
    QScrollArea,
)

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView  # pyright: ignore[reportMissingImports]
except ImportError:
    QWebEngineView = None

import numpy as np
import pandas as pd
import yfinance as yf

# =========================================================
# CONFIGURACIÓN
# =========================================================

PERIOD = "1y"
INTERVAL = "1d"

RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30
RSI_WEIGHT = 5
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
MACD_WEIGHT = 5
PER_MAX = 20
PER_WEIGHT = 5
ADX_PERIOD = 14
ADX_THRESHOLD = 25
ADX_WEIGHT = 5
VWAP_WEIGHT = 5

APP_DIR = Path(__file__).resolve().parent
RESULTS_DIR = APP_DIR / "resultados"

# Conserva la notacion original MERCADO:TICKER para poder reconstruir
# las listas de salida exactamente en el formato de TradingView.
ORIGINAL_TICKER_MAP = {}
YAHOO_EXCHANGE_BY_TICKER: dict[str, str] = {}
A_PUNTO_FILE = "Mi_Screener.txt"
A_PUNTO_MIN_SCORE = 70
FAILED_TICKERS_FILE = "No_Analizados.txt"


def load_env_file(path: Path) -> None:
    """Carga valores locales sin sobrescribir las variables del entorno."""
    if not path.exists():
        return

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file(APP_DIR / ".env")


def resource_path(filename: str) -> Path:
    """Localiza un recurso tanto desde el código fuente como desde el ejecutable."""
    bundle_dir = APP_DIR
    if getattr(sys, "frozen", False):
        bundle_dir = getattr(sys, "_MEIPASS", APP_DIR)
    return Path(bundle_dir) / filename


UI_FILE = resource_path("F_Trader_4.ui")

DELAY_BETWEEN_REQUESTS = 1
TXT_FILE = "Mi_Lista.txt"
MIN_SCORE_TO_DISPLAY = 60
MIN_MAX_WEEKS = 52
DEFAULT_RESULT_HEADERS = [
    "Ticker",
    "Precio",
    "Signal",
    "Score",
    "Trend",
    "CFI Diario",
    "CFI Semanal",
    "Flow",
    "Smart Money",
    "RSI",
    "RSI Vol.",
    "Momentum",
    "MACD",
    "PER",
    "ADX",
    "VWMA",
    "Riesgo %",
    "Beta",
    "Dif. %",
    "Entrada Institucional",
    "VWAP",
    "Vol Relativo",
    "Fecha",
]
EMAIL_RESULTS_TO = "titogilito64@gmail.com"
EMAIL_MIN_SCORE = MIN_SCORE_TO_DISPLAY
SMTP_HOST = os.getenv("PYTRADER_SMTP_HOST", "")
SMTP_PORT = int(os.getenv("PYTRADER_SMTP_PORT", "587"))
SMTP_USER = os.getenv("PYTRADER_SMTP_USER", "")
SMTP_PASSWORD = os.getenv("PYTRADER_SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("PYTRADER_SMTP_FROM", "") or SMTP_USER
SMTP_USE_TLS = os.getenv("PYTRADER_SMTP_TLS", "1") != "0"
EUROPE_MARKET_START = dt_time(9, 30)
EUROPE_MARKET_END = dt_time(17, 0)
US_MARKET_START = dt_time(15, 30)
US_MARKET_END = dt_time(22, 0)
LOOP_ACTIVE_START = dt_time(8, 0)
LOOP_ACTIVE_END = dt_time(22, 0)

DEFAULT_APP_OPTIONS = {
    "period": PERIOD,
    "interval": INTERVAL,
    "delay_between_requests": DELAY_BETWEEN_REQUESTS,
    "results_directory": str(RESULTS_DIR),
    "min_score_to_display": MIN_SCORE_TO_DISPLAY,
    "min_max_weeks": MIN_MAX_WEEKS,
    "email_results_to": EMAIL_RESULTS_TO,
    "indicator_rsi_period": RSI_PERIOD,
    "indicator_rsi_overbought": RSI_OVERBOUGHT,
    "indicator_rsi_oversold": RSI_OVERSOLD,
    "indicator_rsi_weight": RSI_WEIGHT,
    "indicator_macd_fast": MACD_FAST,
    "indicator_macd_slow": MACD_SLOW,
    "indicator_macd_signal": MACD_SIGNAL,
    "indicator_macd_weight": MACD_WEIGHT,
    "indicator_per_max": PER_MAX,
    "indicator_per_weight": PER_WEIGHT,
    "indicator_adx_period": ADX_PERIOD,
    "indicator_adx_threshold": ADX_THRESHOLD,
    "indicator_adx_weight": ADX_WEIGHT,
    "indicator_vwap_weight": VWAP_WEIGHT,
    "europe_market_start": EUROPE_MARKET_START,
    "europe_market_end": EUROPE_MARKET_END,
    "us_market_start": US_MARKET_START,
    "us_market_end": US_MARKET_END,
}

CONFIG_KEYS = {
    "PERIOD",
    "INTERVAL",
    "DELAY_BETWEEN_REQUESTS",
    "MIN_SCORE_TO_DISPLAY",
    "MIN_MAX_WEEKS",
    "EMAIL_RESULTS_TO",
    "RSI_PERIOD",
    "RSI_OVERBOUGHT",
    "RSI_OVERSOLD",
    "RSI_WEIGHT",
    "MACD_FAST",
    "MACD_SLOW",
    "MACD_SIGNAL",
    "MACD_WEIGHT",
    "PER_MAX",
    "PER_WEIGHT",
    "ADX_PERIOD",
    "ADX_THRESHOLD",
    "ADX_WEIGHT",
    "VWAP_WEIGHT",
    "EUROPE_MARKET_START",
    "EUROPE_MARKET_END",
    "US_MARKET_START",
    "US_MARKET_END",
}


def apply_runtime_config(values):
    """Aplica únicamente las claves de configuración admitidas."""
    for key, value in values.items():
        if key in CONFIG_KEYS:
            globals()[key] = value


# =========================================================
# FUNCIONES AUXILIARES
# =========================================================


def download_data_safe(ticker, period="1y", interval="1d", max_retries=3):
    """Download the requested listing without guessing a different exchange."""
    ticker = normalize_ticker(ticker)
    if not ticker:
        return None, "Ticker no valido."

    def try_download(sym) -> tuple[pd.DataFrame | None, str | None]:
        for attempt in range(max_retries):
            try:
                # Silenciar la salida de yfinance
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    stock_data = yf.download(
                        sym,
                        period=period,
                        interval=interval,
                        auto_adjust=True,
                        progress=False,
                        group_by="column",
                    )

                if stock_data is None or stock_data.empty:
                    return None, None
                if isinstance(stock_data.columns, pd.MultiIndex):
                    stock_data.columns = stock_data.columns.get_level_values(0)

                stock_data = stock_data.dropna()
                if stock_data.empty:
                    return None, None

                return stock_data, None

            # yfinance añade excepciones propias según el proveedor (p. ej. rate
            # limit o símbolo no disponible). Si no se capturan, se interrumpe
            # el análisis antes de poder probar las demás variantes del ticker.
            except Exception as exc:  # pylint: disable=broad-exception-caught
                if attempt < max_retries - 1:
                    time.sleep(2)
                else:
                    return None, f"Error después de {max_retries} intentos: {exc}"
        return None, None

    data, err = try_download(ticker)
    if data is not None:
        return data, None

    if err:
        return None, err
    return None, f"Sin datos disponibles para {ticker}."


def period_for_week_count(week_count, configured_period):
    needed = (
        "1y"
        if week_count <= 52
        else (
            "2y"
            if week_count <= 104
            else "5y" if week_count <= 260 else "10y" if week_count <= 520 else "max"
        )
    )
    rank = {
        "1mo": 0,
        "3mo": 0,
        "6mo": 0,
        "ytd": 0,
        "1y": 1,
        "2y": 2,
        "5y": 3,
        "10y": 4,
        "max": 5,
    }
    configured = str(configured_period).strip().lower()
    return configured if rank.get(configured, 1) >= rank[needed] else needed


def load_tickers(filename):
    """Lee una lista de símbolos y conserva su notación para TradingView."""
    try:
        with open(filename, "r", encoding="utf-8") as file:
            content = file.read()
    except FileNotFoundError:
        return []

    tickers = []

    for item in content.replace(";", ",").replace("\n", ",").split(","):
        original = item.strip().upper()
        if not original or original.startswith("###"):
            continue

        normalized = normalize_ticker(original)
        if not normalized:
            continue

        # Guardamos la primera notacion original encontrada.
        # Ej.: NYSE:HPE -> HPE, pero para A_Punto.txt conservamos NYSE:HPE.
        ORIGINAL_TICKER_MAP.setdefault(normalized, original)
        tickers.append(normalized)

    return [ticker for ticker in tickers if ticker]


TV_SUFFIX_EXCHANGE_MAP = {
    ".MC": "BME",
    ".PA": "EURONEXT",
    ".L": "LSE",
    ".DE": "XETR",
    ".F": "FWB",
    ".MI": "MIL",
    ".AS": "EURONEXT",
    ".HE": "EURONEXT",
    ".ST": "OMXSTO",
    ".SW": "SIX",
    ".OL": "OSE",
    ".CO": "OMXCOP",
    ".BR": "EURONEXT",
    ".LS": "EURONEXT",
    ".VI": "VIE",
}


TV_YAHOO_EXCHANGE_MAP = {
    "NMS": "NASDAQ",
    "NGM": "NASDAQ",
    "NCM": "NASDAQ",
    "NYQ": "NYSE",
    "ASE": "AMEX",
    "PCX": "AMEX",
    "PNK": "OTC",
}


def build_tradingview_symbol(ticker):
    """
    Convierte un ticker (posiblemente con sufijo estilo Yahoo Finance, p.ej. 'SAN.MC')
    en un simbolo compatible con TradingView del tipo 'MERCADO:TICKER'.
    Si el ticker ya incluye el mercado (contiene ':'), se devuelve tal cual.
    """
    ticker = ticker.strip().upper()
    if not ticker:
        return ""

    if ":" in ticker:
        return ticker

    for suffix, exchange in TV_SUFFIX_EXCHANGE_MAP.items():
        if ticker.endswith(suffix):
            symbol = ticker[: -len(suffix)]
            return f"{exchange}:{symbol}"

    # Un ticker estadounidense sin mercado no permite deducir NASDAQ o NYSE.
    # TradingView acepta símbolos sin prefijo, y así evitamos inventar una bolsa.
    return ticker


def tradingview_symbol_for_result(ticker):
    """Construye el símbolo TV usando la notación de entrada si sigue disponible."""
    normalized = str(ticker).strip().upper()
    original = ORIGINAL_TICKER_MAP.get(normalized)
    symbol = build_tradingview_symbol(original or normalized)
    if ":" not in symbol and symbol:
        exchange = TV_YAHOO_EXCHANGE_MAP.get(YAHOO_EXCHANGE_BY_TICKER.get(normalized, ""))
        if exchange:
            return f"{exchange}:{symbol}"
    return symbol


def normalize_ticker(ticker):
    """Convierte la notación de entrada al símbolo que utiliza Yahoo Finance."""
    ticker = ticker.upper().strip()
    if not ticker:
        return ""

    exchange_suffix_map = {
        "BME": ".MC",
        "BM": ".MC",
        "MC": ".MC",
        "EPA": ".PA",
        "PAR": ".PA",
        "LON": ".L",
        "LSE": ".L",
        "XETR": ".DE",
        "ETR": ".DE",
        "FRA": ".F",
        "MIL": ".MI",
        "BIT": ".MI",
        "AMS": ".AS",
        "HEL": ".HE",
        "STO": ".ST",
        "SWX": ".SW",
        "SIX": ".SW",
        "OSL": ".OL",
        "CPH": ".CO",
        "BRU": ".BR",
        "LIS": ".LS",
        "VIE": ".VI",
    }
    exchange_without_suffix = {"NASDAQ", "NYSE", "AMEX", "ARCA", "CBOE"}

    if ":" in ticker:
        exchange, symbol = ticker.split(":", 1)
        symbol = symbol.strip().replace(" ", "").replace("/", "-")
        if not symbol:
            return ""
        if exchange in exchange_suffix_map and "." not in symbol:
            return f"{symbol}{exchange_suffix_map[exchange]}"
        if exchange in exchange_without_suffix:
            return symbol
        return symbol

    return ticker.replace(" ", "").replace("/", "-")


def get_company_info(ticker):
    try:
        normalized = normalize_ticker(ticker)
        ticker_obj = yf.Ticker(normalized)
        info = getattr(ticker_obj, "info", None) or {}
        exchange = info.get("exchange")
        if isinstance(exchange, str):
            YAHOO_EXCHANGE_BY_TICKER[normalized] = exchange
        return info
    except Exception:
        return {}


def get_trailing_eps(ticker):
    """Devuelve el beneficio por acción cuando es comparable con la cotización."""
    return trailing_eps_from_info(get_company_info(ticker))


def trailing_eps_from_info(info):
    try:
        if (
            info.get("currency")
            and info.get("financialCurrency")
            and info["currency"] != info["financialCurrency"]
        ):
            return None
        value = info.get("trailingEps")
        if value is not None and np.isfinite(float(value)) and float(value) != 0:
            return float(value)
    except Exception:  # A missing provider response must not create a fundamental.
        return None
    return None


def get_pe_ratio(ticker, price=None):
    if price is not None:
        eps = get_trailing_eps(ticker)
        return (
            float(price) / eps
            if eps is not None and np.isfinite(float(price))
            else None
        )
    try:
        info = yf.Ticker(normalize_ticker(ticker)).info or {}
        value = info.get("trailingPE")
        if value is not None and np.isfinite(float(value)) and float(value) != 0:
            return float(value)
    except Exception:
        return None
    return None


def rate_fundamentals(metrics):
    score = 0
    evaluated = 0
    factors = (
        (
            "trailingPE",
            lambda value: -1 if value <= 0 or value > 40 else 1 if value <= 25 else 0,
        ),
        (
            "returnOnEquity",
            lambda value: 1 if value >= 0.15 else 0 if value >= 0.05 else -1,
        ),
        (
            "profitMargins",
            lambda value: 1 if value >= 0.15 else 0 if value >= 0.05 else -1,
        ),
        (
            "debtToEquity",
            lambda value: -1 if value < 0 or value > 200 else 1 if value <= 100 else 0,
        ),
        (
            "revenueGrowth",
            lambda value: 1 if value >= 0.08 else 0 if value >= 0 else -1,
        ),
    )
    for key, evaluate in factors:
        raw_value = metrics.get(key)
        if raw_value is None:
            continue
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if not np.isfinite(value):
            continue
        score += evaluate(value)
        evaluated += 1

    # Without a valid trailing P/E, the valuation misses one of its core
    # inputs. Avoid showing a green/amber rating based only on other metrics.
    try:
        pe = float(metrics.get("trailingPE"))
    except (TypeError, ValueError):
        pe = np.nan
    if evaluated < 3 or not np.isfinite(pe):
        return (
            "Sin datos",
            "#94a3b8",
            "Falta el PER o hay menos de tres fundamentales válidos.",
        )

    average = score / evaluated
    if average >= 0.4:
        label, color = "Muy buena", "#16a34a"
    elif average > -0.4:
        label, color = "Mixta", "#f59e0b"
    else:
        label, color = "Débil", "#dc2626"
    explanation = (
        f"{label}: {score:+d} puntos de {evaluated} indicadores "
        "(PER, ROE, margen neto, deuda/patrimonio y crecimiento de ingresos). "
        "Evaluación orientativa, no es una recomendación de inversión."
    )
    return label, color, explanation


def wilder_average(values, period):
    result = pd.Series(np.nan, index=values.index, dtype=float)
    valid = values.dropna()
    if len(valid) < period:
        return result
    seeded = valid.iloc[period - 1 :].copy()
    seeded.iloc[0] = valid.iloc[:period].mean()
    result.loc[seeded.index] = seeded.ewm(alpha=1 / period, adjust=False).mean()
    return result


def calculate_indicators(
    dataframe, pe_ratio=None, params=None, eps_ttm=None, benchmark=None
):
    """
    Calcula indicadores Smart Money, CFI, Flow, Tendencia, RSI, MACD, PER y señales.
    """
    data = dataframe.sort_index().copy()
    indicator_params = {
        "rsi_period": 14,
        "rsi_overbought": 70,
        "rsi_oversold": 30,
        "score_weight_rsi": 5,
        "macd_fast": 12,
        "macd_slow": 26,
        "macd_signal": 9,
        "score_weight_macd": 5,
        "per_max": 20,
        "score_weight_per": 5,
        "adx_period": 14,
        "adx_threshold": 25,
        "score_weight_adx": 5,
        "score_weight_vwap": 5,
        "momentum_period": 52,
        "momentum_min": 1.0,
        "momentum_max": 30.0,
        "rsi_max_buy": 65.0,
        "divergence_window": 10,
        "volume_rsi_period": 14,
        "vwma_period": 30,
        "beta_period": 61,
    }
    if params:
        indicator_params.update(params)

    rsi_period = int(indicator_params.get("rsi_period", 14))
    rsi_overbought = float(indicator_params.get("rsi_overbought", 70))
    rsi_oversold = float(indicator_params.get("rsi_oversold", 30))
    score_weight_rsi = float(indicator_params.get("score_weight_rsi", 5))
    macd_fast = int(indicator_params.get("macd_fast", 12))
    macd_slow = int(indicator_params.get("macd_slow", 26))
    macd_signal = int(indicator_params.get("macd_signal", 9))
    score_weight_macd = float(indicator_params.get("score_weight_macd", 5))
    per_max = float(indicator_params.get("per_max", 20))
    score_weight_per = float(indicator_params.get("score_weight_per", 5))
    adx_period = int(indicator_params.get("adx_period", 14))
    adx_threshold = float(indicator_params.get("adx_threshold", 25))
    score_weight_adx = float(indicator_params.get("score_weight_adx", 5))
    score_weight_vwap = float(indicator_params.get("score_weight_vwap", 5))

    cfi_raw = data["Volume"] * (data["Close"] - data["Open"])
    data["cfi"] = cfi_raw.ewm(span=20, adjust=False).mean()
    data["cfi_ma"] = data["cfi"].ewm(span=20, adjust=False).mean()
    data["cfi_up"] = data["cfi"] > data["cfi_ma"]

    weekly = data.resample("W").agg(
        {
            "Open": "first",
            "High": "max",
            "Low": "min",
            "Close": "last",
            "Volume": "sum",
        }
    )

    weekly_cfi_raw = weekly["Volume"] * (weekly["Close"] - weekly["Open"])
    weekly["cfi_w"] = weekly_cfi_raw.ewm(span=20, adjust=False).mean()
    weekly["cfi_w_ma"] = weekly["cfi_w"].ewm(span=20, adjust=False).mean()
    weekly["cfi_w_up"] = weekly["cfi_w"] > weekly["cfi_w_ma"]
    # Only propagate completed weeks; never use a future weekly close.
    data["cfi_w_up"] = (
        weekly["cfi_w_up"].reindex(data.index, method="ffill").fillna(False)
    )

    data["vol_ma"] = data["Volume"].rolling(50).mean()
    data["vol_strong"] = data["Volume"] > data["vol_ma"]

    spread = np.maximum(data["High"] - data["Low"], 0.0001)
    data["close_pos"] = (data["Close"] - data["Low"]) / spread
    data["strength"] = 2 * data["close_pos"] - 1
    data["flow"] = np.where(data["vol_strong"], data["strength"] * data["Volume"], 0)
    data["flow_smooth"] = data["flow"].ewm(span=5, adjust=False).mean()

    delta = data["Close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = wilder_average(gain, rsi_period)
    avg_loss = wilder_average(loss, rsi_period)
    rs = avg_gain / avg_loss.replace(0, np.nan)
    data["rsi"] = 100 - (100 / (1 + rs))
    data.loc[(avg_loss == 0) & (avg_gain > 0), "rsi"] = 100
    data["rsi"] = data["rsi"].fillna(50)
    data["rsi_bullish"] = (data["rsi"] > 50) & (data["rsi"] > data["rsi"].shift(1))
    data["rsi_oversold"] = data["rsi"] <= rsi_oversold
    data["rsi_overbought"] = data["rsi"] >= rsi_overbought
    data["rsi_up"] = (
        avg_gain.notna()
        & avg_gain.shift(1).notna()
        & (data["rsi"] > data["rsi"].shift(1))
    )
    data["momentum"] = data["Close"].diff(int(indicator_params["momentum_period"]))
    data["momentum_ok"] = (
        data["momentum"] > float(indicator_params["momentum_min"])
    ) & (data["momentum"] < float(indicator_params["momentum_max"]))

    volume_delta = data["Volume"].diff()
    volume_gain = wilder_average(
        volume_delta.clip(lower=0), int(indicator_params["volume_rsi_period"])
    )
    volume_loss = wilder_average(
        -volume_delta.clip(upper=0), int(indicator_params["volume_rsi_period"])
    )
    data["rsi_volume"] = 100 - 100 / (1 + volume_gain / volume_loss.replace(0, np.nan))
    data.loc[(volume_loss == 0) & (volume_gain > 0), "rsi_volume"] = 100
    data.loc[(volume_loss == 0) & (volume_gain == 0), "rsi_volume"] = 50
    data["rsi_volume_up"] = data["rsi_volume"] > data["rsi_volume"].shift(1)
    vwma_period = int(indicator_params["vwma_period"])
    data["vwma"] = (data["Close"] * data["Volume"]).rolling(vwma_period).sum() / data[
        "Volume"
    ].rolling(vwma_period).sum().replace(0, np.nan)
    data["risk"] = (
        (data["Close"] - data["vwma"]).abs() / data["Close"].replace(0, np.nan) * 100
    )
    data["change_pct"] = data["Close"].pct_change(fill_method=None) * 100
    data["beta"] = np.nan
    if benchmark is not None and not benchmark.empty:
        benchmark_returns = benchmark.sort_index()["Close"].pct_change(fill_method=None)
        benchmark_returns = benchmark_returns.reindex(data.index, method="ffill")
        returns = data["Close"].pct_change(fill_method=None)
        beta_period = int(indicator_params["beta_period"])
        bench_std = benchmark_returns.rolling(beta_period).std(ddof=0)
        data["beta"] = (
            returns.rolling(beta_period).corr(benchmark_returns)
            * returns.rolling(beta_period).std(ddof=0)
            / bench_std.replace(0, np.nan)
        )

    ema_fast = data["Close"].ewm(span=macd_fast, adjust=False).mean()
    ema_slow = data["Close"].ewm(span=macd_slow, adjust=False).mean()
    data["macd"] = ema_fast - ema_slow
    data["macd_signal"] = data["macd"].ewm(span=macd_signal, adjust=False).mean()
    data["macd_bullish"] = (data["macd"] > data["macd_signal"]) & (
        data["macd"] > data["macd"].shift(1)
    )

    typical_price = (data["High"] + data["Low"] + data["Close"]) / 3
    data["vwap"] = (typical_price * data["Volume"]).cumsum() / data[
        "Volume"
    ].cumsum().replace(0, np.nan)
    data["vwap_bullish"] = data["Close"] > data["vwap"]

    true_range = pd.concat(
        [
            data["High"] - data["Low"],
            (data["High"] - data["Close"].shift(1)).abs(),
            (data["Low"] - data["Close"].shift(1)).abs(),
        ],
        axis=1,
    ).max(axis=1)
    true_range.iloc[0] = np.nan
    up_move = data["High"] - data["High"].shift(1)
    down_move = data["Low"].shift(1) - data["Low"]
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    plus_dm.iloc[0] = minus_dm.iloc[0] = np.nan
    atr = wilder_average(true_range, adx_period)
    plus_di = 100 * wilder_average(plus_dm, adx_period) / atr.replace(0, np.nan)
    minus_di = 100 * wilder_average(minus_dm, adx_period) / atr.replace(0, np.nan)
    di_sum = plus_di + minus_di
    dx = 100 * (plus_di - minus_di).abs() / di_sum.replace(0, np.nan)
    dx = dx.mask((di_sum == 0) | (atr == 0), 0.0)
    data["adx"] = wilder_average(
        dx, int(indicator_params.get("adx_smoothing", adx_period))
    )
    data["adx_strong"] = data["adx"] >= adx_threshold

    eps = float(eps_ttm) if eps_ttm is not None else np.nan
    per_available = True
    if np.isfinite(eps) and eps != 0:
        data["per"] = data["Close"] / eps
        data["per_support"] = (data["per"] > 0) & (data["per"] < per_max)
    elif pe_ratio is not None and np.isfinite(float(pe_ratio)):
        data["per"] = float(pe_ratio)
        data["per_support"] = (float(pe_ratio) > 0) & (float(pe_ratio) < per_max)
    else:
        per_available = False
        data["per"] = np.nan
        data["per_support"] = False

    data["accumulation"] = (
        data["vol_strong"] & (data["close_pos"] > 0.6) & (data["Close"] >= data["Open"])
    )
    data["distribution"] = (
        data["vol_strong"] & (data["close_pos"] < 0.4) & (data["Close"] <= data["Open"])
    )

    data["ema21"] = data["Close"].ewm(span=21, adjust=False).mean()
    data["sma50"] = data["Close"].rolling(50).mean()
    data["sma200"] = data["Close"].rolling(200).mean()
    data["trend_up"] = (
        (data["Close"] > data["ema21"])
        & (data["ema21"] > data["sma50"])
        & (data["sma50"] > data["sma200"])
    )

    # A pivot at t-5 becomes known only after five bars on its right.
    pivot_low = (data["Low"].shift(5) <= data["Low"].shift(6).rolling(5).min()) & (
        data["Low"].shift(5) < data["Low"].rolling(5).min()
    )
    pivot_high = (data["High"].shift(5) >= data["High"].shift(6).rolling(5).max()) & (
        data["High"].shift(5) > data["High"].rolling(5).max()
    )
    previous_low = data["Low"].shift(5).where(pivot_low).ffill().shift(1)
    previous_low_flow = data["flow_smooth"].shift(5).where(pivot_low).ffill().shift(1)
    previous_high = data["High"].shift(5).where(pivot_high).ffill().shift(1)
    previous_high_flow = data["flow_smooth"].shift(5).where(pivot_high).ffill().shift(1)
    data["bull_div"] = (
        pivot_low
        & (data["Low"].shift(5) < previous_low)
        & (data["flow_smooth"].shift(5) > previous_low_flow)
    )
    data["bear_div"] = (
        pivot_high
        & (data["High"].shift(5) > previous_high)
        & (data["flow_smooth"].shift(5) < previous_high_flow)
    )

    positions = pd.Series(np.arange(len(data)), index=data.index)
    div_window = int(indicator_params["divergence_window"])
    data["bull_recent"] = (
        positions - positions.where(data["bull_div"]).ffill()
    ) <= div_window
    data["bear_recent"] = (
        positions - positions.where(data["bear_div"]).ffill()
    ) <= div_window
    buy_filter = (
        data["momentum_ok"]
        & data["rsi_up"]
        & (data["rsi"] < float(indicator_params["rsi_max_buy"]))
    )
    data["buy_pro"] = (
        data["trend_up"]
        & data["cfi_up"]
        & ((data["flow_smooth"] > 0) | data["accumulation"])
        & buy_filter
    )
    data["buy_early"] = data["bull_recent"] & (data["flow_smooth"] > 0) & buy_filter
    data["sell"] = (
        data["distribution"] | data["bear_recent"] | (data["flow_smooth"] < 0)
    )
    data["institutional_entry"] = (
        data["trend_up"]
        & data["cfi_up"]
        & data["cfi_w_up"]
        & data["vol_strong"]
        & data["accumulation"]
    )

    bool_cols = [
        "cfi_up",
        "cfi_w_up",
        "vol_strong",
        "accumulation",
        "distribution",
        "trend_up",
        "bull_div",
        "bear_div",
        "buy_pro",
        "buy_early",
        "sell",
        "rsi_bullish",
        "rsi_oversold",
        "rsi_overbought",
        "macd_bullish",
        "per_support",
        "vwap_bullish",
        "adx_strong",
    ]
    data[bool_cols] = data[bool_cols].fillna(False)

    # --- Pesos "estructurales" (tendencia y dinero inteligente) ---
    weight_trend = 25.0
    weight_cfi_daily = 25.0
    weight_cfi_weekly = 20.0
    weight_accumulation = 15.0
    weight_flow = 15.0

    # El PER solo cuenta si hay dato real disponible para ese ticker.
    # Si no hay PE ratio, se excluye del denominador para no penalizar
    # injustamente a empresas sin ese dato (ETFs, algunos mercados, etc.)
    total_weight = (
        weight_trend
        + weight_cfi_daily
        + weight_cfi_weekly
        + weight_accumulation
        + weight_flow
        + score_weight_rsi
        + score_weight_macd
        + score_weight_adx
        + score_weight_vwap
        + (score_weight_per if per_available else 0.0)
    )
    if total_weight <= 0:
        total_weight = 1.0

    raw_score = (
        (data["trend_up"].astype(int) * weight_trend)
        + (data["cfi_up"].astype(int) * weight_cfi_daily)
        + (data["cfi_w_up"].astype(int) * weight_cfi_weekly)
        + (data["accumulation"].astype(int) * weight_accumulation)
        + ((data["flow_smooth"] > 0).astype(int) * weight_flow)
        + (data["rsi_bullish"].astype(int) * score_weight_rsi)
        + (data["macd_bullish"].astype(int) * score_weight_macd)
        + (data["adx_strong"].astype(int) * score_weight_adx)
        + (data["vwap_bullish"].astype(int) * score_weight_vwap)
    )
    if per_available:
        raw_score = raw_score + (data["per_support"].astype(int) * score_weight_per)

    # Score = % real de los criterios (disponibles) que se cumplen.
    # 100 significa que se cumplen TODOS los parámetros configurados;
    # ya no se satura al cumplir solo 3-4 condiciones "pesadas".
    data["score"] = np.clip((raw_score / total_weight) * 100.0, 0, 100)

    conditions = [
        data["buy_pro"],
        data["buy_early"],
        data["sell"],
    ]
    choices = ["COMPRA FUERTE", "COMPRA TEMPRANA", "VENTA"]
    data["signal"] = np.select(conditions, choices, default="ESPERA")

    return data


def build_high_score_email_body(results):
    lines = [
        "Resultados del analisis Smart Money con Score superior a "
        f"{EMAIL_MIN_SCORE}:",
        "",
    ]

    for row in results:
        lines.append(
            " | ".join(
                [
                    f"Ticker: {row.get('Ticker', '')}",
                    f"Score: {row.get('Score', '')}",
                    f"Precio: {row.get('Precio', '')}",
                    f"Signal: {row.get('Signal', '')}",
                    f"Trend: {row.get('Trend', '')}",
                    f"CFI Diario: {row.get('CFI Diario', '')}",
                    f"CFI Semanal: {row.get('CFI Semanal', '')}",
                    f"Flow: {row.get('Flow', '')}",
                    f"Smart Money: {row.get('Smart Money', '')}",
                ]
            )
        )

    return "\n".join(lines)


def send_high_score_email(results):
    if not results:
        return (
            False,
            f"No hay resultados con Score superior a {EMAIL_MIN_SCORE} para enviar.",
        )

    missing = []
    if not SMTP_HOST:
        missing.append("PYTRADER_SMTP_HOST")
    if not SMTP_USER:
        missing.append("PYTRADER_SMTP_USER")
    if not SMTP_PASSWORD:
        missing.append("PYTRADER_SMTP_PASSWORD")

    if missing:
        return (
            False,
            "Correo no enviado: faltan variables SMTP "
            + ", ".join(missing)
            + ". Crea un archivo .env desde .env.example o define esas variables en el sistema.",
        )

    message = EmailMessage()
    message["From"] = SMTP_FROM
    message["To"] = EMAIL_RESULTS_TO
    message["Subject"] = (
        f"PyTrader: {len(results)} resultados con Score > {EMAIL_MIN_SCORE}"
    )
    message.set_content(build_high_score_email_body(results))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20) as smtp:
        if SMTP_USE_TLS:
            smtp.starttls()
        smtp.login(SMTP_USER, SMTP_PASSWORD)
        smtp.send_message(message)

    return True, f"Correo enviado a {EMAIL_RESULTS_TO} con {len(results)} resultados."


def time_to_text(value):
    return value.strftime("%H:%M")


def text_to_time(value, fallback):
    try:
        return datetime.strptime(str(value), "%H:%M").time()
    except (TypeError, ValueError):
        return fallback


def qt_time_from_python(value):
    return QTime(value.hour, value.minute, value.second)


def python_time_from_qt(value):
    return dt_time(value.hour(), value.minute(), value.second())


class OptionsDialog(QDialog):
    """Editor de los parámetros del análisis."""

    option_changed = pyqtSignal(object, arguments=["options"])

    def __init__(self, options, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Opciones")
        self.setModal(True)
        if parent is not None:
            self.setStyleSheet(parent.styleSheet())

        self.period = QComboBox()
        self.period.addItems(
            ["1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max"]
        )
        self.period.setEditable(True)

        self.interval = QComboBox()
        self.interval.addItems(["1d", "5d", "1wk", "1mo"])
        self.interval.setEditable(True)

        self.delay = QDoubleSpinBox()
        self.delay.setRange(0, 60)
        self.delay.setDecimals(1)
        self.delay.setSuffix(" s")

        self.results_directory = QLineEdit()
        self.results_directory_button = QPushButton("Examinar…")
        results_directory_row = QHBoxLayout()
        results_directory_row.addWidget(self.results_directory)
        results_directory_row.addWidget(self.results_directory_button)
        results_directory_widget = QWidget()
        results_directory_widget.setLayout(results_directory_row)
        self.results_directory_button.clicked.connect(self.choose_results_directory)

        self.min_score_table = QSpinBox()
        self.min_score_table.setRange(0, 100)
        self.min_max_weeks = QSpinBox()
        self.min_max_weeks.setRange(1, 260)

        self.rsi_period = QSpinBox()
        self.rsi_period.setRange(2, 100)
        self.rsi_overbought = QSpinBox()
        self.rsi_overbought.setRange(50, 90)
        self.rsi_oversold = QSpinBox()
        self.rsi_oversold.setRange(10, 50)
        self.rsi_weight = QSpinBox()
        self.rsi_weight.setRange(0, 30)

        self.macd_fast = QSpinBox()
        self.macd_fast.setRange(2, 100)
        self.macd_slow = QSpinBox()
        self.macd_slow.setRange(2, 100)
        self.macd_signal = QSpinBox()
        self.macd_signal.setRange(1, 50)
        self.macd_weight = QSpinBox()
        self.macd_weight.setRange(0, 30)

        self.per_max = QDoubleSpinBox()
        self.per_max.setRange(0.1, 1000)
        self.per_max.setDecimals(2)
        self.per_weight = QSpinBox()
        self.per_weight.setRange(0, 30)

        self.adx_period = QSpinBox()
        self.adx_period.setRange(2, 100)
        self.adx_threshold = QSpinBox()
        self.adx_threshold.setRange(0, 100)
        self.adx_weight = QSpinBox()
        self.adx_weight.setRange(0, 30)

        self.vwap_weight = QSpinBox()
        self.vwap_weight.setRange(0, 30)

        self.email_to = QLineEdit()

        form = QFormLayout()
        form.addRow("Periodo de datos", self.period)
        form.addRow("Intervalo de datos", self.interval)
        form.addRow("Espera entre tickers", self.delay)
        form.addRow("Carpeta de resultados", results_directory_widget)
        form.addRow("Score mínimo (tabla y email)", self.min_score_table)
        form.addRow("Semanas para máximos/mínimos", self.min_max_weeks)
        form.addRow("RSI periodo", self.rsi_period)
        form.addRow("RSI sobrecomprado", self.rsi_overbought)
        form.addRow("RSI sobrevendido", self.rsi_oversold)
        form.addRow("Peso RSI en score", self.rsi_weight)
        form.addRow("MACD rápido", self.macd_fast)
        form.addRow("MACD lento", self.macd_slow)
        form.addRow("MACD señal", self.macd_signal)
        form.addRow("Peso MACD en score", self.macd_weight)
        form.addRow("PER máximo", self.per_max)
        form.addRow("Peso PER en score", self.per_weight)
        form.addRow("ADX periodo", self.adx_period)
        form.addRow("ADX umbral", self.adx_threshold)
        form.addRow("Peso ADX en score", self.adx_weight)
        form.addRow("Peso VWAP en score", self.vwap_weight)
        form.addRow("Email resultados", self.email_to)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        restore_button = self.buttons.button(
            QDialogButtonBox.StandardButton.RestoreDefaults
        )
        if restore_button is not None:
            restore_button.clicked.connect(self.restore_defaults)

        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(self.buttons)
        self.setLayout(layout)
        self.set_options(options)
        self._connect_immediate_updates()

    def _connect_immediate_updates(self):
        for widget in (self.period, self.interval):
            widget.currentTextChanged.connect(self._emit_options_changed)
        self.delay.valueChanged.connect(self._emit_options_changed)
        self.results_directory.textChanged.connect(self._emit_options_changed)
        self.min_score_table.valueChanged.connect(self._emit_options_changed)
        self.min_max_weeks.valueChanged.connect(self._emit_options_changed)
        self.rsi_period.valueChanged.connect(self._emit_options_changed)
        self.rsi_overbought.valueChanged.connect(self._emit_options_changed)
        self.rsi_oversold.valueChanged.connect(self._emit_options_changed)
        self.rsi_weight.valueChanged.connect(self._emit_options_changed)
        self.macd_fast.valueChanged.connect(self._emit_options_changed)
        self.macd_slow.valueChanged.connect(self._emit_options_changed)
        self.macd_signal.valueChanged.connect(self._emit_options_changed)
        self.macd_weight.valueChanged.connect(self._emit_options_changed)
        self.per_max.valueChanged.connect(self._emit_options_changed)
        self.per_weight.valueChanged.connect(self._emit_options_changed)
        self.adx_period.valueChanged.connect(self._emit_options_changed)
        self.adx_threshold.valueChanged.connect(self._emit_options_changed)
        self.adx_weight.valueChanged.connect(self._emit_options_changed)
        self.vwap_weight.valueChanged.connect(self._emit_options_changed)
        self.email_to.textChanged.connect(self._emit_options_changed)

    def _emit_options_changed(self):
        self.option_changed.emit(self.options())

    def restore_defaults(self):
        self.set_options(DEFAULT_APP_OPTIONS)
        self._emit_options_changed()

    def set_options(self, options):
        self.period.setCurrentText(str(options["period"]))
        self.interval.setCurrentText(str(options["interval"]))
        self.delay.setValue(float(options["delay_between_requests"]))
        self.results_directory.setText(str(options["results_directory"]))
        self.min_score_table.setValue(int(options["min_score_to_display"]))
        self.min_max_weeks.setValue(int(options["min_max_weeks"]))
        self.rsi_period.setValue(int(options["indicator_rsi_period"]))
        self.rsi_overbought.setValue(int(options["indicator_rsi_overbought"]))
        self.rsi_oversold.setValue(int(options["indicator_rsi_oversold"]))
        self.rsi_weight.setValue(int(options["indicator_rsi_weight"]))
        self.macd_fast.setValue(int(options["indicator_macd_fast"]))
        self.macd_slow.setValue(int(options["indicator_macd_slow"]))
        self.macd_signal.setValue(int(options["indicator_macd_signal"]))
        self.macd_weight.setValue(int(options["indicator_macd_weight"]))
        self.per_max.setValue(float(options["indicator_per_max"]))
        self.per_weight.setValue(int(options["indicator_per_weight"]))
        self.adx_period.setValue(int(options["indicator_adx_period"]))
        self.adx_threshold.setValue(int(options["indicator_adx_threshold"]))
        self.adx_weight.setValue(int(options["indicator_adx_weight"]))
        self.vwap_weight.setValue(int(options["indicator_vwap_weight"]))
        self.email_to.setText(str(options["email_results_to"]))

    def options(self):
        return {
            "period": self.period.currentText().strip()
            or DEFAULT_APP_OPTIONS["period"],
            "interval": self.interval.currentText().strip()
            or DEFAULT_APP_OPTIONS["interval"],
            "delay_between_requests": self.delay.value(),
            "results_directory": self.results_directory.text().strip()
            or str(RESULTS_DIR),
            "min_score_to_display": self.min_score_table.value(),
            "min_max_weeks": self.min_max_weeks.value(),
            "indicator_rsi_period": self.rsi_period.value(),
            "indicator_rsi_overbought": self.rsi_overbought.value(),
            "indicator_rsi_oversold": self.rsi_oversold.value(),
            "indicator_rsi_weight": self.rsi_weight.value(),
            "indicator_macd_fast": self.macd_fast.value(),
            "indicator_macd_slow": self.macd_slow.value(),
            "indicator_macd_signal": self.macd_signal.value(),
            "indicator_macd_weight": self.macd_weight.value(),
            "indicator_per_max": self.per_max.value(),
            "indicator_per_weight": self.per_weight.value(),
            "indicator_adx_period": self.adx_period.value(),
            "indicator_adx_threshold": self.adx_threshold.value(),
            "indicator_adx_weight": self.adx_weight.value(),
            "indicator_vwap_weight": self.vwap_weight.value(),
            "email_results_to": self.email_to.text().strip(),
            "europe_market_start": DEFAULT_APP_OPTIONS["europe_market_start"],
            "europe_market_end": DEFAULT_APP_OPTIONS["europe_market_end"],
            "us_market_start": DEFAULT_APP_OPTIONS["us_market_start"],
            "us_market_end": DEFAULT_APP_OPTIONS["us_market_end"],
        }

    def choose_results_directory(self):
        selected = QFileDialog.getExistingDirectory(
            self, "Seleccionar carpeta de resultados", self.results_directory.text()
        )
        if selected:
            self.results_directory.setText(selected)


class ChartDialog(QDialog):
    """
    Ventana con el gráfico de cotización de un ticker.
    Usa un iframe directo al endpoint 'widgetembed' de TradingView en vez del
    script de embed oficial, porque el script de embed no funciona bien al
    cargarse desde file:// (que es como Qt sirve el HTML por defecto).
    """

    def __init__(self, ticker, tv_symbol, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Gráfico - {ticker}")
        self.resize(900, 620)
        if parent is not None:
            self.setStyleSheet(parent.styleSheet())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        if QWebEngineView is None:
            raise RuntimeError("Qt WebEngine no está disponible.")
        self.web_view = QWebEngineView(self)

        encoded_symbol = quote(tv_symbol, safe="")
        chart_url = (
            "https://s.tradingview.com/widgetembed/?symbol="
            f"{encoded_symbol}"
            "&interval=W&theme=light&style=1&locale=es&toolbarbg=F1F3F6"
            "&hideideas=1&range=24M&hidetoptoolbar=0&hidesidetoolbar=1"
            "&saveimage=0&studies=%5B%5D"
        )

        html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8">
<style>html, body {{ margin: 0; padding: 0; }}</style>
</head>
<body>
<iframe src="{chart_url}" width="100%" height="560" frameborder="0"
        allowtransparency="true" scrolling="no"></iframe>
</body>
</html>"""

        # Servir el HTML con una base URL https:// (no file://) para que el
        # iframe se cargue sin restricciones de contenido mixto/CORS.
        self.web_view.setHtml(html, QUrl("https://s.tradingview.com/"))
        layout.addWidget(self.web_view)


class AnalysisThread(QThread):
    """Descarga cotizaciones y emite los resultados de cada ticker."""

    progress = pyqtSignal(str, arguments=["message"])
    result_ready = pyqtSignal(object, arguments=["result"])
    company_profile_ready = pyqtSignal(str, object)
    finished = pyqtSignal(object, arguments=["results"])
    error = pyqtSignal(str, arguments=["message"])

    def __init__(self, tickers, analysis_mode="normal", include_company_profile=False):
        super().__init__()
        self.tickers = tickers
        self.analysis_mode = analysis_mode
        self.include_company_profile = include_company_profile
        self.failed_tickers = []
        self._stop_requested = False

    def request_stop(self):
        self._stop_requested = True

    def run(self):
        results = []
        benchmark = None
        data_period = period_for_week_count(MIN_MAX_WEEKS, PERIOD)
        if self.tickers and not self._stop_requested:
            benchmark, _ = download_data_safe(
                "^GSPC", period=data_period, interval=INTERVAL
            )
            if benchmark is None:
                self.progress.emit("Sin datos del S&P 500: Beta no disponible.")
        for ticker in self.tickers:
            if self._stop_requested:
                self.progress.emit("Análisis cancelado.")
                self.finished.emit(results)
                return

            self.progress.emit(f"Analizando {ticker}...")
            stock_data, error_msg = download_data_safe(
                ticker, period=data_period, interval=INTERVAL
            )

            if self._stop_requested:
                self.progress.emit("Análisis cancelado.")
                self.finished.emit(results)
                return

            if stock_data is None:
                self.failed_tickers.append(ticker)
                self.progress.emit(error_msg)
                continue

            try:
                if self.include_company_profile:
                    info = get_company_info(ticker)
                    eps_ttm = trailing_eps_from_info(info)
                else:
                    eps_ttm = get_trailing_eps(ticker)
                stock_data = calculate_indicators(
                    stock_data,
                    eps_ttm=eps_ttm,
                    benchmark=benchmark,
                    params={
                        "rsi_period": RSI_PERIOD,
                        "rsi_overbought": RSI_OVERBOUGHT,
                        "rsi_oversold": RSI_OVERSOLD,
                        "score_weight_rsi": RSI_WEIGHT,
                        "macd_fast": MACD_FAST,
                        "macd_slow": MACD_SLOW,
                        "macd_signal": MACD_SIGNAL,
                        "score_weight_macd": MACD_WEIGHT,
                        "per_max": PER_MAX,
                        "score_weight_per": PER_WEIGHT,
                        "adx_period": ADX_PERIOD,
                        "adx_threshold": ADX_THRESHOLD,
                        "score_weight_adx": ADX_WEIGHT,
                        "score_weight_vwap": VWAP_WEIGHT,
                    },
                )
                last = stock_data.iloc[-1]
                start_date = stock_data.index[-1] - pd.Timedelta(weeks=MIN_MAX_WEEKS)
                window = stock_data.loc[stock_data.index >= start_date]
                if window.empty:
                    window = stock_data.tail(1)
                rolling_high = float(window["High"].max())
                rolling_low = float(window["Low"].min())
                result = {
                    "Ticker": ticker,
                    "Precio": round(float(last["Close"]), 2),
                    "Máximo semanas": (
                        "SI"
                        if float(last["High"]) >= rolling_high * (1 - 1e-8)
                        else "NO"
                    ),
                    "Mínimo semanas": (
                        "SI" if float(last["Low"]) <= rolling_low * (1 + 1e-8) else "NO"
                    ),
                    "Signal": str(last["signal"]),
                    "Score": round(float(last["score"])),
                    "Trend": "SI" if last["trend_up"] else "NO",
                    "CFI Diario": "FUERTE" if last["cfi_up"] else "DEBIL",
                    "CFI Semanal": "FUERTE" if last["cfi_w_up"] else "DEBIL",
                    "Flow": "COMPRANDO" if last["flow_smooth"] > 0 else "VENDIENDO",
                    "Smart Money": (
                        "ACUMULANDO"
                        if last["accumulation"]
                        else "DISTRIBUYENDO" if last["distribution"] else "NEUTRO"
                    ),
                    "RSI": round(float(last["rsi"]), 1),
                    "RSI Vol.": (
                        round(float(last["rsi_volume"]), 2)
                        if pd.notna(last["rsi_volume"])
                        else "N/A"
                    ),
                    "Momentum": (
                        round(float(last["momentum"]), 2)
                        if pd.notna(last["momentum"])
                        else "N/A"
                    ),
                    "MACD": round(float(last["macd"]), 2),
                    "PER": (
                        round(float(last["per"]), 2) if pd.notna(last["per"]) else "N/A"
                    ),
                    "ADX": round(float(last["adx"]), 1),
                    "VWMA": (
                        round(float(last["vwma"]), 2)
                        if pd.notna(last["vwma"])
                        else "N/A"
                    ),
                    "Riesgo %": (
                        round(float(last["risk"]), 2)
                        if pd.notna(last["risk"])
                        else "N/A"
                    ),
                    "Beta": (
                        round(float(last["beta"]), 2)
                        if pd.notna(last["beta"])
                        else "N/A"
                    ),
                    "Dif. %": (
                        round(float(last["change_pct"]), 2)
                        if pd.notna(last["change_pct"])
                        else "N/A"
                    ),
                    "Entrada Institucional": (
                        "SI" if last["institutional_entry"] else "NO"
                    ),
                    "VWAP": "ENCIMA" if last["vwap_bullish"] else "DEBAJO",
                    "Vol Relativo": (
                        round(float(last["Volume"]) / float(last["vol_ma"]), 2)
                        if float(last["vol_ma"]) > 0
                        else 0
                    ),
                    "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
                results.append(result)
                self.result_ready.emit(result)
                if self.include_company_profile:
                    self.company_profile_ready.emit(ticker, info)
            except Exception as exc:
                self.failed_tickers.append(ticker)
                self.progress.emit(f"Error procesando {ticker}: {exc}")

            time.sleep(DELAY_BETWEEN_REQUESTS)

        self.finished.emit(results)


class FundamentalDataThread(QThread):
    """Consulta los fundamentales sin bloquear la interfaz."""

    data_ready = pyqtSignal(str, object, arguments=["ticker", "metrics"])

    def __init__(self, tickers):
        super().__init__()
        self.tickers = list(tickers)

    def run(self):
        for ticker in self.tickers:
            try:
                info = yf.Ticker(normalize_ticker(ticker)).info or {}
                metrics = {
                    key: info.get(key)
                    for key in (
                        "longName",
                        "sector",
                        "marketCap",
                        "currency",
                        "trailingPE",
                        "forwardPE",
                        "priceToBook",
                        "returnOnEquity",
                        "profitMargins",
                        "debtToEquity",
                        "revenueGrowth",
                        "dividendYield",
                    )
                }
            except Exception as exc:
                metrics = {"error": str(exc)}
            self.data_ready.emit(ticker, metrics)


class CompanyInfoThread(QThread):
    """Carga la ficha y las velas históricas de un ticker."""

    info_ready = pyqtSignal(str, object, arguments=["ticker", "details"])

    def __init__(self, ticker, interval="1d"):
        super().__init__()
        self.ticker = ticker
        self.interval = interval

    def run(self):
        details = {
            "name": "No disponible",
            "market": "No disponible",
            "sector": "No disponible",
            "history": [],
            "interval": self.interval,
        }
        ticker = yf.Ticker(normalize_ticker(self.ticker))
        try:
            info = ticker.info or {}
            details.update(
                {
                    "name": info.get("longName")
                    or info.get("shortName")
                    or "No disponible",
                    "market": info.get("fullExchangeName")
                    or info.get("exchange")
                    or "No disponible",
                    "sector": info.get("sector") or "No disponible",
                }
            )
        except Exception:
            pass
        try:
            period = {"1d": "1y", "1wk": "5y", "1mo": "10y"}.get(self.interval, "1y")
            history = ticker.history(period=period, interval=self.interval)
            # yfinance puede devolver columnas multinivel en algunas versiones.
            if isinstance(history.columns, pd.MultiIndex):
                history.columns = history.columns.get_level_values(0)
            price_columns = ["Open", "High", "Low", "Close", "Volume"]
            rows = history.dropna(subset=price_columns[:4])[price_columns]
            details["history"] = [
                {
                    "Date": str(index),
                    **{
                        key: float(value) if not pd.isna(value) else 0.0
                        for key, value in zip(price_columns, values)
                    },
                }
                for index, *values in rows.itertuples(name=None)
            ]
        except Exception:
            pass
        self.info_ready.emit(self.ticker, details)


class MiniPriceChart(QWidget):
    """Gráfico compacto de velas, medias móviles y volumen."""

    double_clicked = pyqtSignal(str, arguments=["ticker"])

    def __init__(self, values, ticker="", parent: QWidget | None = None):
        # Qt admite cualquier QWidget como padre, aunque el stub indique Self.
        super().__init__(parent)  # pyright: ignore[reportArgumentType]
        self.values = values
        self.ticker = ticker
        self.setMinimumHeight(150)
        self.setMinimumWidth(250)
        self.interval = "1d"
        self.setToolTip("Velas diarias · 1 año · medias móviles 20, 50 y 200")

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        painter.setPen(QColor("#263238"))
        painter.drawText(7, 17, self.ticker)
        for offset, label, color in (
            (116, "SMA 20", "#d946ef"),
            (58, "SMA 50", "#f97316"),
            (0, "SMA 200", "#eab308"),
        ):
            painter.setPen(QColor(color))
            painter.drawText(self.width() - 8 - 55 - offset, 17, label)
        if not self.values or not isinstance(self.values[0], dict):
            painter.setPen(QColor("#718096"))
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, "Gráfico no disponible"
            )
            return
        data = self.values[-220:]
        w, h = self.width(), self.height()
        left, right, top, bottom = 35, 28, 23, h - 18
        plot_h = max(35, (bottom - top) * 0.78)
        vol_top = top + plot_h + 5
        lows = [x["Low"] for x in data]
        highs = [x["High"] for x in data]
        lo, hi = min(lows), max(highs)
        pad = max((hi - lo) * 0.06, abs(hi) * 0.001)
        lo, hi = lo - pad, hi + pad
        span = hi - lo or 1
        xstep = (w - left - right) / max(1, len(data))
        def y_price(value):
            return top + (hi - value) * plot_h / span

        # Fondo y rejilla tenue como en un gráfico bursátil clásico.
        painter.setPen(QPen(QColor("#d5dce1"), 1, Qt.PenStyle.DotLine))
        for line in range(5):
            y = top + line * plot_h / 4
            painter.drawLine(left, int(y), w - right, int(y))
            price = hi - line * span / 4
            painter.setPen(QColor("#687780"))
            painter.drawText(w - right + 3, int(y + 4), f"{price:.1f}")
            painter.setPen(QPen(QColor("#d5dce1"), 1, Qt.PenStyle.DotLine))
        max_volume = max((x.get("Volume", 0) for x in data), default=1) or 1
        for idx, candle in enumerate(data):
            x = left + (idx + 0.5) * xstep
            up = candle["Close"] >= candle["Open"]
            color = QColor("#16a34a" if up else "#ef4444")
            painter.setPen(QPen(color, 1))
            painter.drawLine(
                int(x),
                int(y_price(candle["High"])),
                int(x),
                int(y_price(candle["Low"])),
            )
            y1, y2 = y_price(candle["Open"]), y_price(candle["Close"])
            body_h = max(1, abs(y1 - y2))
            painter.fillRect(
                int(x - max(1, xstep * 0.32)),
                int(min(y1, y2)),
                max(2, int(xstep * 0.64)),
                int(body_h),
                color,
            )
            vol_h = candle.get("Volume", 0) / max_volume * max(8, bottom - vol_top)
            painter.fillRect(
                int(x - max(1, xstep * 0.32)),
                int(bottom - vol_h),
                max(2, int(xstep * 0.64)),
                int(vol_h),
                QColor("#aab6bd"),
            )
        closes = [x["Close"] for x in data]
        for window, color in ((20, "#d946ef"), (50, "#f97316"), (200, "#eab308")):
            points = QPolygonF()
            for idx in range(window - 1, len(closes)):
                avg = sum(closes[idx - window + 1 : idx + 1]) / window
                points.append(QPointF(left + (idx + 0.5) * xstep, y_price(avg)))
            if len(points) > 1:
                painter.setPen(QPen(QColor(color), 1))
                painter.drawPolyline(points)
        painter.setPen(QColor("#64748b"))
        labels = {"1d": "DIARIAS", "1wk": "SEMANALES", "1mo": "MENSUALES"}
        ranges = {"1d": "1 año", "1wk": "5 años", "1mo": "10 años"}
        painter.drawText(5, int(top + 10), labels.get(self.interval, "DIARIAS"))
        painter.drawText(left, h - 3, f"{ranges.get(self.interval, '1 año')} · Volumen")

    def mouseDoubleClickEvent(self, event):
        self.double_clicked.emit(self.ticker)
        super().mouseDoubleClickEvent(event)


def export_a_punto(results, filename=A_PUNTO_FILE, min_score=A_PUNTO_MIN_SCORE):
    """
    Crea A_Punto.txt con los valores cuyo Score sea estrictamente superior
    a min_score, conservando el formato TradingView:
        NASDAQ:GNTX,NYSE:HPE,LSE:IES,...
    """
    selected = [row for row in results if int(row.get("Score", 0)) > min_score]

    symbols = []
    seen = set()

    for row in selected:
        normalized = str(row.get("Ticker", "")).strip().upper()
        if not normalized:
            continue

        # Preferir la notacion original de la lista.
        tv_symbol = tradingview_symbol_for_result(normalized)

        tv_symbol = tv_symbol.strip().upper()
        if tv_symbol and tv_symbol not in seen:
            seen.add(tv_symbol)
            symbols.append(tv_symbol)

    output_path = output_file_path(filename)
    with open(output_path, "w", encoding="utf-8", newline="") as file:
        file.write(",".join(symbols))
        if symbols:
            file.write("\n")

    return output_path, len(symbols)


def export_unanalyzed_tickers(tickers, filename=FAILED_TICKERS_FILE):
    """Guarda los tickers que no se pudieron analizar, sin duplicados."""
    values = list(
        dict.fromkeys(str(ticker).strip() for ticker in tickers if str(ticker).strip())
    )
    output_path = output_file_path(filename)
    output_path.write_text(
        "\n".join(values) + ("\n" if values else ""), encoding="utf-8"
    )
    return output_path, len(values)


def export_tradingview_watchlist(results, filename, *, buys_only=False):
    """Escribe una lista de símbolos BOLSA:TICKER separados por comas."""
    symbols = {}
    skipped = {}
    for row in results:
        if buys_only and str(row.get("Signal", "")).strip().upper() not in {
            "COMPRA",
            "COMPRA FUERTE",
            "COMPRA TEMPRANA",
        }:
            continue
        ticker = str(row.get("Ticker") or "").strip()
        if not ticker:
            continue
        symbol = tradingview_symbol_for_result(ticker)
        exchange, _, code = symbol.partition(":")
        if exchange and code:
            symbols[symbol] = None
        else:
            skipped[ticker] = None
    if not symbols:
        return None, 0, list(skipped)
    path = output_file_path(filename)
    path.write_text(",".join(symbols), encoding="utf-8")
    return path, len(symbols), list(skipped)


def output_file_path(filename):
    """Resolve result filenames inside the configured results directory."""
    path = Path(filename)
    path = Path(RESULTS_DIR) / path.name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


class MainWindow(QMainWindow):
    """Ventana principal del screener, definida en F_Trader_4.ui."""

    # uic.loadUi asigna estos atributos a la ventana al cargar el formulario.
    centralwidget: QWidget
    E_Lista: QListView
    E_Ticker: QTextEdit | QListView
    E_Visor: QListView
    E_Tiempo: QTextEdit | QLineEdit
    E_Resultados: QTableWidget
    B_Lista: QPushButton
    B_Carpeta: QPushButton
    B_Ticker: QPushButton
    B_Bajadas: QPushButton
    B_Subidas: QPushButton
    B_Analizar: QPushButton
    B_Cancelar: QPushButton
    B_Reiniciar: QPushButton
    B_LimpiarResultados: QPushButton
    B_Salir: QPushButton
    G_Resultados: QGroupBox
    G_Analisis: QGroupBox
    C_Tiempo: QCheckBox
    lcd_Reloj: QLCDNumber
    lcd_Loop: QLCDNumber
    menuOpciones: QMenu

    def __init__(self):
        super().__init__()

        icon_path = resource_path("lupa-diagrama-negocios.png")
        if icon_path.exists():
            icon = QIcon(str(icon_path))
            self.setWindowIcon(icon)
            qapp = QApplication.instance()
            if qapp is not None:
                qapp.setWindowIcon(icon)

        self._open_chart_dialogs = []

        uic.loadUi(UI_FILE, self)  # pyright: ignore[reportPrivateImportUsage]
        self.apply_visual_style()
        self.settings = QSettings("PyTrader", "PyTrader")
        self.app_options = self.load_app_options()
        self.apply_app_options(self.app_options, save=False)
        self.setup_options_menu()

        self.E_Lista_model = QStringListModel()
        self.E_Lista.setModel(self.E_Lista_model)

        self._suppress_e_ticker_edit_signal = False
        self.E_Ticker_model: QStringListModel | None = None
        ticker_input = self.E_Ticker
        if isinstance(ticker_input, QListView):
            ticker_model = QStringListModel()
            self.E_Ticker_model = ticker_model
            ticker_input.setModel(ticker_model)
            ticker_input.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            ticker_input.setEditTriggers(QAbstractItemView.EditTrigger.AllEditTriggers)
            ticker_model.dataChanged.connect(self.on_e_ticker_edited)
            ticker_model.rowsInserted.connect(self.on_e_ticker_edited)
            ticker_model.rowsRemoved.connect(self.on_e_ticker_edited)
        else:
            ticker_input.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
            ticker_input.textChanged.connect(self.on_e_ticker_edited)

        self.E_Visor_model = QStringListModel()
        self.E_Visor.setModel(self.E_Visor_model)
        self.company_summary = QTextEdit(self.G_Analisis)
        self.company_summary.setReadOnly(True)
        self.company_summary.setAccessibleName("Resumen de la empresa")
        self.company_summary.setFixedHeight(154)
        self.company_summary.hide()
        analysis_layout = QVBoxLayout(self.G_Analisis)
        analysis_layout.addWidget(self.company_summary)
        analysis_layout.addWidget(self.E_Visor, 1)

        self.B_Lista.clicked.connect(self.on_b_lista)
        self.B_Carpeta.clicked.connect(self.on_b_carpeta)
        self.B_Ticker.clicked.connect(self.on_b_analizar)
        self.B_Bajadas.clicked.connect(lambda: self.start_selected_analysis("low"))
        self.B_Subidas.clicked.connect(lambda: self.start_selected_analysis("high"))
        self.B_Analizar.clicked.connect(lambda: self.start_selected_analysis("normal"))
        self.B_Cancelar.clicked.connect(self.on_b_cancelar)
        self._chart_interval = "1d"
        self._chart_period_buttons = QButtonGroup(self.G_Resultados)
        self._chart_period_buttons.setExclusive(True)
        for index, (label, interval) in enumerate(
            (
                ("Diarias", "1d"),
                ("Semanales", "1wk"),
                ("Mensuales", "1mo"),
            )
        ):
            button = QPushButton(label, self.G_Resultados)
            button.setObjectName("ChartPeriodButton")
            button.setCheckable(True)
            button.setGeometry(10 + index * 88, 31, 82, 29)
            button.setChecked(index == 0)
            button.clicked.connect(
                lambda checked, selected=interval: self.set_chart_interval(selected)
            )
            self._chart_period_buttons.addButton(button)
        self.B_Graficos = QPushButton("Gráficos", self.G_Resultados)
        self.B_Graficos.setObjectName("B_Graficos")
        self.B_Graficos.setGeometry(280, 31, 92, 29)
        self.B_Graficos.clicked.connect(self.toggle_graphs_view)
        self.B_Fundamentales = QPushButton("Fundamentales", self.G_Resultados)
        self.B_Fundamentales.setObjectName("B_Fundamentales")
        self.B_Fundamentales.setGeometry(380, 31, 120, 29)
        self.B_Fundamentales.clicked.connect(self.toggle_fundamentals_view)
        self.B_Reiniciar.clicked.connect(self.on_b_reiniciar)
        self.B_Reiniciar.setEnabled(False)
        self.B_Borrar = getattr(self, "B_Borrar", None)
        if self.B_Borrar is None:
            self.B_Borrar = self.B_LimpiarResultados
        self.B_Borrar.setText("Borrar")
        self.B_Borrar.clicked.connect(self.on_b_clear_results)
        self.B_Salir.clicked.connect(self.close)
        self.B_GenerarLista = QPushButton("Generar Lista", self.centralwidget)
        self.B_GenerarLista.setObjectName("B_GenerarLista")
        self.B_GenerarLista.setGeometry(1500, 860, 120, 35)
        self.B_GenerarLista.clicked.connect(self.on_b_generar_lista)
        self._set_e_tiempo_text("15")
        self.C_Tiempo.setChecked(True)
        self.C_Tiempo.toggled.connect(self.on_c_tiempo_toggled)
        self.E_Tiempo.textChanged.connect(self.on_e_tiempo_edited)

        QObject.installEventFilter(self.E_Ticker, self)
        self.E_Resultados.setSortingEnabled(True)
        self.E_Resultados.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.E_Resultados.cellDoubleClicked.connect(self.on_result_double_clicked)
        self.E_Resultados.setAlternatingRowColors(True)
        self.E_Resultados.setShowGrid(False)
        results_header = self.E_Resultados.verticalHeader()
        if results_header is not None:
            results_header.setVisible(False)
            results_header.setDefaultSectionSize(30)
        results_viewport = self.E_Resultados.viewport()
        if results_viewport is not None:
            results_viewport.setMouseTracking(True)
            QObject.installEventFilter(results_viewport, self)
        self.E_Fundamentales = QTableWidget(self.G_Resultados)
        self.E_Fundamentales.setObjectName("E_Fundamentales")
        self._resize_fundamentals_table()
        self.E_Fundamentales.setColumnCount(13)
        self.E_Fundamentales.setHorizontalHeaderLabels(
            [
                "Ticker",
                "Semáforo",
                "Empresa",
                "Sector",
                "Capitalización",
                "P/E",
                "P/E futuro",
                "Precio/Libro",
                "ROE",
                "Margen neto",
                "Deuda/Patrimonio",
                "Crec. ingresos",
                "Dividendo",
            ]
        )
        self.E_Fundamentales.setSortingEnabled(True)
        self.E_Fundamentales.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.E_Fundamentales.setAlternatingRowColors(True)
        self.E_Fundamentales.setShowGrid(False)
        fundamentals_header = self.E_Fundamentales.verticalHeader()
        if fundamentals_header is not None:
            fundamentals_header.setVisible(False)
            fundamentals_header.setDefaultSectionSize(30)
        self.E_Fundamentales.cellDoubleClicked.connect(self.on_result_double_clicked)
        self.E_Fundamentales.hide()
        fundamental_widths = [85, 82, 190, 130, 125, 85, 95, 100, 80, 95, 130, 115, 90]
        for column, width in enumerate(fundamental_widths):
            self.E_Fundamentales.setColumnWidth(column, width)
        self._ticker_hover = None
        self._company_info_cache = {}
        self._company_info_threads = []
        self._fundamental_info_cache = {}
        self._fundamental_thread = None
        self._fundamental_pending_tickers = []
        self._fundamental_requested_tickers = set()
        self._company_card_widgets = {}
        self._results_view = "analysis"
        self._company_cards_scroll = QScrollArea(self.G_Resultados)
        self._company_cards_scroll.setGeometry(10, 65, 1271, 640)
        self._company_cards_scroll.setWidgetResizable(True)
        self._company_cards_scroll.hide()
        self._company_cards_container = QWidget()
        self._company_cards_layout = QGridLayout(self._company_cards_container)
        self._company_cards_layout.setContentsMargins(10, 10, 10, 10)
        self._company_cards_layout.setSpacing(12)
        for column in range(3):
            self._company_cards_layout.setColumnStretch(column, 1)
        for row in range(3):
            self._company_cards_layout.setRowStretch(row, 1)
        self._company_cards_scroll.setWidget(self._company_cards_container)
        self._company_info_popup = None
        self._company_info_timer = QTimer(self)
        self._company_info_timer.setSingleShot(True)
        self._company_info_timer.setInterval(2000)
        self._company_info_timer.timeout.connect(self._show_hover_company_info)
        # Botones en una fila independiente para que el menú del filtro no
        # aparezca encima de la tabla de resultados.
        self.signal_filter_group = QButtonGroup(self.G_Resultados)
        self.signal_filter_group.setExclusive(True)
        self.signal_filter_value = "todas"
        for index, (label, value) in enumerate(
            (
                ("Todas", "todas"),
                ("Comprar", "comprar"),
                ("Vender", "vender"),
                ("Esperar", "esperar"),
            )
        ):
            button = QPushButton(label, self.G_Resultados)
            button.setObjectName("SignalFilterButton")
            button.setCheckable(True)
            button.setGeometry(925 + index * 88, 31, 82, 29)
            button.setChecked(index == 0)
            button.clicked.connect(
                lambda checked, selected=value: self.set_signal_filter(selected)
            )
            self.signal_filter_group.addButton(button)
            button.setProperty("signalFilter", value)
        self.E_Resultados.setGeometry(10, 65, 1271, 640)
        self.E_Lista.setAlternatingRowColors(True)
        self.E_Visor.setAlternatingRowColors(True)

        self.analysis_thread = None
        self.current_tickers = []
        self.loop_source_type = None
        self.loop_source_path = None
        self.loop_timer = QTimer(self)
        self.loop_timer.setSingleShot(True)
        self.loop_timer.timeout.connect(self.on_loop_timer_timeout)
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_lcd_reloj)
        self.clock_timer.start(1000)
        self._suppress_e_tiempo_edit_signal = False
        self.cumulative_results = []
        self.analysis_clear_results = False
        self.analysis_is_loop_cycle = False
        self.analysis_show_current_results = False
        self.analysis_mode = "normal"
        self._loop_market_close_handled = False
        self.lcd_Reloj.setDigitCount(8)
        if hasattr(self, "lcd_Loop"):
            self.lcd_Loop.setDigitCount(4)
        self.set_table_headers([])
        self.update_lcd_reloj()
        self.update_market_progress_bars()

    def apply_visual_style(self):
        self.setStyleSheet("""
            QMainWindow, QWidget#centralwidget {
                background-color: #f3f6f8;
                color: #17212b;
                font-family: "Segoe UI", Arial, sans-serif;
                font-size: 10pt;
            }

            QMenuBar {
                background-color: #ffffff;
                border-bottom: 1px solid #d6dde4;
                padding: 3px 8px;
            }

            QMenuBar::item {
                background: transparent;
                padding: 5px 10px;
                border-radius: 4px;
            }

            QMenuBar::item:selected {
                background-color: #e8eef4;
            }

            QMenu {
                background-color: #ffffff;
                border: 1px solid #cbd4dd;
                padding: 4px;
            }

            QMenu::item {
                padding: 6px 28px 6px 12px;
            }

            QMenu::item:selected {
                background-color: #e5f0f8;
                color: #0f3b57;
            }

            QGroupBox {
                background-color: #ffffff;
                border: 1px solid #cbd6df;
                border-radius: 7px;
                margin-top: 15px;
                font-weight: 600;
                color: #243442;
            }

            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                left: 14px;
                padding: 0 7px;
                color: #0f5f87;
                background-color: #f3f6f8;
            }

            QPushButton {
                background-color: #176b8f;
                color: #ffffff;
                border: 1px solid #145a78;
                border-radius: 6px;
                padding: 7px 12px;
                font-weight: 600;
            }

            QPushButton:hover {
                background-color: #1e7fa8;
            }

            QPushButton:pressed {
                background-color: #11506c;
            }

            QPushButton#SignalFilterButton:checked {
                background-color: #16a34a;
                border-color: #15803d;
                color: #ffffff;
            }

            QPushButton#ChartPeriodButton {
                background-color: #475569;
                border-color: #334155;
                padding: 0 4px;
            }

            QPushButton#ChartPeriodButton:checked {
                background-color: #2563eb;
                border-color: #1d4ed8;
                color: #ffffff;
            }

            QPushButton:disabled {
                background-color: #b8c3cb;
                border-color: #aab5bd;
                color: #f2f4f5;
            }

            QPushButton#B_LimpiarResultados {
                background-color: #5b6670;
                border-color: #4d5962;
            }

            QPushButton#B_Cancelar {
                background-color: #b85252;
                border-color: #964141;
            }

            QPushButton#B_Graficos {
                background-color: #2563eb;
                border-color: #1d4ed8;
            }

            QPushButton#B_Fundamentales {
                background-color: #0f766e;
                border-color: #0f5f59;
            }

            QPushButton#B_Salir {
                background-color: #34404a;
                border-color: #2b353d;
            }

            QPushButton#B_Lista,
            QPushButton#B_Carpeta {
                background-color: #eef4f8;
                color: #17364a;
                border-color: #b7c7d2;
                padding: 0;
            }

            QTextEdit, QListView, QTableWidget, QLineEdit, QComboBox, QSpinBox,
            QDoubleSpinBox, QTimeEdit {
                background-color: #fbfdff;
                border: 1px solid #c5d0d9;
                border-radius: 5px;
                selection-background-color: #cfe7f5;
                selection-color: #102433;
            }

            QTextEdit:focus, QListView:focus, QTableWidget:focus, QLineEdit:focus,
            QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus {
                border: 1px solid #2687b2;
            }

            QListView::item {
                min-height: 24px;
                padding: 3px 7px;
            }

            QListView::item:alternate, QTableWidget {
                alternate-background-color: #f5f9fc;
            }

            QListView::item:selected {
                background-color: #d6edf7;
                color: #0d3349;
            }

            QTableWidget {
                gridline-color: #d9e2e9;
                border-radius: 6px;
            }

            QTableWidget::item {
                padding: 5px 7px;
                border-bottom: 1px solid #edf1f4;
            }

            QTableWidget::item:selected {
                background-color: #cfe7f5;
                color: #102433;
            }

            QHeaderView::section {
                background-color: #20313f;
                color: #ffffff;
                border: 0;
                border-right: 1px solid #344858;
                padding: 8px 7px;
                font-weight: 600;
            }

            QProgressBar {
                background-color: #dfe7ed;
                border: 1px solid #c3cdd6;
                border-radius: 6px;
                text-align: center;
                color: #243442;
                font-weight: 600;
            }

            QProgressBar::chunk {
                background-color: #2d9c72;
                border-radius: 5px;
            }

            QProgressBar#P_MercadoAmericano::chunk {
                background-color: #e29b39;
            }

            QLCDNumber {
                background-color: #18232e;
                color: #bdefff;
                border: 1px solid #0d151c;
                border-radius: 6px;
            }

            QCheckBox::indicator {
                width: 17px;
                height: 17px;
                border: 1px solid #9fb0bd;
                border-radius: 4px;
                background-color: #ffffff;
            }

            QCheckBox::indicator:checked {
                background-color: #176b8f;
                border-color: #176b8f;
            }

            QLabel {
                color: #2d3e4b;
                font-weight: 600;
            }
            """)

    def setup_options_menu(self):
        self.action_configurar_opciones = QAction("Configurar...", self)
        self.action_configurar_opciones.triggered.connect(self.on_configure_options)
        self.menuOpciones.addAction(self.action_configurar_opciones)

    def load_app_options(self):
        options = DEFAULT_APP_OPTIONS.copy()
        options["period"] = self.settings.value("period", options["period"])
        options["interval"] = self.settings.value("interval", options["interval"])
        options["delay_between_requests"] = float(
            self.settings.value(
                "delay_between_requests",
                options["delay_between_requests"],
            )
        )
        options["results_directory"] = self.settings.value(
            "results_directory", options["results_directory"]
        )
        options["min_score_to_display"] = int(
            self.settings.value(
                "min_score_to_display",
                options["min_score_to_display"],
            )
        )
        saved_weeks = self.settings.value("min_max_weeks", None)
        if saved_weeks is None:
            old_sessions = self._coerce_option_value(
                self.settings.value("min_max_sessions", 252), 252
            )
            saved_weeks = max(1, round(old_sessions / 5))
        options["min_max_weeks"] = self._coerce_option_value(
            saved_weeks, options["min_max_weeks"]
        )
        # Migra instalaciones existentes al umbral único de Score.
        options["min_score_to_display"] = int(
            self.settings.value(
                "min_score_to_display",
                self.settings.value("email_min_score", options["min_score_to_display"]),
            )
        )
        options["email_results_to"] = self.settings.value(
            "email_results_to",
            options["email_results_to"],
        )
        for key in (
            "indicator_rsi_period",
            "indicator_rsi_overbought",
            "indicator_rsi_oversold",
            "indicator_rsi_weight",
            "indicator_macd_fast",
            "indicator_macd_slow",
            "indicator_macd_signal",
            "indicator_macd_weight",
            "indicator_per_max",
            "indicator_per_weight",
            "indicator_adx_period",
            "indicator_adx_threshold",
            "indicator_adx_weight",
            "indicator_vwap_weight",
        ):
            options[key] = self._coerce_option_value(
                self.settings.value(key, options[key]),
                options[key],
            )

        return options

    def _settings_bool(self, key, default):
        value = self.settings.value(key, default)
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "si", "sí"}

    def _coerce_option_value(self, value, default):
        if isinstance(default, bool):
            return self._settings_bool("", value)
        if isinstance(default, int):
            try:
                return int(value)
            except (TypeError, ValueError):
                return default
        if isinstance(default, float):
            try:
                return float(value)
            except (TypeError, ValueError):
                return default
        return value

    def save_app_options(self, options):
        for key, value in options.items():
            if isinstance(value, dt_time):
                self.settings.setValue(key, time_to_text(value))
            else:
                self.settings.setValue(key, value)
        self.settings.sync()

    def apply_app_options(self, options, save=True):
        global RESULTS_DIR
        RESULTS_DIR = Path(options["results_directory"]).expanduser()
        config_values = {
            "PERIOD": str(options["period"]),
            "INTERVAL": str(options["interval"]),
            "DELAY_BETWEEN_REQUESTS": float(options["delay_between_requests"]),
            "MIN_SCORE_TO_DISPLAY": int(options["min_score_to_display"]),
            "EMAIL_MIN_SCORE": int(options["min_score_to_display"]),
            "MIN_MAX_WEEKS": int(options["min_max_weeks"]),
            "EMAIL_RESULTS_TO": str(options["email_results_to"]),
            "RSI_PERIOD": int(options["indicator_rsi_period"]),
            "RSI_OVERBOUGHT": int(options["indicator_rsi_overbought"]),
            "RSI_OVERSOLD": int(options["indicator_rsi_oversold"]),
            "RSI_WEIGHT": int(options["indicator_rsi_weight"]),
            "MACD_FAST": int(options["indicator_macd_fast"]),
            "MACD_SLOW": int(options["indicator_macd_slow"]),
            "MACD_SIGNAL": int(options["indicator_macd_signal"]),
            "MACD_WEIGHT": int(options["indicator_macd_weight"]),
            "PER_MAX": float(options["indicator_per_max"]),
            "PER_WEIGHT": int(options["indicator_per_weight"]),
            "ADX_PERIOD": int(options["indicator_adx_period"]),
            "ADX_THRESHOLD": int(options["indicator_adx_threshold"]),
            "ADX_WEIGHT": int(options["indicator_adx_weight"]),
            "VWAP_WEIGHT": int(options["indicator_vwap_weight"]),
            "EUROPE_MARKET_START": options["europe_market_start"],
            "EUROPE_MARKET_END": options["europe_market_end"],
            "US_MARKET_START": options["us_market_start"],
            "US_MARKET_END": options["us_market_end"],
        }
        apply_runtime_config(config_values)

        self.app_options = options.copy()
        if save:
            self.save_app_options(self.app_options)
            self.refresh_results_table()
            self.update_market_progress_bars()
            self.update_lcd_reloj()

    def refresh_results_table(self):
        if not hasattr(self, "E_Resultados"):
            return
        self.set_table_headers(DEFAULT_RESULT_HEADERS)
        for result in self.cumulative_results:
            self._add_result_to_table(result)
        if hasattr(self, "E_Fundamentales") and self._results_view == "fundamentals":
            self.refresh_fundamentals_table()

    def on_configure_options(self):
        dialog = OptionsDialog(self.app_options, self)
        dialog.option_changed.connect(
            lambda options: self.apply_app_options(options, save=True)
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        self.apply_app_options(dialog.options(), save=True)
        self.append_to_visor(
            f"Opciones actualizadas. Score minimo en tabla: {MIN_SCORE_TO_DISPLAY}."
        )

    def set_table_headers(self, headers):
        """Vacía la tabla y aplica las columnas del análisis."""
        self.E_Resultados.setSortingEnabled(False)
        if not headers:
            headers = DEFAULT_RESULT_HEADERS
        self.E_Resultados.setColumnCount(len(headers))
        self.E_Resultados.setHorizontalHeaderLabels(headers)
        self.E_Resultados.setRowCount(0)
        header = self.E_Resultados.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)

            column_widths = {
                "Ticker": 70,
                "Precio": 70,
                "Signal": 120,
                "Score": 70,
                "Trend": 70,
                "CFI Diario": 100,
                "CFI Semanal": 100,
                "Flow": 100,
                "Smart Money": 100,
                "RSI": 90,
                "MACD": 90,
                "PER": 90,
                "ADX": 90,
                "VWAP": 90,
                "Vol Relativo": 100,
                "Fecha": 129,
            }

            for col, name in enumerate(headers):
                self.E_Resultados.setColumnWidth(col, column_widths.get(name, 100))
            if "Score" in headers:
                header.setSortIndicator(headers.index("Score"), Qt.SortOrder.DescendingOrder)
        self.E_Resultados.setSortingEnabled(True)

    def clear_ticker_input(self):
        try:
            self._suppress_e_ticker_edit_signal = True
            if self.E_Ticker_model is not None:
                self.E_Ticker_model.setStringList([])
            elif isinstance(self.E_Ticker, QTextEdit):
                self.E_Ticker.clear()
        finally:
            self._suppress_e_ticker_edit_signal = False

    def _format_e_ticker_text(self, text):
        parts = [part.strip() for part in str(text).replace(";", ",").splitlines()]
        return ",".join(part for part in parts if part).upper()

    def _enforce_e_ticker_single_uppercase_line(self):
        if self.E_Ticker_model is not None:
            current_items = [
                self.E_Ticker_model.data(
                    self.E_Ticker_model.index(i, 0),
                    Qt.ItemDataRole.DisplayRole,
                )
                for i in range(self.E_Ticker_model.rowCount())
            ]
            current_text = "\n".join(str(item) for item in current_items if item)
            formatted_text = self._format_e_ticker_text(current_text)
            formatted_items = [formatted_text] if formatted_text else []
            if current_items != formatted_items:
                self._suppress_e_ticker_edit_signal = True
                try:
                    self.E_Ticker_model.setStringList(formatted_items)
                finally:
                    self._suppress_e_ticker_edit_signal = False
            return

        if isinstance(self.E_Ticker, QTextEdit):
            current_text = self.E_Ticker.toPlainText()
            formatted_text = self._format_e_ticker_text(current_text)
            if current_text != formatted_text:
                self._suppress_e_ticker_edit_signal = True
                try:
                    self.E_Ticker.setPlainText(formatted_text)
                    cursor = self.E_Ticker.textCursor()
                    cursor.movePosition(QTextCursor.MoveOperation.End)
                    self.E_Ticker.setTextCursor(cursor)
                finally:
                    self._suppress_e_ticker_edit_signal = False

    def _get_e_tiempo_text(self):
        if isinstance(self.E_Tiempo, QTextEdit):
            return self.E_Tiempo.toPlainText().strip()
        try:
            return self.E_Tiempo.text().strip()
        except (AttributeError, TypeError):
            return ""

    def _set_e_tiempo_text(self, text):
        if isinstance(self.E_Tiempo, QTextEdit):
            self.E_Tiempo.setPlainText(text)
            cursor = self.E_Tiempo.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self.E_Tiempo.setTextCursor(cursor)
            return
        try:
            self.E_Tiempo.setText(text)
        except (AttributeError, TypeError, ValueError):
            pass

    def _enforce_e_tiempo_numbers(self):
        current_text = self._get_e_tiempo_text()
        numeric_text = "".join(ch for ch in current_text if ch.isdigit())
        if current_text != numeric_text:
            self._suppress_e_tiempo_edit_signal = True
            try:
                self._set_e_tiempo_text(numeric_text)
            finally:
                self._suppress_e_tiempo_edit_signal = False

    def _get_loop_minutes(self, show_warning=False):
        self._enforce_e_tiempo_numbers()
        minutes_text = self._get_e_tiempo_text()
        if not minutes_text:
            if show_warning:
                QMessageBox.warning(
                    self,
                    "Tiempo no indicado",
                    "Introduce los minutos en E_Tiempo para activar el loop.",
                )
            return None

        minutes = int(minutes_text)
        if minutes <= 0:
            if show_warning:
                QMessageBox.warning(
                    self,
                    "Tiempo no válido",
                    "E_Tiempo debe ser mayor que 0 minutos.",
                )
            return None
        return minutes

    def _set_loop_source(self, source_type, source_path):
        self.loop_source_type = source_type
        self.loop_source_path = source_path

    def _stop_loop_timer(self):
        if self.loop_timer.isActive():
            self.loop_timer.stop()
        self.update_lcd_reloj()

    def _time_to_seconds(self, value):
        return value.hour * 3600 + value.minute * 60 + value.second

    def _is_loop_time_allowed(self, now=None):
        now_time = (now or datetime.now()).time()
        return LOOP_ACTIVE_START <= now_time < LOOP_ACTIVE_END

    def _market_progress_percent(self, now_time, start_time, end_time):
        start_seconds = self._time_to_seconds(start_time)
        end_seconds = self._time_to_seconds(end_time)
        now_seconds = self._time_to_seconds(now_time)
        if now_seconds <= start_seconds:
            return 0
        if now_seconds >= end_seconds:
            return 100
        return round(
            ((now_seconds - start_seconds) / (end_seconds - start_seconds)) * 100
        )

    def _set_market_progress(self, widget_name, percent):
        progress_bar = getattr(self, widget_name, None)
        if progress_bar is None:
            return
        progress_bar.setValue(percent)
        progress_bar.setFormat(f"{percent}%")

    def update_market_progress_bars(self):
        now_time = datetime.now().time()
        europe_percent = self._market_progress_percent(
            now_time,
            EUROPE_MARKET_START,
            EUROPE_MARKET_END,
        )
        us_percent = self._market_progress_percent(
            now_time,
            US_MARKET_START,
            US_MARKET_END,
        )
        self._set_market_progress("P_MercadoEuropeo", europe_percent)
        self._set_market_progress("P_MercadoAmericano", us_percent)

    def _stop_loop_for_market_close(self):
        if self.loop_timer.isActive():
            self.loop_timer.stop()
        if self.analysis_thread and self.analysis_thread.isRunning():
            self.analysis_thread.request_stop()
            self.B_Cancelar.setEnabled(False)
            self.append_to_visor("Cierre de horario: cancelando análisis en curso.")
        if self.C_Tiempo.isChecked():
            self.C_Tiempo.setChecked(False)
        else:
            self.update_lcd_reloj()
        self.append_to_visor(
            f"Loop detenido: fuera del horario {time_to_text(LOOP_ACTIVE_START)} - "
            f"{time_to_text(LOOP_ACTIVE_END)}."
        )

    def _schedule_next_timed_analysis(self):
        if not self.C_Tiempo.isChecked():
            self._stop_loop_timer()
            return

        if not self._is_loop_time_allowed():
            self._stop_loop_for_market_close()
            return

        minutes = self._get_loop_minutes(show_warning=False)
        if not minutes or not self.loop_source_type or not self.loop_source_path:
            self._stop_loop_timer()
            return

        self.loop_timer.start(minutes * 60 * 1000)
        self.update_lcd_reloj()
        self.append_to_visor(f"Próximo análisis automático en {minutes} minutos.")

    def _format_countdown(self, milliseconds):
        total_seconds = max(0, (milliseconds + 999) // 1000)
        return str((total_seconds + 59) // 60)

    def update_lcd_reloj(self):
        self.update_market_progress_bars()
        self.lcd_Reloj.display(datetime.now().strftime("%H:%M:%S"))

        if self.C_Tiempo.isChecked():
            if self._is_loop_time_allowed():
                self._loop_market_close_handled = False
            elif not self._loop_market_close_handled:
                self._loop_market_close_handled = True
                self._stop_loop_for_market_close()
                return

        loop_lcd = getattr(self, "lcd_Loop", None)
        if loop_lcd is None:
            return

        if self.C_Tiempo.isChecked():
            remaining = self.loop_timer.remainingTime()
            if remaining > 0:
                loop_lcd.display(self._format_countdown(remaining))
            else:
                loop_lcd.display(0)
            return

        loop_lcd.display(0)

    def _load_folder_tickers(self, folder_path, log_files=False):
        txt_files = sorted(Path(folder_path).glob("*.txt"))
        if not txt_files:
            return []

        return self._load_list_tickers(txt_files, log_files=log_files)

    def _load_list_tickers(self, file_paths, log_files=False):
        all_tickers = []
        for file_path in file_paths:
            tickers = load_tickers(str(file_path))
            all_tickers.extend(tickers)
            if log_files:
                self.append_to_visor(
                    f"Cargando lista: {Path(file_path).name} ({len(tickers)} tickers)"
                )

        seen = set()
        unique_tickers = []
        for ticker in all_tickers:
            if ticker not in seen:
                seen.add(ticker)
                unique_tickers.append(ticker)
        return unique_tickers

    def _load_loop_tickers(self):
        source = self.loop_source_path
        if self.loop_source_type == "file" and isinstance(source, (str, Path)):
            tickers = load_tickers(source)
            if not tickers:
                self.append_to_visor(
                    "Loop detenido: la lista no contiene tickers válidos."
                )
                return []
            self.append_to_visor(f"Loop: recargando lista {self.loop_source_path}")
            return tickers

        if self.loop_source_type == "files" and isinstance(source, (list, tuple)):
            tickers = self._load_list_tickers(source, log_files=True)
            if not tickers:
                self.append_to_visor(
                    "Loop detenido: las listas no contienen tickers válidos."
                )
                return []
            self.append_to_visor(
                f"Loop: recargando {len(source)} listas"
            )
            return tickers

        if self.loop_source_type == "folder" and isinstance(source, (str, Path)):
            tickers = self._load_folder_tickers(source)
            if not tickers:
                self.append_to_visor(
                    "Loop detenido: la carpeta no contiene tickers válidos."
                )
                return []
            self.append_to_visor(f"Loop: recargando carpeta {self.loop_source_path}")
            return tickers

        self.append_to_visor("Loop detenido: selecciona una lista o carpeta.")
        return []

    def eventFilter(self, source: QObject | None, event: QEvent | None) -> bool:
        """Abre la ficha al pasar por un ticker y admite Intro para analizarlo."""
        if event is None:
            return False
        if source is self.E_Resultados.viewport():
            if isinstance(event, QMouseEvent) and event.type() == QEvent.Type.MouseMove:
                index = self.E_Resultados.indexAt(event.position().toPoint())
                header = (
                    self.E_Resultados.horizontalHeaderItem(index.column())
                    if index.isValid()
                    else None
                )
                item = (
                    self.E_Resultados.item(index.row(), index.column())
                    if index.isValid()
                    else None
                )
                ticker = (
                    item.text().strip()
                    if header and header.text().strip().lower() == "ticker" and item
                    else None
                )
                key = (index.row(), index.column(), ticker) if ticker else None
                if key != self._ticker_hover:
                    self._company_info_timer.stop()
                    self._hide_company_info_popup()
                    self._ticker_hover = key
                    if key:
                        self._company_info_timer.start()
            elif event.type() in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress):
                self._company_info_timer.stop()
                self._ticker_hover = None
                self._hide_company_info_popup()
        if (
            source is self.E_Ticker
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
        ):
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.on_b_analizar()
                return True
        # Qt entrega el QObject observado, no una instancia de MainWindow.
        return super().eventFilter(source, event)  # pyright: ignore[reportArgumentType]

    def _show_hover_company_info(self):
        hover = self._ticker_hover
        if not hover:
            return
        ticker = hover[2]
        cache_key = (ticker, self._chart_interval)
        if cache_key in self._company_info_cache:
            self._display_company_info(ticker, self._company_info_cache[cache_key])
            return
        if any(
            thread.ticker == ticker
            and thread.interval == self._chart_interval
            and thread.isRunning()
            for thread in self._company_info_threads
        ):
            return
        thread = CompanyInfoThread(ticker, self._chart_interval)
        thread.info_ready.connect(self._on_company_info_ready)
        thread.finished.connect(
            lambda worker=thread: (
                self._company_info_threads.remove(worker)
                if worker in self._company_info_threads
                else None
            )
        )
        self._company_info_threads.append(thread)
        thread.start()

    def _on_company_info_ready(self, ticker, details):
        cache_key = (ticker, details.get("interval", "1d"))
        self._company_info_cache[cache_key] = details
        if details.get("interval") == self._chart_interval:
            self._update_company_card(ticker, details)
        if (
            details.get("interval") == self._chart_interval
            and self._ticker_hover
            and self._ticker_hover[2] == ticker
        ):
            self._display_company_info(ticker, details)

    def toggle_graphs_view(self):
        self.set_results_view(
            "analysis" if self._results_view == "graphs" else "graphs"
        )

    def toggle_fundamentals_view(self):
        self.set_results_view(
            "analysis" if self._results_view == "fundamentals" else "fundamentals"
        )

    def set_results_view(self, view):
        if view not in {"analysis", "graphs", "fundamentals"}:
            return
        self._results_view = view
        self.B_Graficos.setText("Análisis" if view == "graphs" else "Gráficos")
        self.B_Fundamentales.setText(
            "Análisis" if view == "fundamentals" else "Fundamentales"
        )
        self.E_Resultados.setVisible(view == "analysis")
        self._resize_fundamentals_table()
        self.E_Fundamentales.setVisible(view == "fundamentals")
        self._company_cards_scroll.setVisible(view == "graphs")
        for button in self._chart_period_buttons.buttons():
            button.setVisible(view == "graphs")
        if view == "graphs":
            self.refresh_company_cards()
        elif view == "fundamentals":
            self.refresh_fundamentals_table()

    def _resize_fundamentals_table(self):
        """Use the available results-module area without crossing its edges."""
        if not hasattr(self, "E_Fundamentales"):
            return
        margin_x = 10
        top = 65
        bottom_margin = 20
        width = max(1, self.G_Resultados.width() - 2 * margin_x)
        height = max(1, self.G_Resultados.height() - top - bottom_margin)
        self.E_Fundamentales.setGeometry(margin_x, top, width, height)

    def set_chart_interval(self, interval):
        if interval not in ("1d", "1wk", "1mo") or interval == self._chart_interval:
            return
        self._chart_interval = interval
        self._hide_company_info_popup()
        for button in self._chart_period_buttons.buttons():
            button.setChecked(
                button.text()
                == {"1d": "Diarias", "1wk": "Semanales", "1mo": "Mensuales"}[interval]
            )
        if self._results_view == "graphs":
            self.refresh_company_cards()

    @staticmethod
    def _format_fundamental_value(value, kind):
        if kind == "text":
            return str(value).strip() if value else "N/D"
        currency = ""
        if kind == "market_cap":
            if isinstance(value, tuple):
                value, currency = value
            elif value is None:
                return "N/D"
        try:
            number = float(value)
        except (TypeError, ValueError):
            return "N/D"
        if not np.isfinite(number):
            return "N/D"
        if kind == "percentage":
            return f"{number * 100:.2f}%"
        if kind == "ratio":
            return f"{number:.2f}"
        if kind == "debt":
            return f"{number:.1f}%"
        if kind == "market_cap":
            scale = ""
            for unit in ("", "K", "M", "B", "T"):
                if abs(number) < 1000 or unit == "T":
                    scale = unit
                    break
                number /= 1000
            return f"{number:.2f} {scale} {currency}".strip()
        return "N/D"

    def _request_fundamental_data(self, ticker):
        if (
            ticker in self._fundamental_info_cache
            or ticker in self._fundamental_requested_tickers
        ):
            return
        self._fundamental_requested_tickers.add(ticker)
        self._fundamental_pending_tickers.append(ticker)
        self._start_fundamental_data_thread()

    def _start_fundamental_data_thread(self):
        if (
            self._fundamental_thread is not None
            or not self._fundamental_pending_tickers
        ):
            return
        tickers = self._fundamental_pending_tickers
        self._fundamental_pending_tickers = []
        thread = FundamentalDataThread(tickers)
        thread.data_ready.connect(self._on_fundamental_data_ready)
        thread.finished.connect(
            lambda worker=thread: self._on_fundamental_data_thread_finished(worker)
        )
        self._fundamental_thread = thread
        thread.start()

    def _on_fundamental_data_ready(self, ticker, metrics):
        self._fundamental_requested_tickers.discard(ticker)
        self._fundamental_info_cache[ticker] = metrics
        if metrics.get("error"):
            self.append_to_visor(
                f"No se pudieron consultar los fundamentales de {ticker}: {metrics['error']}"
            )
        if self._results_view == "fundamentals":
            self.refresh_fundamentals_table()

    def _on_fundamental_data_thread_finished(self, worker):
        if self._fundamental_thread is worker:
            self._fundamental_thread = None
        self._start_fundamental_data_thread()

    def refresh_fundamentals_table(self):
        if not hasattr(self, "E_Fundamentales"):
            return
        table = self.E_Fundamentales
        table.setSortingEnabled(False)
        table.setRowCount(0)
        results = sorted(
            (
                result
                for result in self.cumulative_results
                if self.analysis_show_current_results
                or int(result.get("Score", 0)) > MIN_SCORE_TO_DISPLAY
            ),
            key=lambda result: int(result.get("Score", 0)),
            reverse=True,
        )
        fields = (
            ("longName", "text"),
            ("sector", "text"),
            ("marketCap", "market_cap"),
            ("trailingPE", "ratio"),
            ("forwardPE", "ratio"),
            ("priceToBook", "ratio"),
            ("returnOnEquity", "percentage"),
            ("profitMargins", "percentage"),
            ("debtToEquity", "debt"),
            ("revenueGrowth", "percentage"),
            ("dividendYield", "percentage"),
        )
        for result in results:
            ticker = str(result.get("Ticker", "")).strip()
            if not ticker:
                continue
            metrics = self._fundamental_info_cache.get(ticker)
            row = table.rowCount()
            table.insertRow(row)

            ticker_item = QTableWidgetItem(ticker)
            ticker_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(row, 0, ticker_item)

            if metrics is None:
                rating, color = "Consultando", "#94a3b8"
                tooltip = "Consultando datos fundamentales en Yahoo Finance."
            elif metrics.get("error"):
                rating, color = "Sin datos", "#94a3b8"
                tooltip = f"No se pudieron consultar los datos: {metrics['error']}"
            else:
                rating, color, tooltip = rate_fundamentals(metrics)
            indicator = QLabel()
            indicator.setFixedSize(16, 16)
            indicator.setAlignment(Qt.AlignmentFlag.AlignCenter)
            indicator.setAccessibleName(rating)
            indicator.setToolTip(tooltip)
            indicator.setStyleSheet(
                f"background-color: {color}; border-radius: 8px; border: 1px solid #64748b;"
            )
            table.setCellWidget(row, 1, indicator)

            for column, (key, kind) in enumerate(fields, start=2):
                value = (
                    metrics.get(key) if metrics and not metrics.get("error") else None
                )
                if kind == "market_cap" and metrics is not None and value is not None:
                    value = (value, metrics.get("currency") or "")
                item = QTableWidgetItem(self._format_fundamental_value(value, kind))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                table.setItem(row, column, item)
            if metrics is None:
                self._request_fundamental_data(ticker)
        table.setSortingEnabled(True)
        self.apply_signal_filter()

    def refresh_company_cards(self):
        while (item := self._company_cards_layout.takeAt(0)) is not None:
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._company_card_widgets.clear()

        signal_filter = self.active_signal_filter()
        results = []
        for result in self.cumulative_results:
            if (
                not self.analysis_show_current_results
                and int(result.get("Score", 0)) <= MIN_SCORE_TO_DISPLAY
            ):
                continue
            signal = str(result.get("Signal", "")).upper()
            if signal_filter == "comprar" and "COMPRA" not in signal:
                continue
            if signal_filter == "vender" and "VENTA" not in signal:
                continue
            if signal_filter == "esperar" and "ESPERA" not in signal:
                continue
            results.append(result)
        results.sort(key=lambda row: int(row.get("Score", 0)), reverse=True)

        if not results:
            empty = QLabel("No hay resultados con los filtros actuales.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._company_cards_layout.addWidget(empty, 0, 0)
            return

        for index, result in enumerate(results):
            ticker = str(result.get("Ticker", "")).strip()
            if not ticker:
                continue
            card = QFrame(self._company_cards_container)
            card.setObjectName("CompanyCard")
            # Mantener una cuadrícula estable de 3 × 3, aunque cambie el
            # número de resultados. Las tarjetas extra quedan en el scroll.
            card.setFixedHeight(190)
            card.setStyleSheet(
                "QFrame#CompanyCard { background: #172033; color: #f8fafc; "
                "border: 1px solid #334155; border-radius: 10px; }"
                "QLabel { color: #f8fafc; border: 0; }"
            )
            layout = QVBoxLayout(card)
            layout.setContentsMargins(5, 4, 5, 4)
            cache_key = (ticker, self._chart_interval)
            details = self._company_info_cache.get(cache_key)
            chart = MiniPriceChart(
                details.get("history", []) if details else [], ticker, card
            )
            chart.interval = self._chart_interval
            chart.double_clicked.connect(self.open_ticker_chart)
            layout.addWidget(chart)
            if details:
                label, period = {
                    "1d": ("diarias", "1 año"),
                    "1wk": ("semanales", "5 años"),
                    "1mo": ("mensuales", "10 años"),
                }.get(self._chart_interval, ("diarias", "1 año"))
                chart.setToolTip(
                    f"{details.get('name', ticker)} · "
                    f"{details.get('market', 'Mercado no disponible')} · "
                    f"{details.get('sector', 'Sector no disponible')}\n"
                    f"Velas {label} · {period} · medias móviles 20, 50 y 200"
                )
            self._company_card_widgets[ticker] = chart
            self._company_cards_layout.addWidget(card, index // 3, index % 3)

            if cache_key not in self._company_info_cache and not any(
                thread.ticker == ticker
                and thread.interval == self._chart_interval
                and thread.isRunning()
                for thread in self._company_info_threads
            ):
                thread = CompanyInfoThread(ticker, self._chart_interval)
                thread.info_ready.connect(self._on_company_info_ready)
                thread.finished.connect(
                    lambda worker=thread: (
                        self._company_info_threads.remove(worker)
                        if worker in self._company_info_threads
                        else None
                    )
                )
                self._company_info_threads.append(thread)
                thread.start()

    def _update_company_card(self, ticker, details):
        widgets = self._company_card_widgets.get(ticker)
        if not widgets:
            return
        chart = widgets
        chart.values = details.get("history", [])
        chart.interval = details.get("interval", "1d")
        label, period = {
            "1d": ("diarias", "1 año"),
            "1wk": ("semanales", "5 años"),
            "1mo": ("mensuales", "10 años"),
        }.get(chart.interval, ("diarias", "1 año"))
        chart.setToolTip(
            f"{details.get('name', ticker)} · {details.get('market', 'Mercado no disponible')} · "
            f"{details.get('sector', 'Sector no disponible')}\n"
            f"Velas {label} · {period} · medias móviles 20, 50 y 200"
        )
        chart.update()

    def _display_company_info(self, ticker, details):
        hover = self._ticker_hover
        if not hover or hover[2] != ticker:
            return
        model = self.E_Resultados.model()
        viewport = self.E_Resultados.viewport()
        if model is None or viewport is None:
            return
        index = model.index(hover[0], hover[1])
        rect = self.E_Resultados.visualRect(index)
        self._hide_company_info_popup()
        popup = QFrame(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        popup.setObjectName("CompanyInfoPopup")
        popup.setStyleSheet(
            "QFrame#CompanyInfoPopup { background: #172033; color: #f8fafc; "
            "border: 1px solid #64748b; border-radius: 6px; }"
            "QLabel { color: #f8fafc; }"
        )
        layout = QVBoxLayout(popup)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(4)
        name = QLabel(details["name"])
        name.setStyleSheet("font-weight: bold; font-size: 13px;")
        layout.addWidget(name)
        layout.addWidget(QLabel(f"Mercado: {details['market']}"))
        layout.addWidget(QLabel(f"Sector: {details['sector']}"))
        chart = MiniPriceChart(details.get("history", []), ticker, popup)
        chart.interval = details.get("interval", self._chart_interval)
        layout.addWidget(chart)
        popup.adjustSize()
        popup.move(viewport.mapToGlobal(rect.bottomLeft()) + QPoint(0, 4))
        popup.show()
        self._company_info_popup = popup

    def _hide_company_info_popup(self):
        if self._company_info_popup is not None:
            self._company_info_popup.close()
            self._company_info_popup.deleteLater()
            self._company_info_popup = None

    def show_company_summary(self, ticker, info):
        name = info.get("longName") or info.get("shortName")
        heading = f"{name} ({ticker})" if name and name != ticker else ticker
        sector = info.get("sector") or "No disponible"
        industry = info.get("industry") or "No disponible"
        description = shorten(
            info.get("longBusinessSummary") or "", width=450, placeholder="…"
        )
        self.company_summary.setPlainText(
            f"{heading}\nSector: {sector}\nIndustria: {industry}\n\n"
            f"{description or 'Descripción de la actividad no disponible.'}"
        )
        self.company_summary.show()

    def append_to_visor(self, message):
        current = self.E_Visor_model.stringList()
        current.append(message)
        self.E_Visor_model.setStringList(current)
        self.E_Visor.scrollToBottom()

    def clear_visor(self):
        self.E_Visor_model.setStringList([])

    def on_b_lista(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Seleccionar Archivos de Tickers",
            "",
            "Archivos TXT (*.txt)",
        )
        if not file_paths:
            return

        self.E_Lista_model.setStringList(file_paths)
        self.append_to_visor(f"Archivos seleccionados: {len(file_paths)}")

        tickers = self._load_list_tickers(file_paths, log_files=True)
        if not tickers:
            QMessageBox.warning(
                self,
                "Advertencia",
                "No se encontraron tickers en los archivos seleccionados.",
            )
            return

        self._set_loop_source("files", file_paths)
        self.current_tickers = tickers
        self.clear_ticker_input()
        self.append_to_visor("Lista cargada. Elige Subidas, Bajadas o Analizar.")

    def start_selected_analysis(self, mode):
        if self.analysis_thread and self.analysis_thread.isRunning():
            QMessageBox.warning(
                self,
                "Proceso en curso",
                "Ya hay un análisis en curso. Cancela antes de iniciar otro.",
            )
            return
        tickers = list(self.current_tickers) or self.parse_tickers_from_model()
        if not tickers:
            QMessageBox.warning(
                self,
                "Sin tickers",
                "Selecciona una lista o introduce tickers antes de analizar.",
            )
            return
        self.current_tickers = tickers
        self.analysis_mode = mode
        self.start_analysis(tickers, clear_results=False)

    def get_selected_tracker(self):
        ticker_input = self.E_Ticker
        if isinstance(ticker_input, QListView):
            selection = ticker_input.selectionModel()
            selected_indexes = selection.selectedIndexes() if selection is not None else []
            if selected_indexes:
                return selected_indexes[0].data()
            if self.E_Ticker_model and self.E_Ticker_model.rowCount() > 0:
                return self.E_Ticker_model.data(
                    self.E_Ticker_model.index(0, 0),
                    Qt.ItemDataRole.DisplayRole,
                )
            return None

        text = ticker_input.toPlainText().strip()
        return text.splitlines()[0].strip() if text else None

    def parse_tickers_from_model(self):
        """Devuelve los tickers normalizados en el orden de entrada."""
        # Extrae y normaliza tickers desde el modelo editable de E_Ticker
        combined = []
        if self.E_Ticker_model is not None:
            raw_items = [
                self.E_Ticker_model.data(
                    self.E_Ticker_model.index(i, 0),
                    Qt.ItemDataRole.DisplayRole,
                )
                for i in range(self.E_Ticker_model.rowCount())
            ]
            iterator = raw_items
        elif isinstance(self.E_Ticker, QTextEdit):
            iterator = self.E_Ticker.toPlainText().splitlines()
        else:
            iterator = []

        for it in iterator:
            if it is None:
                continue
            # dividir por comas, punto y coma
            parts = [p.strip() for p in str(it).replace(";", ",").split(",")]
            for p in parts:
                if not p:
                    continue
                original = p.strip().upper()
                if original.startswith("###"):
                    continue
                p = normalize_ticker(original)
                if p:
                    ORIGINAL_TICKER_MAP.setdefault(p, original)
                    combined.append(p)

        # eliminar duplicados preservando orden
        seen = set()
        result = []
        for t in combined:
            if t not in seen:
                seen.add(t)
                result.append(t)
        return result

    def on_b_analizar(self):
        if self.analysis_thread and self.analysis_thread.isRunning():
            QMessageBox.warning(
                self,
                "Proceso en curso",
                "Ya hay un análisis en curso. Cancela antes de iniciar otro.",
            )
            return

        tickers = self.parse_tickers_from_model()
        if not tickers:
            QMessageBox.warning(
                self, "Sin tickers", "No hay tickers en E_Ticker para analizar."
            )
            return

        self.append_to_visor(f"Iniciando análisis para {len(tickers)} tickers...")
        self.clear_ticker_input()
        self.start_analysis(
            tickers,
            clear_results=False,
            show_current_results=len(tickers) == 1,
        )

    def start_analysis(
        self,
        tickers,
        clear_results=False,
        loop_cycle=False,
        show_current_results=False,
    ):
        self._stop_loop_timer()
        self.current_tickers = list(tickers)
        self.analysis_clear_results = clear_results
        self.analysis_is_loop_cycle = loop_cycle
        self.analysis_show_current_results = show_current_results
        if show_current_results:
            self.analysis_mode = "normal"
            self.G_Analisis.setTitle("Análisis")
        else:
            self.G_Analisis.setTitle(
                {
                    "high": "Grandes Subidas",
                    "low": "Grandes Bajadas",
                    "normal": "Empresas Analizadas",
                }[self.analysis_mode]
            )
        self.company_summary.clear()
        self.company_summary.hide()
        for button in self.signal_filter_group.buttons():
            button.setEnabled(not show_current_results)
            if button.property("signalFilter") == self.active_signal_filter():
                button.setChecked(True)
        self.cumulative_results = []
        self.set_table_headers([])
        if show_current_results:
            self.set_results_view("analysis")
        elif self._results_view == "fundamentals":
            self.refresh_fundamentals_table()
        elif self._results_view == "graphs":
            self.refresh_company_cards()
        self.append_to_visor("Iniciando análisis...")

        self.B_Lista.setEnabled(False)
        self.B_Carpeta.setEnabled(False)
        self.B_Ticker.setEnabled(False)
        self.B_Cancelar.setEnabled(True)
        self.B_Reiniciar.setEnabled(False)

        self.analysis_thread = AnalysisThread(
            self.current_tickers,
            self.analysis_mode,
            include_company_profile=show_current_results,
        )
        self.analysis_thread.company_profile_ready.connect(self.show_company_summary)
        self.analysis_thread.progress.connect(self.append_to_visor)
        self.analysis_thread.result_ready.connect(self.on_analysis_result)
        self.analysis_thread.finished.connect(self.on_analysis_finished)
        self.analysis_thread.error.connect(self.on_analysis_error)
        self.analysis_thread.start()

    def on_e_ticker_edited(self, *args, **kwargs):  # pylint: disable=W0613
        # Si el cambio fue programático, no borramos E_Lista
        if getattr(self, "_suppress_e_ticker_edit_signal", False):
            return
        self._enforce_e_ticker_single_uppercase_line()
        try:
            # Limpiar E_Lista (archivo seleccionado)
            if self.E_Lista_model is not None:
                self.E_Lista_model.setStringList([])
            self._set_loop_source(None, None)
            self._stop_loop_timer()
            # Limpiar visor y otras ventanas de texto
            try:
                self.clear_visor()
            except (AttributeError, TypeError, RuntimeError):
                pass
        except (AttributeError, TypeError, RuntimeError, ValueError):
            pass

    def on_result_double_clicked(self, row, _column):
        """Abre el gráfico del ticker en la tabla que recibió el doble clic."""
        sender = self.sender()
        table = sender if isinstance(sender, QTableWidget) else self.E_Resultados
        for col in range(table.columnCount()):
            header_item = table.horizontalHeaderItem(col)
            if header_item and header_item.text() == "Ticker":
                item = table.item(row, col)
                if item is not None and (ticker := item.text().strip()):
                    self.open_ticker_chart(ticker)
                return

    def open_ticker_chart(self, ticker):
        ticker = str(ticker).strip()
        if not ticker:
            return
        tv_symbol = build_tradingview_symbol(ticker)

        if QWebEngineView is None:
            self.append_to_visor(
                "Falta el paquete 'PyQt6-WebEngine' para mostrar el gráfico embebido "
                "(instálalo con: pip install PyQt6-WebEngine). Abriendo en el navegador..."
            )
            url = QUrl(f"https://es.tradingview.com/chart/?symbol={tv_symbol}")
            if not QDesktopServices.openUrl(url):
                self.append_to_visor(f"No se pudo abrir TradingView para {ticker}.")
            return

        dialog = ChartDialog(ticker, tv_symbol, parent=self)
        dialog.show()
        # Mantener referencia para que la ventana no sea recolectada por el GC
        self._open_chart_dialogs = getattr(self, "_open_chart_dialogs", [])
        self._open_chart_dialogs.append(dialog)

    def on_analysis_result(self, result):
        if self.analysis_mode == "high" and result.get("Máximo semanas") != "SI":
            return
        if self.analysis_mode == "low" and result.get("Mínimo semanas") != "SI":
            return
        self.cumulative_results.append(result)
        self._add_result_to_table(result)
        if self._results_view == "graphs":
            self.refresh_company_cards()
        elif self._results_view == "fundamentals":
            self.refresh_fundamentals_table()

    def _add_result_to_table(self, result):
        if (
            not self.analysis_show_current_results
            and self.analysis_mode == "normal"
            and int(result.get("Score", 0)) <= MIN_SCORE_TO_DISPLAY
        ):
            return

        if self.E_Resultados.columnCount() == 0:
            self.set_table_headers(DEFAULT_RESULT_HEADERS)

        # Los resultados pueden incluir campos auxiliares (por ejemplo,
        # Máximo/Mínimo de semanas) que no se muestran como columnas. Leer
        # siempre cada celda por el nombre del encabezado evita desplazar
        # los valores cuando cambia el orden o el contenido del diccionario.
        columns = [
            header.text() if (header := self.E_Resultados.horizontalHeaderItem(col)) else ""
            for col in range(self.E_Resultados.columnCount())
        ]

        self.E_Resultados.setSortingEnabled(False)
        row_idx = self.E_Resultados.rowCount()
        self.E_Resultados.insertRow(row_idx)
        numeric_columns = {
            "Precio",
            "Score",
            "RSI",
            "RSI Vol.",
            "Momentum",
            "MACD",
            "PER",
            "ADX",
            "VWMA",
            "Riesgo %",
            "Beta",
            "Dif. %",
            "Vol Relativo",
        }
        for col_idx, header in enumerate(columns):
            value = result.get(header, "")
            display_value = str(value)
            if header == "Fecha":
                display_value = display_value.split()[0]
            item = QTableWidgetItem(display_value)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if header in numeric_columns:
                item.setData(Qt.ItemDataRole.EditRole, value)
            self._style_result_item(item, header, value)
            self.E_Resultados.setItem(row_idx, col_idx, item)
        self.E_Resultados.setSortingEnabled(True)
        if "Score" in columns:
            self.E_Resultados.sortItems(
                columns.index("Score"), Qt.SortOrder.DescendingOrder
            )
        self.apply_signal_filter()

    def active_signal_filter(self):
        return "todas" if self.analysis_show_current_results else self.signal_filter_value

    def apply_signal_filter(self, *_args):
        if not hasattr(self, "signal_filter_value") or not hasattr(
            self, "E_Resultados"
        ):
            return
        selected = self.active_signal_filter()
        signal_by_ticker = {
            str(result.get("Ticker", "")).strip(): str(result.get("Signal", "")).upper()
            for result in self.cumulative_results
        }
        for table in (self.E_Resultados, getattr(self, "E_Fundamentales", None)):
            if table is None:
                continue
            signal_col = next(
                (
                    col
                    for col in range(table.columnCount())
                    if (header := table.horizontalHeaderItem(col))
                    and header.text().strip().lower() in {"signal", "señal"}
                ),
                None,
            )
            ticker_col = next(
                (
                    col
                    for col in range(table.columnCount())
                    if (header := table.horizontalHeaderItem(col))
                    and header.text().strip().lower() == "ticker"
                ),
                None,
            )
            for row in range(table.rowCount()):
                item = table.item(row, signal_col) if signal_col is not None else None
                if item:
                    signal = item.text().strip().upper()
                else:
                    ticker_item = (
                        table.item(row, ticker_col) if ticker_col is not None else None
                    )
                    signal = (
                        signal_by_ticker.get(ticker_item.text().strip(), "")
                        if ticker_item
                        else ""
                    )
                matches = (
                    selected == "todas"
                    or (selected == "comprar" and "COMPRA" in signal)
                    or (selected == "vender" and "VENTA" in signal)
                    or (selected == "esperar" and "ESPERA" in signal)
                )
                table.setRowHidden(row, not matches)

    def set_signal_filter(self, selected):
        self.signal_filter_value = selected
        self.apply_signal_filter()
        if self._results_view == "graphs":
            self.refresh_company_cards()

    def _style_result_item(self, item, header, value):
        text = str(value).upper()

        if header == "Score":
            try:
                score = int(value)
            except (TypeError, ValueError):
                return
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            if score >= 80:
                item.setBackground(QBrush(QColor("#dff3e6")))
                item.setForeground(QBrush(QColor("#17633a")))
            else:
                item.setBackground(QBrush(QColor("#fff1d6")))
                item.setForeground(QBrush(QColor("#7a4b00")))
            return

        if header == "Signal":
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            if "COMPRA" in text:
                item.setBackground(QBrush(QColor("#e1f4eb")))
                item.setForeground(QBrush(QColor("#15613a")))
            elif "VENTA" in text:
                item.setBackground(QBrush(QColor("#f8e1e1")))
                item.setForeground(QBrush(QColor("#8a2f2f")))
            else:
                item.setBackground(QBrush(QColor("#eef3f7")))
                item.setForeground(QBrush(QColor("#4a5b66")))
            return

        if header in {"Flow", "Smart Money"}:
            if any(word in text for word in ("COMPRANDO", "ACUMULANDO")):
                item.setForeground(QBrush(QColor("#17633a")))
            elif any(word in text for word in ("VENDIENDO", "DISTRIBUYENDO")):
                item.setForeground(QBrush(QColor("#8a2f2f")))

    def on_analysis_finished(self, results):
        was_loop_cycle = bool(
            self.analysis_is_loop_cycle and self.C_Tiempo.isChecked()
        )
        if self.analysis_mode == "high":
            results = [row for row in results if row.get("Máximo semanas") == "SI"]
        elif self.analysis_mode == "low":
            results = [row for row in results if row.get("Mínimo semanas") == "SI"]
        self.append_to_visor("Análisis finalizado.")
        self.B_Lista.setEnabled(True)
        self.B_Carpeta.setEnabled(True)
        self.B_Ticker.setEnabled(True)
        self.B_Cancelar.setEnabled(False)
        self.B_Reiniciar.setEnabled(bool(self.current_tickers))
        self._schedule_next_timed_analysis()

        self.analysis_is_loop_cycle = False

        try:
            failed_tickers = getattr(self.analysis_thread, "failed_tickers", [])
            failed_path, failed_count = export_unanalyzed_tickers(failed_tickers)
            self.append_to_visor(
                f"Valores no analizados: {failed_count} -> {failed_path}"
            )
        except (OSError, TypeError, ValueError) as exc:
            self.append_to_visor(f"Error creando {FAILED_TICKERS_FILE}: {exc}")

        result_keys = {
            (row.get("Ticker"), row.get("Fecha")) for row in self.cumulative_results
        }
        for row in results:
            key = (row.get("Ticker"), row.get("Fecha"))
            if key not in result_keys:
                self.cumulative_results.append(row)
                self._add_result_to_table(row)
                result_keys.add(key)

        if not results and not self.cumulative_results:
            if self.analysis_mode == "high":
                self.append_to_visor(
                    f"No se encontraron empresas en máximos de las últimas {MIN_MAX_WEEKS} semanas."
                )
            elif self.analysis_mode == "low":
                self.append_to_visor(
                    f"No se encontraron empresas en mínimos de las últimas {MIN_MAX_WEEKS} semanas."
                )
            else:
                self.append_to_visor("No se generaron resultados.")
            return

        if not self.cumulative_results:
            self.append_to_visor("No hay resultados para mostrar.")
            return

        sorted_results = sorted(
            self.cumulative_results,
            key=lambda row: int(row.get("Score", 0)),
            reverse=True,
        )
        self.cumulative_results = sorted_results

        if was_loop_cycle:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            try:
                path, count, skipped = export_tradingview_watchlist(
                    sorted_results, f"Loop_{stamp}.txt", buys_only=True
                )
                if path:
                    self.append_to_visor(
                        f"Lista TradingView del loop: {count} compras -> {path}"
                    )
                else:
                    self.append_to_visor("Loop: no hay compras exportables a TradingView.")
                if skipped:
                    self.append_to_visor(f"Sin bolsa identificada: {', '.join(skipped)}")
            except (OSError, TypeError, ValueError) as exc:
                self.append_to_visor(f"Error creando lista TradingView del loop: {exc}")

        if self.E_Resultados.rowCount() == 0:
            self.append_to_visor(
                f"No hay resultados con Score superior a {MIN_SCORE_TO_DISPLAY}."
            )

        high_score_results = [
            row
            for row in sorted_results
            if int(row.get("Score", 0)) > MIN_SCORE_TO_DISPLAY
        ]
        try:
            email_sent, email_message = send_high_score_email(high_score_results)
            self.append_to_visor(email_message)
            if not email_sent and high_score_results:
                self.append_to_visor(
                    "Configura PYTRADER_SMTP_HOST, PYTRADER_SMTP_USER y "
                    "PYTRADER_SMTP_PASSWORD para activar el envio automatico."
                )
        except Exception as exc:
            self.append_to_visor(f"Error enviando correo: {exc}")

    def on_b_generar_lista(self):
        """Exporta los resultados que permanecen visibles con el filtro actual."""
        columns = {
            header.text().strip().lower(): col
            for col in range(self.E_Resultados.columnCount())
            if (header := self.E_Resultados.horizontalHeaderItem(col)) is not None
        }
        ticker_column = columns.get("ticker")
        signal_column = columns.get("signal", columns.get("señal"))
        if ticker_column is None:
            self.append_to_visor("No se encontró la columna Ticker.")
            return
        if signal_column is None:
            self.append_to_visor("No se encontró la columna Signal/Señal.")
            return

        # Leer ticker y señal de la misma fila visible para respetar exactamente
        # el filtro y los valores que muestra la tabla (incluido su orden actual).
        visible_results = []
        for row_idx in range(self.E_Resultados.rowCount()):
            if self.E_Resultados.isRowHidden(row_idx):
                continue
            ticker_item = self.E_Resultados.item(row_idx, ticker_column)
            signal_item = self.E_Resultados.item(row_idx, signal_column)
            ticker = ticker_item.text().strip() if ticker_item else ""
            signal = signal_item.text().strip() if signal_item else ""
            if ticker and signal:
                visible_results.append({"Ticker": ticker, "Signal": signal})
        if not visible_results:
            self.append_to_visor("No hay resultados visibles para exportar.")
            return
        try:
            tv_file, count, skipped = export_tradingview_watchlist(
                visible_results, "Mi_Screener.txt"
            )
            if tv_file:
                self.append_to_visor(
                    f"Lista TradingView exportada ({count} valores visibles): {tv_file}"
                )
            else:
                self.append_to_visor("No hay símbolos exportables a TradingView.")
            if skipped:
                self.append_to_visor(f"Sin bolsa identificada: {', '.join(skipped)}")
        except (OSError, TypeError, ValueError) as exc:
            self.append_to_visor(f"Error exportando lista .txt: {exc}")

    def on_analysis_error(self, message):
        self.append_to_visor(message)

    def on_e_tiempo_edited(self):
        if getattr(self, "_suppress_e_tiempo_edit_signal", False):
            return
        self._enforce_e_tiempo_numbers()
        if self.C_Tiempo.isChecked() and not (
            self.analysis_thread and self.analysis_thread.isRunning()
        ):
            self._schedule_next_timed_analysis()
        self.update_lcd_reloj()

    def on_c_tiempo_toggled(self, checked):
        if not checked:
            self._stop_loop_timer()
            self.update_lcd_reloj()
            self.append_to_visor("Loop desactivado.")
            return

        if not self._is_loop_time_allowed():
            QMessageBox.warning(
                self,
                "Loop fuera de horario",
                f"El loop solo puede activarse entre las "
                f"{time_to_text(LOOP_ACTIVE_START)} y las {time_to_text(LOOP_ACTIVE_END)}.",
            )
            self.C_Tiempo.setChecked(False)
            return

        if not self._get_loop_minutes(show_warning=True):
            self.C_Tiempo.setChecked(False)
            return

        if not self.loop_source_type or not self.loop_source_path:
            self.append_to_visor("Loop listo (15 min): selecciona una lista o carpeta.")
            return

        self._loop_market_close_handled = False
        self.append_to_visor("Loop activado.")
        if not (self.analysis_thread and self.analysis_thread.isRunning()):
            self._schedule_next_timed_analysis()
        self.update_lcd_reloj()

    def on_loop_timer_timeout(self):
        self.update_lcd_reloj()
        if not self.C_Tiempo.isChecked():
            return
        if not self._is_loop_time_allowed():
            self._stop_loop_for_market_close()
            return
        if self.analysis_thread and self.analysis_thread.isRunning():
            self._schedule_next_timed_analysis()
            return

        tickers = self._load_loop_tickers()
        if not tickers:
            self.C_Tiempo.setChecked(False)
            return

        self.current_tickers = tickers
        self.start_analysis(tickers, loop_cycle=True)

    def on_b_carpeta(self):
        folder_path = QFileDialog.getExistingDirectory(
            self, "Seleccionar carpeta de listas"
        )
        if not folder_path:
            return

        txt_files = sorted(Path(folder_path).glob("*.txt"))
        if not txt_files:
            QMessageBox.warning(
                self,
                "Advertencia",
                "No se encontraron archivos .txt en la carpeta seleccionada.",
            )
            return

        self.E_Lista_model.setStringList([folder_path])
        self.append_to_visor(f"Carpeta seleccionada: {folder_path}")

        unique_tickers = self._load_folder_tickers(folder_path, log_files=True)

        if not unique_tickers:
            QMessageBox.warning(
                self,
                "Advertencia",
                "No se encontraron tickers válidos en las listas de la carpeta.",
            )
            return

        self._set_loop_source("folder", folder_path)
        self.current_tickers = unique_tickers
        self.clear_ticker_input()
        self.append_to_visor("Lista cargada. Elige Subidas, Bajadas o Analizar.")

    def on_b_clear_results(self):
        self.company_summary.clear()
        self.company_summary.hide()
        self.cumulative_results = []
        self.set_table_headers([])
        self.append_to_visor("Ventana de resultados borrada.")

    def on_b_cancelar(self):
        if self.analysis_thread and self.analysis_thread.isRunning():
            self.analysis_thread.request_stop()
            self.append_to_visor("Cancelando análisis...")
            self.B_Cancelar.setEnabled(False)

    def on_b_reiniciar(self):
        if self.analysis_thread and self.analysis_thread.isRunning():
            return
        if not self.current_tickers:
            return

        tickers = list(self.current_tickers)
        self.append_to_visor("Reiniciando análisis desde el principio...")
        self.start_analysis(
            tickers,
            clear_results=True,
            show_current_results=self.analysis_show_current_results and not self.loop_source_type,
        )


if __name__ == "__main__":
    app = QApplication(sys.argv)
    main_window = MainWindow()
    main_window.show()
    sys.exit(app.exec())
