# Validation checklist

Automated tests are required for:
- Asset identity normalization and duplicate resolution.
- Excluded asset classification (stable, wrapped, leveraged, UP/DOWN).
- Exchange-specific perpetual mapping and inactive-contract rejection.
- UTC timestamp parsing, stale-data rejection and out-of-order candles.
- OHLCV schema validation and invalid price/volume handling.
- Rate-limit handling, bounded retries and cache expiry.
- Fee, spread, slippage and funding calculations.
- Stop/target ordering, invalidation and reward/risk arithmetic.
- Position sizing, exposure caps and daily loss guard.
- Signal deduplication and fail-closed verification.
- Backtest look-ahead-bias prevention and paper-fill assumptions.

Do not make performance claims until reproducible out-of-sample results are available.
