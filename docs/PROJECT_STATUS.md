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
- Analysis Lab v4 diagnostics: EMA 20/50/200, EMA slope, RSI 14, ATR 14, MACD, Bollinger bands, ADX/+DI/-DI, relative volume, candle wick/body patterns, confirmed swing age, one-bar close-cross BOS/CHOCH observations, latest-candle liquidity sweeps, equal-level pools, support/resistance and FVG mitigation lifecycle.
- Explainable six-factor confluence matrix (trend, swing structure, RSI, MACD, ADX direction and relative volume) plus conditional setup risk-distance, percent-of-entry and ATR-multiple references. The confluence is a rule count, not a probability or trade approval.
- Multi-timeframe analysis automatically fetches lower / primary / higher timeframe stacks and requires all three valid completed-candle directional biases to agree before MTF confirmation passes.
- Liquidity and slippage filter performs a hypothetical visible-orderbook walk for a configurable USDT test notional, with configurable spread, slippage and side-depth thresholds. Order-book quantity units are normalized before notional math; OKX conversion fails closed if contract value metadata is incomplete.
- Funding confirmation checks candidate-side adverse funding cost against a configurable basis-point limit and blocks when the funding rate is unavailable.
- Independent deterministic research verifier v2 recomputes EMA direction, entry/stop/target geometry and R:R, primary data quality, three timeframe alignment, normalized book depth/spread/age/slippage, funding cost and confluence. Passing status is research-only and never approves a signal or enables execution.
- Cross-exchange snapshots, price dispersion and a preliminary liquidity screening heuristic.
- Local SQLite snapshot and candle persistence in development. History contains only candles collected by the running backend.
- Unit tests and GitHub Actions checks for Python tests, application compilation and dashboard JavaScript syntax. Latest verified backend suite after Analysis Lab v4 integrations: 76 tests passed.

## Known limitations — not a finished live trading platform

- Render Free can sleep and has ephemeral local storage. SQLite contents can be lost on restart, redeploy or spin-down; no durable trading journal or paper-trading ledger should use this service.
- CoinMarketCap is not yet integrated as a second discovery provider.
- CoinGecko cache is in-process and is lost on service restart; it is not a shared or durable cache.
- Canonical ticker matching is provisional and restricted to the selected CoinGecko ranked page. Duplicate tickers intentionally remain ambiguous; no fuzzy-name mapping is applied.
- Contract specifications are normalized to fields returned by public metadata. Cross-exchange economic equivalence and all contract-size conversion edge cases are not fully proven.
- The quality engine assesses each requested REST snapshot. It is not continuous monitoring, does not provide synchronized exchange clocks, and does not perform WebSocket reconnect handling or historical backfill.
- Cross-exchange quote-volume and open-interest units are not yet fully normalized for comparative scoring.
- Multi-timeframe confirmation is a strict REST snapshot rule, not streaming synchronization. A delayed snapshot can change between calls; no exchange clock-offset monitoring or WebSocket order-book state is implemented. Confluence is not calibrated and is not a probability, win rate or trade signal.
- The liquidity/slippage estimate walks only the visible book at a single point in time. It excludes fees, latency, queue position, hidden liquidity, order-book replenishment and market movement; it is not a fill guarantee. Screening thresholds are configurable research defaults, not universal suitability values.
- Funding confirmation uses the latest reported rate and the next event where available; future funding rates and interval changes are not forecast.
- Independent verification rechecks deterministic conditions on the same retrieved inputs. It is not an external third-party validation, profitability test or approval workflow.
- Liquidity-pool, BOS/CHOCH and FVG labels are rule-based observations, not predictive facts.
- No execution-cost-aware backtest, walk-forward validation, durable paper-trading ledger, cooldown / duplicate suppression or Telegram publishing yet.
- No live order execution. This must remain disabled until research, validation and paper-trading stages are complete and separately authorized.

## Next build sequence

1. Add CoinMarketCap as an optional secondary discovery provider with environment-based credentials, attribution, pagination, provider-health handling and conservative canonical deduplication.
2. Build synchronized WebSocket ingestion for the four exchanges, reconnect handling, exchange clock-offset checks and continuous freshness monitoring.
3. Add historical candle backfill, gap repair policy and durable storage on infrastructure with explicit cost limits.
4. Complete cross-venue contract unit validation and normalized quantity / notional conversion; fail closed where specifications are incomplete.
5. Extend liquidity gates with historical depth sampling, spread persistence, fee schedules and market-impact validation.
6. Add WebSocket-synchronized multi-timeframe streams and exchange clock-offset monitoring.
7. Validate funding interval / rate histories and contract-aware position sizing.
8. Add a separate signal audit trail, cooldowns and duplicate suppression around the research verifier.
9. Add realistic backtesting with fees, spread, slippage, funding, out-of-sample and walk-forward evaluation.
10. Add paper trading, performance analytics and Telegram research alerts.
11. Complete integration, operational monitoring, security review and end-to-end testing.

## Safety defaults

- Research and paper-trading mode only.
- Live order execution disabled.
- Never put exchange private keys or API secrets in browser code or public repository files.
- Missing, stale, inconsistent or unnormalized critical data must fail closed.
- No profitability, win-rate or signal-quality claims without reproducible test evidence.
