"""Market Desk price estimates for holdings imported from Kite."""
from dataclasses import dataclass
from math import isfinite

import pandas as pd
import requests
import yfinance as yf
from yfinance.exceptions import YFException

from hm_scanner import get_nifty500_quotes, nse_cash_session
from stock_strategy import completed_daily_cutoff

MARKET_TZ = "Asia/Kolkata"
STALE_AFTER = pd.Timedelta(minutes=45)
_EXCHANGE_SUFFIX = {"NSE": ".NS", "BSE": ".BO"}
_FEED_ERRORS = (requests.RequestException, YFException, ValueError, TypeError, KeyError, OSError)


@dataclass(frozen=True)
class HoldingQuote:
    price: float
    timestamp: pd.Timestamp
    source: str


def freshness_cutoff(as_of):
    """Use the normal session clock, capped at the most recent weekday close."""
    local = as_of.tz_convert(MARKET_TZ)
    open_time = local.normalize() + pd.Timedelta(hours=9, minutes=15)
    if local.weekday() >= 5 or local < open_time:
        reference = (local.normalize() - pd.offsets.BDay()).normalize() + pd.Timedelta(hours=15, minutes=30)
    else:
        close_time = local.normalize() + pd.Timedelta(hours=15, minutes=30)
        reference = min(local, close_time)
        if local < open_time + STALE_AFTER:
            return (local.normalize() - pd.offsets.BDay()).normalize() + pd.Timedelta(hours=15, minutes=30) - STALE_AFTER
    return reference - STALE_AFTER


def _holding_quote(price, timestamp, source, as_of):
    if pd.isna(price) or not isfinite(price) or price <= 0 or pd.isna(timestamp) or timestamp > as_of:
        return None
    return HoldingQuote(float(price), timestamp, source)


def _nse_quotes(instruments):
    quotes = {}
    if not any(exchange == "NSE" for exchange, _ in instruments):
        return quotes
    try:
        snapshot = get_nifty500_quotes()
    except _FEED_ERRORS:
        return quotes
    as_of = pd.Timestamp.now(tz=MARKET_TZ)
    for exchange, symbol in instruments:
        ticker = f"{symbol}.NS"
        if exchange == "NSE" and ticker in snapshot.prices.index and snapshot.quote_times is not None:
            quote = _holding_quote(
                snapshot.prices.at[ticker, "lastPrice"], snapshot.quote_times.at[ticker], "NSE", as_of,
            )
            if quote is not None:
                quotes[exchange, symbol] = quote
    return quotes


def _yahoo_quotes(instruments, quotes):
    cutoff = freshness_cutoff(pd.Timestamp.now(tz=MARKET_TZ))
    tickers = {
        symbol + _EXCHANGE_SUFFIX[exchange]: (exchange, symbol)
        for exchange, symbol in instruments
        if exchange in _EXCHANGE_SUFFIX and (
            (exchange, symbol) not in quotes or quotes[exchange, symbol].timestamp < cutoff
        )
    }
    if not tickers:
        return

    try:
        data = yf.download(
            sorted(tickers), period="5d", interval="5m", auto_adjust=False, ignore_tz=False,
            group_by="ticker", multi_level_index=True, progress=False, threads=4, timeout=8,
        )
    except _FEED_ERRORS:
        return
    if data.empty or not isinstance(data.index, pd.DatetimeIndex) or data.index.tz is None:
        return

    as_of = pd.Timestamp.now(tz=MARKET_TZ)
    local_times = data.index.tz_convert(MARKET_TZ)
    data = data.loc[local_times <= as_of].sort_index()
    for ticker, instrument in tickers.items():
        close = data.get((ticker, "Close"))
        if close is None:
            continue
        close = close.loc[close.gt(0) & close.lt(float("inf"))]
        if close.empty:
            continue
        quote = HoldingQuote(float(close.iloc[-1]), close.index[-1].tz_convert(MARKET_TZ), "Yahoo Finance")
        if instrument not in quotes or quote.timestamp > quotes[instrument].timestamp:
            quotes[instrument] = quote


def _fill_nse_closes(holdings, quotes):
    missing = {
        (symbol, isin) for exchange, symbol, isin in holdings if exchange == "NSE" and (exchange, symbol) not in quotes
    }
    if not missing:
        return

    as_of = pd.Timestamp.now(tz=MARKET_TZ)
    cutoff = completed_daily_cutoff(as_of)
    # A recent cash archive can price listed bonds and other securities without intraday bars.
    for date in reversed(pd.bdate_range(end=cutoff - pd.Timedelta(days=1), periods=5)):
        try:
            archive = nse_cash_session(date)
        except _FEED_ERRORS:
            continue
        if archive is None:
            continue
        matches = archive.loc[archive["ISIN"].isin({isin for _, isin in missing}) & archive["Volume"].gt(0)]
        close_time = date.tz_localize(MARKET_TZ) + pd.Timedelta(hours=15, minutes=30)
        for symbol, series, isin, price in matches[["TckrSymb", "SctySrs", "ISIN", "Close"]].itertuples(
            index=False, name=None,
        ):
            # Kite includes the series suffix for securities such as SGBSEP29VI-GB.
            ticker = symbol if series in ("EQ", "BE") and (symbol, isin) in missing else f"{symbol}-{series}"
            quote = _holding_quote(price, close_time, "NSE session close", as_of)
            if quote is not None and (ticker, isin) in missing:
                quotes["NSE", ticker] = quote
                missing.remove((ticker, isin))
        if not missing:
            break


def load_holding_quotes(holdings):
    instruments = tuple(sorted({(exchange, symbol) for exchange, symbol, _ in holdings}))
    quotes = _nse_quotes(instruments)
    _yahoo_quotes(instruments, quotes)
    _fill_nse_closes(holdings, quotes)
    return quotes


def value_holdings(holdings, quotes, as_of):
    cutoff = freshness_cutoff(as_of)
    valued = []
    for holding in holdings:
        quote = quotes.get((holding["exchange"], holding["tradingsymbol"]))
        price = quote.price if quote else None
        units = holding["quantity"] + holding["t1_quantity"]
        average_price = holding["average_price"]
        value = units * price if price is not None else None
        pnl = units * (price - average_price) if price is not None and average_price > 0 else None
        status = "Missing" if quote is None else "Stale" if quote.timestamp < cutoff else "Current"
        valued.append({
            "Symbol": holding["tradingsymbol"],
            "Exchange": holding["exchange"],
            "Quantity": holding["quantity"],
            "T1 quantity": holding["t1_quantity"],
            "Average buy price (₹)": average_price,
            "Market Desk price (₹)": price,
            "Price status": status,
            "Price time (IST)": quote.timestamp.strftime("%d %b %Y %H:%M") if quote else None,
            "Price source": quote.source if quote else None,
            "Estimated value (₹)": value,
            "Estimated P/L (₹)": pnl,
        })
    return pd.DataFrame(valued)
