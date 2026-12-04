"""FastAPI entry point for the AI Shopping & Deal-Finder API."""

import asyncio
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from backend.app.api.routes import health, shopping
from backend.app.core.config import (
    APP_NAME,
    APP_VERSION,
    get_cors_origins,
    get_frontend_dist_dir,
)

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description=(
        "Backend API for the AI Shopping & Deal-Finder application. "
        "Shopping searches are executed by the existing LangGraph agent."
    ),
)

# The graph is initialized lazily on the first search, so /api/health remains
# available even when an LLM key or Fleet MCP connection needs configuration.
app.state.shopping_agent = None
app.state.shopping_agent_lock = asyncio.Lock()

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(health.router)
app.include_router(shopping.router, prefix="/api/v1")



@app.get("/{full_path:path}", include_in_schema=False)
async def serve_frontend(full_path: str):
    """Serve the Angular build and support browser-side Angular routes.

    API routes are registered above this fallback. Unknown API paths must stay
    404s and must never receive Angular's index.html.
    """
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")

    frontend_dir = get_frontend_dist_dir().resolve()
    index_file = frontend_dir / "index.html"

    if not index_file.is_file():
        if not full_path:
            return JSONResponse(
                {
                    "status": "ok",
                    "service": APP_NAME,
                    "message": "API is running. Build the Angular app to enable the web UI.",
                    "docs": "/docs",
                }
            )
        raise HTTPException(status_code=404, detail="Frontend build not found.")

    requested_file = (frontend_dir / full_path).resolve()
    try:
        requested_file.relative_to(frontend_dir)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="File not found.") from exc

    if requested_file.is_file():
        return FileResponse(requested_file)

    # A missing JS/CSS/image file is a real 404, not an Angular client route.
    if Path(full_path).suffix:
        raise HTTPException(status_code=404, detail="Static asset not found.")

    # Angular handles extensionless browser routes after receiving index.html.
    return FileResponse(index_file)
