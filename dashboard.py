from math import isfinite
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
import yfinance as yf
from plotly.subplots import make_subplots
from yfinance.exceptions import YFException

from chart_pattern_paper import WEEKLY_PAPER_TEST
from chart_pattern_view import (
    CHART_PATTERNS, chart_pattern_view, weekly_paper_test_guide, weekly_pattern_sweep_view, weekly_pattern_watchlist_view,
)
from home_shortlist import NEWS_DAYS, latest_setup_price, rank_home_setups, recent_company_news
from hm_scanner import (
    BREAKOUT,
    BREAKOUT_SESSIONS,
    DAILY_CROSSOVER,
    DAILY_WEEKLY,
    HM_RSI_RECLAIM,
    OVERSOLD_RECLAIM,
    RECLAIM_STRATEGIES,
    MIN_PRICE,
    MIN_SESSIONS,
    MIN_VOLUME,
    SCAN_UNIVERSE,
    SMA_CROSSOVER,
    SMA_FAST_SESSIONS,
    SMA_SLOW_SESSIONS,
    WEEKLY_TREND,
    breakout_reference,
    compute_hm,
    compute_price_smas,
    download_history,
    get_nifty500_quotes,
    get_nifty500_sectors,
    get_symbol_directory,
    get_symbols,
    nse_cash_history,
    reclaim_signals,
    scan_strategy,
    wilder_rsi,
)

from reclaim_backtest import (
    HOLDING_PERIODS,
    PAPER_TEST_HOLDING_SESSIONS,
    PAPER_TEST_RSI_RANGE,
    PAPER_TEST_STOP_ATR,
    PAPER_TEST_TARGET_R,
    WEEKLY_MODES,
    reclaim_backtest,
    reclaim_universe_backtest,
    rsi_crossover_backtest,
    rsi_crossover_exit_sweep,
    rsi_crossover_exit_sweep_comparison,
    rsi_crossover_paper_scan,
    rsi_crossover_universe_backtest,
)
from listing_calendar import (
    CURRENT_PRICE,
    IPO_GAIN,
    IPO_PRICE,
    PRICE_AS_OF,
    NSE_IPO_PAGE,
    NSE_SECURITIES_PAGE,
    listing_performance,
    load_ipo_issues,
    load_listed_equities,
    load_listing_closes,
    recent_listings,
    upcoming_listings,
)
from intraday_breakout import INTRADAY_BREAKOUT, intraday_breakout_view
from market_home_layout import market_home_styles, sector_movers_chart, visible_sector_moves
from market_overview import PAPER_TEST, TOP_LIMIT, scan_market_overview
from market_overview_backtest import (
    BREAK_EVEN_COST_COLUMN,
    COST_SENSITIVITY_COLUMNS,
    BUY as TOP_BUY,
    SELL as TOP_SELL,
    DEFAULT_SWEEP_HOLDS as TOP_SWEEP_HOLDS,
    DEFAULT_SWEEP_STOPS as TOP_SWEEP_STOPS,
    DEFAULT_SWEEP_TARGETS as TOP_SWEEP_TARGETS,
    TopSetupSettings,
    WeeklySwingSettings,
    backtest_top_setups,
    backtest_weekly_swings,
    sweep_top_setups,
    top_setup_cost_sensitivity,
)
from portfolio_view import LONG_TERM_HOLDINGS, portfolio_view
from research_brief import ai_stock_brief_view, holding_stock_brief_data
from strategy_display import (
    QUOTE_PRICE, QUOTE_TIME, SIGNAL_CLOSE_TIME, nse_quote_fields, signal_close_label, signed_summary,
    strategy_badge, strategy_dataframe, with_signal_times,
)
from swing_alert_view import SWING_ALERTS, swing_alerts_view
from zerodha_view import handle_zerodha_callback, saved_zerodha_watchlist
from stock_strategy import (
    RSI_PERIOD,
    SIGNAL_EXIT,
    STOP_EXIT,
    TARGET_EXIT,
    STOP_ATR_MULTIPLE,
    TARGET_R_MULTIPLE,
    analyze_stock,
    completed_daily_cutoff,
    completed_daily_history,
    morning_watchlist,
    parse_nse_symbol,
    sector_performance,
    stock_rsi_crossovers,
    watchlist_hits,
)

APP_NAME = "Market Desk"
APP_SUBTITLE = "NSE watchlists, charts, and backtests"

HOME = "Home"
PORTFOLIO = "Portfolio"
STOCK_STRATEGY = "Stock Strategy"
RSI_SWEEP = "RSI Crossover Sweep"
WEEKLY_SWING = "Weekly Swing Backtest"
MORNING_WATCHLIST = "Morning Watchlist"
SECTOR_PERFORMANCE = "Sector Performance"
LISTING_CALENDAR = "New and Upcoming Listings"
STRATEGY_GUIDE = "Strategy Guide"
STOCK_HISTORY_YEARS = 3
PRICE_REFRESH_SECONDS = 300
PRICE_REFRESH_MINUTES = (0, 5, 15)
DEFAULT_PRICE_HEIGHT = 330
DEFAULT_RSI_HEIGHT = 180
VOLUME_HEIGHT = 100
CHART_PANEL_GAP = 24
PRICE_CHART_CONFIG = {"scrollZoom": True, "displaylogo": False}
RECLAIM_UNIVERSE = "All Nifty 500"

STRATEGY_DESCRIPTIONS = {
    DAILY_WEEKLY: "Daily bullish crossover with weekly trend confirmation.",
    DAILY_CROSSOVER: "Daily EMA 3 crosses above WMA 21, with RSI above 50 and the close above its 5-day average.",
    HM_RSI_RECLAIM: "On a completed daily bar, RSI 9 moves above both its EMA 3 and WMA 21 and closes above 50. "
                    "Weekly confirmation is shown separately.",
    OVERSOLD_RECLAIM: "On a completed daily bar, RSI 9 crosses back above 30 and is above both "
                      "its EMA 3 and WMA 21 while still below 50.",
    WEEKLY_TREND: "Weekly RSI is above 50 and its EMA 3 is above its WMA 21.",
    BREAKOUT: f"Latest close above the prior {BREAKOUT_SESSIONS}-session high, "
              f"with volume above the prior {BREAKOUT_SESSIONS}-session average.",
    SMA_CROSSOVER: "Latest session: the 50-day SMA crossed above (Bullish) or below (Bearish) the 200-day SMA.",
}
UP_COLOR = "#15998a"
DOWN_COLOR = "#d96957"
RSI_OVERSOLD = 30
RSI_OVERBOUGHT = 70
RSI_CROSSOVER_RANGE = (0, 30)
DEFAULT_SWEEP_STOPS = "0.5, 1, 1.5, 2, 2.5, 3"
DEFAULT_SWEEP_TARGETS = "0.25, 0.5, 0.75, 1, 1.5, 2, 3"
CANDLE_COLUMNS = ["Open", "High", "Low", "Close"]


@st.cache_data(ttl=PRICE_REFRESH_SECONDS, max_entries=2, show_spinner=False)
def market_snapshot(universe):
    symbols = get_symbols(universe)
    market = download_history(symbols)
    return market, pd.Timestamp.now(tz="Asia/Kolkata")


@st.cache_data(ttl=PRICE_REFRESH_SECONDS, max_entries=2, show_spinner=False)
def watchlist_session_history(cutoff):
    symbols = get_symbols("NIFTY500")
    market = nse_cash_history(symbols, cutoff)
    short = {symbol: symbols[symbol] for symbol, history in market.prices.items() if len(history) <= BREAKOUT_SESSIONS}
    if not short:
        return market

    # The official files preserve share-count changes. Use adjusted reference history only
    # where it overlaps the current exchange pricing basis.
    try:
        adjusted = download_history(short)
    except (requests.RequestException, ValueError, KeyError):
        return market

    for symbol, vendor in adjusted.prices.items():
        official = market.prices[symbol]
        if symbol in adjusted.nse_fallbacks or not set(official.columns).issubset(vendor.columns):
            continue
        if vendor.index.tz is not None:
            vendor = vendor.tz_convert("Asia/Kolkata").tz_localize(None)
        vendor = vendor.loc[:, official.columns].dropna().sort_index()
        overlap = official.index.intersection(vendor.index)
        if overlap.empty or not ((vendor.loc[overlap, "Close"] - official.loc[overlap, "Close"]).abs() < 0.01).all():
            continue
        market.prices[symbol] = pd.concat([vendor.loc[vendor.index < official.index[0]], official])
    return market


@st.cache_data(ttl=PRICE_REFRESH_SECONDS, max_entries=2, show_spinner=False)
def sector_quote_snapshot(quote_window):
    # The five-minute window gives each scheduled refresh a new cache key.
    return get_nifty500_quotes()


@st.cache_data(ttl=900, show_spinner=False)
def nifty500_sectors():
    return get_nifty500_sectors()


@st.cache_data(ttl=900, show_spinner=False)
def stock_directory():
    return get_symbol_directory()


@st.cache_data(ttl=PRICE_REFRESH_SECONDS, max_entries=20, show_spinner=False)
def stock_snapshot(symbol):
    try:
        series = get_symbols("NIFTY500").get(symbol, "EQ")
    except (requests.RequestException, ValueError, KeyError):
        series = "EQ"
    return download_history({symbol: series}, years=STOCK_HISTORY_YEARS), pd.Timestamp.now(tz="Asia/Kolkata")


@st.cache_data(ttl=300, max_entries=1, show_spinner=False)
def reclaim_universe_history():
    symbols = get_symbols("NIFTY500")
    as_of = pd.Timestamp.now(tz="Asia/Kolkata")
    market = download_history(symbols, years=STOCK_HISTORY_YEARS)
    if market.missing:
        retry = download_history(
            {symbol: symbols[symbol] for symbol in market.missing}, years=STOCK_HISTORY_YEARS,
        )
        market.prices.update(retry.prices)
        market.nse_fallbacks.update(retry.nse_fallbacks)
        market.missing = retry.missing
    return market, as_of


@st.cache_data(ttl=300, max_entries=4, show_spinner=False)
def reclaim_universe_results(as_of, cost_bps, strategy, _market):
    return reclaim_universe_backtest(_market, as_of, cost_bps, strategy=strategy)


@st.cache_data(ttl=300, max_entries=4, show_spinner=False)
def rsi_crossover_universe_results(as_of, cost_bps, lower, upper, stop_atr, target_r, _market):
    return rsi_crossover_universe_backtest(
        _market, as_of, cost_bps, lower=lower, upper=upper, stop_atr=stop_atr, target_r=target_r,
    )


@st.cache_data(ttl=300, max_entries=4, show_spinner=False)
def rsi_crossover_sweep_results(as_of, cost, stops, targets, lower, upper, selection, _market):
    if selection is None:
        return rsi_crossover_exit_sweep_comparison(
            _market, as_of, cost, stops, targets, lower=lower, upper=upper,
        )
    max_sessions, mode = selection
    return rsi_crossover_exit_sweep(
        _market, as_of, cost, stops, targets, lower=lower, upper=upper,
        max_sessions=max_sessions, mode=mode,
    )


def price_refresh_minutes():
    return st.session_state.get("price_refresh_minutes", 5 if st.session_state.get("auto_refresh_prices") else 0)


def enable_live_price_timer():
    minutes = price_refresh_minutes()
    if minutes:
        st.set_page_config(run_every=minutes * 60)


def latest_signal_quotes(*, force=False):
    checked = pd.Timestamp.now(tz="Asia/Kolkata")
    quotes = None
    if checked >= checked.normalize() + pd.Timedelta(hours=9, minutes=15):
        try:
            window = checked.floor("5min")
            if force:
                sector_quote_snapshot.clear(window)
            quotes = sector_quote_snapshot(window)
        except (requests.RequestException, OSError, ValueError, KeyError):
            st.caption("NSE quotes are unavailable. Showing available completed prices.")
    # A quote fetched just after the request started can be newer than the initial clock reading.
    return quotes, pd.Timestamp.now(tz="Asia/Kolkata")


def signal_price_note():
    st.caption(
        "Signal close shows the regular NSE close (15:30 IST). The NSE quote time is the exchange-reported "
        "timestamp for today's latest available price. A blank quote means no usable timestamped price."
    )


def chart_panel_heights():
    with st.expander("Chart panel heights"):
        price_col, rsi_col = st.columns(2)
        with price_col:
            price_height = st.slider(
                "Price panel height", min_value=170, max_value=650, value=DEFAULT_PRICE_HEIGHT, step=10,
                key="price_panel_height",
            )
        with rsi_col:
            rsi_height = st.slider(
                "RSI panel height", min_value=100, max_value=400, value=DEFAULT_RSI_HEIGHT, step=10,
                key="rsi_panel_height",
            )
    return price_height, rsi_height


