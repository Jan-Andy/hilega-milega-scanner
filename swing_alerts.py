"""15-minute NSE swing alerts and after-cost replay."""
from dataclasses import dataclass
from math import floor

import pandas as pd
import yfinance as yf

from intraday_breakout import NSE_TIMEZONE, SESSION_CLOSE, SESSION_OPEN
from stock_strategy import average_true_range

BAR = pd.Timedelta(minutes=15)
SESSION_BARS = int((SESSION_CLOSE - SESSION_OPEN) / BAR)
OHLCV = ["Open", "High", "Low", "Close", "Volume"]
DEFAULT_WATCHLIST = ("HINDCOPPER", "RELIANCE", "INFY")
VOLUME_LOOKBACK = 20
MIN_RELATIVE_VOLUME = 1.5
WATCH_ATR = 0.5
RETEST_BARS = 3
HOLD_SESSIONS = 3
STOP_ATR = 1.5
TARGET_R = 2.0


@dataclass(frozen=True)
class SwingRule:
    name: str
    buffer_atr: float
    retest: bool


RULES = (
    SwingRule("Volume only", 0.0, False),
    SwingRule("ATR buffer", 0.25, False),
    SwingRule("Retest", 0.0, True),
    SwingRule("ATR buffer + retest", 0.25, True),
)
LIVE_RULE = RULES[-1]


@dataclass(frozen=True)
class SwingAlert:
    symbol: str
    side: str
    status: str
    time: pd.Timestamp
    level: float
    price: float
    atr: float
    relative_volume: float
    reason: str

    @property
    def direction(self):
        return 1 if self.side == "Bullish" else -1


def fetch_swing_history(symbol):
    return yf.Ticker(symbol + ".NS").history(
        period="59d", interval="15m", auto_adjust=False, actions=False, prepost=False, timeout=12, raise_errors=True,
    )


def prepare_swing_candles(history, checked):
    if not set(OHLCV).issubset(history.columns) or history.empty or history.index.tz is None:
        raise ValueError("No usable timestamped 15-minute candles.")
    checked = checked.tz_convert(NSE_TIMEZONE)
    bars = history[OHLCV].tz_convert(NSE_TIMEZONE).sort_index()
    bars = bars.loc[~bars.index.duplicated(keep="last")]
    offsets = bars.index - bars.index.normalize()
    bars = bars.loc[
        (offsets >= SESSION_OPEN) & (offsets < SESSION_CLOSE)
        & ((offsets - SESSION_OPEN) % BAR == pd.Timedelta(0)) & (bars.index <= checked)
    ]
    end = checked
    if not bars.empty and bars.index[-1].normalize() == checked.normalize():
        if checked < checked.normalize() + SESSION_CLOSE + BAR:
            # Wait for rollover during the session, including a vendor-delayed last candle.
            end = bars.index[-1]
    bars = bars.loc[bars.index + BAR <= end]
    bars = bars.dropna()
    bars = bars.loc[bars[OHLCV[:4]].gt(0).all(axis=1) & bars.lt(float("inf")).all(axis=1) & bars["Volume"].ge(0)]
    if bars.empty:
        raise ValueError("No completed 15-minute candles.")
    bars[OHLCV[:4]] = bars[OHLCV[:4]].round(2)
    bars.index = bars.index + BAR
    bars["Session"] = bars.index.normalize()
    by_day = bars.groupby("Session")
    counts = by_day.size()
    daily = by_day.agg(High=("High", "max"), Low=("Low", "min")).where(counts.eq(SESSION_BARS), axis=0)
    bars["Prior high"] = bars["Session"].map(daily["High"].shift())
    bars["Prior low"] = bars["Session"].map(daily["Low"].shift())
    bars["ATR"] = average_true_range(bars)
    # Missing candles stay missing in the volume baseline instead of shifting the session comparison.
    by_slot = bars.assign(Slot=bars.index.time).pivot(index="Session", columns="Slot", values="Volume")
    average = by_slot.shift().rolling(VOLUME_LOOKBACK, min_periods=VOLUME_LOOKBACK).mean()
    slots = pd.MultiIndex.from_arrays([bars["Session"], bars.index.time])
    baseline = average.stack().reindex(slots).set_axis(bars.index)
    bars["Relative volume"] = bars["Volume"] / baseline.where(baseline.gt(0))
    return bars


def swing_events(symbol, candles, rule):
    alerts = []
    for _, day in candles.groupby("Session"):
        for side, direction, level_column in (("Bullish", 1, "Prior high"), ("Bearish", -1, "Prior low")):
            level = day[level_column].iat[0]
            if pd.isna(level):
                continue
            watch_sent = False
            pending = confirmed = None
            previous_time = None
            for time, bar in day.iterrows():
                continuous = previous_time is not None and time - previous_time == BAR
                previous_time = time
                price, atr, rvol = bar["Close"], bar["ATR"], bar["Relative volume"]
                if pd.isna(atr) or atr <= 0:
                    continue
                distance = direction * (price - level)

                def alert(status, reason):
                    alerts.append(SwingAlert(symbol, side, status, time, level, price, atr, rvol, reason))

                if confirmed is not None:
                    if time - confirmed > BAR * RETEST_BARS:
                        break
                    if distance <= 0:
                        alert("Failed", "Closed back at or inside the prior range.")
                        break
                    continue

                if pending is not None:
                    if not continuous or time - pending > BAR * RETEST_BARS:
                        break
                    if distance <= 0:
                        alert("Failed", "Closed back inside before the retest held.")
                        break
                    touched = bar["Low"] <= level if direction == 1 else bar["High"] >= level
                    if touched:
                        alert("Confirmed", "Volume-qualified break followed by a retest that held.")
                        confirmed = time
                    continue

                if not watch_sent and -WATCH_ATR * atr <= distance <= 0:
                    alert("Watch", "Close is within 0.5 ATR of the prior-session level.")
                    watch_sent = True
                if distance > rule.buffer_atr * atr and rvol >= MIN_RELATIVE_VOLUME:
                    if rule.retest:
                        pending = time
                    else:
                        alert("Confirmed", "Closed beyond the trigger with qualifying same-time volume.")
                        confirmed = time
    return sorted(alerts, key=lambda event: (event.time, event.side))


