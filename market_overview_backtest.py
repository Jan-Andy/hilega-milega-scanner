"""Replay the combined-scan buy and sell shortlists on completed NSE sessions."""
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from itertools import product
from math import floor, fsum, isfinite

import pandas as pd
import requests

from hm_scanner import (
    BREAKDOWN, BREAKOUT, BREAKOUT_SESSIONS, DAILY_CROSSOVER, DAILY_WEEKLY,
    MIN_PRICE, MIN_SESSIONS, MIN_VOLUME, RECLAIM_STRATEGIES, SMA_CROSSOVER,
    compute_price_smas, get_symbols, nse_cash_session, reclaim_signals,
)
from market_overview import BULLISH, PAPER_TEST, _completed_histories, rank_setup_candidates, setup_candidate
from reclaim_backtest import PAPER_TEST_RSI_RANGE, weekly_confirmation
from stock_strategy import average_true_range, completed_daily_cutoff, stock_rsi_crossovers

BUY = "Top 10 Buy"
SELL = "Top 10 Sell"
SIDES = (BUY, SELL)
COST_SENSITIVITY_BPS = (10, 15, 20)
COST_SENSITIVITY_COLUMNS = {bps: f"Net P/L at {bps} bps (₹)" for bps in COST_SENSITIVITY_BPS}
BREAK_EVEN_COST_COLUMN = "Break-even (bps/side)"
DEFAULT_SWEEP_STOPS = (0.5, 1, 1.5, 2, 3)
DEFAULT_SWEEP_TARGETS = (0.25, 0.5, 0.75, 1, 1.5, 2)
DEFAULT_SWEEP_HOLDS = (3, 5, 10, 20)
MAX_SWEEP_SETTINGS = 240
EXECUTION_COLUMNS = ["Open", "High", "Low", "Close"]
TRADE_COLUMNS = [
    "Side", "Symbol", "List rank", "Signal session", "Entry session", "Exit session",
    "Entry (₹)", "Exit (₹)", "Quantity", "Stop (₹)", "Target (₹)", "Exit reason", "Net P/L (₹)",
]


@dataclass(frozen=True)
class TopSetupSettings:
    signal_sessions: int = 60
    holding_sessions: int = 10
    stop_atr: float = 2.0
    target_r: float = 2.0
    trade_budget: float = 10_000.0
    cost_bps: int = 10


@dataclass(frozen=True)
class WeeklySwingSettings:
    training_weeks: int = 26
    validation_weeks: int = 13
    stop_atr: float = 2.0
    target_r: float = 2.0
    trade_budget: float = 33_000.0
    cost_bps: int = 15


@dataclass
class TopSetupCoverage:
    first_session: pd.Timestamp | None
    last_session: pd.Timestamp | None
    sessions: int
    covered: int
    total: int
    archive_fills: int


@dataclass
class TopSetupBacktest:
    summary: pd.DataFrame
    trades: pd.DataFrame
    coverage: TopSetupCoverage


@dataclass
class WeeklySwingBacktest:
    summary: pd.DataFrame
    trades: pd.DataFrame
    coverage: TopSetupCoverage


@dataclass
class TopSetupSweep:
    profitable: pd.DataFrame
    winners: pd.DataFrame
    tested: int
    coverage: TopSetupCoverage


@dataclass(frozen=True)
class _Candidate:
    stock: str
    rank: int
    entry_index: int
    entry: float
    atr: float
    quantity: int
    bars: tuple


@dataclass
class _PreparedReplay:
    sessions: pd.DatetimeIndex
    signal_sessions: pd.DatetimeIndex
    candidates: dict
    unfilled: dict
    coverage: TopSetupCoverage