def stock_chart(
    history, interval, breakout_level=None, show_price_smas=False, stock_analysis=None, reclaim_strategy=None,
    *, show_long_sma=False, price_height=DEFAULT_PRICE_HEIGHT, rsi_height=DEFAULT_RSI_HEIGHT,
):
    bars = history
    has_candles = set(CANDLE_COLUMNS).issubset(bars.columns)
    if interval == "Weekly":
        aggregates = {"Close": "last", "Volume": "sum"}
        if has_candles:
            aggregates.update({"Open": "first", "High": "max", "Low": "min"})
        bars = bars.resample("W-FRI").agg(aggregates).dropna(subset=["Close"])
    color_reference = bars["Open"] if has_candles else bars["Close"].shift(1)
    up_days = bars["Close"] >= color_reference

    panel_heights = [price_height, VOLUME_HEIGHT, rsi_height]
    plot_height = sum(panel_heights) + 2 * CHART_PANEL_GAP
    chart = make_subplots(
        rows=3, cols=1, shared_xaxes=True,
        vertical_spacing=CHART_PANEL_GAP / plot_height, row_heights=panel_heights,
    )
    if has_candles:
        chart.add_trace(go.Candlestick(
            x=bars.index,
            open=bars["Open"],
            high=bars["High"],
            low=bars["Low"],
            close=bars["Close"],
            increasing_line_color=UP_COLOR,
            decreasing_line_color=DOWN_COLOR,
            name="Price",
            showlegend=False,
        ), row=1, col=1)
    else:
        chart.add_trace(go.Scatter(
            x=bars.index, y=bars["Close"], name="Close", line=dict(color=UP_COLOR), showlegend=False,
        ), row=1, col=1)
    if show_price_smas or show_long_sma:
        fast, slow = compute_price_smas(history["Close"])
        averages = [(SMA_SLOW_SESSIONS, slow, "#b27516")]
        if show_price_smas:
            averages.insert(0, (SMA_FAST_SESSIONS, fast, "#3478c4"))
        for sessions, values, color in averages:
            if interval == "Weekly":
                values = values.resample("W-FRI").last().reindex(bars.index)
            values = values.dropna()
            if not values.empty:
                chart.add_trace(go.Scatter(
                    x=values.index,
                    y=values,
                    name=f"{sessions}-day SMA",
                    mode="lines+markers" if len(values) == 1 else "lines",
                    line=dict(color=color, width=2),
                ), row=1, col=1)

    chart.add_trace(go.Bar(
        x=bars.index,
        y=bars["Volume"],
        name="Volume",
        marker_color=up_days.map({True: UP_COLOR, False: DOWN_COLOR}),
        opacity=0.7,
        showlegend=False,
    ), row=2, col=1)
    if stock_analysis is None:
        rsi, ema, wma = compute_hm(bars["Close"])
        indicators = [
            ("RSI 9", rsi, "#8395ae"),
            ("EMA 3 of RSI", ema, "#15998a"),
            ("WMA 21 of RSI", wma, "#b779e2"),
        ]
    else:
        rsi = wilder_rsi(bars["Close"], RSI_PERIOD)
        indicators = [(f"RSI {RSI_PERIOD}", rsi, "#8395ae")]
    for label, values, color in indicators:
        chart.add_trace(go.Scatter(
            x=bars.index, y=values, mode="lines", name=label, line=dict(color=color, width=2),
        ), row=3, col=1)

    previous_rsi = rsi.shift()
    for name, crossings, color, marker in (
        (
            f"RSI Buy · Above {RSI_OVERSOLD}",
            (previous_rsi <= RSI_OVERSOLD) & (rsi > RSI_OVERSOLD),
            UP_COLOR, "triangle-up",
        ),
        (
            f"RSI Sell · Below {RSI_OVERBOUGHT}",
            (previous_rsi >= RSI_OVERBOUGHT) & (rsi < RSI_OVERBOUGHT),
            DOWN_COLOR, "triangle-down",
        ),
    ):
        points = rsi[crossings]
        if not points.empty:
            chart.add_trace(go.Scatter(
                x=points.index, y=points, name=name, mode="markers",
                marker=dict(color=color, size=10, symbol=marker, line=dict(color="white", width=1)),
                hovertemplate="RSI %{y:.2f}",
            ), row=3, col=1)

    if reclaim_strategy is not None and stock_analysis is None and interval == "Daily":
        points = rsi[reclaim_signals(reclaim_strategy, rsi, ema, wma)]
        if not points.empty:
            chart.add_trace(go.Scatter(
                x=points.index, y=points, name=reclaim_strategy, mode="markers",
                marker=dict(color="#7044a6", size=11, symbol="diamond", line=dict(color="white", width=1)),
                hovertemplate="RSI %{y:.2f}",
            ), row=3, col=1)

    if breakout_level is not None:
        chart.add_hline(
            y=breakout_level, line_color="#a87318", line_dash="dash",
            annotation_text=f"{BREAKOUT_SESSIONS}-day high · ₹{breakout_level:,.2f}",
            annotation_position="top left", row=1, col=1,
        )
    if stock_analysis is not None:
        for signal, color, marker in (
            ("Buy setup", UP_COLOR, "triangle-up"), ("Sell / Exit", DOWN_COLOR, "triangle-down"),
        ):
            events = stock_analysis.events[stock_analysis.events["Signal"] == signal]
            if not events.empty:
                chart.add_trace(go.Scatter(
                    x=events["Session"], y=events["Close"], name=signal, mode="markers",
                    marker=dict(color=color, size=10, symbol=marker),
                    text=events["Reason"], hovertemplate="%{text}<br>Close ₹%{y:.2f}<extra></extra>",
                ), row=1, col=1)
        if stock_analysis.plan is not None:
            for label, level, color in (
                ("Stop", stock_analysis.plan.stop, DOWN_COLOR),
                ("Target", stock_analysis.plan.target, UP_COLOR),
            ):
                chart.add_hline(
                    y=level, line_color=color, line_dash="dash",
                    annotation_text=f"{label} · ₹{level:,.2f}", annotation_position="top left",
                    row=1, col=1,
                )

    chart.add_hrect(y0=0, y1=50, fillcolor="#eaf5ff", line_width=0, layer="below", row=3, col=1)
    chart.add_hrect(y0=50, y1=100, fillcolor="#fcebea", line_width=0, layer="below", row=3, col=1)
    for level, label, color, dash, width in (
        (RSI_OVERSOLD, f"{RSI_OVERSOLD} · Oversold", "#376998", "dash", 1),
        (50, "50 · Midline", "#000000", "solid", 1.5),
        (RSI_OVERBOUGHT, f"{RSI_OVERBOUGHT} · Overbought", "#a1454e", "dash", 1),
    ):
        chart.add_hline(
            y=level, line_color=color, line_dash=dash, line_width=width,
            annotation_text=label, annotation_position="right", annotation_xshift=7,
            annotation_font=dict(color=color, size=11), row=3, col=1,
        )
    latest_price = bars["Close"].iloc[-1]
    chart.add_annotation(
        x=1, y=latest_price, xref="x domain", yref="y", xanchor="left", xshift=3,
        text=f"₹{latest_price:,.2f}", showarrow=False, borderpad=3,
        bgcolor="#17665d" if up_days.iloc[-1] else "#a74438", font=dict(color="white", size=11),
    )
    chart.update_yaxes(title_text="Price (₹)", side="right", automargin=True, row=1, col=1)
    chart.update_yaxes(title_text="Volume", tickformat="~s", row=2, col=1)
    chart.update_yaxes(title_text="RSI", range=[0, 100], tickvals=[0, RSI_OVERSOLD, 50, RSI_OVERBOUGHT, 100], row=3, col=1)
    chart.update_xaxes(rangeslider_visible=False)
    chart.update_layout(
        height=plot_height + 36,
        uirevision="price-chart",
        margin=dict(t=16, b=20, l=16, r=108),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
    )
    return chart


def stock_picker(label, key, *, available=None, help_text="Select a suggestion to load its chart."):
    directory = stock_directory()
    allow_other_symbols = available is None
    options = sorted(directory if allow_other_symbols else available)
    current = st.session_state.get(key)
    if allow_other_symbols:
        if current and current not in directory:
            options.insert(0, current)
        help_text += " For a symbol outside the list, type it and press Enter."
    return st.selectbox(
        label, options, index=None, key=key,
        format_func=lambda ticker: f"{ticker} · {directory[ticker]}" if ticker in directory else ticker,
        filter_mode="fuzzy", accept_new_options=allow_other_symbols,
        placeholder="Type a symbol or company name", help=help_text,
    )


def select_result(table_key, stock_key, symbols):
    selected = st.session_state[table_key].selection.cells
    if selected:
        row, _column = selected[0]
        st.session_state[stock_key] = symbols[row]


def weekly_signal_session(history, completed_through):
    last_week = history["Close"].resample("W-FRI").last().dropna().loc[:completed_through].index[-1]
    return history.loc[:last_week].index[-1]


def strategy_view(strategy, market, updated_at):
    cached = st.session_state.get("completed_strategy_results")
    if cached is None or cached["updated_at"] != updated_at:
        cached = {"updated_at": updated_at, "tables": {}}
        st.session_state.completed_strategy_results = cached
    if strategy not in cached["tables"]:
        prices = {
            symbol: completed_daily_history(history, updated_at, required_columns=("Close", "Volume"))
            for symbol, history in market.prices.items() if {"Close", "Volume"}.issubset(history.columns)
        }
        completed_through = completed_daily_cutoff(updated_at) - pd.Timedelta(days=1)
        matches = scan_strategy(prices, strategy, completed_through=completed_through)
        sessions = {}
        for symbol in matches["Symbol"]:
            history = prices[f"{symbol}.NS"]
            sessions[symbol] = (
                weekly_signal_session(history, completed_through) if strategy == WEEKLY_TREND else history.index[-1]
            )
        cached["tables"][strategy] = (matches.drop(columns="Session", errors="ignore"), sessions)
    results, sessions = cached["tables"][strategy]
    quotes, checked = latest_signal_quotes() if not results.empty else (None, None)
    if checked is not None:
        results = with_signal_times(results, results["Symbol"].map(sessions), quotes, checked_at=checked)

    stock_key = f"stock_{strategy}"
    st.subheader(strategy)
    st.caption(STRATEGY_DESCRIPTIONS[strategy])
    signal_price_note()
    st.subheader(f"Matches · {len(results)}")
    if results.empty:
        st.info("No stocks matched this strategy in the latest scan. You can still look up a chart below.")
    else:
        st.caption("Click a symbol to open its chart.")
        table_key = f"results_{strategy}_{updated_at.value}"
        strategy_dataframe(
            results, default_signal="Bullish trend" if strategy == WEEKLY_TREND else "Buy",
            width="stretch",
            height=min(360, 38 + 35 * len(results)),
            hide_index=True,
            on_select=lambda: select_result(table_key, stock_key, results["Symbol"].tolist()),
            selection_mode="single-cell",
            row_height=35,
            key=table_key,
            column_config={
                "Close_INR": st.column_config.NumberColumn(
                    "Daily close (₹)" if strategy == WEEKLY_TREND else "Signal price (₹)", format="localized",
                ),
                "Daily_RSI": "Daily RSI 9",
                "Daily_EMA3": "Daily EMA 3",
                "Daily_WMA21": "Daily WMA 21",
                "Weekly_RSI": "Weekly RSI 9",
                QUOTE_PRICE: st.column_config.NumberColumn(format="%.2f"),
                "Weekly_Confirmation": "Weekly confirmation",
                "Breakout_Level": st.column_config.NumberColumn("Breakout level (₹)", format="localized"),
                "Relative_Volume": st.column_config.NumberColumn("Volume vs 20-day avg", format="%.2f×"),
                "SMA_50": st.column_config.NumberColumn("50-day SMA (₹)", format="localized"),
                "SMA_200": st.column_config.NumberColumn("200-day SMA (₹)", format="localized"),
            },
        )

    if not market.prices:
        return
    available = {symbol.removesuffix(".NS") for symbol in market.prices}
    default = results["Symbol"].iloc[0] if not results.empty else None
    current = st.session_state.get(stock_key)
    if stock_key not in st.session_state or (current is not None and current not in available):
        st.session_state[stock_key] = default

    stock_col, interval_col = st.columns([3, 2], vertical_alignment="bottom")
    with stock_col:
        stock = stock_picker("Chart symbol", stock_key, available=available)
    with interval_col:
        interval = st.radio(
            "Chart interval", ["Daily", "Weekly"], horizontal=True,
            index=int(strategy == WEEKLY_TREND), key=f"interval_{strategy}",
        )
    if stock is None:
        return

    symbol = f"{stock}.NS"
    history = market.prices[symbol]
    history = completed_daily_history(history, updated_at, required_columns=("Close", "Volume"))
    if history.empty:
        st.info("No completed daily bars were available for this symbol.")
        return
    source = "NSE" if symbol in market.nse_fallbacks else "Yahoo Finance"
    st.markdown(f"### {stock} · ₹{history['Close'].iloc[-1]:,.2f}")
    st.caption(f"Latest completed close {signal_close_label(history.index[-1])} · {source}")
    st.button("Open in Stock Strategy", on_click=go_to, args=(STOCK_STRATEGY, stock))
    required_sessions = SMA_SLOW_SESSIONS + 1 if strategy == SMA_CROSSOVER else MIN_SESSIONS
    if len(history) < required_sessions:
        st.caption(f"{len(history)} sessions available. This strategy requires {required_sessions}.")
    breakout_level = None
    if strategy == BREAKOUT:
        reference = breakout_reference(history)
        if reference is None:
            st.caption("The breakout level needs 20 prior sessions with high and volume data.")
        else:
            breakout_level, _average_volume = reference
    price_height, rsi_height = chart_panel_heights()
    st.plotly_chart(
        stock_chart(
            history, interval, breakout_level,
            price_height=price_height, rsi_height=rsi_height,
            show_price_smas=strategy == SMA_CROSSOVER,
            reclaim_strategy=strategy if strategy in RECLAIM_STRATEGIES else None,
        ),
        width="stretch", config=PRICE_CHART_CONFIG, key=f"chart_{strategy}_{symbol}_{interval}",
    )


def go_to(view, symbol=None, *, chart_tab=None):
    if symbol is not None:
        st.session_state["stock_lookup"] = symbol
        st.session_state["stock_input"] = symbol
    if chart_tab is not None:
        st.session_state["chart_pattern_tab"] = chart_tab
    st.session_state["active_strategy"] = view


@st.cache_data(ttl=PRICE_REFRESH_SECONDS, max_entries=2, show_spinner=False)
def home_market_scan(as_of, _market):
    overview = scan_market_overview(
        _market, as_of, STRATEGY_DESCRIPTIONS, use_exchange_fallback=True, include_histories=True,
    )
    candidates = rank_home_setups(overview, as_of)
    trends = overview.groups[WEEKLY_TREND]
    completed_through = completed_daily_cutoff(as_of) - pd.Timedelta(days=1)
    trends["Session"] = trends["Symbol"].map(
        lambda symbol: weekly_signal_session(overview.histories[f"{symbol}.NS"], completed_through)
    )
    overview.histories.clear()
    return overview, candidates


@st.cache_data(ttl=900, max_entries=20, show_spinner=False)
def home_stock_news(symbol, company):
    return recent_company_news(f"{symbol}.NS", company, pd.Timestamp.now(tz="Asia/Kolkata"))


def _refresh_all_strategies():
    st.session_state["home_strategy_results"] = True
    market_snapshot.clear("NIFTY500")
    home_stock_news.clear()
    sector_quote_snapshot.clear()


