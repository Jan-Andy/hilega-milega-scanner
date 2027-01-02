"""Streamlit dashboard for 15-minute swing alerts and validation."""
import pandas as pd
import streamlit as st

from intraday_breakout import NSE_TIMEZONE
from strategy_display import strategy_badge, strategy_dataframe
from swing_alert_runner import configured_watchlist
from swing_alerts import (
    DEFAULT_WATCHLIST, LIVE_RULE, fetch_swing_history, prepare_swing_candles,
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


def swing_alerts_view():
    st.title(SWING_ALERTS)
    st.caption(
        "Watch near the prior high or low. Confirm after a volume-qualified 0.25 ATR break "
        "and a retest that holds. Failed alerts flag a return inside the range."
    )
    configured = _watchlist()
    st.caption("Runner watchlist on this host · " + ", ".join(configured))
    st.caption("Telegram delivery runs on a separate host process. This page previews signals and runs backtests.")
    with st.form("swing_alert_form"):
        extra = st.text_input("Preview and backtest symbols", ", ".join(configured), help="1 to 10 NSE symbols.")
        first, second, third = st.columns(3)
        budget = first.number_input("Budget per trade (₹)", min_value=1000, value=33000, step=1000)
        costs = second.number_input("Cost per side (bps)", min_value=0, max_value=150, value=15, step=1)
        length = third.selectbox("Validation sessions", (5, 10, 15, 20), index=2)
        submitted = st.form_submit_button("Run watchlist and backtest", type="primary")
    if submitted:
        try:
            symbols = configured_watchlist(extra)
        except ValueError as error:
            st.warning(str(error))
            return
        st.session_state["swing_alert_settings"] = (symbols, budget, costs, length)
    settings = st.session_state.get("swing_alert_settings")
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
