"""Plan paper entries for the latest completed week of bullish chart patterns."""
from dataclasses import dataclass
from math import floor

import pandas as pd
import requests

from chart_pattern_sweep import weekly_pattern_history
from chart_patterns import (
    DOUBLE_BOTTOM, FAILED_BREAKDOWN, RANGE_BREAKOUT, PatternRules, _daily_bars, _market_calendar, _scan_pattern_histories,
)
from market_overview_backtest import EXECUTION_COLUMNS, WeeklySwingSettings, _exit_for_trade, _net_trade_pnl
from stock_strategy import average_true_range, completed_daily_cutoff, long_atr_levels

WEEKLY_PAPER_TEST = "Weekly Paper-Test Watchlist"
STOP_ATR = 3.0
PAPER_BUDGET = WeeklySwingSettings.trade_budget
PAPER_COST_BPS = WeeklySwingSettings.cost_bps
REALIZED_PNL = "Realized net P/L (₹)"
OPEN_PNL = "Estimated open P/L (₹)"
MARK_PRICE = "Mark close (₹)"
TRADE_STATUSES = {"Target": "Target hit", "Stop loss": "Stop loss hit", "Open": "Still open"}
TARGETS = {DOUBLE_BOTTOM: 0.25, RANGE_BREAKOUT: 0.50, FAILED_BREAKDOWN: 0.50}


@dataclass
class WeeklyPatternWatchlist:
    matches: pd.DataFrame
    signal_session: pd.Timestamp | None
    next_session: pd.Timestamp | None
    covered: int
    total: int
    prices_through: pd.Timestamp | None
    tracked: pd.DataFrame | None = None


def _reported_opens(raw_history, signal_week, as_of):
    opens = pd.to_numeric(raw_history.get("Open", pd.Series(dtype=float)), errors="coerce")
    if opens.empty:
        return opens
    dates = opens.index
    if dates.tz is not None:
        dates = dates.tz_convert("Asia/Kolkata").tz_localize(None)
    opens.index = dates.normalize()
    opens = opens.sort_index()
    opens = opens.loc[~opens.index.duplicated(keep="last")]
    local_time = as_of.tz_convert("Asia/Kolkata").tz_localize(None)
    latest_open = local_time.normalize()
    if local_time < latest_open + pd.Timedelta(hours=9, minutes=15):
        latest_open -= pd.Timedelta(days=1)
    return opens.loc[
        (opens.index > signal_week) & (opens.index <= latest_open) & opens.gt(0) & opens.lt(float("inf"))
    ]


def _trade_status(candles, sessions, stop, target):
    if sessions.empty:
        return "Awaiting entry-day close", None, None
    # A missing bar could have reached an exit before any later observation.
    bars = tuple(candles.reindex(sessions)[EXECUTION_COLUMNS].astype(float).itertuples(index=False, name=None))
    fill, outcome = _exit_for_trade(bars, stop, target, short=False, holding_sessions=None)
    status = TRADE_STATUSES.get(outcome, outcome)
    if fill is None:
        return status, None, None
    offset, price = fill
    return status, sessions[offset], price


def _position_result(candles, sessions, entry, stop, target, shares, cost_bps):
    status, exit_session, exit_price = _trade_status(candles, sessions, stop, target)
    realized = estimated = mark = None
    cost = cost_bps / 10_000
    if exit_price is not None:
        realized = _net_trade_pnl(shares, entry, exit_price, 1, cost)
    elif status == TRADE_STATUSES["Open"]:
        mark = candles.at[sessions[-1], "Close"]
        estimated = _net_trade_pnl(shares, entry, mark, 1, cost)
    return {
        "Status": status, "Exit session": exit_session, "Exit price (₹)": exit_price,
        "Shares": shares, MARK_PRICE: mark, REALIZED_PNL: realized, OPEN_PNL: estimated,
    }