def home_trade_setups():
    st.subheader("Top 2 trade setups")
    try:
        with st.spinner("Ranking the latest completed Nifty 500 signals…"):
            market, as_of = market_snapshot("NIFTY500")
            overview, candidates = home_market_scan(as_of, market)
    except (requests.RequestException, YFException, OSError, ValueError, KeyError):
        st.warning("The latest Nifty 500 scan is unavailable. Use **Scan All Strategies** to retry.")
        return None, None
    if overview.session is None or not candidates:
        st.info("No unambiguous Buy or Sell setups qualified on the latest completed session.")
        return overview, as_of

    st.caption(
        f"Signal close {signal_close_label(overview.session)} (regular NSE close) · {overview.covered}/{overview.total} Nifty 500 stocks · "
        "Ranked by agreement across signal families, then daily relative volume."
    )
    checked_at = pd.Timestamp.now(tz="Asia/Kolkata")
    quotes = None
    if (checked_at.date() > overview.session.date()
            and checked_at >= checked_at.normalize() + pd.Timedelta(hours=9, minutes=15)):
        try:
            quotes = sector_quote_snapshot(checked_at.floor("5min"))
        except (requests.RequestException, OSError, ValueError, KeyError):
            st.caption("NSE quotes are unavailable. Prices use the latest completed close.")

    directory = stock_directory()
    cards = [(candidate, latest_setup_price(candidate, overview.session, checked_at, quotes)) for candidate in candidates]
    cards.sort(key=lambda item: item[1].status not in ("Inside buy range", "Inside sell range"))
    news_slots = []
    for box, (candidate, reading) in zip(st.columns(len(cards), gap="small"), cards):
        symbol = candidate.symbol
        company = directory.get(symbol, "")
        with box, st.container(key=f"home_setup_card_{symbol}"):
            with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                              key=f"home_setup_title_{symbol}"):
                action = ":green[Buy setup]" if candidate.side == "Buy" else ":red[Sell setup]"
                st.markdown(f"#### {symbol} · {action}")
                strategy_badge(reading.status)

            plan = candidate.plan
            source = (
                f"NSE quote · {reading.timestamp:%d %b %H:%M:%S} IST"
                if reading.is_quote else f"Completed close · {signal_close_label(reading.timestamp)}"
            )
            with st.container(horizontal=True, key=f"home_setup_levels_{symbol}"):
                st.metric("Latest price", f"₹{reading.price:,.2f}", width="content")
                if plan is not None:
                    st.metric("Entry range", f"₹{plan.entry_low:,.2f}–₹{plan.entry_high:,.2f}", width="content")

            with st.container(horizontal=True, key=f"home_setup_details_{symbol}"):
                if plan is not None:
                    st.metric("Stop loss", f"₹{plan.stop:,.2f}", width="content")
                    st.metric("Target", f"₹{plan.target:,.2f}", width="content")
                st.metric("Signal families", candidate.families, width="content")
                volume = f"{candidate.relative_volume:.2f}×" if candidate.relative_volume is not None else "—"
                st.metric("Relative volume", volume, width="content")

            if reading.is_quote:
                st.caption(source)
            news_summary = st.container()
            with st.container(horizontal=True, gap="small", vertical_alignment="center"):
                st.button(
                    "Open chart", key=f"home_pick_chart_{symbol}", on_click=go_to,
                    args=(STOCK_STRATEGY, symbol), help=f"Open the {symbol} chart in Stock Strategy.",
                )
                with st.popover("Details", key=f"home_details_{symbol}"):
                    if company:
                        st.markdown(f"**{company}**")
                    st.caption(f"{source} · Signal close ₹{candidate.close:,.2f}")
                    st.caption(" · ".join(candidate.matches))
                    if plan is not None:
                        st.caption(f"Reference {plan.reference} · ₹{plan.reference_price:,.2f}")
                        st.caption(
                            "Entry extends 0.5 daily ATR 14 from the reference. The stop sits 1 ATR on the opposite side. "
                            "The target is 2R from the far edge of the entry range, where R is the distance from that edge to the stop."
                        )
                    else:
                        st.caption("Planned entry and exit levels are unavailable for this price history.")
                    news_details = st.container()
            news_slots.append((news_summary, news_details, symbol, company))

    for summary, details, symbol, company in news_slots:
        home_setup_news_view(summary, details, symbol, company)

    return overview, as_of


def home_setup_news_view(summary, details, symbol, company):
    news = home_stock_news(symbol, company)
    articles = sorted((*news.headlines, *news.filings), key=lambda item: item.published, reverse=True)
    if articles:
        article = articles[0]
        published = article.published.tz_convert("Asia/Kolkata")
        summary.caption(f"{article.publisher} · {published:%d %b} · {article.title}")
    else:
        summary.caption(f"No matching headlines or filings in the last {NEWS_DAYS} days.")

    with details:
        st.markdown("**Company news**")
        if news.unavailable:
            st.caption("Feed unavailable · " + ", ".join(news.unavailable))
        if not articles:
            st.caption(f"No matching headlines or filings in the last {NEWS_DAYS} days.")
        for article in articles:
            published = article.published.tz_convert("Asia/Kolkata")
            st.link_button(article.title, article.url, width="stretch")
            st.caption(f"{article.publisher} · {published:%d %b %H:%M} IST")
            strategy_badge(article.cue)


def market_navigation_links(active_page, surface):
    selected_page = active_page
    if active_page == CHART_PATTERNS and st.session_state.get("chart_pattern_tab") == WEEKLY_PAPER_TEST:
        selected_page = WEEKLY_PAPER_TEST
    groups = (
        ("Market", ":material/monitoring:", (HOME, MORNING_WATCHLIST, SECTOR_PERFORMANCE, LISTING_CALENDAR)),
        ("Strategies", ":material/strategy:", (SWING_ALERTS, INTRADAY_BREAKOUT, CHART_PATTERNS, STOCK_STRATEGY, *STRATEGY_DESCRIPTIONS)),
        ("Backtests & paper trades", ":material/science:", (WEEKLY_SWING, RSI_SWEEP, PAPER_TEST, WEEKLY_PAPER_TEST)),
        ("Portfolio", ":material/account_balance_wallet:", (PORTFOLIO, LONG_TERM_HOLDINGS)),
        ("Learn", ":material/menu_book:", (STRATEGY_GUIDE,)),
    )
    with st.container(key=f"market_desk_{surface}_links"):
        for group, icon, pages in groups:
            with st.expander(group, icon=icon, expanded=group in ("Market", "Strategies") or selected_page in pages):
                for page in pages:
                    is_selected = page == selected_page
                    if st.button(
                        page, key=f"market_nav_{surface}_{page}", type="primary" if is_selected else "secondary",
                        disabled=is_selected, width="stretch",
                    ):
                        destination = CHART_PATTERNS if page == WEEKLY_PAPER_TEST else page
                        chart_tab = WEEKLY_PAPER_TEST if page == WEEKLY_PAPER_TEST else None
                        if page == CHART_PATTERNS and active_page == CHART_PATTERNS:
                            chart_tab = "Scanner"
                        go_to(destination, chart_tab=chart_tab)
                        st.rerun()
        refresh = price_refresh_minutes()
        requested = st.selectbox(
            "Price refresh", PRICE_REFRESH_MINUTES, index=PRICE_REFRESH_MINUTES.index(refresh),
            format_func=lambda minutes: f"Every {minutes} minutes" if minutes else "Off",
            key=f"market_{surface}_price_refresh_{refresh}",
            help="Refreshes supported price and signal pages while open. Signal rules use completed candles.",
        )
        if requested != refresh:
            st.session_state["price_refresh_minutes"] = requested
            st.rerun()


@st.dialog("Explore", position="left", width=320)
def market_navigation_drawer(active_page):
    market_navigation_links(active_page, "drawer")


@st.fragment
def market_menu_button(active_page):
    if st.button("Menu", icon=":material/menu:", key="market_menu_open"):
        market_navigation_drawer(active_page)


def set_market_sidebar_hidden(hidden):
    st.session_state["market_sidebar_hidden"] = hidden


def market_sidebar(active_page):
    with st.container(key="market_desk_sidebar"):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.markdown("**Explore**")
            st.button(
                "Hide sidebar", icon=":material/left_panel_close:", key="market_sidebar_hide",
                on_click=set_market_sidebar_hidden, args=(True,),
            )
        market_navigation_links(active_page, "sidebar")


def market_header(active_page):
    with st.container(horizontal=True, vertical_alignment="center", key="market_desk_header"):
        market_menu_button(active_page)
        if st.session_state.get("market_sidebar_hidden", False):
            st.button(
                "Show sidebar", icon=":material/left_panel_open:", key="market_sidebar_show",
                on_click=set_market_sidebar_hidden, args=(False,),
            )
        heading = "h1" if active_page == HOME else "span"
        st.html(
            f'<div class="market-brand"><{heading}>{APP_NAME}</{heading}>'
            '<span class="market-brand-subtitle">NSE dashboard</span></div>'
        )


def home_view():
    with st.container(key="market_desk_home"):
        with st.container(horizontal=True, horizontal_alignment="right", key="home_actions"):
            st.button("Scan all strategies", type="primary", on_click=_refresh_all_strategies)
        overview, as_of = home_trade_setups()
        with st.container(key="home_sector_panel"):
            sector_performance_view()
        strategies = st.expander("All strategy results", key="home_strategy_results", on_change="rerun")
        if strategies.open:
            with strategies:
                all_strategies_view(overview, as_of)
        top_setups_backtest_view()
        listings = st.expander("Listings", key="home_listings", on_change="rerun")
        if listings.open:
            with listings:
                listing_calendar_view()
        enable_live_price_timer()


def all_strategies_view(result, as_of):
    with st.container():
        if result is None:
            st.info("No scanned results are available yet.")
            return
        if result.session is None:
            st.info("No completed price bars were available for the Nifty 500.")
            return

        st.caption(
            f"Signal close {signal_close_label(result.session)} (regular NSE close) · {result.covered}/{result.total} symbols on that session "
            f"· Price snapshot {as_of:%d %b %Y, %H:%M} IST. Each strategy applies its own history and volume rules."
        )
        if result.missing or result.off_session or result.recovered:
            with st.expander("Data coverage"):
                if result.recovered:
                    st.write(f"Latest bars filled from NSE archives ({len(result.recovered)}): " + ", ".join(result.recovered))
                if result.missing:
                    st.write(f"Missing price history ({len(result.missing)}): " + ", ".join(result.missing))
                if result.off_session:
                    st.write(f"No usable bar for the signal session ({len(result.off_session)}): " + ", ".join(result.off_session))

        st.caption(
            "Watchlist signals for research. Ranked by distinct signal families, then by volume versus the prior "
            "20 sessions. Daily Crossover and Daily + Weekly count as one family. Weekly Trend is shown with the "
            "grouped matches. Stocks with opposing signals appear in the groups."
        )
        quotes, checked = latest_signal_quotes()
        signal_price_note()
        buy, sell = st.columns(2)
        for box, label, ranked in (
            (buy, f"Top {TOP_LIMIT} buy setups", result.top_buys),
            (sell, f"Top {TOP_LIMIT} sell setups", result.top_sells),
        ):
            with box:
                st.markdown(f"##### {label}")
                if ranked.empty:
                    st.info("No qualifying setups on this session.")
                else:
                    strategy_dataframe(
                        with_signal_times(ranked, pd.Series(result.session, index=ranked.index), quotes, checked_at=checked),
                        hide_index=True, width="stretch",
                        column_config={
                            QUOTE_PRICE: st.column_config.NumberColumn(format="%.2f"),
                            "Close (₹)": st.column_config.NumberColumn(
                                format="%.2f", help="Closing price on the signal session, before any simulated entry.",
                            ),
                            "Signal families": st.column_config.NumberColumn(
                                help="Distinct matching entry rules. Daily Crossover and Daily + Weekly count once.",
                            ),
                            "Relative volume": st.column_config.NumberColumn(
                                format="%.2f×", help="Signal-session volume divided by average volume over the prior 20 sessions.",
                            ),
                            "Matched strategies": st.column_config.TextColumn(
                                help="The specific strategies that matched this stock on the signal session.",
                            ),
                        },
                    )

        if result.mixed:
            st.caption("Mixed signals: " + ", ".join(result.mixed))
        st.markdown("##### Matches by strategy")
        for strategy, matches in result.groups.items():
            with st.expander(f"{strategy} · {len(matches)} matches"):
                if matches.empty:
                    st.caption("No matches on this session.")
                else:
                    sessions = matches.get("Session", pd.Series(result.session, index=matches.index))
                    rows = with_signal_times(
                        matches.drop(columns="Session", errors="ignore"), sessions, quotes, checked_at=checked,
                    )
                    strategy_dataframe(
                        rows, hide_index=True, width="stretch",
                        column_config={QUOTE_PRICE: st.column_config.NumberColumn(format="%.2f")},
                    )


