"""Watch NSE price levels using regular-session intraday candles."""
import pandas as pd
import streamlit as st
import yfinance as yf
from yfinance.exceptions import YFException

from stock_strategy import parse_nse_symbol
from strategy_display import nse_quote_fields, strategy_dataframe

INTRADAY_BREAKOUT = "Intraday Breakout Watch"
CANDLE_MINUTES = 5
INTERVALS = (5, 15)
VOLUME_LOOKBACK = 20
PROXIMITY = 0.01
VOLUME_AVERAGE = "Prior average volume"
VOLUME_RATIO = "Relative volume"
CONFIRMED = "Confirmed"
NSE_TIMEZONE = "Asia/Kolkata"
SESSION_OPEN = pd.Timedelta(hours=9, minutes=15)
SESSION_CLOSE = pd.Timedelta(hours=15, minutes=30)


@st.cache_data(ttl=300, max_entries=32, show_spinner=False)
def intraday_price_history(symbol):
    return yf.Ticker(symbol).history(
        period="5d", interval="5m", prepost=False, auto_adjust=False, actions=False, timeout=10, raise_errors=True,
    )


def completed_intraday_bars(history, as_of):
    if history is None or history.empty or not {"Close", "Volume"}.issubset(history.columns):
        return pd.DataFrame(columns=["Close", "Volume"], index=pd.DatetimeIndex([], tz=NSE_TIMEZONE))
    if history.index.tz is None:
        raise ValueError("Intraday history did not contain a time zone.")
    as_of = as_of.tz_convert(NSE_TIMEZONE)
    bars = history[["Close", "Volume"]].tz_convert(NSE_TIMEZONE).sort_index()
    bars = bars.loc[~bars.index.duplicated(keep="last")]
    starts = bars.index
    minute = starts - starts.normalize()
    size = pd.Timedelta(minutes=CANDLE_MINUTES)
    bars = bars.loc[
        (minute >= SESSION_OPEN) & (minute < SESSION_CLOSE)
        & ((minute - SESSION_OPEN) % size == pd.Timedelta(0)) & (starts <= as_of)
    ]
    if bars.empty:
        return bars
    # During the session a newer provider bar proves the preceding bucket rolled over.
    # At day's end give the provider one base interval to publish its final bar.
    latest_start = bars.index[-1]
    publication_cutoff = as_of
    if as_of < as_of.normalize() + SESSION_CLOSE + size:
        publication_cutoff = min(as_of, latest_start)
    bars = bars.loc[bars.index + size <= publication_cutoff]
    return bars.loc[
        bars["Close"].gt(0) & bars["Close"].lt(float("inf"))
        & bars["Volume"].ge(0) & bars["Volume"].lt(float("inf"))
    ]


