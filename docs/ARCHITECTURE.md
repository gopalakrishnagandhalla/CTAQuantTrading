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
- discovery: provider adapters and normalized asset records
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

## Current milestone
The repository currently contains the project foundation, static dashboard shell, initial screening defaults and architecture notes. Live adapters, indicators, signal generation and trading execution are not implemented yet.
