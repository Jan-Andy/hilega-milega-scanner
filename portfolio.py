from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
import json
from math import isfinite
from pathlib import Path
import re
import sqlite3

import pandas as pd

from reclaim_backtest import PAPER_TEST_STOP_ATR, PAPER_TEST_TARGET_R
from stock_strategy import long_atr_levels, parse_nse_symbol

PORTFOLIO_PATH = Path.home() / ".market-desk" / "portfolio.sqlite3"
PAPER_EXIT_REASONS = ("Target", "Stop loss", "RSI exit", "Time exit")
DEFAULT_PAPER_COST_BPS = 10
SCHEMA = """
CREATE TABLE IF NOT EXISTS holdings (
    symbol TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    units REAL NOT NULL CHECK (units > 0),
    average_cost REAL NOT NULL CHECK (average_cost > 0)
);
CREATE TABLE IF NOT EXISTS zerodha_snapshots (
    client_id TEXT PRIMARY KEY,
    synced_at TEXT NOT NULL,
    holdings_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_trades (
    id INTEGER PRIMARY KEY,
    symbol TEXT NOT NULL,
    signal_date TEXT NOT NULL,
    entry_date TEXT NOT NULL CHECK (entry_date > signal_date),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    entry_price REAL NOT NULL CHECK (entry_price > 0),
    atr REAL NOT NULL CHECK (atr > 0),
    stop REAL NOT NULL CHECK (stop > 0 AND stop < entry_price),
    target REAL NOT NULL CHECK (target > entry_price),
    cost_bps INTEGER NOT NULL CHECK (cost_bps >= 0 AND cost_bps < 10000),
    exit_date TEXT CHECK (exit_date >= entry_date),
    exit_price REAL CHECK (exit_price > 0),
    exit_reason TEXT,
    UNIQUE (symbol, signal_date)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_paper_trade_per_symbol
ON paper_trades (symbol) WHERE exit_date IS NULL;
CREATE TABLE IF NOT EXISTS weekly_pattern_trades (
    pattern TEXT NOT NULL,
    symbol TEXT NOT NULL,
    signal_date TEXT NOT NULL,
    entry_date TEXT NOT NULL CHECK (entry_date > signal_date),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    entry_price REAL NOT NULL CHECK (entry_price > 0),
    stop REAL NOT NULL CHECK (stop > 0 AND stop < entry_price),
    target REAL NOT NULL CHECK (target > entry_price),
    cost_bps INTEGER NOT NULL CHECK (cost_bps >= 0 AND cost_bps < 10000),
    exit_date TEXT CHECK (exit_date >= entry_date),
    exit_price REAL CHECK (exit_price > 0),
    exit_status TEXT CHECK (exit_status IN ('Stop loss hit', 'Target hit')),
    PRIMARY KEY (pattern, symbol, signal_date)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_weekly_pattern_trade_per_symbol
ON weekly_pattern_trades (pattern, symbol) WHERE exit_date IS NULL;
"""