def top_setups_backtest_view():
    with st.expander("Backtest Top 10 Buy and Top 10 Sell"):
        st.caption(
            "A signal session is the completed trading day used to rank the stocks. Entry is at the next session’s open. "
            "ATR 14 measures recent price movement, including gaps. R is the entry-to-stop distance."
        )
        st.caption(
            "For a ₹100 buy entry with ₹4 ATR, a 1.5 × ATR stop is ₹94. A 0.5R target is ₹103. "
            "Sell setups simulate shorts with the stop above entry and target below it."
        )
        mode = st.radio("Comparison", ["Single setup", "Stop, target and holding sweep"], horizontal=True)
        sweeping = mode == "Stop, target and holding sweep"
        defaults = TopSetupSettings()
        with st.form("top_setups_backtest"):
            period, budget, costs = st.columns(3)
            signal_sessions = period.selectbox(
                "Signal sessions", [30, 60, 120, 250], index=1,
                help="Number of past completed trading sessions on which to build the ranked lists. Earlier bars warm up the indicators.",
            )
            trade_budget = budget.number_input(
                "Budget per trade (₹)", min_value=100, value=int(defaults.trade_budget), step=1000,
                help="Entry budget for each independent trade. Whole shares are rounded down. P/L sums those trades.",
            )
            cost_bps = costs.number_input(
                "Cost per side (bps)", min_value=0, max_value=9999, value=defaults.cost_bps,
                help="Cost applied separately to the entry and exit value. 10 bps means 0.10% on each side.",
            )
            stop, target, holding = st.columns(3)
            if sweeping:
                stops = stop.text_input(
                    "Stops (× ATR 14)", ", ".join(map(str, TOP_SWEEP_STOPS)),
                    help="Comma-separated multiples of the 14-session Average True Range on the signal day.",
                )
                targets = target.text_input(
                    "Targets (R)", ", ".join(map(str, TOP_SWEEP_TARGETS)),
                    help="Comma-separated multiples of R, the distance from entry to the initial stop.",
                )
                holds = holding.text_input(
                    "Holding periods (sessions)", ", ".join(map(str, TOP_SWEEP_HOLDS)),
                    help="Comma-separated whole numbers from 1 to 60. The entry session counts as day one.",
                )
                submitted = st.form_submit_button("Run Top 10 Sweep", type="primary")
            else:
                stop_atr = stop.number_input(
                    "Stop (× ATR 14)", min_value=0.25, value=defaults.stop_atr, step=0.25,
                    help="Distance from entry to stop, measured in multiples of the signal session’s ATR 14. ATR ₹4 × 1.5 gives a ₹6 stop distance.",
                )
                target_r = target.number_input(
                    "Target (R)", min_value=0.25, value=defaults.target_r, step=0.25,
                    help="Distance from entry to target, in multiples of the stop distance. A 0.5R target on ₹6 of risk is ₹3 away.",
                )
                holding_sessions = holding.number_input(
                    "Max holding sessions", min_value=1, max_value=60, value=defaults.holding_sessions,
                    help="Maximum trading days to hold an open position. The entry session counts as day one.",
                )
                submitted = st.form_submit_button("Run Top 10 Backtest", type="primary")

        result_key = "top_setups_sweep_result" if sweeping else "top_setups_backtest_result"
        if submitted:
            inputs = {"signal_sessions": signal_sessions, "trade_budget": trade_budget, "cost_bps": cost_bps}
            try:
                if sweeping:
                    stop_values = sweep_multipliers(stops, "stop multiples")
                    target_values = sweep_multipliers(targets, "target multiples")
                    hold_values = sweep_multipliers(holds, "holding periods")
                    if any(not days.is_integer() for days in hold_values):
                        raise ValueError("Holding periods must be whole numbers.")
                    settings = TopSetupSettings(**inputs)
                else:
                    settings = TopSetupSettings(
                        **inputs, holding_sessions=holding_sessions, stop_atr=stop_atr, target_r=target_r,
                    )
                with st.spinner("Rebuilding historical shortlists and replaying both sides…"):
                    market, as_of = reclaim_universe_history()
                    if sweeping:
                        result = sweep_top_setups(
                            market, as_of, settings, stops=stop_values, targets=target_values,
                            holding_periods=tuple(map(int, hold_values)), fill_exchange_gaps=True,
                        )
                    else:
                        result = backtest_top_setups(market, as_of, settings, fill_exchange_gaps=True)
            except (requests.RequestException, ValueError, KeyError) as exc:
                st.error(f"Could not complete the backtest. {exc}")
            else:
                st.session_state[result_key] = (result, settings)

        previous = st.session_state.get(result_key)
        if previous is None:
            return
        result, settings = previous
        coverage = result.coverage
        if coverage.first_session is None:
            st.info("No completed price history was available for the backtest.")
            return
        st.caption(
            f"{coverage.sessions} signal sessions ({coverage.first_session:%d %b %Y} to {coverage.last_session:%d %b %Y}) "
            f"· History for {coverage.covered}/{coverage.total} current constituents "
            f"· ₹{settings.trade_budget:,.0f} per trade · {settings.cost_bps} bps per side"
        )
        if coverage.archive_fills:
            st.caption(f"Filled {coverage.archive_fills} missing price bars from the NSE archive.")
        st.caption(
            "Wins and P/L use closed trades after entry and exit costs. Trade sizing uses whole shares. "
            "The simulation uses today’s Nifty 500 constituent list and excludes short borrowing costs."
        )
        columns = top_setup_result_columns()
        if sweeping:
            counts = result.profitable["Side"].value_counts()
            st.caption(
                f"{result.tested} settings tested per side · "
                f"{counts.get(TOP_BUY, 0)} profitable Buy settings · {counts.get(TOP_SELL, 0)} profitable Sell settings."
            )
            for side in (TOP_BUY, TOP_SELL):
                if side not in counts:
                    st.info(f"No {side} settings finished with positive net P/L.")
            if not result.winners.empty:
                st.markdown("##### Highest win rate among profitable settings")
                st.caption("Ties are ranked by higher net P/L, then more closed trades.")
                strategy_dataframe(result.winners, hide_index=True, width="stretch", placeholder="—", column_config=columns)
                if st.checkbox("Show all profitable settings", key="top_setups_all_profitable"):
                    strategy_dataframe(result.profitable, hide_index=True, width="stretch", placeholder="—", column_config=columns)
        else:
            st.caption(f"{settings.holding_sessions} sessions max · {settings.stop_atr:g} × ATR / {settings.target_r:g}R")
            strategy_dataframe(result.summary, hide_index=True, width="stretch", placeholder="—", column_config=columns)
            st.markdown("##### Cost sensitivity")
            st.caption(
                "These costs are applied to the same closed trades on entry and exit. A dash for break-even means "
                "there were no closed trades or the side lost money before fees."
            )
            strategy_dataframe(
                top_setup_cost_sensitivity(result.trades), hide_index=True, width="stretch", placeholder="—",
                column_config={
                    "Side": columns["Side"],
                    "Closed trades": columns["Closed trades"],
                    **{
                        column: st.column_config.NumberColumn(
                            format="%.2f", help=f"Net P/L after charging {bps} basis points on both entry and exit.",
                        )
                        for bps, column in COST_SENSITIVITY_COLUMNS.items()
                    },
                    BREAK_EVEN_COST_COLUMN: st.column_config.NumberColumn(
                        format="%.2f", help="Fee per side at which closed-trade P/L reaches zero, before rounding each trade.",
                    ),
                },
            )
            if not result.trades.empty and st.checkbox("Show closed trade log", key="top_setups_trade_log"):
                strategy_dataframe(
                    result.trades, hide_index=True, width="stretch",
                    column_config={
                        "Side": columns["Side"],
                        "Symbol": st.column_config.TextColumn(help="NSE ticker on the ranked list."),
                        "List rank": st.column_config.NumberColumn(help="Position on the buy or sell list on the signal session."),
                        "Signal session": st.column_config.DateColumn(
                            format="DD MMM YYYY", help="Completed trading date on which the stock earned its rank.",
                        ),
                        "Entry session": st.column_config.DateColumn(
                            format="DD MMM YYYY", help="Next market session. The trade enters at its opening price.",
                        ),
                        "Exit session": st.column_config.DateColumn(
                            format="DD MMM YYYY", help="Session when the stop, target, or holding limit was reached.",
                        ),
                        "Entry (₹)": st.column_config.NumberColumn(help="Simulated entry price per share."),
                        "Exit (₹)": st.column_config.NumberColumn(help="Simulated exit price per share."),
                        "Quantity": st.column_config.NumberColumn(help="Whole shares sized from the per-trade budget."),
                        "Stop (₹)": st.column_config.NumberColumn(help="Initial loss exit level per share."),
                        "Target (₹)": st.column_config.NumberColumn(help="Initial profit exit level per share."),
                        "Exit reason": st.column_config.TextColumn(help="Stop loss, target, or exit at the holding limit."),
                        "Net P/L (₹)": columns["Net P/L (₹)"],
                    },
                )


def weekly_swing_view():
    st.title(WEEKLY_SWING)
    st.caption(
        "Rank the Top 10 Buy setups at each completed week’s last close. Buy at the next market open and hold "
        "until the stop or target is reached. Training and validation start with separate positions and use the same settings."
    )
    defaults = WeeklySwingSettings()
    with st.form("weekly_swing_backtest"):
        training, validation, budget = st.columns(3)
        training_weeks = training.number_input(
            "Training weeks", min_value=4, max_value=104, value=defaults.training_weeks,
            help="Earlier completed weeks for comparing the entered rules. These trades are kept separate from validation.",
        )
        validation_weeks = validation.number_input(
            "Validation weeks", min_value=4, max_value=52, value=defaults.validation_weeks,
            help="Most recent completed weeks. The entered settings are applied as-is, with an empty portfolio at the start.",
        )
        trade_budget = budget.number_input(
            "Budget per trade (₹)", min_value=100, value=int(defaults.trade_budget), step=1000,
            help="Budget for buying whole shares in each simulated trade. Positions are sized independently.",
        )
        stop, target, costs = st.columns(3)
        stop_atr = stop.number_input(
            "Stop (× ATR 14)", min_value=0.25, value=defaults.stop_atr, step=0.25,
            help="Stop distance calculated from the 14-session average true range on the signal date.",
        )
        target_r = target.number_input(
            "Target (R)", min_value=0.25, value=defaults.target_r, step=0.25,
            help="Target distance as a multiple of the entry-to-stop distance. 2R sets the target twice as far away as the stop.",
        )
        cost_bps = costs.number_input(
            "Cost per side (bps)", min_value=0, max_value=9999, value=defaults.cost_bps,
            help="Cost charged on entry and again on exit. 15 bps is 0.15% per side.",
        )
        submitted = st.form_submit_button("Run Weekly Swing Backtest", type="primary")

    if submitted:
        settings = WeeklySwingSettings(training_weeks, validation_weeks, stop_atr, target_r, trade_budget, cost_bps)
        try:
            with st.spinner("Rebuilding weekly shortlists and replaying stops and targets…"):
                market, as_of = reclaim_universe_history()
                result = backtest_weekly_swings(market, as_of, settings, fill_exchange_gaps=True)
        except (requests.RequestException, ValueError, KeyError) as exc:
            st.error(f"Could not complete the weekly swing backtest. {exc}")
        else:
            st.session_state["weekly_swing_result"] = (result, settings)

    previous = st.session_state.get("weekly_swing_result")
    if previous is None:
        return
    result, settings = previous
    validation = result.summary.iloc[-1]
    st.subheader("Validation results")
    st.caption(
        f"Signals {validation['First signal session']:%d %b %Y} to {validation['Last signal session']:%d %b %Y} "
        f"· Prices through {validation['Prices through']:%d %b %Y}"
    )
    closed, win, pnl = st.columns(3)
    win_rate = validation["Win rate (%)"]
    closed.metric("Closed trades", int(validation["Closed trades"]))
    win.metric("Win rate", f"{win_rate:.2f}%" if pd.notna(win_rate) else "—")
    with pnl:
        signed_summary(
            "Net P/L after costs", validation["Net P/L (₹)"],
            help="Realized P/L from validation trades that hit a stop or target, with entry and exit costs deducted.",
        )

    st.subheader("Training and validation")
    st.caption(
        f"History for {result.coverage.covered}/{result.coverage.total} current Nifty 500 members "
        f"· {settings.stop_atr:g} × ATR / {settings.target_r:g}R "
        f"· ₹{settings.trade_budget:,.0f} per trade · {settings.cost_bps} bps per side"
    )
    columns = {
        **top_setup_result_columns(),
        **{
            name: st.column_config.DateColumn(format="DD MMM YYYY", help=description)
            for name, description in {
                "First signal session": "First completed week-end close used to rank stocks in this period.",
                "Last signal session": "Most recent completed week-end close used in this period.",
                "Prices through": "Last completed price bar used to monitor exits and estimate open P/L.",
            }.items()
        },
        "Open P/L estimate (₹)": st.column_config.NumberColumn(
            format="%.2f", help="Estimated P/L if known open positions were sold at the last available close, after hypothetical costs.",
        ),
        "P/L incl. open (₹)": st.column_config.NumberColumn(
            format="%.2f", help="Realized P/L plus the estimated P/L of known open positions.",
        ),
    }
    strategy_dataframe(result.summary, hide_index=True, width="stretch", placeholder="—", column_config=columns)
    st.caption(
        "Unfilled entries and trades with missing exit bars are excluded from win rate and realized P/L. "
        "Open positions are marked separately at the period-end close. Positions do not carry from training into validation."
    )
    if result.coverage.archive_fills:
        st.caption(f"Filled {result.coverage.archive_fills} missing price bars from the NSE archive.")
    if not result.trades.empty and st.checkbox("Show weekly closed trade log"):
        strategy_dataframe(
            result.trades.drop(columns="Side"), hide_index=True, width="stretch",
            column_config={
                **{name: st.column_config.DateColumn(format="DD MMM YYYY") for name in ("Signal session", "Entry session", "Exit session")},
                "Net P/L (₹)": columns["Net P/L (₹)"],
            },
        )


def top_setup_result_columns():
    return {
        "Side": st.column_config.TextColumn(help="Buy replays long trades. Sell replays simulated short trades."),
        "Closed trades": st.column_config.NumberColumn(help="Trades with both an entry and a known exit."),
        "Wins": st.column_config.NumberColumn(help="Closed trades with positive P/L after costs."),
        "Win rate (%)": st.column_config.NumberColumn(format="%.2f", help="Wins divided by closed trades, as a percentage."),
        "Net P/L (₹)": st.column_config.NumberColumn(format="%.2f", help="Profit or loss in rupees after entry and exit costs."),
        "Open trades": st.column_config.NumberColumn(help="Filled trades whose exit was still pending at the end of the replay."),
        "Missing exit data": st.column_config.NumberColumn(help="Filled trades excluded from P/L because a required price bar was missing."),
        "Skipped or unfilled": st.column_config.NumberColumn(
            help="Signals without an eligible fill, including overlapping trades or missing next opens.",
        ),
        "Stop (× ATR 14)": st.column_config.NumberColumn(help="Multiple of signal-day ATR 14 used to set the stop distance."),
        "Target (R)": st.column_config.NumberColumn(help="Multiple of the entry-to-stop distance used to set the target."),
        "Max holding sessions": st.column_config.NumberColumn(help="Maximum holding time in trading sessions, counting entry as day one."),
    }


@st.cache_data(ttl=3600, show_spinner=False)
def listed_equity_snapshot():
    return load_listed_equities()


@st.cache_data(ttl=900, show_spinner=False)
def ipo_issue_snapshot():
    return load_ipo_issues()


@st.cache_data(ttl=900, show_spinner=False)
def listing_close_snapshot(cutoff):
    return load_listing_closes(cutoff)


def listing_calendar_view():
    as_of = pd.Timestamp.now(tz="Asia/Kolkata")
    today = as_of.tz_localize(None).normalize()
    listed, upcoming = st.columns([3, 2])
    equities, missing_segments = listed_equity_snapshot()
    recent = recent_listings(equities, today)
    feeds, missing_feeds = ipo_issue_snapshot()
    with listed, st.container(border=True):
        st.markdown("#### Newly listed · last 2 years")
        st.caption(f"{len(recent)} NSE equities · {(today - pd.DateOffset(years=2)):%d %b %Y} to {today:%d %b %Y}")
        if missing_segments:
            st.warning(f"Listing data unavailable for {', '.join(missing_segments)}.")
        if not recent.empty:
            closes = listing_close_snapshot(completed_daily_cutoff(as_of))
            quotes, checked = latest_signal_quotes()
            quote_prices, quote_times = nse_quote_fields(recent["Symbol"], quotes, checked)
            rows = listing_performance(recent, feeds.get("Issue closed", []), closes, quote_prices, quote_times)
            st.caption(
                f"IPO price available for {rows[IPO_PRICE].count()}/{len(rows)} listings. "
                "Current price uses today's NSE quote where available, or the latest NSE close from the past week."
            )
            strategy_dataframe(
                rows, width="stretch", height=320, hide_index=True,
                column_config={
                    "Listed on": st.column_config.DateColumn(format="DD MMM YYYY"),
                    IPO_PRICE: st.column_config.NumberColumn(
                        format="%.2f", help="Final NSE IPO issue price per share. Blank when no matching IPO price is published.",
                    ),
                    CURRENT_PRICE: st.column_config.NumberColumn(format="%.2f"),
                    IPO_GAIN: st.column_config.NumberColumn(
                        format="%+.2f%%",
                        help="(Current price − IPO price) ÷ IPO price × 100. Excludes dividends, splits, and bonuses.",
                    ),
                    PRICE_AS_OF: st.column_config.TextColumn(help="NSE quote timestamp in IST or the completed session date."),
                },
            )
        st.markdown(f"[NSE securities lists]({NSE_SECURITIES_PAGE})")

    with upcoming, st.container(border=True):
        st.markdown("#### Upcoming listings")
        calendar = upcoming_listings(feeds, set(equities["Symbol"]), today)
        pending = int(calendar["Listing date"].isna().sum())
        if missing_feeds:
            st.warning(f"NSE issue data unavailable for {', '.join(missing_feeds).lower()}.")
        if calendar.empty:
            if feeds:
                st.info("NSE has no upcoming or recently closed equity IPOs to show right now.")
        else:
            st.caption(f"{len(calendar) - pending} scheduled · {pending} listing dates pending")
            st.dataframe(
                calendar, width="stretch", height=min(240, 38 + 35 * len(calendar)), hide_index=True, row_height=35,
                column_config={
                    "Listing date": st.column_config.DateColumn(format="DD MMM YYYY"),
                    "Issue closes": st.column_config.DateColumn(format="DD MMM YYYY"),
                },
            )
            if pending:
                st.caption("A blank listing date means NSE has yet to publish it. The issue close is a separate date.")
        st.markdown(f"[NSE IPO calendar]({NSE_IPO_PAGE})")


