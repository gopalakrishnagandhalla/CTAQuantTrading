import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app import main


FIXED_NOW = datetime(2026, 12, 14, 0, 50, tzinfo=timezone.utc)
FIXED_NOW_MS = int(FIXED_NOW.timestamp() * 1000)


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW if tz else FIXED_NOW.replace(tzinfo=None)


INTERVAL_MS = {
    "3m": 3 * 60 * 1000,
    "5m": 5 * 60 * 1000,
    "15m": 15 * 60 * 1000,
    "1h": 60 * 60 * 1000,
    "4h": 4 * 60 * 60 * 1000,
    "1d": 24 * 60 * 60 * 1000,
    "1w": 7 * 24 * 60 * 60 * 1000,
}


def make_snapshot(interval, include_forming=False, count=60):
    duration = INTERVAL_MS[interval]
    current_open = (FIXED_NOW_MS // duration) * duration
    latest_closed = current_open - duration
    candles = []
    for index in range(count):
        stamp = latest_closed - (count - 1 - index) * duration
        candles.append({
            "timestamp_ms": stamp,
            "open": 100.0, "high": 102.0, "low": 99.0,
            "close": 101.0, "volume": 10.0,
        })
    if include_forming:
        candles.append({
            "timestamp_ms": current_open,
            "open": 101.0, "high": 110.0, "low": 100.0,
            "close": 109.0, "volume": 9999.0,
        })
    return {
        "exchange": "binance_usdm",
        "symbol": "BTCUSDT",
        "interval": interval,
        "retrieved_at": FIXED_NOW.isoformat(),
        "ticker": {"last_price": 109.0 if include_forming else 101.0},
        "derivatives": {"open_interest_contracts": 10.0, "funding_rate": 0.0001},
        "orderbook": {
            "best_bid": 100.9, "best_ask": 101.1, "mid_price": 101.0,
            "spread_bps": 19.8, "bid_depth_notional": 100000.0,
            "ask_depth_notional": 100000.0,
        },
        "orderbook_levels": {
            "quantity_unit": "base_asset",
            "bids": [[100.9, 1000.0]],
            "asks": [[101.1, 1000.0]],
            "timestamp_ms": FIXED_NOW_MS,
        },
        "candles": candles,
        "quality": {"warnings": [], "source_errors": {}},
    }


class AnalysisQualityGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_analysis_ignores_the_still_forming_candle(self):
        snapshots = {
            timeframe: make_snapshot(timeframe, include_forming=True)
            for timeframe in ("5m", "15m", "1h")
        }

        async def fetch_snapshot(symbol, interval, limit, depth_limit):
            return snapshots[interval]

        with (
            patch.object(main, "datetime", FrozenDateTime),
            patch.object(main, "fetch_binance_market_snapshot", new=AsyncMock(side_effect=fetch_snapshot)),
            patch.object(main, "analyze_candles", return_value={
                "market_regime": "test",
                "directional_bias": "bullish",
                "market_structure": {"label": "HH_HL"},
                "indicators": {},
                "setup_research": {"status": "not_available", "side": None},
            }) as analyze,
        ):
            result = await main.market_analysis(
                exchange="binance", symbol="BTCUSDT", interval="15m",
                limit=200, risk_reward=3.0,
            )

        self.assertEqual(result["analysis_candles_used"], 60)
        primary_call = next(
            call for call in analyze.call_args_list
            if call.args[0][-1]["timestamp_ms"] == snapshots["15m"]["candles"][-2]["timestamp_ms"]
        )
        self.assertEqual(len(primary_call.args[0]), 60)
        self.assertNotEqual(primary_call.args[0][-1]["timestamp_ms"], snapshots["15m"]["candles"][-1]["timestamp_ms"])

    async def test_analysis_combines_mtf_liquidity_funding_and_verifier(self):
        snapshots = {
            timeframe: make_snapshot(timeframe)
            for timeframe in ("5m", "15m", "1h")
        }

        async def fetch_snapshot(symbol, interval, limit, depth_limit):
            return snapshots[interval]

        research_result = {
            "market_regime": "directional_trend",
            "directional_bias": "bullish",
            "latest_close": 101.0,
            "market_structure": {"label": "HH_HL"},
            "indicators": {
                "ema20": 100.0, "ema50": 99.0,
                "rsi14": 60.0, "adx14": {"adx": 25.0},
            },
            "setup_research": {
                "status": "research_candidate_not_a_signal",
                "side": "long",
                "entry_reference": 101.0,
                "invalidation": 99.0,
                "target_reference": 107.0,
                "risk_reward": 3.0,
                "confluence": {
                    "aligned_factors": 4,
                    "conflicting_factors": 0,
                    "available_factors": 6,
                },
            },
        }
        with (
            patch.object(main, "datetime", FrozenDateTime),
            patch.object(main, "fetch_binance_market_snapshot", new=AsyncMock(side_effect=fetch_snapshot)),
            patch.object(main, "analyze_candles", return_value=research_result),
        ):
            result = await main.market_analysis(
                exchange="binance", symbol="BTCUSDT", interval="15m",
                limit=200, risk_reward=3.0,
                test_notional_usdt=1000.0,
                max_spread_bps=20.0,
                max_slippage_bps=10.0,
                min_visible_depth_usdt=5000.0,
                max_adverse_funding_bps=5.0,
            )

        self.assertTrue(result["multi_timeframe_confirmation"]["confirmed_for_research"])
        self.assertEqual(result["liquidity_and_slippage"]["status"], "pass")
        self.assertEqual(result["funding_confirmation"]["status"], "pass")
        self.assertEqual(
            result["independent_verification"]["status"],
            "research_filters_passed_not_a_signal",
        )
        self.assertFalse(result["independent_verification"]["signal_approved"])
        self.assertFalse(result["execution"]["enabled"])

    async def test_analysis_returns_409_when_candle_sample_is_too_small(self):
        snapshot = make_snapshot("15m", count=59)
        with (
            patch.object(main, "datetime", FrozenDateTime),
            patch.object(main, "fetch_binance_market_snapshot", new=AsyncMock(return_value=snapshot)),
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
