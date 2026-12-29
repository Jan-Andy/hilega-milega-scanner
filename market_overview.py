"""Run the Home market scanners on one common trading-session snapshot."""
from dataclasses import dataclass, field

import pandas as pd
import requests

from hm_scanner import (
    BREAKDOWN, BREAKOUT_SESSIONS, DAILY_CROSSOVER, DAILY_WEEKLY, MarketHistory,
    WEEKLY_TREND, get_symbols, nse_cash_session, scan_strategy,
)
from reclaim_backtest import rsi_crossover_paper_scan
from stock_strategy import completed_daily_cutoff, completed_daily_history

PAPER_TEST = "5-Day RSI Paper-Test Scanner"
BULLISH = "Bullish"
BEARISH = "Bearish"
TREND = "Bullish trend"
TOP_LIMIT = 10


@dataclass
class MarketOverview:
    session: pd.Timestamp | None
    covered: int
    total: int
    missing: tuple[str, ...]
    off_session: tuple[str, ...]
    recovered: tuple[str, ...]
    groups: dict[str, pd.DataFrame]
    top_buys: pd.DataFrame
    top_sells: pd.DataFrame
    mixed: tuple[str, ...]
    histories: dict[str, pd.DataFrame] = field(default_factory=dict)


def _completed_histories(market, as_of):
    completed = {}
    for symbol, history in market.prices.items():
        if not {"Close", "Volume"}.issubset(history.columns):
            continue
        bars = completed_daily_history(history, as_of, required_columns=("Close", "Volume"))
        if not bars.empty:
            if bars.index.tz is not None:
                bars = bars.tz_convert("Asia/Kolkata").tz_localize(None)
            completed[symbol] = bars

    return completed


def _restore_exchange_bars(completed, session):
    recent_days = pd.date_range(end=session, periods=8)
    stale = {
        symbol: bars for symbol, bars in completed.items()
        if recent_days[0] <= bars.index[-1].normalize() < session
    }
    if not stale:
        return ()

    try:
        series = get_symbols("NIFTY500")
        dates = recent_days[recent_days >= min(bars.index[-1].normalize() for bars in stale.values())]
        archives = [frame for date in dates if (frame := nse_cash_session(date, include_open=True)) is not None]
    except (requests.RequestException, ValueError, KeyError):
        return ()
    if not archives or archives[-1]["Date"].iat[0] != session:
        return ()

    official = pd.concat(archives, ignore_index=True)
    archive_dates = official["Date"].drop_duplicates().sort_values()
    official["Symbol"] = official["TckrSymb"].str.strip() + ".NS"
    official = official.loc[official["SctySrs"].str.strip().eq(official["Symbol"].map(series))]
    candles = ["Open", "High", "Low", "Close", "Volume"]
    restored = []
    for symbol, bars in stale.items():
        last = bars.index[-1].normalize()
        exchange = official.loc[official["Symbol"].eq(symbol)].set_index("Date")
        dates = archive_dates.loc[archive_dates.ge(last)]
        if exchange.index.has_duplicates or last not in exchange.index or not dates.isin(exchange.index).all():
            continue
        segment = exchange.loc[dates, candles]
        if segment.isna().any().any() or abs(segment.at[last, "Close"] - bars["Close"].iat[-1]) >= 0.01:
            continue
        if not segment[["Open", "High", "Low", "Close"]].gt(0).all().all() or not segment["Volume"].ge(0).all():
            continue
        completed[symbol] = pd.concat([bars, segment.iloc[1:]])
        restored.append(symbol)
    return tuple(sorted(restored))


def scan_market_overview(market, as_of, strategies, *, use_exchange_fallback=False, include_histories=False):
    completed = _completed_histories(market, as_of)
    session = max((bars.index[-1].normalize() for bars in completed.values()), default=None)
    recovered = _restore_exchange_bars(completed, session) if use_exchange_fallback and session is not None else ()
    prices = {symbol: bars for symbol, bars in completed.items() if bars.index[-1].normalize() == session}
    cutoff = completed_daily_cutoff(as_of) - pd.Timedelta(days=1)
    groups = {}
    for strategy in (*strategies, BREAKDOWN):
        matches = scan_strategy(prices, strategy, completed_through=cutoff)
        if "Signal" not in matches:
            side = BEARISH if strategy == BREAKDOWN else TREND if strategy == WEEKLY_TREND else BULLISH
            matches.insert(1, "Signal", side)
        groups[strategy] = matches

    # Use the same symbols and signal session for the paper-test scanner. Keep newer opening
    # prices available so its paper entry can use the next open when the provider has it.
    paper_prices = {symbol: market.prices[symbol] for symbol in prices}
    paper_prices.update({symbol: prices[symbol] for symbol in recovered})
    paper_scan = rsi_crossover_paper_scan(MarketHistory(paper_prices, set(), {}), as_of)
    paper_matches = pd.DataFrame(columns=["Symbol"])
    if paper_scan.last_session == session and not paper_scan.signals.empty:
        paper_matches = paper_scan.signals
    groups[PAPER_TEST] = paper_matches.assign(Signal=BULLISH)

    directional = {BULLISH: {}, BEARISH: {}}
    for strategy, matches in groups.items():
        for symbol, side in matches[["Symbol", "Signal"]].itertuples(index=False, name=None):
            if side in directional:
                directional[side].setdefault(symbol, []).append(strategy)

    bullish, bearish = directional[BULLISH], directional[BEARISH]
    mixed = tuple(sorted(bullish.keys() & bearish.keys()))
    return MarketOverview(
        session, len(prices), len(market.prices.keys() | market.missing.keys()),
        tuple(sorted(market.missing)), tuple(sorted(market.prices.keys() - prices.keys())), recovered, groups,
        _top_setups(bullish, bearish, prices), _top_setups(bearish, bullish, prices), mixed,
        prices if include_histories else {},
    )


def _top_setups(matches, opposite, prices):
    rows = []
    for symbol in sorted(matches.keys() - opposite.keys()):
        strategies = matches[symbol]
        history = prices[f"{symbol}.NS"]
        previous_volume = history["Volume"].iloc[-(BREAKOUT_SESSIONS + 1):-1]
        baseline = previous_volume.mean()
        relative_volume = (
            float(history["Volume"].iloc[-1] / baseline)
            if len(previous_volume) == BREAKOUT_SESSIONS and baseline > 0 else None
        )
        rows.append(setup_candidate(symbol, strategies, history["Close"].iloc[-1], relative_volume))
    return rank_setup_candidates(rows)


def setup_candidate(symbol, strategies, close, relative_volume):
    families = {DAILY_CROSSOVER if strategy == DAILY_WEEKLY else strategy for strategy in strategies}
    return {
        "Symbol": symbol,
        "Close (₹)": round(float(close), 2),
        "Signal families": len(families),
        "Relative volume": relative_volume,
        "Matched strategies": " · ".join(strategies),
    }


def rank_setup_candidates(rows):
    columns = ["Symbol", "Close (₹)", "Signal families", "Relative volume", "Matched strategies"]
    return pd.DataFrame(rows, columns=columns).sort_values(
        ["Signal families", "Relative volume", "Symbol"], ascending=[False, False, True], na_position="last",
    ).head(TOP_LIMIT).reset_index(drop=True)
