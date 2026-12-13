import unittest

from app.classification import classify_asset


class ClassificationTests(unittest.TestCase):
    def test_stablecoin_is_flagged(self):
        reasons = classify_asset({"id": "tether", "symbol": "usdt", "name": "Tether"})
        self.assertIn("stablecoin_symbol_match", reasons)

    def test_regular_asset_is_not_flagged(self):
        self.assertEqual(classify_asset({"id": "bitcoin", "symbol": "btc", "name": "Bitcoin"}), [])

    def test_wrapped_asset_is_flagged(self):
        reasons = classify_asset({"id": "wrapped-bitcoin", "symbol": "wbtc", "name": "Wrapped Bitcoin"})
        self.assertIn("possible_wrapped_asset", reasons)


if __name__ == "__main__":
    unittest.main()
