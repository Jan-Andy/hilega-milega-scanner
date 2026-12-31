"""Streamlit page and annotated charts for the pattern scanner."""
import sqlite3

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from plotly.subplots import make_subplots

from chart_pattern_paper import (
    MARK_PRICE, OPEN_PNL, PAPER_BUDGET, PAPER_COST_BPS, REALIZED_PNL, STOP_ATR, TARGETS, TRADE_STATUSES, WEEKLY_PAPER_TEST,
    weekly_pattern_watchlist,
)
from chart_pattern_sweep import (
    DEFAULT_STOPS, DEFAULT_TARGETS, MAX_SETTINGS, NET, OPEN_ESTIMATE, STOP, TARGET, TOTAL_ESTIMATE, sweep_weekly_patterns,
)
from chart_patterns import (
    ASCENDING_TRIANGLE, DESCENDING_TRIANGLE, DOUBLE_BOTTOM, DOUBLE_TOP, FAILED_BREAKDOWN, FAILED_BREAKOUT,
    FLAGS, PATTERNS, SCANNER_MIN_RELATIVE_VOLUME, SHOULDER_PATTERNS, PatternRules, scan_chart_patterns,
)
from market_overview_backtest import WeeklySwingSettings
from portfolio import PortfolioStore
from strategy_display import (
    QUOTE_PRICE, SIGNAL_CLOSE_TIME, signal_close_label, signed_summary, strategy_dataframe, with_signal_times,
)

CHART_PATTERNS = "Chart Pattern Scanner"
STOCK_KEY = "pattern_chart_stock"
SIGNAL_KEY = "pattern_chart_signal"
SCAN_KEY = "pattern_scan_with_close_times"
SCAN_SETTINGS_KEY = "pattern_scan_settings"
SCAN_ATTEMPT_KEY = "pattern_scan_attempt"
BUY_COLOR = "#047857"
SELL_COLOR = "#b91c1c"