def _recorded_result(trade, daily, calendar, cutoff):
    entry_session = pd.Timestamp(trade["entry_date"])
    exit_session = pd.Timestamp(trade["exit_date"]) if trade["exit_date"] else None
    result = {
        "Symbol": trade["symbol"], "Pattern": trade["pattern"],
        "Signal session": pd.Timestamp(trade["signal_date"]), "Entry session": entry_session,
        "Next-open entry (₹)": trade["entry_price"], "Shares": trade["quantity"],
        "Stop loss (₹)": trade["stop"], "Target (₹)": trade["target"],
    }
    if exit_session is not None:
        cost = trade["cost_bps"] / 10_000
        return {
            **result, "Status": trade["exit_status"], "Exit session": exit_session, "Exit price (₹)": trade["exit_price"],
            MARK_PRICE: None, OPEN_PNL: None,
            REALIZED_PNL: _net_trade_pnl(trade["quantity"], trade["entry_price"], trade["exit_price"], 1, cost),
        }
    sessions = calendar[calendar >= entry_session]
    if entry_session < cutoff:
        sessions = sessions.union(pd.DatetimeIndex([entry_session]))
    candles = daily.get(f"{trade['symbol']}.NS", pd.DataFrame(columns=EXECUTION_COLUMNS))
    return {**result, **_position_result(
        candles, sessions, trade["entry_price"], trade["stop"], trade["target"], trade["quantity"], trade["cost_bps"],
    )}


def _sync_tracked_trades(store, watchlist, daily, calendar, as_of, load_stock_history):
    recorded = store.weekly_pattern_trades()
    absent = {f"{trade['symbol']}.NS" for trade in recorded if trade["exit_date"] is None}
    absent = {symbol for symbol in absent if symbol not in daily or daily[symbol].empty}
    if load_stock_history:
        for symbol in sorted(absent):
            try:
                market, _ = load_stock_history(symbol)
            except (requests.RequestException, ValueError, KeyError):
                continue
            if symbol in market.prices:
                daily[symbol] = _daily_bars(market.prices[symbol], as_of)

    cutoff = completed_daily_cutoff(as_of)
    exits = []
    for trade in recorded:
        if trade["exit_date"] is not None:
            continue
        update = _recorded_result(trade, daily, calendar, cutoff)
        if update["Exit session"] is not None:
            exits.append({
                **trade, "exit_date": update["Exit session"].date().isoformat(),
                "exit_price": update["Exit price (₹)"], "exit_status": update["Status"],
            })

    matches = watchlist.matches
    entries = []
    if not matches.empty and watchlist.next_session is not None:
        candidates = matches.loc[matches["Pattern"].eq(FAILED_BREAKDOWN) & matches["Shares"].gt(0)]
        for row in candidates.to_dict("records"):
            exit_session = row["Exit session"]
            has_exit = pd.notna(exit_session)
            entries.append({
                "pattern": row["Pattern"], "symbol": row["Symbol"],
                "signal_date": watchlist.signal_session.date().isoformat(),
                "entry_date": watchlist.next_session.date().isoformat(), "quantity": int(row["Shares"]),
                "entry_price": row["Next-open entry (₹)"], "stop": row["Stop loss (₹)"], "target": row["Target (₹)"],
                "cost_bps": PAPER_COST_BPS, "exit_date": exit_session.date().isoformat() if has_exit else None,
                "exit_price": row["Exit price (₹)"] if has_exit else None, "exit_status": row["Status"] if has_exit else None,
            })

    trades = store.sync_weekly_pattern_trades(entries, exits)
    tracked = pd.DataFrame(_recorded_result(trade, daily, calendar, cutoff) for trade in trades)
    if not tracked.empty:
        tracked["Exit session"] = pd.to_datetime(tracked["Exit session"])
    watchlist.tracked = tracked
    if not entries:
        return

    current_date = watchlist.signal_session
    current = {row["Symbol"]: row for row in tracked.to_dict("records") if row["Signal session"] == current_date}
    for idx, row in matches.loc[matches["Pattern"].eq(FAILED_BREAKDOWN) & matches["Shares"].gt(0)].iterrows():
        existing = current.get(row["Symbol"])
        if existing is None:
            matches.loc[idx, ["Status", "Shares", "Exit price (₹)", MARK_PRICE, REALIZED_PNL, OPEN_PNL]] = [
                "Earlier trade still open at entry", None, None, None, None, None,
            ]
            matches.at[idx, "Exit session"] = pd.NaT
            continue
        for column in ("Next-open entry (₹)", "Shares", "Stop loss (₹)", "Target (₹)", "Status",
                       "Exit session", "Exit price (₹)", MARK_PRICE, REALIZED_PNL, OPEN_PNL):
            matches.at[idx, column] = existing[column]
        matches.at[idx, "Plan entry (₹)"] = existing["Next-open entry (₹)"]