@st.fragment(run_every=PRICE_REFRESH_SECONDS)
def sector_performance_view():
    as_of = pd.Timestamp.now(tz="Asia/Kolkata")
    cutoff = completed_daily_cutoff(as_of)
    try:
        with st.spinner("Loading Nifty 500 sector prices…"):
            sectors = nifty500_sectors()
            market = watchlist_session_history(cutoff)
            quotes = None
            if as_of.normalize() + pd.Timedelta(hours=9, minutes=15) <= as_of and as_of.hour < 16:
                try:
                    quotes = sector_quote_snapshot(as_of.floor("5min"))
                except (requests.RequestException, ValueError, KeyError):
                    st.caption("The quote feed is unavailable. Showing completed sessions.")
            previous, session, summary, stocks = sector_performance(market, sectors, as_of, quotes=quotes)
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.warning(f"Could not load sector performance. {exc}")
        return

    if summary.empty:
        st.info("No sector moves are available until two sessions can be compared.")
        return

    total = len(market.prices) + len(market.missing)
    if quotes is not None and session >= cutoff:
        basis = f"{session:%d %b %Y} intraday vs {previous:%d %b %Y} close · NSE quote time {quotes.timestamp:%H:%M:%S} IST"
    else:
        basis = f"{session:%d %b %Y} close vs {previous:%d %b %Y} close"
    rising = summary["Direction"].eq("Green").sum()
    falling = summary["Direction"].eq("Red").sum()
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.subheader("Nifty 500 sector movers")
        with st.container(horizontal=True, width="content"):
            st.badge(f"{rising} up", color="green")
            st.badge(f"{falling} down", color="red")
    st.caption(f"{basis} · {summary['Stocks'].sum()}/{total} stocks · Equal weight · Updates every 5 minutes while this view is open")

    show_all = st.toggle("Show all sectors", key="home_show_all_sectors")
    visible = visible_sector_moves(summary, show_all=show_all)
    plot_key = "home_sector_movers"
    st.plotly_chart(
        sector_movers_chart(summary, visible), key=plot_key, width="stretch",
        config={"displayModeBar": False}, selection_mode="points",
        on_select=lambda: _select_sector_bar(plot_key),
    )
    sector = st.selectbox(
        "Inspect sector", sorted(summary["Sector"]), index=None,
        placeholder="Choose a sector or select a bar", key="home_sector",
    )
    if sector is not None:
        sector_stocks_view(stocks.loc[stocks["Sector"].eq(sector)], sector, session)


def _select_sector_bar(plot_key):
    points = st.session_state[plot_key].selection.points
    if points and points[-1].get("customdata"):
        st.session_state["home_sector"] = points[-1]["customdata"][0]


def sector_stocks_view(stocks, sector, session):
    st.markdown(f"##### {sector}")
    stock_key = f"home_sector_stock_{sector}"
    if stocks.empty:
        st.info("No stocks in this sector have prices for both sessions.")
    else:
        stocks = stocks.sort_values(["Change", "Symbol"], ascending=[False, True]).copy()
        stocks["Move"] = "Flat"
        stocks.loc[stocks["Up"].eq(1), "Move"] = "Up"
        stocks.loc[stocks["Down"].eq(1), "Move"] = "Down"
        up, down = int(stocks["Up"].sum()), int(stocks["Down"].sum())
        st.caption(f"{up} up · {down} down · {len(stocks) - up - down} flat. Click a stock to open its chart.")
        symbols = stocks["Symbol"].tolist()
        table_key = f"home_sector_stocks_{sector}_{session:%Y%m%d}_{hash(tuple(symbols))}"
        strategy_dataframe(
            stocks[["Symbol", "Move", "Change"]],
            width="stretch", height=min(270, 38 + 35 * len(stocks)), hide_index=True, row_height=35,
            key=table_key, on_select=lambda: select_result(table_key, stock_key, symbols),
            selection_mode="single-cell",
            column_config={"Change": st.column_config.NumberColumn("Change (%)", format="%+.2f")},
        )
    if stock := st.session_state.get(stock_key):
        selected_stock_chart(stock)


def long_term_stock_chart(stock):
    selected_stock_chart(stock, show_long_sma=True)


@st.cache_data(ttl=PRICE_REFRESH_SECONDS, max_entries=32, show_spinner=False)
def _holding_chart_history(stock, exchange):
    if exchange == "BSE":
        history = yf.Ticker(f"{stock}.BO").history(period="1y", auto_adjust=False, timeout=8)
        return history, "Yahoo Finance · BSE"
    if exchange == "NSE" and stock.endswith("-GB"):
        symbol = f"{stock.removesuffix('-GB')}.NS"
        cutoff = completed_daily_cutoff(pd.Timestamp.now(tz="Asia/Kolkata"))
        market = nse_cash_history({symbol: "GB"}, cutoff)
        return market.prices.get(symbol), "NSE cash archives"
    if exchange == "NSE":
        symbol = f"{stock}.NS"
        market, _ = stock_snapshot(symbol)
        source = "NSE" if symbol in market.nse_fallbacks else "Yahoo Finance · NSE"
        return market.prices.get(symbol), source
    return None, exchange


def zerodha_holding_chart(stock, exchange):
    label = f"{stock} · {exchange}"
    try:
        with st.spinner(f"Loading {label} chart…"):
            history, source = _holding_chart_history(stock, exchange)
    except (requests.RequestException, YFException, ValueError, KeyError, OSError):
        st.warning(f"Could not load price history for {label}. Try again later.")
        return
    if history is None or history.empty:
        st.info(f"No price history was available for {label}.")
        return
    _render_selected_stock_chart(label, f"zerodha_{exchange}_{stock}", history, source, show_long_sma=True)
    ai_stock_brief_view(holding_stock_brief_data(stock, exchange, history), chart_only=True)


def selected_stock_chart(stock, *, watchlist_levels=None, show_long_sma=False):
    symbol = f"{stock}.NS"
    try:
        with st.spinner(f"Loading {stock} chart…"):
            market, _ = stock_snapshot(symbol)
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.warning(f"Could not load the chart for {stock}. {exc}")
        return

    history = market.prices.get(symbol)
    if history is None or history.empty:
        st.info(f"No price history was available for {stock}.")
        return

    source = "NSE" if symbol in market.nse_fallbacks else "Yahoo Finance"
    _render_selected_stock_chart(
        stock, symbol, history, source, watchlist_levels=watchlist_levels, show_long_sma=show_long_sma,
    )


def _render_selected_stock_chart(stock, symbol, history, source, *, watchlist_levels=None, show_long_sma=False):
    st.subheader(f"{stock} chart")
    st.caption(f"Latest session {history.index[-1]:%d %b %Y} · {source}")
    interval = st.radio("Chart interval", ["Daily", "Weekly"], horizontal=True, key="selected_stock_chart_interval")
    price_height, rsi_height = chart_panel_heights()
    chart = stock_chart(
        history, interval, show_long_sma=show_long_sma, price_height=price_height, rsi_height=rsi_height,
    )
    if watchlist_levels is not None:
        st.caption(
            f"Watchlist reference levels · {watchlist_levels.session:%d %b %Y} signal session. "
            "Markers show the first reported touch of each level after that session. "
            "Daily bars show the date of a touch. The order of moves within a bar is unknown."
        )
        add_watchlist_chart_levels(chart, watchlist_levels)
        add_watchlist_chart_markers(chart, history, watchlist_levels, interval)
    st.plotly_chart(chart, width="stretch", config=PRICE_CHART_CONFIG, key=f"selected_stock_chart_{symbol}_{interval}")


def add_watchlist_chart_levels(chart, levels):
    range_label, shade, ink = (
        ("Buy range", "#22c55e", "#166534") if levels.bullish else ("Sell range", "#3b82f6", "#1e40af")
    )
    chart.add_hrect(
        y0=levels.low, y1=levels.high, fillcolor=shade, opacity=0.23,
        line_width=0, layer="below", row=1, col=1,
    )
    chart.add_annotation(
        x=0.5, y=(levels.low + levels.high) / 2, xref="x domain", yref="y",
        text=range_label, showarrow=False, bgcolor="#ffffff", borderpad=3,
        font=dict(color=ink, size=11),
    )
    for label, price, color, background, position in (
        ("Target", levels.target, "#0f766e", "#ccfbf1", "top left"),
        ("Invalidation", levels.invalidation, "#b91c1c", "#fee2e2", "bottom left"),
    ):
        chart.add_hline(
            y=price, line_color=color, line_dash="dash", line_width=1.5,
            annotation_text=f"{label} · ₹{price:,.2f}", annotation_position=position,
            annotation_font=dict(color=color, size=11), annotation_bgcolor=background, annotation_borderpad=3,
            row=1, col=1,
        )


def add_watchlist_chart_markers(chart, history, levels, interval):
    styles = {
        "Buy range entered": ("triangle-up", "#166534"),
        "Sell range entered": ("triangle-down", "#1e40af"),
        "Target reached": ("diamond", "#0f766e"),
        "Invalidation reached": ("x", "#b91c1c"),
    }
    for hit in watchlist_hits(history, levels):
        candle_date = hit.session
        if interval == "Weekly":
            candle_date = pd.offsets.Week(weekday=4).rollforward(candle_date)
        marker, color = styles[hit.kind]
        chart.add_trace(
            go.Scatter(
                x=[candle_date], y=[hit.price], name=hit.kind, mode="markers",
                marker=dict(symbol=marker, color=color, size=12, line=dict(color="white", width=1)),
                customdata=[hit.session.strftime("%d %b %Y")],
                hovertemplate=f"{hit.kind}<br>%{{customdata}} · ₹%{{y:,.2f}}<extra></extra>",
            ),
            row=1, col=1,
        )


def strategy_guide_view():
    st.title(STRATEGY_GUIDE)
    st.subheader("Worked example · 5-day RSI paper trade")
    st.caption("Hypothetical prices for one stock. Follow the example after the daily session and again at the next open.")
    st.markdown("""
Use the **5-Day RSI Paper-Test Scanner** to find a current signal. Use **RSI Crossover Sweep** when you want to compare historical stop and target settings.

1. **Monday after 4 p.m. IST, check the scanner.** Suppose a sample stock closes at ₹100 with RSI 9 at **28**. Its fast RSI average (EMA 3) was **23** yesterday, below the slow average (WMA 21) at **24**. Today the fast average is **25.5**, above the slow average at **24.5**. The averages crossed and RSI is in the **0–30** range, so this is a signal. If the scanner has no match for the displayed session, there is no new entry to log.
2. **Tuesday after the open, refresh the scan.** Before the opening price arrives, the scanner uses Monday's ₹100 close as an estimate. Suppose the stock actually opens at **₹101**. That is your simulated entry. Copy the updated levels to your paper-trade log and count Tuesday as day 1.

| Plan | After Monday's close (estimate) | After Tuesday's open (paper trade) |
| --- | ---: | ---: |
| Entry | ₹100.00 | ₹101.00 |
| Stop loss | ₹94.00 | ₹95.00 |
| Target | ₹101.50 | ₹102.50 |

Monday's **ATR 14** in this example is **₹4**, a measure of recent daily price movement. The stop distance is **1.5 × ₹4 = ₹6**. That ₹6 is **1R**, the initial risk per share. The **0.25R** target is **₹1.50 above entry**.

3. **Log the first exit.** If price reaches **₹102.50** with the stop untouched, record a target exit. At **0.10% cost per side**, that is about **₹1.30 net profit per share**. If price falls to the **₹95 stop** first, record a stop exit. An opening gap through either level uses the opening price. If both levels are touched on the same daily bar, record the stop first. If RSI closes below both of its averages, the model exits at the next open. If the trade is still open at the end of trading session 5, record that session's close.
""")
    st.button(f"Open {PAPER_TEST}", on_click=go_to, args=(PAPER_TEST,))
    st.subheader("Choose a strategy")
    st.markdown("""
| What you want to check | Where to go | What to look for |
| --- | --- | --- |
| A morning shortlist of bullish and bearish price setups | **Morning Watchlist** | Uses the last completed session. Refresh during the day to check the latest available price for each name. |
| One stock's signals, stop and exit levels, or past trades | **Stock Strategy → Signals** or **Backtest** | Pick a ticker and check its latest completed session or inspect its trade history. |
| An early oversold momentum crossover | **Stock Strategy → RSI Crossover** | EMA 3 crosses above WMA 21 on RSI 9. Keep the default 0–30 range to study signals while RSI is still oversold. |
| An oversold bounce after RSI recovers above 30 | **Oversold Reclaim** | RSI 9 crosses above 30, stays below 50, and finishes above both of its moving averages. |
| A stronger daily momentum setup | **Hilega Milega RSI Reclaim** or **Daily Crossover** | Reclaim tracks RSI itself regaining both averages above 50. Daily Crossover tracks the two RSI averages crossing, with RSI above 50 and price above its five-session average. |
| A daily signal with a weekly trend filter | **Daily + Weekly** | The daily crossover and weekly momentum conditions must both pass. Use **Weekly Trend** to check the broader weekly trend on its own. |
| Price breaking out with volume | **Breakout** | The close exceeds the prior 20-session high and volume exceeds its prior 20-session average. |
| A slower bullish or bearish trend change | **50/200-Day Crossover** | The 50-day price average crosses the 200-day average. |
""")
    st.subheader("Compare exits before paper-testing")
    st.markdown("""
1. Open **RSI Crossover Sweep** and keep **RSI 9 range** at **0–30** for the oversold crossover. Enter your stop multiples, target multiples, and estimated total cost per side. **10 bps is 0.10% per side.**
2. Click **Run all 6 sweeps**. Use **5 sessions** to study shorter holds and **10 or 20 sessions** to allow more time. These are maximum holds. A stop, target, or RSI exit can close a trade earlier. Compare the same hold with and without weekly confirmation to see what the filter changes.
3. Check **Trades**, **Equal-weight net**, and **Avg net per trade** alongside win rate. The table shows one qualifying setting per group. A group with zero qualifying settings has no winner. To see all qualifying pairs for one group, select its holding limit and weekly filter, then click **Run stop and target sweep**.
4. Pick one setting for your paper test and keep it fixed while you log new signals. In the sweep, a **win** is a closed trade with positive net P/L after costs. Check the average net return as well, since a winning trade and a losing trade can have very different sizes.
""")
    st.caption("For daily checks, refresh after the NSE session. Stock Strategy uses 4 p.m. IST as its cutoff for the current daily bar. Confirm the displayed signal date before logging a trade.")
    st.button("Open RSI Crossover Sweep", on_click=go_to, args=(RSI_SWEEP,))


