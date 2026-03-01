"""Main FastAPI application."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import admin, chat, collections, health, metrics, playbook, qbo_auth, qbo_connection, qbo_sync, status
from app.core.config import get_runtime_llm_config, settings
from app.core.logging import get_logger, setup_logging
from app.core.middleware import APIKeyMiddleware, RequestIDMiddleware

logger = get_logger(__name__)

# Setup logging
setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")

    # Validate encryption key at startup
    settings.validate_encryption_key()
    logger.info("Configuration validated successfully")

    if settings.API_KEY:
        logger.info("API key protection enabled")
    else:
        logger.info("API key protection disabled (development mode)")

    llm_cfg = get_runtime_llm_config()
    if str(llm_cfg["provider"]) == "openai" and not bool(llm_cfg["enabled"]):
        logger.warning(
            "LLM provider is configured but unavailable; falling back to deterministic pipeline.",
            extra={
                "llm_provider": llm_cfg["provider"],
                "reason": llm_cfg["reason"],
                "openai_model": llm_cfg["model"],
            },
        )
    else:
        logger.info(
            f"LLM configuration",
            extra={
                "llm_provider": llm_cfg["provider"],
                "llm_enabled": llm_cfg["enabled"],
                "openai_model": llm_cfg["model"] if llm_cfg["provider"] == "openai" else None,
                "reason": llm_cfg["reason"],
            },
        )

    yield

    # Shutdown
    logger.info("Shutting down application")


# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="QBO Collections Copilot Backend - Milestone 5 (Hardened)",
    lifespan=lifespan,
)

# Add middleware (order matters - request ID first, then API key)
app.add_middleware(RequestIDMiddleware)
app.add_middleware(APIKeyMiddleware)

# Include routers
app.include_router(health.router, tags=["health"])
app.include_router(metrics.router)
app.include_router(qbo_auth.router)
app.include_router(qbo_connection.router)
app.include_router(qbo_sync.router)
app.include_router(collections.router)
app.include_router(chat.router)
app.include_router(playbook.router)
app.include_router(admin.router)
app.include_router(status.router)
