from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from .config import HTTP_TIMEOUT_SECONDS
from .quality_engine import assess_snapshot_quality

BASE = "https://fapi.binance.com"
INTERVAL_SECONDS = {
    "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
    "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600,
    "8h": 28800, "12h": 43200, "1d": 86400, "3d": 259200,
    "1w": 604800, "1M": 2592000,
}


class MarketDataError(RuntimeError):
    pass


def normalize_klines(rows: list[list[Any]]) -> list[dict[str, Any]]:
    candles: list[dict[str, Any]] = []
    previous_ts = -1
    for row in rows:
        if len(row) < 6:
            raise ValueError("Kline row has fewer than six fields")
        ts = int(row[0])
        values = [float(row[i]) for i in range(1, 6)]
        open_price, high, low, close, volume = values
        if ts <= previous_ts:
            raise ValueError("Kline timestamps are not strictly increasing")
        if min(open_price, high, low, close) <= 0 or volume < 0:
            raise ValueError("Kline contains non-positive OHLC or negative volume")
        if high < max(open_price, close, low) or low > min(open_price, close, high):
            raise ValueError("Kline OHLC relationship is invalid")
        candles.append({
            "timestamp": datetime.fromtimestamp(ts / 1000, timezone.utc).isoformat(),
            "timestamp_ms": ts, "open": open_price, "high": high,
            "low": low, "close": close, "volume": volume,
            "quote_volume": float(row[7]) if len(row) > 7 else None,
            "trades": int(row[8]) if len(row) > 8 else None,
        })
        previous_ts = ts
    return candles


def calculate_orderbook_metrics(book: dict[str, Any]) -> dict[str, float | None]:
    bids = book.get("bids") or []
    asks = book.get("asks") or []
    if not bids or not asks:
        raise ValueError("Order book must contain bids and asks")
    bid_price, bid_qty = float(bids[0][0]), float(bids[0][1])
    ask_price, ask_qty = float(asks[0][0]), float(asks[0][1])
    if min(bid_price, ask_price, bid_qty, ask_qty) <= 0 or ask_price < bid_price:
        raise ValueError("Order book best bid/ask is invalid or crossed")
    mid = (bid_price + ask_price) / 2
    spread_bps = ((ask_price - bid_price) / mid) * 10000
    bid_depth = sum(float(p) * float(q) for p, q, *_ in bids)
    ask_depth = sum(float(p) * float(q) for p, q, *_ in asks)
    total_depth = bid_depth + ask_depth
    imbalance = ((bid_depth - ask_depth) / total_depth) if total_depth else None
    return {
        "best_bid": bid_price, "best_ask": ask_price, "mid_price": mid,
        "spread_bps": spread_bps, "bid_depth_notional": bid_depth,
        "ask_depth_notional": ask_depth, "depth_imbalance": imbalance,
    }


async def _get(client: httpx.AsyncClient, path: str, params: dict[str, Any]) -> Any:
    response = await client.get(f"{BASE}{path}", params=params)
    response.raise_for_status()
    return response.json()


