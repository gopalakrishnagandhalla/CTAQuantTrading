from __future__ import annotations

from math import isfinite, sqrt
from typing import Any


def _ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    alpha = 2.0 / (period + 1.0)
    value = sum(values[:period]) / period
    for item in values[period:]:
        value = alpha * item + (1.0 - alpha) * value
    return value


def _ema_series(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) < period:
        return result
    alpha = 2.0 / (period + 1.0)
    current = sum(values[:period]) / period
    result[period - 1] = current
    for index in range(period, len(values)):
        current = alpha * values[index] + (1.0 - alpha) * current
        result[index] = current
    return result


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


def _macd(values: list[float]) -> dict[str, float | None]:
    fast = _ema_series(values, 12)
    slow = _ema_series(values, 26)
    line_values = [
        fast_value - slow_value
        for fast_value, slow_value in zip(fast, slow)
        if fast_value is not None and slow_value is not None
    ]
    if not line_values:
        return {"line": None, "signal": None, "histogram": None}
    signal_values = _ema_series(line_values, 9)
    line = line_values[-1]
    signal = signal_values[-1]
    return {
        "line": line,
        "signal": signal,
        "histogram": line - signal if signal is not None else None,
    }


def _bollinger(values: list[float], period: int = 20, deviations: float = 2.0) -> dict[str, float | None]:
    if len(values) < period:
        return {"middle": None, "upper": None, "lower": None, "width_percent": None, "percent_b": None}
    sample = values[-period:]
    middle = sum(sample) / period
    variance = sum((value - middle) ** 2 for value in sample) / period
    standard_deviation = sqrt(variance)
    upper = middle + deviations * standard_deviation
    lower = middle - deviations * standard_deviation
    width = (upper - lower) / middle * 100.0 if middle else None
    percent_b = (values[-1] - lower) / (upper - lower) if upper != lower else None
    return {
        "middle": middle,
        "upper": upper,
        "lower": lower,
        "width_percent": width,
        "percent_b": percent_b,
    }


def _adx(candles: list[dict[str, Any]], period: int = 14) -> dict[str, float | None]:
    if len(candles) <= period * 2:
        return {"adx": None, "plus_di": None, "minus_di": None}
    true_ranges: list[float] = []
    positive_dm: list[float] = []
    negative_dm: list[float] = []
    for index in range(1, len(candles)):
        current = candles[index]
        previous = candles[index - 1]
        up_move = float(current["high"]) - float(previous["high"])
        down_move = float(previous["low"]) - float(current["low"])
        positive_dm.append(up_move if up_move > down_move and up_move > 0 else 0.0)
        negative_dm.append(down_move if down_move > up_move and down_move > 0 else 0.0)
        true_ranges.append(max(
            float(current["high"]) - float(current["low"]),
            abs(float(current["high"]) - float(previous["close"])),
            abs(float(current["low"]) - float(previous["close"])),
        ))

    def wilder(values: list[float]) -> list[float]:
        if len(values) < period:
            return []
        current = sum(values[:period])
        output = [current]
        for value in values[period:]:
            current = current - current / period + value
            output.append(current)
        return output

    tr_smooth = wilder(true_ranges)
    plus_smooth = wilder(positive_dm)
    minus_smooth = wilder(negative_dm)
    if not tr_smooth:
        return {"adx": None, "plus_di": None, "minus_di": None}

    dx_values: list[float] = []
    plus_di_values: list[float] = []
    minus_di_values: list[float] = []
    for tr_value, plus_value, minus_value in zip(tr_smooth, plus_smooth, minus_smooth):
        if tr_value <= 0:
            plus_di = minus_di = 0.0
        else:
            plus_di = 100.0 * plus_value / tr_value
            minus_di = 100.0 * minus_value / tr_value
        plus_di_values.append(plus_di)
        minus_di_values.append(minus_di)
        denominator = plus_di + minus_di
        dx_values.append(100.0 * abs(plus_di - minus_di) / denominator if denominator else 0.0)

    if len(dx_values) < period:
        adx_value = None
    else:
        adx_value = sum(dx_values[:period]) / period
        for value in dx_values[period:]:
            adx_value = (adx_value * (period - 1) + value) / period

    return {
        "adx": adx_value,
        "plus_di": plus_di_values[-1] if plus_di_values else None,
        "minus_di": minus_di_values[-1] if minus_di_values else None,
    }


