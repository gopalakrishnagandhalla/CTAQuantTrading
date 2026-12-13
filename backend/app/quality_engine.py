from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
from typing import Any


# Fixed UTC candle durations. Monthly candles are handled by calendar arithmetic.
_INTERVAL_MS = {
    "1m": 60_000,
    "3m": 180_000,
    "5m": 300_000,
    "15m": 900_000,
    "30m": 1_800_000,
    "1h": 3_600_000,
    "2h": 7_200_000,
    "4h": 14_400_000,
    "6h": 21_600_000,
    "8h": 28_800_000,
    "12h": 43_200_000,
    "1d": 86_400_000,
    "3d": 259_200_000,
    "1w": 604_800_000,
}
_CORE_SOURCE_NAMES = {
    "ticker": {"ticker"},
    "candles": {"candles", "klines"},
    "orderbook": {"orderbook", "book"},
}


def _finite_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _to_timestamp_ms(value: Any) -> int | None:
    try:
        stamp = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return stamp if stamp > 0 else None


def _month_start_ms(year: int, month: int) -> int:
    return int(datetime(year, month, 1, tzinfo=timezone.utc).timestamp() * 1000)


def _previous_month_start_ms(now_ms: int) -> int:
    current = datetime.fromtimestamp(now_ms / 1000, timezone.utc)
    if current.month == 1:
        return _month_start_ms(current.year - 1, 12)
    return _month_start_ms(current.year, current.month - 1)


def _next_month_start_ms(stamp_ms: int) -> int:
    current = datetime.fromtimestamp(stamp_ms / 1000, timezone.utc)
    if current.month == 12:
        return _month_start_ms(current.year + 1, 1)
    return _month_start_ms(current.year, current.month + 1)


