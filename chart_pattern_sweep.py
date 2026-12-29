"""Sweep stop and target settings over completed weekly chart pattern signals."""
from dataclasses import dataclass, replace
from itertools import product
from math import floor, fsum, isfinite

import pandas as pd

from chart_patterns import (
    BULLISH_PATTERNS, PATTERNS, PatternRules, _completed_pattern_daily,
    _market_calendar, _scan_pattern_histories,
)
from market_overview import _restore_exchange_bars
from market_overview_backtest import (
    BUY, EXECUTION_COLUMNS, SELL, TopSetupCoverage, TopSetupSettings, WeeklySwingSettings,
    _Candidate, _fill_sparse_sessions, _PreparedReplay, _replay_side, _validate_settings,
)
from stock_strategy import average_true_range

DEFAULT_STOPS = (0.5, 1, 1.5, 2, 2.5, 3)
DEFAULT_TARGETS = (0.25, 0.5, 0.75, 1, 1.5, 2, 3)
MAX_SETTINGS = 120
STOP = "Stop (× ATR 14)"
TARGET = "Target (R)"
NET = "Realized net P/L (₹)"
OPEN_ESTIMATE = "Open P/L estimate (₹)"
TOTAL_ESTIMATE = "P/L incl. open (₹)"


@dataclass
class PatternSweep:
    validation: pd.DataFrame
    profitable: pd.DataFrame
    training: pd.DataFrame
    open_positions: dict[str, pd.DataFrame]
    combinations: int
    coverage: TopSetupCoverage
    prices_through: pd.Timestamp


def _prepare_pattern_window(signals, week_ends, execution, atr, sessions, end, settings, coverage, patterns):
    candidates = {pattern: [] for pattern in patterns}
    unfilled = {pattern: [] for pattern in patterns}
    for signal in signals:
        if signal.date not in week_ends.index:
            continue
        session = week_ends.at[signal.date]
        entry_index = sessions.get_loc(session) + 1
        if entry_index >= end:
            unfilled[signal.pattern].append(entry_index - 1)
            continue
        bars = execution[signal.symbol][entry_index:end]
        opening = bars[0][0]
        volatility = atr[signal.symbol].at[session]
        if not all(isfinite(value) and value > 0 for value in (opening, volatility)):
            unfilled[signal.pattern].append(entry_index - 1)
            continue
        quantity = floor(settings.trade_budget / opening)
        if quantity < 1:
            unfilled[signal.pattern].append(entry_index - 1)
            continue
        candidates[signal.pattern].append(
            _Candidate(signal.symbol.removesuffix(".NS"), 0, entry_index, opening, volatility, quantity, bars)
        )

    return {
        pattern: _PreparedReplay(
            sessions, pd.DatetimeIndex(week_ends), {_pattern_side(pattern): candidates[pattern]},
            {_pattern_side(pattern): unfilled[pattern]}, coverage,
        )
        for pattern in patterns
    }


def _pattern_side(pattern):
    return BUY if pattern in BULLISH_PATTERNS else SELL


def _sweep_window(prepared, settings, stops, targets):
    rows = []
    for pattern in prepared:
        side = _pattern_side(pattern)
        for stop, target in product(stops, targets):
            trial = replace(settings, stop_atr=stop, target_r=target)
            marks = []
            counts = _replay_side(prepared[pattern], side, trial, stop_or_target_only=True, open_marks=marks)
            counts["Signal"] = "Buy" if counts.pop("Side") == BUY else "Sell"
            counts[NET] = counts.pop("Net P/L (₹)")
            mark = round(fsum(marks), 2)
            rows.append({
                "Pattern": pattern, STOP: stop, TARGET: target, **counts,
                OPEN_ESTIMATE: mark, TOTAL_ESTIMATE: round(counts[NET] + mark, 2),
            })
    return pd.DataFrame(rows).sort_values(
        ["Win rate (%)", NET, "Closed trades", "Pattern", STOP, TARGET],
        ascending=[False, False, False, True, True, True],
    ).reset_index(drop=True)


