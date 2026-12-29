"""Read-only Kite Connect login and holdings import."""
from datetime import datetime
from math import isfinite
import secrets
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlencode
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from kiteconnect import KiteConnect
from kiteconnect.exceptions import KiteException, TokenException
from requests import RequestException

from holdings_valuation import MARKET_TZ, load_holding_quotes, value_holdings
from integration_settings import zerodha_settings
from research_brief import ai_portfolio_review_view

ZERODHA_HOLDINGS = "Zerodha Holdings"
_SESSION_KEY = "zerodha_session"
_NOTICE_KEY = "zerodha_login_notice"
_STATE_PARAM = "md_kite_state"
_API_ERRORS = (KiteException, RequestException, ValueError, TypeError, KeyError)
_HOLDING_COLUMNS = {
    "tradingsymbol": "Symbol",
    "exchange": "Exchange",
    "isin": "ISIN",
    "quantity": "Quantity",
    "t1_quantity": "T1 quantity",
    "average_price": "Average price (₹)",
    "last_price": "Last price (₹)",
    "pnl": "P/L (₹)",
}


class LoginStates:
    """One-time login state survives the browser's redirect back to Streamlit."""

    def __init__(self):
        self._pending = {}
        self._lock = Lock()

    def issue(self):
        state = secrets.token_urlsafe(32)
        now = monotonic()
        with self._lock:
            self._pending = {nonce: expiry for nonce, expiry in self._pending.items() if expiry > now}
            self._pending[state] = now + 600
        return state

    def consume(self, state):
        with self._lock:
            return self._pending.pop(state, 0) > monotonic()


@st.cache_resource
def _login_states():
    return LoginStates()


def _login_url(api_key):
    params = urlencode({_STATE_PARAM: _login_states().issue()})
    return KiteConnect(api_key=api_key).login_url() + "&" + urlencode({"redirect_params": params})


def handle_zerodha_callback(portfolio_page):
    params = st.query_params
    if not any(name in params for name in ("request_token", _STATE_PARAM, "redirect_params")):
        return
    token = params.get("request_token")
    state = params.get(_STATE_PARAM)
    if not state:
        state = parse_qs(params.get("redirect_params", "")).get(_STATE_PARAM, [""])[0]
    status = params.get("status")
    for name in ("request_token", _STATE_PARAM, "redirect_params", "status", "action", "type"):
        if name in params:
            del params[name]

    st.session_state["active_strategy"] = portfolio_page
    st.session_state["portfolio_tab"] = ZERODHA_HOLDINGS
    if not _login_states().consume(state):
        st.session_state[_NOTICE_KEY] = "The Kite sign-in link expired or was already used. Open a new sign-in link."
        return
    if not token or status not in (None, "success"):
        st.session_state[_NOTICE_KEY] = "Kite sign-in did not complete. Try signing in again."
        return

    try:
        settings = zerodha_settings()
        if settings is None:
            raise ValueError("Missing Kite settings")
        kite = KiteConnect(api_key=settings.api_key, timeout=10)
        session = kite.generate_session(token, api_secret=settings.api_secret)
        access_token = session["access_token"]
        if str(session["user_id"]).upper() != settings.client_id:
            st.session_state[_NOTICE_KEY] = "The signed-in Kite account does not match the configured Zerodha Client ID."
            return
        if not isinstance(access_token, str) or not access_token:
            raise ValueError("Missing access token")
    except _API_ERRORS:
        st.session_state[_NOTICE_KEY] = "Kite sign-in could not be verified. Check your app settings and try again."
        return

    st.session_state[_SESSION_KEY] = (settings.client_id, settings.api_key, access_token)


