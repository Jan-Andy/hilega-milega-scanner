from dataclasses import dataclass
from math import isfinite, sqrt
from numbers import Real
from statistics import median

import pandas as pd
import requests
import yfinance as yf
from yfinance.exceptions import YFException

from hm_scanner import SMA_SLOW_SESSIONS, download_history, get_nifty500_sectors, get_symbols, read_listings_csv
from stock_strategy import completed_daily_cutoff, completed_daily_history, parse_nse_symbol

QUALITY50_CSV = "https://www.niftyindices.com/IndexConstituent/ind_nifty500Quality50_list.csv"
SHORTLIST_SIZE = 6
NSE_SYMBOL_PE_CSV = "https://nsearchives.nseindia.com/content/equities/peDetail/PE_{date:%d%m%y}.csv"
MIN_SECTOR_PEERS = 3


@dataclass
class LongTermShortlist:
    session: pd.Timestamp | None
    universe: int
    compared: int
    passed_trend: int
    candidates: pd.DataFrame


@dataclass(frozen=True)
class CompanyResearch:
    quarter_end: pd.Timestamp | None
    revenue: float | None
    net_income: float | None
    diluted_eps: float | None
    financial_currency: str | None
    price_to_book: float | None
    market_cap: float | None
    price_currency: str | None
    quote_time: pd.Timestamp | None
    revenue_yoy: float | None = None
    eps_yoy: float | None = None


@dataclass(frozen=True)
class SectorValuation:
    stock_pe: float | None = None
    sector_pe: float | None = None
    peers: int = 0


@dataclass(frozen=True)
class LongTermDecision:
    status: str
    reason: str
    checks: tuple[str, ...]


def _reported_number(value):
    return float(value) if isinstance(value, Real) and isfinite(value) else None


def _year_over_year(current, prior):
    prior = _reported_number(prior)
    if current is None or prior is None or prior <= 0:
        return None
    return 100 * (current / prior - 1)


def load_company_research(stock, as_of):
    ticker = yf.Ticker(parse_nse_symbol(stock))
    feed_errors = (YFException, OSError, ValueError, KeyError, TypeError)
    try:
        income = ticker.get_income_stmt(freq="quarterly", pretty=True)
    except feed_errors:
        income = pd.DataFrame()
    try:
        info = ticker.get_info() or {}
    except feed_errors:
        info = {}

    quarter_end = None
    revenue = net_income = diluted_eps = revenue_yoy = eps_yoy = None
    fields = ["Total Revenue", "Net Income", "Diluted EPS"]
    latest = income.reindex(fields).dropna(axis=1, how="all")
    now = as_of.tz_convert("Asia/Kolkata").tz_localize(None).normalize()
    for period in sorted(latest.columns, reverse=True):
        if period <= now:
            quarter_end = period
            revenue, net_income, diluted_eps = map(_reported_number, latest[period])
            prior = period - pd.DateOffset(years=1)
            if prior in latest.columns:
                revenue_yoy = _year_over_year(revenue, latest.at["Total Revenue", prior])
                eps_yoy = _year_over_year(diluted_eps, latest.at["Diluted EPS", prior])
            break

    quote_time = pd.to_datetime(info.get("regularMarketTime"), unit="s", utc=True, errors="coerce")
    return CompanyResearch(
        quarter_end, revenue, net_income, diluted_eps, info.get("financialCurrency"),
        _reported_number(info.get("priceToBook")),
        _reported_number(info.get("marketCap")), info.get("currency"),
        quote_time.tz_convert("Asia/Kolkata") if pd.notna(quote_time) else None,
        revenue_yoy=revenue_yoy, eps_yoy=eps_yoy,
    )


def load_sector_valuations(symbols, as_of):
    cutoff = completed_daily_cutoff(as_of)
    for days_ago in range(1, 11):
        session = cutoff - pd.Timedelta(days=days_ago)
        try:
            report = read_listings_csv(NSE_SYMBOL_PE_CSV.format(date=session))
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                continue
            raise
        labels = report["SYMBOL"].str.strip().str.upper() + ".NS"
        ratios = pd.to_numeric(report["SYMBOL P/E"], errors="coerce")
        pe_by_symbol = dict(zip(labels, ratios))
        return session, sector_valuations(symbols, get_nifty500_sectors(), pe_by_symbol)
    raise ValueError("No recent NSE P/E report was available.")


def sector_valuations(symbols, sectors, pe_by_symbol):
    by_sector = {}
    positive_ratios = {}
    for symbol, value in pe_by_symbol.items():
        ratio = _reported_number(value)
        if ratio is not None and ratio > 0:
            positive_ratios[symbol] = ratio
            if industry := sectors.get(symbol):
                by_sector.setdefault(industry, {})[symbol] = ratio

    valuations = {}
    for stock in symbols:
        symbol = f"{stock}.NS"
        peers = by_sector.get(sectors.get(symbol), {})
        peer_ratios = [ratio for peer, ratio in peers.items() if peer != symbol]
        benchmark = round(median(peer_ratios), 2) if len(peer_ratios) >= MIN_SECTOR_PEERS else None
        valuations[stock] = SectorValuation(positive_ratios.get(symbol), benchmark, len(peer_ratios))
    return valuations