def pattern_chart(bars, signal, interval, visible_bars, height, show_annotations):
    chart = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06, row_heights=[0.78, 0.22])
    chart.add_trace(go.Candlestick(
        x=bars.index, open=bars["Open"], high=bars["High"], low=bars["Low"], close=bars["Close"],
        name="Price", increasing_line_color=BUY_COLOR, decreasing_line_color=SELL_COLOR,
    ), row=1, col=1)
    chart.add_trace(go.Bar(
        x=bars.index, y=bars["Volume"], name="Volume",
        marker_color=[BUY_COLOR if up else SELL_COLOR for up in bars["Close"].ge(bars["Open"])],
    ), row=2, col=1)
    color = BUY_COLOR if signal.side == "Buy" else SELL_COLOR
    if show_annotations:
        start = signal.anchors[0].date
        line_label = {
            DOUBLE_BOTTOM: "Neckline", DOUBLE_TOP: "Neckline",
            ASCENDING_TRIANGLE: "Resistance", DESCENDING_TRIANGLE: "Support",
            FAILED_BREAKDOWN: "Reclaimed support", FAILED_BREAKOUT: "Rejected resistance",
            **dict.fromkeys(FLAGS, "Flag level"), **dict.fromkeys(SHOULDER_PATTERNS, "Neckline"),
        }.get(signal.pattern, "Range level")
        if signal.pattern in SHOULDER_PATTERNS:
            pivots = [point for point in signal.anchors if point.label.startswith("Neckline")]
            chart.add_trace(go.Scatter(
                x=[*(point.date for point in pivots), signal.date],
                y=[*(point.price for point in pivots), signal.level], mode="lines",
                line=dict(color="#4338ca", width=2, dash="dash"), name="Neckline",
                hovertemplate="Neckline · ₹%{y:,.2f}<extra></extra>",
            ), row=1, col=1)
        else:
            chart.add_shape(
                type="line", x0=start, x1=max(signal.date, bars.index[-1]), y0=signal.level, y1=signal.level,
                line=dict(color="#4338ca", width=2, dash="dash"), row=1, col=1,
            )
        chart.add_annotation(
            x=signal.date, y=signal.level, text=f"{line_label} ₹{signal.level:,.2f}",
            showarrow=False, xanchor="left", yanchor="top" if signal.side == "Buy" else "bottom",
            bgcolor="rgba(238,242,255,0.92)", font=dict(color="#312e81"),
            xshift=8, row=1, col=1,
        )
        groups = [(signal.anchors, "Pattern points", "lines+markers")]
        if signal.pattern == ASCENDING_TRIANGLE:
            lows = tuple(point for point in signal.anchors if not point.label.startswith("Resistance"))
            highs = tuple(point for point in signal.anchors if point.label.startswith("Resistance"))
            groups = [(lows, "Rising support", "lines+markers"), (highs, "Resistance touches", "markers")]
        elif signal.pattern == DESCENDING_TRIANGLE:
            highs = tuple(point for point in signal.anchors if not point.label.startswith("Support"))
            lows = tuple(point for point in signal.anchors if point.label.startswith("Support"))
            groups = [(highs, "Falling resistance", "lines+markers"), (lows, "Support touches", "markers")]
        elif signal.pattern in (FAILED_BREAKDOWN, FAILED_BREAKOUT):
            name = "Support and breakdown wick" if signal.pattern == FAILED_BREAKDOWN else "Resistance and breakout wick"
            groups = [(signal.anchors, name, "markers")]
        elif signal.pattern in FLAGS:
            pole = tuple(point for point in signal.anchors if point.label.startswith("Pole"))
            pause = tuple(point for point in signal.anchors if point.label.startswith("Flag"))
            groups = [(pole, "Flagpole", "lines+markers"), (pause, "Pullback extremes", "markers")]
        for points, name, mode in groups:
            chart.add_trace(go.Scatter(
                x=[point.date for point in points], y=[point.price for point in points],
                text=[point.label for point in points], mode=mode,
                line=dict(color="#4338ca", width=2), marker=dict(size=8, color="#4338ca"),
                name=name, hovertemplate="%{text}<br>₹%{y:,.2f}<extra></extra>",
            ), row=1, col=1)
        chart.add_trace(go.Scatter(
            x=[signal.date], y=[signal.close], mode="markers+text", text=[signal.side],
            textposition="top center" if signal.side == "Buy" else "bottom center",
            marker=dict(color=color, size=15, symbol="triangle-up" if signal.side == "Buy" else "triangle-down"),
            textfont=dict(color=color), name=f"{signal.side} signal",
            hovertemplate="%{text} · ₹%{y:,.2f}<extra></extra>",
        ), row=1, col=1)

    left = bars.index[max(0, len(bars) - visible_bars)] if visible_bars else bars.index[0]
    if show_annotations:
        left = min(left, signal.anchors[0].date)
    padding = pd.Timedelta(days=7 if interval == "Weekly" else 1)
    chart.update_xaxes(rangeslider_visible=False, range=[left - padding, bars.index[-1] + 3 * padding])
    chart.update_yaxes(title_text="Price (₹)", side="right", fixedrange=False, row=1, col=1)
    chart.update_yaxes(title_text="Volume", side="right", row=2, col=1)
    chart.update_layout(
        height=height, margin=dict(l=18, r=20, t=45, b=25), dragmode="zoom",
        hovermode="x unified", legend=dict(orientation="h", y=1.01, yanchor="bottom"),
        uirevision=f"{signal.symbol}-{interval}-{visible_bars}-{signal.date}-{signal.pattern}-{show_annotations}",
    )
    return chart


def _select_signal(table_key, signals):
    cells = st.session_state[table_key].selection.cells
    if cells:
        row, _column = cells[0]
        match = signals[row]
        st.session_state[STOCK_KEY] = match.symbol
        st.session_state[SIGNAL_KEY] = match


def _reset_signal():
    st.session_state.pop(SIGNAL_KEY, None)


