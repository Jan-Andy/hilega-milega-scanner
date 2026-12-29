import re
from dataclasses import dataclass
from math import isfinite

import pandas as pd

from hm_scanner import (
    BREAKOUT_SESSIONS,
    MIN_PRICE,
    MIN_VOLUME,
    SMA_FAST_SESSIONS,
    breakout_reference,
    compute_hm,
    compute_price_smas,
    wilder_rsi,
)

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


@dataclass(frozen=True)
class WatchlistLevels:
    session: pd.Timestamp
    bullish: bool
    low: float
    high: float
    invalidation: float
    target: float


@dataclass
class MorningWatchlist:
    session: pd.Timestamp | None
    checked: int
    bullish: pd.DataFrame
    bearish: pd.DataFrame
    levels: dict[str, WatchlistLevels]


def morning_watchlist(market, as_of, *, quotes=None):
    completed = {}
    required = ("High", "Low", "Close", "Volume")
    today = as_of.tz_convert("Asia/Kolkata").tz_localize(None).normalize()
    for symbol, history in market.prices.items():
        if not set(required).issubset(history.columns):
            continue
        if history.index.tz is not None:
            history = history.tz_convert("Asia/Kolkata").tz_localize(None)
        daily = completed_daily_history(history, as_of, required_columns=required)
        if not daily.empty:
            completed[symbol] = daily

    session = max((daily.index[-1].normalize() for daily in completed.values()), default=None)
    rows = {"Bullish": [], "Bearish": []}
    levels = {}
    checked = 0
    for symbol, daily in completed.items():
        if daily.index[-1].normalize() != session:
            continue
        reference = breakout_reference(daily)
        if reference is None:
            continue
        high, average_volume = reference
        low = daily["Low"].iloc[-BREAKOUT_SESSIONS - 1:-1].min()
        close = daily["Close"].iloc[-1]
        volume = daily["Volume"].iloc[-1]
        checked += 1
        if close < MIN_PRICE or volume < MIN_VOLUME or not 0 < average_volume < volume:
            continue
        if close > high > 0:
            side, level = "Bullish", high
        elif 0 < close < low:
            side, level = "Bearish", low
        else:
            continue
        price_session = session
        latest_price = close
        if quotes is not None and symbol in quotes.prices:
            newer = quotes.prices[symbol]["Close"].dropna().sort_index()
            if newer.index.tz is not None:
                newer.index = newer.index.tz_convert("Asia/Kolkata").tz_localize(None)
            dates = newer.index.normalize()
            newer = newer.loc[(dates > session) & (dates <= today)]
            if not newer.empty:
                latest_price = newer.iloc[-1]
                price_session = newer.index[-1].normalize()
        position = "At"
        if latest_price > level:
            position = "Above"
        elif latest_price < level:
            position = "Below"
        bullish = side == "Bullish"
        level_type = "breakout" if bullish else "breakdown"
        atr = average_true_range(daily).iloc[-1]
        entry_edge, invalidation, target = _watchlist_trade_reference(level, atr, bullish=bullish)
        stock = symbol.removesuffix(".NS")
        price_range = "Unavailable"
        if isfinite(entry_edge):
            low, high = sorted((level, entry_edge))
            levels[stock] = WatchlistLevels(session, bullish, low, high, invalidation, target)
            price_range = f"₹{low:,.2f}–₹{high:,.2f}"
        rows[side].append({
            "Symbol": stock,
            "Signal close": close,
            "20-session level": level,
            "Beyond level (%)": 100 * abs(close - level) / level,
            "Relative volume": volume / average_volume,
            "Latest price": latest_price,
            "Status": f"{position} {level_type}",
            "Reference range": price_range,
            "Range status": _watchlist_range_status(
                latest_price, level, entry_edge, invalidation, target, bullish=bullish,
            ),
            "Exit invalidation": invalidation,
            "Exit target": target,
            "Price session": price_session,
        })

    bullish = _rank_watchlist(rows["Bullish"])
    bearish = _rank_watchlist(rows["Bearish"])
    return MorningWatchlist(session, checked, bullish, bearish, levels)


