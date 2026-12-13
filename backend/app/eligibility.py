from __future__ import annotations

from typing import Any

from .models import ContractCheck


def _normalize(exchange: str, item: dict[str, Any]) -> tuple[str, str, str, str, str]:
    if exchange == "binance":
        return (
            str(item.get("symbol", "")), str(item.get("baseAsset", "")),
            str(item.get("quoteAsset", "")), str(item.get("contractType", "")),
            str(item.get("status", "")),
        )
    if exchange == "bybit":
        return (
            str(item.get("symbol", "")), str(item.get("baseCoin", "")),
            str(item.get("quoteCoin", "")), str(item.get("contractType", "PERPETUAL")),
            str(item.get("status", "")),
        )
    if exchange == "bitget":
        return (
            str(item.get("symbol", "")), str(item.get("baseCoin", "")),
            str(item.get("quoteCoin", "")), str(item.get("symbolType", "perpetual")),
            str(item.get("symbolStatus", "")),
        )
    return (
        str(item.get("instId", "")), str(item.get("uly", "").split("-")[0]),
        str(item.get("settleCcy", "")), str(item.get("instType", "")),
        str(item.get("state", "")),
    )


def verify_contracts(metadata: dict[str, list[dict[str, Any]]], asset_symbols: set[str]) -> list[ContractCheck]:
    checks: list[ContractCheck] = []
    for exchange, instruments in metadata.items():
        for item in instruments:
            symbol, base, quote, contract_type, status = _normalize(exchange, item)
            base = base.upper()
            quote = quote.upper()
            if base not in asset_symbols:
                continue

            is_quote = quote == "USDT"
            if exchange == "okx":
                is_perpetual = contract_type.upper() == "SWAP" and "-USDT-" in symbol.upper()
                is_active = status.lower() == "live"
            elif exchange == "binance":
                is_perpetual = contract_type.upper() == "PERPETUAL"
                is_active = status.upper() == "TRADING"
            elif exchange == "bybit":
                is_perpetual = contract_type.upper() in {"PERPETUAL", "LINEARPERPETUAL", ""}
                is_active = status.lower() == "trading"
            else:
                is_perpetual = "perpetual" in contract_type.lower() or contract_type == ""
                is_active = status.lower() in {"normal", "listed", "online"}

            eligible = is_quote and is_perpetual and is_active
            reason = "active_usdt_perpetual" if eligible else (
                "quote_asset_not_usdt" if not is_quote else
                "not_perpetual_contract" if not is_perpetual else "contract_not_active"
            )
            checks.append(ContractCheck(
                exchange=exchange, symbol=symbol, base_asset=base, quote_asset=quote,
                contract_type=contract_type, status=status, eligible=eligible, reason=reason,
            ))
    return checks