def weekly_pattern_history(market, as_of, weeks, *, fill_exchange_gaps):
    """Align daily bars and repair sparse sessions before building weekly candles."""
    daily = _completed_pattern_daily(market, as_of)
    fills = 0
    if fill_exchange_gaps and daily:
        reported = pd.DatetimeIndex(sorted({date for bars in daily.values() for date in bars.index}))
        # Include the detector's maximum 60-week lookback plus pivot warmup.
        fills = _fill_sparse_sessions(daily, reported, (weeks + 64) * 6)
        calendar = _market_calendar(daily)
        if not calendar.empty:
            fills += len(_restore_exchange_bars(daily, calendar[-1]))

    sessions = _market_calendar(daily)
    daily = {symbol: bars.loc[bars.index.isin(sessions)] for symbol, bars in daily.items()}
    return daily, sessions, fills


def sweep_weekly_patterns(
    market, as_of, settings: WeeklySwingSettings, *, stops, targets, patterns=PATTERNS, fill_exchange_gaps=False,
):
    patterns = tuple(dict.fromkeys(patterns))
    if not patterns or any(pattern not in PATTERNS for pattern in patterns):
        raise ValueError("Choose at least one supported chart pattern.")
    stops, targets = (tuple(dict.fromkeys(values)) for values in (stops, targets))
    combinations = len(stops) * len(targets)
    if not 1 <= combinations <= MAX_SETTINGS:
        raise ValueError(f"Choose 1 to {MAX_SETTINGS} stop and target combinations.")
    if not all(isfinite(value) and value > 0 for value in (*stops, *targets)):
        raise ValueError("Stops and targets must be positive, finite numbers.")
    if settings.training_weeks < 1 or settings.validation_weeks < 1:
        raise ValueError("Training and validation each need at least one completed week.")
    replay = TopSetupSettings(trade_budget=settings.trade_budget, cost_bps=settings.cost_bps)
    _validate_settings(replay)

    weeks = settings.training_weeks + settings.validation_weeks
    daily, sessions, fills = weekly_pattern_history(market, as_of, weeks, fill_exchange_gaps=fill_exchange_gaps)
    total = len(market.prices.keys() | market.missing.keys())
    scan = _scan_pattern_histories(daily, sessions, total, as_of, "Weekly", PatternRules(), patterns, weeks)
    if len(scan.dates) < weeks:
        raise ValueError(f"Only {len(scan.dates)} completed weeks are available. Shorten the requested periods.")

    ends = sessions.to_series().groupby(sessions.to_period("W-FRI").end_time.normalize()).last()
    train_ends = ends.loc[list(scan.dates[:settings.training_weeks])]
    validation_ends = ends.loc[list(scan.dates[settings.training_weeks:])]
    coverage = TopSetupCoverage(
        validation_ends.iat[0], validation_ends.iat[-1], len(validation_ends),
        sum(not bars.empty for bars in daily.values()), total, fills,
    )
    signals = sorted(scan.signals, key=lambda signal: (signal.date, signal.symbol))
    symbols = {signal.symbol for signal in signals}
    execution = {
        symbol: tuple(daily[symbol].reindex(sessions)[EXECUTION_COLUMNS].astype(float).itertuples(index=False, name=None))
        for symbol in symbols
    }
    atr = {symbol: average_true_range(daily[symbol]) for symbol in symbols}
    boundary = sessions.get_loc(train_ends.iat[-1]) + 1
    training = _prepare_pattern_window(signals, train_ends, execution, atr, sessions, boundary, replay, coverage, patterns)
    validation = _prepare_pattern_window(signals, validation_ends, execution, atr, sessions, len(sessions), replay, coverage, patterns)
    training_rows = _sweep_window(training, replay, stops, targets)
    validation_rows = _sweep_window(validation, replay, stops, targets)
    profitable = validation_rows.loc[validation_rows[NET].gt(0)].reset_index(drop=True)
    profitable.insert(0, "Rank", range(1, len(profitable) + 1))

    open_positions = {}
    for _, winner in profitable.drop_duplicates("Pattern").iterrows():
        pattern = winner["Pattern"]
        trial = replace(replay, stop_atr=winner[STOP], target_r=winner[TARGET])
        positions = []
        _replay_side(validation[pattern], _pattern_side(pattern), trial, stop_or_target_only=True, open_trade_log=positions)
        open_positions[pattern] = pd.DataFrame(positions)

    return PatternSweep(
        validation_rows, profitable, training_rows, open_positions, combinations, coverage, sessions[-1],
    )
