import unittest

from app.multi_timeframe import build_multi_timeframe_confirmation, timeframe_stack


class MultiTimeframeTests(unittest.TestCase):
    def test_supported_timeframe_stacks(self):
        self.assertEqual(timeframe_stack("15m"), ("5m", "15m", "1h"))
        self.assertEqual(timeframe_stack("1d"), ("4h", "1d", "1w"))

    def test_all_three_timeframes_must_align_with_candidate(self):
        reports = [
            {"timeframe": "5m", "status": "ok", "directional_bias": "bullish"},
            {"timeframe": "15m", "status": "ok", "directional_bias": "bullish"},
            {"timeframe": "1h", "status": "ok", "directional_bias": "bullish"},
        ]
        result = build_multi_timeframe_confirmation(reports, "long")
        self.assertEqual(result["status"], "aligned")
        self.assertTrue(result["confirmed_for_research"])

    def test_conflicting_higher_timeframe_blocks_confirmation(self):
        reports = [
            {"timeframe": "5m", "status": "ok", "directional_bias": "bullish"},
            {"timeframe": "15m", "status": "ok", "directional_bias": "bullish"},
            {"timeframe": "1h", "status": "ok", "directional_bias": "bearish"},
        ]
        result = build_multi_timeframe_confirmation(reports, "long")
        self.assertEqual(result["status"], "conflicted")
        self.assertFalse(result["confirmed_for_research"])
        self.assertIn("timeframe_bias_not_aligned:1h", result["blocking_reasons"])

    def test_missing_timeframe_data_blocks_confirmation(self):
        reports = [
            {"timeframe": "5m", "status": "ok", "directional_bias": "bullish"},
            {"timeframe": "15m", "status": "blocked", "directional_bias": None},
            {"timeframe": "1h", "status": "ok", "directional_bias": "bullish"},
        ]
        result = build_multi_timeframe_confirmation(reports, "long")
        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(result["confirmed_for_research"])
        self.assertTrue(any(x.startswith("timeframe_data_unavailable") for x in result["blocking_reasons"]))


if __name__ == "__main__":
    unittest.main()
