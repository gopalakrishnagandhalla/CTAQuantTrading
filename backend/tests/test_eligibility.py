import unittest

from app.eligibility import verify_contracts


class FuturesEligibilityTests(unittest.TestCase):
    def test_binance_active_usdt_perpetual_is_eligible(self):
        data = {"binance": [{
            "symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT",
            "contractType": "PERPETUAL", "status": "TRADING",
        }]}
        result = verify_contracts(data, {"BTC"})
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].eligible)

    def test_non_usdt_contract_is_rejected(self):
        data = {"binance": [{
            "symbol": "BTCBUSD", "baseAsset": "BTC", "quoteAsset": "BUSD",
            "contractType": "PERPETUAL", "status": "TRADING",
        }]}
        result = verify_contracts(data, {"BTC"})
        self.assertFalse(result[0].eligible)
        self.assertEqual(result[0].reason, "quote_asset_not_usdt")

    def test_bybit_linear_perpetual_is_recognized(self):
        data = {"bybit": [{
            "symbol": "ETHUSDT", "baseCoin": "ETH", "quoteCoin": "USDT",
            "contractType": "LinearPerpetual", "status": "Trading",
        }]}
        result = verify_contracts(data, {"ETH"})
        self.assertTrue(result[0].eligible)

    def test_unrequested_base_asset_is_ignored(self):
        data = {"binance": [{
            "symbol": "SOLUSDT", "baseAsset": "SOL", "quoteAsset": "USDT",
            "contractType": "PERPETUAL", "status": "TRADING",
        }]}
        self.assertEqual(verify_contracts(data, {"BTC"}), [])


if __name__ == "__main__":
    unittest.main()
