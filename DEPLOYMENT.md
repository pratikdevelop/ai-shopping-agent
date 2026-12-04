# Single-server deployment

This deployment packages the existing Angular 22 frontend, FastAPI API, LangChain/LangGraph agent and Fleet tool configuration into **one Docker image and one web process**.

The FastAPI application serves the Angular browser build from the same origin:

- `/` and Angular browser routes serve the Angular application.
- `/api/health` checks that the API process is responding.
- `/api/v1/...` serves the shopping API.
- `/docs` opens the FastAPI API documentation.

The existing `vercel.json` is retained for the current two-service Vercel setup. This Docker deployment is an alternative: it does not need the Vercel Services preset or a separate Angular service.

## 1. What runs in the container

The Docker build has two build stages and one runtime stage:

1. Node 24 installs the Angular dependencies and produces the production browser build.
2. Python 3.12 and the repository's committed `uv.lock` install the FastAPI, LangChain, LangGraph, provider and Fleet dependencies.
3. The final Python image includes the Python environment and Angular browser files. FastAPI serves both.

The runtime uses one Uvicorn worker by default. Keep `WEB_CONCURRENCY=1` for now: search records are currently held in process memory and are not shared between workers.

## 2. Configure the environment

On the server, clone the repository and enter its root directory. For deployment before the changes are merged to `main`, check out the development branch:

```bash
git clone https://github.com/pratikdevelop/ai-shopping-agent.git
cd ai-shopping-agent
git checkout fix/m0-stabilize-vertical-slice
```

When the accumulated changes have been reviewed and merged, deploy from `main` instead.

Create the environment file:

```bash
cp .env.example .env
nano .env
```

Configure the following values:

| Variable | Required | Purpose |
|---|---|---|
| `LLM_PROVIDER` | Yes | `nvidia` or `groq` |
| `NVIDIA_API_KEY` | For NVIDIA | NVIDIA model access |
| `GROQ_API_KEY` | For Groq | Groq model access |
| `LANGSMITH_API_KEY` | For Fleet/MCP tools and tracing | Authenticates the LangSmith workspace |
| `LANGSMITH_TENANT_ID` | If requested by configured Fleet tools | Workspace/tenant identifier |
| `LANGSMITH_ORGANIZATION_ID` | If requested by configured Fleet tools | Organization identifier |
| `LANGSMITH_USER_ID` | If requested by configured Fleet tools | LangSmith user identifier |
| `LANGSMITH_TRACING` | Recommended | Enables LangSmith tracing |

Set only the provider key you plan to use. The selected provider defaults to NVIDIA in the example file. The LangSmith tenant, organization and user identifiers can be checked in the `metadata` section of the matching `fleet/config.json`; use identifiers from the workspace that owns the configured Fleet tools. Keep real API keys and workspace credentials in the server's `.env` file or the hosting provider's secret manager. Never commit `.env` to GitHub.

The configured Fleet tool server must also be available to the workspace and the relevant tools (including Tavily search and URL reading) must be connected and authorized. A running API health check does not prove that the model key or tools are configured correctly; make a test shopping search after deployment and inspect its warnings and LangSmith trace.

## 3. Build and start

Install Docker Engine and the Docker Compose v2 plugin on the server. From the repository root:

```bash
docker compose up -d --build
```

Check the container:

```bash
docker compose ps
docker compose logs -f app
```

Open these URLs, replacing the address with your server's IP or domain:

- Frontend: `http://SERVER_IP:8000/`
- API health: `http://SERVER_IP:8000/api/health`
- API documentation: `http://SERVER_IP:8000/docs`

The container exposes port 8000. To use a different host port, set `APP_PORT` before starting Compose, for example:

```bash
APP_PORT=8080 docker compose up -d --build
```

## 4. Run a first shopping search

After the health endpoint responds, test the actual agent path. This request may take longer than a normal API call because the current endpoint waits for LangGraph research to finish:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/shopping/search \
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

Check the returned `status`, `warnings`, `answer` and `deals`. Report-derived structured rows are still labelled unverified until direct product-page evidence is attached. If the request fails while `/api/health` works, inspect `docker compose logs -f app` and verify the model-provider key, LangSmith credentials and Fleet tool connections.

## 5. Update after a code change

```bash
git pull
docker compose up -d --build
docker compose logs -f app
```

To stop the app:

```bash
docker compose down
```

## 6. Put a domain and HTTPS in front

