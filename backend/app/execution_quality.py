from __future__ import annotations

from typing import Any
import math


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def evaluate_liquidity_and_slippage(
    snapshot: dict[str, Any],
    side: str,
    *,
    test_notional_usdt: float = 1000.0,
    max_spread_bps: float = 8.0,
    max_slippage_bps: float = 10.0,
    min_visible_depth_usdt: float = 10000.0,
    max_book_age_seconds: float = 5.0,
    now_ms: int | None = None,
) -> dict[str, Any]:
    """Walk normalized visible book levels for a hypothetical quote-notional market order.

    It never submits an order. An estimate is only produced when level quantity is
    explicitly normalized to base-asset units by the exchange adapter.
    """
    if side not in {"long", "short"}:
        return {
            "status": "not_evaluated",
            "side": side,
            "blocking_reasons": ["candidate_side_unavailable"],
            "warnings": [],
            "execution_enabled": False,
        }
    if not math.isfinite(test_notional_usdt) or test_notional_usdt <= 0:
        raise ValueError("test_notional_usdt must be positive")
    if not 0 <= max_spread_bps <= 1000 or not 0 <= max_slippage_bps <= 1000:
        raise ValueError("Spread and slippage thresholds must be between 0 and 1000 bps")
    if min_visible_depth_usdt < 0 or max_book_age_seconds <= 0:
        raise ValueError("Depth must be non-negative and book age must be positive")

    book = snapshot.get("orderbook") if isinstance(snapshot.get("orderbook"), dict) else {}
    levels = snapshot.get("orderbook_levels") if isinstance(snapshot.get("orderbook_levels"), dict) else {}
    blocking: list[str] = []
    warnings: list[str] = []

    mid = _number(book.get("mid_price"))
    spread = _number(book.get("spread_bps"))
    unit = levels.get("quantity_unit")
    if unit != "base_asset":
        blocking.append("orderbook_quantity_unit_not_verified_as_base_asset")
    if mid is None or mid <= 0 or spread is None or spread < 0:
        blocking.append("orderbook_mid_or_spread_missing")
    elif spread > max_spread_bps:
        blocking.append(f"spread_exceeds_limit:{spread:.4f}>{max_spread_bps:.4f}_bps")

    bids = levels.get("bids") if isinstance(levels.get("bids"), list) else []
    asks = levels.get("asks") if isinstance(levels.get("asks"), list) else []
    buy_side = side == "long"
    chosen = asks if buy_side else bids
    side_depth = None
    if unit == "base_asset":
        side_depth = sum(
            (_number(row[0]) or 0.0) * (_number(row[1]) or 0.0)
            for row in chosen if isinstance(row, (list, tuple)) and len(row) >= 2
        )
        if side_depth < min_visible_depth_usdt:
            blocking.append(
                f"visible_depth_below_minimum:{side_depth:.2f}<{min_visible_depth_usdt:.2f}_usdt"
            )

    timestamp_ms = _number(levels.get("timestamp_ms"))
    observed_now = now_ms
    if observed_now is None:
        import time
        observed_now = int(time.time() * 1000)
    book_age = None
    if timestamp_ms is None:
        blocking.append("orderbook_timestamp_missing")
    else:
        book_age = max(0.0, (observed_now - int(timestamp_ms)) / 1000.0)
        if book_age > max_book_age_seconds:
            blocking.append(f"orderbook_stale:{book_age:.3f}_seconds")

    estimated = None
    if not blocking and mid is not None:
        target_base_qty = test_notional_usdt / mid
        remaining = target_base_qty
        filled_base = 0.0
        quote_value = 0.0
        levels_used = 0
        last_fill_price = None
        for row in chosen:
            if not isinstance(row, (list, tuple)) or len(row) < 2:
                continue
            price = _number(row[0])
            quantity = _number(row[1])
            if price is None or quantity is None or price <= 0 or quantity <= 0:
                continue
            take = min(remaining, quantity)
            quote_value += take * price
            filled_base += take
            remaining -= take
            levels_used += 1
            last_fill_price = price
            if remaining <= max(target_base_qty * 1e-12, 1e-12):
                break

        if remaining > max(target_base_qty * 1e-9, 1e-12) or filled_base <= 0:
            blocking.append("insufficient_visible_depth_for_test_notional")
        else:
            vwap = quote_value / filled_base
            slippage_bps = (
                (vwap / mid - 1.0) * 10000.0
                if buy_side else (1.0 - vwap / mid) * 10000.0
            )
            estimated = {
                "requested_notional_usdt": test_notional_usdt,
                "filled_base_quantity": filled_base,
                "average_fill_price": vwap,
                "last_visible_fill_price": last_fill_price,
                "levels_consumed": levels_used,
                "slippage_bps_including_half_spread": max(0.0, slippage_bps),
                "visible_depth_usdt_on_side": side_depth,
                "depth_coverage_percent": min(100.0, filled_base / target_base_qty * 100.0),
            }
            if slippage_bps > max_slippage_bps:
                blocking.append(
                    f"estimated_slippage_exceeds_limit:{slippage_bps:.4f}>{max_slippage_bps:.4f}_bps"
                )

    status = "blocked" if blocking else "pass"
    return {
        "status": status,
        "side": side,
        "test_notional_usdt": test_notional_usdt,
        "limits": {
            "max_spread_bps": max_spread_bps,
            "max_slippage_bps": max_slippage_bps,
            "min_visible_depth_usdt": min_visible_depth_usdt,
            "max_book_age_seconds": max_book_age_seconds,
        },
        "spread_bps": spread,
        "visible_depth_usdt_on_side": side_depth,
        "orderbook_age_seconds": book_age,
        "quantity_unit": unit,
        "slippage_estimate": estimated,
        "blocking_reasons": list(dict.fromkeys(blocking)),
        "warnings": warnings,
        "execution_enabled": False,
        "notice": "Hypothetical visible-book walk only. It is not a fill guarantee; displayed depth can change, hidden/RPI liquidity may differ, and fees/funding/latency are not included. No order is sent.",
    }


