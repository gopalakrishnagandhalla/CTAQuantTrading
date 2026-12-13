from __future__ import annotations

import asyncio
from typing import Any

import httpx

from .config import COINGECKO_BASE_URL, HTTP_TIMEOUT_SECONDS


class ProviderError(RuntimeError):
    pass


async def discover_coingecko(per_page: int = 100, page: int = 1) -> list[dict[str, Any]]:
    """Fetch a ranked asset page from CoinGecko's public markets endpoint."""
    params = {
        "vs_currency": "usd",
        "order": "market_cap_desc",
        "per_page": max(1, min(per_page, 250)),
        "page": max(1, page),
        "sparkline": "false",
    }
    headers = {"accept": "application/json"}
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS, headers=headers) as client:
        try:
            response = await client.get(f"{COINGECKO_BASE_URL}/coins/markets", params=params)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"CoinGecko discovery failed: {exc}") from exc
    if not isinstance(data, list):
        raise ProviderError("CoinGecko returned an unexpected response shape")
    return data


async def _get_json(client: httpx.AsyncClient, url: str, params: dict[str, str] | None = None) -> Any:
    response = await client.get(url, params=params)
    response.raise_for_status()
    return response.json()


async def fetch_futures_metadata() -> dict[str, list[dict[str, Any]]]:
    """Read public USDT perpetual instrument metadata from supported exchanges."""
    timeout = httpx.Timeout(HTTP_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(timeout=timeout, headers={"accept": "application/json"}) as client:
        jobs = {
            "binance": _get_json(client, "https://fapi.binance.com/fapi/v1/exchangeInfo"),
            "bybit": _get_json(client, "https://api.bybit.com/v5/market/instruments-info",
                               {"category": "linear", "limit": "1000"}),
            "bitget": _get_json(client, "https://api.bitget.com/api/v2/mix/market/contracts",
                                {"productType": "USDT-FUTURES"}),
            "okx": _get_json(client, "https://www.okx.com/api/v5/public/instruments",
                             {"instType": "SWAP"}),
        }
        results = await asyncio.gather(*jobs.values(), return_exceptions=True)

    raw: dict[str, list[dict[str, Any]]] = {}
    for exchange, result in zip(jobs.keys(), results):
        if isinstance(result, Exception):
            raw[exchange] = []
            continue
        try:
            if exchange == "binance":
                raw[exchange] = result.get("symbols", [])
            elif exchange == "bybit":
                raw[exchange] = result.get("result", {}).get("list", [])
            elif exchange == "bitget":
                raw[exchange] = result.get("data", [])
            else:
                raw[exchange] = result.get("data", [])
        except AttributeError:
            raw[exchange] = []
    return raw
