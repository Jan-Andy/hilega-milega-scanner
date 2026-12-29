from dataclasses import dataclass, replace
from functools import partial
from itertools import product
from math import isfinite, prod
from statistics import fmean

import pandas as pd

from hm_scanner import HM_RSI_RECLAIM, MIN_PRICE, MIN_SESSIONS, MIN_VOLUME, compute_hm, reclaim_signals
from stock_strategy import (
    STOP_ATR_MULTIPLE,
    TARGET_R_MULTIPLE,
    average_true_range,
    completed_daily_history,
    long_atr_levels,
    stock_rsi_crossovers,
)

HOLDING_PERIODS = (5, 10, 20)
NO_WEEKLY_FILTER = "No weekly filter"
WEEKLY_REQUIRED = "Weekly confirmation required"
WEEKLY_MODES = (NO_WEEKLY_FILTER, WEEKLY_REQUIRED)
PAPER_TEST_RSI_RANGE = (0, 30)
PAPER_TEST_HOLDING_SESSIONS = 5
PAPER_TEST_STOP_ATR = 1.5
PAPER_TEST_TARGET_R = 0.25
TRADE_COLUMNS = [
    "Weekly filter", "Max sessions", "Signal date", "Weekly status", "Entry date",
    "Exit date", "Held sessions", "Entry", "Exit", "Stop", "Target", "Exit reason",
    "Net P/L", "Net return",
]


def weekly_confirmation(close):
    weekly_close = close.resample("W-FRI").last().dropna()
    rsi, ema, wma = compute_hm(weekly_close)
    confirmed = (rsi > 50) & (ema > wma)
    enough_history = weekly_close.expanding().count() >= 30
    status = pd.Series("Insufficient history", index=weekly_close.index)
    status.loc[enough_history] = "Unconfirmed"
    status.loc[enough_history & confirmed] = "Confirmed"
    # A Friday-ending bar is available on that Friday's signal close.
    return status.reindex(close.index, method="ffill").fillna("Insufficient history")


def replay_exit(bars, momentum_lost, entry_index, max_sessions, stop, target):
    last_index = entry_index + max_sessions - 1
    for i in range(entry_index, min(last_index + 1, len(bars))):
        bar = bars[i]
        if i > entry_index and momentum_lost[i - 1]:
            return i, bar.Open, "RSI exit"
        if bar.Open <= stop:
            return i, bar.Open, "Stop loss"
        if bar.Open >= target:
            return i, bar.Open, "Target"
        # A daily bar cannot establish which level was touched first.
        if bar.Low <= stop:
            return i, stop, "Stop loss"
        if bar.High >= target:
            return i, target, "Target"
        if i == last_index:
            return i, bar.Close, "Time exit"
    return None


def reclaim_backtest(history, cost_bps, *, strategy=HM_RSI_RECLAIM):
    close = history["Close"]
    rsi, ema, wma = compute_hm(close)
    eligible = (close >= MIN_PRICE) & (history["Volume"] >= MIN_VOLUME)
    signals = reclaim_signals(strategy, rsi, ema, wma) & eligible
    signals.iloc[: MIN_SESSIONS - 1] = False
    momentum_lost = (rsi < ema) & (rsi < wma)
    return _replay_backtest(history, cost_bps, signals, momentum_lost)


def rsi_crossover_backtest(
    history, cost_bps, *, lower=0, upper=30, stop_atr=STOP_ATR_MULTIPLE, target_r=TARGET_R_MULTIPLE,
):
    signals, momentum_lost = _crossover_signals(history, lower, upper)
    return _replay_backtest(history, cost_bps, signals, momentum_lost, stop_atr=stop_atr, target_r=target_r)


def _crossover_signals(history, lower, upper):
    readings = stock_rsi_crossovers(history["Close"], lower, upper)
    signals = readings["Crossover"].eq("Bullish") & readings["RSI in range"]
    rsi = readings["RSI 9"]
    momentum_lost = (rsi < readings["EMA 3"]) & (rsi < readings["WMA 21"])
    return signals, momentum_lost


@dataclass
class _ReplayData:
    bars: list
    signal_indexes: list[int]
    weekly_status: list[str]
    atr: list[float]
    momentum_lost: list[bool]


def _prepare_replay(history, signals, momentum_lost):
    if history.index.tz is not None:
        history = history.tz_convert("Asia/Kolkata").tz_localize(None)
    return _ReplayData(
        bars=list(history.itertuples()),
        signal_indexes=signals.to_numpy().nonzero()[0].tolist(),
        weekly_status=weekly_confirmation(history["Close"]).tolist(),
        atr=average_true_range(history).tolist(),
        momentum_lost=momentum_lost.tolist(),
    )