def stock_strategy_view():
    st.title(STOCK_STRATEGY)
    st.caption("Daily signals for one NSE stock, based on completed sessions.")
    st.button("Open RSI Crossover Sweep", on_click=go_to, args=(RSI_SWEEP,))
    if "stock_input" not in st.session_state:
        st.session_state["stock_input"] = st.session_state.get("stock_lookup")
    lookup = stock_picker("NSE symbol or company", "stock_input")
    st.session_state["stock_lookup"] = lookup
    views = ["Signals", "Backtest", "RSI Crossover"]
    tabs = st.tabs(views, key="stock_view_tab", on_change="rerun")
    for view, tab in zip(views, tabs):
        if tab.open:
            with tab:
                if view == "RSI Crossover":
                    stock_rsi_crossover_tab(lookup)
                elif lookup is None:
                    st.info("Select a stock above to view its data.")
                else:
                    show_stock_strategy_tab(lookup, view)


def show_stock_strategy_tab(lookup, view, *, rsi_range=RSI_CROSSOVER_RANGE):
    try:
        symbol = parse_nse_symbol(lookup)
        if st.button("Refresh prices", key="refresh_stock_prices"):
            stock_snapshot.clear(symbol)
            sector_quote_snapshot.clear()
        with st.spinner(f"Loading {symbol.removesuffix('.NS')}…"):
            market, updated = stock_snapshot(symbol)
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.error(str(exc))
        return
    if symbol not in market.prices:
        st.warning(f"No daily price history was available for {symbol.removesuffix('.NS')}.")
        return

    prices = market.prices[symbol]
    if not {"High", "Low", "Close", "Volume"}.issubset(prices.columns):
        st.warning("The strategy requires daily high, low, close, and volume data.")
        return
    history = completed_daily_history(prices, updated)
    if history.empty:
        st.warning("No completed trading sessions were available.")
        return

    source = "NSE" if symbol in market.nse_fallbacks else "Yahoo Finance"
    st.subheader(symbol.removesuffix(".NS"))
    st.caption(
        f"Signal close {signal_close_label(history.index[-1])} (regular NSE close) · {source} "
        f"· Data loaded {updated:%H:%M:%S} IST"
    )
    if view in ("Signals", "RSI Crossover"):
        quotes, checked = latest_signal_quotes()
        rows = with_signal_times(
            pd.DataFrame({"Symbol": [symbol]}), pd.Series([history.index[-1]]), quotes, checked_at=checked,
        )
        price, reported = rows.loc[0, [QUOTE_PRICE, QUOTE_TIME]]
        if pd.notna(price):
            st.caption(f"Latest NSE price ₹{price:,.2f} · Quote {reported} IST")
        else:
            st.caption("No timestamped NSE quote for this stock today. Live quote coverage is Nifty 500.")
    if view == "RSI Crossover":
        stock_rsi_crossover_view(symbol, history, *rsi_range)
        enable_live_price_timer()
        return

    analysis = analyze_stock(history)
    if view == "Signals":
        stock_signals_view(symbol, history, analysis)
        enable_live_price_timer()
    else:
        stock_backtest_view(symbol, history, analysis)


def stock_signals_view(symbol, history, analysis):
    status, price = st.columns(2)
    with status:
        st.caption("Latest model signal")
        strategy_badge(analysis.signal)
    price.metric("Session close", f"₹{history['Close'].iloc[-1]:,.2f}")
    st.write(analysis.reason)

    if analysis.plan is not None:
        st.caption(f"Open model setup from {analysis.plan.session:%d %b %Y}")
        entry, stop, target = st.columns(3)
        entry.metric("Reference entry", f"₹{analysis.plan.entry:,.2f}")
        stop.metric("Stop level", f"₹{analysis.plan.stop:,.2f}")
        target.metric("Target level", f"₹{analysis.plan.target:,.2f}")

    price_height, rsi_height = chart_panel_heights()
    st.plotly_chart(
        stock_chart(
            history, "Daily", show_price_smas=True, stock_analysis=analysis,
            price_height=price_height, rsi_height=rsi_height,
        ),
        width="stretch", config=PRICE_CHART_CONFIG, key=f"stock_strategy_chart_{symbol}",
    )
    st.subheader("Recent signals")
    if analysis.events.empty:
        st.caption("No signals fired in the available history.")
    else:
        strategy_dataframe(
            analysis.events.iloc[::-1].head(30).assign(
                **{SIGNAL_CLOSE_TIME: analysis.events["Session"].map(signal_close_label)},
            ).drop(columns="Session"), width="stretch", hide_index=True,
            column_config={
                "Close": st.column_config.NumberColumn("Close (₹)", format="%.2f"),
                "Stop": st.column_config.NumberColumn("Stop (₹)", format="%.2f"),
                "Target": st.column_config.NumberColumn("Target (₹)", format="%.2f"),
            },
        )

    with st.expander("How this strategy works"):
        st.markdown(
            "- A **buy setup** requires a volume-confirmed 20-day breakout, a bullish 50/200-day "
            "SMA cross, or RSI 14 crossing above 50, with price above its 50-day SMA.\n"
            "- A **bearish watch** flags a volume-confirmed 20-day breakdown, a bearish 50/200-day "
            "SMA cross, or RSI 14 crossing below 50 while the model has no open position.\n"
            f"- The signal close sets the **reference entry**. The **stop** is "
            f"{STOP_ATR_MULTIPLE} × ATR 14 below entry, and the target is "
            f"{TARGET_R_MULTIPLE} × the entry-to-stop distance above entry.\n"
            "- A **sell or exit** fires when the close reaches the stop or target, falls below the "
            "50-day SMA, or produces a bearish signal while a model position is open.\n"
            "- Signals use completed daily closes and represent a long-only model. "
            "Stop and target levels are close-based alerts. The dashboard does not place orders."
        )


def stock_rsi_range():
    return st.slider(
        "RSI 9 range", min_value=0, max_value=100, value=RSI_CROSSOVER_RANGE,
        key="stock_rsi_range", help="Both endpoints count. The range filters crossovers by RSI on the signal date.",
    )


def rsi_sweep_page():
    st.title(RSI_SWEEP)
    st.caption("All Nifty 500 · Bullish EMA 3 / WMA 21 crossover of RSI 9")
    st.button("Open Strategy Guide", on_click=go_to, args=(STRATEGY_GUIDE,))
    stock_rsi_sweep_view(*stock_rsi_range())


def paper_test_scanner_view():
    st.title(PAPER_TEST)
    enable_live_price_timer()
    lower, upper = PAPER_TEST_RSI_RANGE
    st.caption(
        f"All Nifty 500 · Bullish EMA 3 / WMA 21 crossover of RSI 9 · RSI {lower}–{upper} · "
        f"No weekly filter · {PAPER_TEST_HOLDING_SESSIONS}-session limit · "
        f"{PAPER_TEST_STOP_ATR:g} × ATR stop · {PAPER_TEST_TARGET_R:g}R target"
    )
    st.write("Run after 4 p.m. IST and check the signal session shown below. "
             "If you already have an open paper trade in a stock, skip a new entry.")
    if st.button("Refresh paper-test scan", type="primary"):
        reclaim_universe_history.clear()
        sector_quote_snapshot.clear()

    try:
        with st.spinner("Checking the latest completed session across the Nifty 500…"):
            market, as_of = reclaim_universe_history()
            result = rsi_crossover_paper_scan(market, as_of)
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.error(f"Could not scan the Nifty 500. {exc}")
        return

    if result.last_session is not None:
        st.subheader(f"Signal close · {signal_close_label(result.last_session)}")
        st.caption(f"Data checked at {as_of:%d %b %Y, %H:%M} IST")
    universe_coverage_view(result)
    if not result.eligible:
        st.warning("No stocks had usable crossover data for the latest completed session.")
        return
    if result.signals.empty:
        st.info("No bullish crossover signals matched this setup on the displayed session.")
        return

    st.subheader(f"Latest signals · {len(result.signals)}")
    st.caption("Before the next open is available, prices use the signal close as an estimate. "
               "Refresh after the next open to update the paper entry, stop, and target using the published opening price.")
    quotes, checked = latest_signal_quotes()
    signal_price_note()
    rows = with_signal_times(
        result.signals, pd.Series(result.last_session, index=result.signals.index), quotes, checked_at=checked,
    )
    strategy_dataframe(
        rows, default_signal="Buy", width="stretch", hide_index=True,
        column_config={
            QUOTE_PRICE: st.column_config.NumberColumn(format="%.2f"),
            "Entry session": st.column_config.DateColumn(format="DD MMM YYYY"),
            **{
                column: st.column_config.NumberColumn(format="%.2f")
                for column in ("RSI 9", "ATR 14", "Paper entry", "Stop loss", "Target")
            },
        },
    )


def morning_watchlist_view():
    st.title(MORNING_WATCHLIST)
    st.write("Open this page in the morning for setups from the last completed session. "
             "Use **Refresh prices** or set **Price refresh** to 5 or 15 minutes in the left menu.")
    st.caption(
        f"Strategy: close beyond the prior {BREAKOUT_SESSIONS}-session high or low on above-average volume. "
        f"Minimum ₹{MIN_PRICE:g} close and {MIN_VOLUME:,} shares traded on the signal day. "
        "Ranked by relative volume, then by how far the close broke the price level."
    )
    if st.button("Refresh prices", type="primary"):
        market_snapshot.clear("NIFTY500")
        watchlist_session_history.clear()

    as_of = pd.Timestamp.now(tz="Asia/Kolkata")
    try:
        with st.spinner("Loading completed NSE sessions…"):
            market = watchlist_session_history(completed_daily_cutoff(as_of))
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.error(f"Could not load the Nifty 500 watchlist. {exc}")
        enable_live_price_timer()
        return

    quotes = None
    if as_of >= as_of.normalize() + pd.Timedelta(hours=9, minutes=15):
        try:
            with st.spinner("Checking latest available prices…"):
                quotes, _ = market_snapshot("NIFTY500")
        except (requests.RequestException, ValueError, KeyError):
            st.warning("Latest prices are unavailable. Status uses the completed NSE close.")
    result = morning_watchlist(market, as_of, quotes=quotes)
    total = len(market.prices) + len(market.missing)
    if result.session is not None:
        st.subheader(f"Signal close · {signal_close_label(result.session)}")
    st.caption(
        f"History downloaded for {len(market.prices)}/{total} stocks · {result.checked} checked on the signal session · "
        f"Data fetched {as_of:%d %b %Y, %H:%M:%S} IST"
    )
    if result.checked < total:
        st.warning(f"{total - result.checked} stocks lacked a usable signal bar or enough reference history.")
    st.caption("The ranking uses completed NSE cash archive data. Status compares the latest available price "
               "with the signal level. Range status compares that price with the entry range and exits. "
               "It reflects the current snapshot. A stock can move through a level between updates.")
    with st.expander("How the buy, sell, and exit levels are calculated"):
        st.markdown("""
These paper-trade references use **ATR 14**, a measure of recent daily price movement from the completed signal session.

- **Bullish.** The buy range starts at the breakout and extends half an ATR above it. The invalidation level is one ATR below the breakout.
- **Bearish.** The sell range runs from half an ATR below the breakdown up to the breakdown level. Use it to review an existing long position. The invalidation level is one ATR above the breakdown, and the downside target tracks the bearish move.
- **Exit target.** Use the far edge of the range as the reference entry. The distance from that edge to invalidation is **1R**. The target is **2R** in the direction of the setup. The live price can move outside the range while the setup still holds.

For a **₹100** breakout level and **₹4 ATR**, the buy range is **₹100–₹102**, the invalidation level is **₹96**, and the target is **₹114**. For a **₹100** breakdown with the same ATR, the sell range is **₹98–₹100**, the invalidation level is **₹104**, and the downside target is **₹86**.
""")
    st.caption("Click a stock in either watchlist to open its chart below that list.")
    chart_key = "morning_watchlist_chart_stock"
    selected = st.session_state.get(chart_key)
    for side, level, range_label, target_label, ranked in (
        ("Bullish", "Breakout level (₹)", "Possible buy range", "Upside exit target (₹)", result.bullish),
        ("Bearish", "Breakdown level (₹)", "Possible sell range", "Downside exit target (₹)", result.bearish),
    ):
        st.subheader(f"{side} watchlist")
        if ranked.empty:
            st.info("No qualifying setups for this side on the displayed session.")
            continue

        symbols = ranked["Symbol"].tolist()
        # Reset the other table's cell selection when the chart switches sides.
        inactive = selected is not None and selected not in symbols
        table_key = f"morning_watchlist_{side}_{result.session:%Y%m%d}_{hash(tuple(symbols))}_{inactive}"
        strategy_dataframe(
            ranked.assign(**{SIGNAL_CLOSE_TIME: signal_close_label(result.session)}),
            width="stretch", hide_index=True, key=table_key, selection_mode="single-cell",
            on_select=lambda table_key=table_key, symbols=symbols: select_result(table_key, chart_key, symbols),
            column_order=[
                "Rank", "Symbol", "Latest price", "Range status", "Reference range", "Exit invalidation",
                "Exit target", "20-session level", "Status", "Signal close", SIGNAL_CLOSE_TIME,
                "Relative volume", "Beyond level (%)",
                "Price session",
            ],
            column_config={
                "Reference range": st.column_config.TextColumn(range_label),
                "Exit invalidation": st.column_config.NumberColumn("Invalidation (₹)", format="%.2f"),
                "Exit target": st.column_config.NumberColumn(target_label, format="%.2f"),
                "Price session": st.column_config.DateColumn(format="DD MMM YYYY"),
                "Relative volume": st.column_config.NumberColumn("Relative volume (×)", format="%.2f"),
                **{
                    column: st.column_config.NumberColumn(f"{column} (₹)", format="%.2f")
                    for column in ("Signal close", "Latest price")
                },
                "20-session level": st.column_config.NumberColumn(level, format="%.2f"),
                "Beyond level (%)": st.column_config.NumberColumn(format="%.2f"),
            },
        )
        if selected in symbols:
            selected_stock_chart(selected, watchlist_levels=result.levels.get(selected))
    enable_live_price_timer()


