# CTAQuantTrading API

## Run locally

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API docs: `http://127.0.0.1:8000/docs`.

The static dashboard is deployed from `web/` through GitHub Actions. Configure `CTA_CORS_ORIGINS` to the GitHub Pages origin. The browser dashboard stores only the backend base URL; provider and exchange secrets belong in backend environment variables.

## Main endpoints

- `GET /api/health`
- `GET /api/discovery?per_page=100&page=1` — CoinGecko discovery with explicit provider/cache status.
- `GET /api/instruments?per_page=250&page=1` — canonical ticker matching and normalized instrument specs for Binance, Bybit, Bitget and OKX.
- `GET /api/futures/verify?symbols=BTC,ETH,SOL` — public contract metadata checks.
- `GET /api/market/binance/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/bybit/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/bitget/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/okx/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/compare/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/analysis/binance/BTCUSDT?interval=15m&limit=200&risk_reward=3&test_notional_usdt=1000&max_spread_bps=8&max_slippage_bps=10&min_visible_depth_usdt=10000&max_adverse_funding_bps=5` — multi-timeframe research analysis plus liquidity, funding and independent-verifier filters.
- `GET /api/history/binance/BTCUSDT?interval=15m&limit=500` — only candles previously collected by this backend.

The Analysis endpoint supports primary intervals `5m`, `15m`, `1h`, `4h` and `1d`. It automatically selects lower / primary / higher stacks:

| Primary interval | Lower | Primary | Higher |
|---|---|---|---|
| 5m | 3m | 5m | 15m |
| 15m | 5m | 15m | 1h |
| 1h | 15m | 1h | 4h |
| 4h | 1h | 4h | 1d |
| 1d | 4h | 1d | 1w |

All three timeframes must return at least 60 valid completed candles and pass the freshness / integrity gate. The strict MTF confirmation requires all three directional EMA biases to match the primary candidate side. A missing or mixed timeframe does not count as confirmation.

## Analysis Lab modules

### Data quality and closed candles

Every market snapshot includes a structured `quality` object with status, analysis eligibility, freshness, OHLCV integrity, source coverage, warnings and provider errors. The Analysis endpoint excludes the currently forming candle and analyzes completed candles only. It requires at least 60 valid, gap-free completed candles, a current latest closed candle, and valid ticker / order-book data. Quality-gate failures return HTTP 409 with machine-readable reasons.

### Primary timeframe diagnostics

The deterministic analysis engine reports:

- EMA 20 / 50 / 200, EMA 20 slope and price distance from EMA 20.
- RSI 14, ATR 14 / ATR percent, MACD line / signal / histogram.
- Bollinger bands, bandwidth and percent-B.
- ADX 14, +DI / -DI, volume SMA 20 and relative volume.
- Latest-candle wick/body diagnostics and descriptive basic pattern labels.
- Confirmed swing highs/lows, swing age, close-cross BOS/CHOCH candidates, possible latest-candle liquidity sweeps, equal-level pools and support/resistance.
- FVG state: unmitigated, partially mitigated or filled, with age in candles.
- Six-factor explainable confluence matrix: EMA trend, swing structure, RSI, MACD, ADX direction and relative volume.

Confluence is a rule count, not a probability, confidence percentage, win rate or signal approval.

### Liquidity and slippage filter

The endpoint walks the currently visible side of the normalized order book for a hypothetical market order of `test_notional_usdt`. It reports average fill price, levels consumed and estimated slippage relative to mid price (including half the spread). Defaults:

- Test notional: 1,000 USDT.
- Maximum spread: 8 basis points.
- Maximum visible-book slippage: 10 basis points.
- Minimum visible depth on the candidate side: 10,000 USDT.
- Maximum order-book age: 5 seconds.

The thresholds are configurable except the book-age threshold. These are initial screening defaults, not universal suitability standards. The book-walk is a snapshot simulation only; it is not a fill guarantee and does not model fees, latency, hidden liquidity, queue position or market movement.

Book quantities must be normalized to base-asset units before notional and slippage calculations. Binance USD-M and Bybit linear / Bitget USDT-FUTURES adapters expose base-size levels. OKX SWAP contract counts are converted only when the instrument metadata provides compatible linear `ctVal`, `ctMult` and `ctValCcy` values. If conversion metadata is incomplete, the OKX book is marked unconverted and the slippage filter fails closed.

### Funding confirmation

Funding is signed from the candidate side's perspective: positive funding is adverse to longs and negative funding is adverse to shorts. Missing funding data blocks this filter. Default maximum adverse funding is 5 basis points per upcoming funding interval, configurable through `max_adverse_funding_bps`. The check is point-in-time and does not predict future funding rates or account for changes in funding interval.

### Independent research verifier

A separate deterministic module rechecks:

- Candidate side and primary timeframe directional bias.
- Entry reference against the latest analyzed close.
- Stop / target geometry and recomputed reward-to-risk ratio.
- Primary data-quality eligibility.
- Strict three-timeframe agreement.
- Liquidity / slippage pass.
- Funding pass.
- Minimum confluence rule count and no conflicting factors.

A successful result is labeled `research_filters_passed_not_a_signal`. It is not an approved trading signal, calibrated probability, strategy validation or authorization to place an order. `signal_approved` and `execution_enabled` remain false.

## Provider rate limits and caching

CoinGecko discovery uses a 5-minute in-process cache and may serve cache data up to 24 hours old during upstream failures. The response marks stale data explicitly. An optional Demo API key can be configured as backend environment variable `COINGECKO_API_KEY`; do not commit it or put it in browser code.

The Instrument Registry can return exchange specs if CoinGecko identity enrichment is unavailable. In that case, canonical identity remains unmatched; ticker text alone is never used to infer token identity.

## Multi-exchange data and interpretation limits

Bybit, Bitget and OKX adapters retrieve public linear/swap REST market data. Metrics and units can differ by venue; order-book depth covers only the requested visible levels. Cross-exchange quote-volume and open-interest units are not fully normalized for all comparisons. Order-book snapshots are not streaming data.

Official API references:
- Binance USDⓈ-M market data: https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Order-Book
- Bybit V5 order book: https://bybit-exchange.github.io/docs/v5/market/orderbook
- Bitget V3 market data: https://www.bitget.com/docs/catalog/market/market-data
- OKX API V5: https://www.okx.com/docs-v5/en/

## Persistence and deployment limits

SQLite defaults to `data/market_data.sqlite3`; override with `CTA_DB_PATH`. Local history contains only candles collected by the running backend; no automatic historical backfill exists. Render Free can sleep and its local filesystem is ephemeral, so do not rely on this instance for durable candle history, paper-trading records or always-on data ingestion.

## Safety boundaries

- No private exchange keys are needed for current read-only public endpoints.
- No live order execution exists; it must remain disabled.
- All research outputs are conditional chart and market diagnostics.
- Missing, stale, inconsistent or unnormalized critical data must fail closed.
- No profitability or win-rate claims are made without reproducible cost-aware backtests.
