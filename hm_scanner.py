import io
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from zipfile import BadZipFile

import requests
import numpy as np
import pandas as pd
import yfinance as yf

# --- SETTINGS ---
SCAN_UNIVERSE = "NIFTY500"  # "NIFTY500" (~20 sec) or "ALL_NSE" (~2 min)
MIN_PRICE = 50              # Skip stocks below ₹50
MIN_VOLUME = 500_000        # Minimum daily volume
MIN_SESSIONS = 150          # Minimum daily trading sessions
# ----------------

NIFTY500_CSV = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
NSE_NIFTY500_QUOTES = "https://www.nseindia.in/api/equity-stock-indices?index=NIFTY%20500"
NSE_EQUITY_CSV = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
NSE_HISTORY_CSV = "https://www.nseindia.com/api/historicalOR/generateSecurityWiseHistoricalData"
NSE_CASH_ARCHIVE = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{date:%Y%m%d}_F_0000.csv.zip"
NSE_CASH_COLUMNS = {"HghPric": "High", "LwPric": "Low", "ClsPric": "Close", "TtlTradgVol": "Volume"}
DAILY_WEEKLY = "Daily + Weekly"
DAILY_CROSSOVER = "Daily Crossover"
WEEKLY_TREND = "Weekly Trend"
HM_RSI_RECLAIM = "Hilega Milega RSI Reclaim"
OVERSOLD_RECLAIM = "Oversold Reclaim"
RECLAIM_STRATEGIES = (HM_RSI_RECLAIM, OVERSOLD_RECLAIM)
BREAKOUT = "Breakout"
BREAKDOWN = "20-Day Breakdown"
BREAKOUT_SESSIONS = 20
SMA_CROSSOVER = "50/200-Day Crossover"
SMA_FAST_SESSIONS = 50
SMA_SLOW_SESSIONS = 200

PRICE_COLUMNS = {
    "Open Price": "Open",
    "High Price": "High",
    "Low Price": "Low",
    "Close Price": "Close",
    "Total Traded Quantity": "Volume",
}
RESULT_COLUMNS = [
    "Symbol", "Close_INR", "Daily_RSI", "Daily_EMA3", "Daily_WMA21", "Weekly_RSI",
]
RECLAIM_COLUMNS = ["Symbol", "Session", *RESULT_COLUMNS[1:], "Weekly_Confirmation"]
BREAKOUT_COLUMNS = ["Symbol", "Close_INR", "Breakout_Level", "Relative_Volume"]
BREAKDOWN_COLUMNS = ["Symbol", "Close_INR", "Breakdown_Level", "Relative_Volume"]
SMA_CROSSOVER_COLUMNS = ["Symbol", "Signal", "Close_INR", "SMA_50", "SMA_200"]

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"


def read_listings_csv(url):
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=15)
    response.raise_for_status()
    listings = pd.read_csv(io.BytesIO(response.content), dtype=str)
    listings.columns = listings.columns.str.strip()
    return listings


def get_symbol_directory():
    directory = {}
    for url, symbol_column, name_column in (
        (NSE_EQUITY_CSV, "SYMBOL", "NAME OF COMPANY"),
        (NIFTY500_CSV, "Symbol", "Company Name"),
    ):
        try:
            listings = read_listings_csv(url)[[symbol_column, name_column]].dropna()
        except (requests.RequestException, ValueError, KeyError):
            continue
        for symbol, name in listings.itertuples(index=False, name=None):
            symbol, name = symbol.strip().upper(), name.strip()
            if symbol and name:
                directory.setdefault(symbol, name)
    return directory


@dataclass
class Nifty500Quotes:
    timestamp: pd.Timestamp
    prices: pd.DataFrame
    quote_times: pd.Series | None = None