def stock_rsi_crossover_tab(lookup):
    st.caption("Check whether EMA 3 of RSI 9 crossed WMA 21 of RSI 9 on a completed daily bar.")
    lower, upper = stock_rsi_range()
    scope = st.radio("Backtest scope", ["Single stock", RECLAIM_UNIVERSE], horizontal=True, key="stock_rsi_scope")
    if scope == RECLAIM_UNIVERSE:
        stock_rsi_universe_view(lower, upper)
    elif lookup is None:
        st.info("Select a stock above to view its chart and single-stock backtest.")
    else:
        show_stock_strategy_tab(lookup, "RSI Crossover", rsi_range=(lower, upper))


def stock_rsi_crossover_view(symbol, history, lower, upper):
    readings = stock_rsi_crossovers(history["Close"], lower, upper)
    latest = readings.iloc[-1]
    direction, rsi_metric, ema_metric, wma_metric = st.columns(4)
    with direction:
        st.caption("Latest bar crossover")
        strategy_badge(latest["Crossover"])
    for column, name in ((rsi_metric, "RSI 9"), (ema_metric, "EMA 3"), (wma_metric, "WMA 21")):
        value = latest[name]
        column.metric(name, f"{value:.2f}" if pd.notna(value) else "—")

    if latest["Crossover"] == "Bullish" and latest["RSI in range"]:
        st.success(f"Bullish momentum watch · RSI 9 is within {lower}–{upper}.")
    elif pd.notna(latest["RSI 9"]):
        location = "within" if latest["RSI in range"] else "outside"
        st.caption(f"Latest RSI 9 is {location} the {lower}–{upper} range.")

    stock_rsi_backtest_view(symbol, history, lower, upper)

    matches = readings[readings["RSI in range"] & readings["Crossover"].isin(["Bullish", "Bearish"])]
    price_height, rsi_height = chart_panel_heights()
    chart = stock_chart(history, "Daily", price_height=price_height, rsi_height=rsi_height)
    for side, color in (("Bullish", UP_COLOR), ("Bearish", DOWN_COLOR)):
        events = matches[matches["Crossover"] == side]
        if not events.empty:
            chart.add_trace(go.Scatter(
                x=events.index, y=events["RSI 9"], name=f"{side} EMA/WMA crossover", mode="markers",
                marker=dict(color=color, size=11, symbol="diamond", line=dict(color="white", width=1)),
                hovertemplate="RSI %{y:.2f}",
            ), row=3, col=1)
    st.plotly_chart(chart, width="stretch", config=PRICE_CHART_CONFIG, key=f"rsi_crossover_{symbol}")

    st.subheader("Recent crossovers in range")
    if matches.empty:
        st.caption(f"No completed daily crossovers in the {lower}–{upper} range.")
        return
    strategy_dataframe(
        matches.drop(columns="RSI in range").assign(
            **{SIGNAL_CLOSE_TIME: matches.index.map(signal_close_label)},
        ).iloc[::-1].head(20),
        width="stretch", hide_index=True,
        column_config={
            **{name: st.column_config.NumberColumn(name, format="%.2f") for name in ("RSI 9", "EMA 3", "WMA 21")},
        },
    )


def crossover_backtest_form(form_key, button_label, previous):
    cost, stop_atr, target_r = previous or (10, STOP_ATR_MULTIPLE, TARGET_R_MULTIPLE)
    with st.form(form_key):
        stop_col, target_col, cost_col, action = st.columns([1, 1, 1, 1.5], vertical_alignment="bottom")
        with stop_col:
            stop_atr = st.number_input(
                "Stop loss (× ATR)", min_value=0.01, value=float(stop_atr), step=0.25, format="%.2f",
                help="The stop distance is this multiple of the signal-day ATR 14.",
            )
        with target_col:
            target_r = st.number_input(
                "Target (R)", min_value=0.01, value=float(target_r), step=0.25, format="%.2f",
                help="One R is the distance from entry to the initial stop.",
            )
        with cost_col:
            cost = st.number_input(
                "Cost per side (bps)", min_value=0, max_value=9999, value=cost,
                help="10 basis points equals 0.10% at entry and again at exit.",
            )
        with action:
            submitted = st.form_submit_button(button_label, type="primary", width="stretch")
    return submitted, (cost, stop_atr, target_r)


def crossover_exit_comparison_view(selected, baseline, return_column):
    keys = ["Max sessions", "Weekly filter"]
    fields = [*keys, "Trades", "Win rate", return_column]
    comparison = selected[fields].merge(
        baseline[fields], on=keys, suffixes=(" · selected", " · default"), validate="one_to_one",
    )
    st.subheader(f"Compare with default {STOP_ATR_MULTIPLE:g} × ATR / {TARGET_R_MULTIPLE:g}R")
    columns = {}
    for suffix in ("selected", "default"):
        label = suffix.capitalize()
        columns[f"Trades · {suffix}"] = st.column_config.NumberColumn(f"{label} trades")
        columns[f"Win rate · {suffix}"] = st.column_config.NumberColumn(f"{label} win rate (%)", format="%.1f")
        columns[f"{return_column} · {suffix}"] = st.column_config.NumberColumn(f"{label} net return (%)", format="%+.3f")
    strategy_dataframe(comparison, width="stretch", hide_index=True, placeholder="—", column_config=columns)


def stock_rsi_backtest_view(symbol, history, lower, upper):
    with st.expander("Backtest bullish crossover"):
        st.caption("Compare 5-, 10-, and 20-session holding limits with and without weekly confirmation.")
        if "Open" not in history or history["Open"].isna().any():
            st.warning("This backtest requires an opening price for each completed session.")
            return

        requested = st.session_state.get("stock_rsi_backtest_settings")
        submitted, settings = crossover_backtest_form(
            "stock_rsi_backtest_form", "Run backtest", requested[1] if requested else None,
        )
        if submitted:
            requested = symbol, settings
            st.session_state["stock_rsi_backtest_settings"] = requested
        if requested is None or requested[0] != symbol:
            return

        cost, stop_atr, target_r = requested[1]
        summary, trades = rsi_crossover_backtest(
            history, cost, lower=lower, upper=upper, stop_atr=stop_atr, target_r=target_r,
        )
        st.caption(f"RSI 9 range {lower}–{upper} · {stop_atr:g} × ATR stop · {target_r:g}R target · "
                   f"{cost} bps per side · {history.index[0]:%d %b %Y} to {history.index[-1]:%d %b %Y}")
        st.write("**No weekly filter** tests each eligible bullish crossover. "
                 "**Weekly confirmation required** also requires RSI 9 above 50 and EMA 3 above WMA 21 "
                 "on the most recent completed weekly bar available on the signal date.")
        if (stop_atr, target_r) != (STOP_ATR_MULTIPLE, TARGET_R_MULTIPLE):
            baseline, _ = rsi_crossover_backtest(history, cost, lower=lower, upper=upper)
            crossover_exit_comparison_view(summary, baseline, "Compounded net return")
        single_stock_replay_view(summary, trades, "stock_rsi", stop_atr=stop_atr, target_r=target_r)


def stock_rsi_universe_view(lower, upper):
    mode = st.radio("Backtest mode", ["Single setting", "Stop and target sweep"], horizontal=True)
    if mode == "Stop and target sweep":
        stock_rsi_sweep_view(lower, upper)
    else:
        stock_rsi_universe_comparison_view(lower, upper)


def stock_rsi_universe_comparison_view(lower, upper):
    st.subheader("Backtest bullish crossover")
    st.caption("Compare 5-, 10-, and 20-session holding limits with and without weekly confirmation.")
    requested = st.session_state.get("stock_rsi_universe_settings")
    submitted, settings = crossover_backtest_form("stock_rsi_universe_form", "Run Nifty 500 backtest", requested)
    if submitted:
        requested = settings
        st.session_state["stock_rsi_universe_settings"] = requested
    if requested is None:
        return

    cost, stop_atr, target_r = requested
    baseline = None
    try:
        with st.spinner("Loading Nifty 500 history and replaying the comparisons…"):
            market, as_of = reclaim_universe_history()
            result = rsi_crossover_universe_results(as_of, cost, lower, upper, stop_atr, target_r, market)
            if (stop_atr, target_r) != (STOP_ATR_MULTIPLE, TARGET_R_MULTIPLE) and not result.comparison.empty:
                baseline = rsi_crossover_universe_results(
                    as_of, cost, lower, upper, STOP_ATR_MULTIPLE, TARGET_R_MULTIPLE, market,
                )
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.error(f"Could not run the universe backtest. {exc}")
        return

    st.caption(f"RSI 9 range {lower}–{upper} · {stop_atr:g} × ATR stop · {target_r:g}R target · Next-open entries")
    universe_comparison_view(result, cost, precision=3)
    if baseline is not None:
        crossover_exit_comparison_view(result.comparison, baseline.comparison, "Equal-weight net return")


def sweep_multipliers(text, label):
    try:
        values = tuple(dict.fromkeys(float(part) for part in text.split(",") if part.strip()))
    except ValueError as exc:
        raise ValueError(f"Enter comma-separated numbers for {label}.") from exc
    if not values or not all(isfinite(value) and value > 0 for value in values):
        raise ValueError(f"Enter at least one positive, finite value for {label}.")
    return values


def stock_rsi_sweep_view(lower, upper):
    st.subheader("Stop and target sweep")
    st.caption("Test every stop with every target in the selected RSI range. Choose one holding limit and weekly filter, or compare all six combinations.")
    requested = st.session_state.get("stock_rsi_sweep_request")
    initial = requested or (DEFAULT_SWEEP_STOPS, DEFAULT_SWEEP_TARGETS, 20, WEEKLY_MODES[0], 10)
    with st.form("stock_rsi_sweep_form"):
        stop_col, target_col = st.columns(2)
        with stop_col:
            stop_input = st.text_input("Stop loss values (× ATR)", value=initial[0], help="Comma-separated ATR multiples.")
        with target_col:
            target_input = st.text_input("Target values (R)", value=initial[1], help="Comma-separated multiples of initial risk.")
        period_col, weekly_col, cost_col = st.columns(3)
        with period_col:
            period = st.selectbox(
                "Holding limit", HOLDING_PERIODS, index=HOLDING_PERIODS.index(initial[2]),
                format_func=lambda days: f"{days} sessions",
            )
        with weekly_col:
            mode = st.selectbox("Weekly filter", WEEKLY_MODES, index=WEEKLY_MODES.index(initial[3]))
        with cost_col:
            cost = st.number_input("Cost per side (bps)", min_value=0, max_value=9999, value=initial[4])
        run_single = st.form_submit_button("Run stop and target sweep", type="primary")
        run_all = st.form_submit_button("Run all 6 sweeps")
    if run_single or run_all:
        requested = stop_input, target_input, period, mode, cost
        st.session_state["stock_rsi_sweep_request"] = requested
        st.session_state["stock_rsi_sweep_all"] = run_all
    if requested is None:
        return

    stop_input, target_input, period, mode, cost = requested
    compare_all = st.session_state.get("stock_rsi_sweep_all", False)
    selection = None if compare_all else (period, mode)
    try:
        stops = sweep_multipliers(stop_input, "stop loss")
        targets = sweep_multipliers(target_input, "target")
        with st.spinner("Loading Nifty 500 history and testing stop and target combinations…"):
            market, as_of = reclaim_universe_history()
            result = rsi_crossover_sweep_results(as_of, cost, stops, targets, lower, upper, selection, market)
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.error(f"Could not run the sweep. {exc}")
        return

    count = len(stops) * len(targets)
    if compare_all:
        st.subheader("Highest qualifying win rate by holding limit and weekly filter")
        st.caption(f"RSI 9 range {lower}–{upper} · {count} stop and target pairs per combination")
    else:
        st.subheader("Profitable settings ranked by win rate")
        st.caption(f"RSI 9 range {lower}–{upper} · {period}-session limit · {mode}")
    universe_coverage_view(result, cost)
    if not result.eligible:
        st.warning("No constituents had enough usable history for the sweep.")
        return
    st.caption(f"Completed sessions from {result.first_session:%d %b %Y} to {result.last_session:%d %b %Y}.")
    st.caption("Settings must have both positive equal-weighted net return and positive average net return per trade after costs.")
    if result.comparison.empty:
        st.info(f"None of the {count} tested settings met both profitability criteria.")
        return

    if compare_all:
        st.caption("Groups with zero qualifying settings have blank winner values.")
    else:
        st.write(f"**{len(result.comparison)} of {count} settings** met both profitability criteria. "
                 "Win rate pools closed trades, and stocks with zero closed trades contribute 0% to equal-weighted return.")
    strategy_dataframe(
        result.comparison, width="stretch", hide_index=True,
        column_config={
            "Win rate": st.column_config.NumberColumn("Win rate (%)", format="%.2f"),
            "Equal-weight net return": st.column_config.NumberColumn("Equal-weight net (%)", format="%+.4f"),
            "Avg net return": st.column_config.NumberColumn("Avg net per trade (%)", format="%+.4f"),
        },
    )


def stock_backtest_view(symbol, history, analysis):
    trades = analysis.closed_trades
    st.caption(f"Price history from {history.index[0]:%d %b %Y} to {history.index[-1]:%d %b %Y}.")
    st.caption("The replay uses completed daily closes for entries, stops, targets, and signal exits. "
               "Results are gross before fees, taxes, and slippage.")

    closed, win, profit, compound = st.columns(4)
    closed.metric("Closed trades", len(trades))
    win_rate = f"{(trades['P/L'] > 0).mean():.1%}" if not trades.empty else "—"
    win.metric("Win rate", win_rate, help="Profitable trades divided by all closed trades.")
    with profit:
        signed_summary("Gross P/L per share", trades["P/L"].sum(),
                       help="Sum of gross profits and losses with one share per trade.")
    with compound:
        signed_summary("Gross compounded return", ((1 + trades["Return"]).prod() - 1) * 100, prefix="", suffix="%",
                       help="Assumes proceeds are fully reinvested in each subsequent trade.")

    if analysis.plan is not None:
        last_close = history["Close"].iloc[-1]
        st.caption(f"Open trade since {analysis.plan.session:%d %b %Y} · "
                   f"Unrealized P/L {last_close - analysis.plan.entry:+,.2f} ₹ per share. "
                   "The summary above covers closed trades.")
    if trades.empty:
        st.info("No trades closed in the available backtest history.")
        return

    counts = trades["Exit type"].value_counts()
    st.caption(f"{counts.get(STOP_EXIT, 0)} stop losses · {counts.get(TARGET_EXIT, 0)} targets · "
               f"{counts.get(SIGNAL_EXIT, 0)} signal exits")

    realized = go.Figure(go.Scatter(
        x=[trades["Entry date"].iloc[0], *trades["Exit date"].tolist()],
        y=[0, *trades["P/L"].cumsum().tolist()], mode="lines+markers",
        line=dict(shape="hv", color=UP_COLOR),
        hovertemplate="%{x|%d %b %Y}<br>P/L ₹%{y:+.2f}<extra></extra>",
    ))
    realized.add_hline(y=0, line_dash="dot", line_color="#8395ae")
    realized.update_layout(
        title="Cumulative realized P/L", yaxis_title="₹ per share",
        height=280, margin=dict(t=55, b=25, l=15, r=15),
    )
    st.plotly_chart(realized, width="stretch", key=f"backtest_pnl_{symbol}")

    st.subheader("Past trades")
    exit_filter = st.selectbox(
        "Exit type", ["All exits", STOP_EXIT, TARGET_EXIT, SIGNAL_EXIT], key=f"backtest_exit_{symbol}",
    )
    display = trades if exit_filter == "All exits" else trades[trades["Exit type"] == exit_filter]
    if display.empty:
        st.caption("No closed trades matched this exit type.")
        return
    display = display.iloc[::-1].copy()
    display["Return"] *= 100
    column_config = {
        column: st.column_config.NumberColumn(f"{column} (₹)", format="%.2f")
        for column in ("Entry", "Exit", "Stop", "Target", "P/L")
    }
    column_config.update({
        "Entry date": st.column_config.DateColumn("Entry date", format="DD MMM YYYY"),
        "Exit date": st.column_config.DateColumn("Exit date", format="DD MMM YYYY"),
        "Return": st.column_config.NumberColumn("Return (%)", format="%+.2f"),
    })
    strategy_dataframe(display, width="stretch", hide_index=True, column_config=column_config)


