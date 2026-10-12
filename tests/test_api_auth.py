import os
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.db_helper import TestingSessionLocal, engine, override_get_db

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test.db"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["OTP_SECRET"] = "test-otp-secret"
os.environ["OTP_RESEND_SECONDS"] = "0"

from app.core.email import get_email_sender
from app.db.base import Base
from app.db.models import EmailLoginChallenge, Profile
from app.db.session import get_db
from app.main import app


class FakeEmailSender:
    def __init__(self):
        self.codes: dict[str, str] = {}

    async def send_login_code(self, recipient: str, code: str, expires_minutes: int) -> None:
        self.codes[recipient] = code


class TestApiAuth(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sender = FakeEmailSender()
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_email_sender] = lambda: self.sender
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

    async def asyncTearDown(self):
        app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()

    def _request_and_verify(self, client: TestClient, email: str):
        requested = client.post("/api/v1/auth/email/request", json={"email": email})
        self.assertEqual(requested.status_code, 202, requested.text)
        return client.post(
            "/api/v1/auth/email/verify",
            json={"email": email, "code": self.sender.codes[email.lower()]},
        )

    def test_passwordless_login_creates_user_and_reuses_account(self):
        with TestClient(app) as client:
            first = self._request_and_verify(client, "Somename.Surname_2026@ucentralasia.org")
            self.assertEqual(first.status_code, 200)
            self.assertTrue(first.json()["is_new_user"])
            self.assertTrue(first.json()["access_token"])

            second = self._request_and_verify(client, "somename.surname_2026@ucentralasia.org")
            self.assertEqual(second.status_code, 200)
            self.assertFalse(second.json()["is_new_user"])

    async def test_name_is_derived_from_email(self):
        with TestClient(app) as client:
            self._request_and_verify(client, "somename.surname_2026@ucentralasia.org")
            self._request_and_verify(client, "student123@ucentralasia.org")
        async with TestingSessionLocal() as db:
            profiles = (await db.execute(select(Profile).order_by(Profile.email))).scalars().all()
            self.assertEqual({profile.full_name for profile in profiles}, {"Somename Surname", "student123"})

    async def test_wrong_code_decrements_attempts_and_code_is_single_use(self):
        email = "student@ucentralasia.org"
        with TestClient(app) as client:
            self.assertEqual(client.post("/api/v1/auth/email/request", json={"email": email}).status_code, 202)
            wrong = client.post("/api/v1/auth/email/verify", json={"email": email, "code": "000000"})
            self.assertEqual(wrong.status_code, 401)
            correct_code = self.sender.codes[email]
            self.assertEqual(
                client.post("/api/v1/auth/email/verify", json={"email": email, "code": correct_code}).status_code,
                200,
            )
            reused = client.post("/api/v1/auth/email/verify", json={"email": email, "code": correct_code})
            self.assertEqual(reused.status_code, 401)
        async with TestingSessionLocal() as db:
            challenge = (await db.execute(select(EmailLoginChallenge))).scalars().one()
            self.assertEqual(challenge.attempts_remaining, 4)

    def test_rejects_invalid_email_and_non_six_digit_code(self):
        with TestClient(app) as client:
            self.assertEqual(client.post("/api/v1/auth/email/request", json={"email": "invalid"}).status_code, 422)
            response = client.post(
                "/api/v1/auth/email/verify",
                json={"email": "student@ucentralasia.org", "code": "12345"},
            )
            self.assertEqual(response.status_code, 422)

    def test_rejects_non_uca_email_without_sending_code(self):
        with TestClient(app) as client:
            response = client.post("/api/v1/auth/email/request", json={"email": "student@example.com"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.sender.codes, {})

    async def test_admin_first_password_is_kept_for_future_logins(self):
        email = "uca_marketplace_admin@admin.com"
        with TestClient(app) as client:
            requested = client.post("/api/v1/auth/email/request", json={"email": email})
            self.assertEqual(requested.status_code, 202)
            self.assertTrue(requested.json()["requires_password"])
            self.assertNotIn(email, self.sender.codes)

            first = client.post("/api/v1/auth/email/verify", json={"email": email, "code": "first-password"})
            self.assertEqual(first.status_code, 200, first.text)
            self.assertTrue(first.json()["is_new_user"])

            wrong = client.post("/api/v1/auth/email/verify", json={"email": email, "code": "other-password"})
            self.assertEqual(wrong.status_code, 401)

            again = client.post("/api/v1/auth/email/verify", json={"email": email, "code": "first-password"})
            self.assertEqual(again.status_code, 200)
            self.assertFalse(again.json()["is_new_user"])

        async with TestingSessionLocal() as db:
            admin = (await db.execute(select(Profile).where(Profile.email == email))).scalars().one()
            self.assertNotEqual(admin.password_hash, "first-password")
