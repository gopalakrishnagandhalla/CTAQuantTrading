# CTAQuantTrading

Research-first crypto futures intelligence engine. The project is designed to discover assets broadly, verify exchange-specific perpetual contracts, reject poor-quality evidence and validate strategies before any signal distribution.

## Current capabilities

- Static dashboard foundation in `web/`.
- FastAPI backend in `backend/`.
- CoinGecko market-cap-ranked asset discovery endpoint.
- Public USDT perpetual contract metadata checks for Binance USDⓈ-M, Bybit linear, Bitget USDT-FUTURES and OKX swaps.
- Explicit exclusion reasons for likely stablecoins, wrapped assets and leveraged/directional tokens.
- Unit tests and GitHub Actions test workflow.

## Run the API locally

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open `http://127.0.0.1:8000/docs`.

## API endpoints

- `GET /api/health`
- `GET /api/discovery?per_page=100&page=1`
- `GET /api/futures/verify?symbols=BTC,ETH,SOL`

## Safety and accuracy boundaries

- Research-only: live order execution is not implemented.
- CoinGecko discovery is implemented; CoinMarketCap is a planned second discovery provider, not yet connected.
- Futures checks use public exchange instrument metadata and ticker symbols. Ticker matches can be ambiguous and are a preliminary eligibility check, not canonical asset identity proof.
- Contract availability does not establish liquidity, acceptable spreads, sufficient history or a valid trade setup.
- A missing exchange response must not be interpreted as proof that a contract is unavailable.
- No signal generation, entry/exit engine, backtesting or Telegram distribution is active yet.
- Never commit private API keys or credentials.

See [backend setup](backend/README.md), [architecture](docs/ARCHITECTURE.md) and [project status](docs/PROJECT_STATUS.md).