def get_nifty500_quotes():
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Referer": "https://www.nseindia.in/market-data/live-equity-market",
    }
    response = requests.get(NSE_NIFTY500_QUOTES, headers=headers, timeout=15)
    response.raise_for_status()
    payload = response.json()
    timestamp = pd.to_datetime(payload["timestamp"], format="%d-%b-%Y %H:%M:%S").tz_localize("Asia/Kolkata")
    prices = pd.DataFrame(
        payload["data"], columns=["symbol", "lastPrice", "previousClose", "lastUpdateTime"],
    )
    quote_times = pd.to_datetime(
        prices["lastUpdateTime"], format="mixed", errors="coerce",
    ).dt.tz_localize("Asia/Kolkata")
    quote_dates = quote_times.dt.tz_localize(None).dt.normalize()
    symbols = prices["symbol"].fillna("").astype(str).str.strip().str.upper()
    prices = prices.loc[quote_dates.eq(timestamp.tz_localize(None).normalize()) & symbols.ne("") & symbols.ne("NIFTY 500")]
    prices = prices.assign(Symbol=symbols.loc[prices.index] + ".NS")
    prices = prices.assign(quote_time=quote_times).drop_duplicates("Symbol", keep="last").set_index("Symbol")
    return Nifty500Quotes(
        timestamp, prices[["previousClose", "lastPrice"]].apply(pd.to_numeric, errors="coerce"), prices["quote_time"],
    )


def get_nifty500_sectors():
    listings = read_listings_csv(NIFTY500_CSV)[["Symbol", "Industry"]].dropna()
    return {
        f"{symbol.strip()}.NS": industry.strip()
        for symbol, industry in listings.itertuples(index=False, name=None)
        if symbol.strip() and industry.strip()
    }


def get_symbols(universe):
    if universe == "NIFTY500":
        url = NIFTY500_CSV
        symbol_column = "Symbol"
        series_column = "Series"
    elif universe == "ALL_NSE":
        url = NSE_EQUITY_CSV
        symbol_column = "SYMBOL"
        series_column = "SERIES"
    else:
        raise ValueError(f"Unknown scan universe: {universe}")

    df = read_listings_csv(url)
    listings = df[[symbol_column, series_column]].apply(lambda column: column.str.strip())
    listings = listings.dropna()
    listings = listings[(listings[symbol_column] != "") & (listings[series_column] != "")]
    if universe == "ALL_NSE":
        listings = listings[listings[series_column] == "EQ"]

    listings = listings.drop_duplicates(subset=symbol_column)
    symbols = {f"{symbol}.NS": series for symbol, series in listings.itertuples(index=False, name=None)}
    minimum = 500 if universe == "NIFTY500" else 1
    if len(symbols) < minimum:
        raise ValueError(f"Expected at least {minimum} unique symbols, received {len(symbols)}")
    return symbols


def get_nse_history(ticker, series, *, years=1):
    symbol = ticker.removesuffix(".NS")
    end = pd.Timestamp.now(tz="Asia/Kolkata").normalize()
    windows = []
    # The exchange serves long histories as separate calendar-year requests.
    for year in range(years - 1, -1, -1):
        start = end - pd.DateOffset(years=year + 1)
        window_end = end if year == 0 else end - pd.DateOffset(years=year, days=1)
        windows.append(_nse_history_window(symbol, series, start, window_end))
    return pd.concat(windows).sort_index()


def _nse_history_window(symbol, series, start, end):
    params = {
        "symbol": symbol,
        "series": series,
        "from": start.strftime("%d-%m-%Y"),
        "to": end.strftime("%d-%m-%Y"),
        "type": "priceVolumeDeliverable",
        "csv": "true",
    }
    headers = {
        "User-Agent": USER_AGENT,
        "Referer": "https://www.nseindia.com/report-detail/eq_security",
    }
    response = requests.get(NSE_HISTORY_CSV, params=params, headers=headers, timeout=15)
    response.raise_for_status()
    history = pd.read_csv(io.BytesIO(response.content), encoding="utf-8-sig", thousands=",")
    history.columns = history.columns.str.strip()
    if history.empty and {"Symbol", "Series", "Date", *PRICE_COLUMNS}.issubset(history.columns):
        return pd.DataFrame(columns=list(PRICE_COLUMNS.values()), index=pd.DatetimeIndex([], name="Date"), dtype=float)
    rows = (history["Symbol"].str.strip() == symbol) & (history["Series"].str.strip() == series)
    history = history.loc[rows, ["Date", *PRICE_COLUMNS]].rename(columns=PRICE_COLUMNS)
    history["Date"] = pd.to_datetime(history["Date"], format="%d-%b-%Y", errors="coerce")
    for column in PRICE_COLUMNS.values():
        history[column] = pd.to_numeric(history[column], errors="coerce")
    history = history.dropna(subset=["Date", "Close", "Volume"]).drop_duplicates(subset="Date")
    return history.set_index("Date").sort_index()


def wilder_rsi(series, period=9):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def weighted_ma(series, period=21):
    weights = np.arange(1, period + 1)
    return series.rolling(period).apply(lambda x: np.dot(x, weights) / weights.sum(), raw=True)

