# AI Shopping & Deal-Finder — FastAPI backend

The FastAPI application is the web API layer for the existing LangGraph/DeepAgents shopping agent. It validates a shopping request, invokes the configured agent, checks the returned report for basic evidence-quality gaps, extracts conservative retailer-row candidates from its Markdown comparison table, and returns the readable answer, candidate deals and warnings.

The application is an India-first shopping research tool. It must not invent prices, sellers, ratings, availability, delivery estimates, discounts, local-store details or source URLs. Treat search results as leads until the relevant source page supports the claim.

## Architecture

- **Angular 22:** frontend in `ai-shopping-agen/`.
- **FastAPI:** API in `backend/app/`.
- **LangGraph / DeepAgents:** existing root-level `agent.py`, provider layer, Fleet export and skills.
- **Single-server Docker deployment:** the root `Dockerfile` builds Angular 22 and serves its static output through FastAPI; `/api` and the UI share one origin and one container.
- **Vercel (existing alternative):** root `vercel.json` retains the separate Angular and FastAPI service configuration.

The existing CLI remains available for debugging the agent independently of the web API.

## Prerequisites

- Python 3.11 or newer for the local project environment.
- `uv` installed.
- Node.js/npm compatible with the Angular 22 workspace.
- Credentials for the selected model provider and the configured Fleet/LangSmith tools when running live research.

## Configure environment variables

Copy the root example file and configure only the providers/tools you intend to use. FastAPI loads the root `.env` before reading application settings; shell/hosting variables always take precedence:

```bash
cp .env.example .env
```

At minimum, choose a provider with `LLM_PROVIDER=nvidia` or `LLM_PROVIDER=groq` and set the corresponding API key:

- NVIDIA: `NVIDIA_API_KEY` and optionally `NVIDIA_MODEL`.
- Groq: `GROQ_API_KEY` and optionally `GROQ_MODEL`.

The Fleet export can also require LangSmith/MCP configuration for its configured tools. Refer to the variable names in `.env.example` and `fleet/config.json`. Do not commit `.env`, paste secrets into issues, or expose provider keys to the Angular application.

## Run locally

Install/sync Python dependencies from the repository root:

```bash
uv sync --active
```

Start FastAPI:

```bash
uv run --active uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Useful local endpoints:

- Health: http://127.0.0.1:8000/api/health
- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI JSON: http://127.0.0.1:8000/openapi.json

Start the Angular development server in another terminal:

```bash
cd ai-shopping-agen
npm ci
npm start
```

Angular's `serve` target loads `proxy.conf.json`; browser requests to `/api/**` are proxied to `http://127.0.0.1:8000`. The Angular API client deliberately uses a relative `/api/v1/shopping` URL so the same-origin API path also works behind Vercel's public rewrite. The search result includes a candidate-only retailer table; the UI explicitly labels these report-derived values as unverified and displays no payable-price winner.

Alternatively, start the API using `make api` from the repository root.

## Single-server Docker deployment

For a single public application/container, use the root Dockerfile and Compose file. See [DEPLOYMENT.md](DEPLOYMENT.md) for the full server setup and environment-variable guide.

From the repository root:

```bash
cp .env.example .env
# Edit .env and add the selected model-provider and LangSmith/Fleet credentials.
docker compose up -d --build
docker compose ps
docker compose logs -f app
```

The combined app is served at `http://SERVER_IP:8000/`; its API health endpoint is `/api/health` and the API docs are at `/docs`. Configure HTTPS through a reverse proxy or managed hosting platform before public production use.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness/health response |
| POST | `/api/v1/shopping/search` | Invoke LangGraph shopping research |
| GET | `/api/v1/shopping/search/{search_id}` | Retrieve the search response from the current process |
| GET | `/api/v1/shopping/search/{search_id}/deals` | Retrieve the search answer and current structured-deals payload |

Example search:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/shopping/search \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "Apple iPhone 15, 128GB",
    "budget_amount": "80000",
    "currency": "INR",
    "country": "India",
    "city": "Ujjain",
    "state": "Madhya Pradesh",
    "condition": "new",
    "include_local_stores": false
  }'
```

The POST request currently waits for the LangGraph invocation to finish. It returns a `search_id`, a status (`completed`, `partial` or `failed`), the readable answer, typed retailer candidates and evidence-quality warnings. A successful HTTP response does not mean the shopping research is fully verified; inspect the status, candidate disclaimer and warnings.

## Important current limitations

- Search records are stored in an in-process dictionary. They disappear when the API process restarts and are not shared across multiple instances/workers.
- The search endpoint is synchronous from the client's perspective; durable background jobs and real progress events are not implemented yet.
- The backend extracts conservative retailer-row candidates from the LangGraph Markdown comparison table and returns them in both the search response and deals endpoint. These are **candidates, not verified offers**: row values and source URLs remain unverified until page-reader evidence is explicitly mapped to each field.
- The parser never promotes a reported discount into a verified unconditional discount, and it keeps reported stock/delivery text separate from the availability enum. Standard payable price and Value Score remain null until all required inputs have verified field-level evidence from permitted direct sources.
- Conditional and unverified discounts remain separate offer records and are never subtracted from the standard payable price.
- Agent output checks are heuristic. A report with warnings must be treated as partial, and manual live checks are still needed to confirm the configured Tavily and URL-reading tools return usable evidence.
- The API does not guarantee retailer coverage, checkout price, stock or local-store inventory.

Do not use an answer with missing evidence as a verified offer or purchase quote.

## Tests and build checks

From the repository root:

```bash
uv run --active pytest backend/tests -q
```

Build the Angular application:

```bash
cd ai-shopping-agen
npm ci
npm run build
```

For local testing of the Vercel multi-service routing, install the Vercel CLI and run from the repository root:

```bash
vercel dev -L
```

The connected Vercel project must use the **Services** framework preset. Configure the provider and Fleet/MCP environment variables in the Vercel project's environment settings for deployments. The repository's `vercel.json` defines service roots and public rewrites; it cannot change the Vercel dashboard preset or add credentials by itself. The Docker single-server deployment is an alternative and does not use this Vercel service split.

## Roadmap

Use [ROADMAP.md](ROADMAP.md) as the authoritative development tracker and [plan.md](plan.md) as the detailed product/architecture specification. Complete milestones in their documented dependency order.
