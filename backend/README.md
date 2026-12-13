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

The static dashboard is deployed from the `web/` folder through GitHub Actions. Configure `CTA_CORS_ORIGINS` on your backend to the GitHub Pages origin (for example `https://gopalakrishnagandhalla.github.io`) or use `*` only for this public read-only API. The browser dashboard stores its API base URL in local browser storage; it does not contain provider or exchange secrets.

## Endpoints

- `GET /api/health`
- `GET /api/discovery?per_page=100&page=1` — CoinGecko discovery.
- `GET /api/instruments?per_page=250&page=1` — canonical ticker matching and normalized active USDT linear perpetual instrument specifications across Binance, Bybit, Bitget and OKX.
- `GET /api/futures/verify?symbols=BTC,ETH,SOL` — contract metadata checks.
- `GET /api/market/binance/BTCUSDT?interval=15m&limit=200&depth_limit=20` — Binance USD-M market snapshot.
- `GET /api/market/bybit/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/bitget/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/okx/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/compare/BTCUSDT?interval=15m&limit=200&depth_limit=20` — parallel snapshots, venue price dispersion and preliminary liquidity heuristic.
- `GET /api/history/binance/BTCUSDT?interval=15m&limit=500` — read candles collected by this backend.
- `GET /api/analysis/binance/BTCUSDT?interval=15m&limit=200&risk_reward=3` — quality-gated single-timeframe analysis; HTTP 409 means the completed-candle / freshness / integrity gate blocked analysis.

SQLite storage is initialized at startup. Default file: `data/market_data.sqlite3`; override with `CTA_DB_PATH`. Configure a persistent volume when deploying to hosting with ephemeral local filesystems.

## Provider rate limits and cache behavior

CoinGecko public API requests may be rate-limited. The backend keeps a 5-minute in-process cache per requested market page and permits stale cached data for up to 24 hours when an upstream request fails. Responses include an explicit provider cache status; stale data must not be interpreted as live market data.

The Instrument Registry can still return exchange instrument metadata when CoinGecko identity enrichment is unavailable. In that case, instrument rows have unmatched canonical identities and the response includes `identity_provider_status` and warnings. Never infer canonical token identity from ticker text alone. Coin Discovery requires a usable CoinGecko response or cache.

An optional CoinGecko Demo API key can be configured on the backend with environment variable `COINGECKO_API_KEY`. On Render, add it under the service's **Environment** settings. Do not commit API keys or expose them in the browser dashboard.

The instrument endpoint also returns `exchange_provider_status` for Binance, Bybit, Bitget and OKX. Each venue is marked `ok`, `empty` or `error`, with a source instrument count and a short error description when the upstream request fails. This separates a genuine empty response from an exchange API outage or rate limit.

CoinGecko public API requests may be rate-limited. The backend keeps a 5-minute in-process cache per requested market page and permits stale cached data for up to 24 hours when an upstream request fails. Responses include an explicit provider cache status; stale data must not be interpreted as live market data.

The Instrument Registry can still return exchange instrument metadata when CoinGecko identity enrichment is unavailable. In that case, the instrument rows have unmatched canonical identities and the response includes `identity_provider_status` and warnings. Never infer canonical token identity from ticker text alone. Coin Discovery requires a usable CoinGecko response or cache.

An optional CoinGecko Demo API key can be configured on the backend with environment variable `COINGECKO_API_KEY`. On Render, add it under the service's **Environment** settings. Do not commit API keys or expose them in the browser dashboard.

## Market data quality and freshness gate

Every single-exchange REST snapshot now returns a structured `quality` assessment:

- `status`: `ok`, `warning` or `blocked`.
- `analysis_eligible`: true only when at least 60 valid candles are present, the latest completed candle is current, the OHLCV series has no detected gaps or invalid rows, and the required ticker / order-book fields are valid.
- `freshness`: latest completed candle open time, age, lag in intervals and freshness state.
- `integrity`: received / valid candle counts, invalid rows, timestamp ordering, irregular cadence and detected missing intervals.
- `blocking_reasons`, `warnings`, `source_errors` and `source_coverage`: explicit explanation of the checks.

Ordinary market snapshots require at least 20 candles. The Analysis endpoint applies the stricter 60-candle requirement and returns HTTP 409 with machine-readable quality details when the gate fails. A one-interval delayed closed candle, any detected candle gap, invalid OHLCV row, stale closed candle, or missing core ticker / order-book / candle source prevents analysis. Optional open-interest or funding failures are surfaced as warnings; downstream rules that need these fields must separately require them.