def chart_pattern_view(market_snapshot, stock_picker, latest_signal_quotes, refresh_minutes):
    st.caption("Scan the Nifty 500 for confirmed chart patterns, then select a row to review the candles and signal.")
    with st.form("pattern_scan_form", border=True):
        first, second, third = st.columns(3)
        interval = first.radio("Candle timeframe", ["Daily", "Weekly"], horizontal=True,
                               help="Weekly signals use completed weeks and are dated by their Friday label.")
        recent = second.number_input("Recent completed bars", 1, 20, 5,
                                     help="Show signals from this many completed market candles.")
        volume_ratio = third.number_input(
            "Minimum relative volume (×)", 0.0, 10.0, SCANNER_MIN_RELATIVE_VOLUME, 0.1,
            help="2× requires at least twice the average volume over the prior range lookback. Use 0 to disable the filter.",
        )
        patterns = st.multiselect("Patterns", PATTERNS, default=PATTERNS)
        first, second, third = st.columns(3)
        pivot = first.number_input("Pivot confirmation bars", 1, 8, 3,
                                   help="A swing high or low must stand out from this many candles on each side.")
        tolerance = second.number_input("Price-level tolerance (%)", 0.5, 10.0, 3.0, 0.5,
                                        help="Maximum difference between double-pattern pivots, triangle levels, or shoulder prices.")
        range_bars = third.number_input("Range lookback (bars)", 5, 40, 20,
                                        help="Prior candles used for range levels, failed breaks, triangle and shoulder pivots, and average volume.")
        submitted = st.form_submit_button("Scan Nifty 500", type="primary")

    if submitted and not patterns:
        st.warning("Select at least one pattern.")
        return
    if submitted:
        st.session_state[SCAN_SETTINGS_KEY] = (
            interval, PatternRules(pivot, tolerance, range_bars, volume_ratio), tuple(patterns), recent,
        )
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    last_attempt = st.session_state.get(SCAN_ATTEMPT_KEY)
    refresh_due = (
        refresh_minutes and last_attempt is not None
        and now - last_attempt >= pd.Timedelta(minutes=refresh_minutes)
    )
    settings = st.session_state.get(SCAN_SETTINGS_KEY)
    if settings is not None and (submitted or refresh_due):
        interval, rules, patterns, recent = settings
        st.session_state[SCAN_ATTEMPT_KEY] = now
        try:
            with st.spinner("Checking completed candles across the Nifty 500…"):
                market, as_of = market_snapshot("NIFTY500")
                scan = scan_chart_patterns(
                    market, as_of, interval, rules, patterns, recent, exchange_fallback=True,
                )
        except (requests.RequestException, ValueError, KeyError) as error:
            st.error(f"The scan could not load the market history. {error}")
        else:
            scan_number = st.session_state.get("pattern_scan_number", 0) + 1
            st.session_state["pattern_scan_number"] = scan_number
            st.session_state[SCAN_KEY] = (scan, interval, as_of, scan_number)
            if submitted:
                st.session_state.pop(STOCK_KEY, None)
                _reset_signal()

    if SCAN_KEY not in st.session_state:
        return
    scan, interval, as_of, scan_number = st.session_state[SCAN_KEY]
    if not scan.dates:
        st.warning("No completed candles were available for this scan.")
        return
    start, end = scan.dates[0], scan.dates[-1]
    period = end.strftime("%d %b %Y") if start == end else f"{start:%d %b %Y} to {end:%d %b %Y}"
    st.caption(
        f"{interval} scan · {period} · {scan.scanned}/{scan.total} stocks checked in the window "
        f"· {scan.current}/{scan.total} with sufficient history on the latest bar "
        f"· Price snapshot {as_of:%d %b %Y %H:%M} IST"
    )
    if not scan.signals:
        st.info("No patterns matched these settings on the selected bars.")
        return

    side = st.radio("Signal", ["All", "Buy", "Sell"], horizontal=True, key="pattern_side")
    matches = [signal for signal in scan.signals if side in ("All", signal.side)]
    st.subheader("Pattern matches")
    if not matches:
        st.info(f"No {side.lower()} signals in this scan.")
        return
    rows = pd.DataFrame([
        {"Symbol": signal.symbol.removesuffix(".NS"), "Pattern": signal.pattern, "Signal": signal.side,
         "Close (₹)": signal.close, "Confirmation level (₹)": signal.level,
         "Relative volume (×)": signal.volume_ratio}
        for signal in matches
    ])
    quotes, checked = latest_signal_quotes()
    sessions = pd.Series([scan.close_sessions.get(signal.date, signal.date) for signal in matches], index=rows.index)
    rows = with_signal_times(rows, sessions, quotes, checked_at=checked)
    st.caption("Signal times use the regular NSE close. NSE quote times come from the exchange and can be delayed.")
    table_key = f"pattern_matches_{scan_number}_{side}"
    strategy_dataframe(
        rows, hide_index=True, width="stretch", key=table_key,
        selection_mode="single-cell", on_select=lambda: _select_signal(table_key, matches),
        column_config={column: st.column_config.NumberColumn(format="%.2f")
                       for column in ("Close (₹)", "Confirmation level (₹)", "Relative volume (×)", QUOTE_PRICE)},
    )
    st.subheader("Verify the chart")
    symbol = stock_picker(
        "Chart symbol", STOCK_KEY, available={signal.symbol for signal in scan.signals},
        help_text="Click a match above or search for a stock in the scan results.",
    )
    if not symbol:
        return
    chart_matches = [signal for signal in scan.signals if signal.symbol == symbol]
    if st.session_state.get(SIGNAL_KEY) not in chart_matches:
        _reset_signal()
    # A row click selects the exact signal even when the stock matched multiple patterns.
    signal = st.selectbox(
        "Pattern to verify", chart_matches,
        format_func=lambda match: f"{match.pattern} · {match.side} · {match.date:%d %b %Y}",
        key=SIGNAL_KEY,
    )
    left, center, right = st.columns(3)
    window = left.selectbox("Visible candles", [30, 60, 120, 0], index=1,
                            format_func=lambda count: str(count) if count else "All",
                            help="The view expands if needed to include the marked pattern.")
    height = center.slider("Chart height", 350, 950, 540, 10)
    annotations = right.toggle("Show pattern annotations", value=True)
    st.caption("Drag or use the toolbar to zoom and pan. Double-click to reset the view.")
    st.plotly_chart(
        pattern_chart(scan.histories[symbol], signal, interval, window, height, annotations),
        config={"scrollZoom": True, "displaylogo": False}, width="stretch", key="pattern_price_chart",
    )


