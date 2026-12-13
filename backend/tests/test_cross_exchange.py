import unittest

from app.cross_exchange import _liquidity_score


class LiquidityScoreTests(unittest.TestCase):
    def test_score_is_bounded_and_transparent(self):
        snap = {
            "ticker": {"quote_volume_24h_usdt": 1_000_000},
            "orderbook": {"spread_bps": 2, "bid_depth_notional": 100_000, "ask_depth_notional": 100_000},
        }
        result = _liquidity_score(snap)
        self.assertGreaterEqual(result["score"], 0)
        self.assertLessEqual(result["score"], 100)
        self.assertEqual(result["status"], "heuristic_only")

    def test_missing_data_returns_no_score(self):
        result = _liquidity_score({"ticker": {}, "orderbook": None})
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"], "insufficient_data")

    def test_data_quality_block_prevents_liquidity_score(self):
        snap = {
            "ticker": {"quote_volume_24h_usdt": 1_000_000},
            "orderbook": {"spread_bps": 2, "bid_depth_notional": 100_000, "ask_depth_notional": 100_000},
            "quality": {"status": "blocked", "blocking_reasons": ["candle_gaps_detected:2"]},
        }
        result = _liquidity_score(snap)
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"], "blocked_by_data_quality")
        self.assertIn("candle_gaps_detected:2", result["reasons"])


if __name__ == "__main__":
    unittest.main()
