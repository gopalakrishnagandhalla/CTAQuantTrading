from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .config import ROOT

DB_PATH = Path(os.getenv("CTA_DB_PATH", str(ROOT / "data" / "market_data.sqlite3")))


@contextmanager
def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_storage() -> None:
    with _connect() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""
            CREATE TABLE IF NOT EXISTS market_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exchange TEXT NOT NULL,
                symbol TEXT NOT NULL,
                interval TEXT NOT NULL,
                retrieved_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS market_candles (
                exchange TEXT NOT NULL,
                symbol TEXT NOT NULL,
                interval TEXT NOT NULL,
                timestamp_ms INTEGER NOT NULL,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL NOT NULL,
                quote_volume REAL,
                trades INTEGER,
                PRIMARY KEY (exchange, symbol, interval, timestamp_ms)
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_candles_lookup
            ON market_candles(exchange, symbol, interval, timestamp_ms)
        """)


def save_snapshot(snapshot: dict[str, Any]) -> dict[str, int]:
    exchange = str(snapshot["exchange"])
    symbol = str(snapshot["symbol"])
    interval = str(snapshot["interval"])
    retrieved_at = str(snapshot["retrieved_at"])
    candles = snapshot.get("candles") or []
    with _connect() as db:
        db.execute(
            "INSERT INTO market_snapshots(exchange,symbol,interval,retrieved_at,payload_json) VALUES(?,?,?,?,?)",
            (exchange, symbol, interval, retrieved_at, json.dumps(snapshot, separators=(",", ":"))),
        )
        before = db.total_changes
        for candle in candles:
            db.execute("""
                INSERT INTO market_candles(
                    exchange,symbol,interval,timestamp_ms,open,high,low,close,volume,quote_volume,trades
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(exchange,symbol,interval,timestamp_ms) DO UPDATE SET
                    open=excluded.open, high=excluded.high, low=excluded.low,
                    close=excluded.close, volume=excluded.volume,
                    quote_volume=excluded.quote_volume, trades=excluded.trades
            """, (
                exchange, symbol, interval, int(candle["timestamp_ms"]),
                float(candle["open"]), float(candle["high"]), float(candle["low"]),
                float(candle["close"]), float(candle["volume"]),
                candle.get("quote_volume"), candle.get("trades"),
            ))
        changed = db.total_changes - before
    return {"candles_upserted": changed, "snapshots_saved": 1}


def get_candle_history(exchange: str, symbol: str, interval: str, limit: int = 500) -> list[dict[str, Any]]:
    with _connect() as db:
        rows = db.execute("""
            SELECT timestamp_ms,open,high,low,close,volume,quote_volume,trades
            FROM market_candles
            WHERE exchange=? AND symbol=? AND interval=?
            ORDER BY timestamp_ms DESC LIMIT ?
        """, (exchange, symbol.upper(), interval, max(1, min(limit, 5000)))).fetchall()
    return [dict(row) for row in reversed(rows)]
