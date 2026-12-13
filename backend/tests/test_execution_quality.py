import unittest

from app.execution_quality import evaluate_funding, evaluate_liquidity_and_slippage


def snapshot(*, quantity_unit="base_asset", rate=0.0001):
    return {
        "ticker": {"last_price": 100.0},
        "derivatives": {"funding_rate": rate, "next_funding_time_ms": 2000000000000},
        "orderbook": {
            "best_bid": 99.95, "best_ask": 100.05, "mid_price": 100.0,
            "spread_bps": 10.0, "bid_depth_notional": 10005.0,
            "ask_depth_notional": 10005.0,
        },
        "orderbook_levels": {
            "quantity_unit": quantity_unit,
            "bids": [[99.95, 100.0]],
            "asks": [[100.05, 100.0]],
            "timestamp_ms": 100000,
        },
    }


class LiquidityAndSlippageTests(unittest.TestCase):
    def test_visible_book_walk_estimates_vwap_and_passes_limits(self):
        result = evaluate_liquidity_and_slippage(
            snapshot(), "long", test_notional_usdt=1000.0,
            max_spread_bps=12.0, max_slippage_bps=6.0,
            min_visible_depth_usdt=5000.0, now_ms=101000,
        )
        self.assertEqual(result["status"], "pass")
        self.assertAlmostEqual(result["slippage_estimate"]["average_fill_price"], 100.05)
        self.assertAlmostEqual(result["slippage_estimate"]["slippage_bps_including_half_spread"], 5.0)

    def test_unverified_quantity_unit_fails_closed(self):
        result = evaluate_liquidity_and_slippage(
            snapshot(quantity_unit="contracts_unconverted"), "long",
            now_ms=101000,
        )
        self.assertEqual(result["status"], "blocked")
        self.assertIn("orderbook_quantity_unit_not_verified_as_base_asset", result["blocking_reasons"])
        self.assertIsNone(result["visible_depth_usdt_on_side"])
        self.assertIsNone(result["slippage_estimate"])

    def test_stale_orderbook_fails_closed(self):
        result = evaluate_liquidity_and_slippage(snapshot(), "short", now_ms=110000)
        self.assertIn("orderbook_stale:10.000_seconds", result["blocking_reasons"])

    def test_insufficient_depth_for_test_order_fails(self):
        data = snapshot()
        data["orderbook_levels"]["asks"] = [[100.05, 1.0]]
        result = evaluate_liquidity_and_slippage(
            data, "long", test_notional_usdt=1000.0,
            min_visible_depth_usdt=0, max_spread_bps=12,
            now_ms=101000,
        )
        self.assertEqual(result["status"], "blocked")
        self.assertIn("insufficient_visible_depth_for_test_notional", result["blocking_reasons"])


class FundingConfirmationTests(unittest.TestCase):
    def test_positive_funding_is_adverse_for_long(self):
        result = evaluate_funding(snapshot(rate=0.001), "long", max_adverse_funding_bps=5)
        self.assertEqual(result["status"], "blocked")
        self.assertAlmostEqual(result["adverse_funding_bps_per_interval"], 10.0)

    def test_positive_funding_is_received_by_short(self):
        result = evaluate_funding(snapshot(rate=0.001), "short", max_adverse_funding_bps=5)
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["payment_direction"], "candidate_side_receives")

    def test_missing_funding_blocks(self):
        data = snapshot()
        data["derivatives"]["funding_rate"] = None
        result = evaluate_funding(data, "long")
        self.assertEqual(result["status"], "blocked")
        self.assertIn("funding_rate_unavailable", result["blocking_reasons"])


if __name__ == "__main__":
    unittest.main()