def _volume_metrics(volumes: list[float], period: int = 20) -> dict[str, float | None]:
    if len(volumes) < period + 1:
        return {"sma20": None, "relative_volume": None, "previous_average": None}
    previous = volumes[-(period + 1):-1]
    previous_average = sum(previous) / period
    sma = sum(volumes[-period:]) / period
    relative = volumes[-1] / previous_average if previous_average > 0 else None
    return {"sma20": sma, "relative_volume": relative, "previous_average": previous_average}


def _candle_diagnostics(candles: list[dict[str, Any]], atr: float | None) -> dict[str, Any]:
    current = candles[-1]
    open_price = float(current["open"])
    high = float(current["high"])
    low = float(current["low"])
    close = float(current["close"])
    candle_range = max(high - low, 1e-12)
    body = abs(close - open_price)
    upper_wick = high - max(open_price, close)
    lower_wick = min(open_price, close) - low
    body_ratio = body / candle_range
    upper_ratio = upper_wick / candle_range
    lower_ratio = lower_wick / candle_range
    patterns: list[str] = []

    if body_ratio <= 0.10:
        patterns.append("doji_like")
    if body > 0 and lower_wick >= 2.0 * body and upper_wick <= body:
        patterns.append("hammer_like" if close >= open_price else "hanging_man_like")
    if body > 0 and upper_wick >= 2.0 * body and lower_wick <= body:
        patterns.append("shooting_star_like" if close <= open_price else "inverted_hammer_like")

    if len(candles) >= 2:
        previous = candles[-2]
        previous_open = float(previous["open"])
        previous_close = float(previous["close"])
        if (
            close > open_price and previous_close < previous_open
            and open_price <= previous_close and close >= previous_open
        ):
            patterns.append("bullish_engulfing")
        if (
            close < open_price and previous_close > previous_open
            and open_price >= previous_close and close <= previous_open
        ):
            patterns.append("bearish_engulfing")
        if high < float(previous["high"]) and low > float(previous["low"]):
            patterns.append("inside_bar")

    return {
        "patterns": patterns or ["no_basic_pattern_detected"],
        "direction": "bullish" if close > open_price else "bearish" if close < open_price else "flat",
        "body_percent_of_range": body_ratio * 100.0,
        "upper_wick_percent_of_range": upper_ratio * 100.0,
        "lower_wick_percent_of_range": lower_ratio * 100.0,
        "range_atr_multiple": candle_range / atr if atr and atr > 0 else None,
        "note": "Candle labels are descriptive OHLC rules, not standalone entry triggers.",
    }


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
        gap: dict[str, Any] | None = None
        if current_low > first_high:
            gap = {
                "type": "bullish",
                "lower": first_high,
                "upper": current_low,
                "midpoint": (first_high + current_low) / 2.0,
            }
        elif current_high < first_low:
            gap = {
                "type": "bearish",
                "lower": current_high,
                "upper": first_low,
                "midpoint": (current_high + first_low) / 2.0,
            }
        if gap is None:
            continue

        mitigation_status = "unmitigated"
        mitigated_at_index = None
        for later_index in range(index + 1, len(candles)):
            later = candles[later_index]
            if gap["type"] == "bullish":
                later_low = float(later["low"])
                if later_low <= gap["lower"]:
                    mitigation_status = "filled"
                    mitigated_at_index = later_index
                    break
                if later_low < gap["upper"]:
                    mitigation_status = "partially_mitigated"
                    mitigated_at_index = later_index
            else:
                later_high = float(later["high"])
                if later_high >= gap["upper"]:
                    mitigation_status = "filled"
                    mitigated_at_index = later_index
                    break
                if later_high > gap["lower"]:
                    mitigation_status = "partially_mitigated"
                    mitigated_at_index = later_index

        gap.update({
            "formed_at_index": index,
            "age_candles": len(candles) - 1 - index,
            "mitigation_status": mitigation_status,
            "mitigated_at_index": mitigated_at_index,
        })
        gaps.append(gap)
    return gaps[-8:]


