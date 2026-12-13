from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from .config import HTTP_TIMEOUT_SECONDS
from .market_data import calculate_orderbook_metrics, normalize_klines, INTERVAL_SECONDS
from .quality_engine import assess_snapshot_quality


class ExchangeDataError(RuntimeError):
    pass


INTERVAL_MAP = {
    "1m": ("1", "1m", "1m", "1m"),
    "3m": ("3", "3m", "3m", "3m"),
    "5m": ("5", "5m", "5m", "5m"),
    "15m": ("15", "15m", "15m", "15m"),
    "30m": ("30", "30m", "30m", "30m"),
    "1h": ("60", "1H", "1H", "1H"),
    "2h": ("120", "2H", "2H", "2H"),
    "4h": ("240", "4H", "4H", "4H"),
    "6h": ("360", "6H", "6H", "6H"),
    "12h": ("720", "12H", "12H", "12H"),
    "1d": ("D", "1D", "1D", "1D"),
    "1w": ("W", "1W", "1W", "1W"),
}


def _float(value: Any) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _rows_to_klines(rows: list[list[Any]], exchange: str) -> list[dict[str, Any]]:
    converted: list[list[Any]] = []
    for row in rows:
        if exchange == "bybit":
            # Bybit: [startTime, open, high, low, close, volume, turnover]
            converted.append([row[0], row[1], row[2], row[3], row[4], row[5]])
        elif exchange == "bitget":
            # Bitget v3: [timestamp, open, high, low, close, base volume, quote turnover]
            converted.append([row[0], row[1], row[2], row[3], row[4], row[5]])
        else:
            # OKX: [ts, o, h, l, c, vol, volCcy, volCcyQuote, confirm]
            converted.append([row[0], row[1], row[2], row[3], row[4], row[6] if len(row) > 6 else row[5]])
    converted.sort(key=lambda row: int(row[0]))
    # Reuse the shared candle validator and output shape.
    synthetic = []
    for row in converted:
        ts, op, hi, lo, cl, vol = row[:6]
        synthetic.append([int(ts), op, hi, lo, cl, vol])
    return normalize_klines(synthetic)


def _book_metrics(bids: list, asks: list) -> dict[str, float | None]:
    return calculate_orderbook_metrics({"bids": bids, "asks": asks})


def _normalize_orderbook_levels(
    exchange: str,
    symbol: str,
    bids: list,
    asks: list,
    timestamp_ms: Any,
    instrument: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any], list[str]]:
    """Normalize linear contract book quantities to base-asset units before notional math."""
    warnings: list[str] = []
    normalized_bids = bids
    normalized_asks = asks
    quantity_unit = "base_asset"
    unit_source = {
        "bybit": "Bybit linear USDT contract order-book size represented in base-asset quantity.",
        "bitget": "Bitget USDT-FUTURES order-book quantities as returned for the base-coin contract.",
        "okx": None,
    }.get(exchange, "Exchange adapter base-asset quantity.")

    if exchange == "okx":
        instrument = instrument or {}
        base_asset = symbol[:-4]
        ct_val = _float(instrument.get("ctVal"))
        ct_mult = _float(instrument.get("ctMult"))
        ct_val_ccy = str(instrument.get("ctValCcy") or "").upper()
        ct_type = str(instrument.get("ctType") or "").lower()
        if (
            ct_val is not None and ct_mult is not None
            and ct_val > 0 and ct_mult > 0
            and ct_val_ccy == base_asset and ct_type == "linear"
        ):
            base_per_contract = ct_val * ct_mult
            normalized_bids = [
                [row[0], _float(row[1]) * base_per_contract]
                for row in bids if isinstance(row, (list, tuple)) and len(row) >= 2
                and _float(row[1]) is not None
            ]
            normalized_asks = [
                [row[0], _float(row[1]) * base_per_contract]
                for row in asks if isinstance(row, (list, tuple)) and len(row) >= 2
                and _float(row[1]) is not None
            ]
            unit_source = (
                "OKX linear SWAP contract counts converted to base units using ctVal × ctMult; "
                "ctValCcy matches the symbol base asset."
            )
        else:
            quantity_unit = "contracts_unconverted"
            unit_source = (
                "OKX contract quantity cannot be converted safely: missing or incompatible "
                "ctVal, ctMult, ctValCcy or ctType."
            )
            warnings.append("orderbook_quantity_unit_unverified")

    metrics = None
    if quantity_unit == "base_asset":
        try:
            metrics = _book_metrics(normalized_bids, normalized_asks)
        except (TypeError, ValueError, KeyError) as exc:
            warnings.append("orderbook_invalid: " + str(exc))

    levels = {
        "quantity_unit": quantity_unit,
        "bids": normalized_bids,
        "asks": normalized_asks,
        "timestamp_ms": timestamp_ms,
        "quantity_unit_source": unit_source,
    }
    return metrics, levels, warnings


