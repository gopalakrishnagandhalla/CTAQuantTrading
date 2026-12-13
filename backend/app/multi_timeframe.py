from __future__ import annotations

from typing import Any


# Lower / primary / higher. All intervals are supported by the four REST adapters.
_TIMEFRAME_STACKS: dict[str, tuple[str, str, str]] = {
    "5m": ("3m", "5m", "15m"),
    "15m": ("5m", "15m", "1h"),
    "1h": ("15m", "1h", "4h"),
    "4h": ("1h", "4h", "1d"),
    "1d": ("4h", "1d", "1w"),
}


def timeframe_stack(primary: str) -> tuple[str, str, str]:
    try:
        return _TIMEFRAME_STACKS[primary]
    except KeyError as exc:
        raise ValueError(
            "Multi-timeframe analysis supports: " + ", ".join(_TIMEFRAME_STACKS)
        ) from exc


def build_multi_timeframe_confirmation(
    reports: list[dict[str, Any]], candidate_side: str | None
) -> dict[str, Any]:
    """Require all three valid closed-candle timeframes to agree with candidate side."""
    by_timeframe = {str(item.get("timeframe")): item for item in reports}
    ordered = [by_timeframe[key] for key in by_timeframe]
    biases = [
        item.get("directional_bias")
        if item.get("status") == "ok" else None
        for item in ordered
    ]
    available = [bias for bias in biases if bias in {"bullish", "bearish"}]
    bullish_count = sum(bias == "bullish" for bias in available)
    bearish_count = sum(bias == "bearish" for bias in available)
    blocking: list[str] = []
    warnings: list[str] = []

    failed_timeframes = [
        str(item.get("timeframe"))
        for item in ordered if item.get("status") != "ok"
    ]
    if failed_timeframes:
        blocking.append("timeframe_data_unavailable:" + ",".join(failed_timeframes))

    if candidate_side not in {"long", "short"}:
        blocking.append("no_directional_research_candidate")
        expected_bias = None
    else:
        expected_bias = "bullish" if candidate_side == "long" else "bearish"
        contrary = [
            str(item.get("timeframe"))
            for item in ordered
            if item.get("status") == "ok"
            and item.get("directional_bias") not in {expected_bias}
        ]
        if contrary:
            blocking.append("timeframe_bias_not_aligned:" + ",".join(contrary))

    valid_stack = len(ordered) == 3 and not failed_timeframes
    all_same = valid_stack and len(available) == 3 and len(set(available)) == 1
    side_matches = all_same and expected_bias is not None and available[0] == expected_bias
    if not valid_stack:
        status = "unavailable"
    elif side_matches:
        status = "aligned"
    elif bullish_count and bearish_count:
        status = "conflicted"
    else:
        status = "not_aligned"

    if status == "not_aligned" and not blocking:
        warnings.append("All timeframes did not produce the same directional bias.")

    return {
        "status": status,
        "candidate_side": candidate_side,
        "expected_bias": expected_bias,
        "confirmed_for_research": bool(side_matches),
        "timeframes": ordered,
        "bias_counts": {
            "bullish": bullish_count,
            "bearish": bearish_count,
            "unavailable_or_mixed": len(ordered) - len(available),
        },
        "blocking_reasons": list(dict.fromkeys(blocking)),
        "warnings": warnings,
        "rule": "Lower, primary and higher timeframe must each pass closed-candle quality and show the same EMA directional bias. This is a strict rule-based filter, not a probability or predictive claim.",
    }
