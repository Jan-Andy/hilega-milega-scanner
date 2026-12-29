"""Rank current Home setups and screen recent company headlines."""
from dataclasses import dataclass, replace
from math import isfinite
import re
from urllib.parse import urlsplit

import pandas as pd
import requests
import yfinance as yf
from yfinance.exceptions import YFException

from chart_patterns import (
    PATTERNS, RANGE_BREAKDOWN, RANGE_BREAKOUT, SCANNER_MIN_RELATIVE_VOLUME, PatternRules,
    _daily_bars, _market_calendar, _scan_pattern_histories,
)
from hm_scanner import BREAKDOWN, BREAKOUT, BREAKOUT_SESSIONS, DAILY_CROSSOVER, DAILY_WEEKLY, USER_AGENT, breakout_reference
from market_overview import BEARISH, BULLISH
from stock_strategy import _watchlist_range_status, _watchlist_trade_reference, average_true_range

SHORTLIST_SIZE = 2
NEWS_DAYS = 7
NSE_DISCLOSURES = "https://www.nseindia.com/companies-listing/corporate-filings-announcements"
NSE_DISCLOSURES_FEED = "https://www.nseindia.com/api/corporate-announcements"
FAMILY = {DAILY_WEEKLY: DAILY_CROSSOVER, RANGE_BREAKOUT: BREAKOUT, RANGE_BREAKDOWN: BREAKDOWN}
POSITIVE = re.compile(
    r"\b(?:"
    r"(?:profit|earnings|revenue|sales)\s+(?:rise[sn]?|rose|surge[sd]?|grow[sn]?|grew|jump[sd]?|up|increas\w+)"
    r"|beat[sn]?\s+(?:(?:profit|earnings|revenue|analyst)\s+)?(?:estimates|expectations)"
    r"|(?:wins?|bags?|secures?|awarded)\s+(?:an?\s+)?(?:new\s+)?(?:\w+\s+){0,4}(?:order|contract)"
    r"|(?:raises?|raised)\s+(?:its\s+)?(?:guidance|outlook)|credit rating upgrade"
    r")\b", re.I,
)
NEGATIVE = re.compile(
    r"\b(?:"
    r"(?:profit|earnings|revenue|sales)\s+(?:falls?|fell|drop\w*|slump\w*|declin\w+|down|decreas\w+)"
    r"|miss(?:es|ed)?\s+(?:(?:profit|earnings|revenue|analyst)\s+)?(?:estimates|expectations)"
    r"|(?:cuts?|lowers?|lowered)\s+(?:its\s+)?(?:guidance|outlook)|credit rating downgrade"
    r"|profit warning|fraud (?:probe|investigation|allegations?)|product recall|loan default|insolvency"
    r")\b", re.I,
)
COMPANY_SUFFIX = re.compile(r"\s+(?:private limited|pvt ltd|limited|ltd\.?|inc\.?)$", re.I)


@dataclass(frozen=True)
class HomeTradePlan:
    entry_low: float
    entry_high: float
    stop: float
    target: float
    reference: str
    reference_price: float


@dataclass(frozen=True)
class HomeSetup:
    symbol: str
    side: str
    close: float
    families: int
    relative_volume: float | None
    matches: tuple[str, ...]
    plan: HomeTradePlan | None = None


@dataclass(frozen=True)
class HomePriceStatus:
    price: float
    timestamp: pd.Timestamp
    is_quote: bool
    status: str


def latest_setup_price(candidate, signal_session, checked_at, quotes=None):
    price = candidate.close
    timestamp = signal_session
    is_quote = False
    symbol = f"{candidate.symbol}.NS"
    if quotes is not None and symbol in quotes.prices.index and "lastPrice" in quotes.prices:
        recent = quotes.prices.at[symbol, "lastPrice"]
        reported = quotes.timestamp if quotes.quote_times is None else quotes.quote_times.get(symbol)
        if pd.notna(recent) and isfinite(recent) and recent > 0 and pd.notna(reported):
            reported = reported.tz_convert("Asia/Kolkata")
            today = checked_at.tz_convert("Asia/Kolkata").date()
            if signal_session.date() < reported.date() == today and reported <= checked_at:
                price, timestamp, is_quote = float(recent), reported, True

    plan = candidate.plan
    if plan is None:
        status = "Plan unavailable"
    else:
        bullish = candidate.side == "Buy"
        edge = plan.entry_high if bullish else plan.entry_low
        status = _watchlist_range_status(price, plan.reference_price, edge, plan.stop, plan.target, bullish=bullish)
        if status == "Invalidation reached":
            status = "Stop loss reached"
    return HomePriceStatus(price, timestamp, is_quote, status)