def _validate_cost(cost_bps):
    if not 0 <= cost_bps < 10_000:
        raise ValueError("Trading costs must be between 0 and 10,000 basis points per side.")


def _validate_multipliers(values):
    if not values or not all(isfinite(value) and value > 0 for value in values):
        raise ValueError("Stop and target multipliers must be positive, finite numbers.")


def _replay_trades(prepared, cost, max_sessions, mode, stop_atr, target_r):
    bars = prepared.bars
    last_exit = -1
    for signal_index in prepared.signal_indexes:
        entry_index = signal_index + 1
        if entry_index <= last_exit or entry_index >= len(bars):
            continue
        status = prepared.weekly_status[signal_index]
        if mode == WEEKLY_REQUIRED and status != "Confirmed":
            continue

        entry = bars[entry_index].Open
        levels = long_atr_levels(entry, prepared.atr[signal_index], stop_atr, target_r)
        if levels is None:
            continue
        stop, target = levels
        exit_details = replay_exit(bars, prepared.momentum_lost, entry_index, max_sessions, stop, target)
        if exit_details is None:
            break
        last_exit, exit_price, reason = exit_details
        entry_cost = entry * (1 + cost)
        net_pnl = exit_price * (1 - cost) - entry_cost
        net_return = net_pnl / entry_cost
        yield net_return, {
            "Weekly filter": mode,
            "Max sessions": max_sessions,
            "Signal date": bars[signal_index].Index,
            "Weekly status": status,
            "Entry date": bars[entry_index].Index,
            "Exit date": bars[last_exit].Index,
            "Held sessions": last_exit - entry_index + 1,
            "Entry": entry,
            "Exit": exit_price,
            "Stop": stop,
            "Target": target,
            "Exit reason": reason,
            "Net P/L": net_pnl,
            "Net return": net_return * 100,
        }


def _replay_backtest(
    history, cost_bps, signals, momentum_lost, *, stop_atr=STOP_ATR_MULTIPLE, target_r=TARGET_R_MULTIPLE,
):
    _validate_cost(cost_bps)
    _validate_multipliers((stop_atr, target_r))
    prepared = _prepare_replay(history, signals, momentum_lost)
    cost = cost_bps / 10_000
    summary_rows = []
    trade_rows = []
    for max_sessions, mode in product(HOLDING_PERIODS, WEEKLY_MODES):
        net_returns = []
        for net_return, row in _replay_trades(prepared, cost, max_sessions, mode, stop_atr, target_r):
            net_returns.append(net_return)
            trade_rows.append(row)

        returns = pd.Series(net_returns, dtype=float)
        summary_rows.append({
            "Max sessions": max_sessions,
            "Weekly filter": mode,
            "Trades": len(returns),
            "Win rate": (returns > 0).mean() * 100,
            "Avg net return": returns.mean() * 100,
            "Compounded net return": ((1 + returns).prod() - 1) * 100 if len(returns) else None,
        })

    return pd.DataFrame(summary_rows), pd.DataFrame(trade_rows, columns=TRADE_COLUMNS)


@dataclass
class UniverseBacktest:
    comparison: pd.DataFrame
    eligible: int
    downloaded: int
    total: int
    first_session: pd.Timestamp | None
    last_session: pd.Timestamp | None
    short_histories: dict[str, int]
    unavailable: dict[str, str]


def reclaim_universe_backtest(market, as_of, cost_bps, *, strategy=HM_RSI_RECLAIM):
    replay = partial(reclaim_backtest, strategy=strategy)
    return _universe_backtest(market, as_of, cost_bps, replay, minimum_sessions=MIN_SESSIONS)


def rsi_crossover_universe_backtest(
    market, as_of, cost_bps, *, lower=0, upper=30, stop_atr=STOP_ATR_MULTIPLE, target_r=TARGET_R_MULTIPLE,
):
    replay = partial(rsi_crossover_backtest, lower=lower, upper=upper, stop_atr=stop_atr, target_r=target_r)
    return _universe_backtest(
        market, as_of, cost_bps, replay, minimum_sessions=1, require_complete_opens=True,
    )


def _universe_histories(market, as_of, minimum_sessions, require_complete_opens):
    required = ("Open", "High", "Low", "Close", "Volume")
    histories = {}
    short_histories = {}
    unavailable = dict(market.missing)

    for symbol, raw_history in market.prices.items():
        if not set(required).issubset(raw_history.columns):
            unavailable[symbol] = "Missing daily OHLCV columns."
            continue
        history = completed_daily_history(
            raw_history, as_of, required_columns=required[1:] if require_complete_opens else required,
        )
        if require_complete_opens and history["Open"].isna().any():
            unavailable[symbol] = "Missing opening prices in completed daily history."
            continue
        if len(history) < minimum_sessions:
            short_histories[symbol] = len(history)
            continue
        histories[symbol] = history
    return histories, short_histories, unavailable


