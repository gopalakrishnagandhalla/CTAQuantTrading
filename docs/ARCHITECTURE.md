# CTAQuantTrading Architecture

## Core design rule
A listed crypto asset is not automatically a tradable futures instrument. Asset discovery and exchange-specific contract verification are separate stages.

## Data pipeline
1. **Discovery:** query broad asset metadata from CoinGecko and CoinMarketCap; normalize IDs and symbols; preserve provider timestamps; cache and deduplicate.
2. **Classification:** flag stablecoins, wrapped assets, leveraged products, UP/DOWN tokens and other excluded categories. Retain exclusion reasons for audit.
3. **Futures eligibility:** query each exchange's public contract metadata. Verify symbol mapping, contract type, margin/quote asset, trading status and active perpetual status.
4. **Market data:** obtain OHLCV and, where available, trades, order-book depth, spread, open interest, funding and liquidations. Store exchange, instrument, timeframe and timestamps.
5. **Quality gate:** reject stale, missing, malformed or inconsistent observations. Respect rate limits, use bounded retries and cache.
6. **Analysis:** evaluate market regime, volatility, multi-timeframe structure and liquidity. Every inferred event retains timeframe, evidence and uncertainty.
7. **Risk and verification:** validate entry rationale, invalidation, stop distance, targets, fees, slippage, funding, reward/risk, correlated exposure and duplicate rules.
8. **Validation:** use chronological splits, walk-forward evaluation and realistic costs. Then paper trade and record simulated fills.
9. **Distribution:** publish only independently approved research alerts with exchange, contract, timestamp, timeframe, entry zone, invalidation, targets and rationale.

## Service boundaries
- discovery: provider adapters and normalized canonical asset records
- instruments: canonical asset identity matching, exchange-native instrument identifiers and venue-specific contract specifications
- exchanges: contract metadata and market-data adapters
- quality: freshness, completeness and consistency checks
- analysis: indicators, regime, structure and liquidity features
- risk: position sizing, exposure and invalidation validation
- verification: independent final approval/rejection
- backtest: event-driven historical simulation
- paper: simulated fill and position lifecycle
- api: dashboard endpoints and health checks

## Reliability requirements
- Use UTC internally and preserve source provenance.
- Make ingestion idempotent and assign stable signal IDs.
- Respect rate limits; use bounded retries and circuit breakers.
- Keep credentials out of frontend code, repository and logs.
- Fail closed: missing critical evidence means no signal.

## Instrument normalization contract
- Canonical asset IDs use a provider-qualified identity such as `coingecko:bitcoin`; symbols are aliases, not primary identity keys.
- Exact symbol matches are linked only when unique within the fetched asset universe. Multiple same-symbol assets stay `ambiguous`; no fuzzy matching or silent first-match selection is allowed.
- Keep `price_tick_size`, `quantity_step`, `min_order_quantity`, `min_order_notional_usdt`, `order_quantity_unit`, `contract_value` and `contract_multiplier` as separate fields.
- Never interpret a quantity increment as a contract multiplier. For OKX, preserve `ctVal`, `ctValCcy`, `ctMult`, and contract-count lot sizes separately.
- A basic-sizing completeness flag only says the required public specification fields were present; it is not a safety approval and is not permission to submit orders.

## Current milestone
The repository now has a responsive dashboard, REST data adapters for four venues, a deterministic chart-analysis endpoint, and a canonical asset / instrument registry endpoint. The dashboard is published on GitHub Pages, but the FastAPI backend still requires separate hosting and configuration. Continuous WebSocket ingestion, normalized cross-venue contract-value conversion, multi-timeframe confirmation, backtesting, paper trading, independent signal approval and Telegram distribution remain future modules. Live execution remains disabled.
