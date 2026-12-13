import time
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app import main


class AnalysisQualityGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_analysis_returns_409_when_candle_sample_is_too_small(self):
        interval_ms = 15 * 60 * 1000
        now_ms = int(time.time() * 1000)
        expected_closed_open = (now_ms // interval_ms) * interval_ms - interval_ms
        candles = []
        for index in range(59):
            stamp = expected_closed_open - (58 - index) * interval_ms
            candles.append({
                "timestamp_ms": stamp,
                "open": 100.0,
                "high": 102.0,
                "low": 99.0,
                "close": 101.0,
                "volume": 10.0,
            })
        snapshot = {
            "exchange": "binance_usdm",
            "symbol": "BTCUSDT",
            "interval": "15m",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "ticker": {"last_price": 101.0},
            "derivatives": {"open_interest_contracts": 10.0, "funding_rate": 0.0001},
            "orderbook": {
                "best_bid": 100.9,
                "best_ask": 101.1,
                "spread_bps": 19.8,
                "bid_depth_notional": 1000.0,
                "ask_depth_notional": 1000.0,
            },
            "candles": candles,
            "quality": {"warnings": [], "source_errors": {}},
        }
        with patch.object(
            main,
            "fetch_binance_market_snapshot",
            new=AsyncMock(return_value=snapshot),
        ):
            with self.assertRaises(HTTPException) as raised:
                await main.market_analysis(
                    exchange="binance",
                    symbol="BTCUSDT",
                    interval="15m",
                    limit=60,
                    risk_reward=3.0,
                )

        self.assertEqual(raised.exception.status_code, 409)
        self.assertIn("insufficient_candles:59/60", raised.exception.detail["blocking_reasons"])


if __name__ == "__main__":
    unittest.main()