class PortfolioStore:
    def __init__(self, path=PORTFOLIO_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            yield connection

    def holdings(self):
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM holdings ORDER BY symbol")
            return [dict(row) for row in rows]

    def save_holding(self, symbol, name, units, average_cost, *, editing=False):
        symbol = symbol.strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9&_.-]{0,29}", symbol):
            raise ValueError("Enter a ticker or fund code, such as RELIANCE or NIFTYBEES.")
        if not all(isfinite(value) and value > 0 for value in (units, average_cost)):
            raise ValueError("Units and average cost must both be greater than zero.")
        if not isfinite(units * average_cost):
            raise ValueError("Enter a smaller holding value.")

        with self._connect() as connection:
            if editing:
                updated = connection.execute(
                    "UPDATE holdings SET name = ?, units = ?, average_cost = ? WHERE symbol = ?",
                    (name.strip(), units, average_cost, symbol),
                )
                if not updated.rowcount:
                    raise ValueError("Select an existing holding to update.")
            else:
                try:
                    connection.execute(
                        "INSERT INTO holdings (symbol, name, units, average_cost) VALUES (?, ?, ?, ?)",
                        (symbol, name.strip(), units, average_cost),
                    )
                except sqlite3.IntegrityError as exc:
                    raise ValueError(f"{symbol} is already recorded. Select it to edit the holding.") from exc

    def save_zerodha_snapshot(self, client_id, synced_at, holdings):
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO zerodha_snapshots (client_id, synced_at, holdings_json)
                VALUES (?, ?, ?)
                ON CONFLICT(client_id) DO UPDATE SET
                    synced_at = excluded.synced_at, holdings_json = excluded.holdings_json
                WHERE excluded.synced_at >= zerodha_snapshots.synced_at
                """,
                (client_id, synced_at.isoformat(), json.dumps(holdings, allow_nan=False)),
            )

    def zerodha_snapshot(self, client_id):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT synced_at, holdings_json FROM zerodha_snapshots WHERE client_id = ?", (client_id,)
            ).fetchone()
        if row is None:
            return None
        return datetime.fromisoformat(row["synced_at"]), json.loads(row["holdings_json"])

    def paper_trades(self):
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM paper_trades ORDER BY entry_date DESC, id DESC")
            return [dict(row) for row in rows]

    def open_paper_trade(self, symbol, signal_date, entry_date, quantity, entry_price, atr, cost_bps):
        symbol = parse_nse_symbol(symbol).removesuffix(".NS")
        if not signal_date < entry_date:
            raise ValueError("The paper entry session must be after the signal session.")
        if not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Enter a positive whole number of shares.")
        if not all(isfinite(value) and value > 0 for value in (entry_price, atr)):
            raise ValueError("Entry price and signal-day ATR must both be greater than zero.")
        if not isinstance(cost_bps, int) or not 0 <= cost_bps < 10_000:
            raise ValueError("Enter a trading cost from 0 to 9,999 basis points per side.")
        levels = long_atr_levels(entry_price, atr, PAPER_TEST_STOP_ATR, PAPER_TEST_TARGET_R)
        if levels is None or not all(isfinite(level) for level in levels):
            raise ValueError("This entry and ATR do not give a valid stop and target.")
        stop, target = levels

        with self._connect() as connection:
            try:
                opened = connection.execute(
                    """
                    INSERT INTO paper_trades (
                        symbol, signal_date, entry_date, quantity, entry_price, atr, stop, target, cost_bps
                    )
                    SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?
                    WHERE NOT EXISTS (
                        SELECT 1 FROM paper_trades WHERE symbol = ? AND (exit_date IS NULL OR exit_date >= ?)
                    )
                    """,
                    (symbol, signal_date.isoformat(), entry_date.isoformat(), quantity, entry_price,
                     atr, stop, target, cost_bps, symbol, entry_date.isoformat()),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"A paper trade for this {symbol} signal is already recorded.") from exc
            if not opened.rowcount:
                raise ValueError(f"{symbol} already has a trade open on or after that entry date.")

    def close_paper_trade(self, trade_id, exit_date, exit_price, reason):
        if not isfinite(exit_price) or exit_price <= 0:
            raise ValueError("Enter a positive exit price.")
        if reason not in PAPER_EXIT_REASONS:
            raise ValueError("Choose a valid exit reason.")
        with self._connect() as connection:
            closed = connection.execute(
                """
                UPDATE paper_trades SET exit_date = ?, exit_price = ?, exit_reason = ?
                WHERE id = ? AND exit_date IS NULL AND entry_date <= ?
                """,
                (exit_date.isoformat(), exit_price, reason, trade_id, exit_date.isoformat()),
            )
            if not closed.rowcount:
                raise ValueError("Choose an open trade and an exit date on or after its entry date.")


    def weekly_pattern_trades(self):
        with self._connect() as connection:
            return self._weekly_pattern_rows(connection)

    def _weekly_pattern_rows(self, connection):
        return [dict(row) for row in connection.execute(
            "SELECT * FROM weekly_pattern_trades ORDER BY entry_date DESC, pattern, symbol"
        )]

    def sync_weekly_pattern_trades(self, entries, exits):
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.executemany(
                """
                UPDATE weekly_pattern_trades
                SET exit_date = :exit_date, exit_price = :exit_price, exit_status = :exit_status
                WHERE pattern = :pattern AND symbol = :symbol AND signal_date = :signal_date
                  AND exit_date IS NULL
                """,
                exits,
            )
            connection.executemany(
                """
                INSERT INTO weekly_pattern_trades (
                    pattern, symbol, signal_date, entry_date, quantity, entry_price, stop, target,
                    cost_bps, exit_date, exit_price, exit_status
                )
                SELECT :pattern, :symbol, :signal_date, :entry_date, :quantity, :entry_price, :stop, :target,
                       :cost_bps, :exit_date, :exit_price, :exit_status
                WHERE NOT EXISTS (
                    SELECT 1 FROM weekly_pattern_trades WHERE pattern = :pattern AND symbol = :symbol
                    AND (exit_date IS NULL OR exit_date >= :entry_date)
                )
                ON CONFLICT(pattern, symbol, signal_date) DO NOTHING
                """,
                entries,
            )
            return self._weekly_pattern_rows(connection)


@dataclass
class PaperPerformance:
    closed: pd.DataFrame
    equity: pd.DataFrame
    net_pnl: float
    win_rate: float | None
    max_drawdown: float


def paper_performance(trades):
    rows = []
    for trade in trades:
        if trade["exit_date"] is None:
            continue
        cost = trade["cost_bps"] / 10_000
        entry_cost = trade["entry_price"] * (1 + cost)
        exit_proceeds = trade["exit_price"] * (1 - cost)
        net_pnl = round((exit_proceeds - entry_cost) * trade["quantity"], 2)
        rows.append({
            **trade,
            "net_pnl": net_pnl,
            "net_return": 100 * (exit_proceeds - entry_cost) / entry_cost,
        })

    closed = pd.DataFrame(rows)
    if closed.empty:
        return PaperPerformance(closed, pd.DataFrame(), 0.0, None, 0.0)

    closed = closed.sort_values(["exit_date", "id"], ascending=False)
    closed["exit_date"] = pd.to_datetime(closed["exit_date"])
    realized_daily = closed.groupby("exit_date")["net_pnl"].sum()
    cumulative = realized_daily.cumsum()
    drawdown = (cumulative - cumulative.cummax().clip(lower=0)).round(2)
    equity = pd.DataFrame({"Cumulative net P/L (₹)": cumulative.round(2), "Drawdown (₹)": drawdown})
    equity.index.name = "Exit session"
    return PaperPerformance(
        closed, equity, round(float(cumulative.iloc[-1]), 2),
        float(closed["net_pnl"].gt(0).mean() * 100), abs(float(drawdown.min())),
    )