def evaluate_funding(
    snapshot: dict[str, Any],
    side: str,
    *,
    max_adverse_funding_bps: float = 5.0,
) -> dict[str, Any]:
    if side not in {"long", "short"}:
        return {
            "status": "not_evaluated",
            "side": side,
            "blocking_reasons": ["candidate_side_unavailable"],
            "execution_enabled": False,
        }
    if not 0 <= max_adverse_funding_bps <= 1000:
        raise ValueError("max_adverse_funding_bps must be between 0 and 1000")

    derivatives = snapshot.get("derivatives") if isinstance(snapshot.get("derivatives"), dict) else {}
    rate = _number(derivatives.get("funding_rate"))
    next_funding = derivatives.get("next_funding_time_ms")
    if rate is None:
        return {
            "status": "blocked",
            "side": side,
            "funding_rate": None,
            "blocking_reasons": ["funding_rate_unavailable"],
            "warnings": [],
            "execution_enabled": False,
            "notice": "Funding confirmation fails closed when a current funding rate is unavailable.",
        }

    # Positive funding is paid by longs; negative funding is paid by shorts.
    adverse_rate = rate if side == "long" else -rate
    adverse_bps = adverse_rate * 10000.0
    blocking = []
    warnings = []
    if adverse_bps > max_adverse_funding_bps:
        blocking.append(
            f"adverse_funding_exceeds_limit:{adverse_bps:.4f}>{max_adverse_funding_bps:.4f}_bps"
        )
    if next_funding in (None, "", 0):
        warnings.append("next_funding_time_unavailable")
    return {
        "status": "blocked" if blocking else "pass",
        "side": side,
        "funding_rate": rate,
        "adverse_funding_bps_per_interval": adverse_bps,
        "maximum_adverse_funding_bps_per_interval": max_adverse_funding_bps,
        "next_funding_time_ms": next_funding,
        "payment_direction": (
            "candidate_side_pays" if adverse_rate > 0
            else "candidate_side_receives" if adverse_rate < 0
            else "neutral"
        ),
        "blocking_reasons": blocking,
        "warnings": warnings,
        "execution_enabled": False,
        "notice": "Funding rate is a point-in-time exchange value; it can change before the next funding event. Estimate excludes funding interval changes and future rate changes.",
    }