def _signals(history):
    close, volume = history["Close"], history["Volume"]
    eligible = close.expanding().count().ge(MIN_SESSIONS) & close.ge(MIN_PRICE) & volume.ge(MIN_VOLUME)
    readings = stock_rsi_crossovers(close, *PAPER_TEST_RSI_RANGE)
    rsi, ema, wma = readings["RSI 9"], readings["EMA 3"], readings["WMA 21"]
    daily = eligible & readings["Crossover"].eq(BULLISH) & rsi.gt(50) & close.gt(close.rolling(5).mean())
    fast, slow = compute_price_smas(close)
    spread = fast - slow
    previous = spread.shift()
    average_volume = volume.shift().rolling(BREAKOUT_SESSIONS).mean()
    relative_volume = volume.div(average_volume.where(average_volume.gt(0)))
    breakout = eligible & relative_volume.gt(1)
    high = history["High"].shift().rolling(BREAKOUT_SESSIONS).max()
    low = history["Low"].shift().rolling(BREAKOUT_SESSIONS).min()
    valid_paper_data = history[EXECUTION_COLUMNS].notna().all(axis=1).cummin()

    buys = {
        DAILY_WEEKLY: daily & weekly_confirmation(close).eq("Confirmed"),
        DAILY_CROSSOVER: daily,
        **{name: eligible & reclaim_signals(name, rsi, ema, wma) for name in RECLAIM_STRATEGIES},
        BREAKOUT: breakout & close.gt(high),
        SMA_CROSSOVER: eligible & previous.le(0) & spread.gt(0),
        PAPER_TEST: valid_paper_data & readings["Crossover"].eq(BULLISH) & readings["RSI in range"],
    }
    sells = {
        SMA_CROSSOVER: eligible & previous.ge(0) & spread.lt(0),
        BREAKDOWN: breakout & close.gt(0) & close.lt(low),
    }
    return buys, sells, relative_volume


def _ranked_sessions(histories, sessions):
    candidates = defaultdict(list)
    for ticker, history in histories.items():
        recent = history.index.intersection(sessions)
        if recent.empty:
            continue
        buys, sells, relative_volume = _signals(history)
        for side, rules, opposite in ((BUY, buys, sells), (SELL, sells, buys)):
            matched = pd.DataFrame(rules).loc[recent]
            conflicting = pd.DataFrame(opposite).loc[recent].any(axis=1)
            selected = matched.loc[matched.any(axis=1) & ~conflicting]
            for session, flags in selected.iterrows():
                strength = relative_volume.at[session]
                candidates[session, side].append(setup_candidate(
                    ticker.removesuffix(".NS"), flags.index[flags].tolist(), history.at[session, "Close"],
                    float(strength) if isfinite(strength) else None,
                ))
    return {key: rank_setup_candidates(rows) for key, rows in candidates.items()}


def _exit_for_trade(bars, stop, target, *, short, holding_sessions):
    for offset, (opening, high, low, close) in enumerate(bars[:holding_sessions]):
        if not all(isfinite(value) and value > 0 for value in (opening, high, low, close)):
            return None, "Missing exit data"
        if short:
            stop_gap, target_gap = opening >= stop, opening <= target
            stop_touch, target_touch = high >= stop, low <= target
        else:
            stop_gap, target_gap = opening <= stop, opening >= target
            stop_touch, target_touch = low <= stop, high >= target

        if stop_gap:
            return (offset, opening), "Stop loss"
        if target_gap:
            return (offset, opening), "Target"
        if stop_touch:
            return (offset, stop), "Stop loss"
        if target_touch:
            return (offset, target), "Target"
    if holding_sessions is None or len(bars) < holding_sessions:
        return None, "Open"
    return (holding_sessions - 1, bars[holding_sessions - 1][3]), "Time exit"