def _read_holdings(kite):
    holdings = kite.holdings()
    if not isinstance(holdings, list):
        raise ValueError("Unexpected Kite response")
    rows = []
    for holding in holdings:
        if not isinstance(holding, dict) or not all(
            isinstance(holding.get(key), str) and holding[key] for key in ("tradingsymbol", "exchange", "isin")
        ):
            raise ValueError("Unexpected Kite holding")
        row = {key: holding.get(key) for key in _HOLDING_COLUMNS}
        for key in ("quantity", "t1_quantity", "average_price", "last_price", "pnl"):
            value = row[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                raise ValueError("Unexpected Kite holding figure")
        rows.append(row)
    return sorted(rows, key=lambda row: (row["tradingsymbol"], row["exchange"]))


def zerodha_holdings_view(store, chart_view):
    st.subheader(ZERODHA_HOLDINGS)
    st.caption("Import quantities and average buy prices from Kite. Market Desk refreshes the valuation separately.")
    notice = st.session_state.pop(_NOTICE_KEY, None)
    if notice:
        st.warning(notice)

    try:
        settings = zerodha_settings()
    except ValueError as exc:
        st.warning(str(exc))
        return
    if settings is None:
        st.info(
            "Set up Kite Connect in ~/.market-desk/integrations.toml to enable holdings import. "
            "See Zerodha holdings import in the README."
        )
        return

    session = st.session_state.get(_SESSION_KEY)
    if session and session[:2] == (settings.client_id, settings.api_key):
        st.caption("Connected to Kite for this dashboard session.")
        import_col, disconnect_col = st.columns([1, 3])
        if disconnect_col.button("Disconnect"):
            del st.session_state[_SESSION_KEY]
            st.rerun()
        if import_col.button("Import holdings", type="primary"):
            try:
                with st.spinner("Reading holdings from Kite…"):
                    kite = KiteConnect(api_key=settings.api_key, timeout=10)
                    kite.set_access_token(session[2])
                    holdings = _read_holdings(kite)
            except TokenException:
                del st.session_state[_SESSION_KEY]
                st.session_state[_NOTICE_KEY] = "The Kite session expired. Connect again to refresh your holdings."
                st.rerun()
            except _API_ERRORS:
                st.warning("Could not refresh your holdings from Kite. Your last saved snapshot is available below.")
            else:
                store.save_zerodha_snapshot(settings.client_id, datetime.now(ZoneInfo("Asia/Kolkata")), holdings)
                st.success(f"Imported {len(holdings)} holdings from Kite.")
    else:
        st.session_state.pop(_SESSION_KEY, None)
        st.link_button("Sign in to Zerodha Kite", _login_url(settings.api_key))
        st.caption("Continue in the tab that Kite returns to Market Desk.")

    snapshot = store.zerodha_snapshot(settings.client_id)
    if snapshot is None:
        st.info("Your imported holdings will appear here after your first successful import.")
        return
    synced_at, rows = snapshot
    st.caption(f"Last imported {synced_at:%d %b %Y, %H:%M} IST · {len(rows)} holdings")
    if not rows:
        st.info("Kite returned no holdings at the time of this import.")
        return
    _holdings_valuation_view(rows, chart_view, (settings.client_id, synced_at))
    with st.expander("Kite figures at import"):
        st.dataframe(
            pd.DataFrame(rows, columns=list(_HOLDING_COLUMNS)).rename(columns=_HOLDING_COLUMNS),
            hide_index=True, width="stretch",
            column_config={
                name: st.column_config.NumberColumn(format="%.2f")
                for name in ("Average price (₹)", "Last price (₹)", "P/L (₹)")
            },
        )
        st.caption("Prices and P/L are as reported by Kite at import time.")


@st.cache_data(ttl=25 * 60, max_entries=16, show_spinner=False)
def _market_price_snapshot(instruments):
    quotes = load_holding_quotes(instruments)
    return quotes, pd.Timestamp.now(tz=MARKET_TZ)


@st.fragment(run_every="30m")
def _holdings_valuation_view(rows, chart_view=None, snapshot=None):
    refresh_col, status_col = st.columns([1, 3], vertical_alignment="center")
    instruments = tuple(sorted({(row["exchange"], row["tradingsymbol"], row["isin"]) for row in rows}))
    if refresh_col.button("Refresh prices now"):
        _market_price_snapshot.clear(instruments)
    with st.spinner("Checking Market Desk prices…"):
        quotes, checked_at = _market_price_snapshot(instruments)

    # Preserve known quotes during a feed interruption. Their original times still determine freshness.
    previous = st.session_state.get("zerodha_market_prices", {})
    for exchange, symbol, _ in instruments:
        instrument = (exchange, symbol)
        old = previous.get(instrument)
        if old is not None and (instrument not in quotes or old.timestamp > quotes[instrument].timestamp):
            quotes[instrument] = old
    st.session_state["zerodha_market_prices"] = quotes

    valued = value_holdings(rows, quotes, pd.Timestamp.now(tz=MARKET_TZ))
    status_col.caption(f"Price check {checked_at:%d %b %Y, %H:%M} IST · Refreshes every 30 minutes while this tab is open")
    stale = int(valued["Price status"].eq("Stale").sum())
    missing = int(valued["Price status"].eq("Missing").sum())
    if stale or missing:
        st.warning(
            f"{stale} stale · {missing} missing. Estimates use the last available prices and exclude holdings without a price."
        )

    value_col, pnl_col = st.columns(2)
    for column, label, figures in (
        (value_col, "Estimated total value", valued["Estimated value (₹)"]),
        (pnl_col, "Estimated P/L", valued["Estimated P/L (₹)"]),
    ):
        covered = int(figures.notna().sum())
        if covered < len(valued):
            label += f" ({covered}/{len(valued)} holdings)"
        column.metric(label, f"₹{figures.sum():,.2f}" if covered else "—")
    if valued["Average buy price (₹)"].le(0).any():
        st.caption("Estimated P/L excludes holdings without a positive average buy price.")

    colors = {
        "Current": "background-color: #dcfce7; color: #166534",
        "Stale": "background-color: #fef3c7; color: #92400e",
        "Missing": "background-color: #fee2e2; color: #991b1b",
    }
    if chart_view is not None:
        st.caption("Click a cell in a holding’s row to open its chart and AI Stock Brief.")
    selection = st.dataframe(
        valued.style.map(colors.get, subset=["Price status"]), hide_index=True, width="stretch",
        key=f"zerodha_valued_holdings_{hash(instruments)}", on_select="rerun", selection_mode="single-cell",
        column_config={
            column: st.column_config.NumberColumn(format="%.2f")
            for column in valued.columns if column.endswith("(₹)")
        },
    )
    st.caption(
        "Estimates include T1 shares awaiting settlement. Yahoo Finance times are 5-minute bar timestamps. "
        "Stale means older than the 45-minute freshness window for the normal weekday market session."
    )
    if snapshot is not None:
        ai_portfolio_review_view(valued, checked_at, snapshot)
    if chart_view is not None and selection.selection.cells:
        row, _ = selection.selection.cells[0]
        if 0 <= row < len(valued):
            holding = valued.iloc[row]
            chart_view(holding["Symbol"], holding["Exchange"])