def _confluence_matrix(
    side: str,
    bias: str,
    structure: str,
    rsi: float | None,
    macd: dict[str, float | None],
    adx: dict[str, float | None],
    relative_volume: float | None,
) -> dict[str, Any]:
    factors: list[dict[str, str]] = []

    def add(name: str, state: str, evidence: str) -> None:
        factors.append({"factor": name, "state": state, "evidence": evidence})

    bullish = side == "long"
    add(
        "ema_trend",
        "aligned" if (bias == ("bullish" if bullish else "bearish")) else "conflict",
        f"EMA 20/50 bias: {bias}",
    )

    aligned_structure = structure == ("HH_HL" if bullish else "LH_LL")
    opposing_structure = structure == ("LH_LL" if bullish else "HH_HL")
    add(
        "swing_structure",
        "aligned" if aligned_structure else "conflict" if opposing_structure else "neutral",
        f"Confirmed swing structure: {structure}",
    )

    if rsi is None:
        add("rsi_momentum", "unavailable", "RSI(14) could not be calculated")
    elif bullish:
        state = "aligned" if 50 <= rsi <= 70 else "conflict" if rsi < 40 or rsi > 80 else "neutral"
        add("rsi_momentum", state, f"RSI(14): {rsi:.1f}")
    else:
        state = "aligned" if 30 <= rsi <= 50 else "conflict" if rsi < 20 or rsi > 60 else "neutral"
        add("rsi_momentum", state, f"RSI(14): {rsi:.1f}")

    macd_line = macd.get("line")
    macd_signal = macd.get("signal")
    if macd_line is None or macd_signal is None:
        add("macd_momentum", "unavailable", "MACD signal line is unavailable")
    else:
        macd_aligned = macd_line > macd_signal if bullish else macd_line < macd_signal
        add(
            "macd_momentum",
            "aligned" if macd_aligned else "conflict",
            f"MACD line {'above' if macd_line > macd_signal else 'below'} signal",
        )

    adx_value = adx.get("adx")
    plus_di = adx.get("plus_di")
    minus_di = adx.get("minus_di")
    if adx_value is None or plus_di is None or minus_di is None:
        add("directional_strength", "unavailable", "ADX / directional indicators unavailable")
    elif adx_value < 20:
        add("directional_strength", "neutral", f"ADX {adx_value:.1f}: weak trend strength")
    else:
        direction_matches = plus_di > minus_di if bullish else minus_di > plus_di
        add(
            "directional_strength",
            "aligned" if direction_matches else "conflict",
            f"ADX {adx_value:.1f}; +DI {plus_di:.1f}; -DI {minus_di:.1f}",
        )

    if relative_volume is None:
        add("relative_volume", "unavailable", "Relative volume requires 20 prior candles")
    elif relative_volume >= 1.2:
        add("relative_volume", "aligned", f"Current volume is {relative_volume:.2f}x the previous 20-candle average")
    elif relative_volume < 0.7:
        add("relative_volume", "conflict", f"Current volume is only {relative_volume:.2f}x the previous 20-candle average")
    else:
        add("relative_volume", "neutral", f"Relative volume: {relative_volume:.2f}x")

    aligned_count = sum(item["state"] == "aligned" for item in factors)
    conflict_count = sum(item["state"] == "conflict" for item in factors)
    available_count = sum(item["state"] != "unavailable" for item in factors)
    return {
        "side": side,
        "aligned_factors": aligned_count,
        "conflicting_factors": conflict_count,
        "available_factors": available_count,
        "total_factors": len(factors),
        "factors": factors,
        "interpretation": "Transparent rule count only; not a probability, confidence percentage, win rate or trade approval.",
    }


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
            row["volume"] = float(candle.get("volume", 0.0))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Candles must contain numeric OHLCV values") from exc
        if any(not isfinite(row[key]) for key in ("open", "high", "low", "close", "volume")):
            raise ValueError("Candles contain non-finite OHLCV values")
        if any(row[key] <= 0 for key in ("open", "high", "low", "close")) or row["volume"] < 0:
            raise ValueError("Candles contain non-positive OHLC prices or negative volume")
        if row["high"] < max(row["open"], row["close"], row["low"]):
            raise ValueError("Candle high is inconsistent with OHLC values")
        if row["low"] > min(row["open"], row["close"], row["high"]):
            raise ValueError("Candle low is inconsistent with OHLC values")
        normalized.append(row)

    closes = [row["close"] for row in normalized]
    highs = [row["high"] for row in normalized]
    lows = [row["low"] for row in normalized]
    volumes = [row["volume"] for row in normalized]
    last = closes[-1]
    ema20, ema50, ema200 = _ema(closes, 20), _ema(closes, 50), _ema(closes, 200)
    rsi14, atr14 = _rsi(closes), _atr(normalized)
    atr_pct = (atr14 / last * 100.0) if atr14 is not None else None
    macd = _macd(closes)
    bollinger = _bollinger(closes)
    adx = _adx(normalized)
    volume_metrics = _volume_metrics(volumes)
    candle_diagnostics = _candle_diagnostics(normalized, atr14)

    ema20_series = _ema_series(closes, 20)
    ema20_previous = ema20_series[-6] if len(ema20_series) >= 6 else None
    ema20_slope_pct = (
        (ema20 - ema20_previous) / ema20_previous * 100.0
        if ema20 is not None and ema20_previous not in (None, 0) else None
    )
    price_vs_ema20_pct = (last - ema20) / ema20 * 100.0 if ema20 else None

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
    swing_highs, swing_lows = _swing_points(normalized)
    recent_highs = swing_highs[-5:]
    recent_lows = swing_lows[-5:]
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
    previous_close = closes[-2]
    if last_swing_high and previous_close <= last_swing_high[1] < last:
        event_type = "CHOCH_BULLISH" if structure == "LH_LL" else "BOS_BULLISH"
        structure_events.append({
            "type": event_type, "level": last_swing_high[1],
            "confirmation": "latest_closed_candle_crossed_above",
            "bars_since_swing": len(normalized) - 1 - last_swing_high[0],
        })
    if last_swing_low and previous_close >= last_swing_low[1] > last:
        event_type = "CHOCH_BEARISH" if structure == "HH_HL" else "BOS_BEARISH"
        structure_events.append({
            "type": event_type, "level": last_swing_low[1],
            "confirmation": "latest_closed_candle_crossed_below",
            "bars_since_swing": len(normalized) - 1 - last_swing_low[0],
        })

    liquidity_events: list[dict[str, Any]] = []
    if last_swing_high and highs[-1] > last_swing_high[1] and closes[-1] < last_swing_high[1]:
        liquidity_events.append({
            "type": "possible_buy_side_sweep", "level": last_swing_high[1],
            "status": "wick_above_and_close_back_below",
            "wick_penetration": highs[-1] - last_swing_high[1],
        })
    if last_swing_low and lows[-1] < last_swing_low[1] and closes[-1] > last_swing_low[1]:
        liquidity_events.append({
            "type": "possible_sell_side_sweep", "level": last_swing_low[1],
            "status": "wick_below_and_close_back_above",
            "wick_penetration": last_swing_low[1] - lows[-1],
        })

    tolerance = max((atr14 or last * 0.001) * 0.10, last * 0.0005)
    equal_highs = _equal_level_clusters(swing_highs, tolerance)
    equal_lows = _equal_level_clusters(swing_lows, tolerance)
    gaps = _fair_value_gaps(normalized)

    confluence = None
    setup = {
        "status": "not_available", "side": None, "entry_reference": None,
        "invalidation": None, "target_reference": None, "risk_reward": risk_reward,
        "risk_percent": None, "risk_atr_multiple": None, "reward_percent": None,
        "confluence": None,
        "reason": "Insufficient ATR or confirmed swing structure.",
    }
    if atr14 and bias in {"bullish", "bearish"} and recent_highs and recent_lows:
        side = "long" if bias == "bullish" else "short"
        swing = recent_lows[-1][1] if side == "long" else recent_highs[-1][1]
        stop = swing - 0.25 * atr14 if side == "long" else swing + 0.25 * atr14
        risk = abs(last - stop)
        if risk > 0 and ((side == "long" and stop < last) or (side == "short" and stop > last)):
            target = last + risk * risk_reward if side == "long" else last - risk * risk_reward
            confluence = _confluence_matrix(side, bias, structure, rsi14, macd, adx, volume_metrics["relative_volume"])
            setup = {
                "status": "research_candidate_not_a_signal",
                "side": side,
                "entry_reference": last,
                "invalidation": stop,
                "target_reference": target,
                "risk_distance": risk,
                "risk_percent": risk / last * 100.0,
                "risk_atr_multiple": risk / atr14 if atr14 else None,
                "reward_percent": abs(target - last) / last * 100.0,
                "risk_reward": risk_reward,
                "confluence": confluence,
                "reason": "EMA trend alignment with an ATR-buffered confirmed swing invalidation. Review the confluence conflicts, market costs, liquidity, contract sizing and multi-timeframe context independently. This is not an approved signal.",
            }

    return {
        "engine": "CTAQuantTrading explainable research engine v3",
        "candles_analyzed": len(normalized),
        "latest_close": last,
        "indicators": {
            "ema20": ema20, "ema50": ema50, "ema200": ema200,
            "ema20_slope_percent": ema20_slope_pct,
            "price_vs_ema20_percent": price_vs_ema20_pct,
            "rsi14": rsi14, "atr14": atr14, "atr_percent": atr_pct,
            "macd": macd, "bollinger_bands": bollinger, "adx14": adx,
            "volume": volume_metrics,
        },
        "market_regime": regime,
        "directional_bias": bias,
        "market_structure": {
            "label": structure,
            "recent_swing_highs": [point[1] for point in recent_highs],
            "recent_swing_lows": [point[1] for point in recent_lows],
            "swing_high_bars_ago": len(normalized) - 1 - last_swing_high[0] if last_swing_high else None,
            "swing_low_bars_ago": len(normalized) - 1 - last_swing_low[0] if last_swing_low else None,
            "events": structure_events,
        },
        "candle_diagnostics": candle_diagnostics,
        "liquidity_observations": liquidity_events,
        "liquidity_pools": {"equal_highs": equal_highs, "equal_lows": equal_lows, "tolerance": tolerance},
        "support_resistance": {
            "resistance": [point[1] for point in recent_highs[-3:]],
            "support": [point[1] for point in recent_lows[-3:]],
        },
        "fair_value_gaps": gaps,
        "confluence": confluence,
        "setup_research": setup,
        "limitations": [
            "Deterministic chart diagnostics only; no AI prediction or validated profitability claim.",
            "Only completed candles should be supplied; swing points require two candles to the right to close before confirmation.",
            "EMA, RSI, MACD, ADX, Bollinger and relative-volume values are descriptive indicators, not standalone entry triggers.",
            "BOS, CHOCH, equal highs/lows, candle labels, liquidity observations and fair-value gaps are rule-based observations and can be false or context-dependent.",
            "Confluence counts are transparent rule counts, not calibrated probabilities, win rates or trade approvals.",
            "No multi-timeframe confirmation, contract-unit conversion, funding/fee/slippage model, order-book impact model or backtest validation is included.",
            "No signal is approved or published; live execution remains disabled.",
        ],
    }
