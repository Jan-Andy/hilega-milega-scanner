import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from plotly.subplots import make_subplots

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
    get_symbol_directory,
    get_symbols,
    reclaim_signals,
    scan_strategy,
    wilder_rsi,
)

from reclaim_backtest import HOLDING_PERIODS, WEEKLY_MODES, reclaim_backtest, reclaim_universe_backtest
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
    parse_nse_symbol,
)

HOME = "Home"
STOCK_STRATEGY = "Stock Strategy"
STOCK_HISTORY_YEARS = 3
PRICE_REFRESH_SECONDS = 300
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
CANDLE_COLUMNS = ["Open", "High", "Low", "Close"]


@st.cache_data(ttl=PRICE_REFRESH_SECONDS, max_entries=2, show_spinner=False)
def market_snapshot(universe):
    symbols = get_symbols(universe)
    market = download_history(symbols)
    return market, pd.Timestamp.now(tz="Asia/Kolkata")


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


def enable_live_price_timer():
    if st.session_state.get("auto_refresh_prices"):
        st.set_page_config(run_every=PRICE_REFRESH_SECONDS)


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
    *, price_height=DEFAULT_PRICE_HEIGHT, rsi_height=DEFAULT_RSI_HEIGHT,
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
    if show_price_smas:
        fast, slow = compute_price_smas(history["Close"])
        for sessions, values, color in (
            (SMA_FAST_SESSIONS, fast, "#3478c4"),
            (SMA_SLOW_SESSIONS, slow, "#b27516"),
        ):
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