def _expected_latest_closed_open(now_ms: int, interval: str) -> int | None:
    if interval == "1M":
        return _previous_month_start_ms(now_ms)
    duration = _INTERVAL_MS.get(interval)
    if duration is None:
        return None
    if interval == "1w":
        current = datetime.fromtimestamp(now_ms / 1000, timezone.utc)
        monday = current.replace(hour=0, minute=0, second=0, microsecond=0)
        monday = monday - timedelta(days=current.weekday())
        return int(monday.timestamp() * 1000) - duration
    return (now_ms // duration) * duration - duration


def _closed_interval_end_ms(open_ms: int, interval: str) -> int:
    if interval == "1M":
        return _next_month_start_ms(open_ms)
    return open_ms + _INTERVAL_MS[interval]


def select_closed_candles(
    candles: list[Any], interval: str, *, now_ms: int | None = None
) -> list[dict[str, Any]]:
    """Return candles whose open time is no later than the latest fully closed interval."""
    observed_now = int(
        now_ms if now_ms is not None
        else datetime.now(timezone.utc).timestamp() * 1000
    )
    expected_open = _expected_latest_closed_open(observed_now, interval)
    if expected_open is None:
        raise ValueError(f"Unsupported candle interval for closed-candle selection: {interval}")
    pairs = _valid_candle_pairs(candles)
    return [
        candle for stamp, candle in sorted(pairs, key=lambda item: item[0])
        if stamp <= expected_open
    ]


def _count_missing_months(previous_ms: int, current_ms: int) -> tuple[int, bool]:
    expected = _next_month_start_ms(previous_ms)
    missing = 0
    for _ in range(240):
        if expected == current_ms:
            return missing, False
        if expected > current_ms:
            return missing, True
        missing += 1
        expected = _next_month_start_ms(expected)
    return missing, True


def _candle_integrity(
    candles: list[Any], interval: str
) -> dict[str, Any]:
    valid_rows: list[tuple[int, dict[str, Any]]] = []
    invalid_rows = 0
    previous_stamp: int | None = None
    monotonic = True

    for candle in candles:
        if not isinstance(candle, dict):
            invalid_rows += 1
            continue
        stamp = _to_timestamp_ms(candle.get("timestamp_ms"))
        values = [
            _finite_number(candle.get(key))
            for key in ("open", "high", "low", "close", "volume")
        ]
        if stamp is None or any(value is None for value in values):
            invalid_rows += 1
            continue
        open_price, high, low, close, volume = values
        assert open_price is not None and high is not None and low is not None
        assert close is not None and volume is not None
        if (
            min(open_price, high, low, close) <= 0
            or volume < 0
            or high < max(open_price, close, low)
            or low > min(open_price, close, high)
        ):
            invalid_rows += 1
            continue
        if previous_stamp is not None and stamp <= previous_stamp:
            monotonic = False
        previous_stamp = stamp
        valid_rows.append((stamp, candle))

    valid_rows.sort(key=lambda item: item[0])
    gap_count = 0
    irregular_spacing = False
    if interval == "1M":
        for (left, _), (right, _) in zip(valid_rows, valid_rows[1:]):
            missing, irregular = _count_missing_months(left, right)
            gap_count += missing
            irregular_spacing = irregular_spacing or irregular
    else:
        duration = _INTERVAL_MS.get(interval)
        if duration is not None:
            for (left, _), (right, _) in zip(valid_rows, valid_rows[1:]):
                delta = right - left
                steps = round(delta / duration)
                if steps < 1 or abs(delta - steps * duration) > 1000:
                    irregular_spacing = True
                elif steps > 1:
                    gap_count += steps - 1

    return {
        "received_candles": len(candles),
        "valid_candles": len(valid_rows),
        "invalid_candle_rows": invalid_rows,
        "timestamps_monotonic": monotonic,
        "missing_intervals": gap_count,
        "irregular_spacing": irregular_spacing,
        "first_candle_timestamp_ms": valid_rows[0][0] if valid_rows else None,
        "last_candle_timestamp_ms": valid_rows[-1][0] if valid_rows else None,
    }


def assess_snapshot_quality(
    snapshot: dict[str, Any],
    *,
    now_ms: int | None = None,
    minimum_candles: int = 20,
    maximum_lag_intervals: int = 2,
) -> dict[str, Any]:
    """Assess source coverage, OHLCV integrity and closed-candle freshness.

    This is a deterministic data-quality gate, not a liquidity score or trading signal.
    """
    observed_now = int(now_ms if now_ms is not None else datetime.now(timezone.utc).timestamp() * 1000)
    interval = str(snapshot.get("interval") or "")
    candles_value = snapshot.get("candles")
    candles = candles_value if isinstance(candles_value, list) else []
    legacy = snapshot.get("quality") if isinstance(snapshot.get("quality"), dict) else {}
    legacy_warnings = [str(item) for item in (legacy.get("warnings") or [])]
    source_errors_value = legacy.get("source_errors") or {}
    source_errors = (
        {str(key): str(value)[:300] for key, value in source_errors_value.items()}
        if isinstance(source_errors_value, dict) else {"unknown": str(source_errors_value)[:300]}
    )

    blocking: list[str] = []
    warnings: list[str] = []
    for warning in legacy_warnings:
        if warning.startswith(("candles_invalid", "no_candles_returned", "orderbook_invalid")):
            blocking.append(warning)
        elif warning.startswith("missing_sources:"):
            missing = {
                item.strip() for item in warning.partition(":")[2].split(",") if item.strip()
            }
            missing_core = sorted(
                key for key, names in _CORE_SOURCE_NAMES.items()
                if names.intersection(missing)
            )
            if missing_core:
                blocking.append("missing_core_sources:" + ",".join(missing_core))
            optional_missing = sorted(missing.difference(
                set().union(*_CORE_SOURCE_NAMES.values())
            ))
            if optional_missing:
                warnings.append("missing_optional_sources:" + ",".join(optional_missing))
        elif warning not in {"candles_stale"}:
            warnings.append(warning)

    for source, message in source_errors.items():
        if source in set().union(*_CORE_SOURCE_NAMES.values()):
            blocking.append(f"core_source_error:{source}")
        else:
            warnings.append(f"optional_source_error:{source}")

    integrity = _candle_integrity(candles, interval)
    valid_count = integrity["valid_candles"]
    if valid_count == 0:
        blocking.append("no_valid_candles")
    if integrity["invalid_candle_rows"] > 0:
        blocking.append(f"invalid_candle_rows:{integrity['invalid_candle_rows']}")
    if not integrity["timestamps_monotonic"]:
        blocking.append("candle_timestamps_not_monotonic")
    if integrity["irregular_spacing"]:
        blocking.append("candle_spacing_irregular")
    if integrity["missing_intervals"] > 0:
        blocking.append(f"candle_gaps_detected:{integrity['missing_intervals']}")
    if valid_count < minimum_candles:
        blocking.append(f"insufficient_candles:{valid_count}/{minimum_candles}")

    ticker = snapshot.get("ticker") if isinstance(snapshot.get("ticker"), dict) else {}
    last_price = _finite_number(ticker.get("last_price"))
    if last_price is None or last_price <= 0:
        blocking.append("ticker_last_price_missing_or_invalid")

    book = snapshot.get("orderbook") if isinstance(snapshot.get("orderbook"), dict) else {}
    bid = _finite_number(book.get("best_bid"))
    ask = _finite_number(book.get("best_ask"))
    spread = _finite_number(book.get("spread_bps"))
    if bid is None or ask is None or spread is None or min(bid, ask) <= 0 or ask < bid or spread < 0:
        blocking.append("orderbook_missing_or_invalid")

    expected_open = _expected_latest_closed_open(observed_now, interval)
    latest_closed: int | None = None
    latest_age_seconds: float | None = None
    lag_intervals: int | None = None
    freshness_status = "unknown"
    if expected_open is None:
        blocking.append(f"unsupported_freshness_interval:{interval or 'missing'}")
    else:
        closed_stamps = [
            stamp for stamp, _ in _valid_candle_pairs(candles)
            if stamp <= expected_open
        ]
        if not closed_stamps:
            blocking.append("no_completed_candle_available")
            freshness_status = "missing"
        else:
            latest_closed = max(closed_stamps)
            close_ms = _closed_interval_end_ms(latest_closed, interval)
            latest_age_seconds = max(0.0, (observed_now - close_ms) / 1000)
            lag_intervals = _interval_lag(latest_closed, expected_open, interval)
            if lag_intervals is None:
                blocking.append("cannot_calculate_candle_lag")
                freshness_status = "unknown"
            elif lag_intervals > maximum_lag_intervals:
                blocking.append(f"stale_closed_candle_lag:{lag_intervals}_intervals")
                freshness_status = "stale"
            elif lag_intervals > 0:
                warnings.append(f"latest_closed_candle_lag:{lag_intervals}_intervals")
                freshness_status = "delayed"
            else:
                freshness_status = "fresh"

    # Core derivatives values are not part of the OHLCV trend calculator, but
    # flag their absence so downstream derivatives-based rules can fail closed.
    derivatives = snapshot.get("derivatives") if isinstance(snapshot.get("derivatives"), dict) else {}
    if derivatives.get("funding_rate") is None:
        warnings.append("funding_rate_unavailable")
    if derivatives.get("open_interest") is None and derivatives.get("open_interest_contracts") is None:
        warnings.append("open_interest_unavailable")

    if integrity["missing_intervals"] > 0:
        warnings.append("OHLCV history contains missing intervals; analysis is blocked.")
    if integrity["invalid_candle_rows"] > 0:
        warnings.append("One or more OHLCV rows failed validation.")
    if integrity["irregular_spacing"]:
        warnings.append("OHLCV timestamps do not follow the selected interval cadence.")

    retrieved_at = snapshot.get("retrieved_at")
    retrieval_age_seconds = None
    if isinstance(retrieved_at, str):
        try:
            parsed = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            retrieval_age_seconds = max(0.0, observed_now / 1000 - parsed.timestamp())
            if retrieval_age_seconds > 300:
                warnings.append(f"snapshot_retrieval_age_seconds:{int(retrieval_age_seconds)}")
        except ValueError:
            warnings.append("snapshot_retrieved_at_unparseable")

    closed_candle_count = sum(
        1 for stamp, _ in _valid_candle_pairs(candles)
        if expected_open is not None and stamp <= expected_open
    )
    required_analysis_candles = max(60, minimum_candles)
    if closed_candle_count < required_analysis_candles:
        blocking.append(
            f"insufficient_closed_candles:{closed_candle_count}/{required_analysis_candles}"
        )

    # Preserve order while removing duplicate messages from adapter and assessor.
    blocking = list(dict.fromkeys(blocking))
    warnings = list(dict.fromkeys(warnings))
    status = "blocked" if blocking else ("warning" if warnings else "ok")
    analysis_eligible = (
        not blocking
        and closed_candle_count >= max(60, minimum_candles)
        and integrity["missing_intervals"] == 0
        and integrity["invalid_candle_rows"] == 0
        and integrity["irregular_spacing"] is False
        and freshness_status == "fresh"
    )
    return {
        "status": status,
        "analysis_eligible": analysis_eligible,
        "minimum_candles_required": minimum_candles,
        "candle_count": valid_count,
        "closed_candle_count": closed_candle_count,
        "blocking_reasons": blocking,
        "warnings": warnings,
        "source_errors": source_errors,
        "freshness": {
            "status": freshness_status,
            "interval": interval,
            "expected_latest_closed_open_ms": expected_open,
            "latest_closed_candle_open_ms": latest_closed,
            "latest_closed_candle_age_seconds": latest_age_seconds,
            "lag_intervals": lag_intervals,
            "maximum_lag_intervals": maximum_lag_intervals,
            "snapshot_retrieval_age_seconds": retrieval_age_seconds,
        },
        "integrity": integrity,
        "source_coverage": {
            "ticker": last_price is not None and last_price > 0,
            "candles": valid_count > 0,
            "orderbook": bid is not None and ask is not None and spread is not None,
            "funding_rate": derivatives.get("funding_rate") is not None,
            "open_interest": (
                derivatives.get("open_interest") is not None
                or derivatives.get("open_interest_contracts") is not None
            ),
        },
        "assessed_at": datetime.fromtimestamp(observed_now / 1000, timezone.utc).isoformat(),
    }


def _valid_candle_pairs(candles: list[Any]) -> list[tuple[int, dict[str, Any]]]:
    result = []
    for candle in candles:
        if not isinstance(candle, dict):
            continue
        stamp = _to_timestamp_ms(candle.get("timestamp_ms"))
        if stamp is not None:
            result.append((stamp, candle))
    return result


def _interval_lag(latest_ms: int, expected_ms: int, interval: str) -> int | None:
    if latest_ms > expected_ms:
        return None
    if interval == "1M":
        months = 0
        current = latest_ms
        for _ in range(240):
            if current == expected_ms:
                return months
            if current > expected_ms:
                return None
            current = _next_month_start_ms(current)
            months += 1
        return None
    duration = _INTERVAL_MS.get(interval)
    if duration is None:
        return None
    delta = expected_ms - latest_ms
    if delta % duration != 0:
        return None
    return delta // duration
