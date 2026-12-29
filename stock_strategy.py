import re
from math import isfinite
from dataclasses import dataclass

import pandas as pd

from hm_scanner import BREAKOUT_SESSIONS, SMA_FAST_SESSIONS, compute_price_smas, wilder_rsi

ATR_PERIOD = 14
RSI_PERIOD = 14
STOP_ATR_MULTIPLE = 2
TARGET_R_MULTIPLE = 2
EVENT_COLUMNS = ["Session", "Signal", "Close", "Reason", "Stop", "Target"]
TRADE_COLUMNS = [
    "Entry date", "Exit date", "Exit type", "Entry", "Exit", "Stop", "Target",
    "P/L", "Return", "Entry signal", "Exit reason",
]
STOP_EXIT = "Stop loss"
TARGET_EXIT = "Target"
SIGNAL_EXIT = "Signal exit"


@dataclass(frozen=True)
class TradePlan:
    session: pd.Timestamp
    entry: float
    stop: float
    target: float
    reason: str


@dataclass
class StockAnalysis:
    signal: str
    reason: str
    plan: TradePlan | None
    events: pd.DataFrame
    closed_trades: pd.DataFrame


def parse_nse_symbol(value):
    symbol = value.strip().upper().removesuffix(".NS")
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9&_-]{0,29}", symbol):
        raise ValueError("Enter an NSE symbol such as RELIANCE or M&M.")
    return f"{symbol}.NS"


def completed_daily_cutoff(as_of):
    local_time = as_of.tz_convert("Asia/Kolkata")
    cutoff = local_time.normalize()
    if local_time.hour >= 16:
        cutoff += pd.DateOffset(days=1)
    return cutoff.tz_localize(None)


def completed_daily_history(history, as_of, *, required_columns=("High", "Low", "Close", "Volume")):
    sessions = history.index
    if sessions.tz is not None:
        sessions = sessions.tz_convert("Asia/Kolkata").tz_localize(None)
    completed = history.loc[sessions < completed_daily_cutoff(as_of)]
    completed = completed.dropna(subset=list(required_columns)).sort_index()
    return completed.loc[~completed.index.duplicated(keep="last")]


def sector_performance(market, sectors, as_of, *, quotes=None):
    closes = _sector_close_series(market.prices, completed_daily_cutoff(as_of))
    dates = sorted({date for series in closes.values() for date in series.index})
    if len(dates) < 2:
        return None, None, pd.DataFrame(), pd.DataFrame()

    previous, session = dates[-2:]
    today = as_of.tz_convert("Asia/Kolkata").tz_localize(None).normalize()
    stocks = pd.DataFrame()
    if quotes is not None and today > session and quotes.timestamp.tz_localize(None).normalize() == today:
        current = quotes.prices.loc[quotes.prices.index.isin(sectors)]
        stocks = _sector_changes(current.itertuples(name=None), sectors)
        if not stocks.empty:
            previous, session = session, today
    if stocks.empty:
        stocks = _sector_stock_moves(closes, sectors, previous, session)
    if stocks.empty:
        return previous, session, pd.DataFrame(), stocks

    summary = stocks.groupby("Sector", as_index=False).agg(
        **{"Average move (%)": ("Change", "mean"), "Stocks": ("Change", "size"),
           "Up": ("Up", "sum"), "Down": ("Down", "sum")},
    )
    move = summary["Average move (%)"].round(2)
    summary["Direction"] = "Flat"
    summary.loc[move > 0, "Direction"] = "Green"
    summary.loc[move < 0, "Direction"] = "Red"
    return previous, session, summary, stocks


def _sector_close_series(prices, cutoff):
    closes = {}
    for symbol, history in prices.items():
        if "Close" not in history:
            continue
        close = history["Close"].dropna().sort_index()
        if close.index.tz is not None:
            close.index = close.index.tz_convert("Asia/Kolkata").tz_localize(None)
        close.index = close.index.normalize()
        close = close.loc[(close.index < cutoff) & ~close.index.duplicated(keep="last")]
        closes[symbol] = close.tail(2)
    return closes


def _sector_stock_moves(closes, sectors, previous, session):
    pairs = (
        (symbol, series.loc[previous], series.loc[session]) for symbol, series in closes.items()
        if previous in series.index and session in series.index
    )
    return _sector_changes(pairs, sectors)


def _sector_changes(pairs, sectors):
    rows = []
    for symbol, before, after in pairs:
        if not (isfinite(before) and isfinite(after) and before > 0 and after > 0):
            continue
        rows.append({
            "Sector": sectors.get(symbol, "Unclassified"),
            "Symbol": symbol.removesuffix(".NS"),
            "Change": 100 * (after / before - 1),
            "Up": int(after > before),
            "Down": int(after < before),
        })
    return pd.DataFrame(rows)