def weekly_pattern_watchlist(market, as_of, *, fill_exchange_gaps=False, store=None, load_stock_history=None):
    daily, calendar, _ = weekly_pattern_history(market, as_of, 1, fill_exchange_gaps=fill_exchange_gaps)
    total = len(market.prices.keys() | market.missing.keys())
    scan = _scan_pattern_histories(daily, calendar, total, as_of, "Weekly", PatternRules(), tuple(TARGETS), 1)
    if not scan.dates:
        watchlist = WeeklyPatternWatchlist(pd.DataFrame(), None, None, 0, total, None)
        if store is not None:
            _sync_tracked_trades(store, watchlist, daily, calendar, as_of, load_stock_history)
        return watchlist

    week = scan.dates[-1]
    signal_session = calendar[calendar <= week][-1]
    opens = {symbol: _reported_opens(history, week, as_of) for symbol, history in market.prices.items()}
    possible_sessions = calendar[calendar > week].union(_market_calendar(opens))
    next_session = possible_sessions[0] if len(possible_sessions) else None

    exit_sessions = pd.DatetimeIndex([])
    if next_session is not None and next_session < completed_daily_cutoff(as_of):
        exit_sessions = calendar[calendar >= next_session].union(pd.DatetimeIndex([next_session]))
    rows = []
    for signal in scan.signals:
        symbol = signal.symbol
        candles = daily[symbol]
        # Use the market's first session after confirmation for every stock.
        # A later open never substitutes for a missing opening price.
        opening = candles["Open"].get(next_session)
        if opening is None:
            opening = opens[symbol].get(next_session)
        estimate = opening is None
        entry = signal.close if estimate else float(opening)
        atr = average_true_range(candles).at[signal_session]
        target_r = TARGETS[signal.pattern]
        stop, target = long_atr_levels(entry, atr, STOP_ATR, target_r) or (None, None)
        shares = None if estimate or stop is None else floor(PAPER_BUDGET / entry)
        trade_result = {"Exit session": None, "Exit price (₹)": None, "Shares": shares,
                        MARK_PRICE: None, REALIZED_PNL: None, OPEN_PNL: None}
        if stop is None:
            status = "No valid stop"
        elif next_session is None:
            status = "Awaiting next session"
        elif estimate:
            status = "Next-session open missing"
        elif shares == 0:
            status = "Budget below one share"
        else:
            trade_result = _position_result(candles, exit_sessions, entry, stop, target, shares, PAPER_COST_BPS)
            status = trade_result["Status"]
        rows.append({
            "Symbol": symbol.removesuffix(".NS"), "Pattern": signal.pattern,
            "Confirmation level (₹)": signal.level, "Signal close (₹)": signal.close, "ATR 14 (₹)": atr,
            "Next-open entry (₹)": opening, "Plan entry (₹)": entry, "Stop loss (₹)": stop, "Target (₹)": target,
            "Entry basis": "Signal close estimate" if estimate else "Next session open",
            "Status": status, **trade_result,
        })
    matches = pd.DataFrame(rows)
    if not matches.empty:
        matches["Exit session"] = pd.to_datetime(matches["Exit session"])
        for column in ("Exit price (₹)", MARK_PRICE, REALIZED_PNL, OPEN_PNL, "Shares"):
            matches[column] = pd.to_numeric(matches[column])
    watchlist = WeeklyPatternWatchlist(matches, signal_session, next_session, scan.current, total, calendar[-1])
    if store is not None:
        _sync_tracked_trades(store, watchlist, daily, calendar, as_of, load_stock_history)
    return watchlist
