# CTAQuantTrading API

## Run locally

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API docs: `http://127.0.0.1:8000/docs`

## Endpoints

- `GET /api/health` — service health and research-only mode.
- `GET /api/discovery?per_page=100&page=1` — CoinGecko ranked asset discovery.
- `GET /api/futures/verify?symbols=BTC,ETH,SOL` — public perpetual contract metadata checks for Binance USDⓈ-M, Bybit linear, Bitget USDT-FUTURES and OKX swaps.
- `GET /api/market/binance/BTCUSDT?interval=15m&limit=200&depth_limit=20` — Binance USDⓈ-M ticker, candles, open interest, mark/funding data and visible order-book depth.

## Market data interpretation

- The Binance endpoint fetches independent public endpoints concurrently and reports partial failures in `quality.source_errors`.
- Candle timestamps are normalized to UTC and validated for increasing order and OHLC consistency.
- Spread is calculated in basis points from best bid/ask; visible depth is quote notional across the returned levels.
- Open-interest notional is an estimate (contracts multiplied by mark price), not an exchange-reported USD valuation.
- Funding rate is the latest reported rate; next funding timestamp is returned separately.
- The requested order-book levels are not total market liquidity and do not guarantee executable size.
- The API does not yet stream WebSocket updates, persist history, estimate market impact from a full book, or create trade signals.

## Important limitations

- CoinGecko discovery is implemented; CoinMarketCap is not yet connected.
- Binance is the first normalized market-data adapter. Other exchange market-data adapters are future work.
- Futures contract metadata verification does not establish liquidity or trade quality.
- Provider availability and rate limits can change. Missing sources are reported, not fabricated.
- No private API keys are required for these public endpoints. Never put exchange credentials in this repository.
- Live order execution is not implemented and must remain disabled.