async def _request(client: httpx.AsyncClient, base: str, path: str, params: dict[str, Any]) -> Any:
    response = await client.get(base + path, params=params)
    response.raise_for_status()
    return response.json()


async def fetch_exchange_snapshot(exchange: str, symbol: str, interval: str = "15m",
                                  limit: int = 200, depth_limit: int = 20) -> dict[str, Any]:
    exchange = exchange.lower()
    symbol = symbol.strip().upper()
    if not symbol.endswith("USDT") or len(symbol) <= 4:
        raise ValueError("Use a USDT perpetual symbol, for example BTCUSDT")
    if interval not in INTERVAL_MAP:
        raise ValueError("Supported intervals: " + ", ".join(INTERVAL_MAP))
    if not 20 <= limit <= 1000:
        raise ValueError("Candle limit must be between 20 and 1000")
    if not 5 <= depth_limit <= 100:
        raise ValueError("Depth limit must be between 5 and 100")

    timeout = httpx.Timeout(HTTP_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(timeout=timeout, headers={"accept": "application/json"}) as client:
        if exchange == "bybit":
            base = "https://api.bybit.com"
            interval_code = INTERVAL_MAP[interval][0]
            inst = {"category": "linear", "symbol": symbol}
            jobs = {
                "ticker": _request(client, base, "/v5/market/tickers", inst),
                "candles": _request(client, base, "/v5/market/kline", {**inst, "interval": interval_code, "limit": limit}),
                "book": _request(client, base, "/v5/market/orderbook", {**inst, "limit": depth_limit}),
            }
        elif exchange == "bitget":
            base = "https://api.bitget.com"
            interval_code = INTERVAL_MAP[interval][2]
            inst = {"category": "USDT-FUTURES", "symbol": symbol}
            jobs = {
                "ticker": _request(client, base, "/api/v3/market/tickers", inst),
                "candles": _request(client, base, "/api/v3/market/candles", {**inst, "interval": interval_code, "limit": limit}),
                "book": _request(client, base, "/api/v3/market/orderbook", {**inst, "limit": depth_limit}),
                "oi": _request(client, base, "/api/v3/market/open-interest", inst),
                "funding": _request(client, base, "/api/v3/market/current-fund-rate", inst),
            }
        elif exchange == "okx":
            base = "https://www.okx.com"
            inst_id = symbol[:-4] + "-USDT-SWAP"
            inst = {"instId": inst_id}
            jobs = {
                "ticker": _request(client, base, "/api/v5/market/ticker", inst),
                "candles": _request(client, base, "/api/v5/market/candles", {**inst, "bar": INTERVAL_MAP[interval][3], "limit": min(limit, 300)}),
                "book": _request(client, base, "/api/v5/market/books", {**inst, "sz": depth_limit}),
                "oi": _request(client, base, "/api/v5/public/open-interest", {"instType": "SWAP", **inst}),
                "funding": _request(client, base, "/api/v5/public/funding-rate", inst),
                "instrument": _request(client, base, "/api/v5/public/instruments", {"instType": "SWAP", **inst}),
            }
        else:
            raise ValueError("Exchange must be bybit, bitget or okx")

        results = await asyncio.gather(*jobs.values(), return_exceptions=True)

    raw: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for key, result in zip(jobs, results):
        if isinstance(result, Exception):
            errors[key] = str(result)
        else:
            raw[key] = result

    def data_list(key: str) -> list:
        result = raw.get(key, {})
        if exchange == "bybit":
            return result.get("result", {}).get("list", [])
        if exchange == "okx":
            return result.get("data", [])
        data = result.get("data", {})
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("list", data.get("resultList", [])) or ([data] if data else [])
        return []

    def first(key: str) -> dict[str, Any]:
        values = data_list(key)
        return values[0] if values else {}

    ticker = first("ticker")
    oi_data = first("oi")
    funding_data = first("funding")
    candles: list[dict[str, Any]] = []
    warnings: list[str] = []
    try:
        candles = _rows_to_klines(data_list("candles"), exchange)
        if not candles:
            warnings.append("no_candles_returned")
        elif int(time.time() * 1000) - candles[-1]["timestamp_ms"] > INTERVAL_SECONDS.get(interval, 900) * 2000:
            warnings.append("candles_stale")
    except (TypeError, ValueError, KeyError) as exc:
        warnings.append("candles_invalid: " + str(exc))

    book_data = raw.get("book", {}).get("result", {}) if exchange == "bybit" else (
        raw.get("book", {}).get("data", [{}])[0] if exchange == "okx" and raw.get("book", {}).get("data") else raw.get("book", {}).get("data", {})
    )
    bids = book_data.get("b", book_data.get("bids", [])) if isinstance(book_data, dict) else []
    asks = book_data.get("a", book_data.get("asks", [])) if isinstance(book_data, dict) else []
    raw_book_timestamp = book_data.get("ts") if isinstance(book_data, dict) else None
    orderbook, orderbook_levels, orderbook_warnings = _normalize_orderbook_levels(
        exchange,
        symbol,
        bids,
        asks,
        raw_book_timestamp,
        instrument=first("instrument") if exchange == "okx" else None,
    )
    warnings.extend(orderbook_warnings)

    if exchange == "bybit":
        ticker_fields = {
            "last": ticker.get("lastPrice"), "volume": ticker.get("turnover24h"),
            "change": ticker.get("price24hPcnt"), "mark": ticker.get("markPrice"),
            "oi": ticker.get("openInterest"), "funding": ticker.get("fundingRate"),
            "next_funding": ticker.get("nextFundingTime"),
        }
    elif exchange == "bitget":
        ticker_fields = {
            "last": ticker.get("lastPrice"), "volume": ticker.get("turnover24h"),
            "change": ticker.get("price24hPcnt"), "mark": ticker.get("markPrice"),
            "oi": oi_data.get("openInterest"), "funding": funding_data.get("fundingRate"),
            "next_funding": funding_data.get("nextUpdate"),
        }
    else:
        ticker_fields = {
            "last": ticker.get("last"), "volume": ticker.get("volCcy24h"),
            "change": None, "mark": ticker.get("last"),
            "oi": oi_data.get("oi"), "funding": funding_data.get("fundingRate"),
            "next_funding": funding_data.get("nextFundingTime"),
        }

    required = ["ticker", "candles", "book"]
    if exchange in {"bitget", "okx"}:
        required.extend(["oi", "funding"])
    if exchange == "okx":
        required.append("instrument")
    missing = [key for key in required if key not in raw]
    if missing:
        warnings.append("missing_sources:" + ",".join(missing))

    last = _float(ticker_fields["last"])
    mark = _float(ticker_fields["mark"])
    oi = _float(ticker_fields["oi"])
    quote_volume = _float(ticker_fields["volume"])
    if exchange == "okx" and quote_volume is not None and last is not None:
        # OKX SWAP volCcy24h is base-currency volume; estimate quote turnover.
        quote_volume = quote_volume * last
    oi_notional = oi * mark if oi is not None and mark is not None else None

    now_ms = int(time.time() * 1000)
    snapshot = {
        "exchange": exchange, "symbol": symbol, "interval": interval,
        "retrieved_at": datetime.fromtimestamp(now_ms / 1000, timezone.utc).isoformat(),
        "ticker": {
            "last_price": last, "quote_volume_24h_usdt": quote_volume,
            "price_change_pct_24h": _float(ticker_fields["change"]),
        },
        "derivatives": {
            "open_interest": oi, "open_interest_notional_estimate": oi_notional,
            "mark_price": mark, "funding_rate": _float(ticker_fields["funding"]),
            "next_funding_time_ms": int(ticker_fields["next_funding"]) if str(ticker_fields["next_funding"] or "").isdigit() else None,
        },
        "orderbook": orderbook, "orderbook_levels": orderbook_levels, "candles": candles,
        "quality": {
            "status": "degraded" if warnings or errors else "ok",
            "warnings": warnings, "source_errors": errors, "candle_count": len(candles),
        },
        "notice": "Public exchange market data. Metrics and units differ by venue; open-interest notional is an estimate where calculated. Compare only after instrument and contract-size normalization.",
    }
    snapshot["quality"] = assess_snapshot_quality(
        snapshot, now_ms=now_ms, minimum_candles=20
    )
    return snapshot
