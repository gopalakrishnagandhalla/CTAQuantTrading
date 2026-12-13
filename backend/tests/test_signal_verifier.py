import unittest

from app.signal_verifier import verify_research_candidate


def valid_inputs():
    setup = {
        "status": "research_candidate_not_a_signal",
        "side": "long",
        "entry_reference": 100.0,
        "invalidation": 98.0,
        "target_reference": 106.0,
        "risk_reward": 3.0,
        "confluence": {"aligned_factors": 4, "conflicting_factors": 0, "available_factors": 6},
    }
    primary = {
        "latest_close": 100.0,
        "directional_bias": "bullish",
        "indicators": {"ema20": 99.0, "ema50": 98.0},
    }
    quality = {"analysis_eligible": True}
    mtf = {
        "status": "aligned",
        "confirmed_for_research": True,
        "timeframes": [
            {"timeframe": "5m", "status": "ok", "directional_bias": "bullish"},
            {"timeframe": "15m", "status": "ok", "directional_bias": "bullish"},
            {"timeframe": "1h", "status": "ok", "directional_bias": "bullish"},
        ],
    }
    liquidity = {
        "status": "pass",
        "quantity_unit": "base_asset",
        "spread_bps": 2.0,
        "visible_depth_usdt_on_side": 50000.0,
        "orderbook_age_seconds": 1.0,
        "limits": {
            "max_spread_bps": 8.0, "max_slippage_bps": 10.0,
            "min_visible_depth_usdt": 10000.0, "max_book_age_seconds": 5.0,
        },
        "slippage_estimate": {"slippage_bps_including_half_spread": 3.0},
    }
    funding = {
        "status": "pass", "funding_rate": 0.0001,
        "maximum_adverse_funding_bps_per_interval": 5.0,
    }
    return setup, primary, quality, mtf, liquidity, funding


class IndependentVerifierTests(unittest.TestCase):
    def test_all_independent_checks_pass_but_not_signal_approved(self):
        setup, primary, quality, mtf, liquidity, funding = valid_inputs()
        result = verify_research_candidate(
            setup=setup, primary_analysis=primary, data_quality=quality,
            multi_timeframe=mtf, liquidity=liquidity, funding=funding,
        )
        self.assertEqual(result["status"], "research_filters_passed_not_a_signal")
        self.assertTrue(result["verified_for_research"])
        self.assertFalse(result["signal_approved"])
        self.assertFalse(result["execution_enabled"])
        self.assertTrue(result["verification_id"])

    def test_conflicting_timeframe_rejects_candidate(self):
        setup, primary, quality, mtf, liquidity, funding = valid_inputs()
        mtf = {"status": "conflicted", "confirmed_for_research": False}
        result = verify_research_candidate(
            setup=setup, primary_analysis=primary, data_quality=quality,
            multi_timeframe=mtf, liquidity=liquidity, funding=funding,
        )
        self.assertEqual(result["status"], "rejected_or_unverified")
        self.assertIn("multi_timeframe_alignment", [x["check"] for x in result["checks"] if not x["passed"]])

    def test_mismatched_ema_values_fail_independent_bias_recheck(self):
        setup, primary, quality, mtf, liquidity, funding = valid_inputs()
        primary["indicators"] = {"ema20": 101.0, "ema50": 102.0}
        result = verify_research_candidate(
            setup=setup, primary_analysis=primary, data_quality=quality,
            multi_timeframe=mtf, liquidity=liquidity, funding=funding,
        )
        failed = [item["check"] for item in result["checks"] if not item["passed"]]
        self.assertIn("independent_ema_bias", failed)
        self.assertFalse(result["verified_for_research"])

    def test_invalid_stop_target_geometry_rejected(self):
        setup, primary, quality, mtf, liquidity, funding = valid_inputs()
        setup["target_reference"] = 99.0
        result = verify_research_candidate(
            setup=setup, primary_analysis=primary, data_quality=quality,
            multi_timeframe=mtf, liquidity=liquidity, funding=funding,
        )
        self.assertFalse(result["verified_for_research"])
        self.assertIn("risk_geometry", [x["check"] for x in result["checks"] if not x["passed"]])


if __name__ == "__main__":
    unittest.main()
