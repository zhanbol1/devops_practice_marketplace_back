"""Session cleanup must finish inside Starlette's cancelled AnyIO scope."""

import unittest
from unittest.mock import patch

import anyio

from app.db.session import get_db
from tests.db_helper import override_get_db


class CheckpointSession:
    def __init__(self):
        self.events = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def commit(self):
        await anyio.sleep(0)
        self.events.append("commit")

    async def rollback(self):
        await anyio.sleep(0)
        self.events.append("rollback")

    async def close(self):
        await anyio.sleep(0)
        self.events.append("close")


class TestDbCancellation(unittest.IsolatedAsyncioTestCase):
    async def check_cancelled_dependency(self, dependency_factory, factory_path):
        session = CheckpointSession()
        with patch(factory_path, return_value=session):
            dependency = dependency_factory()
            with anyio.CancelScope() as scope:
                self.assertIs(await anext(dependency), session)
                scope.cancel()
                try:
                    await anyio.sleep(0)
                except anyio.get_cancelled_exc_class() as exc:
                    # FastAPI throws request cancellation back into yield dependencies.
                    await dependency.athrow(exc)
        self.assertEqual(session.events, ["rollback", "close"])

    async def test_production_session_cleanup_survives_request_cancellation(self):
        await self.check_cancelled_dependency(get_db, "app.db.session.AsyncSessionLocal")

    async def test_test_session_cleanup_survives_request_cancellation(self):
        await self.check_cancelled_dependency(override_get_db, "tests.db_helper.TestingSessionLocal")

    async def test_normal_disconnect_finishes_transaction_in_cancelled_scope(self):
        session = CheckpointSession()
        with patch("app.db.session.AsyncSessionLocal", return_value=session):
            dependency = get_db()
            with anyio.CancelScope() as scope:
                await anext(dependency)
                scope.cancel()
                # A normal WebSocketDisconnect is handled by the endpoint,
                # so FastAPI resumes the dependency without throwing an error.
                with self.assertRaises(StopAsyncIteration):
                    await anext(dependency)
        self.assertEqual(session.events, ["commit", "close"])
