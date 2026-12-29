# Strategies and paper trading

[Market Desk quick start](../README.md#start-the-dashboard)

## Table of contents

- [Choose a strategy](#choose-a-strategy)
- [Features and strategy rules](#features-and-strategy-rules)
- [Check the morning watchlist](#check-the-morning-watchlist)
- [Check a stock's RSI crossover](#check-a-stocks-rsi-crossover)
- [Scan for the 5-day RSI paper-test setup](#scan-for-the-5-day-rsi-paper-test-setup)
- [Paper-test the bullish RSI crossover](#paper-test-the-bullish-rsi-crossover)
- [Track a portfolio and paper trades](#track-a-portfolio-and-paper-trades)
- [Backtest assumptions](#backtest-assumptions)
- [Run the command-line scanner](#run-the-command-line-scanner)
- [Scanner settings](#scanner-settings)

## Choose a strategy

Open **Strategy Guide** from Home or the ☰ menu for a comparison of the scanners, when to check daily signals, and how to use the sweep before paper-testing. Use **RSI Crossover** for the EMA 3 / WMA 21 cross while RSI is still in your selected range. Use **Oversold Reclaim** when you want RSI to have already crossed above 30. Use **Hilega Milega RSI Reclaim** when you want RSI to have regained both averages above 50.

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

## Check the morning watchlist

From **Home** or the ☰ menu, open **Morning Watchlist**. It shows up to five bullish breakouts and five bearish breakdowns across the Nifty 500. The ranking uses official NSE cash archives for the completed signal session. When a security changes share basis, the watchlist can use adjusted reference history that matches the current NSE price basis. A setup requires that close to be above the prior 20-session high or below the prior 20-session low, with volume higher than the prior 20-session average. The existing scanner minimum close and volume also apply. The list ranks setups by relative volume, then by distance beyond the price level.

Click **Refresh prices** or turn on **Refresh prices every 5 minutes** in the sidebar while the dashboard is open. The ranking uses the displayed completed signal session. On each refresh, **Status** shows whether the latest available price is above, at, or below the stock's breakout or breakdown level. The latest price uses the NSE close until a newer price is available from the quote feed. The price session is shown beside it, and data may be delayed. If fewer than five stocks qualify on either side, the list shows only the matches. Click a stock in either list to open its price, volume, and RSI chart. The price panel shades the buy or sell range and labels the target and invalidation levels from the same signal. Markers show the first reported daily bar after the signal that touches the range, reaches the target, or reaches invalidation. Hover to see the actual touch date on daily or weekly charts. If several levels were touched in one bar, their order is unknown.

The buy or sell range extends **0.5 × ATR 14** from the signal level in the direction of the setup. The invalidation level sits **1 × ATR** on the opposite side. The exit target is **2R** from the far edge of the range, where **1R** is the distance from that edge to invalidation. These are paper-trade references based on the completed signal bar. On each refresh, **Range status** shows whether the latest available price is inside or past the range, has moved back to the other side of it, or is at or beyond the target or invalidation level. The status is color-coded for quick scanning, including green inside a buy range and blue inside a sell range. It reflects the current snapshot. The bearish sell range can help review an existing long position, and the downside target tracks the move.

## Check a stock's RSI crossover

In **Stock Strategy**, open **RSI Crossover** below the stock picker and select an NSE stock. Adjust the inclusive RSI 9 range from its default of **0–30**. The view shows whether EMA 3 crossed above or below WMA 21 on the latest completed daily bar and marks past crossovers inside the selected range. Both moving averages use RSI 9 as their input. A bullish crossover within range is shown as a momentum watch.

Open **Backtest bullish crossover** to replay that stock's bullish signals in the selected RSI band. Compare 5-, 10-, and 20-session holding limits with and without completed weekly confirmation. This replay uses the same next-open entries, ATR stops, targets, and RSI exits as the Reclaim backtests. The summary and trade log update when you adjust the RSI band after a run.

Choose **All Nifty 500** in **RSI Crossover** and click **Run Nifty 500 backtest** to run the same comparison across current constituents. This scope uses the same RSI range and updates the six comparisons when the range changes after a run. It ranks the holding periods by equal-weighted net return, reports pooled trade counts and win rates, and lists stocks excluded for unusable history.

Both RSI Crossover backtest scopes let you adjust **Stop loss (× ATR)** and **Target (R)**. The default is **2 × ATR / 2R**, where **R** is the distance from entry to the initial stop. To compare the tighter target, leave the stop at **2**, set the target to **1.5**, and run the backtest. The dashboard compares both settings using the same history, RSI range, and costs.

### Sweep stop and target settings

On **Home**, click **Open RSI Crossover Sweep**, or choose **RSI Crossover Sweep** from the ☰ menu. You can also reach the same backtest from **Stock Strategy → RSI Crossover → All Nifty 500 → Stop and target sweep**. Enter comma-separated stop distances in ATR multiples and target distances in multiples of initial risk (R). Choose one holding limit, a weekly filter, and the cost per side, then click **Run stop and target sweep**. The defaults test 42 combinations at 20 sessions with no weekly filter.

Click **Run all 6 sweeps** to test those same stop and target pairs at 5, 10, and 20 sessions, with and without weekly confirmation. The summary shows the highest qualifying win rate and its settings for each group, along with how many pairs passed both return checks. Groups with no qualifying pairs have blank winner values.

The sweep uses the current RSI 9 range and the same trade execution rules as the regular backtest. It keeps settings only when both equal-weighted net return and average net return per trade are positive after costs. It ranks those settings by pooled win rate, with higher equal-weighted net return breaking ties. Each result also shows trade count and average net return per trade.

## Scan for the 5-day RSI paper-test setup

From **Home** or the ☰ menu, open **5-Day RSI Paper-Test Scanner** after **4 p.m. IST** and check the displayed signal session. The scanner checks all current Nifty 500 stocks for a bullish EMA 3 / WMA 21 crossover on RSI 9 with RSI between **0 and 30**, inclusive. The setup uses **no weekly filter**, a **5-trading-session maximum**, a **1.5 × signal-day ATR 14 stop**, and a **0.25R target**. Coverage details identify stocks whose data could not be checked for that session.

Before the following session's open is available, the paper entry, stop, and target are estimates based on the signal close. Log the signal, then click **Refresh paper-test scan** after the next open to update those levels with the opening price when available. If you already have an open paper trade in that stock, skip the new entry. Use the stop, target, and RSI exit rules below with the five-session limit, counting the entry session as day 1.

### Worked example for the 5-day scanner

A sample stock closes at **₹100** with **RSI 9 at 28** and **ATR 14 at ₹4**. Its fast RSI average has crossed above the slow average, so it qualifies. The scanner estimates a **₹94 stop** and a **₹101.50 target** from that close. If it opens at **₹101** the next session, refresh to see the paper entry of **₹101**, the **₹95 stop**, and the **₹102.50 target**. The stop distance is **₹6** (1.5 × ATR), so **0.25R is ₹1.50** above entry. A target exit at ₹102.50 makes about **₹1.30 net per share** at 0.10% cost per side.

Open **Strategy Guide** in the dashboard for the full walkthrough and exit scenarios.

## Paper-test the bullish RSI crossover

Use a spreadsheet or a practice account to log simulated trades as new signals appear. The example below uses the regular single-stock backtest defaults. Keep the settings for your chosen setup fixed throughout the test. Use an **inclusive RSI 9 range of 0–30**, **no weekly filter**, a **20-trading-session maximum**, and **0.10% cost per side**. Track one open paper trade per stock.

1. **Check after 4 p.m. IST.** Open **Stock Strategy → RSI Crossover**, select an NSE stock, and click **Refresh prices**. Confirm that **Signal session** shows the completed session you are checking.
2. **Log the signal before the next open.** If the latest bar shows **Bullish momentum watch** and you have no open paper trade for that stock, record the ticker, signal date, RSI 9, and the signal day's ATR 14. Use the daily Wilder ATR 14 on the same price series. If there is no qualifying signal, skip the stock for that session.
3. **Record the next trading session's open as the simulated entry.** Set initial risk to **2 × signal-day ATR 14**. Put the stop one initial-risk distance below entry and the target two initial-risk distances above entry. With a **₹100** open and **₹2** ATR, record a **₹96 stop** and **₹108 target**.
4. **Check for an exit each session.** If RSI closed below both its EMA 3 and WMA 21 while the trade was open, exit at the next open. Otherwise, if the opening price gaps through the stop or target, use the opening price. If the daily high or low reaches either level, use that level. Count the stop first when the same daily bar touches both levels. Close any remaining trade at the end of the **20th trading session**, counting the entry session as day 1.
5. **Record the result.** Calculate net P/L per share as `exit × 0.999 − entry × 1.001`. Record the exit reason and track closed trade count, win rate, and average net return as more trades close.

| Ticker | Signal date | RSI 9 | ATR 14 | Entry date | Entry open | Stop | Target | Exit date | Exit price | Exit reason | Net P/L per share |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | | | | |

## Track a portfolio and paper trades

Open **Long-Term Holdings** directly from Home or the ☰ menu, or use its tab inside **Portfolio**. Enter a ticker or fund code, shares or units, and the average cost per unit in rupees. Pick an existing holding in the form to update its units or cost. The total cost basis shows how much you recorded as invested. **Long-Term Buy Research** shows up to six stocks from current Nifty500 Quality 50 members, one per industry, that are above their 200-day average. It ranks them by lower trailing volatility and displays historical drawdown. Use **Refresh shortlist** to rerun the screen. Click a stock to open its chart with the 200-day moving average and review the latest available quarterly revenue, net income, diluted EPS, and valuation. The review shows the reporting quarter, quote time when available, and source links. Each candidate has a **Buy / Wait / Avoid** screening status and its reasons. **Buy** requires a close above the 200-day average, positive quarterly net income, year-over-year growth in both revenue and diluted EPS, and a positive stock P/E at or below its sector median. Both ratios use the same dated NSE P/E report. The sector median excludes the stock itself and requires at least three other Nifty 500 stocks in the same sector with positive P/E. **Avoid** flags a close below the average or net income at or below zero. Other cases show **Wait**, including missing comparable figures.

In **Swing Paper Trades**, use **Log a paper entry** when you have the next session’s opening price for a signal from **5-Day RSI Paper-Test Scanner**. Enter the signal and entry dates, signal-day ATR 14, paper shares, and cost per side. The journal calculates the stop at **1.5 × ATR** below entry and the target at **0.25R** above entry. The setup uses RSI 9 in **0–30**, no weekly filter, and a five-session maximum. Use **Log a paper exit** to enter the exit date, fill price, and reason. When you log a time exit, count the entry session as day one.

For example, a **₹101** entry with **₹4 ATR** gives a **₹95** stop and **₹102.50** target. For 100 paper shares, an exit at that target earns **₹129.65 net** at 10 bps per side. The journal shows net P/L and win rate for closed trades. Maximum realized drawdown is the largest drop from a prior peak in end-of-day cumulative net P/L, starting at ₹0.

The dashboard saves manual holdings and paper trades in the local SQLite file `~/.market-desk/portfolio.sqlite3`. Copy that file to back up or move your records to another machine.

For broker holdings, see [Zerodha holdings](zerodha.md).

## Backtest assumptions

- **Stock Strategy** uses completed daily closes. Its long-only model uses the signal close as the reference entry, a stop two ATRs below entry, and a target twice the initial risk above entry. A close at the stop or target, below the 50-day SMA, or on a bearish pattern triggers an exit. The backtest shows gross closed-trade P/L, win rate, and compounded return, with open trades shown separately.
- **Reclaim backtests** compare 5-, 10-, and 20-session holding limits, with and without a weekly confirmation requirement. Entries use the next open. Stops and targets use daily highs and lows, opening gaps fill at the open, and a bar touching both levels counts as a stop. An RSI close below both averages exits at the next open. The replay applies the cost you enter to both sides and reports net returns on closed trades.
- **All Nifty 500** ranks periods by the average of each eligible stock's compounded closed-trade return, with equal starting weights. Stocks with zero closed trades contribute 0%. The comparison uses the current constituent list over up to three years of available daily history.

## Run the command-line scanner

**macOS Terminal**

```sh
.venv/bin/python hm_scanner.py
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe hm_scanner.py
```

The CLI runs **Daily + Weekly** and prints data coverage plus matching symbols, closing prices, daily RSI and its averages, and weekly RSI.

## Scanner settings

| Setting | Location | Default |
| --- | --- | --- |
| Scan universe | `SCAN_UNIVERSE` in `hm_scanner.py` | `NIFTY500`; use `ALL_NSE` for eligible NSE equity listings |
| Minimum closing price, daily volume, and history | `MIN_PRICE`, `MIN_VOLUME`, and `MIN_SESSIONS` in `hm_scanner.py` | ₹50, 500,000, and 150 sessions |
| Automatic refresh interval | `PRICE_REFRESH_SECONDS` in `dashboard.py` | 300 seconds |
| Stock and Reclaim backtest lookback | `STOCK_HISTORY_YEARS` in `dashboard.py` | 3 years, subject to data availability |
| Stop distance and target | `STOP_ATR_MULTIPLE` and `TARGET_R_MULTIPLE` in `stock_strategy.py` | 2 × ATR 14 and 2 × initial risk |
| Reclaim backtest cost | **Cost per side (bps)** in the dashboard | 10 basis points, or 0.10% per side |
