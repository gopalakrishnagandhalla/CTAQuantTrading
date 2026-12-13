from __future__ import annotations

import asyncio
import math
from statistics import median
from typing import Any

from .market_data import fetch_binance_market_snapshot
from .multi_exchange import fetch_exchange_snapshot


EXCHANGES = ("binance", "bybit", "bitget", "okx")


def _liquidity_score(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Transparent screening heuristic only; not a probability or trade signal."""
    quality = snapshot.get("quality") or {}
    if quality.get("status") == "blocked":
        return {
            "score": None,
            "status": "blocked_by_data_quality",
            "components": {},
            "reasons": quality.get("blocking_reasons", []),
        }
    ticker = snapshot.get("ticker") or {}
    book = snapshot.get("orderbook") or {}
    volume = ticker.get("quote_volume_24h_usdt")
    spread = book.get("spread_bps")
    depth = (book.get("bid_depth_notional") or 0) + (book.get("ask_depth_notional") or 0)

    if volume is None or spread is None or depth <= 0:
        return {"score": None, "status": "insufficient_data", "components": {}}

    spread_score = max(0.0, min(40.0, 40.0 * (1.0 - float(spread) / 25.0)))
    depth_score = max(0.0, min(30.0, 30.0 * math.log10(float(depth) + 1.0) / 6.0))
    volume_score = max(0.0, min(30.0, 30.0 * math.log10(float(volume) + 1.0) / 9.0))
    score = round(spread_score + depth_score + volume_score, 2)
    return {
        "score": score,
        "status": "heuristic_only",
        "components": {
            "spread_score_40": round(spread_score, 2),
            "visible_depth_score_30": round(depth_score, 2),
            "quote_volume_score_30": round(volume_score, 2),
        },
        "method": "Spread <= 25 bps, visible bid+ask notional and 24h quote turnover; logarithmic caps.",
    }


async def compare_exchange_snapshots(symbol: str, interval: str, limit: int, depth_limit: int) -> dict[str, Any]:
    calls = {
        "binance": fetch_binance_market_snapshot(symbol, interval, limit, depth_limit),
        "bybit": fetch_exchange_snapshot("bybit", symbol, interval, limit, depth_limit),
        "bitget": fetch_exchange_snapshot("bitget", symbol, interval, limit, depth_limit),
        "okx": fetch_exchange_snapshot("okx", symbol, interval, limit, depth_limit),
    }
    results = await asyncio.gather(*calls.values(), return_exceptions=True)
    snapshots: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}
    for venue, result in zip(calls, results):
        if isinstance(result, Exception):
            errors[venue] = str(result)
        else:
            snapshots[venue] = result

    prices = {
        venue: float(snap["ticker"]["last_price"])
        for venue, snap in snapshots.items()
        if (snap.get("quality") or {}).get("status") != "blocked"
        and snap.get("ticker", {}).get("last_price") is not None
        and float(snap["ticker"]["last_price"]) > 0
    }
    price_dispersion_bps = None
    if len(prices) >= 2:
        center = median(prices.values())
        price_dispersion_bps = round((max(prices.values()) - min(prices.values())) / center * 10000, 2)

    venue_results = {}
    for venue, snap in snapshots.items():
        venue_results[venue] = {
            "last_price": (snap.get("ticker") or {}).get("last_price"),
            "quote_volume_24h_usdt": (snap.get("ticker") or {}).get("quote_volume_24h_usdt"),
            "spread_bps": (snap.get("orderbook") or {}).get("spread_bps"),
            "visible_depth_notional": (
                (snap.get("orderbook") or {}).get("bid_depth_notional", 0)
                + (snap.get("orderbook") or {}).get("ask_depth_notional", 0)
                if snap.get("orderbook") else None
            ),
            "liquidity_screen": _liquidity_score(snap),
            "quality": snap.get("quality"),
        }

    return {
        "symbol": symbol.upper(), "interval": interval,
        "venues_received": sorted(snapshots), "venue_errors": errors,
        "cross_exchange": {
            "last_prices": prices,
            "price_dispersion_bps": price_dispersion_bps,
            "notice": "Price dispersion is a snapshot comparison, not an arbitrage signal. Verify synchronized timestamps, contract specs, fees and transfer/settlement constraints before interpreting.",
        },
        "venues": venue_results,
        "notice": "Liquidity score is a transparent heuristic, not a validated predictor. Venue volumes, contract units and order-book coverage may differ; treat scores as preliminary until instrument multipliers and data timestamps are fully normalized.",
    }