async def fetch_binance_market_snapshot(
    symbol: str, interval: str = "15m", limit: int = 200, depth_limit: int = 20,
) -> dict[str, Any]:
    symbol = symbol.strip().upper()
    if not symbol.endswith("USDT") or len(symbol) <= 4:
        raise ValueError("Use a verified USDT perpetual symbol, for example BTCUSDT")
    if interval not in INTERVAL_SECONDS:
        raise ValueError("Unsupported candle interval")
    if not 20 <= limit <= 1000:
        raise ValueError("Candle limit must be between 20 and 1000")
    if depth_limit not in {5, 10, 20, 50, 100}:
        raise ValueError("Depth limit must be 5, 10, 20, 50 or 100")

    timeout = httpx.Timeout(HTTP_TIMEOUT_SECONDS)
    params = {"symbol": symbol}
    async with httpx.AsyncClient(timeout=timeout, headers={"accept": "application/json"}) as client:
        paths = {
            "klines": _get(client, "/fapi/v1/klines", {**params, "interval": interval, "limit": limit}),
            "ticker": _get(client, "/fapi/v1/ticker/24hr", params),
            "open_interest": _get(client, "/fapi/v1/openInterest", params),
            "funding": _get(client, "/fapi/v1/premiumIndex", params),
            "orderbook": _get(client, "/fapi/v1/depth", {**params, "limit": depth_limit}),
        }
        results = await asyncio.gather(*paths.values(), return_exceptions=True)

    payload: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for key, result in zip(paths, results):
        if isinstance(result, Exception):
            errors[key] = str(result)
        else:
            payload[key] = result

    now_ms = int(time.time() * 1000)
    quality: list[str] = []
    candles: list[dict[str, Any]] = []
    try:
        candles = normalize_klines(payload["klines"])
        if not candles:
            quality.append("no_candles_returned")
        elif now_ms - candles[-1]["timestamp_ms"] > INTERVAL_SECONDS[interval] * 2000:
            quality.append("candles_stale")
    except (KeyError, TypeError, ValueError) as exc:
        quality.append(f"candles_invalid: {exc}")

    orderbook_metrics = None
    orderbook_payload = payload.get("orderbook") if isinstance(payload.get("orderbook"), dict) else {}
    orderbook_levels = {
        "quantity_unit": "base_asset",
        "bids": orderbook_payload.get("bids") or [],
        "asks": orderbook_payload.get("asks") or [],
        "timestamp_ms": orderbook_payload.get("T") or orderbook_payload.get("E"),
        "quantity_unit_source": "Binance USD-M futures depth quantities are base-asset quantities.",
    }
    try:
        orderbook_metrics = calculate_orderbook_metrics(orderbook_payload)
    except (KeyError, TypeError, ValueError) as exc:
        quality.append(f"orderbook_invalid: {exc}")

    ticker = payload.get("ticker", {})
    oi = payload.get("open_interest", {})
    funding = payload.get("funding", {})
    required = ("ticker", "open_interest", "funding", "orderbook", "klines")
    missing = [key for key in required if key not in payload]
    if missing:
        quality.append("missing_sources:" + ",".join(missing))

    try:
        last_price = float(ticker["lastPrice"]) if "lastPrice" in ticker else None
        quote_volume = float(ticker["quoteVolume"]) if "quoteVolume" in ticker else None
        open_interest = float(oi["openInterest"]) if "openInterest" in oi else None
        mark_price = float(funding["markPrice"]) if "markPrice" in funding else None
        funding_rate = float(funding["lastFundingRate"]) if "lastFundingRate" in funding else None
        oi_notional = open_interest * mark_price if open_interest is not None and mark_price is not None else None
    except (TypeError, ValueError, KeyError):
        quality.append("ticker_or_derivatives_fields_invalid")
        last_price = quote_volume = open_interest = mark_price = funding_rate = oi_notional = None

    snapshot_time = datetime.now(timezone.utc).isoformat()
    snapshot = {
        "exchange": "binance_usdm", "symbol": symbol, "interval": interval,
        "retrieved_at": snapshot_time, "source_timestamp_ms": now_ms,
        "ticker": {
            "last_price": last_price, "quote_volume_24h_usdt": quote_volume,
            "price_change_pct_24h": float(ticker["priceChangePercent"]) if ticker.get("priceChangePercent") is not None else None,
        },
        "derivatives": {
            "open_interest_contracts": open_interest, "open_interest_notional_usdt_estimate": oi_notional,
            "mark_price": mark_price, "funding_rate": funding_rate,
            "next_funding_time_ms": int(funding["nextFundingTime"]) if funding.get("nextFundingTime") else None,
        },
        "orderbook": orderbook_metrics,
        "orderbook_levels": orderbook_levels,
        "candles": candles,
        "quality": {
            "status": "degraded" if quality or errors else "ok",
            "warnings": quality, "source_errors": errors,
            "candle_count": len(candles),
        },
        "notice": "Public Binance USD-M Futures snapshot. Order-book depth is only the requested visible levels; open-interest notional is an estimate using mark price.",
    }
    snapshot["quality"] = assess_snapshot_quality(
        snapshot, now_ms=now_ms, minimum_candles=20
    )
    return snapshot
