from concurrent.futures import ThreadPoolExecutor
import sqlite3

import pandas as pd
import requests
import streamlit as st

from long_term_research import (
    NSE_SYMBOL_PE_CSV,
    SectorValuation,
    assess_long_term_stock,
    load_company_research,
    load_long_term_shortlist,
    load_sector_valuations,
)
from portfolio import (
    DEFAULT_PAPER_COST_BPS,
    PAPER_EXIT_REASONS,
    PortfolioStore,
    paper_performance,
)
from reclaim_backtest import PAPER_TEST_HOLDING_SESSIONS, PAPER_TEST_STOP_ATR, PAPER_TEST_TARGET_R


from research_brief import ai_stock_brief_view, stock_brief_data
from zerodha_view import ZERODHA_HOLDINGS, zerodha_holdings_view


LONG_TERM_HOLDINGS = "Long-Term Holdings"


def portfolio_view(chart_view, *, holdings_only=False, broker_chart_view=None):
    st.title(LONG_TERM_HOLDINGS if holdings_only else "Portfolio")
    st.caption(
        "Record your shares or fund units and their average cost."
        if holdings_only else "Track your long-term holdings and keep a separate journal for simulated swing trades."
    )
    try:
        store = PortfolioStore()
        if holdings_only:
            holdings_view(store, chart_view)
            return

        holdings, swing, zerodha = st.tabs(
            [LONG_TERM_HOLDINGS, "Swing Paper Trades", ZERODHA_HOLDINGS], key="portfolio_tab", on_change="rerun",
        )
        if holdings.open:
            with holdings:
                st.subheader(LONG_TERM_HOLDINGS)
                holdings_view(store, chart_view)
        if swing.open:
            with swing:
                swing_paper_trades_view(store)
        if zerodha.open:
            with zerodha:
                zerodha_holdings_view(store, broker_chart_view)
    except (OSError, sqlite3.Error) as exc:
        st.error(f"Could not access the local portfolio. {exc}")


def holdings_view(store, chart_view):
    research = st.container()
    holdings_form_view(store)
    with research:
        long_term_research_view(chart_view)


@st.cache_data(ttl=3600, max_entries=1, show_spinner=False)
def long_term_research_snapshot():
    return load_long_term_shortlist(pd.Timestamp.now(tz="Asia/Kolkata"))