def compute_hm(close_series):
    rsi9 = wilder_rsi(close_series, 9)
    ema3 = rsi9.ewm(span=3, adjust=False).mean()
    wma21 = weighted_ma(rsi9, 21)
    return rsi9, ema3, wma21

@dataclass
class MarketHistory:
    prices: dict[str, pd.DataFrame]
    nse_fallbacks: set[str]
    missing: dict[str, str]


def nse_cash_session(date, *, include_open=False):
    response = requests.get(NSE_CASH_ARCHIVE.format(date=date), headers={"User-Agent": USER_AGENT}, timeout=15)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    columns = {**NSE_CASH_COLUMNS, "OpnPric": "Open"} if include_open else NSE_CASH_COLUMNS
    try:
        data = pd.read_csv(
            io.BytesIO(response.content), compression="zip",
            usecols=["TradDt", "TckrSymb", "SctySrs", "ISIN", *columns],
            dtype={"TckrSymb": str, "SctySrs": str},
        )
    except BadZipFile as exc:
        raise ValueError(f"Invalid NSE cash archive for {date:%d %b %Y}.") from exc
    data["Date"] = pd.to_datetime(data.pop("TradDt"), format="%Y-%m-%d")
    data = data.loc[data["Date"].eq(date)].rename(columns=columns)
    if data.empty:
        raise ValueError(f"NSE cash archive has no rows for {date:%d %b %Y}.")
    return data


@lru_cache(maxsize=64)
def _past_nse_cash_session(date):
    return nse_cash_session(date)


def nse_cash_history(series_by_symbol, cutoff):
    # Five calendar weeks cover the signal bar and its twenty-session reference window.
    newest = cutoff - pd.Timedelta(days=1)
    prior_dates = pd.date_range(end=newest - pd.Timedelta(days=1), periods=34)

    def fetch(date):
        return nse_cash_session(date) if date == newest else _past_nse_cash_session(date)

    with ThreadPoolExecutor(max_workers=8) as pool:
        daily = [data for data in pool.map(fetch, [*prior_dates, newest]) if data is not None]
    if not daily:
        raise ValueError("No completed NSE cash archives were available.")

    prices = pd.concat(daily, ignore_index=True)
    prices["Symbol"] = prices["TckrSymb"].str.strip() + ".NS"
    prices["Series"] = prices["SctySrs"].str.strip()
    prices["Listed series"] = prices["Series"].eq(prices["Symbol"].map(series_by_symbol))
    listed = prices.loc[prices["Listed series"]].sort_values("Date").drop_duplicates("Symbol", keep="last")
    isin = prices["Symbol"].map(listed.set_index("Symbol")["ISIN"])
    # NSE can move a stock between EQ and BE without changing the security.
    same_security = prices["ISIN"].eq(isin)
    equity_series = prices["Listed series"] | prices["Series"].isin(["EQ", "BE"])
    prices = prices.loc[same_security & equity_series].dropna(subset=list(NSE_CASH_COLUMNS.values()))
    prices = prices.sort_values(["Date", "Listed series"]).drop_duplicates(["Symbol", "Date"], keep="last")
    histories = {
        symbol: rows.set_index("Date")[list(NSE_CASH_COLUMNS.values())].sort_index()
        for symbol, rows in prices.groupby("Symbol")
    }
    missing = {symbol: "No usable NSE cash archive rows." for symbol in series_by_symbol.keys() - histories.keys()}
    return MarketHistory(histories, set(), missing)


def download_history(series_by_symbol, *, years=1):
    period = {"period": "1y"}
    if years != 1:
        start = pd.Timestamp.now(tz="Asia/Kolkata").normalize() - pd.DateOffset(years=years)
        period = {"start": start.date().isoformat()}
    symbols = list(series_by_symbol)
    market = MarketHistory(prices={}, nse_fallbacks=set(), missing={})
    for i in range(0, len(symbols), 150):
        batch = symbols[i : i + 150]
        data = yf.download(
            batch, interval="1d", group_by="ticker", progress=False, threads=True, **period,
        )
        for symbol in batch:
            history = data.get(symbol) if isinstance(data.columns, pd.MultiIndex) else data
            if history is not None and {"Close", "Volume"}.issubset(history.columns):
                history = history.dropna(subset=["Close", "Volume"])
                if not history.empty:
                    market.prices[symbol] = history
                    continue

            try:
                history = get_nse_history(symbol, series_by_symbol[symbol], years=years)
            except (requests.RequestException, ValueError, KeyError) as exc:
                market.missing[symbol] = str(exc)
                continue

            if history.empty:
                market.missing[symbol] = "No trading sessions returned."
                continue
            market.prices[symbol] = history
            market.nse_fallbacks.add(symbol)
    return market


