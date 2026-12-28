# Dashboard UI guide

This guide shows the expected desktop views for the Hilega Milega dashboard. The screenshots capture the running app with sample selections. Scan results, prices, and counts depend on the loaded data.

## How the interface is generated

[dashboard.py](../dashboard.py) builds the pages in Python with Streamlit. The left menu chooses which view to render. Streamlit widgets handle searches, tabs, and forms, and session state remembers the selected strategy and stock. Plotly renders the candlesticks, volume, RSI panels, and trade markers as interactive charts in the browser.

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

The Home page offers one shortcut to **Stock Strategy** and a card for each scanner. The ☰ menu opens the same destinations and contains the five-minute price refresh toggle. The screenshot shows the menu expanded.

![Home with the expanded left menu, Stock Strategy shortcut, and scanner cards](ui/home.png)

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
3. Replace the PNG files in [docs/ui](ui/) when a UI change affects the expected layout. Keep the filenames so the README and this guide continue to render on GitHub.
