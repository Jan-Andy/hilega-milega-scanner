# Hilega Milega Scanner

Hilega Milega Scanner is a local dashboard and command-line tool for screening NSE stocks. It brings strategy matches, interactive charts, and historical backtests together so you can inspect and compare trading rules across individual stocks or the Nifty 500.

## Features and strategy rules

- Screen the Nifty 500 by default or switch the scanner to eligible NSE equity listings.
- Search by ticker or company name. Select a match to open a candlestick chart with volume and RSI, or click a symbol in the scan results.
- Inspect RSI guides at 30, 50, and 70 and markers for crosses back above 30 or below 70. Resize the price and RSI panels independently.
- Run single-stock backtests or compare both Reclaim strategies across the current Nifty 500.
- Refresh market data on demand or every five minutes while an active scanner or the Stock Strategy Signals page is open.

The moving averages in the Hilega Milega rules are calculated from RSI 9.

| Scanner | Signal |
| --- | --- |
| **Daily Crossover** | Daily RSI's EMA 3 crosses above its WMA 21, RSI 9 is above 50, and price closes above its five-session average. |
| **Daily + Weekly** | Applies the daily crossover and requires weekly RSI 9 above 50 with its EMA 3 above its WMA 21. |
| **Hilega Milega RSI Reclaim** | On a completed daily bar, RSI 9 moves above both its EMA 3 and WMA 21 and closes strictly above 50. |
| **Oversold Reclaim** | On a completed daily bar, RSI 9 crosses back above 30 and finishes below 50, above both its EMA 3 and WMA 21. |
| **Weekly Trend** | Weekly RSI 9 exceeds 50 and its EMA 3 is above its WMA 21. |
| **Breakout** | The latest close exceeds the prior 20-session high, with volume above the prior 20-session average. |
| **50/200-Day Crossover** | Flags fresh bullish and bearish crosses of the 50-day price SMA through the 200-day SMA. Requires 201 sessions to compare the latest and previous values. |

Both Reclaim scanners report weekly confirmation separately. Confirmation uses the most recent completed Friday-ending bar available on the signal date.

## Prerequisites and tech stack

- **Python 3.11 or later**, Git, a browser, and internet access for market data.
- **Streamlit** for the local dashboard and **Plotly** for charts.
- **pandas** and **NumPy** for indicator calculations, **yfinance** for Yahoo Finance history, and **Requests** for NSE downloads.
- **NSE Indices** provides Nifty 500 constituents. The app uses NSE listings for stock-name search and falls back to NSE historical data when Yahoo Finance returns no history.

The app uses public data endpoints and runs without API keys, environment variables, or an `.env` file.

## Installation and setup

Use the commands for your operating system. If you already have the repository, switch to its folder and start with the virtual environment command.

### macOS Terminal

Check `python3 --version` for Python 3.11 or later. If macOS supplies an older version, use a newer installed interpreter such as Homebrew's `python3`.

```sh
git clone https://github.com/Jan-Andy/hilega-milega-scanner.git
cd hilega-milega-scanner
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

### Windows PowerShell

Check `py --version` for Python 3.11 or later. If your installation provides `python` instead of `py`, use `python` for the version check and the virtual environment command.

```powershell
git clone https://github.com/Jan-Andy/hilega-milega-scanner.git
Set-Location hilega-milega-scanner
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Both setups run the virtual environment's Python directly.

## Usage

### Start the dashboard

**macOS Terminal**

```sh
.venv/bin/python -m streamlit run dashboard.py --server.address 127.0.0.1
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1
```

