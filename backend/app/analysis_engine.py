from __future__ import annotations

from math import isfinite
from typing import Any


def _ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    alpha = 2 / (period + 1)
    value = sum(values[:period]) / period
    for item in values[period:]:
        value = alpha * item + (1 - alpha) * value
    return value


def _rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) <= period:
        return None
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    gains = [max(change, 0.0) for change in changes[-period:]]
    losses = [max(-change, 0.0) for change in changes[-period:]]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100 - (100 / (1 + avg_gain / avg_loss))


def _atr(candles: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(candles) <= period:
        return None
    true_ranges = []
    for index in range(1, len(candles)):
        current = candles[index]
        previous_close = float(candles[index - 1]["close"])
        true_ranges.append(max(
            float(current["high"]) - float(current["low"]),
            abs(float(current["high"]) - previous_close),
            abs(float(current["low"]) - previous_close),
        ))
    return sum(true_ranges[-period:]) / period


def _swing_points(candles: list[dict[str, Any]], left: int = 2, right: int = 2) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    highs: list[tuple[int, float]] = []
    lows: list[tuple[int, float]] = []
    for i in range(left, len(candles) - right):
        high = float(candles[i]["high"])
        low = float(candles[i]["low"])
        if all(high > float(candles[j]["high"]) for j in range(i-left, i+right+1) if j != i):
            highs.append((i, high))
        if all(low < float(candles[j]["low"]) for j in range(i-left, i+right+1) if j != i):
            lows.append((i, low))
    return highs, lows


def analyze_candles(candles: list[dict[str, Any]], risk_reward: float = 3.0) -> dict[str, Any]:
    """Deterministic, explainable chart diagnostics. Never approves or publishes a trade."""
    if not 1.0 <= risk_reward <= 5.0:
        raise ValueError("risk_reward must be between 1 and 5")
    if len(candles) < 60:
        raise ValueError("At least 60 candles are required for analysis")

    closes = [float(c["close"]) for c in candles]
    highs = [float(c["high"]) for c in candles]
    lows = [float(c["low"]) for c in candles]
    if any(not isfinite(v) or v <= 0 for v in closes + highs + lows):
        raise ValueError("Candles contain invalid prices")

    last = closes[-1]
    ema20 = _ema(closes, 20)
    ema50 = _ema(closes, 50)
    rsi14 = _rsi(closes)
    atr14 = _atr(candles)
    atr_pct = (atr14 / last * 100) if atr14 is not None else None
    highs_sw, lows_sw = _swing_points(candles)
    recent_highs = [p[1] for p in highs_sw[-3:]]
    recent_lows = [p[1] for p in lows_sw[-3:]]

    if ema20 is not None and ema50 is not None and last > ema20 > ema50:
        bias = "bullish"
    elif ema20 is not None and ema50 is not None and last < ema20 < ema50:
        bias = "bearish"
    else:
        bias = "mixed"

    if atr_pct is not None and atr_pct >= 2.5:
        regime = "high_volatility"
    elif bias == "mixed":
        regime = "range_or_transition"
    else:
        regime = "directional_trend"

    structure = "insufficient_swings"
    if len(recent_highs) >= 2 and len(recent_lows) >= 2:
        higher_highs = recent_highs[-1] > recent_highs[-2]
        higher_lows = recent_lows[-1] > recent_lows[-2]
        lower_highs = recent_highs[-1] < recent_highs[-2]
        lower_lows = recent_lows[-1] < recent_lows[-2]
        if higher_highs and higher_lows:
            structure = "HH_HL"
        elif lower_highs and lower_lows:
            structure = "LH_LL"
        else:
            structure = "mixed_or_transition"

    liquidity_events = []
    if highs_sw and last > highs_sw[-1][1]:
        liquidity_events.append({"type": "close_above_prior_swing_high", "level": highs_sw[-1][1], "status": "breakout_candidate"})
    elif highs_sw and highs[-1] > highs_sw[-1][1] and last < highs_sw[-1][1]:
        liquidity_events.append({"type": "wick_above_prior_swing_high", "level": highs_sw[-1][1], "status": "possible_buy_side_sweep"})
    if lows_sw and last < lows_sw[-1][1]:
        liquidity_events.append({"type": "close_below_prior_swing_low", "level": lows_sw[-1][1], "status": "breakdown_candidate"})
    elif lows_sw and lows[-1] < lows_sw[-1][1] and last > lows_sw[-1][1]:
        liquidity_events.append({"type": "wick_below_prior_swing_low", "level": lows_sw[-1][1], "status": "possible_sell_side_sweep"})

    setup = {"status": "not_available", "side": None, "entry_reference": None, "invalidation": None, "target_reference": None, "risk_reward": risk_reward, "reason": "Insufficient ATR or confirmed swing structure."}
    if atr14 and bias in {"bullish", "bearish"} and recent_highs and recent_lows:
        side = "long" if bias == "bullish" else "short"
        swing = recent_lows[-1] if side == "long" else recent_highs[-1]
        stop = swing - 0.25 * atr14 if side == "long" else swing + 0.25 * atr14
        risk = abs(last - stop)
        if risk > 0 and ((side == "long" and stop < last) or (side == "short" and stop > last)):
            target = last + risk * risk_reward if side == "long" else last - risk * risk_reward
            setup = {
                "status": "research_candidate_not_a_signal",
                "side": side,
                "entry_reference": last,
                "invalidation": stop,
                "target_reference": target,
                "risk_distance": risk,
                "risk_reward": risk_reward,
                "reason": "Directional EMA alignment with ATR-buffered recent swing invalidation. Requires separate liquidity, execution-cost, multi-timeframe and independent verification gates.",
            }

    return {
        "engine": "CTAQuantTrading deterministic research analysis v1",
        "candles_analyzed": len(candles),
        "latest_close": last,
        "indicators": {"ema20": ema20, "ema50": ema50, "rsi14": rsi14, "atr14": atr14, "atr_percent": atr_pct},
        "market_regime": regime,
        "directional_bias": bias,
        "market_structure": {"label": structure, "recent_swing_highs": recent_highs, "recent_swing_lows": recent_lows},
        "liquidity_observations": liquidity_events,
        "setup_research": setup,
        "limitations": [
            "This is a deterministic chart diagnostic, not an AI prediction or validated strategy.",
            "Swing points are confirmed only after the configured right-side candles have closed.",
            "No multi-timeframe, funding, fee, slippage, spread, depth, correlation or backtest validation is included.",
            "No signal is approved or published; live execution remains disabled.",
        ],
    }
