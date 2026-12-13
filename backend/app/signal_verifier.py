from __future__ import annotations

import hashlib
import json
import math
from typing import Any


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def verify_research_candidate(
    *,
    setup: dict[str, Any],
    primary_analysis: dict[str, Any],
    data_quality: dict[str, Any],
    multi_timeframe: dict[str, Any],
    liquidity: dict[str, Any],
    funding: dict[str, Any],
) -> dict[str, Any]:
    """Independent deterministic cross-check. Never authorizes or emits an order."""
    reasons: list[str] = []
    checks: list[dict[str, Any]] = []

    def record(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail})
        if not passed:
            reasons.append(name + ": " + detail)

    side = setup.get("side")
    entry = _finite(setup.get("entry_reference"))
    stop = _finite(setup.get("invalidation"))
    target = _finite(setup.get("target_reference"))
    last_close = _finite(primary_analysis.get("latest_close"))
    requested_rr = _finite(setup.get("risk_reward"))

    has_candidate = (
        setup.get("status") == "research_candidate_not_a_signal"
        and side in {"long", "short"}
    )
    record("candidate_exists", has_candidate, "A conditional long/short research candidate is required.")

    geometry_ok = False
    actual_rr = None
    if has_candidate and None not in (entry, stop, target):
        risk = entry - stop if side == "long" else stop - entry
        reward = target - entry if side == "long" else entry - target
        geometry_ok = risk > 0 and reward > 0
        if geometry_ok:
            actual_rr = reward / risk
            geometry_ok = requested_rr is not None and actual_rr + 1e-9 >= requested_rr
    record(
        "risk_geometry",
        geometry_ok,
        "Entry, invalidation and target must be ordered correctly and independently recomputed R:R must meet the requested ratio.",
    )

    close_ok = (
        entry is not None and last_close is not None
        and abs(entry - last_close) <= max(abs(last_close) * 1e-10, 1e-10)
    )
    record("entry_matches_analyzed_close", close_ok, "Entry reference must equal the latest analyzed completed-candle close.")

    expected_bias = "bullish" if side == "long" else "bearish" if side == "short" else None
    indicators = primary_analysis.get("indicators") if isinstance(primary_analysis.get("indicators"), dict) else {}
    ema20 = _finite(indicators.get("ema20"))
    ema50 = _finite(indicators.get("ema50"))
    independently_computed_bias = None
    if last_close is not None and ema20 is not None and ema50 is not None:
        if last_close > ema20 > ema50:
            independently_computed_bias = "bullish"
        elif last_close < ema20 < ema50:
            independently_computed_bias = "bearish"
        else:
            independently_computed_bias = "mixed"
    bias_ok = (
        independently_computed_bias == expected_bias
        and primary_analysis.get("directional_bias") == independently_computed_bias
    )
    record(
        "independent_ema_bias",
        bias_ok,
        f"Verifier recomputed EMA bias as {independently_computed_bias or 'unavailable'}; candidate side requires {expected_bias or 'a directional side'}.",
    )

    quality_ok = data_quality.get("analysis_eligible") is True
    record("primary_data_quality", quality_ok, "Primary timeframe must pass completed-candle quality and freshness checks.")

    mtf_rows = multi_timeframe.get("timeframes") if isinstance(multi_timeframe.get("timeframes"), list) else []
    mtf_biases = [row.get("directional_bias") for row in mtf_rows if isinstance(row, dict)]
    mtf_ok = (
        multi_timeframe.get("confirmed_for_research") is True
        and multi_timeframe.get("status") == "aligned"
        and len(mtf_rows) == 3
        and all(row.get("status") == "ok" for row in mtf_rows if isinstance(row, dict))
        and len(mtf_biases) == 3
        and expected_bias is not None
        and all(bias == expected_bias for bias in mtf_biases)
    )
    record("multi_timeframe_alignment", mtf_ok, "Verifier independently checks three valid timeframe reports and requires every bias to match the candidate side.")

    liquidity_limits = liquidity.get("limits") if isinstance(liquidity.get("limits"), dict) else {}
    slippage = liquidity.get("slippage_estimate") if isinstance(liquidity.get("slippage_estimate"), dict) else {}
    spread = _finite(liquidity.get("spread_bps"))
    depth = _finite(liquidity.get("visible_depth_usdt_on_side"))
    book_age = _finite(liquidity.get("orderbook_age_seconds"))
    simulated_slippage = _finite(slippage.get("slippage_bps_including_half_spread"))
    max_spread = _finite(liquidity_limits.get("max_spread_bps"))
    max_slippage = _finite(liquidity_limits.get("max_slippage_bps"))
    min_depth = _finite(liquidity_limits.get("min_visible_depth_usdt"))
    max_book_age = _finite(liquidity_limits.get("max_book_age_seconds"))
    liquidity_recomputed = (
        liquidity.get("status") == "pass"
        and liquidity.get("quantity_unit") == "base_asset"
        and spread is not None and max_spread is not None and spread <= max_spread
        and depth is not None and min_depth is not None and depth >= min_depth
        and book_age is not None and max_book_age is not None and book_age <= max_book_age
        and simulated_slippage is not None and max_slippage is not None
        and simulated_slippage <= max_slippage
    )
    record(
        "liquidity_and_slippage_recomputed",
        liquidity_recomputed,
        "Verifier checks normalized base units, visible side depth, spread, order-book age and simulated slippage against the returned limits.",
    )

    funding_rate = _finite(funding.get("funding_rate"))
    funding_limit = _finite(funding.get("maximum_adverse_funding_bps_per_interval"))
    adverse_funding_bps = (
        funding_rate * 10000.0 if side == "long"
        else -funding_rate * 10000.0 if side == "short" and funding_rate is not None
        else None
    )
    funding_recomputed = (
        funding.get("status") == "pass"
        and adverse_funding_bps is not None
        and funding_limit is not None
        and adverse_funding_bps <= funding_limit
    )
    record(
        "funding_cost_recomputed",
        funding_recomputed,
        "Verifier independently recomputes candidate-side funding cost from the signed rate and compares it with the configured basis-point limit.",
    )

    confluence = setup.get("confluence") if isinstance(setup.get("confluence"), dict) else {}
    aligned = int(confluence.get("aligned_factors") or 0)
    conflicts = int(confluence.get("conflicting_factors") or 0)
    available = int(confluence.get("available_factors") or 0)
    confluence_ok = aligned >= 3 and conflicts == 0 and available >= 4
    record(
        "primary_confluence",
        confluence_ok,
        f"Requires at least 3 aligned, 0 conflicting and 4 available factors; observed {aligned}/{conflicts}/{available}.",
    )

    passed = bool(checks) and all(item["passed"] for item in checks)
    status = "research_filters_passed_not_a_signal" if passed else "rejected_or_unverified"
    audit_payload = {
        "side": side,
        "entry": entry,
        "stop": stop,
        "target": target,
        "actual_rr": actual_rr,
        "checks": checks,
        "status": status,
    }
    verification_id = hashlib.sha256(
        json.dumps(audit_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:20]
    return {
        "verifier": "CTA independent research verifier v2",
        "verification_id": verification_id,
        "status": status,
        "verified_for_research": passed,
        "actual_risk_reward": actual_rr,
        "checks": checks,
        "blocking_reasons": reasons,
        "signal_approved": False,
        "execution_enabled": False,
        "notice": "This verifier independently recomputes key EMA, risk geometry, timeframe agreement, liquidity limits and funding cost. It is still a deterministic software cross-check, not a calibrated probability, external strategy validation or trade authorization.",
    }