def strategy_view(strategy, market, updated_at):
    cached = st.session_state.get("strategy_results")
    if cached is None or cached["updated_at"] != updated_at:
        cached = {"updated_at": updated_at, "tables": {}}
        st.session_state.strategy_results = cached
    if strategy not in cached["tables"]:
        prices = market.prices
        completed_through = None
        if strategy in RECLAIM_STRATEGIES:
            prices = {
                symbol: completed_daily_history(history, updated_at, required_columns=("Close", "Volume"))
                for symbol, history in prices.items()
            }
            completed_through = completed_daily_cutoff(updated_at) - pd.Timedelta(days=1)
        cached["tables"][strategy] = scan_strategy(prices, strategy, completed_through=completed_through)
    results = cached["tables"][strategy]

    stock_key = f"stock_{strategy}"
    st.subheader(strategy)
    st.caption(STRATEGY_DESCRIPTIONS[strategy])
    st.subheader(f"Matches · {len(results)}")
    if results.empty:
        st.info("No stocks matched this strategy in the latest scan. You can still look up a chart below.")
    else:
        st.caption("Click a symbol to open its chart.")
        table_key = f"results_{strategy}_{updated_at.value}"
        st.dataframe(
            results,
            width="stretch",
            height=min(360, 38 + 35 * len(results)),
            hide_index=True,
            on_select=lambda: select_result(table_key, stock_key, results["Symbol"].tolist()),
            selection_mode="single-cell",
            row_height=35,
            key=table_key,
            column_config={
                "Close_INR": st.column_config.NumberColumn("Close (₹)", format="localized"),
                "Daily_RSI": "Daily RSI 9",
                "Daily_EMA3": "Daily EMA 3",
                "Daily_WMA21": "Daily WMA 21",
                "Weekly_RSI": "Weekly RSI 9",
                "Session": st.column_config.DateColumn("Signal session", format="DD MMM YYYY"),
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
    if strategy in RECLAIM_STRATEGIES:
        history = completed_daily_history(history, updated_at, required_columns=("Close", "Volume"))
        if history.empty:
            st.info("No completed daily bars were available for this symbol.")
            return
    source = "NSE" if symbol in market.nse_fallbacks else "Yahoo Finance"
    st.markdown(f"### {stock} · ₹{history['Close'].iloc[-1]:,.2f}")
    st.caption(f"Latest session {history.index[-1]:%d %b %Y} · {source}")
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


def go_to(view, symbol=None):
    if symbol is not None:
        st.session_state["stock_lookup"] = symbol
        st.session_state["stock_input"] = symbol
    st.session_state["active_strategy"] = view


def home_view():
    st.title("Hilega Milega Scanner")
    with st.container(border=True):
        st.subheader("Analyze one stock")
        st.write("Check an NSE symbol for live setups, model stop and exit levels, and past trades.")
        st.button("Open Stock Strategy", type="primary", on_click=go_to, args=(STOCK_STRATEGY,))

    st.subheader("Scan the market")
    for i, strategy in enumerate(STRATEGY_DESCRIPTIONS):
        if i % 2 == 0:
            columns = st.columns(2)
        with columns[i % 2], st.container(border=True):
            st.markdown(f"#### {strategy}")
            st.caption(STRATEGY_DESCRIPTIONS[strategy])
            st.button(f"Open {strategy}", on_click=go_to, args=(strategy,))


def stock_strategy_view():
    st.title(STOCK_STRATEGY)
    st.caption("Daily signals for one NSE stock, based on completed sessions.")
    if "stock_input" not in st.session_state:
        st.session_state["stock_input"] = st.session_state.get("stock_lookup")
    lookup = stock_picker("NSE symbol or company", "stock_input")
    st.session_state["stock_lookup"] = lookup
    if lookup is None:
        return
    try:
        symbol = parse_nse_symbol(lookup)
        if st.button("Refresh prices", key="refresh_stock_prices"):
            stock_snapshot.clear(symbol)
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

    analysis = analyze_stock(history)
    source = "NSE" if symbol in market.nse_fallbacks else "Yahoo Finance"
    st.subheader(symbol.removesuffix(".NS"))
    st.caption(f"Signal session {history.index[-1]:%d %b %Y} · {source} · Data loaded {updated:%H:%M:%S} IST")
    signals_tab, backtest_tab = st.tabs(["Signals", "Backtest"], key="stock_view_tab", on_change="rerun")
    if signals_tab.open:
        with signals_tab:
            stock_signals_view(symbol, history, analysis)
        enable_live_price_timer()
    if backtest_tab.open:
        with backtest_tab:
            stock_backtest_view(symbol, history, analysis)


def stock_signals_view(symbol, history, analysis):
    status, price = st.columns(2)
    status.metric("Latest model signal", analysis.signal)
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
        st.dataframe(
            analysis.events.iloc[::-1].head(30), width="stretch", hide_index=True,
            column_config={
                "Session": st.column_config.DateColumn("Session", format="DD MMM YYYY"),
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


def stock_backtest_view(symbol, history, analysis):
    trades = analysis.closed_trades
    st.caption(f"Price history from {history.index[0]:%d %b %Y} to {history.index[-1]:%d %b %Y}.")
    st.caption("The replay uses completed daily closes for entries, stops, targets, and signal exits. "
               "Results are gross before fees, taxes, and slippage.")

    closed, win, profit, compound = st.columns(4)
    closed.metric("Closed trades", len(trades))
    win_rate = f"{(trades['P/L'] > 0).mean():.1%}" if not trades.empty else "—"
    win.metric("Win rate", win_rate, help="Profitable trades divided by all closed trades.")
    profit.metric("Gross P/L (₹ per share)", f"{trades['P/L'].sum():+,.2f}",
                  help="Sum of gross profits and losses with one share per trade.")
    compound.metric("Gross compounded return", f"{(1 + trades['Return']).prod() - 1:+.2%}",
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
    st.dataframe(display, width="stretch", hide_index=True, column_config=column_config)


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
    st.dataframe(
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
            "- The stop starts 2 × signal-day ATR 14 below entry. The target is twice that risk above entry. "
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
            "Holding limit", HOLDING_PERIODS, format_func=lambda days: f"{days} sessions", key=f"{strategy}_period",
        )
    with mode_col:
        mode = st.selectbox("Weekly filter", WEEKLY_MODES, key=f"{strategy}_weekly_filter")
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
    st.dataframe(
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

    st.subheader("Nifty 500 comparison")
    st.caption(f"History downloaded for {result.downloaded}/{result.total} stocks · "
               f"{result.eligible} eligible · {requested_cost} bps per side")
    if result.short_histories or result.unavailable:
        with st.expander(f"Coverage details · {len(result.short_histories) + len(result.unavailable)} excluded"):
            if result.short_histories:
                details = ", ".join(
                    f"{symbol.removesuffix('.NS')} ({sessions})"
                    for symbol, sessions in sorted(result.short_histories.items())
                )
                st.write(f"Fewer than {MIN_SESSIONS} sessions · {details}")
            for symbol, reason in sorted(result.unavailable.items()):
                st.write(f"{symbol.removesuffix('.NS')} · {reason}")
    if result.comparison.empty:
        st.warning("No constituents had enough usable history for the backtest.")
        return
    st.caption(f"Completed sessions from {result.first_session:%d %b %Y} to {result.last_session:%d %b %Y}.")
    st.write("Ranked by the average compounded net return across eligible stocks, with equal starting "
             "weights. Stocks with zero closed trades contribute 0%. Win rate and average trade return "
             "pool closed trades across stocks. The universe uses current Nifty 500 membership.")

    precision = 3 if strategy == OVERSOLD_RECLAIM else 2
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
            column.metric(mode, f"{periods} sessions · {best_return:+.{precision}f}%",
                          help="Highest equal-weight net return among the three holding limits.")

    st.dataframe(
        result.comparison, width="stretch", hide_index=True, placeholder="—",
        column_config={
            "Equal-weight net return": st.column_config.NumberColumn("Equal-weight net (%)", format=f"%+.{precision}f"),
            "Win rate": st.column_config.NumberColumn("Win rate (%)", format="%.1f"),
            "Avg net return": st.column_config.NumberColumn("Avg net per trade (%)", format="%+.2f"),
        },
    )


def main():
    st.set_page_config(
        page_title="Hilega Milega Scanner", layout="wide", initial_sidebar_state="collapsed", run_every=None,
    )
    # Keep Streamlit's keyboard-accessible sidebar controls and give them a menu icon.
    st.html("""
        <style>
        [data-testid="stSidebarCollapseButton"] {
            visibility: visible !important;
        }
        button[aria-controls="stSidebar"][aria-expanded] {
            min-width: 2.5rem;
            min-height: 2.5rem;
        }
        button[aria-controls="stSidebar"][aria-expanded] > * {
            display: none;
        }
        button[aria-controls="stSidebar"][aria-expanded]::before {
            content: "";
            display: block;
            width: 1.125rem;
            height: 2px;
            border-radius: 1px;
            background: currentColor;
            box-shadow: 0 -5px currentColor, 0 5px currentColor;
        }
        </style>
    """)
    with st.sidebar:
        st.subheader("Explore")
        strategy = st.radio(
            "Page or strategy", [HOME, STOCK_STRATEGY, *STRATEGY_DESCRIPTIONS],
            key="active_strategy", label_visibility="collapsed",
        )
        st.toggle(
            "Refresh prices every 5 minutes", key="auto_refresh_prices",
            help="Refreshes the active scanner or Stock Strategy Signals while this dashboard is open.",
        )

    if strategy == HOME:
        home_view()
        return
    if strategy == STOCK_STRATEGY:
        stock_strategy_view()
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
        st.title("Hilega Milega Scanner")
    with actions:
        if st.button("Refresh prices", width="stretch"):
            market_snapshot.clear()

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
