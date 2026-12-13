from __future__ import annotations

from datetime import datetime, timezone
import asyncio

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
import os

from .analysis_engine import analyze_candles
from .classification import classify_asset
from .eligibility import verify_contracts
from .models import Asset
from .instrument_registry import build_instrument_registry, summarize_registry
from .market_data import fetch_binance_market_snapshot
from .multi_exchange import fetch_exchange_snapshot
from .cross_exchange import compare_exchange_snapshots
from .storage import get_candle_history, initialize_storage, save_snapshot
from .quality_engine import assess_snapshot_quality, select_closed_candles
from .multi_timeframe import timeframe_stack, build_multi_timeframe_confirmation
from .execution_quality import evaluate_liquidity_and_slippage, evaluate_funding
from .signal_verifier import verify_research_candidate
from .providers import (
    ProviderError,
    discover_coingecko,
    discover_coingecko_with_status,
    fetch_futures_metadata,
    fetch_futures_metadata_with_status,
)

allowed_origins = [origin.strip() for origin in os.getenv("CTA_CORS_ORIGINS", "*").split(",") if origin.strip()]

app = FastAPI(
    title="CTAQuantTrading API",
    version="0.1.0",
    description="Research-only crypto asset discovery and futures eligibility verification.",
)

# Public read-only API endpoints are consumed by the static GitHub Pages dashboard.
# Set CTA_CORS_ORIGINS to a comma-separated allowlist when deploying the backend.
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins or ["*"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_storage() -> None:
    await asyncio.to_thread(initialize_storage)


@app.get("/api/health")
async def health() -> dict[str, str | bool]:
    return {
        "status": "ok",
        "mode": "research_only",
        "live_execution": "disabled",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/discovery")
async def discovery(
    per_page: int = Query(default=100, ge=1, le=250),
    page: int = Query(default=1, ge=1),
    include_excluded: bool = False,
) -> dict:
    try:
        raw_assets, provider_status = await discover_coingecko_with_status(
            per_page=per_page, page=page
        )
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    assets: list[Asset] = []
    for item in raw_assets:
        reasons = classify_asset(item)
        if reasons and not include_excluded:
            continue
        assets.append(Asset(
            asset_id=str(item.get("id", "")),
            symbol=str(item.get("symbol", "")).upper(),
            name=str(item.get("name", "")),
            market_cap_usd=item.get("market_cap"),
            volume_24h_usd=item.get("total_volume"),
            price_usd=item.get("current_price"),
            market_cap_rank=item.get("market_cap_rank"),
            excluded=bool(reasons),
            exclusion_reasons=reasons,
        ))
    return {
        "source": "CoinGecko",
        "provider_status": provider_status,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "count": len(assets),
        "assets": [asset.model_dump() for asset in assets],
        "notice": "Discovery listing is not proof of futures availability or a trading recommendation.",
    }


@app.get("/api/instruments")
async def instrument_registry(
    per_page: int = Query(default=250, ge=1, le=250),
    page: int = Query(default=1, ge=1),
) -> dict:
    """Return exchange instrument specs even when CoinGecko identity enrichment is unavailable."""
    assets_result, metadata_result = await asyncio.gather(
        discover_coingecko_with_status(per_page=per_page, page=page),
        fetch_futures_metadata_with_status(),
        return_exceptions=True,
    )

    if isinstance(metadata_result, Exception):
        raise HTTPException(
            status_code=502,
            detail=f"Exchange instrument metadata request failed: {metadata_result}",
        ) from metadata_result

    if isinstance(assets_result, Exception):
        # Exchange contract discovery is still useful without a canonical provider
        # match. Leave identities unmatched rather than blocking the entire registry.
        assets: list[dict] = []
        identity_provider_status = {
            "provider": "CoinGecko",
            "status": "unavailable",
            "warning": str(assets_result),
        }
    else:
        assets, identity_provider_status = assets_result

    metadata, exchange_provider_status = metadata_result
    instruments = build_instrument_registry(metadata, assets)
    summary = summarize_registry(instruments)
    exchange_counts = {
        venue: len(metadata.get(venue, []))
        for venue in ("binance", "bybit", "bitget", "okx")
    }
    unavailable = [
        venue for venue, status in exchange_provider_status.items()
        if status.get("status") != "ok"
    ]
    warnings = []
    if identity_provider_status.get("status") == "unavailable":
        warnings.append(
            "CoinGecko identity enrichment is unavailable. Exchange instruments are "
            "shown with unmatched canonical IDs; do not infer token identity from ticker alone."
        )
    elif identity_provider_status.get("status") == "stale_cache":
        warnings.append(
            "CoinGecko identity enrichment is using stale cached data. Review its cache age."
        )
    for venue in unavailable:
        status = exchange_provider_status[venue]
        if status.get("status") == "error":
            warnings.append(f"{venue} metadata provider error: {status.get('error', 'unknown error')}")
        else:
            warnings.append(f"{venue} metadata provider returned no instruments.")
    if summary["ambiguous"]:
        warnings.append("Ambiguous ticker matches are deliberately left without a canonical asset ID.")
    if summary["unmatched"]:
        warnings.append("Unmatched instruments may be outside the selected CoinGecko page or require a reviewed alias.")
    if not instruments:
        warnings.append("No eligible USDT linear perpetual instruments were normalized from the exchange responses.")

    return {
        "source": "Public exchange instrument metadata + optional CoinGecko identity enrichment",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "identity_provider_status": identity_provider_status,
        "exchange_provider_status": exchange_provider_status,
        "asset_page": {"per_page": per_page, "page": page, "assets_considered": len(assets)},
        "exchange_metadata_counts": exchange_counts,
        "summary": summary,
        "warnings": warnings,
        "instruments": instruments,
        "notice": "Only active USDT linear perpetual candidates are listed. Quantity increments, contract face value and contract multipliers are distinct fields. A missing multiplier is not assumed. A unique ticker match is only a provisional identity link, not proof of legal or economic equivalence across venues.",
    }


@app.get("/api/futures/verify")
async def futures_verify(symbols: str = Query(..., description="Comma-separated base symbols, e.g. BTC,ETH,SOL")) -> dict:
    requested = {value.strip().upper() for value in symbols.split(",") if value.strip()}
    if not requested or len(requested) > 100:
        raise HTTPException(status_code=400, detail="Provide between 1 and 100 comma-separated symbols.")
    try:
        metadata = await fetch_futures_metadata()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Futures metadata request failed: {exc}") from exc

    checks = verify_contracts(metadata, requested)
    available = sorted({check.base_asset for check in checks if check.eligible})
    return {
        "requested_symbols": sorted(requested),
        "verified_symbols": available,
        "checks": [check.model_dump() for check in checks],
        "exchange_data_counts": {name: len(items) for name, items in metadata.items()},
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "notice": "Only public contract metadata is checked. Liquidity, spreads, candles and execution quality are not evaluated.",
    }


@app.get("/api/market/binance/{symbol}")
async def binance_market(
    symbol: str,
    interval: str = Query(default="15m"),
    limit: int = Query(default=200, ge=20, le=1000),
    depth_limit: int = Query(default=20),
) -> dict:
    try:
        snapshot = await fetch_binance_market_snapshot(
            symbol=symbol, interval=interval, limit=limit, depth_limit=depth_limit
        )
        snapshot["storage"] = await asyncio.to_thread(save_snapshot, snapshot)
        return snapshot
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Market data request failed: {exc}") from exc


@app.get("/api/market/{exchange}/{symbol}")
async def multi_exchange_market(
    exchange: str,
    symbol: str,
    interval: str = Query(default="15m"),
    limit: int = Query(default=200, ge=20, le=1000),
    depth_limit: int = Query(default=20, ge=5, le=100),
) -> dict:
    if exchange.lower() == "binance":
        raise HTTPException(status_code=400, detail="Use /api/market/binance/{symbol} for Binance.")
    try:
        snapshot = await fetch_exchange_snapshot(
            exchange=exchange, symbol=symbol, interval=interval,
            limit=limit, depth_limit=depth_limit
        )
        snapshot["storage"] = await asyncio.to_thread(save_snapshot, snapshot)
        return snapshot
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Market data request failed: {exc}") from exc


@app.get("/api/market/compare/{symbol}")
async def compare_market(
    symbol: str,
    interval: str = Query(default="15m"),
    limit: int = Query(default=200, ge=20, le=1000),
    depth_limit: int = Query(default=20, ge=5, le=100),
) -> dict:
    try:
        return await compare_exchange_snapshots(
            symbol=symbol, interval=interval, limit=limit, depth_limit=depth_limit
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Cross-exchange comparison failed: {exc}") from exc


@app.get("/api/history/{exchange}/{symbol}")
async def candle_history(
    exchange: str,
    symbol: str,
    interval: str = Query(default="15m"),
    limit: int = Query(default=500, ge=1, le=5000),
) -> dict:
    allowed = {"binance", "bybit", "bitget", "okx"}
    if exchange.lower() not in allowed:
        raise HTTPException(status_code=400, detail="Unsupported exchange.")
    candles = await asyncio.to_thread(
        get_candle_history, exchange.lower(), symbol.upper(), interval, limit
    )
    return {
        "exchange": exchange.lower(), "symbol": symbol.upper(),
        "interval": interval, "count": len(candles), "candles": candles,
        "notice": "Only snapshots previously collected by this backend are available. Missing history is not fetched automatically.",
    }


@app.get("/api/analysis/{exchange}/{symbol}")
async def market_analysis(
    exchange: str,
    symbol: str,
    interval: str = Query(default="15m"),
    limit: int = Query(default=200, ge=60, le=1000),
    risk_reward: float = Query(default=3.0, ge=1.0, le=5.0),
    test_notional_usdt: float = Query(default=1000.0, ge=10.0, le=1_000_000.0),
    max_spread_bps: float = Query(default=8.0, ge=0.0, le=100.0),
    max_slippage_bps: float = Query(default=10.0, ge=0.0, le=100.0),
    min_visible_depth_usdt: float = Query(default=10000.0, ge=0.0, le=100_000_000.0),
    max_adverse_funding_bps: float = Query(default=5.0, ge=0.0, le=100.0),
) -> dict:
    """Return multi-timeframe research diagnostics and independent filters, never an approved signal."""
    allowed = {"binance", "bybit", "bitget", "okx"}
    venue = exchange.lower()
    if venue not in allowed:
        raise HTTPException(status_code=400, detail="Unsupported exchange.")

    def fetch_snapshot(timeframe: str):
        if venue == "binance":
            return fetch_binance_market_snapshot(
                symbol=symbol, interval=timeframe, limit=limit, depth_limit=100
            )
        return fetch_exchange_snapshot(
            exchange=venue, symbol=symbol, interval=timeframe,
            limit=limit, depth_limit=100
        )

    try:
        stack = timeframe_stack(interval)
        primary_snapshot = await fetch_snapshot(interval)
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

        primary_quality = assess_snapshot_quality(
            primary_snapshot, now_ms=now_ms, minimum_candles=60
        )
        if not primary_quality.get("analysis_eligible"):
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Analysis blocked by the primary timeframe data-quality gate.",
                    "blocking_reasons": primary_quality.get("blocking_reasons", []),
                    "warnings": primary_quality.get("warnings", []),
                    "freshness": primary_quality.get("freshness", {}),
                    "integrity": primary_quality.get("integrity", {}),
                    "closed_candle_count": primary_quality.get("closed_candle_count", 0),
                },
            )

        primary_candles = select_closed_candles(
            primary_snapshot.get("candles") or [], interval, now_ms=now_ms
        )
        primary_analysis = analyze_candles(primary_candles, risk_reward=risk_reward)

        other_timeframes = [timeframe for timeframe in stack if timeframe != interval]
        other_results = await asyncio.gather(
            *(fetch_snapshot(timeframe) for timeframe in other_timeframes),
            return_exceptions=True,
        )
        snapshots_by_timeframe: dict[str, dict] = {interval: primary_snapshot}
        fetch_errors: dict[str, str] = {}
        for timeframe, response in zip(other_timeframes, other_results):
            if isinstance(response, Exception):
                fetch_errors[timeframe] = str(response)[:300]
            else:
                snapshots_by_timeframe[timeframe] = response

        timeframe_reports: list[dict] = []
        for timeframe in stack:
            timeframe_snapshot = snapshots_by_timeframe.get(timeframe)
            if timeframe_snapshot is None:
                timeframe_reports.append({
                    "timeframe": timeframe,
                    "status": "error",
                    "error": fetch_errors.get(timeframe, "No snapshot returned."),
                    "directional_bias": None,
                    "market_structure": None,
                })
                continue

            quality = assess_snapshot_quality(
                timeframe_snapshot, now_ms=now_ms, minimum_candles=60
            )
            if timeframe == interval:
                timeframe_analysis = primary_analysis
                selected_candles = primary_candles
            elif quality.get("analysis_eligible"):
                selected_candles = select_closed_candles(
                    timeframe_snapshot.get("candles") or [], timeframe, now_ms=now_ms
                )
                timeframe_analysis = analyze_candles(
                    selected_candles, risk_reward=risk_reward
                )
            else:
                selected_candles = []
                timeframe_analysis = None

            timeframe_reports.append({
                "timeframe": timeframe,
                "status": "ok" if quality.get("analysis_eligible") and timeframe_analysis else "blocked",
                "directional_bias": timeframe_analysis.get("directional_bias") if timeframe_analysis else None,
                "market_regime": timeframe_analysis.get("market_regime") if timeframe_analysis else None,
                "market_structure": (
                    timeframe_analysis.get("market_structure", {}).get("label")
                    if timeframe_analysis else None
                ),
                "rsi14": (
                    timeframe_analysis.get("indicators", {}).get("rsi14")
                    if timeframe_analysis else None
                ),
                "adx14": (
                    timeframe_analysis.get("indicators", {}).get("adx14", {}).get("adx")
                    if timeframe_analysis else None
                ),
                "closed_candles_used": len(selected_candles),
                "data_quality": quality,
            })

        setup = primary_analysis.get("setup_research") or {}
        candidate_side = setup.get("side")
        multi_timeframe = build_multi_timeframe_confirmation(
            timeframe_reports, candidate_side
        )
        liquidity = evaluate_liquidity_and_slippage(
            primary_snapshot,
            candidate_side,
            test_notional_usdt=test_notional_usdt,
            max_spread_bps=max_spread_bps,
            max_slippage_bps=max_slippage_bps,
            min_visible_depth_usdt=min_visible_depth_usdt,
            now_ms=now_ms,
        )
        funding = evaluate_funding(
            primary_snapshot,
            candidate_side,
            max_adverse_funding_bps=max_adverse_funding_bps,
        )
        verification = verify_research_candidate(
            setup=setup,
            primary_analysis=primary_analysis,
            data_quality=primary_quality,
            multi_timeframe=multi_timeframe,
            liquidity=liquidity,
            funding=funding,
        )

        return {
            "exchange": venue,
            "symbol": primary_snapshot.get("symbol", symbol.upper()),
            "interval": interval,
            "retrieved_at": primary_snapshot.get("retrieved_at"),
            "data_quality": primary_quality,
            "analysis_candles_used": len(primary_candles),
            "analysis": primary_analysis,
            "multi_timeframe_confirmation": multi_timeframe,
            "liquidity_and_slippage": liquidity,
            "funding_confirmation": funding,
            "independent_verification": verification,
            "research_configuration": {
                "timeframe_stack": list(stack),
                "test_notional_usdt": test_notional_usdt,
                "max_spread_bps": max_spread_bps,
                "max_slippage_bps": max_slippage_bps,
                "min_visible_depth_usdt": min_visible_depth_usdt,
                "max_adverse_funding_bps": max_adverse_funding_bps,
            },
            "execution": {"enabled": False, "signal_approved": False},
            "notice": (
                "Research-only output. All-timeframe agreement and independent filter "
                "pass are not a validated trading edge, profitability claim or order approval."
            ),
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Market analysis failed: {exc}") from exc
