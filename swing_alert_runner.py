"""Run 15-minute swing alert checks independently of the Streamlit process."""
import argparse
from contextlib import closing
from math import ceil, isfinite
import os
from pathlib import Path
import sqlite3
import sys
import time

import pandas as pd
import requests

from intraday_breakout import NSE_TIMEZONE
from stock_strategy import parse_nse_symbol
from swing_alerts import DEFAULT_WATCHLIST, LIVE_RULE, fetch_swing_history, prepare_swing_candles, swing_events

POLL_SECONDS = 300
ALERT_START = pd.Timedelta(hours=9, minutes=30)
ALERT_END = pd.Timedelta(hours=15)
FRESH_FOR = pd.Timedelta(minutes=20)
DEFAULT_STATE = Path.home() / ".market-desk" / "swing-alerts.sqlite3"


def configured_watchlist(value=None):
    raw = value if value is not None else os.environ.get("MARKET_DESK_SWING_SYMBOLS", ",".join(DEFAULT_WATCHLIST))
    symbols = tuple(dict.fromkeys(parse_nse_symbol(item).removesuffix(".NS") for item in raw.split(",") if item.strip()))
    if not 1 <= len(symbols) <= 10:
        raise ValueError("Supply 1 to 10 NSE symbols separated by commas.")
    return symbols


def send_telegram(token, chat_id, message):
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": message, "link_preview_options": {"is_disabled": True}},
            timeout=10,
        )
        if not response.ok:
            raise RuntimeError(f"Telegram rejected the message (HTTP {response.status_code}).")
        if not response.json().get("ok"):
            raise RuntimeError("Telegram did not acknowledge the message.")
    except (requests.RequestException, ValueError):
        # Request URLs contain the token, so never forward a raw HTTP exception.
        raise RuntimeError("Telegram delivery could not be verified.") from None


def alert_key(event):
    return f"{event.time.date()}|{event.symbol}|{event.side}|{event.status}"


def send_once(db_path, event, send):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path, timeout=15)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS delivered (key TEXT PRIMARY KEY)")
        connection.execute("BEGIN IMMEDIATE")
        key = alert_key(event)
        if connection.execute("SELECT 1 FROM delivered WHERE key = ?", (key,)).fetchone():
            return False
        send(format_alert(event))
        connection.execute("INSERT INTO delivered VALUES (?)", (key,))
        return True


def format_alert(event):
    rvol = f"{event.relative_volume:.2f}×" if isfinite(event.relative_volume) else "unavailable"
    return (
        f"Market Desk · {event.status}\n"
        f"{event.symbol} · {event.side} 15-minute swing\n"
        f"Candle {event.time:%d %b %Y, %H:%M} IST · Close ₹{event.price:,.2f}\n"
        f"Prior-session level ₹{event.level:,.2f} · ATR ₹{event.atr:,.2f} · Candle RVOL {rvol}\n"
        f"{event.reason}"
    )


def alert_window_open(checked):
    local = checked.tz_convert(NSE_TIMEZONE)
    offset = local.floor("min") - local.normalize()
    return local.weekday() < 5 and ALERT_START <= offset <= ALERT_END


def poll_watchlist(symbols, send=None, db_path=DEFAULT_STATE):
    checked = pd.Timestamp.now(tz=NSE_TIMEZONE)
    if not alert_window_open(checked):
        print(f"{checked:%d %b %Y %H:%M} IST · Outside the weekday 09:30–15:00 alert window.", flush=True)
        return 0
    failed = attempted = 0
    for symbol in symbols:
        if not alert_window_open(pd.Timestamp.now(tz=NSE_TIMEZONE)):
            break
        attempted += 1
        try:
            raw = fetch_swing_history(symbol)
            checked = pd.Timestamp.now(tz=NSE_TIMEZONE)
            if not alert_window_open(checked):
                break
            candles = prepare_swing_candles(raw, checked)
            today = candles.loc[candles["Session"].eq(checked.normalize())]
            for event in swing_events(symbol, today, LIVE_RULE):
                if not pd.Timedelta(0) <= checked - event.time <= FRESH_FOR:
                    continue
                if not alert_window_open(pd.Timestamp.now(tz=NSE_TIMEZONE)):
                    break
                if send is None:
                    print(format_alert(event), flush=True)
                elif send_once(db_path, event, send):
                    print(f"Delivered {alert_key(event)}", flush=True)
        except Exception as error:
            failed += 1
            # Provider and transport error messages are omitted from scheduled logs.
            print(f"{symbol} · {type(error).__name__} during alert check. Will retry next poll.", file=sys.stderr, flush=True)
    print(f"{checked:%d %b %Y %H:%M:%S} IST · Checked {attempted}/{len(symbols)} symbols, {failed} failed.", flush=True)
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", help="Comma-separated NSE symbols (up to ten).")
    parser.add_argument("--watch", action="store_true", help="Run continuously, checking every five minutes.")
    delivery = parser.add_mutually_exclusive_group()
    delivery.add_argument("--send", action="store_true", help="Enable delivery to the configured Telegram chat.")
    delivery.add_argument("--test-telegram", action="store_true", help="Send one test notification.")
    args = parser.parse_args()
    try:
        symbols = configured_watchlist(args.symbols)
    except ValueError as error:
        parser.error(str(error))
    token = os.environ.get("MARKET_DESK_TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("MARKET_DESK_TELEGRAM_CHAT_ID", "").strip()
    if (args.send or args.test_telegram) and not (token and chat_id):
        parser.error("Set MARKET_DESK_TELEGRAM_BOT_TOKEN and MARKET_DESK_TELEGRAM_CHAT_ID privately on the runner.")
    if args.test_telegram:
        try:
            send_telegram(token, chat_id, "Market Desk · Telegram test. Swing alert delivery is connected.")
        except RuntimeError as error:
            print(error, file=sys.stderr)
            return 1
        print("Telegram accepted the test notification.")
        return 0
    send = (lambda message: send_telegram(token, chat_id, message)) if args.send else None
    state = Path(os.environ.get("MARKET_DESK_SWING_STATE", str(DEFAULT_STATE))).expanduser()
    while True:
        failed = poll_watchlist(symbols, send, state)
        if not args.watch:
            return int(bool(failed))
        now = time.time()
        time.sleep(max(1, ceil(now / POLL_SECONDS) * POLL_SECONDS - now))


if __name__ == "__main__":
    sys.exit(main())