The assessment is performed on each requested REST snapshot. It is not a continuous feed, does not prove exchange clock synchronization, and does not replace WebSocket freshness monitoring or historical backfill.

The Analysis endpoint counts and analyzes fully closed candles only; a currently forming candle is excluded from its indicators and structure calculations. It requires at least 60 completed candles. The Analysis Lab v3 returns:

- EMA 20 / 50 / 200, EMA 20 slope and price distance from EMA 20.
- RSI 14, ATR 14 and ATR as a percentage of close.
- MACD line, signal and histogram; Bollinger bands, bandwidth and %B.
- ADX 14 with +DI / -DI, volume SMA 20 and relative volume versus the preceding 20 candles.
- Descriptive latest-candle wick/body metrics and basic pattern labels.
- Confirmed swing age, one-bar close-cross BOS / CHOCH candidates, possible latest-candle liquidity sweeps, equal-level pools and support / resistance references.
- Fair-value-gap lifecycle states: unmitigated, partially mitigated or filled, with age in candles.
- A six-factor explainable confluence matrix (EMA trend, swing structure, RSI, MACD, ADX direction and relative volume), plus risk-distance, percent-of-entry and ATR-multiple references.

The confluence count is a rule count, not a probability, confidence percentage, historical win rate or approval. Setup references remain conditional research candidates; this engine does not authorize orders. Multi-timeframe confirmation, cost-aware validation, contract-aware sizing, independent signal verification and backtesting are not implemented.


The cross-exchange comparison excludes snapshots with `quality.status = "blocked"` from price-dispersion aggregation and returns no liquidity-screen score for those venues. A delayed or incomplete source must remain visible as a quality warning rather than being silently treated as reliable comparison input.

## Multi-exchange data

The Bybit, Bitget and OKX adapters fetch public linear/swap market data and normalize candle records to a common UTC OHLCV structure. The response includes ticker, candles, order-book spread/depth, and derivatives fields where available. Individual source failures are returned under `quality.source_errors`; missing data is not fabricated. The Bybit linear instrument metadata loader follows `nextPageCursor` until all available pages are read.

Official API references:
- Bybit V5 market endpoints: https://bybit-exchange.github.io/docs/api-explorer/v5/market/market
- Bitget market data: https://www.bitget.com/docs/catalog/market/market-data
- Bitget derivatives/funding: https://www.bitget.com/docs/catalog/market/derivatives
- OKX API V5: https://www.okx.com/docs-v5/en/

## Instrument identity and sizing normalization

`/api/instruments` matches an exchange base-asset ticker against the selected CoinGecko markets page. It assigns `coingecko:<id>` only when one unique exact symbol match exists; duplicate tickers are marked `ambiguous` and unmatched tickers remain unlinked. No fuzzy name matching or guessed aliases are used. The returned venue specifications keep price tick, quantity step, minimum order size, minimum notional, order quantity unit, contract face value and contract multiplier in separate fields. OKX `ctVal` / `ctValCcy` are preserved as contract face value fields; `lotSz` remains the quantity step. Bitget `sizeMultiplier` remains the quantity step, not a contract multiplier. Missing contract multipliers stay null. Basic order-sizing completeness is a metadata completeness flag, not proof that a strategy or order is safe to execute.

## Interpretation limits

- Exchange data fields and units are not fully interchangeable. Open interest may be in contracts or base units; the API does not yet normalize contract multipliers across venues.
- OKX swap symbol conversion assumes a simple BASE-USDT-SWAP mapping and should be validated against instrument metadata before broad automation.
- Order-book depth covers only requested visible levels; it is not guaranteed executable liquidity.
- Spread/depth are snapshots, not persistent or streaming observations.
- The compare endpoint returns venue-level last prices, snapshot price dispersion and a transparent 0–100 liquidity screening heuristic based on spread, visible depth and 24-hour quote turnover. It is not validated, does not predict returns and is not a signal. The OKX turnover estimate multiplies base-currency turnover by last price. Cross-venue volume and open-interest fields still require contract-multiplier normalization before precise comparison. Successful single-exchange snapshots are stored in a local SQLite database (default: `data/market_data.sqlite3`; override with `CTA_DB_PATH`). Candle rows are upserted by exchange, symbol, interval and timestamp. The history endpoint returns only locally collected candles; it does not backfill history. Local disk persistence is not durable on ephemeral hosting unless a persistent volume is configured. These endpoints do not generate signals or place orders.
- No private keys are required. Never commit exchange credentials.
