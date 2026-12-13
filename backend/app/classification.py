from __future__ import annotations

from typing import Any

from .config import FILTERS


def classify_asset(asset: dict[str, Any]) -> list[str]:
    """Return explicit exclusion reasons; never silently discard an asset."""
    rules = FILTERS.get("asset_exclusions", {})
    symbol = str(asset.get("symbol", "")).upper().strip()
    name = str(asset.get("name", "")).lower()
    asset_id = str(asset.get("id", "")).lower()
    reasons: list[str] = []

    stable_symbols = {"USDT", "USDC", "BUSD", "DAI", "TUSD", "FDUSD", "USDE", "USDS", "USDD", "PYUSD"}
    if rules.get("stablecoins") and symbol in stable_symbols:
        reasons.append("stablecoin_symbol_match")

    wrapped_terms = ("wrapped", "bridged", "wormhole")
    if rules.get("wrapped_assets") and any(term in name or term in asset_id for term in wrapped_terms):
        reasons.append("possible_wrapped_asset")

    leveraged_terms = ("bull", "bear", "2x", "3x", "5x", "long", "short", "up", "down")
    if rules.get("leveraged_tokens") and any(term in name for term in leveraged_terms):
        reasons.append("possible_leveraged_or_directional_token")

    if rules.get("up_down_tokens") and any(token in symbol for token in ("UP", "DOWN")) and len(symbol) > 2:
        reasons.append("possible_up_down_token")

    if rules.get("fiat_pegged_assets") and symbol in {"EUR", "GBP", "JPY", "TRY", "BRL", "AUD", "CAD", "CHF"}:
        reasons.append("fiat_pegged_symbol_match")

    return sorted(set(reasons))
