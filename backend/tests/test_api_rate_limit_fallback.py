import unittest
from unittest.mock import AsyncMock, patch

from app import main
from app.providers import ProviderError


class InstrumentRegistryRateLimitFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_exchange_registry_remains_available_without_coingecko(self):
        metadata = {
            "binance": [{
                "symbol": "BTCUSDT",
                "baseAsset": "BTC",
                "quoteAsset": "USDT",
                "marginAsset": "USDT",
                "contractType": "PERPETUAL",
                "status": "TRADING",
                "filters": [
                    {"filterType": "PRICE_FILTER", "tickSize": "0.1"},
                    {"filterType": "LOT_SIZE", "minQty": "0.001", "stepSize": "0.001"},
                ],
            }],
            "bybit": [],
            "bitget": [],
            "okx": [],
        }
        provider_status = {
            "binance": {"status": "ok", "instrument_count": 1},
            "bybit": {"status": "ok", "instrument_count": 0},
            "bitget": {"status": "error", "instrument_count": 0, "error": "HTTP 429"},
            "okx": {"status": "ok", "instrument_count": 0},
        }
        with (
            patch.object(
                main,
                "discover_coingecko_with_status",
                new=AsyncMock(side_effect=ProviderError("CoinGecko rate limit reached (HTTP 429).")),
            ),
            patch.object(
                main,
                "fetch_futures_metadata_with_status",
                new=AsyncMock(return_value=(metadata, provider_status)),
            ),
        ):
            result = await main.instrument_registry(per_page=5, page=1)

        self.assertEqual(result["identity_provider_status"]["status"], "unavailable")
        self.assertEqual(result["summary"]["total"], 1)
        self.assertEqual(result["summary"]["unmatched"], 1)
        self.assertIsNone(result["instruments"][0]["canonical_asset_id"])
        self.assertEqual(result["exchange_provider_status"]["bitget"]["status"], "error")
        self.assertTrue(any("identity enrichment is unavailable" in item for item in result["warnings"]))
        self.assertTrue(any("bitget metadata provider error: HTTP 429" in item for item in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
