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
    risk_reward = _finite(setup.get("risk_reward"))

    has_candidate = (
        setup.get("status") == "research_candidate_not_a_signal"
        and side in {"long", "short"}
    )
    record("candidate_exists", has_candidate, "A conditional long/short research candidate is required.")

    geometry_ok = False
    actual_rr = None
    if has_candidate and None not in (entry, stop, target):
        if side == "long":
            risk = entry - stop
            reward = target - entry
            geometry_ok = risk > 0 and reward > 0
        else:
            risk = stop - entry
            reward = entry - target
            geometry_ok = risk > 0 and reward > 0
        if geometry_ok:
            actual_rr = reward / risk
            geometry_ok = risk_reward is not None and actual_rr + 1e-9 >= risk_reward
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
    bias_ok = primary_analysis.get("directional_bias") == expected_bias
    record("primary_bias_matches_side", bias_ok, "Primary EMA directional bias must agree with the candidate side.")

    quality_ok = data_quality.get("analysis_eligible") is True
    record("primary_data_quality", quality_ok, "Primary timeframe must pass completed-candle quality and freshness checks.")

    mtf_ok = (
        multi_timeframe.get("confirmed_for_research") is True
        and multi_timeframe.get("status") == "aligned"
    )
    record("multi_timeframe_alignment", mtf_ok, "Lower, primary and higher timeframe must all pass quality and agree with candidate direction.")

    liquidity_ok = liquidity.get("status") == "pass"
    record("liquidity_and_slippage", liquidity_ok, "Hypothetical visible-book depth, spread, book freshness and slippage checks must pass.")

    funding_ok = funding.get("status") == "pass"
    record("funding_confirmation", funding_ok, "Current funding must be available and adverse funding must be inside the configured limit.")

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
        "verifier": "CTA independent research verifier v1",
        "verification_id": verification_id,
        "status": status,
        "verified_for_research": passed,
        "actual_risk_reward": actual_rr,
        "checks": checks,
        "blocking_reasons": reasons,
        "signal_approved": False,
        "execution_enabled": False,
        "notice": "This verifier is a deterministic filter cross-check, not an independently validated strategy, calibrated probability, profitability assessment or trade authorization.",
    }
