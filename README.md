# CTAQuantTrading

Research-first crypto futures intelligence engine. The project is designed to discover assets broadly, verify exchange-specific perpetual contracts, reject poor-quality evidence and validate strategies before any signal distribution.

## Current capabilities

- Static dashboard foundation in `web/`.
- FastAPI backend in `backend/`.
- CoinGecko market-cap-ranked asset discovery.
- Public USDT perpetual contract metadata checks for Binance USDⓈ-M, Bybit linear, Bitget USDT-FUTURES and OKX swaps.
- Initial asset exclusion reasons for likely stablecoins, wrapped assets and leveraged/directional tokens.
- Normalized public market snapshots for Binance USDⓈ-M, Bybit linear, Bitget USDT-FUTURES and OKX USDT swaps: OHLCV candles, ticker, derivatives data where available, and order-book spread/depth metrics.
- Cross-exchange snapshot comparison, price dispersion and preliminary transparent liquidity screening heuristic.
- Local SQLite persistence for snapshots and candle history.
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
- Four REST market-data adapters, preliminary cross-exchange liquidity comparison and local SQLite candle persistence are implemented; WebSocket ingestion, synchronized snapshots and full contract-multiplier normalization are pending.
- Futures metadata checks do not establish liquidity or a valid trade setup.
- Order-book depth covers only the requested visible levels; it is not guaranteed executable liquidity.
- Open-interest notional is an estimate using mark price.
- No signal generation, entry/exit engine, backtesting or Telegram distribution is active yet.
- Never commit private API keys or credentials.

See [backend setup](backend/README.md), [architecture](docs/ARCHITECTURE.md) and [project status](docs/PROJECT_STATUS.md).
