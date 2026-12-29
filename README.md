# Market Desk

*NSE watchlists, charts, and backtests*

Market Desk is a local dashboard and command-line tool for screening NSE stocks. It brings strategy matches, interactive charts, and historical backtests together so you can inspect and compare trading rules across individual stocks or the Nifty 500.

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

Scans, charts, backtests, manual holdings, and paper trades use the existing local and public data sources. Zerodha holdings import and AI stock briefs are optional and use their own API keys.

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

Open [the local dashboard](http://127.0.0.1:8501). Use the ☰ menu to switch between scanners, **Stock Strategy**, **RSI Crossover Sweep**, and **Strategy Guide**. Home also links directly to the sweep and guide.

1. **Scan the market.** Select a strategy. Click a result or type a ticker or company name in **Chart symbol** to load a chart for a stock in that scanner's universe.
2. **Analyze one stock.** Open **Stock Strategy**, type a few letters, and select a suggestion to load its signals and chart. The model combines 20-session breakouts and breakdowns, 50/200-day price crosses, and RSI 14 crosses of 50.
3. **Backtest a Reclaim.** Open either Reclaim strategy's **Backtest** tab. Choose **Single stock** or **All Nifty 500**, set the cost per side, and run the backtest.
4. **Refresh and resize.** Use **Refresh prices** for a fresh download. Toggle **Refresh prices every 5 minutes** in the left menu for scanners and Stock Strategy Signals. Use **Chart panel heights** for independent price and RSI sizing, or the toolbar for zoom and fullscreen.

### Track a portfolio and paper trades

Open **Long-Term Holdings** directly from Home or the ☰ menu, or use its tab inside **Portfolio**. Enter a ticker or fund code, shares or units, and the average cost per unit in rupees. Pick an existing holding in the form to update its units or cost. The total cost basis shows how much you recorded as invested. **Long-Term Buy Research** shows up to six stocks from current Nifty500 Quality 50 members, one per industry, that are above their 200-day average. It ranks them by lower trailing volatility and displays historical drawdown. Use **Refresh shortlist** to rerun the screen. Click a stock to open its chart with the 200-day moving average and review the latest available quarterly revenue, net income, diluted EPS, and valuation. The review shows the reporting quarter, quote time when available, and source links. Each candidate has a **Buy / Wait / Avoid** screening status and its reasons. **Buy** requires a close above the 200-day average, positive quarterly net income, year-over-year growth in both revenue and diluted EPS, and a positive stock P/E at or below its sector median. Both ratios use the same dated NSE P/E report. The sector median excludes the stock itself and requires at least three other Nifty 500 stocks in the same sector with positive P/E. **Avoid** flags a close below the average or net income at or below zero. Other cases show **Wait**, including missing comparable figures.

In **Swing Paper Trades**, use **Log a paper entry** when you have the next session’s opening price for a signal from **5-Day RSI Paper-Test Scanner**. Enter the signal and entry dates, signal-day ATR 14, paper shares, and cost per side. The journal calculates the stop at **1.5 × ATR** below entry and the target at **0.25R** above entry. The setup uses RSI 9 in **0–30**, no weekly filter, and a five-session maximum. Use **Log a paper exit** to enter the exit date, fill price, and reason. When you log a time exit, count the entry session as day one.

For example, a **₹101** entry with **₹4 ATR** gives a **₹95** stop and **₹102.50** target. For 100 paper shares, an exit at that target earns **₹129.65 net** at 10 bps per side. The journal shows net P/L and win rate for closed trades. Maximum realized drawdown is the largest drop from a prior peak in end-of-day cumulative net P/L, starting at ₹0.

The dashboard saves manual holdings and paper trades in the local SQLite file `~/.market-desk/portfolio.sqlite3`. Copy that file to back up or move your records to another machine.

For broker holdings, see [Broker integrations](#broker-integrations).

### AI Stock Brief

Add an OpenAI API key under [AI Stock Brief credentials](#ai-stock-brief-credentials). Open **Long-Term Holdings → Long-Term Buy Research** and click a stock. **AI Stock Brief** summarizes the 200-day trend, latest reported quarter, valuation against sector peers, and gaps to investigate. The existing Buy / Wait / Avoid status comes from the rule-based screen. The AI receives only the selected stock's public research figures and screen checks. Requests use your OpenAI API account and may incur usage charges. See [OpenAI model pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini).

### Check new and upcoming listings

Home shows two NSE panels. **Newly listed · last 2 years** lists Mainboard and SME equities by the listing date in the exchange’s securities lists. **Upcoming listings** shows equity IPOs with a published listing date, along with open, forthcoming, or recently closed issues whose listing date is pending. A closed issue with a pending date appears for up to 14 days after issue close.

### Check sector performance

The **Nifty 500 sector performance** panel on Home refreshes automatically every five minutes while the page is open. During the trading day it uses the NSE Nifty 500 live-equity snapshot, which supplies the latest available prices and comparable prior closes in one response. If current-session quotes are unavailable, it shows the last two completed closes. The panel shows the price basis and how many stocks have comparable prices. Quotes may be delayed. It averages each sector's stock returns with equal weight per stock and marks positive moves green and negative moves red. Each compact tile shows the sector name above a divider, with the percentage change and direction arrow below it. The boxes reorder from highest to lowest percentage change on every refresh. Click a sector to see each stock's percentage change and whether it rose, fell, or stayed flat. Click a stock in that list to open its price, volume, and RSI chart.

### Check the morning watchlist

From **Home** or the ☰ menu, open **Morning Watchlist**. It shows up to five bullish breakouts and five bearish breakdowns across the Nifty 500. The ranking uses official NSE cash archives for the completed signal session. When a security changes share basis, the watchlist can use adjusted reference history that matches the current NSE price basis. A setup requires that close to be above the prior 20-session high or below the prior 20-session low, with volume higher than the prior 20-session average. The existing scanner minimum close and volume also apply. The list ranks setups by relative volume, then by distance beyond the price level.

Click **Refresh prices** or turn on **Refresh prices every 5 minutes** in the sidebar while the dashboard is open. The ranking uses the displayed completed signal session. On each refresh, **Status** shows whether the latest available price is above, at, or below the stock's breakout or breakdown level. The latest price uses the NSE close until a newer price is available from the quote feed. The price session is shown beside it, and data may be delayed. If fewer than five stocks qualify on either side, the list shows only the matches. Click a stock in either list to open its price, volume, and RSI chart. The price panel shades the buy or sell range and labels the target and invalidation levels from the same signal. Markers show the first reported daily bar after the signal that touches the range, reaches the target, or reaches invalidation. Hover to see the actual touch date on daily or weekly charts. If several levels were touched in one bar, their order is unknown.

The buy or sell range extends **0.5 × ATR 14** from the signal level in the direction of the setup. The invalidation level sits **1 × ATR** on the opposite side. The exit target is **2R** from the far edge of the range, where **1R** is the distance from that edge to invalidation. These are paper-trade references based on the completed signal bar. On each refresh, **Range status** shows whether the latest available price is inside or past the range, has moved back to the other side of it, or is at or beyond the target or invalidation level. The status is color-coded for quick scanning, including green inside a buy range and blue inside a sell range. It reflects the current snapshot. The bearish sell range can help review an existing long position, and the downside target tracks the move.

### Check a stock's RSI crossover

In **Stock Strategy**, open **RSI Crossover** below the stock picker and select an NSE stock. Adjust the inclusive RSI 9 range from its default of **0–30**. The view shows whether EMA 3 crossed above or below WMA 21 on the latest completed daily bar and marks past crossovers inside the selected range. Both moving averages use RSI 9 as their input. A bullish crossover within range is shown as a momentum watch.

Open **Backtest bullish crossover** to replay that stock's bullish signals in the selected RSI band. Compare 5-, 10-, and 20-session holding limits with and without completed weekly confirmation. This replay uses the same next-open entries, ATR stops, targets, and RSI exits as the Reclaim backtests. The summary and trade log update when you adjust the RSI band after a run.

Choose **All Nifty 500** in **RSI Crossover** and click **Run Nifty 500 backtest** to run the same comparison across current constituents. This scope uses the same RSI range and updates the six comparisons when the range changes after a run. It ranks the holding periods by equal-weighted net return, reports pooled trade counts and win rates, and lists stocks excluded for unusable history.

Both RSI Crossover backtest scopes let you adjust **Stop loss (× ATR)** and **Target (R)**. The default is **2 × ATR / 2R**, where **R** is the distance from entry to the initial stop. To compare the tighter target, leave the stop at **2**, set the target to **1.5**, and run the backtest. The dashboard compares both settings using the same history, RSI range, and costs.

#### Sweep stop and target settings

On **Home**, click **Open RSI Crossover Sweep**, or choose **RSI Crossover Sweep** from the ☰ menu. You can also reach the same backtest from **Stock Strategy → RSI Crossover → All Nifty 500 → Stop and target sweep**. Enter comma-separated stop distances in ATR multiples and target distances in multiples of initial risk (R). Choose one holding limit, a weekly filter, and the cost per side, then click **Run stop and target sweep**. The defaults test 42 combinations at 20 sessions with no weekly filter.

Click **Run all 6 sweeps** to test those same stop and target pairs at 5, 10, and 20 sessions, with and without weekly confirmation. The summary shows the highest qualifying win rate and its settings for each group, along with how many pairs passed both return checks. Groups with no qualifying pairs have blank winner values.

The sweep uses the current RSI 9 range and the same trade execution rules as the regular backtest. It keeps settings only when both equal-weighted net return and average net return per trade are positive after costs. It ranks those settings by pooled win rate, with higher equal-weighted net return breaking ties. Each result also shows trade count and average net return per trade.

### Choose a strategy

Open **Strategy Guide** from Home or the ☰ menu for a comparison of the scanners, when to check daily signals, and how to use the sweep before paper-testing. Use **RSI Crossover** for the EMA 3 / WMA 21 cross while RSI is still in your selected range. Use **Oversold Reclaim** when you want RSI to have already crossed above 30. Use **Hilega Milega RSI Reclaim** when you want RSI to have regained both averages above 50.

### Scan for the 5-day RSI paper-test setup

From **Home** or the ☰ menu, open **5-Day RSI Paper-Test Scanner** after **4 p.m. IST** and check the displayed signal session. The scanner checks all current Nifty 500 stocks for a bullish EMA 3 / WMA 21 crossover on RSI 9 with RSI between **0 and 30**, inclusive. The setup uses **no weekly filter**, a **5-trading-session maximum**, a **1.5 × signal-day ATR 14 stop**, and a **0.25R target**. Coverage details identify stocks whose data could not be checked for that session.

Before the following session's open is available, the paper entry, stop, and target are estimates based on the signal close. Log the signal, then click **Refresh paper-test scan** after the next open to update those levels with the opening price when available. If you already have an open paper trade in that stock, skip the new entry. Use the stop, target, and RSI exit rules below with the five-session limit, counting the entry session as day 1.

#### Worked example for the 5-day scanner

A sample stock closes at **₹100** with **RSI 9 at 28** and **ATR 14 at ₹4**. Its fast RSI average has crossed above the slow average, so it qualifies. The scanner estimates a **₹94 stop** and a **₹101.50 target** from that close. If it opens at **₹101** the next session, refresh to see the paper entry of **₹101**, the **₹95 stop**, and the **₹102.50 target**. The stop distance is **₹6** (1.5 × ATR), so **0.25R is ₹1.50** above entry. A target exit at ₹102.50 makes about **₹1.30 net per share** at 0.10% cost per side.

Open **Strategy Guide** in the dashboard for the full walkthrough and exit scenarios.

### Paper-test the bullish RSI crossover

Use a spreadsheet or a practice account to log simulated trades as new signals appear. The example below uses the regular single-stock backtest defaults. Keep the settings for your chosen setup fixed throughout the test. Use an **inclusive RSI 9 range of 0–30**, **no weekly filter**, a **20-trading-session maximum**, and **0.10% cost per side**. Track one open paper trade per stock.

1. **Check after 4 p.m. IST.** Open **Stock Strategy → RSI Crossover**, select an NSE stock, and click **Refresh prices**. Confirm that **Signal session** shows the completed session you are checking.
2. **Log the signal before the next open.** If the latest bar shows **Bullish momentum watch** and you have no open paper trade for that stock, record the ticker, signal date, RSI 9, and the signal day's ATR 14. Use the daily Wilder ATR 14 on the same price series. If there is no qualifying signal, skip the stock for that session.
3. **Record the next trading session's open as the simulated entry.** Set initial risk to **2 × signal-day ATR 14**. Put the stop one initial-risk distance below entry and the target two initial-risk distances above entry. With a **₹100** open and **₹2** ATR, record a **₹96 stop** and **₹108 target**.
4. **Check for an exit each session.** If RSI closed below both its EMA 3 and WMA 21 while the trade was open, exit at the next open. Otherwise, if the opening price gaps through the stop or target, use the opening price. If the daily high or low reaches either level, use that level. Count the stop first when the same daily bar touches both levels. Close any remaining trade at the end of the **20th trading session**, counting the entry session as day 1.
5. **Record the result.** Calculate net P/L per share as `exit × 0.999 − entry × 1.001`. Record the exit reason and track closed trade count, win rate, and average net return as more trades close.

| Ticker | Signal date | RSI 9 | ATR 14 | Entry date | Entry open | Stop | Target | Exit date | Exit price | Exit reason | Net P/L per share |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | | | | |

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

## Broker integrations

### Zerodha Kite · read-only holdings

Use **Kite Connect Personal (Free)** for this integration. Market Desk imports demat holdings and saves the last successful snapshot locally. The optional AI Stock Brief has its own credentials. [Zerodha plan details](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/what-are-the-charges-for-kite-apis)

1. Sign in to the [Kite Connect developer portal](https://developers.kite.trade/) and open **My Apps**. Create or open a Personal app for your Zerodha Client ID. Set the redirect URL to `http://127.0.0.1:8501/` and leave the optional postback URL blank. [Zerodha setup guide](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/how-do-i-sign-up-for-kite-connect)
2. Create the [private settings file](#private-settings-file). Add the app's API key and secret along with your brokerage Client ID.

   ```toml
   [zerodha]
   api_key = "your-kite-app-key"
   api_secret = "your-kite-app-secret"
   client_id = "your-zerodha-client-id"
   ```

3. Open **Portfolio → Zerodha Holdings → Sign in to Zerodha Kite**. Enter your brokerage login details on Kite and continue in the tab it returns to Market Desk.
4. Click **Import holdings** to save quantities, shares awaiting settlement (T1), and average buy prices. Reimport after your holdings change.

You can also supply the broker credentials via `ZERODHA_API_KEY`, `ZERODHA_API_SECRET`, and `ZERODHA_CLIENT_ID`. Environment variables override the corresponding file values.

Paid Kite Connect market data is optional for this workflow. To check Developer Credits, open **Available credits** on the [Kite developer Billing page](https://developers.kite.trade/billing).

#### Valuation and price refresh

Estimated total value and P/L use Market Desk prices and include T1 quantities. **Zerodha Holdings** checks prices every 30 minutes while the tab is open. **Refresh prices now** checks immediately. The price sources are NSE quotes, Yahoo Finance intraday bars, and NSE session closes for NSE holdings without an intraday quote.

| Price status | What the estimate uses |
| --- | --- |
| **Current** | A price within Market Desk's 45-minute freshness window during normal weekday sessions. The table shows its source and timestamp. |
| **Stale** | A price older than that window. The estimate includes it and flags the row. |
| **Missing** | No usable price. The estimate omits that holding and shows how many holdings it covers. |

Estimated P/L also excludes holdings with no positive average buy price. Expand **Kite figures at import** to see the original broker prices and P/L.

#### Holding charts and AI reviews

Click a holding in the valuation table to open its exchange-specific price, volume, and RSI chart. Its **AI Stock Brief** uses public price history, including the 20-session return and 200-day moving average when enough history is available.

For an analysis of your saved portfolio, expand **AI Portfolio Review** and choose **Share holdings and generate review**. This sends the displayed symbols, exchanges, quantities, average buy prices, market prices, and estimated value and P/L to OpenAI. The review summarizes concentration, unrealized P/L, and data gaps. Account identifiers, credentials, and tokens stay out of the request. Refreshing prices or opening a chart never shares your positions. Both AI features use the [OpenAI key in your private settings](#ai-stock-brief-credentials).

#### Saved snapshots and reconnecting

The snapshot stays in `~/.market-desk/portfolio.sqlite3` under your configured Client ID. It remains available when you disconnect or the Kite session expires. **Disconnect** clears the Kite token for that dashboard session. Sign in again to import a new snapshot. Market Desk uses Kite for authentication and holdings retrieval.

## Dashboard UI

The interface is generated from Python in [dashboard.py](dashboard.py) using Streamlit, with Plotly for interactive charts. The [developer UI guide](docs/ui.md) maps the pages to their code and shows the expected Home, scanner, Stock Strategy, and Reclaim backtest views.

![Hilega Milega dashboard Home with strategy shortcuts and an expanded sidebar](docs/ui/home.png)

## Backtest assumptions

- **Stock Strategy** uses completed daily closes. Its long-only model uses the signal close as the reference entry, a stop two ATRs below entry, and a target twice the initial risk above entry. A close at the stop or target, below the 50-day SMA, or on a bearish pattern triggers an exit. The backtest shows gross closed-trade P/L, win rate, and compounded return, with open trades shown separately.
- **Reclaim backtests** compare 5-, 10-, and 20-session holding limits, with and without a weekly confirmation requirement. Entries use the next open. Stops and targets use daily highs and lows, opening gaps fill at the open, and a bar touching both levels counts as a stop. An RSI close below both averages exits at the next open. The replay applies the cost you enter to both sides and reports net returns on closed trades.
- **All Nifty 500** ranks periods by the average of each eligible stock's compounded closed-trade return, with equal starting weights. Stocks with zero closed trades contribute 0%. The comparison uses the current constituent list over up to three years of available daily history.

## Configuration

### Private settings file

Create `~/.market-desk/integrations.toml` on macOS or `$HOME\.market-desk\integrations.toml` in Windows PowerShell. Create the `.market-desk` folder first if needed. Keep this file outside the repository and accessible only to your user account. On macOS, run `chmod 600 ~/.market-desk/integrations.toml`. Add the sections for the integrations you use.

### AI Stock Brief credentials

The same OpenAI API key enables **AI Stock Brief** and **AI Portfolio Review**. Create a key for your project on the [OpenAI Platform API Keys page](https://platform.openai.com/api-keys). Check that the organization the project belongs to has API credits or billing configured. OpenAI API usage is billed separately from ChatGPT. [OpenAI API setup guide](https://developers.openai.com/api/docs/quickstart)

#### macOS Terminal

Open or create the private settings file in your Mac home folder. These commands preserve your existing file and any saved Zerodha settings.

```sh
mkdir -p -m 700 "$HOME/.market-desk"
(umask 077; touch "$HOME/.market-desk/integrations.toml")
chmod 600 "$HOME/.market-desk/integrations.toml"
open -e "$HOME/.market-desk/integrations.toml"
```

#### Windows PowerShell

Open or create the file at `%USERPROFILE%\.market-desk\integrations.toml`. These commands open the existing file if you already use Zerodha.

```powershell
$marketDeskDir = Join-Path $env:USERPROFILE '.market-desk'
$marketDeskSettings = Join-Path $marketDeskDir 'integrations.toml'
New-Item -ItemType Directory -Path $marketDeskDir -Force | Out-Null
if (-not (Test-Path -LiteralPath $marketDeskSettings)) {
    New-Item -ItemType File -Path $marketDeskSettings | Out-Null
}
notepad.exe $marketDeskSettings
```

#### Add the OpenAI section

Append this block below any existing `[zerodha]` section, or update the existing `[openai]` section if you already have one. Replace the placeholder inside the quotes and save the file. Use UTF-8 without a byte order mark if your editor offers an encoding choice.

```toml
[openai]
api_key = "your-openai-api-key"
# model = "gpt-5.4-mini"
```

The model line is optional. Market Desk uses `gpt-5.4-mini` by default. The `OPENAI_API_KEY` and `OPENAI_MODEL` process environment variables override the corresponding file values if set. Keep the key in your private settings file, outside Git.

#### Test the AI features

1. Reload [Market Desk](http://127.0.0.1:8501/). If you need to start it, use the [dashboard launch commands](#start-the-dashboard) for your operating system.
2. To test the key with public data, click a stock in **Long-Term Holdings → Long-Term Buy Research** or select a holding in **Portfolio → Zerodha Holdings**. Look for the **AI Stock Brief**.
3. To test the review with your own holdings, open **Portfolio → Zerodha Holdings**. If you have no saved holdings snapshot, sign in to Kite and click **Import holdings**. A saved snapshot also works.
4. Expand **AI Portfolio Review** and click **Share holdings and generate review**. This sends the displayed holding symbols, quantities, average buy prices, market prices, and estimated value and P/L to OpenAI. A successful review shows concentration, estimated P/L, and price coverage or data gaps.

If Market Desk still asks for a key, check the filename, section name, and quotes around the key. If the review is unavailable after the key is detected, check [OpenAI API billing](https://platform.openai.com/settings/organization/billing/overview) and confirm the configured model is available to your project.

### Scanner settings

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
├── portfolio.py         # Local holdings, paper trades, and realized performance
├── portfolio_view.py    # Portfolio dashboard and entry and exit forms
├── long_term_research.py # NSE quality and price-risk shortlist
├── zerodha_view.py       # Read-only Kite login, import, and valuation view
├── holdings_valuation.py # Market Desk quotes and estimated holdings value
├── integration_settings.py # Optional broker and AI settings
├── research_brief.py     # AI summaries of public stock research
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
