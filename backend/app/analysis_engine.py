from __future__ import annotations

from math import isfinite
from typing import Any


def _ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    alpha = 2.0 / (period + 1.0)
    value = sum(values[:period]) / period
    for item in values[period:]:
        value = alpha * item + (1.0 - alpha) * value
    return value


def _rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) <= period:
        return None
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    avg_gain = sum(max(change, 0.0) for change in changes[:period]) / period
    avg_loss = sum(max(-change, 0.0) for change in changes[:period]) / period
    for change in changes[period:]:
        avg_gain = (avg_gain * (period - 1) + max(change, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-change, 0.0)) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))


def _atr(candles: list[dict[str, Any]], period: int = 14) -> float | None:
    if len(candles) <= period:
        return None
    ranges = []
    for index in range(1, len(candles)):
        current = candles[index]
        previous_close = float(candles[index - 1]["close"])
        ranges.append(max(
            float(current["high"]) - float(current["low"]),
            abs(float(current["high"]) - previous_close),
            abs(float(current["low"]) - previous_close),
        ))
    value = sum(ranges[:period]) / period
    for item in ranges[period:]:
        value = (value * (period - 1) + item) / period
    return value


def _swing_points(
    candles: list[dict[str, Any]], left: int = 2, right: int = 2
) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    highs: list[tuple[int, float]] = []
    lows: list[tuple[int, float]] = []
    for index in range(left, len(candles) - right):
        high = float(candles[index]["high"])
        low = float(candles[index]["low"])
        window = range(index - left, index + right + 1)
        if all(high > float(candles[j]["high"]) for j in window if j != index):
            highs.append((index, high))
        if all(low < float(candles[j]["low"]) for j in window if j != index):
            lows.append((index, low))
    return highs, lows


def _equal_level_clusters(points: list[tuple[int, float]], tolerance: float) -> list[dict[str, Any]]:
    clusters: list[dict[str, Any]] = []
    for first in range(len(points)):
        for second in range(first + 1, len(points)):
            a, b = points[first], points[second]
            if abs(a[1] - b[1]) <= tolerance:
                clusters.append({
                    "level": (a[1] + b[1]) / 2.0,
                    "touches": 2,
                    "indices": [a[0], b[0]],
                    "tolerance": tolerance,
                })
    # Keep the most recent and avoid returning repeated pairs at almost identical levels.
    unique: list[dict[str, Any]] = []
    for item in reversed(clusters):
        if not any(abs(item["level"] - old["level"]) <= tolerance for old in unique):
            unique.append(item)
    return list(reversed(unique[-5:]))


