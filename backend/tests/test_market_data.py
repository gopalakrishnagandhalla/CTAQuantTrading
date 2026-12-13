import unittest

from app.market_data import calculate_orderbook_metrics, normalize_klines


class MarketDataTests(unittest.TestCase):
    def test_normalizes_candles_in_ascending_order(self):
        rows = [
            [1000, "10", "12", "9", "11", "5", 1999, "55", 3],
            [2000, "11", "13", "10", "12", "6", 2999, "72", 4],
        ]
        candles = normalize_klines(rows)
        self.assertEqual(len(candles), 2)
        self.assertEqual(candles[0]["close"], 11.0)
        self.assertEqual(candles[1]["timestamp_ms"], 2000)

    def test_rejects_non_monotonic_candles(self):
        rows = [
            [2000, "10", "12", "9", "11", "5"],
            [1000, "11", "13", "10", "12", "6"],
        ]
        with self.assertRaises(ValueError):
            normalize_klines(rows)

    def test_rejects_invalid_ohlc(self):
        rows = [[1000, "10", "9", "8", "11", "5"]]
        with self.assertRaises(ValueError):
            normalize_klines(rows)

    def test_orderbook_spread_and_depth(self):
        book = {"bids": [["99", "2"], ["98", "1"]], "asks": [["101", "1"], ["102", "2"]]}
        metrics = calculate_orderbook_metrics(book)
        self.assertAlmostEqual(metrics["mid_price"], 100)
        self.assertAlmostEqual(metrics["spread_bps"], 200)
        self.assertAlmostEqual(metrics["bid_depth_notional"], 296)
        self.assertAlmostEqual(metrics["ask_depth_notional"], 305)

    def test_rejects_crossed_orderbook(self):
        with self.assertRaises(ValueError):
            calculate_orderbook_metrics({"bids": [["102", "1"]], "asks": [["101", "1"]]})


if __name__ == "__main__":
    unittest.main()
