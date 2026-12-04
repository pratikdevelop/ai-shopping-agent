# AI Shopping & Deal-Finder — Angular frontend

This Angular 22 application is deployed separately from the FastAPI backend.

- **Production frontend:** https://ai-shopping-agent-tan.vercel.app/
- **Backend hosting:** Render Docker Web Service.
- **API configuration:** `AI_SHOPPING_API_URL` supplied at Vercel build time.

## Local development

Start FastAPI from the repository root:

```bash
uv sync --active
uv run --active uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal, from this directory:

```bash
npm ci
npm start
```

The default `public/runtime-config.js` uses a relative API URL. The Angular dev-server proxy in `proxy.conf.json` forwards `/api/**` to FastAPI at `http://127.0.0.1:8000`.

## Vercel deployment

The repository-level `vercel.json` defines one Angular service rooted at this directory. The existing Vercel project should keep the **Services** Framework Preset selected.

In the existing Vercel project:

1. Open **Settings → Environment Variables**.
2. Add `AI_SHOPPING_API_URL` with the Render service's public origin, for example `https://YOUR-RENDER-SERVICE.onrender.com`. Use only the origin: no `/api` path and no trailing slash.
3. Apply the variable to **Production** and save.
4. Trigger a production redeploy.

The `prebuild` script writes `public/runtime-config.js` with the configured API origin. The application reads that value and sends requests to `/api/v1/shopping/... ` on Render. A Vercel build fails if `AI_SHOPPING_API_URL` is missing or malformed, preventing a broken production frontend.

The Render backend must allow the frontend origin `https://ai-shopping-agent-tan.vercel.app` in its `CORS_ORIGINS` setting. The root `render.yaml` already sets this origin for the production service. Add further origins only when you intend to allow those sites to call the API.

## Build and test

```bash
npm ci
AI_SHOPPING_API_URL=https://YOUR-RENDER-SERVICE.onrender.com npm run build
npm test
```

The Angular production output is `dist/ai-shopping-agen/browser`. The backend is not built or deployed from this Angular service.
