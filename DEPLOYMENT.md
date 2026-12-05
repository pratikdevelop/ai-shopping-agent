# Separate frontend and backend deployment

The production architecture is intentionally split:

- **Frontend:** Angular 22 hosted by Vercel at `https://ai-shopping-agent-tan.vercel.app/`.
- **Backend:** FastAPI + LangChain/LangGraph/Fleet hosted as a Docker Web Service on Render.
- The browser sends shopping API requests directly to the Render API origin. The frontend reads that origin from Vercel's `AI_SHOPPING_API_URL` build environment variable.
- The Render API allows the production Vercel origin through `CORS_ORIGINS`.

Do not deploy the Angular application on Render. The Render Dockerfile and image contain only the Python backend.

## Production deployment policy — main only

The production services must track **only `main`**. Pull requests and feature branches are for validation/preview and must never be connected to the production service or production domains.

### Render production backend

The Blueprint pins the production API service to `branch: main` and uses `autoDeployTrigger: checksPass`. This means Render deploys commits from the linked `main` branch only after the GitHub checks have passed. A failed check or missing CI result must not trigger an automatic deployment.

After syncing the Blueprint, verify the existing `ai-shopping-agent-api` service in **Render Dashboard → service → Settings → Build & Deploy**:
- **Branch:** `main`
- **Auto-Deploy:** **After CI Checks Pass**
- Do not change the production service's linked branch to a feature branch.
- Do not manually deploy a feature-branch commit to this production service.

The existing GitHub Actions workflow already runs backend tests, the Angular build, and the Docker build for pull requests targeting `main` and pushes to `main`. Render uses those CI checks as its production deployment gate.

### Vercel production frontend

Vercel's production branch is controlled in the Vercel project settings, not by the repository's `vercel.json`. Set it explicitly:

1. Open the Vercel project for `ai-shopping-agent`.
2. Go to **Settings → Environments → Production → Branch Tracking**.
3. Set the production branch to **`main`**, then save.
4. Confirm the production domain `https://ai-shopping-agent-tan.vercel.app` is assigned to the **Production** environment, not to a preview branch.
5. Keep feature-branch and pull-request deployments in **Preview**. They may receive preview URLs, but those URLs must not replace the production domain or production environment variables.
6. Do not use `vercel --prod` for feature-branch builds.

With this setting, commits pushed or merged to `main` create Vercel Production deployments; commits on every other branch create Preview deployments. This is Vercel's native Git deployment behavior.

**Important:** The Render branch and CI gate are controlled by `render.yaml` in this repository. The Vercel production-branch selection is a dashboard-level setting and must be confirmed there; changing `vercel.json` alone cannot enforce it.

## 1. Deploy the backend on Render

The repository root contains `render.yaml`. It defines a Free Docker Web Service named `ai-shopping-agent-api`, in Singapore, tracking `main`, with health check `/api/health`.

