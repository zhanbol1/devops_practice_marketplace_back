import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.router import api_router
from app.db.session import AsyncSessionLocal, async_engine, get_db

logger = logging.getLogger("uvicorn.error")

LOCAL_CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
]


def get_cors_allowed_origins(
    environment: str | None = None,
    configured_origins: str | None = None,
) -> list[str]:
    env = (environment or os.getenv("ENVIRONMENT", "local")).lower()
    origins_value = configured_origins if configured_origins is not None else os.getenv("CORS_ALLOWED_ORIGINS")

    if origins_value:
        origins = [origin.strip() for origin in origins_value.split(",") if origin.strip()]
        if env in ("production", "prod") and "*" in origins:
            logger.warning("Ignoring wildcard CORS origin in production. Configure explicit CORS_ALLOWED_ORIGINS.")
            return []
        return origins

    if env in ("production", "prod"):
        logger.warning(
            "CORS_ALLOWED_ORIGINS is not configured in production. Browser cross-origin requests are blocked."
        )
        return []

    return LOCAL_CORS_ALLOWED_ORIGINS


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Log startup banner
    logger.info("=" * 60)
    logger.info("  STARTING UNIVERSITY MARKETPLACE API")
    logger.info("=" * 60)

    # 1. Detect run environment (Docker vs Local)
    in_docker = os.path.exists("/.dockerenv")
    run_env = "Docker Container" if in_docker else "Local OS"
    logger.info(f"Execution Environment : {run_env}")
    logger.info(f"Application Mode      : {os.getenv('ENVIRONMENT', 'local').upper()}")
    logger.info(f"Debug Mode            : {os.getenv('DEBUG', 'false').upper()}")

    # 2. Log Firebase emulator status
    firestore_host = os.getenv("FIRESTORE_EMULATOR_HOST")
    auth_host = os.getenv("FIREBASE_AUTH_EMULATOR_HOST")
    gcp_project = os.getenv("GCP_PROJECT")

    if firestore_host or auth_host:
        logger.info("-" * 40)
        logger.info("Firebase Emulator Status:")
        if firestore_host:
            logger.info(f"  Firestore Emulator : {firestore_host}")
        if auth_host:
            logger.info(f"  Auth Emulator      : {auth_host}")
        if gcp_project:
            logger.info(f"  GCP Project ID     : {gcp_project}")

    # 3. Log Database Configuration and check connection
    db_url = async_engine.url
    # Mask password in URL if present
    masked_url = db_url
    if db_url.password:
        masked_url = db_url._replace(password="******")

    logger.info("-" * 40)
    logger.info("Database Configuration:")
    logger.info(f"  Dialect            : {db_url.drivername}")
    logger.info(f"  Host/Port          : {db_url.host}:{db_url.port}")
    logger.info(f"  Database           : {db_url.database}")
    logger.info(f"  Connection URL     : {masked_url}")

    logger.info("Connecting to Database...")
    db_connected = False
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        logger.info("Database Connection   : SUCCESS (Connected successfully)")
        db_connected = True
    except Exception as e:
        logger.error("Database Connection   : FAILED")
        logger.error(f"  Error details      : {e}")
        logger.warning("Please ensure that PostgreSQL is running (e.g. via 'docker compose up -d')")

    if db_connected:
        run_migrations_on_startup = os.getenv("RUN_MIGRATIONS_ON_STARTUP", "false").lower() in ("1", "true", "yes")
        if run_migrations_on_startup:
            import asyncio

            def run_migrations():
                if os.path.exists("alembic.ini"):
                    try:
                        from alembic.config import Config

                        from alembic import command

                        logger.info("Applying database migrations (Alembic)...")
                        alembic_cfg = Config("alembic.ini")
                        command.upgrade(alembic_cfg, "head")
                        logger.info("Database migrations applied successfully.")
                    except Exception as ex:
                        logger.error(f"Database migrations failed to apply: {ex}")
                else:
                    logger.warning("alembic.ini not found. Skipping auto-migrations.")

            await asyncio.to_thread(run_migrations)
        else:
            logger.info(
                "Auto-migrations are disabled (RUN_MIGRATIONS_ON_STARTUP is not set). "
                "Run migrations manually: alembic upgrade head"
            )

    logger.info("-" * 40)
    logger.info("Swagger Documentation UI available at:")
    logger.info("  👉 http://localhost:8000/docs")
    logger.info("  👉 http://localhost:8000/redoc")
    logger.info("=" * 60)

    yield
    logger.info("Shutting down University Marketplace API...")
    await async_engine.dispose()


app = FastAPI(
    title="University Marketplace API",
    description="Backend API for the University Marketplace application.",
    version="1.0.0",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include v1 router
app.include_router(api_router, prefix="/api/v1")


@app.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    db_status = "unknown"
    db_info = {}

    try:
        await db.execute(text("SELECT 1"))
        db_status = "connected"

        url = async_engine.url
        db_info = {
            "dialect": url.drivername,
            "host": url.host,
            "port": url.port,
            "database": url.database,
        }
    except Exception as e:
        db_status = "failed"
        db_info = {"error": str(e)}

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "database": {"status": db_status, **db_info},
        "timestamp": os.getenv("GCP_PROJECT", "local"),
        "version": "1.0.0",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