def breakout_reference(history, *, bearish=False):
    # Exclude the signal session from both reference values.
    column = "Low" if bearish else "High"
    if column not in history or len(history) <= BREAKOUT_SESSIONS:
        return None
    previous = history.iloc[-(BREAKOUT_SESSIONS + 1) : -1][[column, "Volume"]]
    if previous.isna().any().any():
        return None
    level = previous[column].min() if bearish else previous[column].max()
    return level, previous["Volume"].mean()


def compute_price_smas(close):
    return close.rolling(SMA_FAST_SESSIONS).mean(), close.rolling(SMA_SLOW_SESSIONS).mean()


def hm_rsi_reclaims(rsi, ema, wma):
    previous_rsi, previous_ema, previous_wma = rsi.shift(), ema.shift(), wma.shift()
    was_below_either = (previous_rsi <= previous_ema) | (previous_rsi <= previous_wma)
    return (
        previous_ema.notna() & previous_wma.notna() & was_below_either
        & (rsi > 50) & (rsi > ema) & (rsi > wma)
    )


def reclaim_signals(strategy, rsi, ema, wma):
    if strategy == HM_RSI_RECLAIM:
        return hm_rsi_reclaims(rsi, ema, wma)
    if strategy == OVERSOLD_RECLAIM:
        return (rsi.shift() <= 30) & (rsi > 30) & (rsi < 50) & (rsi > ema) & (rsi > wma)
    raise ValueError(f"Unknown reclaim strategy: {strategy}")