1. Open [Render Dashboard](https://dashboard.render.com/).
2. Select **New → Blueprint**.
3. Connect the GitHub repository `pratikdevelop/ai-shopping-agent`.
4. Select branch `main` and review the `ai-shopping-agent-api` service.
5. Apply the Blueprint and wait for the Docker build/deployment to complete.
6. Copy the service's public `onrender.com` URL from the Render dashboard.

The container binds to Render's `PORT` on `0.0.0.0`. Render's default web-service port is `10000`; the Docker command reads the assigned `PORT` environment variable.

### Add backend secrets in Render

Open the service's **Environment** page and add the credentials for the selected provider and Fleet tools. Do not commit these values to GitHub or put them in Angular/Vercel variables.

| Variable | Value |
|---|---|
| `NVIDIA_API_KEY` | Your NVIDIA API key (required while `LLM_PROVIDER=nvidia`) |
| `LANGSMITH_API_KEY` | Your LangSmith API key for configured Fleet/MCP tools and tracing |
| `LANGSMITH_TENANT_ID` | Tenant/workspace ID used by the Fleet configuration |
| `LANGSMITH_ORGANIZATION_ID` | Organization ID used by the Fleet configuration |
| `LANGSMITH_USER_ID` | LangSmith user ID used by the Fleet configuration |

The Blueprint sets `APP_ENV=production`, `PORT=10000`, `WEB_CONCURRENCY=1`, `LLM_PROVIDER=nvidia`, `LANGSMITH_TRACING=true`, and `CORS_ORIGINS=https://ai-shopping-agent-tan.vercel.app`. Keep the CORS origin equal to the exact production frontend origin (no trailing slash). Add other origins only when they are intentionally allowed.

Check these endpoints after deployment:

- `https://YOUR-RENDER-SERVICE.onrender.com/` — API service information.
- `https://YOUR-RENDER-SERVICE.onrender.com/api/health` — API liveness.
- `https://YOUR-RENDER-SERVICE.onrender.com/docs` — Swagger API documentation.

A healthy endpoint proves that FastAPI is responding; it does not prove that provider credentials or Fleet tools work. Run an actual shopping search after configuring secrets.

## 2. Connect the existing Vercel frontend to Render

The existing production frontend URL is `https://ai-shopping-agent-tan.vercel.app/`. The root `vercel.json` now contains only the Angular service; it no longer defines a FastAPI service on Vercel.

In the existing Vercel project:

1. Open **Settings → Build and Deployment** and confirm the Framework Preset is **Services**. The root `vercel.json` defines one Angular service rooted at `ai-shopping-agen`; this project setting is required for the existing service-style configuration.
2. Open **Settings → Environment Variables**.
3. Add `AI_SHOPPING_API_URL` and set its value to the exact Render service origin copied from Render, for example `https://YOUR-RENDER-SERVICE.onrender.com`. Do not add `/api`, `/docs`, or a trailing slash.
4. Apply it to the **Production** environment. Add it to **Preview** too only if Preview deployments should use the same backend and their browser origins are allowlisted in Render.
5. Redeploy the Vercel project so the Angular build can generate `runtime-config.js` with the Render API origin.

The Angular build deliberately fails on Vercel when `AI_SHOPPING_API_URL` is missing or malformed. This avoids publishing a frontend that silently sends requests to the wrong origin.

The frontend calls `/api/v1/shopping` on the configured backend origin. The production Render Blueprint allowlists the production Vercel origin; requests from other preview/custom domains need to be explicitly added to `CORS_ORIGINS` on Render.

## 3. Local development

Use the root `.env.example` to create a local `.env`. Ensure `CORS_ORIGINS` includes `http://localhost:4200` and `http://127.0.0.1:4200`.

Terminal 1 — backend, from the repository root:

```bash
uv sync --active
uv run --active uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 — frontend:

```bash
cd ai-shopping-agen
npm ci
npm start
```

The local `public/runtime-config.js` uses an empty API origin, so Angular's existing `proxy.conf.json` forwards `/api/**` to `http://127.0.0.1:8000`.

## 4. API test

```bash
curl -X POST https://YOUR-RENDER-SERVICE.onrender.com/api/v1/shopping/search \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "Laptop under INR 60000 with 16GB RAM and 512GB SSD",
    "budget_amount": "60000",
    "currency": "INR",
    "country": "India",
    "condition": "new",
    "preferred_retailers": [
      "Amazon India",
      "Flipkart",
      "Croma",
      "Reliance Digital",
      "Vijay Sales"
    ],
    "include_local_stores": false
  }'
```

## 5. Free-plan limitations and operational notes

- Render Free services sleep after 15 minutes without inbound requests; the first request after sleep can be slow.
- The Free instance has limited CPU/RAM and no persistent disk. A LangChain/Fleet search may exceed the available memory or request duration; inspect Render logs.
- Search records are stored in process memory and are lost on restart.
- Search currently waits for the LangGraph response; durable background jobs and real progress events are not implemented.
- `/api/health` is a liveness check only.
- Deal rows extracted from research reports remain candidates until direct product-page evidence is mapped to individual fields.
- Keep API credentials exclusively in Render's environment settings. Never expose provider or LangSmith credentials in Angular code or Vercel environment variables.