@dataclass
class PaperTestScan:
    signals: pd.DataFrame
    last_session: pd.Timestamp | None
    downloaded: int
    total: int
    eligible: int
    short_histories: dict[str, int]
    unavailable: dict[str, str]


def rsi_crossover_paper_scan(market, as_of):
    histories, short_histories, unavailable = _universe_histories(
        market, as_of, minimum_sessions=1, require_complete_opens=True,
    )
    latest_by_symbol = {
        symbol: (history.index[-1].tz_convert("Asia/Kolkata").tz_localize(None)
                 if history.index.tz is not None else history.index[-1]).normalize()
        for symbol, history in histories.items()
    }
    signal_session = max(latest_by_symbol.values(), default=None)
    rows = []
    checked = 0
    for symbol, history in histories.items():
        if latest_by_symbol[symbol] != signal_session:
            unavailable[symbol] = f"Latest usable daily bar is {history.index[-1]:%d %b %Y}."
            continue
        latest = stock_rsi_crossovers(history["Close"], *PAPER_TEST_RSI_RANGE).iloc[-1]
        if latest["Crossover"] == "Insufficient history":
            unavailable[symbol] = "RSI crossover indicators unavailable on the signal session."
            continue
        checked += 1
        if latest["Crossover"] != "Bullish" or not latest["RSI in range"]:
            continue

        signal_atr = average_true_range(history).iloc[-1]
        raw = market.prices[symbol]
        entry_date, opening_price = _observed_next_open(raw["Open"], signal_session, as_of)
        if entry_date is None:
            entry_price = history["Close"].iloc[-1]
            entry_basis = "Signal close estimate"
        else:
            entry_price = opening_price
            entry_basis = "Next session open"
        levels = long_atr_levels(entry_price, signal_atr, PAPER_TEST_STOP_ATR, PAPER_TEST_TARGET_R)
        stop, target = levels if levels is not None else (float("nan"), float("nan"))
        rows.append({
            "Symbol": symbol.removesuffix(".NS"),
            "RSI 9": latest["RSI 9"],
            "ATR 14": signal_atr,
            "Entry session": pd.Timestamp(entry_date) if entry_date is not None else pd.NaT,
            "Entry basis": entry_basis,
            "Paper entry": entry_price,
            "Stop loss": stop,
            "Target": target,
            "Plan": "Levels available" if levels is not None else "No valid stop",
        })
    return PaperTestScan(
        signals=pd.DataFrame(rows).sort_values("Symbol", ignore_index=True) if rows else pd.DataFrame(),
        last_session=signal_session,
        downloaded=len(market.prices),
        total=len(market.prices) + len(market.missing),
        eligible=checked,
        short_histories=short_histories,
        unavailable=unavailable,
    )


def _observed_next_open(opens, signal_session, as_of):
    opens = opens.sort_index()
    sessions = opens.index
    if sessions.tz is not None:
        sessions = sessions.tz_convert("Asia/Kolkata").tz_localize(None)
    session_dates = sessions.normalize()
    signal_date = pd.Timestamp(signal_session.date())
    local_time = as_of.tz_convert("Asia/Kolkata").tz_localize(None)
    latest_open = local_time.normalize()
    if local_time < latest_open + pd.Timedelta(hours=9, minutes=15):
        latest_open -= pd.Timedelta(days=1)

    later = (session_dates > signal_date) & (session_dates <= latest_open)
    candidates = opens.loc[later]
    if candidates.empty:
        return None, None
    opening_price = candidates.iloc[0]
    if pd.isna(opening_price) or not isfinite(opening_price) or opening_price <= 0:
        return None, None
    return session_dates[later][0], opening_price


def _universe_backtest(market, as_of, cost_bps, replay, *, minimum_sessions, require_complete_opens=False):
    histories, short_histories, unavailable = _universe_histories(
        market, as_of, minimum_sessions, require_complete_opens,
    )
    summaries = [replay(history, cost_bps)[0] for history in histories.values()]

    comparison = []
    if summaries:
        per_stock = pd.concat(summaries, ignore_index=True)
        for (days, mode), rows in per_stock.groupby(["Max sessions", "Weekly filter"], sort=False):
            counts = rows["Trades"]
            trade_count = int(counts.sum())
            comparison.append({
                "Max sessions": days,
                "Weekly filter": mode,
                "Equal-weight net return": rows["Compounded net return"].fillna(0).mean(),
                "Trades": trade_count,
                "Win rate": (rows["Win rate"] * counts).sum() / trade_count if trade_count else None,
                "Avg net return": (rows["Avg net return"] * counts).sum() / trade_count if trade_count else None,
                "Stocks with trades": int((counts > 0).sum()),
            })

    return _universe_result(pd.DataFrame(comparison), market, histories, short_histories, unavailable)


