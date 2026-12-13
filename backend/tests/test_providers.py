import time
import unittest
from unittest.mock import AsyncMock, call, patch

import httpx

from app import providers
from app.providers import (
    ProviderError,
    _exchange_metadata_rows,
    _get_bybit_linear_instruments,
    discover_coingecko_with_status,
    fetch_futures_metadata_with_status,
)


class BybitInstrumentPaginationTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_all_cursor_pages(self):
        client = object()
        responses = [
            {"retCode": 0, "result": {"list": [{"symbol": "AAAUSDT"}], "nextPageCursor": "cursor-2"}},
            {"retCode": 0, "result": {"list": [{"symbol": "BBBUSDT"}], "nextPageCursor": ""}},
        ]
        with patch("app.providers._get_json", new=AsyncMock(side_effect=responses)) as get_json:
            rows = await _get_bybit_linear_instruments(client)
        self.assertEqual([row["symbol"] for row in rows], ["AAAUSDT", "BBBUSDT"])
        self.assertEqual(get_json.await_count, 2)
        self.assertEqual(get_json.await_args_list[0], call(
            client, "https://api.bybit.com/v5/market/instruments-info",
            {"category": "linear", "limit": "1000"},
        ))
        self.assertEqual(get_json.await_args_list[1], call(
            client, "https://api.bybit.com/v5/market/instruments-info",
            {"category": "linear", "limit": "1000", "cursor": "cursor-2"},
        ))

    async def test_rejects_repeated_cursor_instead_of_looping(self):
        client = object()
        response = {"retCode": 0, "result": {"list": [], "nextPageCursor": "same"}}
        with patch("app.providers._get_json", new=AsyncMock(return_value=response)):
            with self.assertRaises(ProviderError):
                await _get_bybit_linear_instruments(client)


class CoinGeckoCacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        providers._COINGECKO_CACHE.clear()

    async def asyncTearDown(self):
        providers._COINGECKO_CACHE.clear()

    async def test_success_is_cached_for_following_requests(self):
        rows = [{"id": "bitcoin", "symbol": "btc", "name": "Bitcoin"}]
        with patch("app.providers._fetch_coingecko_page", new=AsyncMock(return_value=rows)) as fetch:
            first, first_status = await discover_coingecko_with_status(per_page=5, page=1)
            second, second_status = await discover_coingecko_with_status(per_page=5, page=1)

        self.assertEqual(first, rows)
        self.assertEqual(second, rows)
        self.assertEqual(first_status["status"], "live")
        self.assertEqual(second_status["status"], "fresh_cache")
        self.assertEqual(fetch.await_count, 1)

    async def test_rate_limit_uses_stale_cache_and_marks_it_stale(self):
        rows = [{"id": "bitcoin", "symbol": "btc", "name": "Bitcoin"}]
        providers._COINGECKO_CACHE[(5, 1)] = (time.monotonic() - 600, rows)
        with patch(
            "app.providers._fetch_coingecko_page",
            new=AsyncMock(side_effect=ProviderError("CoinGecko rate limit reached (HTTP 429).")),
        ):
            result, status = await discover_coingecko_with_status(per_page=5, page=1)

        self.assertEqual(result, rows)
        self.assertEqual(status["status"], "stale_cache")
        self.assertIn("429", status["warning"])

    async def test_rate_limit_without_cache_is_reported(self):
        with patch(
            "app.providers._fetch_coingecko_page",
            new=AsyncMock(side_effect=ProviderError("CoinGecko rate limit reached (HTTP 429).")),
        ):
            with self.assertRaisesRegex(ProviderError, "429"):
                await discover_coingecko_with_status(per_page=5, page=1)


class ExchangeMetadataProviderStatusTests(unittest.IsolatedAsyncioTestCase):
    def test_normalizes_binance_envelope(self):
        self.assertEqual(
            _exchange_metadata_rows("binance", {"symbols": [{"symbol": "BTCUSDT"}]}),
            [{"symbol": "BTCUSDT"}],
        )

    def test_validates_bitget_and_okx_success_codes(self):
        self.assertEqual(
            _exchange_metadata_rows("bitget", {"code": "00000", "data": [{"symbol": "BTCUSDT"}]}),
            [{"symbol": "BTCUSDT"}],
        )
        self.assertEqual(
            _exchange_metadata_rows("okx", {"code": "0", "data": [{"instId": "BTC-USDT-SWAP"}]}),
            [{"instId": "BTC-USDT-SWAP"}],
        )

    def test_rejects_exchange_error_envelopes_instead_of_counting_them_as_empty(self):
        with self.assertRaisesRegex(ProviderError, "Bitget.*400"):
            _exchange_metadata_rows("bitget", {"code": "400", "msg": "invalid"})
        with self.assertRaisesRegex(ProviderError, "OKX.*500"):
            _exchange_metadata_rows("okx", {"code": "500", "msg": "internal"})

    async def test_fetch_reports_each_exchange_and_keeps_successful_venues(self):
        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

        async def fake_get_json(client, url, params=None):
            if "fapi.binance.com" in url:
                return {"symbols": [{"symbol": "BTCUSDT"}]}
            if "api.bitget.com" in url:
                return {"code": "00000", "data": [{"symbol": "ETHUSDT"}]}
            if "www.okx.com" in url:
                raise httpx.ConnectError("provider unreachable")
            raise AssertionError(f"Unexpected URL: {url}")

        with (
            patch("app.providers.httpx.AsyncClient", return_value=FakeClient()),
            patch("app.providers._get_json", new=AsyncMock(side_effect=fake_get_json)),
            patch(
                "app.providers._get_bybit_linear_instruments",
                new=AsyncMock(return_value=[{"symbol": "SOLUSDT"}]),
            ),
        ):
            metadata, statuses = await fetch_futures_metadata_with_status()

        self.assertEqual(len(metadata["binance"]), 1)
        self.assertEqual(len(metadata["bybit"]), 1)
        self.assertEqual(len(metadata["bitget"]), 1)
        self.assertEqual(metadata["okx"], [])
        self.assertEqual(statuses["binance"]["status"], "ok")
        self.assertEqual(statuses["bybit"]["status"], "ok")
        self.assertEqual(statuses["bitget"]["status"], "ok")
        self.assertEqual(statuses["okx"]["status"], "error")
        self.assertIn("provider unreachable", statuses["okx"]["error"])


if __name__ == "__main__":
    unittest.main()