def long_term_research_view(chart_view):
    heading, refresh = st.columns([3, 1], vertical_alignment="center")
    with heading:
        st.subheader("Long-Term Buy Research")
    with refresh:
        if st.button("Refresh shortlist"):
            long_term_research_snapshot.clear()
            company_research_snapshot.clear()
            sector_valuation_snapshot.clear()

    try:
        with st.spinner("Screening Nifty500 Quality 50 stocks…"):
            result = long_term_research_snapshot()
    except (requests.RequestException, ValueError, KeyError) as exc:
        st.warning(f"Could not load the research shortlist. {exc}")
        return

    if result.candidates.empty:
        st.info("No stocks passed the current screen with comparable price history.")
        return

    st.caption(
        f"Prices through {result.session:%d %b %Y} · {result.compared}/{result.universe} eligible stocks compared · "
        f"{result.passed_trend} above their 200-day average"
    )
    st.caption("Buy means the stock passes this screen. Click a row for each check, the chart, and the source figures.")
    symbols = tuple(result.candidates["Symbol"])
    with st.spinner("Checking latest results and sector valuations for the shortlist…"):
        research = company_research_snapshot(symbols)
        try:
            pe_session, valuations = sector_valuation_snapshot(symbols)
        except (requests.RequestException, ValueError, KeyError) as exc:
            st.warning(f"Could not load the NSE P/E report. {exc}")
            pe_session, valuations = None, dict.fromkeys(symbols, SectorValuation())

    if pe_session is not None:
        st.caption(
            f"NSE P/E report · {pe_session:%d %b %Y}. "
            "Sector P/E is the median among other Nifty 500 stocks in the same sector with positive P/E."
        )
    decisions = {
        symbol: assess_long_term_stock(trend, research[symbol], valuations[symbol])
        for symbol, trend in result.candidates[["Symbol", "Above 200-day average (%)"]].itertuples(index=False, name=None)
    }
    table = result.candidates.copy()
    table.insert(1, "Status", [decisions[symbol].status for symbol in symbols])
    table.insert(2, "Stock P/E", [valuations[symbol].stock_pe for symbol in symbols])
    table.insert(3, "Sector P/E", [valuations[symbol].sector_pe for symbol in symbols])
    table.insert(4, "Why", [decisions[symbol].reason for symbol in symbols])
    colors = {
        "Buy": "background-color: #dcfce7; color: #166534",
        "Wait": "background-color: #fef3c7; color: #92400e",
        "Avoid": "background-color: #fee2e2; color: #991b1b",
    }
    selection = st.dataframe(
        table.style.map(colors.get, subset=["Status"]), width="stretch", hide_index=True,
        key=f"long_term_review_{result.session:%Y%m%d}_{hash(tuple(symbols))}",
        on_select="rerun", selection_mode="single-cell",
        column_config={
            "Why": st.column_config.TextColumn(width="large"),
            "Stock P/E": st.column_config.NumberColumn(format="%.2f×"),
            "Sector P/E": st.column_config.NumberColumn("Sector P/E (median)", format="%.2f×"),
            "Above 200-day average (%)": st.column_config.NumberColumn(format="%+.2f"),
            "Annualized volatility (%)": st.column_config.NumberColumn(format="%.2f"),
            "Max drawdown (%)": st.column_config.NumberColumn(format="%+.2f"),
        },
    )
    with st.expander("How to use this shortlist before buying"):
        st.markdown("""
1. **Start with quality.** The screen uses the published [Nifty500 Quality 50](https://www.niftyindices.com/indices/equity/strategy-indices/nifty500-quality-50) and current Nifty 500 membership. It keeps stocks above their 200-day average and shows up to six industries, ranked by lower annualized volatility.
2. **Check the business and the price.** Read the latest results. Compare earnings, operating cash flow, debt, and valuation with the company’s history and relevant peers.
3. **Check the risk in your portfolio.** Max drawdown shows the largest observed peak-to-trough fall in the available one-year price history. Review your existing industry exposure and decide how much of a decline you could tolerate before adding a holding.

**Buy** means the completed close is above the 200-day average, the latest quarter is profitable, revenue and diluted EPS grew year over year, and its positive P/E is at or below the sector median. **Avoid** flags a close below the average or quarterly net income at or below zero. **Wait** covers other cases, including mixed results, a stock P/E above its sector median, or missing comparable data.

The comparison uses the same NSE report for the stock and its peers. It requires at least three other Nifty 500 stocks in the same sector with positive P/E. [NSE Indices explains how to compare P/E within the same industry](https://niftyindices.com/resources/index-concepts/price-earnings-ratio).
""")

    if selection.selection.cells:
        row, _column = selection.selection.cells[0]
        stock = symbols[row]
        decision = decisions[stock]
        st.subheader(f"{stock} · {decision.status}")
        st.write(decision.reason)
        with st.expander("View each decision check", expanded=True):
            for check in decision.checks:
                st.write(f"• {check}")
        company_research_view(stock, research[stock], valuations[stock], pe_session)
        brief = st.container()
        chart_view(stock)
        with brief:
            ai_stock_brief_view(
                stock_brief_data(result.candidates.iloc[row], result.session, research[stock],
                                 valuations[stock], pe_session, decision)
            )


@st.cache_data(ttl=900, max_entries=8, show_spinner=False)
def company_research_snapshot(symbols):
    as_of = pd.Timestamp.now(tz="Asia/Kolkata")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = pool.map(load_company_research, symbols, [as_of] * len(symbols))
        return dict(zip(symbols, results))


@st.cache_data(ttl=900, max_entries=8, show_spinner=False)
def sector_valuation_snapshot(symbols):
    return load_sector_valuations(symbols, pd.Timestamp.now(tz="Asia/Kolkata"))


def company_research_view(stock, research, stock_valuation, pe_session):
    results, valuation = st.columns(2)
    with results, st.container(border=True):
        st.markdown("##### Latest quarterly results")
        if research.quarter_end is None:
            st.info("Quarterly figures are unavailable from the data provider.")
        else:
            st.caption(f"Quarter ended {research.quarter_end:%d %b %Y}")
            for label, value in (("Revenue", research.revenue), ("Net income", research.net_income)):
                st.metric(label, _company_money(value, research.financial_currency))
            st.metric("Diluted EPS", _company_money(research.diluted_eps, research.financial_currency, per_share=True))
        st.markdown(
            f"[Yahoo Finance financials](https://finance.yahoo.com/quote/{stock}.NS/financials/) · "
            "[NSE financial filings](https://www.nseindia.in/companies-listing/corporate-filings-financial-results)"
        )

    with valuation, st.container(border=True):
        st.markdown("##### Valuation")
        for label, value in (("Stock P/E", stock_valuation.stock_pe), ("Sector P/E (median)", stock_valuation.sector_pe)):
            st.metric(label, f"{value:,.2f}×" if value is not None else "—")
        if pe_session is not None:
            st.caption(
                f"{stock_valuation.peers} sector peers · "
                f"[NSE P/E report, {pe_session:%d %b %Y}]({NSE_SYMBOL_PE_CSV.format(date=pe_session)})"
            )
        st.metric("Price to book", f"{research.price_to_book:,.2f}×" if research.price_to_book is not None else "—")
        st.metric("Market cap", _company_money(research.market_cap, research.price_currency))
        if research.quote_time is not None:
            st.caption(f"Yahoo Finance quote time {research.quote_time:%d %b %Y, %H:%M} IST")
        st.markdown(f"[Yahoo Finance valuation statistics](https://finance.yahoo.com/quote/{stock}.NS/key-statistics/)")


