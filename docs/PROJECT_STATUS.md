# CTAQuantTrading — Project Status

## Completed foundation
- Static dashboard and FastAPI backend.
- CoinGecko ranked asset discovery and initial classification.
- Public perpetual metadata checks for Binance USD-M, Bybit linear, Bitget USDT-FUTURES and OKX swaps.
- Binance USD-M market snapshot: ticker, OHLCV, open interest, mark/funding data and order-book spread/depth.
- Bybit, Bitget and OKX public market-data adapters with common candle normalization.
- Cross-exchange parallel snapshots, last-price dispersion and preliminary transparent liquidity screening heuristic.
- Local SQLite snapshot and candle persistence with an API to read collected candle history.
- Unit tests and GitHub Actions test workflow.

## Current milestone: Multi-exchange market data
REST snapshots are implemented for four venues. A comparison endpoint reports price dispersion and an explicitly unvalidated liquidity heuristic. Source-level errors and quality warnings are surfaced. Successful snapshots can now be stored in local SQLite and retrieved as collected candle history. This is not yet a continuous WebSocket ingestion system and cross-exchange contract-size normalization is incomplete.

## Next roadmap
1. Add canonical asset/instrument mapping and contract multiplier normalization.
2. Add synchronized timestamp checks and persistent historical snapshots.
2. Add CoinMarketCap discovery as a second provider.
3. Add WebSocket ingestion, caching, persistence and exchange clock/freshness monitoring.
4. Add robust liquidity thresholds, spread/depth/slippage screening and cross-exchange divergence checks.
5. Add multi-timeframe market regime, structure and liquidity analysis.
6. Add entry, invalidation, dynamic stop/target and risk validation.
7. Add independent signal verification and duplicate suppression.
8. Add realistic backtesting with fees, slippage and funding; then paper trading.
9. Add dashboard analytics and Telegram research alerts.

## Safety defaults
- Research and paper-trading mode only.
- Live order execution disabled.
- No exchange trading secrets in this repository or browser code.
- Missing or stale critical data must fail closed.
