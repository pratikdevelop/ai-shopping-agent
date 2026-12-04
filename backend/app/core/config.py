"""Environment-backed settings for the FastAPI application."""

import os

from dotenv import load_dotenv

# Load local development settings before reading APP_ENV/CORS configuration.
# Container/hosting environment variables take precedence over values in .env.
load_dotenv()

APP_NAME = os.getenv("APP_NAME", "AI Shopping & Deal-Finder API")
APP_VERSION = os.getenv("APP_VERSION", "0.1.0")
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()


def get_cors_origins() -> list[str]:
    """Return the explicit browser origins allowed to call this API."""
    raw_origins = os.getenv("CORS_ORIGINS")
    if raw_origins is not None:
        return [origin.strip().rstrip("/") for origin in raw_origins.split(",") if origin.strip()]

    if APP_ENV == "production":
        return []

    return ["http://localhost:4200", "http://127.0.0.1:4200"]