def _company_money(value, currency, *, per_share=False):
    if value is None:
        return "—"
    if per_share:
        return f"₹{value:,.2f}" if currency == "INR" else f"{value:,.2f} {currency or ''}".strip()
    if currency == "INR":
        return f"₹{value / 10_000_000:,.2f} cr"
    return f"{value / 1_000_000:,.2f} million {currency or ''}".strip()


def holdings_form_view(store):
    holdings = store.holdings()
    by_symbol = {row["symbol"]: row for row in holdings}
    with st.expander("Add or edit a holding", expanded=not holdings):
        selected = st.selectbox(
            "Holding to edit", [None, *by_symbol],
            format_func=lambda symbol: symbol if symbol is not None else "Add a new holding",
            key="portfolio_edit_holding",
        )
        current = by_symbol.get(selected, {})
        with st.form(f"portfolio_holding_{selected or 'new'}"):
            symbol_col, name_col = st.columns(2)
            with symbol_col:
                symbol = st.text_input("Ticker or fund code", value=current.get("symbol", ""), disabled=selected is not None)
            with name_col:
                name = st.text_input("Name (optional)", value=current.get("name", ""))
            units_col, cost_col = st.columns(2)
            with units_col:
                units = st.number_input("Shares or units", min_value=0.0001, value=current.get("units"), format="%.4f")
            with cost_col:
                average_cost = st.number_input(
                    "Average cost per unit (₹)", min_value=0.0001, value=current.get("average_cost"), format="%.4f",
                )
            save = st.form_submit_button("Update holding" if selected is not None else "Add holding", type="primary")
        if save:
            if units is None or average_cost is None:
                st.error("Enter the number of units and their average cost.")
            else:
                try:
                    store.save_holding(symbol, name, units, average_cost, editing=selected is not None)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    st.success("Holding saved.")
                    holdings = store.holdings()

    if not holdings:
        st.info("Add your first holding to see its cost basis here.")
        return

    table = pd.DataFrame(holdings).rename(columns={
        "symbol": "Symbol", "name": "Name", "units": "Units", "average_cost": "Average cost",
    })
    table["Invested"] = table["Units"] * table["Average cost"]
    count_col, invested_col = st.columns(2)
    count_col.metric("Holdings", len(table))
    invested_col.metric("Total cost basis", f"₹{table['Invested'].sum():,.2f}")
    st.dataframe(
        table, width="stretch", hide_index=True,
        column_config=_rupee_columns("Average cost", "Invested"),
    )


def swing_paper_trades_view(store):
    st.caption(
        f"5-Day RSI Crossover · RSI 9 at 0–30 · No weekly filter · {PAPER_TEST_HOLDING_SESSIONS} sessions max · "
        f"{PAPER_TEST_STOP_ATR:g} × signal-day ATR stop · {PAPER_TEST_TARGET_R:g}R target"
    )
    today = pd.Timestamp.now(tz="Asia/Kolkata").date()
    if notice := st.session_state.pop("portfolio_notice", None):
        st.success(notice)

    performance_panel = st.container()
    trades = store.paper_trades()
    with st.expander("Log a paper entry", expanded=not trades):
        entry_form(store, today)
    trades = store.paper_trades()

    open_trades = [trade for trade in trades if trade["exit_date"] is None]
    if open_trades:
        with st.expander("Log a paper exit"):
            exit_form(store, open_trades, today)
        st.subheader("Open paper trades")
        st.dataframe(
            _trade_table(pd.DataFrame(open_trades))[[
                "Symbol", "Signal date", "Entry date", "Shares", "Entry", "ATR 14", "Stop", "Target", "Cost per side (bps)",
            ]],
            width="stretch", hide_index=True, column_config=_trade_columns(),
        )

    performance = paper_performance(trades)
    with performance_panel:
        columns = st.columns(4)
        columns[0].metric("Closed trades", len(performance.closed))
        sign = "−" if performance.net_pnl < 0 else "+" if performance.net_pnl > 0 else ""
        columns[1].metric("Net realized P/L", f"{sign}₹{abs(performance.net_pnl):,.2f}")
        columns[2].metric("Win rate", "—" if performance.win_rate is None else f"{performance.win_rate:.1f}%")
        columns[3].metric("Max realized drawdown", f"₹{performance.max_drawdown:,.2f}")
        st.caption(
            "Wins are closed trades with positive net P/L after entry and exit costs. Drawdown is the largest "
            "drop from a prior peak in cumulative end-of-day realized P/L, starting at ₹0."
        )

    if performance.closed.empty:
        st.info("Close a paper trade to see its net result and the drawdown chart.")
        return

    st.subheader("Closed paper trades")
    st.dataframe(
        _trade_table(performance.closed)[[
            "Symbol", "Signal date", "Entry date", "Exit date", "Shares", "Entry", "Exit", "Stop",
            "Target", "Exit reason", "Cost per side (bps)", "Net P/L", "Net return",
        ]],
        width="stretch", hide_index=True, column_config=_trade_columns(),
    )
    st.subheader("Realized P/L and drawdown")
    st.line_chart(performance.equity, color=["#0f766e", "#b91c1c"])