def _fill_sparse_sessions(histories, sessions, signal_count):
    coverage = Counter(date for history in histories.values() for date in history.index)
    start = max(1, len(sessions) - signal_count)
    sparse = [index for index in range(start, len(sessions)) if coverage[sessions[index]] * 2 < len(histories)]
    if not sparse:
        return 0
    try:
        series = get_symbols("NIFTY500")
    except (requests.RequestException, ValueError, KeyError):
        return 0

    archives = {}
    for index in sparse:
        for date in sessions[index - 1:index + 1]:
            if date in archives:
                continue
            try:
                archive = nse_cash_session(date, include_open=True)
            except (requests.RequestException, ValueError, KeyError):
                archive = None
            if archive is None:
                archives[date] = None
                continue
            symbols = archive["TckrSymb"].str.strip() + ".NS"
            listed = archive.loc[archive["SctySrs"].str.strip().eq(symbols.map(series))].copy()
            listed.index = symbols.loc[listed.index]
            archives[date] = listed.loc[~listed.index.duplicated(keep=False)]

    fills = 0
    for index in sparse:
        previous, session = sessions[index - 1:index + 1]
        before, during = archives[previous], archives[session]
        if before is None or during is None:
            continue
        for symbol in before.index.intersection(during.index).intersection(histories):
            history = histories[symbol]
            if session in history.index or previous not in history.index:
                continue
            if before.at[symbol, "ISIN"] != during.at[symbol, "ISIN"]:
                continue
            previous_close = before.at[symbol, "Close"]
            if not isfinite(previous_close) or abs(previous_close - history.at[previous, "Close"]) >= 0.01:
                continue
            bar = during.loc[symbol, [*EXECUTION_COLUMNS, "Volume"]].astype(float)
            if not all(isfinite(value) for value in bar) or bar[EXECUTION_COLUMNS].min() <= 0 or bar["Volume"] < 0:
                continue
            histories[symbol] = pd.concat([history, pd.DataFrame([bar], index=[session])]).sort_index()
            fills += 1
    return fills


def _validate_settings(settings):
    if not (settings.signal_sessions > 0 and settings.holding_sessions > 0 and 0 <= settings.cost_bps < 10_000):
        raise ValueError("Use positive session counts and a cost from 0 to 9,999 bps per side.")
    if not all(isfinite(value) and value > 0 for value in (settings.stop_atr, settings.target_r, settings.trade_budget)):
        raise ValueError("Stop, target and trade budget must be positive, finite numbers.")


def _completed_week_ends(sessions, as_of):
    weeks = sessions.to_period("W-FRI")
    # Holidays can make the last trading day earlier than Friday. Wait for the
    # week to finish before using its last available daily bar.
    complete = weeks.end_time.normalize() < completed_daily_cutoff(as_of)
    return sessions[complete][~weeks[complete].duplicated(keep="last")]


