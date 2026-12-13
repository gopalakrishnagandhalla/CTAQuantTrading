# CTAQuantTrading — Project Status

## Product status
The repository contains a responsive multi-view static dashboard and a FastAPI research backend. The dashboard is published with GitHub Pages. GitHub Pages serves static assets only; the FastAPI service must be deployed separately and its HTTPS base URL configured in dashboard Settings before API-backed market data appears.

## Implemented foundation
- Dashboard views: Overview, Coin Discovery, Instrument Mapping, Market Data, Analysis Lab, Exchange Comparison, System Status and Settings.
- CoinGecko ranked asset discovery and initial asset classification.
- Public perpetual metadata checks for Binance USD-M, Bybit Linear, Bitget USDT-FUTURES and OKX swaps.
- REST market snapshots for Binance, Bybit, Bitget and OKX.
- Cross-exchange snapshots, price dispersion and a preliminary liquidity screening heuristic.
- Local SQLite snapshot and candle persistence; history contains only candles collected by the running backend.
- Deterministic Analysis Lab diagnostics: EMA 20/50, RSI 14, ATR 14, market regime, directional bias, confirmed swing structure, BOS/CHOCH candidates, possible liquidity sweeps, equal-high/equal-low pools, support/resistance and three-candle FVG candidates.
- Canonical asset / instrument registry endpoint. Unique exact CoinGecko symbol matches receive a `coingecko:<id>`; duplicate tickers remain ambiguous and unmatched tickers remain unlinked.
- Exchange-specific price tick, quantity step, minimum/maximum quantity, minimum notional, quantity unit, contract face value and explicit contract multiplier are represented separately. Missing multipliers are not inferred.
- Bybit linear instrument metadata pagination via its next-page cursor.
- Unit tests and GitHub Actions checks for Python tests, compilation and dashboard JavaScript syntax.

## Known limitations — not a finished live trading platform
- FastAPI backend is not publicly hosted by this repository; API URL must be configured by the operator.
- CoinMarketCap is not yet integrated as a second discovery provider.
- Canonical ticker matching is provisional and restricted to the selected CoinGecko ranked page. Duplicate tickers intentionally remain ambiguous; no fuzzy-name mapping is applied.
- Contract specifications are normalized to the fields returned by public metadata. Cross-exchange economic equivalence and all contract-size conversion edge cases are not fully proven.
- No continuous WebSocket market-data ingestion or automatic historical backfill.
- Cross-exchange quote-volume and open-interest units are not yet fully normalized for comparative scoring.
- Analysis is single-timeframe; no independent multi-timeframe confirmation.
- Liquidity-pool, BOS/CHOCH and FVG labels are rule-based observations, not predictive facts.
- No execution-cost-aware backtest, walk-forward validation, paper-trading ledger, independent signal approval pipeline or Telegram publishing yet.
- No live order execution. This must remain disabled until research, validation and paper-trading stages are complete and separately authorized.

## Next build sequence
1. Deploy the FastAPI backend and configure persistent storage and HTTPS CORS so the dashboard can fetch real public market and instrument data.
2. Add CoinMarketCap as a secondary discovery provider with environment-based credentials, provider attribution, pagination and canonical deduplication.
3. Build synchronized WebSocket ingestion, reconnect handling, exchange clock checks, freshness monitoring and historical candle backfill.
4. Complete cross-venue contract unit validation and normalized quantity / notional conversion; fail closed where specifications are incomplete.
5. Build liquidity gates: spread, visible depth, slippage estimates, volume quality, funding and cross-venue divergence.
6. Add multi-timeframe regime and structure confluence with explicit missing-data handling.
7. Build an independent entry confirmation and risk engine with testable invalidation and targets.
8. Add independent signal verification, cooldowns, duplicate suppression and audit trail.
9. Add realistic backtesting with fees, spread, slippage, funding, out-of-sample and walk-forward evaluation.
10. Add paper trading, performance analytics and Telegram research alerts.
11. Complete integration, operational monitoring, security review and end-to-end testing.

## Safety defaults
- Research and paper-trading mode only.
- Live order execution disabled.
- Never put exchange private keys or API secrets in browser code or public repository files.
- Missing, stale, inconsistent or unnormalized critical data must fail closed.
- No profitability, win-rate or signal-quality claims without reproducible test evidence.