def weekly_pattern_sweep_view(load_history, parse_multipliers):
    st.caption(
        "Replay selected patterns on completed weekly candles. Enter at the next market open and exit "
        "only at the stop or target. Each pattern runs independently across the current Nifty 500."
    )
    state_key = "weekly_pattern_sweep_result"
    previous = st.session_state.get(state_key)
    settings = previous[1] if previous else WeeklySwingSettings()
    stops, targets = previous[2:] if previous else (DEFAULT_STOPS, DEFAULT_TARGETS)
    with st.form("weekly_pattern_sweep_form"):
        saved_patterns = previous[0].validation["Pattern"].unique() if previous else PATTERNS
        patterns = st.multiselect("Patterns to backtest", PATTERNS, default=[p for p in PATTERNS if p in saved_patterns],
                                  key="weekly_sweep_patterns")
        left, right = st.columns(2)
        stop_text = left.text_input(
            STOP, value=", ".join(f"{value:g}" for value in stops),
            help="Comma-separated stop distances as multiples of the daily ATR 14 from the signal session.",
        )
        target_text = right.text_input(
            TARGET, value=", ".join(f"{value:g}" for value in targets),
            help="Comma-separated target distances. 0.5R is half the entry-to-stop distance.",
        )
        train, validate, budget, cost = st.columns(4)
        training_weeks = train.number_input(
            "Training weeks", 4, 104, settings.training_weeks,
            help="Earlier completed weeks, with a separate position book.",
        )
        validation_weeks = validate.number_input(
            "Validation weeks", 4, 52, settings.validation_weeks,
            help="Most recent completed weeks. Validation starts with no open positions.",
        )
        trade_budget = budget.number_input(
            "Budget per trade (₹)", min_value=100, value=int(settings.trade_budget), step=1000,
            help="Sizes each simulated position in whole shares.",
        )
        cost_bps = cost.number_input(
            "Cost per side (bps)", 0, 9999, settings.cost_bps,
            help="Cost applied separately to entry and exit. 15 bps is 0.15% per side.",
        )
        submitted = st.form_submit_button("Run Nifty 500 Weekly Sweep", type="primary")

    if submitted:
        try:
            if not patterns:
                raise ValueError("Select at least one pattern.")
            stops = parse_multipliers(stop_text, "stop loss")
            targets = parse_multipliers(target_text, "target")
            if len(stops) * len(targets) > MAX_SETTINGS:
                raise ValueError(f"Choose at most {MAX_SETTINGS} stop and target combinations.")
            settings = WeeklySwingSettings(
                training_weeks=training_weeks, validation_weeks=validation_weeks,
                trade_budget=trade_budget, cost_bps=cost_bps,
            )
            with st.spinner("Loading Nifty 500 history and replaying weekly pattern signals…"):
                market, as_of = load_history()
                result = sweep_weekly_patterns(market, as_of, settings, stops=stops, targets=targets,
                                               patterns=patterns, fill_exchange_gaps=True)
        except (requests.RequestException, ValueError, KeyError) as exc:
            st.error(f"Could not complete the weekly sweep. {exc}")
        else:
            previous = (result, settings, stops, targets)
            st.session_state[state_key] = previous

    if previous is None:
        return

    result, settings, _, _ = previous
    coverage = result.coverage
    st.subheader("Validation results")
    st.caption(
        f"Signals {coverage.first_session:%d %b %Y} to {coverage.last_session:%d %b %Y} "
        f"· Prices through {result.prices_through:%d %b %Y} · History for {coverage.covered}/{coverage.total} stocks "
        f"· {result.combinations} settings per pattern · ₹{settings.trade_budget:,.0f} per trade "
        f"· {settings.cost_bps} bps per side"
    )
    st.caption(
        "Win rate uses profitable closed trades after costs. The ranking requires positive realized P/L and "
        "breaks win-rate ties by realized P/L, then closed-trade count. Sell signals are simulated shorts and "
        "exclude borrowing fees. If a candle touches both levels, the stop takes priority."
    )
    columns = {
        name: st.column_config.NumberColumn(format="%.2f")
        for name in (STOP, TARGET, NET, OPEN_ESTIMATE, TOTAL_ESTIMATE, "Entry (₹)", "Last close (₹)", "Stop (₹)", "Target (₹)")
    }
    columns["Win rate (%)"] = st.column_config.NumberColumn(format="%.2f%%")
    identifiers = ["Pattern", "Signal", STOP, TARGET]
    realized = [*identifiers, "Closed trades", "Wins", "Win rate (%)", NET]
    open_columns = [*identifiers, "Open trades", OPEN_ESTIMATE, TOTAL_ESTIMATE, "Missing exit data"]
    profitable = result.profitable
    if profitable.empty:
        st.info("No setting had positive realized P/L after costs in this validation window.")
    else:
        strategy_dataframe(profitable[["Rank", *realized]], hide_index=True, width="stretch", column_config=columns)
        no_profit = [pattern for pattern in PATTERNS if pattern in result.validation["Pattern"].values
                     and pattern not in profitable["Pattern"].values]
        if no_profit:
            st.caption(f"No profitable setting for {', '.join(no_profit)}.")
    title = "Open trades for profitable settings" if not profitable.empty else "Open trades by setting"
    st.subheader(title)
    st.caption(
        "Open positions are marked at the last completed close with estimated exit costs. Missing exit data is "
        "counted separately because the outcome could not be established. Neither count enters the win rate."
    )
    open_summary = profitable if not profitable.empty else result.validation
    summary_columns = ["Rank", *open_columns] if not profitable.empty else open_columns
    strategy_dataframe(open_summary[summary_columns], hide_index=True, width="stretch", column_config=columns)
    if result.open_positions:
        leaders = profitable.drop_duplicates("Pattern").set_index("Pattern")
        pattern = st.selectbox("Open positions for the highest-ranked setting in each pattern", list(leaders.index))
        setting = leaders.loc[pattern]
        st.caption(f"{setting[STOP]:g} × ATR 14 stop · {setting[TARGET]:g}R target")
        positions = result.open_positions[pattern]
        if positions.empty:
            st.info("No positions remained open for this setting.")
        else:
            strategy_dataframe(positions, hide_index=True, width="stretch", column_config=columns)

    with st.expander("All validation results"):
        strategy_dataframe(result.validation[[*realized, *open_columns[len(identifiers):], "Skipped or unfilled"]],
                     hide_index=True, width="stretch", column_config=columns, placeholder="—")
    with st.expander("Training results"):
        st.caption(
            f"Earlier {settings.training_weeks} completed weeks with the same settings. "
            "Validation rankings use only validation trades."
        )
        strategy_dataframe(result.training[[*realized, *open_columns[len(identifiers):], "Skipped or unfilled"]],
                     hide_index=True, width="stretch", column_config=columns, placeholder="—")