def _prepare_replay(market, as_of, settings, *, fill_exchange_gaps, weekly_weeks=None):
    histories = _completed_histories(market, as_of)
    for symbol, history in histories.items():
        keep = ~history.index.normalize().duplicated(keep="last")
        histories[symbol] = history.loc[keep].reindex(columns=[*EXECUTION_COLUMNS, "Volume"])
        histories[symbol].index = histories[symbol].index.normalize()

    sessions = pd.DatetimeIndex(sorted({session for bars in histories.values() for session in bars.index}))
    signal_sessions = (
        sessions[-settings.signal_sessions:] if weekly_weeks is None
        else _completed_week_ends(sessions, as_of)[-weekly_weeks:]
    )
    if weekly_weeks is not None and len(signal_sessions) != weekly_weeks:
        raise ValueError(f"Only {len(signal_sessions)} completed weeks are available. Shorten the requested periods.")
    signal_span = len(sessions) - sessions.get_loc(signal_sessions[0]) if len(signal_sessions) else 0
    archive_fills = _fill_sparse_sessions(histories, sessions, signal_span) if fill_exchange_gaps else 0
    ranked = _ranked_sessions(histories, signal_sessions)
    if weekly_weeks is not None:
        ranked = {key: table for key, table in ranked.items() if key[1] == BUY}
    ranked_symbols = {f"{stock}.NS" for table in ranked.values() for stock in table["Symbol"]}
    execution = {
        symbol: tuple(histories[symbol].reindex(sessions)[EXECUTION_COLUMNS].astype(float).itertuples(index=False, name=None))
        for symbol in ranked_symbols
    }
    atr = {symbol: average_true_range(histories[symbol]) for symbol in ranked_symbols}
    candidates = {side: [] for side in SIDES}
    unfilled = {side: [] for side in SIDES}

    for entry_index, signal in zip(sessions.get_indexer(signal_sessions) + 1, signal_sessions):
        for side in SIDES:
            ranking = ranked.get((signal, side))
            if ranking is None:
                continue
            for rank, stock in enumerate(ranking["Symbol"], start=1):
                symbol = f"{stock}.NS"
                end = entry_index + settings.holding_sessions if weekly_weeks is None else len(sessions)
                bars = execution[symbol][entry_index:end]
                if not bars:
                    unfilled[side].append(entry_index - 1)
                    continue
                entry = bars[0][0]
                signal_atr = float(atr[symbol].at[signal])
                if not (isfinite(entry) and entry > 0 and isfinite(signal_atr) and signal_atr > 0):
                    unfilled[side].append(entry_index - 1)
                    continue
                quantity = floor(settings.trade_budget / entry)
                if quantity < 1:
                    unfilled[side].append(entry_index - 1)
                    continue
                candidates[side].append(_Candidate(stock, rank, entry_index, entry, signal_atr, quantity, bars))

    coverage = TopSetupCoverage(
        signal_sessions[0] if len(signal_sessions) else None,
        signal_sessions[-1] if len(signal_sessions) else None,
        len(signal_sessions), len(histories), len(market.prices.keys() | market.missing.keys()), archive_fills,
    )
    return _PreparedReplay(sessions, signal_sessions, candidates, unfilled, coverage)


def _net_trade_pnl(quantity, entry, exit_price, direction, cost):
    return round(quantity * (direction * (exit_price - entry) - cost * (entry + exit_price)), 2)


def _replay_side(
    prepared, side, settings, *, trade_log=None, stop_or_target_only=False, open_marks=None, open_trade_log=None,
):
    outcomes = defaultdict(int, {"Skipped or unfilled": len(prepared.unfilled[side])})
    occupied = {}
    net = []
    short = side == SELL
    direction = -1 if short else 1
    cost = settings.cost_bps / 10_000
    hold = None if stop_or_target_only else settings.holding_sessions

    for pick in prepared.candidates[side]:
        if pick.entry_index <= occupied.get(pick.stock, -1):
            outcomes["Skipped or unfilled"] += 1
            continue
        risk = settings.stop_atr * pick.atr
        stop = pick.entry - direction * risk
        target = pick.entry + direction * settings.target_r * risk
        if min(stop, target) <= 0:
            outcomes["Skipped or unfilled"] += 1
            continue
        exit_trade, reason = _exit_for_trade(
            pick.bars, stop, target, short=short, holding_sessions=hold,
        )
        if exit_trade is None:
            observed = len(pick.bars[:hold])
            occupied[pick.stock] = pick.entry_index + observed - 1
            outcomes[reason] += 1
            if reason == "Open" and (open_marks is not None or open_trade_log is not None):
                last_close = pick.bars[observed - 1][3]
                mark = _net_trade_pnl(pick.quantity, pick.entry, last_close, direction, cost)
                if open_marks is not None:
                    open_marks.append(mark)
                if open_trade_log is not None:
                    sessions = prepared.sessions
                    open_trade_log.append({
                        "Symbol": pick.stock, "Signal session": sessions[pick.entry_index - 1],
                        "Entry session": sessions[pick.entry_index], "Entry (₹)": pick.entry,
                        "Quantity": pick.quantity, "Stop (₹)": stop, "Target (₹)": target,
                        "Last close (₹)": last_close, "Open P/L estimate (₹)": mark,
                    })
            continue

        offset, exit_price = exit_trade
        exit_index = pick.entry_index + offset
        occupied[pick.stock] = exit_index
        pnl = _net_trade_pnl(pick.quantity, pick.entry, exit_price, direction, cost)
        net.append(pnl)
        if trade_log is not None:
            sessions = prepared.sessions
            trade_log.append(dict(zip(TRADE_COLUMNS, (
                side, pick.stock, pick.rank, sessions[pick.entry_index - 1], sessions[pick.entry_index], sessions[exit_index],
                pick.entry, exit_price, pick.quantity, stop, target, reason, pnl,
            ))))

    wins = sum(pnl > 0 for pnl in net)
    return {
        "Side": side,
        "Closed trades": len(net),
        "Wins": wins,
        "Win rate (%)": 100 * wins / len(net) if net else None,
        "Net P/L (₹)": round(sum(net), 2),
        "Open trades": outcomes["Open"],
        "Missing exit data": outcomes["Missing exit data"],
        "Skipped or unfilled": outcomes["Skipped or unfilled"],
    }