def _universe_result(comparison, market, histories, short_histories, unavailable):
    return UniverseBacktest(
        comparison=comparison,
        eligible=len(histories),
        downloaded=len(market.prices),
        total=len(market.prices) + len(market.missing),
        first_session=min((history.index[0] for history in histories.values()), default=None),
        last_session=max((history.index[-1] for history in histories.values()), default=None),
        short_histories=short_histories,
        unavailable=unavailable,
    )


def rsi_crossover_exit_sweep(market, as_of, cost_bps, stops, targets, *, lower, upper, max_sessions, mode):
    if max_sessions not in HOLDING_PERIODS or mode not in WEEKLY_MODES:
        raise ValueError("Select a supported holding limit and weekly confirmation mode.")
    variant = (max_sessions, mode)
    return _rsi_crossover_exit_sweeps(market, as_of, cost_bps, stops, targets, lower, upper, (variant,))[variant]


def rsi_crossover_exit_sweep_comparison(market, as_of, cost_bps, stops, targets, *, lower, upper):
    results = _rsi_crossover_exit_sweeps(
        market, as_of, cost_bps, stops, targets, lower, upper, product(HOLDING_PERIODS, WEEKLY_MODES),
    )
    rows = []
    for (days, mode), result in results.items():
        ranked = result.comparison
        winner = ranked.iloc[0] if not ranked.empty else {}
        rows.append({
            "Max sessions": days,
            "Weekly filter": mode,
            "Qualifying settings": len(ranked),
            "Stop loss (× ATR)": winner.get("Stop loss (× ATR)"),
            "Target (R)": winner.get("Target (R)"),
            "Trades": winner.get("Trades"),
            "Win rate": winner.get("Win rate"),
            "Equal-weight net return": winner.get("Equal-weight net return"),
            "Avg net return": winner.get("Avg net return"),
        })
    return replace(next(iter(results.values())), comparison=pd.DataFrame(rows))


def _rsi_crossover_exit_sweeps(market, as_of, cost_bps, stops, targets, lower, upper, variants):
    _validate_cost(cost_bps)
    _validate_multipliers(stops)
    _validate_multipliers(targets)
    histories, short_histories, unavailable = _universe_histories(
        market, as_of, minimum_sessions=1, require_complete_opens=True,
    )
    prepared = []
    for history in histories.values():
        signals, momentum_lost = _crossover_signals(history, lower, upper)
        if signals.any():
            prepared.append(_prepare_replay(history, signals, momentum_lost))

    pairs = tuple(product(dict.fromkeys(stops), dict.fromkeys(targets)))
    cost = cost_bps / 10_000
    results = {}
    for max_sessions, mode in variants:
        ranked = _rank_exit_pairs(prepared, len(histories), cost, pairs, max_sessions, mode)
        results[max_sessions, mode] = _universe_result(ranked, market, histories, short_histories, unavailable)
    return results


def _rank_exit_pairs(prepared, eligible_count, cost, pairs, max_sessions, mode):
    ranking = []
    for stop_atr, target_r in pairs:
        pooled = []
        net_return = 0.0
        stocks_with_trades = 0
        for stock in prepared:
            returns = [
                net for net, _ in _replay_trades(stock, cost, max_sessions, mode, stop_atr, target_r)
            ]
            if returns:
                pooled.extend(returns)
                net_return += prod(1 + net for net in returns) - 1
                stocks_with_trades += 1
        if not pooled or net_return <= 0:
            continue
        avg_net_return = fmean(pooled)
        if avg_net_return > 0:
            ranking.append({
                "Stop loss (× ATR)": stop_atr,
                "Target (R)": target_r,
                "Trades": len(pooled),
                "Win rate": 100 * sum(net > 0 for net in pooled) / len(pooled),
                "Equal-weight net return": 100 * net_return / eligible_count,
                "Avg net return": 100 * avg_net_return,
                "Stocks with trades": stocks_with_trades,
            })

    ranked = pd.DataFrame(ranking)
    if not ranked.empty:
        ranked = ranked.sort_values(
            ["Win rate", "Equal-weight net return"], ascending=False, kind="stable", ignore_index=True,
        )
        ranked.insert(0, "Rank", range(1, len(ranked) + 1))
    return ranked