def _weekly_paper_table(rows, columns):
    strategy_dataframe(
        rows[columns], hide_index=True, width="stretch", placeholder="—",
        column_config={
            "Signal session": st.column_config.DateColumn(format="DD MMM YYYY"),
            "Entry session": st.column_config.DateColumn(format="DD MMM YYYY"),
            "Exit session": st.column_config.DateColumn(format="DD MMM YYYY"),
            "Shares": st.column_config.NumberColumn(format="%d", help="Whole shares sized from the recorded entry price."),
            **{name: st.column_config.NumberColumn(format="%.2f") for name in columns if name.endswith("(₹)")},
        },
    )


def _tracked_failed_breakdowns(tracked):
    st.subheader("Tracked Failed Breakdown trades")
    st.caption(
        "These paper trades keep their original entry, shares, stop and target across weeks. "
        "A repeat signal is skipped if the same stock already has a tracked trade open at the new entry."
    )
    if tracked is None or tracked.empty:
        st.info("No Failed Breakdown entries have been recorded yet.")
        return

    tracked = tracked.assign(**{SIGNAL_CLOSE_TIME: tracked["Signal session"].map(signal_close_label)})
    active = tracked.loc[tracked["Exit session"].isna()]
    closed = tracked.loc[tracked["Exit session"].notna()]
    open_metric, realized_metric = st.columns(2)
    with open_metric:
        signed_summary(f"Estimated P/L for {len(active)} open trades", active[OPEN_PNL].sum())
    with realized_metric:
        signed_summary(f"Realized P/L for {len(closed)} closed trades", closed[REALIZED_PNL].sum())
    columns = ["Symbol", "Status", SIGNAL_CLOSE_TIME, "Entry session", "Next-open entry (₹)", "Shares",
               "Stop loss (₹)", "Target (₹)"]
    if not active.empty:
        _weekly_paper_table(active, [*columns, MARK_PRICE, OPEN_PNL])
    with st.expander("Tracked closed trades"):
        if closed.empty:
            st.info("No tracked trade has closed yet.")
        else:
            _weekly_paper_table(closed, [*columns, "Exit session", "Exit price (₹)", REALIZED_PNL])


