import os
import unittest

from fastapi.testclient import TestClient

from tests.db_helper import engine, override_get_db

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"
os.environ["JWT_SECRET"] = "test-secret"

from app.db.base import Base
from app.db.session import get_db
from app.main import app


class TestApiAuth(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app.dependency_overrides[get_db] = override_get_db
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

    async def asyncTearDown(self):
        app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()

    def test_register_and_login(self):
        with TestClient(app) as client:
            registration = client.post(
                "/api/v1/auth/register",
                json={"email": "student@ucentralasia.org", "password": "strong-password", "full_name": "Student"},
            )
            self.assertEqual(registration.status_code, 201)
            self.assertEqual(registration.json()["token_type"], "bearer")

            login = client.post(
                "/api/v1/auth/login",
                json={"email": "student@ucentralasia.org", "password": "strong-password"},
            )
            self.assertEqual(login.status_code, 200)
            self.assertTrue(login.json()["access_token"])

    def test_login_rejects_bad_password(self):
        with TestClient(app) as client:
            client.post(
                "/api/v1/auth/register",
                json={"email": "student@ucentralasia.org", "password": "strong-password", "full_name": "Student"},
            )
            response = client.post(
                "/api/v1/auth/login",
                json={"email": "student@ucentralasia.org", "password": "wrong-password"},
            )
            self.assertEqual(response.status_code, 401)