def _fair_value_gaps(candles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    gaps: list[dict[str, Any]] = []
    for index in range(2, len(candles)):
        first = candles[index - 2]
        current = candles[index]
        first_high = float(first["high"])
        first_low = float(first["low"])
        current_high = float(current["high"])
        current_low = float(current["low"])
        if current_low > first_high:
            gaps.append({
                "type": "bullish",
                "lower": first_high,
                "upper": current_low,
                "midpoint": (first_high + current_low) / 2.0,
                "formed_at_index": index,
            })
        elif current_high < first_low:
            gaps.append({
                "type": "bearish",
                "lower": current_high,
                "upper": first_low,
                "midpoint": (current_high + first_low) / 2.0,
                "formed_at_index": index,
            })
    return gaps[-8:]


def analyze_candles(candles: list[dict[str, Any]], risk_reward: float = 3.0) -> dict[str, Any]:
    """Deterministic chart diagnostics. This function never approves or publishes a trade."""
    if not 1.0 <= risk_reward <= 5.0:
        raise ValueError("risk_reward must be between 1 and 5")
    if len(candles) < 60:
        raise ValueError("At least 60 candles are required for analysis")

    required = ("open", "high", "low", "close")
    normalized: list[dict[str, Any]] = []
    for candle in candles:
        try:
            row = {key: float(candle[key]) for key in required}
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Candles must contain numeric OHLC values") from exc
        if any(not isfinite(value) or value <= 0 for value in row.values()):
            raise ValueError("Candles contain invalid OHLC prices")
        if row["high"] < max(row["open"], row["close"], row["low"]):
            raise ValueError("Candle high is inconsistent with OHLC values")
        if row["low"] > min(row["open"], row["close"], row["high"]):
            raise ValueError("Candle low is inconsistent with OHLC values")
        normalized.append(row)

    closes = [row["close"] for row in normalized]
    highs = [row["high"] for row in normalized]
    lows = [row["low"] for row in normalized]
    last = closes[-1]
    ema20, ema50 = _ema(closes, 20), _ema(closes, 50)
    rsi14, atr14 = _rsi(closes), _atr(normalized)
    atr_pct = (atr14 / last * 100.0) if atr14 is not None else None
    swing_highs, swing_lows = _swing_points(normalized)
    recent_highs = swing_highs[-5:]
    recent_lows = swing_lows[-5:]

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
        hh = recent_highs[-1][1] > recent_highs[-2][1]
        hl = recent_lows[-1][1] > recent_lows[-2][1]
        lh = recent_highs[-1][1] < recent_highs[-2][1]
        ll = recent_lows[-1][1] < recent_lows[-2][1]
        if hh and hl:
            structure = "HH_HL"
        elif lh and ll:
            structure = "LH_LL"
        else:
            structure = "mixed_or_transition"

    last_swing_high = swing_highs[-1] if swing_highs else None
    last_swing_low = swing_lows[-1] if swing_lows else None
    structure_events: list[dict[str, Any]] = []
    if last_swing_high and closes[-1] > last_swing_high[1]:
        event_type = "CHOCH_BULLISH" if structure == "LH_LL" else "BOS_BULLISH"
        structure_events.append({"type": event_type, "level": last_swing_high[1], "confirmation": "candle_close_above"})
    if last_swing_low and closes[-1] < last_swing_low[1]:
        event_type = "CHOCH_BEARISH" if structure == "HH_HL" else "BOS_BEARISH"
        structure_events.append({"type": event_type, "level": last_swing_low[1], "confirmation": "candle_close_below"})

    liquidity_events: list[dict[str, Any]] = []
    if last_swing_high and highs[-1] > last_swing_high[1] and closes[-1] < last_swing_high[1]:
        liquidity_events.append({"type": "possible_buy_side_sweep", "level": last_swing_high[1], "status": "wick_above_and_close_back_below"})
    if last_swing_low and lows[-1] < last_swing_low[1] and closes[-1] > last_swing_low[1]:
        liquidity_events.append({"type": "possible_sell_side_sweep", "level": last_swing_low[1], "status": "wick_below_and_close_back_above"})

    tolerance = max((atr14 or last * 0.001) * 0.10, last * 0.0005)
    equal_highs = _equal_level_clusters(swing_highs, tolerance)
    equal_lows = _equal_level_clusters(swing_lows, tolerance)
    gaps = _fair_value_gaps(normalized)

    setup = {
        "status": "not_available", "side": None, "entry_reference": None,
        "invalidation": None, "target_reference": None, "risk_reward": risk_reward,
        "reason": "Insufficient ATR or confirmed swing structure.",
    }
    if atr14 and bias in {"bullish", "bearish"} and recent_highs and recent_lows:
        side = "long" if bias == "bullish" else "short"
        swing = recent_lows[-1][1] if side == "long" else recent_highs[-1][1]
        stop = swing - 0.25 * atr14 if side == "long" else swing + 0.25 * atr14
        risk = abs(last - stop)
        if risk > 0 and ((side == "long" and stop < last) or (side == "short" and stop > last)):
            target = last + risk * risk_reward if side == "long" else last - risk * risk_reward
            setup = {
                "status": "research_candidate_not_a_signal", "side": side,
                "entry_reference": last, "invalidation": stop,
                "target_reference": target, "risk_distance": risk,
                "risk_reward": risk_reward,
                "reason": "EMA trend alignment with an ATR-buffered swing invalidation. This is only a chart reference; liquidity, multi-timeframe, costs, execution and independent verification gates are not applied.",
            }

    return {
        "engine": "CTAQuantTrading market structure research v2",
        "candles_analyzed": len(normalized),
        "latest_close": last,
        "indicators": {"ema20": ema20, "ema50": ema50, "rsi14": rsi14, "atr14": atr14, "atr_percent": atr_pct},
        "market_regime": regime,
        "directional_bias": bias,
        "market_structure": {
            "label": structure,
            "recent_swing_highs": [point[1] for point in recent_highs],
            "recent_swing_lows": [point[1] for point in recent_lows],
            "events": structure_events,
        },
        "liquidity_observations": liquidity_events,
        "liquidity_pools": {"equal_highs": equal_highs, "equal_lows": equal_lows, "tolerance": tolerance},
        "support_resistance": {
            "resistance": [point[1] for point in recent_highs[-3:]],
            "support": [point[1] for point in recent_lows[-3:]],
        },
        "fair_value_gaps": gaps,
        "setup_research": setup,
        "limitations": [
            "Deterministic chart diagnostics only; no AI prediction or validated profitability claim.",
            "Swing points require two candles to the right to close before confirmation.",
            "BOS, CHOCH, equal highs/lows and fair-value gaps are rule-based observations and can be false or context-dependent.",
            "No multi-timeframe confirmation, funding, fees, slippage, spread, depth, correlation or backtest validation is included.",
            "No signal is approved or published; live execution remains disabled.",
        ],
    }
