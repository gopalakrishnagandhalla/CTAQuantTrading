# Dashboard deployment and connection

## Static website

The dashboard source is in `web/`. GitHub Actions publishes that directory to GitHub Pages when files under `web/` change or the Pages workflow is manually run.

Expected project URL:
`https://gopalakrishnagandhalla.github.io/CTAQuantTrading/`

The workflow requires GitHub Pages to be available for the repository. If the first deployment reports that Pages is disabled, open repository Settings → Pages and set the build and deployment source to GitHub Actions, then rerun the Pages workflow.

## Connect the API

The dashboard is a static frontend; it does not host the FastAPI backend. Deploy the backend separately to a Python ASGI-capable host with persistent storage if you want SQLite history to survive restarts.

1. Install backend dependencies from `backend/requirements.txt`.
2. Start the service with `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
3. Configure `CTA_CORS_ORIGINS` to the exact Pages origin, for example `https://gopalakrishnagandhalla.github.io`.
4. Configure `CTA_DB_PATH` to a persistent disk path on the backend host.
5. Open the dashboard → Settings → enter the backend base URL → Test connection.

Do not include a trailing `/api` in the base URL; the dashboard adds API paths itself.

## Local preview

Run a static server from the repository root:

```bash
python -m http.server 8080 --directory web
```

Open `http://127.0.0.1:8080`, then configure the API URL in Settings. For local browser access, the backend CORS allowlist must include the local origin, such as `http://127.0.0.1:8080`.

## Security and functionality

- The browser stores only the API base URL in local storage.
- No exchange private keys or provider secrets belong in frontend code.
- Current backend routes are read-only public market-data and research endpoints.
- Live order execution, signal generation, backtesting and paper trading are not implemented.
- A reachable dashboard does not mean the API is deployed or connected.
