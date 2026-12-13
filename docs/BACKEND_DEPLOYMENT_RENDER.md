# FastAPI backend deployment — Render free demo

This repository includes a Render Blueprint at the repository root: `render.yaml`. It configures the FastAPI app in `backend/`, installs its requirements, starts Uvicorn on Render's assigned port, configures the dashboard CORS origin, and points temporary SQLite storage at `/tmp/cta_market_data.sqlite3`.

## Create the backend service

1. Sign in to Render and open the dashboard: https://dashboard.render.com/
2. Choose **New → Blueprint** (not Static Site).
3. Connect the GitHub account that can access `gopalakrishnagandhalla/CTAQuantTrading`.
4. Select the `CTAQuantTrading` repository and branch `main`.
5. Render should detect the root `render.yaml`. Review the service settings and choose the Free plan configured there.
6. Create / apply the Blueprint and wait for the first deploy to finish.
7. Open the created `ctaquanttrading-api` web service and copy its public HTTPS URL, for example `https://<service-name>.onrender.com`.

Do not add exchange private keys. This API currently uses public market endpoints only.

## Connect the dashboard

1. Open https://gopalakrishnagandhalla.github.io/CTAQuantTrading/
2. Open **Settings**.
3. Paste the backend HTTPS URL in **API base URL** (the URL alone; do not append `/api`).
4. Select **Save connection**, then **Test connection**.
5. Open **System Status** and run **Check health**.
6. Test the Instrument Mapping and Coin Discovery views.

Expected health response: `/api/health` returns JSON with `status: "ok"`, `mode: "research_only"`, and `live_execution: "disabled"`.

## Validate endpoints manually

Replace the service hostname with the URL created by Render:

- `https://<service-name>.onrender.com/api/health`
- `https://<service-name>.onrender.com/docs`
- `https://<service-name>.onrender.com/api/instruments?per_page=250&page=1`
- `https://<service-name>.onrender.com/api/discovery?per_page=100&page=1`

The instrument and discovery endpoints query upstream providers at request time, so provider rate limits or temporary upstream failures can cause an API error. A Render health check only confirms the FastAPI process responds; it does not guarantee every exchange provider is healthy.

## Free-plan limitations — demo use only

Render's free web services are intended for testing and hobby projects, not production. A free web service spins down after 15 minutes without inbound traffic and typically takes about one minute to wake. Its local filesystem is ephemeral: local SQLite data is lost when the service redeploys, restarts or spins down. Free web services do not support persistent disks. Free Render Postgres is not a durable workaround because the free database expires after 30 days.

This Blueprint therefore uses `/tmp/cta_market_data.sqlite3` only for temporary demo snapshots. Do not rely on it for a permanent journal, historical market database, backtest ledger, or paper-trading records. The free instance can also restart at any time. Keep live trading and continuous WebSocket operation disabled on this tier.

For durable history and always-on ingestion, the next infrastructure phase must select a persistent database and an always-on worker/service with explicit cost limits. No paid service or database is created by this Blueprint.
