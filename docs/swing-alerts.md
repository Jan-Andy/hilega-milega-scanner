# 15-minute swing alerts

Open **Strategies → 15-Minute Swing Alerts**. The starter watchlist is
HINDCOPPER, RELIANCE, and INFY. In **Preview and backtest symbols**, search
by company name or NSE ticker and select up to 10 stocks. When a saved
Zerodha snapshot is available, eligible holdings appear first. The initial
selection uses up to ten holdings ranked by purchase cost. For a BSE
holding, Market Desk compares its security identifier (ISIN) to the NSE
equities list. On a shared deployment, connect to the matching Kite
account first. **Use Zerodha holdings** restores the portfolio selection.
Set the Telegram delivery watchlist separately on the runner host.

## Alert rules

The bullish level is the previous session's high. The bearish level is
its low. Market Desk skips the prior level if the preceding session in
the feed has incomplete candles. All alert times are candle close times
in IST.

- **Watch** means a completed 15-minute candle closed within 0.5 ATR(14)
  of the prior-session level, from inside the range.
- **Confirmed** requires a close more than 0.25 ATR beyond the level on
  at least 1.5× the average volume of that same 15-minute slot over the
  previous 20 sessions. One of the next three consecutive candles in the
  same session must touch the level and close back on the breakout side.
- **Failed** means the price closed back at or inside the range while
  waiting for that retest, or within the next three candles after
  confirmation. An expired retest ends that day's setup for that side.

Yahoo Finance supplies intraday bars and can publish them late. During
the session the runner waits for rollover to the next candle. It checks
every five minutes from **09:30 through 15:00 IST, Monday to Friday**.
The runner skips Saturday, Sunday, and events more than 20 minutes old.
A 15:00 candle can generate an alert only if the feed publishes it during
the final check. These alerts are for review and paper testing.

## Backtest

Compare **Volume only**, **ATR buffer**, **Retest**, and **ATR buffer +
retest** over the same recent completed validation sessions. The rules
use only information available at the signal close. The replay reserves
three later sessions for exits and shares the available validation dates
across the selected stocks.

The default is ₹33,000 per trade and 15 bps per side. Entry is simulated
at the next 15-minute open, with a 1.5 ATR stop, a 2R target and a
three-session maximum including entry day. Opening gaps use the open.
If both levels occur in a single candle, the stop takes priority.
Positions are tracked separately per symbol, rule and side. The table
shows closed trades, after-cost win rate and P/L, unresolved outcomes,
and the fraction of confirmations that closed back at or inside the level
within three observable candles.

Next-open fills are simulated. Data and message delivery can lag the
recorded candle. Bearish P/L is a hypothetical short comparison with no
borrow costs. Live restrictions, borrowing, and portfolio-level capital
limits are outside the replay.

## Set up Telegram on an always-on host

The runner is independent of Streamlit. Install the usual Market Desk
dependencies on the remote host. In Telegram, create a private bot using
[BotFather](https://core.telegram.org/bots/tutorial), open the bot in
your Telegram account, and tap **Start**. The bot token and your private
chat ID are separate values. You can read the chat ID from the
`message.chat.id` field of the bot's first update after you send it
`/start`. Use the [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)
from a private shell and keep the token out of screenshots, chat, and Git.

Put the following in a private environment file on the runner host.
Only the service account should be able to read it.

```sh
MARKET_DESK_TELEGRAM_BOT_TOKEN="replace-locally"
MARKET_DESK_TELEGRAM_CHAT_ID="replace-locally"
MARKET_DESK_SWING_SYMBOLS="HINDCOPPER,RELIANCE,INFY"
MARKET_DESK_SWING_STATE="/absolute/writable/path/swing-alerts.sqlite3"
```

Export these variables in the runner's environment. From the project
directory, use:

```sh
.venv/bin/python swing_alert_runner.py
.venv/bin/python swing_alert_runner.py --test-telegram
.venv/bin/python swing_alert_runner.py --watch --send
```

The first command is a one-shot dry run. The second sends one test
notification. The third runs continuously and checks the weekday
09:30–15:00 IST window. Telegram delivery is enabled by `--send`. Confirm on your
phone that test notifications are visible. Use your host's service
manager to keep the process running after logout or restart, with the
private environment file and the repository as the working directory.

### Linux service example

After the test message arrives, configure this service on an always-on
Linux host that uses systemd. Replace the account and paths and give that
account write access to the configured SQLite path.

```ini
[Unit]
Description=Market Desk Telegram swing alerts
After=network-online.target
Wants=network-online.target

[Service]
User=marketdesk
WorkingDirectory=/opt/market-desk
EnvironmentFile=/etc/market-desk/swing-alerts.env
ExecStart=/opt/market-desk/.venv/bin/python /opt/market-desk/swing_alert_runner.py --watch --send
Restart=on-failure
RestartSec=15

[Install]
WantedBy=multi-user.target
```

Save it as `/etc/systemd/system/market-desk-swing.service` and start it:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now market-desk-swing.service
sudo systemctl status market-desk-swing.service
```

The SQLite file records acknowledged messages so normal retries and
restarts suppress repeats. A network timeout can leave delivery uncertain,
and Telegram may show a repeat on the next attempt. Keep the SQLite file
on a persistent disk and run the service under one account.