Open [the local dashboard](http://127.0.0.1:8501). Use the ☰ menu to switch between scanners and **Stock Strategy**.

1. **Scan the market.** Select a strategy. Click a result or type a ticker or company name in **Chart symbol** to load a chart for a stock in that scanner's universe.
2. **Analyze one stock.** Open **Stock Strategy**, type a few letters, and select a suggestion to load its signals and chart. The model combines 20-session breakouts and breakdowns, 50/200-day price crosses, and RSI 14 crosses of 50.
3. **Backtest a Reclaim.** Open either Reclaim strategy's **Backtest** tab. Choose **Single stock** or **All Nifty 500**, set the cost per side, and run the backtest.
4. **Refresh and resize.** Use **Refresh prices** for a fresh download. Toggle **Refresh prices every 5 minutes** in the left menu for scanners and Stock Strategy Signals. Use **Chart panel heights** for independent price and RSI sizing, or the toolbar for zoom and fullscreen.

### Run the command-line scanner

**macOS Terminal**

```sh
.venv/bin/python hm_scanner.py
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe hm_scanner.py
```

The CLI runs **Daily + Weekly** and prints data coverage plus matching symbols, closing prices, daily RSI and its averages, and weekly RSI.

## Dashboard UI

The interface is generated from Python in [dashboard.py](dashboard.py) using Streamlit, with Plotly for interactive charts. The [developer UI guide](docs/ui.md) maps the pages to their code and shows the expected Home, scanner, Stock Strategy, and Reclaim backtest views.

![Hilega Milega dashboard Home with strategy shortcuts and an expanded sidebar](docs/ui/home.png)

## Backtest assumptions

- **Stock Strategy** uses completed daily closes. Its long-only model uses the signal close as the reference entry, a stop two ATRs below entry, and a target twice the initial risk above entry. A close at the stop or target, below the 50-day SMA, or on a bearish pattern triggers an exit. The backtest shows gross closed-trade P/L, win rate, and compounded return, with open trades shown separately.
- **Reclaim backtests** compare 5-, 10-, and 20-session holding limits, with and without a weekly confirmation requirement. Entries use the next open. Stops and targets use daily highs and lows, opening gaps fill at the open, and a bar touching both levels counts as a stop. An RSI close below both averages exits at the next open. The replay applies the cost you enter to both sides and reports net returns on closed trades.
- **All Nifty 500** ranks periods by the average of each eligible stock's compounded closed-trade return, with equal starting weights. Stocks with zero closed trades contribute 0%. The comparison uses the current constituent list over up to three years of available daily history.

## Configuration

| Setting | Location | Default |
| --- | --- | --- |
| Scan universe | `SCAN_UNIVERSE` in `hm_scanner.py` | `NIFTY500`; use `ALL_NSE` for eligible NSE equity listings |
| Minimum closing price, daily volume, and history | `MIN_PRICE`, `MIN_VOLUME`, and `MIN_SESSIONS` in `hm_scanner.py` | ₹50, 500,000, and 150 sessions |
| Automatic refresh interval | `PRICE_REFRESH_SECONDS` in `dashboard.py` | 300 seconds |
| Stock and Reclaim backtest lookback | `STOCK_HISTORY_YEARS` in `dashboard.py` | 3 years, subject to data availability |
| Stop distance and target | `STOP_ATR_MULTIPLE` and `TARGET_R_MULTIPLE` in `stock_strategy.py` | 2 × ATR 14 and 2 × initial risk |
| Reclaim backtest cost | **Cost per side (bps)** in the dashboard | 10 basis points, or 0.10% per side |

## Project structure

```text
hilega-milega-scanner/
├── dashboard.py          # Streamlit pages, stock search, and charts
├── hm_scanner.py         # Data sources, indicators, scanners, and CLI
├── stock_strategy.py    # Single-stock signals and trade tracking
├── reclaim_backtest.py  # Single-stock and universe Reclaim backtests
├── requirements.txt     # Python dependencies
├── docs/
│   ├── ui.md            # Developer UI guide
│   └── ui/              # Reference screenshots
└── README.md
```

## Disclaimer

For research and educational use. Signals and backtests use historical market data and simulated execution assumptions. Results are sensitive to data coverage, costs, and the rules chosen for the simulation.

## License

License terms are unspecified in this checkout.