@dataclass(frozen=True)
class CompanyHeadline:
    title: str
    publisher: str
    url: str
    published: pd.Timestamp
    cue: str


@dataclass(frozen=True)
class CompanyNews:
    headlines: tuple[CompanyHeadline, ...]
    filings: tuple[CompanyHeadline, ...]
    unavailable: tuple[str, ...] = ()


def _chart_matches(overview, as_of):
    daily = {symbol: _daily_bars(bars, as_of) for symbol, bars in overview.histories.items()}
    daily = {symbol: bars for symbol, bars in daily.items() if not bars.empty}
    calendar = _market_calendar(daily)
    if calendar.empty:
        return
    rules = PatternRules(min_volume_ratio=SCANNER_MIN_RELATIVE_VOLUME)
    for interval in ("Daily", "Weekly"):
        patterns = _scan_pattern_histories(daily, calendar, overview.total, as_of, interval, rules, PATTERNS, 1)
        for signal in patterns.signals:
            symbol = signal.symbol.removesuffix(".NS")
            side = BULLISH if signal.side == "Buy" else BEARISH
            if interval == "Daily":
                if signal.date != overview.session:
                    continue
                label = f"{signal.pattern} (daily)"
            else:
                close = overview.histories[signal.symbol]["Close"].iat[-1]
                if (side == BULLISH and close <= signal.level) or (side == BEARISH and close >= signal.level):
                    continue
                label = f"{signal.pattern} (week ending {signal.date:%d %b})"
            yield symbol, side, signal.pattern, label, signal.level


def _home_trade_plan(candidate, bars, strategies, chart_levels):
    bullish = candidate.side == "Buy"
    reference = BREAKOUT if bullish else BREAKDOWN
    level = candidate.close
    basis = "Signal close"
    price_break = breakout_reference(bars, bearish=not bullish) if reference in strategies else None
    if price_break is not None:
        level = price_break[0]
        basis = f"{BREAKOUT_SESSIONS}-session {'breakout' if bullish else 'breakdown'}"
    elif chart_levels:
        basis, level = min(chart_levels.items(), key=lambda item: (abs(candidate.close - item[1]), item[0]))

    ohlc = bars.reindex(columns=["High", "Low", "Close"]).dropna()
    if ohlc.empty or ohlc.index[-1] != bars.index[-1] or not isfinite(level) or level <= 0:
        return None
    atr = average_true_range(ohlc).iat[-1]
    edge, stop, target = _watchlist_trade_reference(level, atr, bullish=bullish)
    if not all(isfinite(price) for price in (edge, stop, target)):
        return None
    low, high = sorted((level, edge))
    return HomeTradePlan(low, high, stop, target, basis, level)


def rank_home_setups(overview, as_of):
    """Select up to two distinct stocks by technical agreement across both directions."""
    matches = {BULLISH: {}, BEARISH: {}}
    for strategy, table in overview.groups.items():
        for symbol, side in table[["Symbol", "Signal"]].itertuples(index=False, name=None):
            if side in matches:
                matches[side].setdefault(symbol, {})[strategy] = strategy
    chart_levels = {}
    for symbol, side, name, label, level in _chart_matches(overview, as_of):
        matches[side].setdefault(symbol, {})[label] = name
        chart_levels.setdefault(symbol, {})[label] = level

    candidates = []
    for side, opposite in ((BULLISH, BEARISH), (BEARISH, BULLISH)):
        for symbol, strategies in matches[side].items():
            if symbol in matches[opposite]:
                continue
            bars = overview.histories.get(f"{symbol}.NS")
            if bars is None:
                continue
            previous_volume = bars["Volume"].iloc[-BREAKOUT_SESSIONS - 1:-1]
            base = previous_volume.mean()
            volume_ratio = float(bars["Volume"].iat[-1] / base) if len(previous_volume) == BREAKOUT_SESSIONS and base > 0 else None
            families = {FAMILY.get(name, name) for name in strategies.values()}
            candidates.append(HomeSetup(
                symbol, "Buy" if side == BULLISH else "Sell", float(bars["Close"].iat[-1]),
                len(families), volume_ratio, tuple(strategies),
            ))
    ranked = sorted(
        candidates, key=lambda row: (-row.families, -(row.relative_volume or 0), row.symbol),
    )[:SHORTLIST_SIZE]
    return [
        replace(candidate, plan=_home_trade_plan(
            candidate, overview.histories[f"{candidate.symbol}.NS"],
            matches[BULLISH if candidate.side == "Buy" else BEARISH][candidate.symbol].values(),
            chart_levels.get(candidate.symbol, {}),
        ))
        for candidate in ranked
    ]


def _headline_cue(title):
    positive = bool(POSITIVE.search(title))
    negative = bool(NEGATIVE.search(title))
    if positive and negative:
        return "Mixed cue"
    if positive:
        return "Positive cue"
    if negative:
        return "Negative cue"
    return "Unclassified"


