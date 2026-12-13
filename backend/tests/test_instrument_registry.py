import unittest

from app.instrument_registry import build_instrument_registry, normalize_instrument, summarize_registry


ASSETS = [
    {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin"},
    {"id": "ethereum", "symbol": "eth", "name": "Ethereum"},
]


class InstrumentRegistryTests(unittest.TestCase):
    def test_binance_filters_are_normalized_without_fake_contract_multiplier(self):
        item = {
            "symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT",
            "marginAsset": "USDT", "contractType": "PERPETUAL", "status": "TRADING",
            "onboardDate": "1600000000000", "deliveryDate": "4133404800000",
            "filters": [
                {"filterType": "PRICE_FILTER", "tickSize": "0.10"},
                {"filterType": "LOT_SIZE", "minQty": "0.001", "maxQty": "1000", "stepSize": "0.001"},
                {"filterType": "MIN_NOTIONAL", "notional": "5"},
            ],
        }
        result = normalize_instrument("binance", item, ASSETS)
        self.assertTrue(result["eligible_usdt_linear_perpetual"])
        self.assertEqual(result["canonical_asset_id"], "coingecko:bitcoin")
        self.assertEqual(result["price_tick_size"], 0.1)
        self.assertEqual(result["quantity_step"], 0.001)
        self.assertEqual(result["order_quantity_unit"], "base_asset")
        self.assertIsNone(result["contract_multiplier"])

    def test_bybit_linear_contract_specs_are_normalized(self):
        item = {
            "symbol": "ETHUSDT", "baseCoin": "ETH", "quoteCoin": "USDT",
            "settleCoin": "USDT", "contractType": "LinearPerpetual", "status": "Trading",
            "priceFilter": {"tickSize": "0.01"},
            "lotSizeFilter": {
                "qtyStep": "0.01", "minOrderQty": "0.01",
                "maxOrderQty": "10000", "maxMktOrderQty": "5000",
                "minNotionalValue": "5",
            },
        }
        result = normalize_instrument("bybit", item, ASSETS)
        self.assertTrue(result["eligible_usdt_linear_perpetual"])
        self.assertEqual(result["quantity_step"], 0.01)
        self.assertEqual(result["min_order_notional_usdt"], 5.0)

    def test_bitget_size_multiplier_is_quantity_step_not_contract_multiplier(self):
        item = {
            "symbol": "BTCUSDT", "baseCoin": "BTC", "quoteCoin": "USDT",
            "supportMarginCoins": ["USDT"], "symbolType": "perpetual",
            "symbolStatus": "normal", "priceEndStep": "1", "pricePlace": "2",
            "sizeMultiplier": "0.001", "minTradeNum": "0.001",
            "maxOrderQty": "1000", "maxMarketOrderQty": "500", "minTradeUSDT": "5",
        }
        result = normalize_instrument("bitget", item, ASSETS)
        self.assertTrue(result["eligible_usdt_linear_perpetual"])
        self.assertEqual(result["price_tick_size"], 0.01)
        self.assertEqual(result["quantity_step"], 0.001)
        self.assertIsNone(result["contract_multiplier"])

    def test_okx_contract_value_is_kept_distinct_from_lot_size(self):
        item = {
            "instId": "BTC-USDT-SWAP", "instType": "SWAP", "ctType": "linear",
            "baseCcy": "", "quoteCcy": "", "settleCcy": "USDT", "state": "live",
            "ctVal": "0.01", "ctValCcy": "BTC", "ctMult": "",
            "tickSz": "0.1", "lotSz": "1", "minSz": "1",
            "maxLmtSz": "500000", "maxMktSz": "100000",
        }
        result = normalize_instrument("okx", item, ASSETS)
        self.assertTrue(result["eligible_usdt_linear_perpetual"])
        self.assertEqual(result["order_quantity_unit"], "contracts")
        self.assertEqual(result["base_quantity_per_contract"], 0.01)
        self.assertEqual(result["quantity_step"], 1.0)
        self.assertEqual(result["contract_value"], 0.01)

    def test_duplicate_ticker_is_ambiguous_and_never_auto_selected(self):
        duplicate_assets = ASSETS + [
            {"id": "bitcoin-cash-like", "symbol": "btc", "name": "Other BTC ticker"}
        ]
        item = {
            "symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT",
            "marginAsset": "USDT", "contractType": "PERPETUAL", "status": "TRADING",
            "filters": [
                {"filterType": "PRICE_FILTER", "tickSize": "0.1"},
                {"filterType": "LOT_SIZE", "minQty": "0.001", "stepSize": "0.001"},
            ],
        }
        result = normalize_instrument("binance", item, duplicate_assets)
        self.assertEqual(result["canonical_mapping_status"], "ambiguous")
        self.assertIsNone(result["canonical_asset_id"])
        self.assertEqual(len(result["canonical_candidates"]), 2)

    def test_registry_only_returns_eligible_usdt_linear_perpetuals(self):
        metadata = {
            "binance": [
                {
                    "symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT",
                    "marginAsset": "USDT", "contractType": "PERPETUAL", "status": "TRADING",
                    "filters": [
                        {"filterType": "PRICE_FILTER", "tickSize": "0.1"},
                        {"filterType": "LOT_SIZE", "minQty": "0.001", "stepSize": "0.001"},
                    ],
                },
                {
                    "symbol": "BTCUSDT_240628", "baseAsset": "BTC", "quoteAsset": "USDT",
                    "marginAsset": "USDT", "contractType": "CURRENT_QUARTER", "status": "TRADING",
                    "filters": [],
                },
            ]
        }
        result = build_instrument_registry(metadata, ASSETS)
        self.assertEqual(len(result), 1)
        summary = summarize_registry(result)
        self.assertEqual(summary["matched"], 1)
        self.assertEqual(summary["by_exchange"]["binance"], 1)


if __name__ == "__main__":
    unittest.main()
