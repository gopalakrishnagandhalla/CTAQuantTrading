import unittest
from datetime import datetime, timezone

from app.quality_engine import assess_snapshot_quality, select_closed_candles


INTERVAL_MS = 15 * 60 * 1000


def _snapshot(now_ms: int, *, candle_count: int = 60, last_open: int | None = None):
    current_open = (now_ms // INTERVAL_MS) * INTERVAL_MS
    expected_closed_open = current_open - INTERVAL_MS
    end = expected_closed_open if last_open is None else last_open
    start = end - (candle_count - 1) * INTERVAL_MS
    candles = []
    for index in range(candle_count):
        stamp = start + index * INTERVAL_MS
        candles.append({
            "timestamp_ms": stamp,
            "open": 100.0 + index,
            "high": 102.0 + index,
            "low": 99.0 + index,
            "close": 101.0 + index,
            "volume": 10.0,
        })
    return {
        "exchange": "binance_usdm",
        "symbol": "BTCUSDT",
        "interval": "15m",
        "retrieved_at": datetime.fromtimestamp(now_ms / 1000, timezone.utc).isoformat(),
        "ticker": {"last_price": 200.0, "quote_volume_24h_usdt": 1_000_000.0},
        "derivatives": {
            "open_interest_contracts": 1000.0,
            "funding_rate": 0.0001,
        },
        "orderbook": {
            "best_bid": 199.9,
            "best_ask": 200.1,
            "spread_bps": 10.0,
            "bid_depth_notional": 100_000.0,
            "ask_depth_notional": 90_000.0,
        },
        "candles": candles,
        "quality": {"warnings": [], "source_errors": {}},
    }


class SnapshotQualityTests(unittest.TestCase):
    def setUp(self):
        self.now_ms = 100 * INTERVAL_MS + 1000

    def test_fresh_complete_snapshot_passes_analysis_gate(self):
        result = assess_snapshot_quality(_snapshot(self.now_ms), now_ms=self.now_ms)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["analysis_eligible"])
        self.assertEqual(result["freshness"]["status"], "fresh")
        self.assertEqual(result["integrity"]["missing_intervals"], 0)
        self.assertEqual(result["candle_count"], 60)

    def test_open_forming_candle_is_excluded_from_completed_candle_selection(self):
        snapshot = _snapshot(self.now_ms)
        current_open = (self.now_ms // INTERVAL_MS) * INTERVAL_MS
        open_candle = {
            "timestamp_ms": current_open,
            "open": 160.0, "high": 162.0, "low": 159.0,
            "close": 161.0, "volume": 10.0,
        }
        snapshot["candles"].append(open_candle)
        selected = select_closed_candles(
            snapshot["candles"], "15m", now_ms=self.now_ms
        )
        self.assertEqual(len(selected), 60)
        self.assertTrue(all(row["timestamp_ms"] < current_open for row in selected))

    def test_sixty_raw_candles_but_only_fifty_nine_closed_blocks_analysis(self):
        snapshot = _snapshot(self.now_ms, candle_count=59)
        current_open = (self.now_ms // INTERVAL_MS) * INTERVAL_MS
        snapshot["candles"].append({
            "timestamp_ms": current_open,
            "open": 160.0, "high": 162.0, "low": 159.0,
            "close": 161.0, "volume": 10.0,
        })
        result = assess_snapshot_quality(snapshot, now_ms=self.now_ms, minimum_candles=60)
        self.assertEqual(result["candle_count"], 60)
        self.assertEqual(result["closed_candle_count"], 59)
        self.assertFalse(result["analysis_eligible"])
        self.assertIn("insufficient_closed_candles:59/60", result["blocking_reasons"])

    def test_stale_closed_candle_blocks_analysis(self):
        stale_last = 96 * INTERVAL_MS
        result = assess_snapshot_quality(
            _snapshot(self.now_ms, last_open=stale_last), now_ms=self.now_ms
        )
        self.assertEqual(result["freshness"]["lag_intervals"], 3)
        self.assertEqual(result["freshness"]["status"], "stale")
        self.assertFalse(result["analysis_eligible"])
        self.assertTrue(any("stale_closed_candle_lag" in reason for reason in result["blocking_reasons"]))

    def test_missing_candle_interval_blocks_analysis(self):
        snapshot = _snapshot(self.now_ms)
        snapshot["candles"].pop(20)
        result = assess_snapshot_quality(snapshot, now_ms=self.now_ms)
        self.assertEqual(result["integrity"]["missing_intervals"], 1)
        self.assertFalse(result["analysis_eligible"])
        self.assertTrue(any("candle_gaps_detected" in reason for reason in result["blocking_reasons"]))

    def test_invalid_ohlc_row_is_rejected(self):
        snapshot = _snapshot(self.now_ms)
        snapshot["candles"][10]["high"] = 1.0
        result = assess_snapshot_quality(snapshot, now_ms=self.now_ms)
        self.assertEqual(result["integrity"]["invalid_candle_rows"], 1)
        self.assertFalse(result["analysis_eligible"])

    def test_core_provider_error_blocks_even_if_other_fields_are_present(self):
        snapshot = _snapshot(self.now_ms)
        snapshot["quality"]["source_errors"] = {"ticker": "HTTP 429"}
        result = assess_snapshot_quality(snapshot, now_ms=self.now_ms)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("core_source_error:ticker", result["blocking_reasons"])

    def test_missing_derivatives_data_is_warning_not_hidden(self):
        snapshot = _snapshot(self.now_ms)
        snapshot["derivatives"] = {"open_interest": None, "funding_rate": None}
        result = assess_snapshot_quality(snapshot, now_ms=self.now_ms)
        self.assertEqual(result["status"], "warning")
        self.assertTrue(result["analysis_eligible"])
        self.assertIn("funding_rate_unavailable", result["warnings"])
        self.assertIn("open_interest_unavailable", result["warnings"])

    def test_insufficient_candles_fails_analysis_sample_gate(self):
        snapshot = _snapshot(self.now_ms, candle_count=59)
        result = assess_snapshot_quality(snapshot, now_ms=self.now_ms, minimum_candles=60)
        self.assertFalse(result["analysis_eligible"])
        self.assertIn("insufficient_candles:59/60", result["blocking_reasons"])

    def test_weekly_boundary_works_when_monday_is_in_previous_month(self):
        now = datetime(2024, 3, 3, 13, 0, tzinfo=timezone.utc)
        now_ms = int(now.timestamp() * 1000)
        # The latest fully closed weekly candle opened Monday, 19 February 2024.
        expected = int(datetime(2024, 2, 19, tzinfo=timezone.utc).timestamp() * 1000)
        snapshot = _snapshot(self.now_ms)
        snapshot["interval"] = "1w"
        snapshot["candles"] = [{
            "timestamp_ms": expected,
            "open": 100.0, "high": 102.0, "low": 99.0,
            "close": 101.0, "volume": 10.0,
        }]
        result = assess_snapshot_quality(snapshot, now_ms=now_ms, minimum_candles=1)
        self.assertEqual(result["freshness"]["expected_latest_closed_open_ms"], expected)
        self.assertEqual(result["freshness"]["latest_closed_candle_open_ms"], expected)
        self.assertEqual(result["freshness"]["status"], "fresh")

    def test_monthly_candle_uses_calendar_month_not_30_day_approximation(self):
        now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
        now_ms = int(now.timestamp() * 1000)
        nov_open = int(datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp() * 1000)
        snapshot = _snapshot(self.now_ms)
        snapshot["interval"] = "1M"
        snapshot["candles"] = [{
            "timestamp_ms": nov_open,
            "open": 100.0, "high": 102.0, "low": 99.0,
            "close": 101.0, "volume": 10.0,
        }]
        result = assess_snapshot_quality(snapshot, now_ms=now_ms, minimum_candles=1)
        self.assertEqual(result["freshness"]["expected_latest_closed_open_ms"], nov_open)
        self.assertEqual(result["freshness"]["status"], "fresh")


if __name__ == "__main__":
    unittest.main()
