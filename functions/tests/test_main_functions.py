import sys
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import MagicMock, patch

sys.path.append(str(Path(__file__).resolve().parents[1]))

from firebase_admin import auth
from firebase_functions.https_fn import CallableRequest, FunctionsErrorCode, HttpsError

mock_firestore = MagicMock()


def get_raw_function(func):
    """Recursively unpack closures to find the actual user function in main.py."""
    visited = set()
    queue = [func]
    while queue:
        current = queue.pop(0)
        if id(current) in visited:
            continue
        visited.add(id(current))

        if callable(current) and hasattr(current, "__code__"):
            if "main.py" in current.__code__.co_filename and current.__code__.co_name in (
                "send_email_otp",
                "verify_email_otp",
            ):
                return current

        if hasattr(current, "__closure__") and current.__closure__:
            for cell in current.__closure__:
                if callable(cell.cell_contents):
                    queue.append(cell.cell_contents)

        if hasattr(current, "__wrapped__"):
            queue.append(current.__wrapped__)

    return func


class TestFirebaseFunctions(TestCase):
    @patch("main._get_db", return_value=mock_firestore)
    @patch("main._send_otp_email")
    @patch.dict("os.environ", {"OTP_HASH_SECRET": "test-secret", "UNIVERSITY_EMAIL_DOMAIN": "gmail.com"})
    def test_send_email_otp_success(self, mock_send_email, mock_get_db):
        import main as firebase_main

        raw_send_email_otp = get_raw_function(firebase_main.send_email_otp)

        req = CallableRequest(data={"email": "student@gmail.com"}, auth=None, raw_request=MagicMock())
        response = raw_send_email_otp(req)

        self.assertTrue(response.get("success"))
        self.assertEqual(response.get("email"), "student@gmail.com")
        mock_send_email.assert_called_once_with("student@gmail.com", mock_send_email.call_args[0][1])

    @patch("main._get_db", return_value=mock_firestore)
    @patch.dict("os.environ", {"UNIVERSITY_EMAIL_DOMAIN": "gmail.com"})
    def test_send_email_otp_invalid_email(self, mock_get_db):
        import main as firebase_main

        raw_send_email_otp = get_raw_function(firebase_main.send_email_otp)

        req = CallableRequest(data={"email": "invalid-email@other.com"}, auth=None, raw_request=MagicMock())
        with self.assertRaises(HttpsError) as ctx:
            raw_send_email_otp(req)

        self.assertEqual(ctx.exception.code, FunctionsErrorCode.INVALID_ARGUMENT)

    @patch("main._get_db", return_value=mock_firestore)
    @patch("main.auth.create_custom_token", return_value=b"mock_token")
    @patch("main.auth.get_user_by_email", side_effect=auth.UserNotFoundError("not found"))
    @patch("main.auth.create_user")
    @patch.dict("os.environ", {"OTP_HASH_SECRET": "test-secret", "UNIVERSITY_EMAIL_DOMAIN": "gmail.com"})
    def test_verify_email_otp_success(self, mock_create_user, mock_get_user, mock_create_token, mock_get_db):
        mock_create_user.return_value = MagicMock(uid="mock-uid")
        import main as firebase_main
        from auth_utils import hash_otp

        raw_verify_email_otp = get_raw_function(firebase_main.verify_email_otp)

        otp = "123456"
        secret = "test-secret"
        otp_hash = hash_otp(otp, secret)

        # Mock Firestore doc
        mock_doc = MagicMock()
        mock_doc.exists = True
        from datetime import datetime, timedelta, timezone

        mock_doc.to_dict.return_value = {
            "otp_hash": otp_hash,
            "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
            "attempts": 0,
        }
        mock_firestore.collection().document().get.return_value = mock_doc

        req = CallableRequest(data={"email": "student@gmail.com", "otp": otp}, auth=None, raw_request=MagicMock())
        response = raw_verify_email_otp(req)

        self.assertEqual(response.get("customToken"), "mock_token")
        self.assertEqual(response.get("email"), "student@gmail.com")

    @patch("main._get_db", return_value=mock_firestore)
    @patch("main._send_otp_email")
    @patch.dict(
        "os.environ",
        {
            "OTP_HASH_SECRET": "test-secret",
            "UNIVERSITY_EMAIL_DOMAIN": "gmail.com",
            "TEST_EMAIL_DOMAIN": "test.marketplace.dev",
        },
    )
    def test_send_email_otp_test_domain_skips_real_email(self, mock_send_email, mock_get_db):
        import importlib

        import main as firebase_main

        importlib.reload(firebase_main)

        raw_send_email_otp = get_raw_function(firebase_main.send_email_otp)

        req = CallableRequest(data={"email": "buyer1@test.marketplace.dev"}, auth=None, raw_request=MagicMock())
        response = raw_send_email_otp(req)

        self.assertTrue(response.get("success"))
        self.assertEqual(response.get("email"), "buyer1@test.marketplace.dev")
        mock_send_email.assert_not_called()

    @patch("main.auth.create_custom_token", return_value=b"mock_token")
    @patch("main.auth.get_user_by_email", side_effect=auth.UserNotFoundError("not found"))
    @patch("main.auth.create_user", return_value=MagicMock(uid="mock-uid"))
    @patch.dict(
        "os.environ",
        {
            "OTP_HASH_SECRET": "test-secret",
            "UNIVERSITY_EMAIL_DOMAIN": "gmail.com",
            "TEST_EMAIL_DOMAIN": "test.marketplace.dev",
        },
    )
    def test_verify_email_otp_test_domain_fixed_code(self, mock_create_user, mock_get_user, mock_create_token):
        import importlib

        import main as firebase_main
        from auth_utils import hash_otp

        importlib.reload(firebase_main)

        raw_verify_email_otp = get_raw_function(firebase_main.verify_email_otp)

        secret = "test-secret"
        otp_hash = hash_otp(firebase_main.TEST_OTP_CODE, secret)

        from datetime import datetime, timedelta, timezone

        mock_doc = MagicMock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            "otp_hash": otp_hash,
            "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
            "attempts": 0,
        }
        fake_db = MagicMock()
        fake_db.collection.return_value.document.return_value.get.return_value = mock_doc

        with patch("main._get_db", return_value=fake_db):
            req = CallableRequest(
                data={"email": "buyer1@test.marketplace.dev", "otp": firebase_main.TEST_OTP_CODE},
                auth=None,
                raw_request=MagicMock(),
            )
            response = raw_verify_email_otp(req)

        self.assertEqual(response.get("customToken"), "mock_token")
        self.assertEqual(response.get("email"), "buyer1@test.marketplace.dev")

    @patch.dict("os.environ", {"UNIVERSITY_EMAIL_DOMAIN": "gmail.com"}, clear=False)
    def test_send_email_otp_rejects_unconfigured_test_domain(self):
        import importlib

        import main as firebase_main

        os_environ_backup = firebase_main.os.environ.pop("TEST_EMAIL_DOMAIN", None)
        importlib.reload(firebase_main)
        try:
            raw_send_email_otp = get_raw_function(firebase_main.send_email_otp)
            req = CallableRequest(data={"email": "buyer1@test.marketplace.dev"}, auth=None, raw_request=MagicMock())
            with self.assertRaises(HttpsError) as ctx:
                raw_send_email_otp(req)
            self.assertEqual(ctx.exception.code, FunctionsErrorCode.INVALID_ARGUMENT)
        finally:
            if os_environ_backup is not None:
                firebase_main.os.environ["TEST_EMAIL_DOMAIN"] = os_environ_backup


if __name__ == "__main__":
    main()
