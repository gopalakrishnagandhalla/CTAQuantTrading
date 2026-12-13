# CTAQuantTrading — Project Status

## Product status

The repository contains a responsive multi-view dashboard and a FastAPI research backend. The dashboard is published through GitHub Pages. A separate Render Free web service was created for the backend, and its health endpoint was verified by the operator. The latest code revision still needs to be checked in Render after each subsequent push before it is treated as deployed.

The Render service is a demo environment: it can sleep when inactive and its local SQLite file is ephemeral. It is not suitable for continuous ingestion or durable trading records.

## Implemented foundation

- Dashboard views: Overview, Coin Discovery, Instrument Mapping, Market Data, Analysis Lab, Exchange Comparison, System Status and Settings.
- GitHub Pages dashboard deployment workflow and Render Blueprint for the FastAPI backend.
- CoinGecko ranked asset discovery with a 5-minute in-process cache and up to 24-hour stale fallback during upstream provider errors. Cache state is identified in API responses.
- Optional CoinGecko Demo API key support through backend environment variable `COINGECKO_API_KEY`.
- Public perpetual metadata retrieval for Binance USD-M, Bybit Linear, Bitget USDT-FUTURES and OKX swaps, with per-exchange `ok` / `empty` / `error` provider status.
- Canonical asset / instrument registry. Unique exact CoinGecko symbol matches receive a `coingecko:<id>`; duplicate tickers remain ambiguous and unmatched tickers remain unlinked.
- Exchange-specific price tick, quantity step, minimum / maximum quantity, minimum notional, quantity unit, contract face value and explicit contract multiplier are represented separately. Missing multipliers are not inferred.
- Public REST market snapshots for Binance, Bybit, Bitget and OKX, including ticker, candles, order-book metrics and derivatives data where available.
- Deterministic market-data quality and freshness assessment on REST snapshots: completed-candle lag, stale data, missing intervals, irregular timestamps, invalid OHLCV rows, missing core sources, optional provider errors and source coverage.
- Analysis endpoint counts and analyzes completed candles only; the forming candle is excluded. It fails closed with HTTP 409 unless at least 60 valid closed candles and the freshness / integrity gate pass.
- Analysis Lab v3 diagnostics: EMA 20/50/200, EMA slope, RSI 14, ATR 14, MACD, Bollinger bands, ADX/+DI/-DI, relative volume, candle wick/body patterns, confirmed swing age, one-bar close-cross BOS/CHOCH observations, latest-candle liquidity sweeps, equal-level pools, support/resistance and FVG mitigation lifecycle.
- Explainable six-factor confluence matrix (trend, swing structure, RSI, MACD, ADX direction and relative volume) plus conditional setup risk-distance, percent-of-entry and ATR-multiple references. The confluence is a rule count, not a probability or trade approval.
- Cross-exchange snapshots, price dispersion and a preliminary liquidity screening heuristic.
- Local SQLite snapshot and candle persistence in development. History contains only candles collected by the running backend.
- Unit tests and GitHub Actions checks for Python tests, application compilation and dashboard JavaScript syntax. Latest recorded suite after Analysis Lab v3 and closed-candle gating: 58 tests passed.

## Known limitations — not a finished live trading platform

- Render Free can sleep and has ephemeral local storage. SQLite contents can be lost on restart, redeploy or spin-down; no durable trading journal or paper-trading ledger should use this service.
- CoinMarketCap is not yet integrated as a second discovery provider.
- CoinGecko cache is in-process and is lost on service restart; it is not a shared or durable cache.
- Canonical ticker matching is provisional and restricted to the selected CoinGecko ranked page. Duplicate tickers intentionally remain ambiguous; no fuzzy-name mapping is applied.
- Contract specifications are normalized to fields returned by public metadata. Cross-exchange economic equivalence and all contract-size conversion edge cases are not fully proven.
- The quality engine assesses each requested REST snapshot. It is not continuous monitoring, does not provide synchronized exchange clocks, and does not perform WebSocket reconnect handling or historical backfill.
- Cross-exchange quote-volume and open-interest units are not yet fully normalized for comparative scoring.
- Analysis is single-timeframe; independent multi-timeframe confirmation is still pending. Confluence is not calibrated and is not a probability, win rate or trade signal.
- Liquidity-pool, BOS/CHOCH and FVG labels are rule-based observations, not predictive facts.
- No execution-cost-aware backtest, walk-forward validation, paper-trading ledger, independent signal approval pipeline or Telegram publishing yet.
- No live order execution. This must remain disabled until research, validation and paper-trading stages are complete and separately authorized.

## Next build sequence

1. Add CoinMarketCap as an optional secondary discovery provider with environment-based credentials, attribution, pagination, provider-health handling and conservative canonical deduplication.
2. Build synchronized WebSocket ingestion for the four exchanges, reconnect handling, exchange clock-offset checks and continuous freshness monitoring.
3. Add historical candle backfill, gap repair policy and durable storage on infrastructure with explicit cost limits.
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
