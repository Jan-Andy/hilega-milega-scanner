# Strategies and paper trading

[Market Desk quick start](../README.md#start-the-dashboard)

## Table of contents

- [15-minute swing alerts and Telegram](swing-alerts.md)
- [Watch an intraday breakout](#watch-an-intraday-breakout)
- [Scan all strategies](#scan-all-strategies)
- [Weekly Swing Backtest](#weekly-swing-backtest)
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

## Watch an intraday breakout

Open **Strategies → Intraday Breakout Watch**, select an NSE symbol, and enter
the level to watch. For example, with HINDCOPPER at a level of ₹382.90, the
proximity alert appears in the 1% band immediately below that level.

The watch evaluates 5-minute and 15-minute candles separately. A confirmation
requires a completed close strictly above the level and volume greater than
the average of the previous 20 completed candles of the same length. A gap in
the 5-minute feed can leave a 15-minute candle unconfirmed. The table records
the first confirmation for each timeframe in the current session. Use **Price
refresh** in the menu for 5- or 15-minute automatic checks while the page is open.

The watch uses timestamped NSE quotes where available for the proximity alert.
Yahoo Finance supplies the intraday candles. When an NSE quote is missing,
the alert uses the latest completed 5-minute close for that session.

## Scan all strategies

**Top 2 trade setups** runs automatically on Home. The two highest-ranked
stocks can be Buy or Sell setups. The shortlist uses the grouped market
scanners and the latest daily and completed-week chart patterns with a 2×
volume filter for the chart patterns. Weekly chart patterns count while the
daily close holds beyond their confirmation level. A stock with opposing
signals is skipped. Daily and weekly copies of the same chart pattern count
once, and chart range breaks share their family with the regular breakout
or breakdown. Home displays stocks inside their planned entry range first
among the two selected setups.

On desktop, use the grouped sidebar to switch views or set **Price
refresh** to **Every 5 minutes** or **Every 15 minutes**. Choose **Hide
sidebar** for more chart space and **Show sidebar** in the header to restore
it. On mobile, open **Menu** in the header for the same controls. The setting
applies while a supported page is open. For Chart Pattern Scanner,
run a scan once to start refreshing those settings automatically.

Signal timestamps refer to completed candles and use the regular NSE cash
close at 15:30 IST. The app uses its existing 16:00 IST cutoff to accept the
current daily candle. The NSE price and quote time columns show today's
latest available exchange snapshot for Nifty 500 stocks. Blank quote fields
mean no usable timestamped quote. A new quote does not create a new signal.

Each card calculates a **planned entry range, stop loss, and target** from
the completed-session snapshot when Home opens or refreshes. The plan uses
the 20-session break level when that rule matched, otherwise the closest
confirmed chart level or the signal close. The entry range extends **0.5 ×
daily ATR 14** from the reference in the trade direction. The stop sits
**1 × ATR** on the opposite side, and the target is **2R** from the far edge
of the entry range. Here, **R** is the distance between that edge and the
stop. **Latest price** uses a newer same-day NSE quote when available and
shows its timestamp. The completed close is the fallback. A color-coded
status compares the displayed price with the plan: green inside a buy range
or at the target, blue inside a sell range, orange past the entry, and red
at the stop. This compares the current price snapshot with the levels.

The Home sector chart uses a shared zero line and shows up to five rising
and five falling sectors by default. Turn on **Show all sectors** for the
full list. Select a bar or use **Inspect sector** to see its stocks and open
a stock chart.

Each card links to the stock chart and checks Yahoo Finance headlines and
official NSE company filings from the last seven days. The card shows source
links, publication dates, and positive or negative wording cues alongside
the ranking. It also shows when a feed is unavailable or has no recent
matching items.

On **Home → Scan the market**, click **Scan All Strategies**. Market Desk runs the market scanners and the 5-day paper-test scanner on one Nifty 500 price snapshot. It shows the signal session, coverage, and all matches grouped by strategy. When a price history ends early, the scan can fill recent bars from the official NSE archive if the listed series and last overlapping close match. The bearish **20-Day Breakdown** group checks for a close below the prior 20-session low with volume above the prior 20-session average.

The **Top 10 buy setups** and **Top 10 sell setups** each show up to ten distinct stocks. Ranking uses the number of matching signal families, then signal-session volume relative to the previous 20 sessions. **Daily Crossover** and **Daily + Weekly** count as one family. **Weekly Trend** appears in the groups as context. If a stock has both bullish and bearish signals, it appears in the groups and is excluded from the ranked lists.

### Backtest the Top 10 lists

On **Home → Scan the market**, open **Backtest Top 10 Buy and Top 10 Sell** and click **Run Top 10 Backtest**. Each completed signal session rebuilds both shortlists with the same signal families, relative-volume tie-break, and mixed-signal exclusion. Weekly confirmation uses completed Friday-ending bars. The replay uses the current Nifty 500 constituent list and available historical bars. For dates with sparse vendor coverage, it can use NSE archive bars when the listed series and prior close match.

Defaults are **60 signal sessions**, **10 sessions maximum per trade**, **2 × signal-day ATR 14** for the stop, **2R** for the target, **₹10,000 per trade**, and **10 bps per side**. You can change all six settings. Trades enter at the next market session’s open. Opening gaps fill at the open. When one bar touches both levels, the stop takes priority. The entry session counts as day one. Buys replay as longs and sells as simulated shorts. Each side allows one open trade per stock.

The results show **closed trades, win rate, and net P/L after entry and exit costs** for each side. A win is a closed trade with positive net P/L. Open trades and trades with missing exit data are shown separately. Net P/L sums independent positions sized in whole shares at the selected budget. This simulation has no shared capital limit or short borrowing costs. Use **Show closed trade log** to inspect the fills.

The **Cost sensitivity** table applies **10, 15, and 20 bps per side** to the same closed trades. The break-even cost is gross P/L divided by combined entry and exit turnover, expressed in bps per side. It shows a dash when there are no closed trades or gross P/L is negative even at zero cost.

#### Sweep stops, targets, and holding periods

In the same panel, select **Stop, target and holding sweep** and click **Run Top 10 Sweep**. The defaults test **120 settings per side** by combining stops of 0.5, 1, 1.5, 2 and 3 × ATR, targets of 0.25, 0.5, 0.75, 1, 1.5 and 2R, and holding periods of 3, 5, 10 and 20 trading sessions. The sweep reuses the same historical shortlists for every combination.

A setting qualifies if its closed trades produce positive net P/L after entry and exit costs. For each side, Market Desk ranks qualifying settings by win rate, then net P/L, then closed-trade count. Use **Show all profitable settings** to see the rest of the ranked results. Treat these rankings as results for the selected sample.

| Field | Meaning |
| --- | --- |
| Signal session | The completed trading day that produced the ranked list. A trade enters at the following session’s open. |
| ATR 14 | Average True Range over 14 sessions. It measures typical price movement, including gaps from the previous close. |
| Stop (× ATR 14) | With an entry of ₹100 and ATR of ₹4, a 1.5× stop is ₹6 away. A buy stops at ₹94 and a simulated short stops at ₹106. |
| Target (R) | R is the entry-to-stop distance. In the same example, a 0.5R target is ₹3 away, at ₹103 for the buy or ₹97 for the short. |
| Max holding sessions | The time limit in trading days, with the entry session counted as day one. |
| Budget per trade | The entry notional used to size whole shares for each simulated trade. |
| Cost per side | 10 basis points means 0.10% of the entry value plus 0.10% of the exit value. |

**Signal families** are the entry rules counted in the ranking. Daily Crossover and Daily + Weekly share one family. The two Reclaims, 50/200-Day Crossover, the 20-day price break, and the 5-day paper-test crossover each contribute their own family when they match. Weekly Trend provides context and adds no ranking points.

## Weekly Swing Backtest

Open **Weekly Swing Backtest** from the side menu or **Home → Scan the market**. It ranks the Top 10 Buy candidates on the last trading close of each completed week, using the same signal families and relative-volume ranking as the combined scan. A qualifying trade buys at the next market open and sells only at its stop or target. Opening gaps fill at the open. When the same daily bar reaches both levels, the simulation counts the stop first. Positions can stay open for several weeks.

The defaults use **26 training weeks** followed by **13 validation weeks**, **₹33,000 per trade**, a **2 × signal-day ATR 14 stop**, a **2R target**, and **15 bps per side**. Validation begins with an empty position book and uses the same settings as training. A training signal whose next open falls in validation is skipped. The comparison uses the current Nifty 500 constituent list.

Each period reports **closed trades, win rate, and realized net P/L after costs**. Positions still open at the period boundary are valued separately at the last available close with estimated exit costs. The validation window may include later daily bars for exits after its last completed signal week. Use the trade log to see the weekly signal date, next-open entry, exit level, and whether the stop or target was reached.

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

Click **Refresh prices** or set **Price refresh** to 5 or 15 minutes in the desktop sidebar or mobile **Menu** while the dashboard is open. The ranking uses the displayed completed signal session. On each refresh, **Status** shows whether the latest available price is above, at, or below the stock's breakout or breakdown level. The latest price uses the NSE close until a newer price is available from the quote feed. The price session is shown beside it, and data may be delayed. If fewer than five stocks qualify on either side, the list shows only the matches. Click a stock in either list to open its price, volume, and RSI chart. The price panel shades the buy or sell range and labels the target and invalidation levels from the same signal. Markers show the first reported daily bar after the signal that touches the range, reaches the target, or reaches invalidation. Hover to see the actual touch date on daily or weekly charts. If several levels were touched in one bar, their order is unknown.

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

## Chart Pattern Scanner

Open **Chart Pattern Scanner** from the left menu or Home, choose **Daily** or
**Weekly**, then select **Scan Nifty 500**. Adjust the recent signal window,
pivot confirmation, price-level tolerance, range lookback, and
minimum relative volume. Weekly candles use completed weeks and are labeled by
Friday's date.

- **Double Bottom (Buy)** and **Double Top (Sell)** use two confirmed swing
  lows or highs within the selected tolerance. The intervening swing sets the
  neckline, at least 2% from the paired swings. A signal appears on the first
  close beyond the neckline after both pivots can be confirmed.
- **Range Breakout (Buy)** and **Range Breakdown (Sell)** require a close
  above the highest high or below the lowest low of the prior range candles.
  The scanner defaults to a **2× minimum relative volume** for all patterns.
  The signal candle must have at least twice the average volume over the
  prior range lookback. Set the minimum to zero to disable the volume filter.
- **Ascending Triangle (Buy)** and **Descending Triangle (Sell)** require
  two alternating touches on each side within the lookback. The flat side
  must be within the price-level tolerance. The other side needs rising lows
  for Ascending Triangle or falling highs for Descending Triangle. The first
  close through the flat level confirms the signal if the last pivot on the
  other side still holds.
- **Failed Breakdown (Buy)** trades below the lowest low of the prior range
  and closes above it. **Failed Breakout (Sell)** trades above the highest high
  of the prior range and closes below it. The chart marks the range level
  and the wick that crossed it.
- **Bull Flag (Buy)** and **Bear Flag (Sell)** require a three-bar move of at
  least 8% followed by a 3–8 bar pause that retraces at most half the move.
  The pause ends flat or against the pole by its highs and lows. A close
  beyond the pause high or low in the direction of the pole confirms the
  signal. The chart marks the pole, pause extremes, and confirmation level.
- **Head and Shoulders (Sell)** and **Inverse Head and Shoulders (Buy)** use
  three confirmed swing highs or lows, with the middle pivot extending at
  least 2% past both shoulders and the shoulders within the selected tolerance.
  The intervening pivots set the sloped neckline. The first close through it
  confirms the signal if the head's extreme still holds.

Click a result row or search for a matched stock in **Chart symbol**. The
candlestick and volume chart marks the pattern's points, confirmation level,
and signal candle. Change the visible candles and chart height, or use the
chart toolbar to zoom and pan. For example, if the previous 20 candles topped
out at ₹250 and the next candle closed at ₹254, a Range Breakout match shows
the ₹250 line and a Buy marker at ₹254.

### Weekly stop and target sweep

Under **Chart Pattern Scanner → Weekly Stop and Target Sweep**, enter
comma-separated stop and target multiples, select the patterns to backtest,
and click **Run Nifty 500 Weekly Sweep**. Enter one stop and one target to
run a fixed setup. The default grid tests 42 settings per pattern, using stops from
0.5 to 3 × daily ATR 14 and targets from 0.25R to 3R. The replay uses the
pattern rules on completed weekly candles with the volume filter off.

Trades enter at the next market open and stay open until the stop or target.
The defaults use ₹33,000 per trade, 15 bps per side, and 13 validation weeks
after 26 separate training weeks. When both exits are touched in one candle,
the stop takes priority. Sell signals run as simulated shorts with borrowing
fees excluded.

The validation ranking includes only settings with positive realized P/L
after costs. It orders them by win rate and then realized P/L. The separate
open-trades table estimates P/L at the final close and lists the positions
still open for each pattern's highest-ranked setting. Open and missing-data
positions are excluded from the realized ranking. Review the trade count and
open P/L before comparing results.

### Weekly paper-test watchlist

Open **Chart Pattern Scanner → Weekly Paper-Test Watchlist** for the latest
completed week's Nifty 500 matches. The **Double Bottom** setup uses a
**3 × daily ATR 14 stop and 0.25R target**. **Range Breakout** and
**Failed Breakdown** use the same stop and a **0.50R target**. All three
use daily ATR from the signal session.

Click **Refresh Weekly Watchlist** after the next market opens. Until a
stock's opening price is available, the plan shows an estimate based on its
signal close. The next-open entry column stays blank during that time. The
watchlist uses the first market session after the signal week even when a
stock's price for that session is missing. A later session's open cannot
replace it.

For example, with a next open of ₹100 and signal-day ATR of ₹4, the paper
stop is ₹88. The Double Bottom target is ₹103. The Range Breakout and
Failed Breakdown targets are ₹106. Hold for the stop or target and skip a new signal if you already
have an open paper trade in that stock for the same setup.

The **Status** column follows each paper entry from its opening session
through the last completed daily candle. A closed trade shows the first
exit session and simulated fill price. Opening gaps fill at the opening
price. If both levels are touched after the open in the same candle, the
stop takes priority. A missing exit bar is flagged separately from an open
trade. Refresh the watchlist to update the statuses.

The watchlist sizes each paper entry in whole shares using a ₹33,000 budget.
Realized net P/L deducts 15 bps of the entry value and 15 bps of the exit
value. Estimated open P/L uses the last completed close as a hypothetical
exit and deducts the same costs. The dashboard totals realized and estimated
open P/L separately for each pattern. Signals awaiting an entry or trades
with missing exit data have blank P/L.

### Carrying Failed Breakdown trades into later weeks

The watchlist records a Failed Breakdown paper trade once the next-session
open and a valid plan are available. **Tracked Failed Breakdown trades**
keeps the original entry, shares, stop, target and costs even after the
weekly signal list changes. A fresh signal for the same stock is skipped
if the earlier trade was open at the new entry. Completed trades move to
**Tracked closed trades** with their realized net P/L.

Click **Refresh Weekly Watchlist** after the close, or set **Price refresh**
to 5 or 15 minutes in the desktop sidebar or mobile **Menu** while this page
is open. Marks and exits use completed daily prices. If exit data is missing, the position remains tracked until
its outcome can be verified. The records live in the running instance's
Market Desk SQLite database at `~/.market-desk/portfolio.sqlite3` and persist
across local app restarts. A cloud deployment needs persistent storage for
its own database to survive instance replacement.
