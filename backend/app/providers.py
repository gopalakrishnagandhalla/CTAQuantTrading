from __future__ import annotations

import asyncio
import os
import time
from typing import Any

import httpx

from .config import COINGECKO_BASE_URL, HTTP_TIMEOUT_SECONDS


class ProviderError(RuntimeError):
    pass


# CoinGecko's markets data is not expected to change every few seconds.
# Keep a short in-process cache and allow stale data during provider outages.
# Render Free may restart or sleep, so this cache is intentionally best-effort.
_COINGECKO_CACHE_TTL_SECONDS = 300
_COINGECKO_STALE_TTL_SECONDS = 24 * 60 * 60
_COINGECKO_CACHE: dict[tuple[int, int], tuple[float, list[dict[str, Any]]]] = {}
_COINGECKO_LOCK = asyncio.Lock()


def _coingecko_headers() -> dict[str, str]:
    headers = {"accept": "application/json"}
    api_key = os.getenv("COINGECKO_API_KEY", "").strip()
    if api_key:
        headers["x-cg-demo-api-key"] = api_key
    return headers


async def _fetch_coingecko_page(per_page: int, page: int) -> list[dict[str, Any]]:
    params = {
        "vs_currency": "usd",
        "order": "market_cap_desc",
        "per_page": per_page,
        "page": page,
        "sparkline": "false",
    }
    async with httpx.AsyncClient(
        timeout=HTTP_TIMEOUT_SECONDS, headers=_coingecko_headers()
    ) as client:
        try:
            response = await client.get(
                f"{COINGECKO_BASE_URL}/coins/markets", params=params
            )
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                suffix = f" Retry-After: {retry_after}." if retry_after else ""
                raise ProviderError(
                    "CoinGecko rate limit reached (HTTP 429). Avoid repeated refreshes "
                    "and let the provider limit reset." + suffix
                )
            response.raise_for_status()
            data = response.json()
        except ProviderError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            code = f"HTTP {status}" if status else type(exc).__name__
            raise ProviderError(f"CoinGecko discovery failed ({code}): {exc}") from exc

    if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
        raise ProviderError("CoinGecko returned an unexpected response shape")
    return data


