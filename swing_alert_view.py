"""Streamlit dashboard for 15-minute swing alerts and validation."""
import pandas as pd
import streamlit as st

from intraday_breakout import NSE_TIMEZONE
from strategy_display import strategy_badge, strategy_dataframe
from swing_alert_runner import configured_watchlist
from swing_alerts import (
    DEFAULT_WATCHLIST, LIVE_RULE, MIN_RELATIVE_VOLUME, VOLUME_LOOKBACK,
    fetch_swing_history, prepare_swing_candles,
    swing_backtest, swing_events, validation_sessions,
)

SWING_ALERTS = "15-Minute Swing Alerts"


@st.cache_data(ttl=300, max_entries=32, show_spinner=False)
def swing_history(symbol):
    return fetch_swing_history(symbol)


def _watchlist():
    try:
        return configured_watchlist()
    except ValueError:
        st.warning("The configured alert watchlist is invalid. Showing the starter watchlist.")
        return DEFAULT_WATCHLIST


def _latest_alerts(histories):
    st.subheader("Watchlist status")
    for symbol, bars in histories.items():
        last_session = bars["Session"].iat[-1]
        latest = bars.loc[bars["Session"].eq(last_session)]
        events = swing_events(symbol, latest, LIVE_RULE)
        with st.container(border=True):
            st.markdown(f"**{symbol}** · ₹{latest['Close'].iat[-1]:,.2f} · {latest.index[-1]:%d %b, %H:%M} IST")
            for side in ("Bullish", "Bearish"):
                latest_event = next((event for event in reversed(events) if event.side == side), None)
                level = latest["Prior high" if side == "Bullish" else "Prior low"].iat[-1]
                if latest_event:
                    strategy_badge(latest_event.status)
                    st.caption(f"{side} · {latest_event.time:%H:%M} IST · {latest_event.reason}")
                elif pd.notna(level):
                    st.caption(f"{side} · Monitoring ₹{level:,.2f}")
                else:
                    st.caption(f"{side} · Prior-session level unavailable")


def swing_alerts_view(stock_names, portfolio_symbols=()):
    st.title(SWING_ALERTS)
    st.caption(
        "Watch near the prior high or low. Confirm after a volume-qualified 0.25 ATR break "
        "and a retest that holds. Failed alerts flag a return inside the range."
    )
    with st.expander("What are ATR and RVOL?"):
        st.markdown(f"""
**ATR (Average True Range)** measures recent price movement in rupees,
including gaps. ATR(14) here uses 14 completed 15-minute candles.

**RVOL (Relative Volume)** compares a candle's volume with the average for
the same 15-minute time slot over the previous {VOLUME_LOOKBACK} sessions.
**2.23×** means the candle traded 2.23 times its usual volume for that time.
A breakout must meet **{MIN_RELATIVE_VOLUME:g}× RVOL** before it can qualify
for a retest and confirmation.

**HINDCOPPER · 1 Jan 2027, 09:30 IST.** The candle closed at **₹369.50**,
just **₹1.30 above** the prior low of **₹368.20**. ATR was **₹3.53**, so
the bearish Watch band extended about **₹1.77** above that low (0.5 × ATR).
The close was inside that band, which triggered **Watch**. RVOL was
**2.23×**. Confirmation still required a close below the buffered level
and a retest that held.
""")
    configured = _watchlist()
    st.caption("Runner watchlist on this host · " + ", ".join(configured))
    st.caption("Telegram delivery runs on a separate host process. This page previews signals and runs backtests.")
    settings = st.session_state.get("swing_alert_settings")
    portfolio_defaults = portfolio_symbols[:10]
    defaults = settings[0] if settings else portfolio_defaults or configured
    other_stocks = stock_names.keys() | set(configured) | set(defaults)
    options = [*portfolio_symbols, *sorted(other_stocks - set(portfolio_symbols))]
    if portfolio_symbols:
        st.caption(
            f"Zerodha portfolio · {len(portfolio_symbols)} NSE-matched holdings. "
            "Defaults use up to ten holdings by saved purchase cost."
        )
        st.button(
            "Use Zerodha holdings", on_click=st.session_state.__setitem__,
            args=("swing_alert_symbols", list(portfolio_defaults)),
        )
    with st.form("swing_alert_form"):
        selected = st.multiselect(
            "Preview and backtest symbols", options,
            default=defaults if "swing_alert_symbols" not in st.session_state else None,
            key="swing_alert_symbols", max_selections=10,
            format_func=lambda symbol: f"{stock_names[symbol]} ({symbol})" if symbol in stock_names else symbol,
            placeholder="Type a company name or NSE symbol",
            help="Select up to 10 stocks. Zerodha holdings appear first when available. These choices apply to the preview and backtest.",
        )
        first, second, third = st.columns(3)
        budget = first.number_input("Budget per trade (₹)", min_value=1000, value=33000, step=1000)
        costs = second.number_input("Cost per side (bps)", min_value=0, max_value=150, value=15, step=1)
        length = third.selectbox("Validation sessions", (5, 10, 15, 20), index=2)
        submitted = st.form_submit_button("Run watchlist and backtest", type="primary")
    if submitted:
        if not selected:
            st.warning("Select at least one NSE stock.")
            return
        settings = (tuple(selected), budget, costs, length)
        st.session_state["swing_alert_settings"] = settings
    if settings is None:
        return
    symbols, budget, costs, length = settings
    histories = {}
    with st.spinner("Loading completed 15-minute candles…"):
        for symbol in symbols:
            try:
                raw = swing_history(symbol)
                histories[symbol] = prepare_swing_candles(raw, pd.Timestamp.now(tz=NSE_TIMEZONE))
            except Exception as error:
                st.warning(f"{symbol} data unavailable ({type(error).__name__}).")
    if not histories:
        return
    _latest_alerts(histories)
    st.subheader("Validation backtest")
    if len(histories) != len(symbols):
        st.info("All selected symbols need data for the shared validation period.")
        return
    sessions = validation_sessions(histories, length)
    if len(sessions) < 5:
        st.info("Fewer than five shared validation sessions after the volume warm-up and exit reserve.")
        return
    st.caption(
        f"{len(sessions)} shared sessions · {sessions[0]:%d %b %Y} to {sessions[-1]:%d %b %Y} "
        f"· ₹{budget:,} per trade · {costs} bps per side"
    )
    st.caption(
        "Next candle open, 1.5 ATR stop, 2R target, and up to three trading sessions. "
        "Bearish rows simulate shorts. Borrowing costs are excluded. A false break closes back "
        "at or inside the level within the next three candles."
    )
    summary, trades = swing_backtest(histories, sessions, budget, costs)
    strategy_dataframe(summary, hide_index=True, width="stretch", column_config={
        name: st.column_config.NumberColumn(format="%.2f")
        for name in ("False breaks (%)", "Win rate (%)", "Net P/L (₹)", "Avg net P/L (₹)")
    })
    with st.expander("Closed trade log"):
        if trades.empty:
            st.info("No closed trades in the comparison.")
        else:
            strategy_dataframe(trades, hide_index=True, width="stretch")