def weekly_paper_test_guide(tab_key):
    with st.expander("Failed Breakdown paper-test guide"):
        st.markdown(f"""
Keep the same rules for **8–12 weeks**. Use a **{STOP_ATR:g}× daily ATR(14) stop**,
**{TARGETS[FAILED_BREAKDOWN]:.2f}R target**, **₹{PAPER_BUDGET:,.0f} per trade**,
and **{PAPER_COST_BPS} bps per side**. R is the distance between entry and stop.

1. **After each market close**, click **Refresh Weekly Watchlist** and review
   **Tracked Failed Breakdown trades**. Check which trades hit their stop or target
   and how estimated P/L changed for the trades still open.
2. **After the first market open of the new week**, refresh to record the new
   signals at their next-session opening prices. The tracker keeps existing
   trades until their stop or target is hit and skips repeat signals while a
   trade in the same stock is open.
3. **At the end of each week**, record the closed-trade count, win rate,
   realized P/L, estimated open P/L, and capital tied up in open trades.
   Win rate uses closed trades with positive net P/L. Capital tied up is the
   sum of entry price × shares for open trades.

For example, at the **29 Dec 2026 close**, three trades had realized
**+₹5,191.10** after costs, while 28 open positions had estimated P/L of
**−₹8,806.06**. The combined estimate was **−₹3,614.96**.
""")
        st.button(
            f"Open {WEEKLY_PAPER_TEST}",
            on_click=lambda: st.session_state.update({tab_key: WEEKLY_PAPER_TEST}),
        )


