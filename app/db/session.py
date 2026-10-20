import os
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator, AsyncIterator, Generator

from anyio import CancelScope
from dotenv import find_dotenv, load_dotenv

# Load environment variables from global .env
# Avoid loading .env during test execution to prevent test database pollution
if not any(runner in sys.modules for runner in ("pytest", "unittest")):
    load_dotenv(find_dotenv())

from sqlalchemy import URL, create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL_FALLBACK = "postgresql+psycopg://postgres@localhost:5432/marketplace"


def get_database_url() -> str:
    database_url = os.getenv("DATABASE_URL")
    if not database_url and os.getenv("DB_PASSWORD"):
        database_url = URL.create(
            "postgresql+psycopg",
            username=os.getenv("DB_USER", "marketplace"),
            password=os.environ["DB_PASSWORD"],
            host=os.getenv("DB_HOST", "db"),
            port=int(os.getenv("DB_PORT", "5432")),
            database=os.getenv("DB_NAME", "marketplace"),
        ).render_as_string(hide_password=False)
    database_url = database_url or DATABASE_URL_FALLBACK
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    elif database_url.startswith("postgresql+asyncpg://"):
        database_url = database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    return database_url


def get_async_database_url() -> str:
    url = get_database_url()
    # Convert psycopg or default postgresql schemes to asyncpg
    if url.startswith("postgresql+psycopg://"):
        return url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif url.startswith("sqlite+pysqlite://"):
        return url.replace("sqlite+pysqlite://", "sqlite+aiosqlite://", 1)
    elif url.startswith("sqlite://"):
        return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    return url


# Sync engine and sessionmaker (backward compatibility and migrations)
engine = create_engine(get_database_url(), future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

# Async engine and sessionmaker for FastAPI endpoints
async_engine = create_async_engine(get_async_database_url(), echo=False)
AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


@asynccontextmanager
async def session_scope(factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    session = factory()
    try:
        yield session
        with CancelScope(shield=True):
            await session.commit()
    except BaseException:
        # Starlette cancels WebSocket tasks with an AnyIO cancel scope. Cleanup
        # must finish in that same task; asyncio.shield can leave an orphaned
        # close task behind when cancellation is repeatedly delivered.
        with CancelScope(shield=True):
            await session.rollback()
        raise
    finally:
        with CancelScope(shield=True):
            await session.close()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with session_scope(AsyncSessionLocal) as session:
        yield session


def get_sync_db() -> Generator:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
