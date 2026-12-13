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
    primary = {"latest_close": 100.0, "directional_bias": "bullish"}
    quality = {"analysis_eligible": True}
    mtf = {"status": "aligned", "confirmed_for_research": True}
    liquidity = {"status": "pass"}
    funding = {"status": "pass"}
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