async def discover_coingecko_with_status(
    per_page: int = 100, page: int = 1
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch a ranked asset page, using a short cache and stale-on-error fallback."""
    safe_per_page = max(1, min(per_page, 250))
    safe_page = max(1, page)
    cache_key = (safe_per_page, safe_page)
    now = time.monotonic()
    cached = _COINGECKO_CACHE.get(cache_key)

    if cached and now - cached[0] <= _COINGECKO_CACHE_TTL_SECONDS:
        age = max(0, int(now - cached[0]))
        return [dict(item) for item in cached[1]], {
            "provider": "CoinGecko",
            "status": "fresh_cache",
            "cache_age_seconds": age,
        }

    async with _COINGECKO_LOCK:
        # Another request may have refreshed the cache while this request waited.
        now = time.monotonic()
        cached = _COINGECKO_CACHE.get(cache_key)
        if cached and now - cached[0] <= _COINGECKO_CACHE_TTL_SECONDS:
            age = max(0, int(now - cached[0]))
            return [dict(item) for item in cached[1]], {
                "provider": "CoinGecko",
                "status": "fresh_cache",
                "cache_age_seconds": age,
            }

        try:
            data = await _fetch_coingecko_page(safe_per_page, safe_page)
        except ProviderError as exc:
            cached = _COINGECKO_CACHE.get(cache_key)
            age = int(time.monotonic() - cached[0]) if cached else None
            if cached and age is not None and age <= _COINGECKO_STALE_TTL_SECONDS:
                return [dict(item) for item in cached[1]], {
                    "provider": "CoinGecko",
                    "status": "stale_cache",
                    "cache_age_seconds": max(0, age),
                    "warning": str(exc),
                }
            raise

        _COINGECKO_CACHE[cache_key] = (time.monotonic(), [dict(item) for item in data])
        return data, {
            "provider": "CoinGecko",
            "status": "live",
            "cache_age_seconds": 0,
        }


async def discover_coingecko(per_page: int = 100, page: int = 1) -> list[dict[str, Any]]:
    """Compatibility wrapper returning only the asset rows."""
    assets, _ = await discover_coingecko_with_status(per_page=per_page, page=page)
    return assets


async def _get_json(client: httpx.AsyncClient, url: str, params: dict[str, str] | None = None) -> Any:
    response = await client.get(url, params=params)
    response.raise_for_status()
    return response.json()


async def _get_bybit_linear_instruments(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    """Fetch every Bybit linear instrument page using the documented cursor."""
    rows: list[dict[str, Any]] = []
    cursor: str | None = None
    seen_cursors: set[str] = set()
    for _ in range(50):
        params = {"category": "linear", "limit": "1000"}
        if cursor:
            params["cursor"] = cursor
        payload = await _get_json(
            client, "https://api.bybit.com/v5/market/instruments-info", params
        )
        if not isinstance(payload, dict) or payload.get("retCode") not in (0, None):
            raise ProviderError("Bybit instruments-info returned an unsuccessful response")
        result = payload.get("result") or {}
        page_rows = result.get("list") or []
        if not isinstance(page_rows, list):
            raise ProviderError("Bybit instruments-info returned an unexpected list shape")
        rows.extend(item for item in page_rows if isinstance(item, dict))
        next_cursor = str(result.get("nextPageCursor") or "")
        if not next_cursor:
            return rows
        if next_cursor in seen_cursors:
            raise ProviderError("Bybit instruments-info pagination cursor repeated")
        seen_cursors.add(next_cursor)
        cursor = next_cursor
    raise ProviderError("Bybit instruments-info pagination exceeded the safety limit")


def _exchange_metadata_rows(exchange: str, payload: Any) -> list[dict[str, Any]]:
    """Validate a venue's response envelope before accepting instrument rows."""
    if exchange == "binance":
        if not isinstance(payload, dict) or not isinstance(payload.get("symbols"), list):
            raise ProviderError("Binance exchangeInfo returned an unexpected response shape")
        rows = payload["symbols"]
    elif exchange == "bybit":
        if not isinstance(payload, list):
            raise ProviderError("Bybit instruments-info returned an unexpected response shape")
        rows = payload
    elif exchange == "bitget":
        if not isinstance(payload, dict):
            raise ProviderError("Bitget contracts returned an unexpected response shape")
        code = str(payload.get("code", "00000"))
        if code != "00000":
            raise ProviderError(f"Bitget contracts API returned code {code}")
        rows = payload.get("data")
        if not isinstance(rows, list):
            raise ProviderError("Bitget contracts response did not contain a data list")
    elif exchange == "okx":
        if not isinstance(payload, dict):
            raise ProviderError("OKX instruments returned an unexpected response shape")
        code = str(payload.get("code", "0"))
        if code != "0":
            raise ProviderError(f"OKX instruments API returned code {code}")
        rows = payload.get("data")
        if not isinstance(rows, list):
            raise ProviderError("OKX instruments response did not contain a data list")
    else:
        raise ProviderError(f"Unsupported exchange metadata provider: {exchange}")

    if any(not isinstance(row, dict) for row in rows):
        raise ProviderError(f"{exchange} returned a non-object instrument row")
    return rows


async def fetch_futures_metadata_with_status(
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, dict[str, Any]]]:
    """Fetch public exchange metadata and report success/failure separately per venue."""
    timeout = httpx.Timeout(HTTP_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(timeout=timeout, headers={"accept": "application/json"}) as client:
        jobs = {
            "binance": _get_json(client, "https://fapi.binance.com/fapi/v1/exchangeInfo"),
            "bybit": _get_bybit_linear_instruments(client),
            "bitget": _get_json(client, "https://api.bitget.com/api/v2/mix/market/contracts",
                                {"productType": "USDT-FUTURES"}),
            "okx": _get_json(client, "https://www.okx.com/api/v5/public/instruments",
                             {"instType": "SWAP"}),
        }
        results = await asyncio.gather(*jobs.values(), return_exceptions=True)

    metadata: dict[str, list[dict[str, Any]]] = {}
    statuses: dict[str, dict[str, Any]] = {}
    for exchange, result in zip(jobs.keys(), results):
        try:
            if isinstance(result, Exception):
                raise result
            rows = _exchange_metadata_rows(exchange, result)
            metadata[exchange] = rows
            statuses[exchange] = {
                "status": "ok" if rows else "empty",
                "instrument_count": len(rows),
            }
        except Exception as exc:
            metadata[exchange] = []
            statuses[exchange] = {
                "status": "error",
                "instrument_count": 0,
                "error": str(exc)[:300] or type(exc).__name__,
            }
    return metadata, statuses


async def fetch_futures_metadata() -> dict[str, list[dict[str, Any]]]:
    """Compatibility wrapper returning metadata while preserving prior call sites."""
    metadata, _ = await fetch_futures_metadata_with_status()
    return metadata