def backtest_top_setups(market, as_of, settings, *, fill_exchange_gaps=False):
    _validate_settings(settings)
    prepared = _prepare_replay(market, as_of, settings, fill_exchange_gaps=fill_exchange_gaps)
    trades = []
    summary = [_replay_side(prepared, side, settings, trade_log=trades) for side in SIDES]
    return TopSetupBacktest(pd.DataFrame(summary), pd.DataFrame(trades, columns=TRADE_COLUMNS), prepared.coverage)


def backtest_weekly_swings(market, as_of, settings, *, fill_exchange_gaps=False):
    """Compare fixed weekly swing rules in two non-overlapping periods."""
    if settings.training_weeks < 1 or settings.validation_weeks < 1:
        raise ValueError("Training and validation each need at least one completed week.")
    replay_settings = TopSetupSettings(
        stop_atr=settings.stop_atr, target_r=settings.target_r,
        trade_budget=settings.trade_budget, cost_bps=settings.cost_bps,
    )
    _validate_settings(replay_settings)
    prepared = _prepare_replay(
        market, as_of, replay_settings, fill_exchange_gaps=fill_exchange_gaps,
        weekly_weeks=settings.training_weeks + settings.validation_weeks,
    )
    train_signals = prepared.signal_sessions[:settings.training_weeks]
    validate_signals = prepared.signal_sessions[settings.training_weeks:]
    sessions = prepared.sessions
    boundary = sessions.get_loc(train_signals[-1]) + 1
    periods = (
        ("Training", train_signals, sessions.get_loc(train_signals[0]), boundary),
        ("Validation", validate_signals, boundary, len(sessions)),
    )
    rows, trades = [], []
    for label, signals, start, end in periods:
        picks = []
        unfilled = [index for index in prepared.unfilled[BUY] if start <= index < end]
        for candidate in prepared.candidates[BUY]:
            signal_index = candidate.entry_index - 1
            if start <= signal_index < end:
                if candidate.entry_index >= end:
                    unfilled.append(signal_index)
                else:
                    # Stop evaluating at this period's boundary without closing the trade there.
                    picks.append(replace(candidate, bars=candidate.bars[:end - candidate.entry_index]))

        window = replace(prepared, candidates={BUY: picks}, unfilled={BUY: unfilled})
        trade_log, marks = [], []
        result = _replay_side(window, BUY, replay_settings, trade_log=trade_log, stop_or_target_only=True, open_marks=marks)
        result.pop("Side")
        mark = round(fsum(marks), 2)
        rows.append({
            "Period": label,
            "First signal session": signals[0],
            "Last signal session": signals[-1],
            "Prices through": sessions[end - 1],
            "Weeks": len(signals),
            **result,
            "Open P/L estimate (₹)": mark,
            "P/L incl. open (₹)": round(result["Net P/L (₹)"] + mark, 2),
        })
        trades.extend({"Period": label, **trade} for trade in trade_log)

    return WeeklySwingBacktest(pd.DataFrame(rows), pd.DataFrame(trades, columns=["Period", *TRADE_COLUMNS]), prepared.coverage)