def weekly_pattern_watchlist_view(load_history, load_stock_history):
    st.caption(
        f"Nifty 500 signals from the latest completed week. All setups use a {STOP_ATR:g} × daily ATR 14 stop. "
        "The target is listed under each pattern."
    )
    if st.button("Refresh Weekly Watchlist", type="primary"):
        load_history.clear()

    try:
        with st.spinner("Checking the latest completed week and next-session opening prices…"):
            market, as_of = load_history()
            try:
                store = PortfolioStore()
                watchlist = weekly_pattern_watchlist(
                    market, as_of, fill_exchange_gaps=True, store=store, load_stock_history=load_stock_history,
                )
            except (OSError, sqlite3.Error) as exc:
                st.error(f"Could not update saved paper trades. {exc}")
                watchlist = weekly_pattern_watchlist(market, as_of, fill_exchange_gaps=True)
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.error(f"Could not load the weekly watchlist. {exc}")
        return
    if watchlist.signal_session is None:
        st.info("No completed market week was available.")
        if watchlist.tracked is not None:
            _tracked_failed_breakdowns(watchlist.tracked)
        return

    st.subheader(f"Signal close · {signal_close_label(watchlist.signal_session)}")
    next_open = (
        f"Next market session {watchlist.next_session:%d %b %Y}"
        if watchlist.next_session is not None else "Awaiting the next market session"
    )
    st.caption(
        f"{next_open} · {watchlist.covered}/{watchlist.total} stocks with enough usable data for a setup "
        f"· Status through {watchlist.prices_through:%d %b %Y} close · Data fetched {as_of:%d %b %Y %H:%M} IST"
    )
    st.caption(
        "Refresh after the next open. Until an opening price is available, the plan uses the signal close "
        "as an estimate. Status uses completed daily candles starting on the entry date. Opening gaps fill "
        "at the open. If both levels are touched within the same candle after the open, the stop takes priority."
    )
    st.caption(
        f"₹{PAPER_BUDGET:,.0f} per trade in whole shares · {PAPER_COST_BPS} bps per side. "
        "Open P/L uses the last completed close and includes estimated exit costs."
    )
    matches = watchlist.matches
    for pattern, target in TARGETS.items():
        rows = matches.loc[matches["Pattern"].eq(pattern)] if not matches.empty else matches
        count = len(rows)
        st.subheader(f"{pattern} · {count} {'match' if count == 1 else 'matches'}")
        st.caption(f"{STOP_ATR:g} × ATR 14 stop · {target:g}R target")
        if rows.empty:
            st.info("No matches for the latest completed week.")
            continue
        counts = rows["Status"].value_counts()
        ordered_statuses = [*TRADE_STATUSES.values(), *counts.index.difference(TRADE_STATUSES.values())]
        st.caption(" · ".join(f"{counts.get(status, 0)} {status.lower()}" for status in ordered_statuses))
        realized, estimated = st.columns(2)
        with realized:
            signed_summary("Realized net P/L", rows[REALIZED_PNL].sum())
        with estimated:
            signed_summary("Estimated open P/L", rows[OPEN_PNL].sum())
        rows = rows.assign(**{SIGNAL_CLOSE_TIME: signal_close_label(watchlist.signal_session)})
        columns = [
            "Symbol", SIGNAL_CLOSE_TIME, "Status", "Next-open entry (₹)", "Shares", "Stop loss (₹)", "Target (₹)",
            REALIZED_PNL, OPEN_PNL, "Exit session", "Exit price (₹)", MARK_PRICE,
            "Entry basis", "Plan entry (₹)", "ATR 14 (₹)", "Confirmation level (₹)", "Signal close (₹)",
        ]
        _weekly_paper_table(rows, columns)
    if watchlist.tracked is not None:
        _tracked_failed_breakdowns(watchlist.tracked)