For a public production server, use a domain with HTTPS through a reverse proxy such as Caddy or Nginx. Forward requests to the container on port 8000, allow inbound HTTPS at the firewall, and avoid exposing the API over plain HTTP to the public internet. Do not put provider credentials in Angular build variables or frontend code.

### Deploy on Render (Free)

A Render Blueprint is included at the repository root as `render.yaml`. It configures one Docker web service on the Free plan, in Singapore, from the `fix/m0-stabilize-vertical-slice` branch. It uses the root Dockerfile and Docker build context, sets the HTTP health check to `/api/health`, and binds the app to Render's `PORT=10000`.

**Dashboard deployment using the Blueprint:**

1. Sign in to [Render](https://dashboard.render.com/).
2. Choose **New → Blueprint** and connect the GitHub repository `pratikdevelop/ai-shopping-agent`.
3. Select branch `fix/m0-stabilize-vertical-slice` (the branch containing `render.yaml`).
4. Review the service configuration. It should show Docker, Free, Singapore, and health check path `/api/health`.
5. Create the Blueprint/service and wait for the first image build and deploy to finish.
6. Open the service's **Environment** page and add the secret values below, then save and redeploy if Render does not automatically restart the service.

Set these in Render's Environment page (never put actual credentials in `render.yaml` or Git):

| Key | When to set it |
|---|---|
| `NVIDIA_API_KEY` | Required when `LLM_PROVIDER=nvidia` (the Blueprint default) |
| `GROQ_API_KEY` | Required only when `LLM_PROVIDER=groq` |
| `LANGSMITH_API_KEY` | Required for the configured LangSmith/Fleet connection |
| `LANGSMITH_TENANT_ID` | Add the workspace tenant ID if the Fleet configuration requires it |
| `LANGSMITH_ORGANIZATION_ID` | Add the organization ID if the Fleet configuration requires it |
| `LANGSMITH_USER_ID` | Add the LangSmith user ID if the Fleet configuration requires it |

The Blueprint already sets `APP_ENV=production`, `PORT=10000`, `FRONTEND_DIST_DIR=/app/static`, `WEB_CONCURRENCY=1` and `LLM_PROVIDER=nvidia`. Change the provider setting in Render if you prefer Groq. Do not add a second start command: Render should use the Dockerfile's CMD, which reads the assigned `PORT`.

After deployment, open the Render-provided `https://<service-name>.onrender.com` URL. Check `/api/health` first, then `/docs`, and finally run a real shopping search from the UI or API. The Docker image currently serves the Angular UI and FastAPI backend together; you do not need a separate Render frontend service for this deployment.

For future updates, push commits to `fix/m0-stabilize-vertical-slice`; Render's Blueprint uses automatic deploys for that branch. Keep `WEB_CONCURRENCY=1` and do not create additional service instances until search state is moved out of process memory.

## 7. Render Free plan limitations

- Render Free web services spin down after 15 minutes without inbound traffic. The first request after sleep can take about a minute while the service wakes.
- Render provides 750 Free instance hours per workspace per calendar month; spun-down time does not consume instance hours. Free services can be restarted by Render.
- The Free instance has 0.1 CPU and 512 MB RAM. LangChain/Fleet initialization and real research calls may be constrained by this small instance; inspect deploy/runtime logs for memory kills or timeouts.
- The filesystem is ephemeral and Free web services cannot attach persistent disks. Searches and extracted results are also stored in an in-process dictionary, so a restart loses them.
- Keep one Uvicorn worker and one app instance. Do not add replicas or horizontal scaling until search state is moved to shared persistence.
- Search execution currently waits for the LangGraph run to finish; durable background jobs and live progress updates are not implemented.
- The API health endpoint is a liveness check. It does not call the selected LLM provider or Fleet tools.
- Extracted retailer rows are candidates. Prices, discounts, ratings and availability are not treated as verified until field-level direct-source evidence is connected.
- Configure provider and Fleet tool credentials before relying on live searches. The image does not contain secrets.
- For persistent search history, multi-instance deployment and price tracking, a database and a shared job architecture are still required. They are not silently added by this single-server Docker setup.

## 8. Other application limitations

```bash
# Follow logs
docker compose logs -f app

# Restart after changing server-side environment variables
docker compose up -d

# Rebuild after code or dependency changes
docker compose up -d --build

# Check API liveness from the server
curl http://127.0.0.1:8000/api/health
```


## 9. Useful commands