from __future__ import annotations

from decimal import Decimal, InvalidOperation
import math
from typing import Any


def _number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if math.isfinite(parsed) and parsed >= 0 else None


def _timestamp(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if parsed > 0 else None


def _binance_filters(item: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(entry.get("filterType", "")).upper(): entry
        for entry in item.get("filters", [])
        if isinstance(entry, dict)
    }


def _bitget_tick_size(item: dict[str, Any]) -> float | None:
    step = _number(item.get("priceEndStep"))
    decimals = _number(item.get("pricePlace"))
    if step is None or decimals is None or decimals > 18:
        return None
    try:
        return float(Decimal(str(item.get("priceEndStep"))) * (Decimal(10) ** -int(decimals)))
    except (InvalidOperation, ValueError, OverflowError):
        return None


def _canonical_match(base_asset: str, assets: list[dict[str, Any]]) -> dict[str, Any]:
    candidates = []
    for asset in assets:
        symbol = str(asset.get("symbol", "")).strip().upper()
        asset_id = str(asset.get("id", "")).strip()
        if symbol == base_asset and asset_id:
            candidates.append({
                "canonical_asset_id": "coingecko:" + asset_id,
                "name": str(asset.get("name", "")),
                "symbol": symbol,
                "source_id": asset_id,
            })

    # De-duplicate repeated provider rows without choosing between different assets.
    unique = {item["canonical_asset_id"]: item for item in candidates}
    values = list(unique.values())
    if len(values) == 1:
        return {
            "canonical_mapping_status": "matched",
            "canonical_asset_id": values[0]["canonical_asset_id"],
            "canonical_name": values[0]["name"],
            "canonical_symbol": values[0]["symbol"],
            "canonical_candidates": values,
            "canonical_mapping_reason": "unique_exact_symbol_match",
        }
    if len(values) > 1:
        return {
            "canonical_mapping_status": "ambiguous",
            "canonical_asset_id": None,
            "canonical_name": None,
            "canonical_symbol": base_asset,
            "canonical_candidates": values,
            "canonical_mapping_reason": "multiple_assets_share_exchange_base_symbol",
        }
    return {
        "canonical_mapping_status": "unmatched",
        "canonical_asset_id": None,
        "canonical_name": None,
        "canonical_symbol": base_asset or None,
        "canonical_candidates": [],
        "canonical_mapping_reason": "no_exact_symbol_match_in_current_discovery_page",
    }


def normalize_instrument(exchange: str, item: dict[str, Any], assets: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Normalize public instrument metadata without inventing an absent contract multiplier."""
    venue = exchange.strip().lower()
    if venue == "binance":
        symbol = str(item.get("symbol", "")).upper()
        base = str(item.get("baseAsset", "")).upper()
        quote = str(item.get("quoteAsset", "")).upper()
        settle = str(item.get("marginAsset", "")).upper() or None
        raw_type = str(item.get("contractType", ""))
        status = str(item.get("status", ""))
        filters = _binance_filters(item)
        price_filter = filters.get("PRICE_FILTER", {})
        lot_filter = filters.get("LOT_SIZE", {})
        market_lot = filters.get("MARKET_LOT_SIZE", {})
        notional_filter = filters.get("NOTIONAL", filters.get("MIN_NOTIONAL", {}))
        price_tick = _number(price_filter.get("tickSize"))
        qty_step = _number(lot_filter.get("stepSize"))
        min_qty = _number(lot_filter.get("minQty"))
        max_limit_qty = _number(lot_filter.get("maxQty"))
        max_market_qty = _number(market_lot.get("maxQty")) or max_limit_qty
        min_notional = _number(notional_filter.get("minNotional", notional_filter.get("notional")))
        contract_type = "linear_perpetual" if raw_type.upper() == "PERPETUAL" else raw_type.lower()
        is_eligible = (
            quote == "USDT" and raw_type.upper() == "PERPETUAL"
            and status.upper() == "TRADING"
            and (settle in (None, "USDT"))
        )
        quantity_unit = "base_asset"
        base_qty_per_unit = 1.0
        contract_value = contract_multiplier = contract_value_currency = base_qty_per_contract = None
        listing_time = _timestamp(item.get("onboardDate"))
        expiry_time = _timestamp(item.get("deliveryDate"))
    elif venue == "bybit":
        symbol = str(item.get("symbol", "")).upper()
        base = str(item.get("baseCoin", "")).upper()
        quote = str(item.get("quoteCoin", "")).upper()
        settle = str(item.get("settleCoin", "")).upper() or None
        raw_type = str(item.get("contractType", ""))
        status = str(item.get("status", ""))
        price_filter = item.get("priceFilter") or {}
        lot_filter = item.get("lotSizeFilter") or {}
        price_tick = _number(price_filter.get("tickSize"))
        qty_step = _number(lot_filter.get("qtyStep"))
        min_qty = _number(lot_filter.get("minOrderQty"))
        max_limit_qty = _number(lot_filter.get("maxOrderQty"))
        max_market_qty = _number(lot_filter.get("maxMktOrderQty")) or max_limit_qty
        min_notional = _number(lot_filter.get("minNotionalValue"))
        contract_type = "linear_perpetual" if raw_type.lower() == "linearperpetual" else raw_type.lower()
        is_eligible = (
            quote == "USDT" and (settle in (None, "USDT"))
            and raw_type.lower() == "linearperpetual" and status.lower() == "trading"
        )
        quantity_unit = "base_asset"
        base_qty_per_unit = 1.0
        contract_value = contract_multiplier = contract_value_currency = base_qty_per_contract = None
        listing_time = _timestamp(item.get("launchTime"))
        expiry_time = _timestamp(item.get("deliveryTime"))
    elif venue == "bitget":
        symbol = str(item.get("symbol", "")).upper()
        base = str(item.get("baseCoin", "")).upper()
        quote = str(item.get("quoteCoin", "")).upper()
        supported_margin = item.get("supportMarginCoins") or []
        settle = "USDT" if "USDT" in [str(x).upper() for x in supported_margin] else quote or None
        raw_type = str(item.get("symbolType", ""))
        status = str(item.get("symbolStatus", ""))
        price_tick = _bitget_tick_size(item)
        qty_step = _number(item.get("sizeMultiplier"))
        min_qty = _number(item.get("minTradeNum"))
        max_limit_qty = _number(item.get("maxOrderQty"))
        max_market_qty = _number(item.get("maxMarketOrderQty")) or max_limit_qty
        min_notional = _number(item.get("minTradeUSDT"))
        contract_type = "linear_perpetual" if raw_type.lower() == "perpetual" else raw_type.lower()
        is_eligible = quote == "USDT" and raw_type.lower() == "perpetual" and status.lower() == "normal" and settle == "USDT"
        quantity_unit = "base_asset"
        base_qty_per_unit = 1.0
        contract_value = contract_multiplier = contract_value_currency = base_qty_per_contract = None
        listing_time = _timestamp(item.get("launchTime"))
        expiry_time = _timestamp(item.get("deliveryTime"))
    elif venue == "okx":
        symbol = str(item.get("instId", "")).upper()
        parts = symbol.split("-")
        base = parts[0] if len(parts) >= 3 else ""
        quote = parts[1] if len(parts) >= 3 else ""
        settle = str(item.get("settleCcy", "")).upper() or None
        raw_type = str(item.get("ctType", ""))
        product_type = str(item.get("instType", ""))
        status = str(item.get("state", ""))
        price_tick = _number(item.get("tickSz"))
        qty_step = _number(item.get("lotSz"))
        min_qty = _number(item.get("minSz"))
        max_limit_qty = _number(item.get("maxLmtSz"))
        max_market_qty = _number(item.get("maxMktSz"))
        min_notional = None
        contract_type = "linear_perpetual" if raw_type.lower() == "linear" and product_type.upper() == "SWAP" else raw_type.lower()
        is_eligible = (
            product_type.upper() == "SWAP" and len(parts) == 3 and parts[2] == "SWAP"
            and quote == "USDT" and settle == "USDT"
            and raw_type.lower() == "linear" and status.lower() == "live"
        )
        quantity_unit = "contracts"
        base_qty_per_unit = None
        contract_value = _number(item.get("ctVal"))
        contract_multiplier = _number(item.get("ctMult"))
        contract_value_currency = str(item.get("ctValCcy", "")).upper() or None
        base_qty_per_contract = (
            contract_value if raw_type.lower() == "linear"
            and contract_value_currency == base and contract_value is not None
            else None
        )
        listing_time = _timestamp(item.get("listTime"))
        expiry_time = _timestamp(item.get("expTime"))
    else:
        return None

    if not base or not symbol:
        return None
    identity = _canonical_match(base, assets)
    return {
        "exchange": venue,
        "instrument_id": symbol,
        "native_symbol": symbol,
        "base_asset": base,
        "quote_asset": quote or None,
        "settle_asset": settle,
        "contract_type": contract_type,
        "raw_contract_type": raw_type,
        "status": status,
        "eligible_usdt_linear_perpetual": bool(is_eligible),
        "order_quantity_unit": quantity_unit,
        "base_quantity_per_order_unit": base_qty_per_unit,
        "quantity_step": qty_step,
        "min_order_quantity": min_qty,
        "max_limit_order_quantity": max_limit_qty,
        "max_market_order_quantity": max_market_qty,
        "price_tick_size": price_tick,
        "min_order_notional_usdt": min_notional,
        "contract_value": contract_value,
        "contract_value_currency": contract_value_currency,
        "contract_multiplier": contract_multiplier,
        "base_quantity_per_contract": base_qty_per_contract,
        "listing_time_ms": listing_time,
        "expiry_time_ms": expiry_time,
        "specification_completeness": (
            "complete_for_basic_order_sizing"
            if price_tick is not None and qty_step is not None and min_qty is not None and quantity_unit
            and (quantity_unit != "contracts" or base_qty_per_contract is not None)
            else "partial"
        ),
        **identity,
    }


def build_instrument_registry(
    metadata: dict[str, list[dict[str, Any]]],
    assets: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    instruments: list[dict[str, Any]] = []
    for exchange, rows in metadata.items():
        if not isinstance(rows, list):
            continue
        for item in rows:
            if not isinstance(item, dict):
                continue
            normalized = normalize_instrument(exchange, item, assets)
            if normalized is not None and normalized["eligible_usdt_linear_perpetual"]:
                instruments.append(normalized)
    return sorted(
        instruments,
        key=lambda row: (
            row["canonical_mapping_status"] != "matched",
            row["base_asset"],
            row["exchange"],
        ),
    )


def summarize_registry(instruments: list[dict[str, Any]]) -> dict[str, Any]:
    venues = ("binance", "bybit", "bitget", "okx")
    return {
        "total": len(instruments),
        "matched": sum(row["canonical_mapping_status"] == "matched" for row in instruments),
        "ambiguous": sum(row["canonical_mapping_status"] == "ambiguous" for row in instruments),
        "unmatched": sum(row["canonical_mapping_status"] == "unmatched" for row in instruments),
        "complete_for_basic_order_sizing": sum(
            row["specification_completeness"] == "complete_for_basic_order_sizing"
            for row in instruments
        ),
        "by_exchange": {
            venue: sum(row["exchange"] == venue for row in instruments)
            for venue in venues
        },
    }