def _session_grid(sessions):
    return pd.DatetimeIndex([
        session + SESSION_OPEN + BAR * step
        for session in sessions for step in range(1, SESSION_BARS + 1)
    ])


def validation_sessions(histories, limit):
    full = None
    for bars in histories.values():
        counts = bars.groupby("Session")["Relative volume"].count()
        eligible = counts.index[counts.eq(SESSION_BARS)]
        full = eligible if full is None else full.intersection(eligible)
    return full.sort_values()[:-HOLD_SESSIONS][-limit:] if full is not None else pd.DatetimeIndex([])


def _simulated_exit(period, entry, direction, risk, horizon):
    stop = entry - direction * risk
    target = entry + direction * risk * TARGET_R
    for time, bar in period.iterrows():
        if pd.isna(bar["Open"]):
            return None
        opening = bar["Open"]
        if direction * (opening - stop) <= 0:
            return time, opening, "Stop"
        if direction * (opening - target) >= 0:
            return time, opening, "Target"
        adverse, favorable = (bar["Low"], bar["High"]) if direction == 1 else (bar["High"], bar["Low"])
        if direction * (adverse - stop) <= 0:
            return time, stop, "Stop"
        if direction * (favorable - target) >= 0:
            return time, target, "Target"
        if time == horizon:
            return time, bar["Close"], "Time exit"
    return None


def swing_backtest(histories, sessions, budget, cost_bps):
    if not len(sessions):
        return pd.DataFrame(), pd.DataFrame()
    # Future sessions are used only to observe exits. Signal entries stop at the validation boundary.
    grid = _session_grid(sorted({date for bars in histories.values() for date in bars["Session"]}))
    summaries, trades = [], []
    for rule in RULES:
        for side in ("Bullish", "Bearish"):
            confirmations = false_breaks = observed = missing = skipped = 0
            pnl = []
            for symbol, bars in histories.items():
                busy_until = None
                for event in swing_events(symbol, bars, rule):
                    if event.status != "Confirmed" or event.side != side or event.time.normalize() not in sessions:
                        continue
                    confirmations += 1
                    direction = event.direction
                    position = grid.get_loc(event.time)
                    following = grid[position + 1:position + 1 + RETEST_BARS]
                    closes = bars["Close"].reindex(following)
                    if len(closes) == RETEST_BARS and closes.notna().all():
                        observed += 1
                        false_breaks += int(((closes - event.level) * direction <= 0).any())
                    if busy_until is not None and event.time < busy_until:
                        skipped += 1
                        continue
                    if position + 1 >= len(grid):
                        missing += 1
                        continue
                    entry_at = grid[position + 1]
                    entry = bars["Open"].get(entry_at)
                    if pd.isna(entry):
                        missing += 1
                        continue
                    risk = event.atr * STOP_ATR
                    shares = floor(budget / entry)
                    if not shares or entry <= risk * (1 if direction == 1 else TARGET_R):
                        skipped += 1
                        continue
                    last_position = position + 1
                    last_position += (SESSION_BARS - 1 - last_position % SESSION_BARS) + (HOLD_SESSIONS - 1) * SESSION_BARS
                    horizon = grid[last_position] if last_position < len(grid) else None
                    period = bars.reindex(grid[position + 1:last_position + 1])
                    outcome = _simulated_exit(period, entry, direction, risk, horizon)
                    if outcome is None:
                        missing += 1
                        busy_until = horizon or grid[-1]
                        continue
                    exit_at, price, reason = outcome
                    busy_until = exit_at
                    net = shares * (direction * (price - entry) - (price + entry) * cost_bps / 10_000)
                    pnl.append(net)
                    trades.append({
                        "Rule": rule.name, "Side": side, "Symbol": symbol, "Signal (IST)": event.time,
                        "Entry (IST)": entry_at - BAR, "Exit candle (IST)": exit_at,
                        "Entry (₹)": entry, "Exit (₹)": price, "Shares": shares, "Exit reason": reason,
                        "Net P/L (₹)": round(net, 2),
                    })
            summaries.append({
                "Rule": rule.name, "Side": side, "Confirmed signals": confirmations,
                "False breaks": false_breaks, "False-break checks": observed,
                "False breaks (%)": 100 * false_breaks / observed if observed else None,
                "Closed trades": len(pnl), "Win rate (%)": 100 * sum(value > 0 for value in pnl) / len(pnl) if pnl else None,
                "Net P/L (₹)": round(sum(pnl), 2),
                "Avg net P/L (₹)": round(sum(pnl) / len(pnl), 2) if pnl else None,
                "Unresolved / missing": missing, "Skipped": skipped,
            })
    return pd.DataFrame(summaries), pd.DataFrame(trades)
