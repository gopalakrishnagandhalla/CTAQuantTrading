# CTAQuantTrading — Project Status

## Product status
The repository currently contains a static, multi-view research dashboard and a FastAPI research backend. The dashboard is published with GitHub Pages. GitHub Pages serves static assets only; the FastAPI service must be deployed separately and its HTTPS base URL configured in the dashboard Settings page before API-backed market data appears.

## Implemented foundation
- Responsive dashboard shell with Overview, Coin Discovery, Market Data, Analysis Lab, Exchange Comparison, System Status and Settings views.
- CoinGecko ranked asset discovery and initial asset classification.
- Public perpetual metadata checks for Binance USD-M, Bybit Linear, Bitget USDT-FUTURES and OKX swaps.
- REST market snapshots for Binance, Bybit, Bitget and OKX.
- Cross-exchange snapshots, price dispersion and preliminary liquidity screening heuristic.
- Local SQLite snapshot and candle persistence; history contains only candles collected by the running backend.
- Analysis Lab endpoint with deterministic EMA, Wilder-style RSI/ATR, trend regime, confirmed swing structure, BOS/CHOCH candidates, possible liquidity sweeps, equal-high/equal-low pools, support/resistance references and three-candle fair-value-gap candidates.
- Conditional entry/invalidation/target references are explicitly labelled research candidates, never approved signals.
- Unit tests and GitHub Actions checks for Python tests, compilation and dashboard JavaScript syntax.

## Known limitations — do not describe as a finished live trading platform
- FastAPI backend is not publicly hosted by this repository; API URL must be configured by the operator.
- GitHub Pages cannot run the Python backend or store server-side secrets.
- No continuous WebSocket market-data ingestion or automatic historical backfill.
- Cross-exchange contract multipliers, quantity units, quote-volume and open-interest units are not yet fully normalized.
- Analysis is single-timeframe; no independent multi-timeframe confirmation.
- Liquidity-pool, BOS/CHOCH and FVG labels are rule-based observations, not predictive facts.
- No execution-cost-aware backtest, walk-forward validation, paper-trading ledger, signal approval pipeline or Telegram publishing yet.
- No live order execution. This must remain disabled until the full research, validation and paper-trading stages are completed and separately authorized.

## Next build sequence
1. Canonical asset and instrument identity mapping; normalize contract multipliers, lot sizes, tick sizes and quote/base units.
2. Add CoinMarketCap as a secondary discovery provider with provider attribution and deduplication.
3. Build synchronized WebSocket ingestion, reconnect handling, exchange clock checks, freshness monitoring and persistent candle backfill.
4. Build normalized liquidity gates: spread, depth, slippage estimates, volume quality, funding and cross-venue divergence.
5. Add multi-timeframe regime and structure confluence with explicit missing-data handling.
6. Build a separate entry confirmation and risk engine; dynamic invalidation and targets must be testable and cost-aware.
7. Add independent signal verification, cooldowns, duplicate suppression and audit trail.
8. Add realistic backtesting with fees, spread, slippage, funding, out-of-sample and walk-forward evaluation.
9. Add paper trading, performance analytics and Telegram research alerts.
10. Complete integration, operational monitoring, security review and end-to-end testing.

## Safety defaults
- Research and paper-trading mode only.
- Live order execution disabled.
- Never put exchange private keys or API secrets in browser code or public repository files.
- Missing, stale, inconsistent or unnormalized critical data must fail closed.
- No profitability, win-rate or signal-quality claims without reproducible test evidence.