def _watchlist_trade_reference(level, atr, *, bullish):
    direction = 1 if bullish else -1
    entry_edge = level + direction * 0.5 * atr
    invalidation = level - direction * atr
    risk = abs(entry_edge - invalidation)
    target = entry_edge + direction * 2 * risk
    if not isfinite(atr) or atr <= 0 or min(entry_edge, invalidation, target) <= 0:
        return (float("nan"),) * 3
    return entry_edge, invalidation, target


def _watchlist_range_status(price, level, entry_edge, invalidation, target, *, bullish):
    if not isfinite(price) or price <= 0:
        return "Price unavailable"
    if not isfinite(entry_edge):
        return "Range unavailable"

    # Match the displayed rupee levels and compare in the direction of the setup.
    direction = 1 if bullish else -1
    price, level, entry_edge, invalidation, target = (
        direction * round(value, 2) for value in (price, level, entry_edge, invalidation, target)
    )
    if price >= target:
        return "Target reached"
    if price <= invalidation:
        return "Invalidation reached"

    side = "buy" if bullish else "sell"
    if price > entry_edge:
        return f"Past {side} range"
    if price >= level:
        return f"Inside {side} range"
    return "Below buy range" if bullish else "Above sell range"


@dataclass(frozen=True)
class WatchlistHit:
    kind: str
    session: pd.Timestamp
    price: float


def watchlist_hits(history, levels):
    history = history.sort_index()
    sessions = history.index
    if sessions.tz is not None:
        sessions = sessions.tz_convert("Asia/Kolkata").tz_localize(None)
    bars = history.loc[sessions.normalize() > levels.session]
    close = bars["Close"]
    low = bars.get("Low", close).fillna(close).round(2)
    high = bars.get("High", close).fillna(close).round(2)
    opening = bars.get("Open", close).fillna(close)

    in_range = high.ge(round(levels.low, 2)) & low.le(round(levels.high, 2))
    target = round(levels.target, 2)
    invalidation = round(levels.invalidation, 2)
    target_hit = high.ge(target) if levels.bullish else low.le(target)
    invalidation_hit = low.le(invalidation) if levels.bullish else high.ge(invalidation)

    hits = []
    entries = opening.loc[in_range]
    if not entries.empty:
        kind = "Buy range entered" if levels.bullish else "Sell range entered"
        price = min(max(entries.iloc[0], levels.low), levels.high)
        hits.append(WatchlistHit(kind, entries.index[0], price))
    for kind, crossed, price in (
        ("Target reached", target_hit, levels.target),
        ("Invalidation reached", invalidation_hit, levels.invalidation),
    ):
        touched = bars.index[crossed]
        if len(touched):
            hits.append(WatchlistHit(kind, touched[0], price))
    return hits


def _rank_watchlist(rows):
    if not rows:
        return pd.DataFrame()
    ranked = pd.DataFrame(rows).sort_values(
        ["Relative volume", "Beyond level (%)", "Symbol"], ascending=[False, False, True],
    ).head(5)
    ranked.insert(0, "Rank", range(1, len(ranked) + 1))
    return ranked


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


def stock_rsi_crossovers(close, lower, upper):
    rsi, ema, wma = compute_hm(close)
    spread = ema - wma
    previous = spread.shift()
    direction = pd.Series("Insufficient history", index=close.index)
    direction.loc[spread.notna() & previous.notna()] = "No crossover"
    direction.loc[(previous <= 0) & (spread > 0)] = "Bullish"
    direction.loc[(previous >= 0) & (spread < 0)] = "Bearish"
    return pd.DataFrame({
        "RSI 9": rsi,
        "EMA 3": ema,
        "WMA 21": wma,
        "Crossover": direction,
        "RSI in range": rsi.between(lower, upper, inclusive="both"),
    })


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
