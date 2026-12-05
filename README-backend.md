# AI Shopping & Deal-Finder — FastAPI backend

The FastAPI application is the API layer for the existing LangGraph/DeepAgents shopping agent. It validates shopping requests, invokes the configured agent, checks basic evidence-quality gaps, extracts conservative retailer-row candidates from Markdown reports, and returns the readable answer, candidate deals and warnings.

The application is an India-first shopping research tool. It must not invent prices, sellers, ratings, availability, delivery estimates, discounts, local-store details or source URLs. Treat search results as leads until the relevant source page supports the claim.

## Architecture

- **Frontend:** Angular 22 in `ai-shopping-agen/`, deployed separately to Vercel.
- **Backend:** FastAPI in `backend/app/`, deployed as a backend-only Docker Web Service on Render.
- **Research engine:** Existing LangGraph / DeepAgents agent, provider layer, Fleet export and skills.
- **Production API URL:** supplied to the Angular build through Vercel's `AI_SHOPPING_API_URL` environment variable.
- **Local development:** Angular calls relative `/api/**` URLs and the development proxy forwards them to FastAPI on `127.0.0.1:8000`.

The root `Dockerfile` builds only the Python backend. It does not build or serve Angular.

## Configure backend environment

Copy the root example file:

```bash
cp .env.example .env
```

Set `LLM_PROVIDER=nvidia` or `LLM_PROVIDER=groq` and configure the matching provider API key. Add the LangSmith/Fleet values required by the configured tools. Keep real credentials out of Git and out of the frontend.

For local development, `CORS_ORIGINS` must include the Angular development origin (normally `http://localhost:4200`).

## Run locally

From the repository root:

```bash
uv sync --active
uv run --active uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd ai-shopping-agen
npm ci
npm start
```

The local default `public/runtime-config.js` leaves the API origin empty. Angular's `proxy.conf.json` routes `/api/**` requests to `http://127.0.0.1:8000`.

## Deploy separately

Follow [DEPLOYMENT.md](DEPLOYMENT.md) for the full Render backend and Vercel frontend setup.

**Render backend:** create the Blueprint from the root `render.yaml` on branch `main`, then add `NVIDIA_API_KEY` (or the selected provider key), `LANGSMITH_API_KEY`, and the Fleet tenant/organization/user IDs in Render's Environment settings. The Blueprint configures the production Vercel CORS origin.

**Vercel frontend:** keep the existing project connected to this repository, use the Services framework preset (the root `vercel.json` defines one Angular service rooted at `ai-shopping-agen`), set its Production Branch to `main` under **Settings → Environments → Production → Branch Tracking**, and set `AI_SHOPPING_API_URL` to the Render service's public origin. Non-main branches remain Preview deployments. Redeploy after adding the variable. Do not put provider credentials in Vercel.

**Production backend deployment:** Render is pinned to `main` in `render.yaml` and uses `autoDeployTrigger: checksPass`, so production deploys wait for GitHub CI checks to pass. Confirm the Render service's linked branch is `main` and its Auto-Deploy setting is **After CI Checks Pass**.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | API service information |
| GET | `/api/health` | Liveness check |
| GET | `/docs` | Swagger UI |
| POST | `/api/v1/shopping/search` | Invoke LangGraph shopping research |
| GET | `/api/v1/shopping/search/{search_id}` | Retrieve the response from the current API process |
| GET | `/api/v1/shopping/search/{search_id}/deals` | Retrieve the answer and structured candidate deals |

The POST endpoint currently waits for LangGraph to finish. A successful HTTP response does not mean the shopping research is fully verified; inspect its status, warnings, candidate disclaimer and source evidence.

## Backend-only Docker

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f api
```

The local API is available at `http://127.0.0.1:8000`. Docker Compose does not package or serve the Angular app.

## Tests and build checks

From the repository root:

```bash
uv run --active pytest backend/tests -q
```

Build Angular independently:

```bash
cd ai-shopping-agen
npm ci
AI_SHOPPING_API_URL=https://YOUR-RENDER-SERVICE.onrender.com npm run build
```

## Current limitations

- Search records are held in an in-process dictionary and disappear when the API restarts.
- The search endpoint is synchronous from the client's perspective; durable background jobs and real progress events are not implemented.
- Extracted retailer rows are candidates, not verified offers. Prices, discounts, ratings and availability are not considered verified until direct page evidence is mapped to the corresponding fields.
- Standard payable price and Value Score remain null until required inputs have verified field-level evidence.
- The API does not guarantee retailer coverage, checkout price, stock or local-store inventory.

Use [ROADMAP.md](ROADMAP.md) as the authoritative development tracker and [plan.md](plan.md) as the detailed product/architecture specification.
