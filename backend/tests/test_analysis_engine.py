import math
import unittest

from app.analysis_engine import analyze_candles, _fair_value_gaps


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

    def test_exposes_expanded_indicator_and_volume_diagnostics(self):
        result = analyze_candles(make_candles(220))
        indicators = result["indicators"]
        self.assertIsNotNone(indicators["ema200"])
        self.assertIsNotNone(indicators["macd"]["line"])
        self.assertIsNotNone(indicators["macd"]["signal"])
        self.assertIsNotNone(indicators["bollinger_bands"]["width_percent"])
        self.assertIsNotNone(indicators["adx14"]["adx"])
        self.assertIsNotNone(indicators["volume"]["relative_volume"])
        self.assertIn("ema20_slope_percent", indicators)

    def test_confluence_is_explainable_and_not_a_probability(self):
        result = analyze_candles(make_candles(220))
        confluence = result["setup_research"]["confluence"]
        self.assertEqual(confluence["total_factors"], 6)
        self.assertIn("factors", confluence)
        self.assertIn("not a probability", confluence["interpretation"].lower())
        self.assertNotIn("win_probability", confluence)

    def test_latest_candle_diagnostics_are_descriptive(self):
        result = analyze_candles(make_candles())
        diagnostics = result["candle_diagnostics"]
        self.assertIn("patterns", diagnostics)
        self.assertIn("body_percent_of_range", diagnostics)
        self.assertIn("range_atr_multiple", diagnostics)
        self.assertIn("not standalone entry triggers", diagnostics["note"])

    def test_fvg_lifecycle_marks_later_fill(self):
        candles = [{
            "open": 99.5, "high": 101.0, "low": 99.0,
            "close": 100.5, "volume": 100.0,
        } for _ in range(60)]
        candles[10] = {
            "open": 99.0, "high": 100.0, "low": 98.0,
            "close": 99.5, "volume": 100.0,
        }
        candles[11] = {
            "open": 99.5, "high": 100.5, "low": 98.5,
            "close": 100.0, "volume": 100.0,
        }
        candles[12] = {
            "open": 102.2, "high": 103.0, "low": 102.0,
            "close": 102.5, "volume": 100.0,
        }
        candles[13] = {
            "open": 102.0, "high": 102.5, "low": 101.0,
            "close": 101.5, "volume": 100.0,
        }
        candles[14] = {
            "open": 101.5, "high": 102.0, "low": 99.5,
            "close": 100.0, "volume": 100.0,
        }
        gaps = _fair_value_gaps(candles)
        target = next(gap for gap in gaps if gap["formed_at_index"] == 12)
        self.assertEqual(target["type"], "bullish")
        self.assertEqual(target["mitigation_status"], "filled")
        self.assertEqual(target["mitigated_at_index"], 14)
        self.assertEqual(target["age_candles"], 47)

    def test_does_not_publish_approved_signal(self):
        result = analyze_candles(make_candles())
        self.assertNotEqual(result["setup_research"]["status"], "approved")


if __name__ == "__main__":
    unittest.main()
