from dataclasses import dataclass

import pandas as pd

from hm_scanner import HM_RSI_RECLAIM, MIN_PRICE, MIN_SESSIONS, MIN_VOLUME, compute_hm, reclaim_signals
from stock_strategy import STOP_ATR_MULTIPLE, TARGET_R_MULTIPLE, average_true_range, completed_daily_history

HOLDING_PERIODS = (5, 10, 20)
NO_WEEKLY_FILTER = "No weekly filter"
WEEKLY_REQUIRED = "Weekly confirmation required"
WEEKLY_MODES = (NO_WEEKLY_FILTER, WEEKLY_REQUIRED)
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
    if not 0 <= cost_bps < 10_000:
        raise ValueError("Trading costs must be between 0 and 10,000 basis points per side.")
    if history.index.tz is not None:
        history = history.tz_convert("Asia/Kolkata").tz_localize(None)
    close = history["Close"]
    rsi, ema, wma = compute_hm(close)
    eligible = (close >= MIN_PRICE) & (history["Volume"] >= MIN_VOLUME)
    signals = reclaim_signals(strategy, rsi, ema, wma) & eligible
    signal_indexes = signals.to_numpy().nonzero()[0]
    signal_indexes = signal_indexes[signal_indexes >= MIN_SESSIONS - 1]
    weekly_status = weekly_confirmation(close)
    risk = (STOP_ATR_MULTIPLE * average_true_range(history)).to_numpy()
    momentum_lost = ((rsi < ema) & (rsi < wma)).to_numpy()
    bars = list(history.itertuples())
    cost = cost_bps / 10_000

    summary_rows = []
    trade_rows = []
    for max_sessions in HOLDING_PERIODS:
        for mode in WEEKLY_MODES:
            last_exit = -1
            net_returns = []
            for signal_index in signal_indexes:
                entry_index = signal_index + 1
                if entry_index <= last_exit or entry_index >= len(bars):
                    continue
                status = weekly_status.iloc[signal_index]
                if mode == WEEKLY_REQUIRED and status != "Confirmed":
                    continue

                entry = bars[entry_index].Open
                stop = entry - risk[signal_index]
                if not 0 < stop < entry:
                    continue
                target = entry + TARGET_R_MULTIPLE * risk[signal_index]
                exit_details = replay_exit(bars, momentum_lost, entry_index, max_sessions, stop, target)
                if exit_details is None:
                    break
                last_exit, exit_price, reason = exit_details
                entry_cost = entry * (1 + cost)
                net_pnl = exit_price * (1 - cost) - entry_cost
                net_return = net_pnl / entry_cost
                net_returns.append(net_return)
                trade_rows.append({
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
                })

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
    required = ("Open", "High", "Low", "Close", "Volume")
    summaries = []
    starts, ends = [], []
    short_histories = {}
    unavailable = dict(market.missing)

    for symbol, raw_history in market.prices.items():
        if not set(required).issubset(raw_history.columns):
            unavailable[symbol] = "Missing daily OHLCV columns."
            continue
        history = completed_daily_history(raw_history, as_of, required_columns=required)
        if len(history) < MIN_SESSIONS:
            short_histories[symbol] = len(history)
            continue

        summary, _trades = reclaim_backtest(history, cost_bps, strategy=strategy)
        summaries.append(summary)
        starts.append(history.index[0])
        ends.append(history.index[-1])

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

    return UniverseBacktest(
        comparison=pd.DataFrame(comparison),
        eligible=len(summaries),
        downloaded=len(market.prices),
        total=len(market.prices) + len(market.missing),
        first_session=min(starts, default=None),
        last_session=max(ends, default=None),
        short_histories=short_histories,
        unavailable=unavailable,
    )
