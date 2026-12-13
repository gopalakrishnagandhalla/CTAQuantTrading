import math
import unittest

from app.analysis_engine import analyze_candles


def make_candles(count=100):
    candles = []
    for i in range(count):
        close = 100 + i * 0.5 + math.sin(i * 0.7) * 2.0
        candles.append({
            "open": close - 0.2, "high": close + 0.5, "low": close - 0.5,
            "close": close, "volume": 1000, "timestamp_ms": i * 900000,
        })
    return candles


class AnalysisEngineTests(unittest.TestCase):
    def test_detects_bullish_alignment_and_candidate_only(self):
        result = analyze_candles(make_candles())
        self.assertEqual(result["directional_bias"], "bullish")
        self.assertEqual(result["market_regime"], "directional_trend")
        self.assertEqual(result["setup_research"]["side"], "long")
        self.assertEqual(result["setup_research"]["status"], "research_candidate_not_a_signal")

    def test_returns_structure_liquidity_and_zone_sections(self):
        result = analyze_candles(make_candles())
        self.assertIn("events", result["market_structure"])
        self.assertIn("equal_highs", result["liquidity_pools"])
        self.assertIn("support", result["support_resistance"])
        self.assertIn("fair_value_gaps", result)

    def test_requires_minimum_history(self):
        with self.assertRaises(ValueError):
            analyze_candles(make_candles(40))

    def test_rejects_invalid_rr(self):
        with self.assertRaises(ValueError):
            analyze_candles(make_candles(), 7)

    def test_rejects_inconsistent_ohlc(self):
        candles = make_candles()
        candles[-1]["high"] = candles[-1]["close"] - 1
        with self.assertRaises(ValueError):
            analyze_candles(candles)

    def test_does_not_publish_approved_signal(self):
        result = analyze_candles(make_candles())
        self.assertNotEqual(result["setup_research"]["status"], "approved")


if __name__ == "__main__":
    unittest.main()
