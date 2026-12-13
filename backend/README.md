# CTAQuantTrading API (Milestone 2)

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

## Important limitations

- CoinGecko discovery is currently implemented; CoinMarketCap is configured as a future provider, not yet connected.
- Discovery results do not prove that a futures contract exists.
- Futures metadata verification is not liquidity analysis and does not create signals.
- Provider/API availability and rate limits can change. Requests fail visibly; unavailable exchanges return zero metadata rather than fabricated availability.
- No API keys are required for these public endpoints. Never put private exchange keys in this repository.
- Live order execution is not implemented and must remain disabled.