def reclaim_backtest_view(strategy):
    st.title(f"{strategy} Backtest")
    st.caption("Compare 5, 10, and 20-session holding limits on up to three years of daily data.")
    scope = st.radio(
        "Backtest scope", ["Single stock", RECLAIM_UNIVERSE], horizontal=True, key=f"{strategy}_scope",
    )
    if scope == RECLAIM_UNIVERSE:
        reclaim_universe_view(strategy)
    else:
        reclaim_stock_backtest_view(strategy)


def reclaim_stock_backtest_view(strategy):
    request_key = f"{strategy}_stock_request"
    requested = st.session_state.get(request_key)
    default_symbol, default_cost = requested if requested else ("LTF", 10)
    symbol_key = f"{strategy}_symbol"
    if symbol_key not in st.session_state:
        st.session_state[symbol_key] = default_symbol
    with st.form(f"{strategy}_stock_form"):
        symbol_col, cost_col, action = st.columns([2, 2, 1], vertical_alignment="bottom")
        with symbol_col:
            entered_symbol = stock_picker(
                "NSE symbol or company", symbol_key, help_text="Select a stock, then click Run backtest.",
            )
        with cost_col:
            entered_cost = st.number_input(
                "Cost per side (bps)", min_value=0, max_value=9999, value=default_cost,
                help="10 basis points equals 0.10% of the trade value at entry and again at exit.",
            )
        with action:
            submitted = st.form_submit_button("Run backtest", type="primary", width="stretch")
    if submitted:
        if entered_symbol is None:
            st.error("Select a stock to run the backtest.")
            return
        requested = entered_symbol, entered_cost
        st.session_state[request_key] = requested
    if requested is None:
        return

    try:
        symbol = parse_nse_symbol(requested[0])
        with st.spinner(f"Loading {symbol.removesuffix('.NS')} history…"):
            market, updated = stock_snapshot(symbol)
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.error(str(exc))
        return
    history = market.prices.get(symbol)
    required = ("Open", "High", "Low", "Close", "Volume")
    if history is None or not set(required).issubset(history.columns):
        st.warning("The backtest needs daily open, high, low, close, and volume data.")
        return
    history = completed_daily_history(history, updated, required_columns=required)
    if len(history) < MIN_SESSIONS:
        st.warning(f"{len(history)} completed sessions available. The scanner's minimum is {MIN_SESSIONS}.")
        return

    summary, trades = reclaim_backtest(history, cost_bps=requested[1], strategy=strategy)
    source = "NSE" if symbol in market.nse_fallbacks else "Yahoo Finance"
    st.subheader(symbol.removesuffix(".NS"))
    st.caption(f"{history.index[0]:%d %b %Y} to {history.index[-1]:%d %b %Y} · {source} · "
               f"{requested[1]} bps per side")
    st.write("**No weekly filter** takes any eligible daily reclaim. **Weekly confirmation required** "
             "takes only signals confirmed by the most recent completed weekly bar on the signal date.")
    single_stock_replay_view(summary, trades, strategy)


def single_stock_replay_view(
    summary, trades, key_prefix, *, stop_atr=STOP_ATR_MULTIPLE, target_r=TARGET_R_MULTIPLE,
):
    strategy_dataframe(
        summary, width="stretch", hide_index=True, placeholder="—",
        column_config={
            "Win rate": st.column_config.NumberColumn("Win rate (%)", format="%.1f"),
            "Avg net return": st.column_config.NumberColumn("Avg net return (%)", format="%+.2f"),
            "Compounded net return": st.column_config.NumberColumn("Compounded net return (%)", format="%+.2f"),
        },
    )

    with st.expander("Entry and exit rules"):
        st.markdown(
            "- Enter at the next trading session's open, with one open trade per comparison.\n"
            f"- The stop starts {stop_atr:g} × signal-day ATR 14 below entry. "
            f"The target is {target_r:g} × that risk above entry. "
            "Stops and targets use daily highs and lows. Opening gaps use the open price. "
            "If both levels are touched within the same session, the replay counts the stop first.\n"
            "- RSI below both averages at the close triggers an exit at the next open. "
            "Otherwise the trade exits by the close of its 5th, 10th, or 20th session.\n"
            "- Returns include the entered cost on both sides. Summary metrics use closed trades. "
            "Compounded return assumes reinvesting the full proceeds after each exit."
        )

    st.subheader("Trade log")
    if trades.empty:
        st.info("No trades closed in the available history.")
        return
    period_col, mode_col = st.columns(2)
    with period_col:
        period = st.selectbox(
            "Holding limit", HOLDING_PERIODS, format_func=lambda days: f"{days} sessions", key=f"{key_prefix}_period",
        )
    with mode_col:
        mode = st.selectbox("Weekly filter", WEEKLY_MODES, key=f"{key_prefix}_weekly_filter")
    selected = trades[(trades["Max sessions"] == period) & (trades["Weekly filter"] == mode)]
    if selected.empty:
        st.info("This comparison has no closed trades.")
        return
    numeric = {
        column: st.column_config.NumberColumn(f"{column} (₹)", format="%.2f")
        for column in ("Entry", "Exit", "Stop", "Target", "Net P/L")
    }
    dates = {
        column: st.column_config.DateColumn(column, format="DD MMM YYYY")
        for column in ("Signal date", "Entry date", "Exit date")
    }
    strategy_dataframe(
        selected.drop(columns=["Weekly filter", "Max sessions"]).iloc[::-1],
        width="stretch", hide_index=True,
        column_config={
            **numeric, **dates,
            "Net return": st.column_config.NumberColumn("Net return (%)", format="%+.2f"),
        },
    )


def reclaim_universe_view(strategy):
    cost_key = f"{strategy}_universe_cost"
    requested_cost = st.session_state.get(cost_key)
    with st.form(f"{strategy}_universe_form"):
        cost_col, action = st.columns([2, 1], vertical_alignment="bottom")
        with cost_col:
            entered_cost = st.number_input(
                "Cost per side (bps)", min_value=0, max_value=9999,
                value=10 if requested_cost is None else requested_cost,
                help="10 basis points equals 0.10% of the trade value at entry and again at exit.",
            )
        with action:
            submitted = st.form_submit_button("Run Nifty 500 backtest", type="primary", width="stretch")
    if submitted:
        requested_cost = entered_cost
        st.session_state[cost_key] = requested_cost
    if requested_cost is None:
        return

    try:
        with st.spinner("Loading Nifty 500 history and replaying all six comparisons…"):
            market, as_of = reclaim_universe_history()
            result = reclaim_universe_results(as_of, requested_cost, strategy, market)
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.error(f"Could not run the universe backtest. {exc}")
        return

    universe_comparison_view(result, requested_cost, precision=3 if strategy == OVERSOLD_RECLAIM else 2)


def universe_coverage_view(result, cost_bps=None):
    caption = f"History downloaded for {result.downloaded}/{result.total} stocks · {result.eligible} eligible"
    if cost_bps is not None:
        caption += f" · {cost_bps} bps per side"
    st.caption(caption)
    if result.short_histories or result.unavailable:
        with st.expander(f"Coverage details · {len(result.short_histories) + len(result.unavailable)} excluded"):
            if result.short_histories:
                details = ", ".join(
                    f"{symbol.removesuffix('.NS')} ({sessions})"
                    for symbol, sessions in sorted(result.short_histories.items())
                )
                st.write(f"Insufficient completed sessions · {details}")
            for symbol, reason in sorted(result.unavailable.items()):
                st.write(f"{symbol.removesuffix('.NS')} · {reason}")


def universe_comparison_view(result, cost_bps, *, precision):
    st.subheader("Nifty 500 comparison")
    universe_coverage_view(result, cost_bps)
    if result.comparison.empty:
        st.warning("No constituents had enough usable history for the backtest.")
        return
    st.caption(f"Completed sessions from {result.first_session:%d %b %Y} to {result.last_session:%d %b %Y}.")
    st.write("Ranked by the average compounded net return across eligible stocks, with equal starting "
             "weights. Stocks with zero closed trades contribute 0%. Win rate and average trade return "
             "pool closed trades across stocks. The universe uses current Nifty 500 membership.")

    for column, mode in zip(st.columns(2), WEEKLY_MODES):
        ranked = result.comparison[
            (result.comparison["Weekly filter"] == mode) & (result.comparison["Trades"] > 0)
        ]
        if ranked.empty:
            column.metric(mode, "—", help="No closed trades under this filter.")
        else:
            best_return = ranked["Equal-weight net return"].max()
            best_periods = ranked.loc[ranked["Equal-weight net return"] == best_return, "Max sessions"]
            periods = " / ".join(str(days) for days in best_periods)
            with column:
                signed_summary(
                    f"{mode} · {periods} sessions", best_return, prefix="", suffix="%", precision=precision,
                    help="Highest equal-weight net return among the three holding limits.",
                )

    strategy_dataframe(
        result.comparison, width="stretch", hide_index=True, placeholder="—",
        column_config={
            "Equal-weight net return": st.column_config.NumberColumn("Equal-weight net (%)", format=f"%+.{precision}f"),
            "Win rate": st.column_config.NumberColumn("Win rate (%)", format="%.1f"),
            "Avg net return": st.column_config.NumberColumn("Avg net per trade (%)", format="%+.2f"),
        },
    )


def main():
    st.set_page_config(
        page_title=APP_NAME, layout="wide", initial_sidebar_state="collapsed", run_every=None,
    )
    handle_zerodha_callback(PORTFOLIO)
    market_home_styles()
    strategy = st.session_state.get("active_strategy", HOME)
    market_header(strategy)
    if not st.session_state.get("market_sidebar_hidden", False):
        market_sidebar(strategy)
    if strategy == HOME:
        home_view()
        return
    if strategy == SECTOR_PERFORMANCE:
        with st.container(key="market_desk_home"):
            with st.container(key="home_sector_panel"):
                sector_performance_view()
        return
    if strategy == LISTING_CALENDAR:
        st.title(LISTING_CALENDAR)
        listing_calendar_view()
        enable_live_price_timer()
        return
    if strategy == PORTFOLIO:
        portfolio_view(long_term_stock_chart, broker_chart_view=zerodha_holding_chart)
        return
    if strategy == LONG_TERM_HOLDINGS:
        portfolio_view(long_term_stock_chart, holdings_only=True)
        return
    if strategy == MORNING_WATCHLIST:
        morning_watchlist_view()
        return
    if strategy == STOCK_STRATEGY:
        stock_strategy_view()
        return
    if strategy == SWING_ALERTS:
        enable_live_price_timer()
        names = stock_directory()
        swing_alerts_view(names, saved_zerodha_watchlist(names))
        return
    if strategy == INTRADAY_BREAKOUT:
        enable_live_price_timer()
        intraday_breakout_view(stock_picker, latest_signal_quotes, price_refresh_minutes())
        return

    if strategy == RSI_SWEEP:
        rsi_sweep_page()
        return
    if strategy == WEEKLY_SWING:
        weekly_swing_view()
        return
    if strategy == CHART_PATTERNS:
        st.title(CHART_PATTERNS)
        tab_key = "chart_pattern_tab"
        weekly_paper_test_guide(tab_key)
        scan_tab, sweep_tab, paper_tab = st.tabs(
            ["Scanner", "Weekly Stop and Target Sweep", WEEKLY_PAPER_TEST],
            key=tab_key, on_change="rerun",
        )
        if scan_tab.open:
            with scan_tab:
                enable_live_price_timer()
                chart_pattern_view(market_snapshot, stock_picker, latest_signal_quotes, price_refresh_minutes())
        if sweep_tab.open:
            with sweep_tab:
                weekly_pattern_sweep_view(reclaim_universe_history, sweep_multipliers)
        if paper_tab.open:
            with paper_tab:
                weekly_pattern_watchlist_view(reclaim_universe_history, stock_snapshot)
        if paper_tab.open:
            enable_live_price_timer()
        return
    if strategy == PAPER_TEST:
        paper_test_scanner_view()
        return
    if strategy == STRATEGY_GUIDE:
        strategy_guide_view()
        return

    if strategy in RECLAIM_STRATEGIES:
        scan_tab, backtest_tab = st.tabs(["Scanner", "Backtest"], key=f"{strategy}_view", on_change="rerun")
        if scan_tab.open:
            with scan_tab:
                market_scan_view(strategy)
        if backtest_tab.open:
            with backtest_tab:
                reclaim_backtest_view(strategy)
        return

    market_scan_view(strategy)


def market_scan_view(strategy):
    heading, actions = st.columns([4, 1], vertical_alignment="center")
    with heading:
        st.title(APP_NAME)
        st.caption(APP_SUBTITLE)
    with actions:
        if st.button("Refresh prices", width="stretch"):
            market_snapshot.clear()
            sector_quote_snapshot.clear()

    st.caption(f"{SCAN_UNIVERSE} · Minimum ₹{MIN_PRICE} close · {MIN_VOLUME:,} daily volume · {MIN_SESSIONS} sessions")
    try:
        with st.spinner("Loading market prices…"):
            market, updated_at = market_snapshot(SCAN_UNIVERSE)
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.error(f"Could not load market prices. Try refreshing. {exc}")
        enable_live_price_timer()
        return

    total = len(market.prices) + len(market.missing)
    st.caption(f"Price history: {len(market.prices)}/{total} symbols · Updated {updated_at:%d %b %Y, %H:%M:%S} IST")
    if market.missing:
        with st.expander(f"Missing price history · {len(market.missing)}"):
            st.write(", ".join(market.missing))
    strategy_view(strategy, market, updated_at)
    enable_live_price_timer()


if __name__ == "__main__":
    main()
