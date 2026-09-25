import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

# Shared engine and session maker for all API tests
engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = async_sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


async def override_get_db():
    async with TestingSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            # asyncio.shield prevents portal-thread cancellation (e.g. TestClient
            # teardown) from interrupting close() mid-flight and leaking the
            # connection back to the StaticPool. Bounded with a timeout so a
            # stuck close() fails fast instead of hanging the whole suite
            # until pytest-timeout's global 60s limit kills it.
            try:
                await asyncio.wait_for(asyncio.shield(session.close()), timeout=5)
            except asyncio.TimeoutError:
                pass