def entry_form(store, today):
    st.caption("Use the ticker and signal-day ATR from the 5-Day RSI Paper-Test Scanner. Record the next session’s open as the paper entry.")
    with st.form("portfolio_paper_entry"):
        symbol_col, signal_col, entry_col = st.columns(3)
        with symbol_col:
            symbol = st.text_input("NSE symbol")
        with signal_col:
            signal_date = st.date_input("Signal date", value=None, max_value=today)
        with entry_col:
            entry_date = st.date_input("Entry date", value=None, max_value=today)
        price_col, atr_col, units_col, cost_col = st.columns(4)
        with price_col:
            price = st.number_input("Entry open (₹)", min_value=0.01, value=None, format="%.2f")
        with atr_col:
            atr = st.number_input("Signal-day ATR 14 (₹)", min_value=0.0001, value=None, format="%.4f")
        with units_col:
            quantity = st.number_input("Paper shares", min_value=1, value=1, step=1)
        with cost_col:
            cost_bps = st.number_input("Cost per side (bps)", min_value=0, max_value=9999, value=DEFAULT_PAPER_COST_BPS)
        submitted = st.form_submit_button("Save paper entry", type="primary")

    if submitted:
        if None in (signal_date, entry_date, price, atr):
            st.error("Enter both dates, the entry price, and the signal-day ATR.")
            return
        try:
            store.open_paper_trade(symbol, signal_date, entry_date, quantity, price, atr, cost_bps)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.session_state["portfolio_notice"] = "Paper trade saved. Its stop and target are shown under Open paper trades."
            st.rerun()


def exit_form(store, open_trades, today):
    by_id = {trade["id"]: trade for trade in open_trades}
    with st.form("portfolio_paper_exit"):
        trade_id = st.selectbox(
            "Open paper trade", list(by_id), index=None,
            format_func=lambda key: f"{by_id[key]['symbol']} · entry {by_id[key]['entry_date']}",
        )
        date_col, price_col, reason_col = st.columns(3)
        with date_col:
            exit_date = st.date_input("Exit date", value=None, max_value=today)
        with price_col:
            exit_price = st.number_input("Exit price (₹)", min_value=0.01, value=None, format="%.2f")
        with reason_col:
            reason = st.selectbox("Exit reason", PAPER_EXIT_REASONS, index=None)
        submitted = st.form_submit_button("Save paper exit", type="primary")

    if submitted:
        if None in (trade_id, exit_date, exit_price, reason):
            st.error("Select the trade and enter the exit date, price, and reason.")
            return
        try:
            store.close_paper_trade(trade_id, exit_date, exit_price, reason)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.session_state["portfolio_notice"] = "Paper exit saved. Net P/L and drawdown have been updated."
            st.rerun()


def _trade_table(frame):
    table = frame.rename(columns={
        "symbol": "Symbol", "signal_date": "Signal date", "entry_date": "Entry date",
        "exit_date": "Exit date", "quantity": "Shares", "entry_price": "Entry", "exit_price": "Exit",
        "atr": "ATR 14", "stop": "Stop", "target": "Target", "exit_reason": "Exit reason",
        "cost_bps": "Cost per side (bps)", "net_pnl": "Net P/L", "net_return": "Net return",
    })
    for column in ("Signal date", "Entry date", "Exit date"):
        table[column] = pd.to_datetime(table[column])
    return table


def _rupee_columns(*columns):
    return {column: st.column_config.NumberColumn(f"{column} (₹)", format="%.2f") for column in columns}


def _trade_columns():
    return {
        **_rupee_columns("Entry", "Exit", "Stop", "Target", "Net P/L"),
        "ATR 14": st.column_config.NumberColumn("ATR 14 (₹)", format="%.4f"),
        "Net return": st.column_config.NumberColumn("Net return (%)", format="%+.2f"),
        **{column: st.column_config.DateColumn(format="DD MMM YYYY") for column in ("Signal date", "Entry date", "Exit date")},
    }