def breakout_candles(bars, as_of, level, interval):
    if interval not in INTERVALS:
        raise ValueError("Choose a 5- or 15-minute candle.")
    if interval == CANDLE_MINUTES:
        candles = bars.copy()
    else:
        buckets = bars.resample(f"{interval}min", offset=SESSION_OPEN)
        candles = buckets.agg({"Close": "last", "Volume": "sum"}).loc[buckets.size().eq(interval // CANDLE_MINUTES)]
    candles[VOLUME_AVERAGE] = candles["Volume"].shift(1).rolling(VOLUME_LOOKBACK).mean()
    candles[VOLUME_RATIO] = candles["Volume"] / candles[VOLUME_AVERAGE].where(candles[VOLUME_AVERAGE].gt(0))
    candles["Close"] = candles["Close"].round(2)
    candles[CONFIRMED] = candles["Close"].gt(level) & candles[VOLUME_RATIO].gt(1)
    today = as_of.tz_convert(NSE_TIMEZONE).normalize()
    candles = candles.loc[candles.index.normalize() == today].copy()
    candles.index = candles.index + pd.Timedelta(minutes=interval)
    return candles


def proximity_status(price, level):
    if pd.isna(price):
        return "Waiting for today's price"
    if price > level:
        return "Above level"
    if price >= level * (1 - PROXIMITY):
        return "Near breakout"
    return "Below alert range"


def intraday_breakout_view(stock_picker, latest_signal_quotes, refresh_minutes):
    st.title(INTRADAY_BREAKOUT)
    st.session_state.setdefault("intraday_breakout_symbol", "HINDCOPPER")
    symbol_col, level_col, refresh_col = st.columns([3, 2, 1.4], vertical_alignment="bottom")
    with symbol_col:
        lookup = stock_picker("NSE symbol", "intraday_breakout_symbol", help_text="Select a stock to watch.")
    level = level_col.number_input(
        "Breakout level (₹)", min_value=0.01, value=382.90, step=0.05, format="%.2f", key="intraday_breakout_level",
    )
    refresh = refresh_col.button("Refresh prices", width="stretch")
    st.caption(
        f"Alert zone ₹{level * (1 - PROXIMITY):,.2f} to ₹{level:,.2f}. Confirmation requires a completed candle "
        f"closing above the level with more volume than the previous {VOLUME_LOOKBACK} completed candles average."
    )
    if refresh_minutes:
        st.caption(f"Refreshes every {refresh_minutes} minutes while this page is open.")
    else:
        st.caption("Set Price refresh in the menu to 5 or 15 minutes for automatic checks.")
    if lookup is None:
        return
    try:
        symbol = parse_nse_symbol(lookup)
    except ValueError as error:
        st.warning(str(error))
        return
    if refresh:
        intraday_price_history.clear(symbol)
    history = None
    try:
        with st.spinner("Loading intraday candles…"):
            history = intraday_price_history(symbol)
    except (YFException, OSError, ValueError, KeyError):
        st.warning("Yahoo Finance intraday candles are unavailable. Confirmation requires candle data.")
    quotes, checked = latest_signal_quotes(force=refresh)
    try:
        bars = completed_intraday_bars(history, checked)
    except ValueError as error:
        st.warning(str(error))
        bars = completed_intraday_bars(None, checked)

    prices, times = nse_quote_fields(pd.Series([symbol]), quotes, checked)
    price, time = prices.iloc[0], times.iloc[0]
    price_source = f"NSE quote · {time} IST"
    today = bars.loc[bars.index.normalize() == checked.normalize()]
    if pd.isna(price) and not today.empty:
        price = float(today["Close"].iloc[-1])
        closed = today.index[-1] + pd.Timedelta(minutes=CANDLE_MINUTES)
        price_source = f"Yahoo Finance completed 5-minute close · {closed:%d %b %Y, %H:%M} IST"
    if pd.notna(price):
        price = round(float(price), 2)
        st.metric("Latest available price", f"₹{price:,.2f}", f"{(price / level - 1) * 100:+.2f}% vs level")
        st.caption(price_source)
    status = proximity_status(price, level)
    if status == "Near breakout":
        st.warning("Near breakout · price is within 1% below the level.")
    elif status == "Above level":
        st.info("Price is above the level. Check the candle confirmations below.")
    else:
        st.caption(status)

    rows = []
    for interval in INTERVALS:
        candles = breakout_candles(bars, checked, level, interval)
        confirmations = candles.loc[candles[CONFIRMED]]
        last = candles.iloc[-1] if not candles.empty else None
        if confirmations.empty:
            badge = "Waiting for candles" if last is None else "Unconfirmed"
        else:
            badge = "Confirmed"
        rows.append({
            "Timeframe": f"{interval} min",
            "Status": badge,
            "Latest candle close (IST)": candles.index[-1].strftime("%d %b %Y, %H:%M") if last is not None else None,
            "Close (₹)": last["Close"] if last is not None else None,
            "Volume": last["Volume"] if last is not None else None,
            "Previous 20 avg volume": last[VOLUME_AVERAGE] if last is not None else None,
            "First confirmation (IST)": confirmations.index[0].strftime("%d %b %Y, %H:%M") if not confirmations.empty else None,
            "Confirmed close (₹)": confirmations["Close"].iloc[0] if not confirmations.empty else None,
            "Confirmed relative volume": confirmations[VOLUME_RATIO].iloc[0] if not confirmations.empty else None,
        })
    st.subheader("Candle confirmation")
    strategy_dataframe(
        pd.DataFrame(rows), hide_index=True, width="stretch",
        column_config={
            "Close (₹)": st.column_config.NumberColumn(format="%.2f"),
            "Confirmed close (₹)": st.column_config.NumberColumn(format="%.2f"),
            "Previous 20 avg volume": st.column_config.NumberColumn(format="%.0f"),
            "Confirmed relative volume": st.column_config.NumberColumn(format="%.2f×"),
        },
    )
    st.caption(
        f"Checked {checked:%d %b %Y, %H:%M:%S} IST. Candles come from Yahoo Finance and can be delayed. "
        "During the session, the watch waits for the next 5-minute bar to exclude still-forming candles."
    )
