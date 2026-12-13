from __future__ import annotations

from pydantic import BaseModel, Field


class Asset(BaseModel):
    asset_id: str
    symbol: str
    name: str
    market_cap_usd: float | None = None
    volume_24h_usd: float | None = None
    price_usd: float | None = None
    market_cap_rank: int | None = None
    source: str = "coingecko"
    excluded: bool = False
    exclusion_reasons: list[str] = Field(default_factory=list)


class ContractCheck(BaseModel):
    exchange: str
    symbol: str
    base_asset: str
    quote_asset: str
    contract_type: str
    status: str
    eligible: bool
    reason: str