def scan_strategy(prices, strategy=DAILY_WEEKLY, *, completed_through=None):
    if strategy not in (DAILY_WEEKLY, DAILY_CROSSOVER, WEEKLY_TREND, BREAKOUT, BREAKDOWN, SMA_CROSSOVER, *RECLAIM_STRATEGIES):
        raise ValueError(f"Unknown strategy: {strategy}")

    results = []
    for symbol, history in prices.items():
        close = history["Close"]
        if len(history) < MIN_SESSIONS or close.iloc[-1] < MIN_PRICE or history["Volume"].iloc[-1] < MIN_VOLUME:
            continue

        if strategy == SMA_CROSSOVER:
            if len(close) <= SMA_SLOW_SESSIONS:
                continue
            fast, slow = compute_price_smas(close)
            if fast.iloc[-2] <= slow.iloc[-2] and fast.iloc[-1] > slow.iloc[-1]:
                signal = "Bullish"
            elif fast.iloc[-2] >= slow.iloc[-2] and fast.iloc[-1] < slow.iloc[-1]:
                signal = "Bearish"
            else:
                continue
            results.append({
                "Symbol": symbol.removesuffix(".NS"),
                "Signal": signal,
                "Close_INR": round(float(close.iloc[-1]), 2),
                "SMA_50": round(float(fast.iloc[-1]), 2),
                "SMA_200": round(float(slow.iloc[-1]), 2),
            })
            continue

        if strategy in (BREAKOUT, BREAKDOWN):
            bearish = strategy == BREAKDOWN
            reference = breakout_reference(history, bearish=bearish)
            if reference is not None:
                level, average_volume = reference
                volume = history["Volume"].iloc[-1]
                latest = close.iloc[-1]
                breached = 0 < latest < level if bearish else latest > level
                if breached and 0 < average_volume < volume:
                    level_column = "Breakdown_Level" if bearish else "Breakout_Level"
                    results.append({
                        "Symbol": symbol.removesuffix(".NS"),
                        "Close_INR": round(float(latest), 2),
                        level_column: round(float(level), 2),
                        "Relative_Volume": round(float(volume / average_volume), 2),
                    })
            continue

        d_rsi, d_ema, d_wma = compute_hm(close)
        if strategy in RECLAIM_STRATEGIES:
            if not reclaim_signals(strategy, d_rsi, d_ema, d_wma).iloc[-1]:
                continue
            weekly_close = close.resample("W-FRI").last().dropna()
            week_cutoff = close.index[-1] if completed_through is None else completed_through
            weekly_close = weekly_close.loc[:week_cutoff]
            weekly_rsi = None
            confirmation = "Insufficient history"
            if len(weekly_close) >= 30:
                w_rsi, w_ema, w_wma = compute_hm(weekly_close)
                weekly_rsi = round(float(w_rsi.iloc[-1]), 2)
                confirmation = "Confirmed" if w_rsi.iloc[-1] > 50 and w_ema.iloc[-1] > w_wma.iloc[-1] else "Unconfirmed"
            results.append({
                "Symbol": symbol.removesuffix(".NS"),
                "Session": close.index[-1],
                "Close_INR": round(float(close.iloc[-1]), 2),
                "Daily_RSI": round(float(d_rsi.iloc[-1]), 2),
                "Daily_EMA3": round(float(d_ema.iloc[-1]), 2),
                "Daily_WMA21": round(float(d_wma.iloc[-1]), 2),
                "Weekly_RSI": weekly_rsi,
                "Weekly_Confirmation": confirmation,
            })
            continue

        if strategy != WEEKLY_TREND:
            cross_up = d_ema.iloc[-2] <= d_wma.iloc[-2] and d_ema.iloc[-1] > d_wma.iloc[-1]
            if not (cross_up and d_rsi.iloc[-1] > 50 and close.iloc[-1] > close.iloc[-5:].mean()):
                continue

        weekly_rsi = None
        if strategy != DAILY_CROSSOVER:
            weekly_close = close.resample("W-FRI").last().dropna()
            if completed_through is not None:
                weekly_close = weekly_close.loc[:completed_through]
            if len(weekly_close) < 30:
                continue
            w_rsi, w_ema, w_wma = compute_hm(weekly_close)
            if not (w_rsi.iloc[-1] > 50 and w_ema.iloc[-1] > w_wma.iloc[-1]):
                continue
            weekly_rsi = round(float(w_rsi.iloc[-1]), 2)

        results.append({
            "Symbol": symbol.removesuffix(".NS"),
            "Close_INR": round(float(close.iloc[-1]), 2),
            "Daily_RSI": round(float(d_rsi.iloc[-1]), 2),
            "Daily_EMA3": round(float(d_ema.iloc[-1]), 2),
            "Daily_WMA21": round(float(d_wma.iloc[-1]), 2),
            "Weekly_RSI": weekly_rsi,
        })

    if strategy == BREAKOUT:
        return pd.DataFrame(results, columns=BREAKOUT_COLUMNS)
    if strategy == BREAKDOWN:
        return pd.DataFrame(results, columns=BREAKDOWN_COLUMNS)
    if strategy == SMA_CROSSOVER:
        return pd.DataFrame(results, columns=SMA_CROSSOVER_COLUMNS)
    if strategy in RECLAIM_STRATEGIES:
        return pd.DataFrame(results, columns=RECLAIM_COLUMNS)
    columns = RESULT_COLUMNS[:-1] if strategy == DAILY_CROSSOVER else RESULT_COLUMNS
    return pd.DataFrame(results, columns=columns)


def main():
    try:
        series_by_symbol = get_symbols(SCAN_UNIVERSE)
    except (requests.RequestException, ValueError, KeyError) as exc:
        raise SystemExit(f"Unable to load {SCAN_UNIVERSE} symbols: {exc}") from exc
    print(f"Scanning {len(series_by_symbol)} NSE stocks ({SCAN_UNIVERSE})...", flush=True)

    market = download_history(series_by_symbol)
    for symbol in sorted(market.nse_fallbacks):
        print(f"Using NSE price history for {symbol} ({len(market.prices[symbol])} trading sessions).")
    for symbol, reason in market.missing.items():
        print(f"NSE history unavailable for {symbol}: {reason}")

    results = scan_strategy(market.prices)
    print(f"Downloaded price history for {len(market.prices)}/{len(series_by_symbol)} symbols.")
    if market.missing:
        print(f"No price history for: {', '.join(market.missing)}")
    completed = pd.Timestamp.now(tz="Asia/Kolkata")
    print(f"\nScan complete at {completed:%Y-%m-%d %H:%M} | Matches found: {len(results)}\n")
    if results.empty:
        print("No stocks met all Daily + Weekly Hilega Milega criteria on the latest session.")
    else:
        print(results.to_string(index=False))


if __name__ == "__main__":
    main()