def average_true_range(history):
    previous_close = history["Close"].shift()
    true_range = pd.concat([
        history["High"] - history["Low"],
        (history["High"] - previous_close).abs(),
        (history["Low"] - previous_close).abs(),
    ], axis=1).max(axis=1)
    if len(true_range) < ATR_PERIOD:
        return true_range.rolling(ATR_PERIOD).mean()
    seeded = true_range.iloc[ATR_PERIOD - 1:].copy()
    seeded.iloc[0] = true_range.iloc[:ATR_PERIOD].mean()
    return seeded.ewm(alpha=1 / ATR_PERIOD, adjust=False).mean().reindex(history.index)


def long_atr_levels(entry, signal_atr, stop_atr, target_r):
    risk = stop_atr * signal_atr
    stop = entry - risk
    if not 0 < stop < entry:
        return None
    return stop, entry + target_r * risk


def analyze_stock(history):
    events = []
    trades = []
    if len(history) < SMA_FAST_SESSIONS:
        return StockAnalysis(
            "Insufficient history", f"At least {SMA_FAST_SESSIONS} completed sessions are needed.",
            None, pd.DataFrame(columns=EVENT_COLUMNS), pd.DataFrame(columns=TRADE_COLUMNS),
        )

    close = history["Close"]
    fast, slow = compute_price_smas(close)
    rsi = wilder_rsi(close, RSI_PERIOD)
    atr = average_true_range(history)
    prior_high = history["High"].shift().rolling(BREAKOUT_SESSIONS).max()
    prior_low = history["Low"].shift().rolling(BREAKOUT_SESSIONS).min()
    high_volume = history["Volume"] > history["Volume"].shift().rolling(BREAKOUT_SESSIONS).mean()

    patterns = pd.DataFrame({
        "20-day breakout on higher volume": (close > prior_high) & high_volume,
        "50/200-day bullish crossover": (fast.shift() <= slow.shift()) & (fast > slow),
        "RSI 14 crossed above 50": (rsi.shift() <= 50) & (rsi > 50),
        "20-day breakdown on higher volume": (close < prior_low) & high_volume,
        "50/200-day bearish crossover": (fast.shift() >= slow.shift()) & (fast < slow),
        "RSI 14 crossed below 50": (rsi.shift() >= 50) & (rsi < 50),
    })
    bullish_patterns = patterns.columns[:3]
    bearish_patterns = patterns.columns[3:]
    plan = None
    for i in range(SMA_FAST_SESSIONS - 1, len(history)):
        session = history.index[i]
        price = float(close.iloc[i])
        hits = patterns.iloc[i]
        bullish = " · ".join(name for name in bullish_patterns if hits[name])
        bearish = " · ".join(name for name in bearish_patterns if hits[name])

        if plan is not None:
            if price <= plan.stop:
                exit_type, reason = STOP_EXIT, "Close at or below the stop"
            elif price >= plan.target:
                exit_type, reason = TARGET_EXIT, "Close at or above the target"
            elif bearish:
                exit_type, reason = SIGNAL_EXIT, bearish
            elif price < fast.iloc[i]:
                exit_type, reason = SIGNAL_EXIT, "Close below the 50-day SMA"
            else:
                signal, reason = "Hold", "An open model position has no exit trigger."
                continue
            signal = "Sell / Exit"
            trades.append({
                "Entry date": plan.session,
                "Exit date": session,
                "Exit type": exit_type,
                "Entry": plan.entry,
                "Exit": price,
                "Stop": plan.stop,
                "Target": plan.target,
                "P/L": price - plan.entry,
                "Return": price / plan.entry - 1,
                "Entry signal": plan.reason,
                "Exit reason": reason,
            })
        elif bearish and bullish:
            signal, reason = "Wait", f"Conflicting patterns · {bullish} · {bearish}"
            continue
        elif bearish:
            signal, reason = "Bearish watch", bearish
        elif bullish and price > fast.iloc[i] and 0 < STOP_ATR_MULTIPLE * atr.iloc[i] < price:
            risk = STOP_ATR_MULTIPLE * float(atr.iloc[i])
            plan = TradePlan(session, price, price - risk, price + TARGET_R_MULTIPLE * risk, bullish)
            signal, reason = "Buy setup", bullish
        else:
            signal = "Wait"
            reason = "No entry met the trend and risk rules." if bullish else "No new entry or exit signal."
            continue

        events.append({
            "Session": session,
            "Signal": signal,
            "Close": price,
            "Reason": reason,
            "Stop": plan.stop if plan else None,
            "Target": plan.target if plan else None,
        })
        if signal == "Sell / Exit":
            plan = None

    return StockAnalysis(
        signal, reason, plan, pd.DataFrame(events, columns=EVENT_COLUMNS),
        pd.DataFrame(trades, columns=TRADE_COLUMNS),
    )
