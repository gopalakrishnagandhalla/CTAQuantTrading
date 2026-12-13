# CTAQuantTrading — Project Status

## Completed
- Repository foundation and static dashboard shell.
- CoinGecko ranked-asset discovery endpoint and initial asset classification.
- Public perpetual contract metadata checks for Binance USD-M, Bybit linear, Bitget USDT-FUTURES and OKX swaps.
- First normalized Binance USD-M market snapshot: candles, 24-hour ticker, current open interest, mark/funding data and visible order-book depth.
- Candle and order-book quality checks, unit tests and GitHub Actions test workflow.

## Current milestone: Market data foundation
The Binance REST adapter is the first implementation. It returns partial-source errors and quality warnings instead of treating missing data as valid. It is not a streaming or persistent market-data service.

## Next roadmap
1. Add CoinMarketCap discovery and robust canonical asset identity mapping.
2. Add normalized market-data adapters for Bybit, Bitget and OKX.
3. Add WebSocket ingestion, caching, persistence and exchange clock/freshness monitoring.
4. Build liquidity thresholds, spread/depth/slippage screening and multi-timeframe features.
5. Add market regime, structure and liquidity analysis.
6. Add entry, invalidation, dynamic stop/target and risk validation.
7. Add independent signal verification and duplicate suppression.
8. Add realistic backtesting with fees, slippage and funding; then paper trading.
9. Add dashboard analytics and Telegram research alerts.

## Safety defaults
- Research and paper-trading mode only.
- Live order execution disabled.
- No exchange trading secrets in this repository or browser code.
- Missing or stale critical data must fail closed.
- Public market data is informational and does not imply a trade recommendation.