def top_setup_cost_sensitivity(trades):
    """Apply alternative fees to the same fills and calculate the zero-profit cost."""
    rows = []
    for side in SIDES:
        closed = trades.loc[trades["Side"].eq(side), ["Quantity", "Entry (₹)", "Exit (₹)"]]
        fills = list(closed.itertuples(index=False, name=None))
        direction = -1 if side == SELL else 1
        gross = fsum(quantity * direction * (exit_price - entry) for quantity, entry, exit_price in fills)
        turnover = fsum(quantity * (entry + exit_price) for quantity, entry, exit_price in fills)
        row = {"Side": side, "Closed trades": len(fills)}
        for bps, column in COST_SENSITIVITY_COLUMNS.items():
            row[column] = (
                round(fsum(
                    _net_trade_pnl(quantity, entry, exit_price, direction, bps / 10_000)
                    for quantity, entry, exit_price in fills
                ), 2) if fills else None
            )
        row[BREAK_EVEN_COST_COLUMN] = 10_000 * gross / turnover if turnover > 0 and gross >= 0 else None
        rows.append(row)
    return pd.DataFrame(rows)


def sweep_top_setups(market, as_of, settings, *, stops, targets, holding_periods, fill_exchange_gaps=False):
    _validate_settings(settings)
    stops, targets, holding_periods = (tuple(dict.fromkeys(options)) for options in (stops, targets, holding_periods))
    if not (stops and targets and holding_periods):
        raise ValueError("Choose at least one stop, target and holding period.")
    if not all(isfinite(value) and value > 0 for value in (*stops, *targets)):
        raise ValueError("Every stop and target must be a positive, finite number.")
    if not all(isinstance(days, int) and 1 <= days <= 60 for days in holding_periods):
        raise ValueError("Holding periods must be whole numbers from 1 to 60 sessions.")
    tested = len(stops) * len(targets) * len(holding_periods)
    if tested > MAX_SWEEP_SETTINGS:
        raise ValueError(f"Choose at most {MAX_SWEEP_SETTINGS} combinations of stops, targets and holding periods.")

    longest = replace(settings, holding_sessions=max(holding_periods))
    prepared = _prepare_replay(market, as_of, longest, fill_exchange_gaps=fill_exchange_gaps)
    rows = []
    for stop_atr, target_r, days in product(stops, targets, holding_periods):
        trial = replace(settings, stop_atr=stop_atr, target_r=target_r, holding_sessions=days)
        for side in SIDES:
            result = _replay_side(prepared, side, trial)
            if result["Net P/L (₹)"] > 0:
                rows.append({
                    "Side": result["Side"],
                    "Stop (× ATR 14)": stop_atr,
                    "Target (R)": target_r,
                    "Max holding sessions": days,
                    **{name: value for name, value in result.items() if name != "Side"},
                })

    columns = [
        "Side", "Stop (× ATR 14)", "Target (R)", "Max holding sessions", "Closed trades",
        "Wins", "Win rate (%)", "Net P/L (₹)", "Open trades", "Missing exit data", "Skipped or unfilled",
    ]
    ranked = pd.DataFrame(rows, columns=columns).sort_values(
        ["Side", "Win rate (%)", "Net P/L (₹)", "Closed trades", "Max holding sessions", "Stop (× ATR 14)", "Target (R)"],
        ascending=[True, False, False, False, True, True, True],
    ).reset_index(drop=True)
    winners = ranked.drop_duplicates("Side", keep="first")
    return TopSetupSweep(ranked, winners, tested, prepared.coverage)
