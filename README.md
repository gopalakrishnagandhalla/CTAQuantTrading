# CTAQuantTrading

Research-first crypto futures intelligence engine. The project is designed to discover assets broadly, verify exchange-specific perpetual contracts, reject poor-quality evidence and validate strategies before any signal distribution.

## Current capabilities

- Responsive multi-view web dashboard in `web/` with overview, coin discovery, market data, cross-exchange comparison, system status and API settings.
- GitHub Pages deployment workflow for the static dashboard.
- FastAPI backend in `backend/`.
- CoinGecko market-cap-ranked asset discovery with in-process caching, stale-on-provider-error fallback and explicit provider status.
- Public USDT perpetual contract metadata checks for Binance USDⓈ-M, Bybit linear, Bitget USDT-FUTURES and OKX swaps.
- Initial asset exclusion reasons for likely stablecoins, wrapped assets and leveraged/directional tokens.
- Normalized public market snapshots for Binance USDⓈ-M, Bybit linear, Bitget USDT-FUTURES and OKX USDT swaps: OHLCV candles, ticker, derivatives data where available, and order-book spread/depth metrics.
- Structured REST-snapshot quality and freshness gates: completed-candle age, candle gaps, OHLCV integrity, critical source failures and optional source warnings. Analysis is blocked unless the stricter 60-candle freshness/integrity gate passes.
- Cross-exchange snapshot comparison, price dispersion and preliminary transparent liquidity screening heuristic.
- Local SQLite persistence for snapshots and candle history in development; free-host deployments use explicitly temporary storage.
- Canonical asset and instrument registry with conservative ticker matching and normalized exchange-specific order-spec fields.
- Analysis Lab v4: EMA 20/50/200, RSI, ATR, MACD, Bollinger bands, ADX, relative volume, candle diagnostics, confirmed market structure, BOS/CHOCH observations, liquidity sweeps, FVG mitigation lifecycle and explainable six-factor confluence.
- Three-timeframe confirmation, visible-orderbook slippage simulation, funding-rate filters and a separate deterministic research-candidate verifier. All filters remain research-only; no signal is approved and no order is executed.
- Render Blueprint for a free-tier FastAPI demo backend deployment; free-host storage is temporary and not production-safe.
- Unit tests and GitHub Actions CI workflow.

## Run locally

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## Website

The static dashboard is published from `web/` using GitHub Actions. Expected URL: `https://gopalakrishnagandhalla.github.io/CTAQuantTrading/`. After the Pages workflow deploys, open the website → Settings → enter the separately hosted FastAPI backend URL → Test connection. The dashboard is not connected to a hosted backend until one is deployed and configured. Use the Render Blueprint for an optional free demo deployment; it is not production-safe and its SQLite data is temporary.

See [dashboard deployment instructions](docs/DASHBOARD_DEPLOYMENT.md) and [Render backend deployment instructions](docs/BACKEND_DEPLOYMENT_RENDER.md).

## API endpoints

- `GET /api/health`
- `GET /api/discovery?per_page=100&page=1`
- `GET /api/futures/verify?symbols=BTC,ETH,SOL`
- `GET /api/market/binance/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/bybit/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/bitget/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/okx/BTCUSDT?interval=15m&limit=200&depth_limit=20`
- `GET /api/market/compare/BTCUSDT?interval=15m&limit=200&depth_limit=20`

## Accuracy and safety boundaries

- Research-only: live order execution is not implemented.
- CoinGecko discovery is implemented; CoinMarketCap is planned but not connected.
- Instrument Mapping exposes conservative identity mapping and venue-specific sizing metadata; ambiguous ticker matches are not auto-resolved.
- Four REST market-data adapters, preliminary cross-exchange liquidity comparison and local SQLite candle persistence are implemented; WebSocket ingestion, synchronized snapshots and full contract-multiplier normalization are pending.
- Futures metadata checks do not establish liquidity or a valid trade setup.
- Order-book depth covers only the requested visible levels; it is not guaranteed executable liquidity.
- Open-interest notional is an estimate using mark price.
- No signal generation, entry/exit engine, backtesting or Telegram distribution is active yet.
- Never commit private API keys or credentials.

See [backend setup](backend/README.md), [architecture](docs/ARCHITECTURE.md) and [project status](docs/PROJECT_STATUS.md).
