# Dashboard UI guide

This guide shows the expected desktop views for the Market Desk dashboard. The screenshots capture the running app with sample selections. Scan results, prices, and counts depend on the loaded data.

## How the interface is generated

[dashboard.py](../dashboard.py) builds the pages in Python with Streamlit. The left menu chooses which view to render. Streamlit widgets handle searches, tabs, and forms, and session state remembers the selected strategy and stock. Plotly renders the candlesticks, volume, RSI panels, and trade markers as interactive charts in the browser.

Market Desk uses pandas and NumPy for indicators, yfinance for Yahoo Finance history, and Requests for NSE downloads. NSE Indices supplies the Nifty 500 constituent list. The dashboard uses NSE listings for stock-name search and can fall back to NSE history when Yahoo Finance has no usable history.

| UI area | Where to look |
| --- | --- |
| Left menu and Home | `main()` and `home_view()` in [dashboard.py](../dashboard.py) |
| Scanner results and stock selection | `market_scan_view()`, `strategy_view()`, and `stock_picker()` in [dashboard.py](../dashboard.py) |
| Price, volume, and indicator panels | `stock_chart()` and `chart_panel_heights()` in [dashboard.py](../dashboard.py) |
| Stock Strategy | `stock_strategy_view()` in [dashboard.py](../dashboard.py) and the signal model in [stock_strategy.py](../stock_strategy.py) |
| Reclaim backtest screens | `reclaim_backtest_view()` in [dashboard.py](../dashboard.py) and the replay logic in [reclaim_backtest.py](../reclaim_backtest.py) |
| Market history and scanner rules | [hm_scanner.py](../hm_scanner.py) |

## Expected views

### Home

Use the Home shortcuts or the ☰ menu to open Stock Strategy, Portfolio, watchlists, scanners, and the Strategy Guide. The menu also contains the five-minute price refresh toggle. This reference screenshot shows the menu expanded.

![Home with the expanded left menu, Stock Strategy shortcut, and scanner cards](ui/home.png)

### Home market data

#### Check new and upcoming listings

Home shows two NSE panels. **Newly listed · last 2 years** lists Mainboard and SME equities by the listing date in the exchange’s securities lists. **Upcoming listings** shows equity IPOs with a published listing date, along with open, forthcoming, or recently closed issues whose listing date is pending. A closed issue with a pending date appears for up to 14 days after issue close.

#### Check sector performance

The **Nifty 500 sector performance** panel on Home refreshes automatically every five minutes while the page is open. During the trading day it uses the NSE Nifty 500 live-equity snapshot, which supplies the latest available prices and comparable prior closes in one response. If current-session quotes are unavailable, it shows the last two completed closes. The panel shows the price basis and how many stocks have comparable prices. Quotes may be delayed. It averages each sector's stock returns with equal weight per stock and marks positive moves green and negative moves red. Each compact tile shows the sector name above a divider, with the percentage change and direction arrow below it. The boxes reorder from highest to lowest percentage change on every refresh. Click a sector to see each stock's percentage change and whether it rose, fell, or stayed flat. Click a stock in that list to open its price, volume, and RSI chart.

### Scanner and chart

A scanner displays matches and the price-history coverage. Click a result symbol or search **Chart symbol** by ticker or company name to load a chart automatically. The picker is still available when the scan has zero matches, provided the price history loaded.

The chart shows a right-side price scale, volume, and the RSI 9 panel. **Chart interval** switches between daily and weekly bars, and **Chart panel heights** resizes the price and RSI panels.

![Weekly Trend results with BAGMANE selected and its price, volume, and RSI chart](ui/scanner.png)

### Stock Strategy

Selecting a stock loads its latest model signal and daily chart. **Signals** shows the chart with RSI 14, the signal history, and the entry, stop, and target when a model position is open. **Backtest** shows the single-stock trade history, exit reasons, and return metrics.

![Stock Strategy showing the latest model signal and chart for BAGMANE](ui/stock-strategy.png)

### Reclaim backtest

Both Reclaim strategies have **Scanner** and **Backtest** tabs. Backtest lets you search for one stock or choose **All Nifty 500**. After submission, the comparison shows six rows covering 5-, 10-, and 20-session holding limits with and without a weekly confirmation requirement.

Single-stock results include a trade log. The universe view shows coverage, exclusions, equal-weighted net returns, pooled win rates, and trade counts.

![Oversold Reclaim universe backtest showing six holding-period and weekly-filter combinations](ui/reclaim-backtest.png)

## Refreshing the screenshots

1. Start the dashboard using the [README instructions](../README.md#start-the-dashboard).
2. Capture the four views at a desktop viewport. Wait for charts or backtest results to finish loading.
3. Replace the PNG files in [docs/ui](ui/) when a UI change affects the expected layout. Keep the filenames so the screenshots in this guide continue to render on GitHub.

## Project structure

```text
hilega-milega-scanner/
├── dashboard.py          # Streamlit pages, stock search, and charts
├── hm_scanner.py         # Data sources, indicators, scanners, and CLI
├── stock_strategy.py    # Single-stock signals and trade tracking
├── reclaim_backtest.py  # Single-stock and universe Reclaim backtests
├── portfolio.py         # Local holdings, paper trades, and realized performance
├── portfolio_view.py    # Portfolio dashboard and entry and exit forms
├── long_term_research.py # NSE quality and price-risk shortlist
├── zerodha_view.py       # Read-only Kite login, import, and valuation view
├── holdings_valuation.py # Market Desk quotes and estimated holdings value
├── integration_settings.py # Optional broker and AI settings
├── research_brief.py     # AI summaries of public stock research
├── requirements.txt     # Python dependencies
├── docs/
│   ├── zerodha.md       # Kite setup and holdings
│   ├── ai.md            # OpenAI setup and reviews
│   ├── strategies.md    # Scanner and paper-trading guide
│   ├── ui.md            # Developer UI guide
│   └── ui/              # Reference screenshots
└── README.md
```