def assess_long_term_stock(trend, research, valuation):
    avoid = []
    wait = []
    checks = []

    trend = _reported_number(trend)
    if trend is None:
        wait.append("200-day trend unavailable")
    else:
        checks.append(f"Screening close {trend:+.2f}% versus the 200-day average.")
        if trend < 0:
            avoid.append("Below the 200-day average")
        elif trend == 0:
            wait.append("At the 200-day average")

    if research.net_income is None:
        wait.append("Quarterly net income unavailable")
    elif research.net_income <= 0:
        avoid.append("Quarterly net income at or below zero")
    else:
        checks.append("The latest quarter reported positive net income.")

    for label, growth in (("Revenue", research.revenue_yoy), ("Diluted EPS", research.eps_yoy)):
        if growth is None:
            wait.append(f"{label} YoY comparison unavailable")
        else:
            checks.append(f"{label} {growth:+.2f}% versus the same quarter last year.")
            if growth <= 0:
                wait.append(f"{label} flat or down YoY")

    stock_pe, sector_pe = valuation.stock_pe, valuation.sector_pe
    if stock_pe is None:
        wait.append("Positive stock P/E unavailable")
    if sector_pe is None:
        wait.append(f"Sector P/E unavailable ({valuation.peers} comparable peers)")
    if stock_pe is not None and sector_pe is not None:
        checks.append(
            f"Stock P/E {stock_pe:.2f}× versus a {sector_pe:.2f}× median from {valuation.peers} sector peers."
        )
        if stock_pe > sector_pe:
            wait.append(f"Stock P/E {stock_pe:.2f}× above sector {sector_pe:.2f}×")

    if avoid:
        return LongTermDecision("Avoid", " · ".join(avoid), tuple(checks + avoid + wait))
    if wait:
        return LongTermDecision("Wait", " · ".join(wait), tuple(checks + wait))
    return LongTermDecision("Buy", "Above 200-day average · Revenue and EPS grew · P/E at or below sector", tuple(checks))


def load_long_term_shortlist(as_of):
    listings = read_listings_csv(QUALITY50_CSV)[["Symbol", "Company Name", "Industry"]].dropna()
    listings = listings.set_index("Symbol")
    if len(listings) != 50 or not listings.index.is_unique:
        raise ValueError("The NSE Quality 50 list did not contain 50 unique stocks.")

    current = get_symbols("NIFTY500")
    symbols = {f"{symbol}.NS": current[f"{symbol}.NS"] for symbol in listings.index if f"{symbol}.NS" in current}
    if not symbols:
        raise ValueError("No stocks overlap the current Nifty 500 and Quality 50 lists.")
    market = download_history(symbols)
    return rank_long_term_candidates(listings.loc[[s.removesuffix(".NS") for s in symbols]], market, as_of)


def rank_long_term_candidates(listings, market, as_of):
    histories = {}
    for symbol in listings.index:
        history = market.prices.get(f"{symbol}.NS")
        if history is None or "Close" not in history:
            continue
        if history.index.tz is not None:
            history = history.tz_convert("Asia/Kolkata").tz_localize(None)
        close = completed_daily_history(history, as_of, required_columns=("Close",))["Close"]
        close = close.loc[close.gt(0)]
        if len(close) >= SMA_SLOW_SESSIONS:
            histories[symbol] = close

    session = min((close.index[-1] for close in histories.values()), default=None)
    compared = 0
    rows = []
    for symbol, close in histories.items():
        close = close.loc[:session]
        if len(close) < SMA_SLOW_SESSIONS or close.index[-1] != session:
            continue

        compared += 1
        trend = close.iloc[-1] / close.tail(SMA_SLOW_SESSIONS).mean() - 1
        if trend <= 0:
            continue

        name, industry = listings.loc[symbol, ["Company Name", "Industry"]]
        rows.append({
            "Symbol": symbol,
            "Company": name,
            "Industry": industry,
            "Above 200-day average (%)": 100 * trend,
            "Annualized volatility (%)": 100 * close.pct_change().std() * sqrt(252),
            "Max drawdown (%)": 100 * (close / close.cummax() - 1).min(),
        })

    compared_stocks = pd.DataFrame(rows)
    if compared_stocks.empty:
        return LongTermShortlist(session, len(listings), compared, 0, compared_stocks)
    candidates = compared_stocks.sort_values(["Annualized volatility (%)", "Symbol"])
    candidates = candidates.drop_duplicates("Industry").head(SHORTLIST_SIZE)
    return LongTermShortlist(session, len(listings), compared, len(compared_stocks), candidates)