def _is_related(item, symbol, company, title):
    related = (item.get("finance") or {}).get("stockTickers") or item.get("relatedTickers") or []
    tickers = {row.get("symbol") if isinstance(row, dict) else row for row in related}
    code = symbol.removesuffix(".NS")
    if tickers.intersection({symbol, f"{code}.BO", code}):
        return True
    name = COMPANY_SUFFIX.sub("", company).strip()
    headline = f"{title} {item.get('summary') or ''}"
    keywords = (keyword for keyword in (name, code) if len(keyword) >= 3)
    return any(re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", headline, re.I) for keyword in keywords)


def _headline_url(item):
    for url in ((item.get("canonicalUrl") or {}).get("url"), (item.get("clickThroughUrl") or {}).get("url"), item.get("link")):
        if not isinstance(url, str):
            continue
        try:
            location = urlsplit(url)
            if location.scheme in {"https", "http"} and location.hostname and not location.username:
                return url
        except ValueError:
            continue
    return None


def parse_company_news(items, symbol, company, as_of):
    """Keep recent, attributed headlines linked to the requested stock."""
    from_time = as_of - pd.Timedelta(days=NEWS_DAYS)
    headlines = {}
    for row in items:
        if not isinstance(row, dict):
            continue
        item = row.get("content") or row
        title = " ".join(str(item.get("title") or "").split())
        if not title or not _is_related(item, symbol, company, title):
            continue
        timestamp = item.get("pubDate") or item.get("displayTime") or item.get("providerPublishTime")
        published = pd.to_datetime(
            timestamp, unit="s" if isinstance(timestamp, (int, float)) else None, utc=True, errors="coerce",
        )
        url = _headline_url(item)
        if not url or pd.isna(published) or not from_time <= published <= as_of:
            continue
        publisher = (item.get("provider") or {}).get("displayName") or item.get("publisher") or urlsplit(url).hostname
        article = CompanyHeadline(title, str(publisher), url, published, _headline_cue(title))
        key = title.casefold()
        if key not in headlines or article.published > headlines[key].published:
            headlines[key] = article
    return sorted(headlines.values(), key=lambda article: article.published, reverse=True)[:3]


def _nse_filings(symbol, as_of):
    local = as_of.tz_convert("Asia/Kolkata")
    start = local - pd.Timedelta(days=NEWS_DAYS)
    params = {
        "index": "equities", "symbol": symbol,
        "from_date": start.strftime("%d-%m-%Y"), "to_date": local.strftime("%d-%m-%Y"),
    }
    headers = {"User-Agent": USER_AGENT, "Referer": NSE_DISCLOSURES, "Accept": "application/json"}
    with requests.Session() as session:
        session.get(NSE_DISCLOSURES, headers=headers, timeout=6).raise_for_status()
        response = session.get(NSE_DISCLOSURES_FEED, params=params, headers=headers, timeout=6)
        response.raise_for_status()
        return _parse_nse_filings(response.json(), symbol, local)


def _parse_nse_filings(records, symbol, as_of):
    if not isinstance(records, list):
        raise ValueError("NSE announcements did not return a list.")
    filings = {}
    start = as_of - pd.Timedelta(days=NEWS_DAYS)
    for row in records:
        if row.get("symbol") != symbol:
            continue
        published = pd.to_datetime(row.get("an_dt"), format="%d-%b-%Y %H:%M:%S", errors="coerce")
        if pd.isna(published):
            continue
        published = published.tz_localize("Asia/Kolkata")
        if not start <= published <= as_of:
            continue
        title = " ".join(str(row.get("desc") or "").split())
        if not title:
            continue
        details = str(row.get("attchmntText") or "")
        url = _headline_url({"link": row.get("attchmntFile")})
        if not url:
            url = NSE_DISCLOSURES
        filings[(url, title)] = CompanyHeadline(title, "NSE company filing", url, published, _headline_cue(f"{title} {details}"))
    return sorted(filings.values(), key=lambda filing: filing.published, reverse=True)[:2]


def recent_company_news(symbol, company, as_of):
    unavailable = []
    try:
        items = yf.Ticker(symbol).get_news(count=12, tab="news")
        headlines = parse_company_news(items, symbol, company, as_of)
    except (ValueError, KeyError, OSError, YFException):
        headlines = []
        unavailable.append("Yahoo Finance")
    try:
        filings = _nse_filings(symbol.removesuffix(".NS"), as_of)
    except (requests.RequestException, ValueError, KeyError):
        filings = []
        unavailable.append("NSE company filings")
    return CompanyNews(tuple(headlines), tuple(filings), tuple(unavailable))
