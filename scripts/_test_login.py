"""
Shared helper: log in as a real test-domain account through the same
email-OTP flow the mobile app uses, and return a Firebase ID token.

Why this exists: the `mock-*` Bearer tokens (e.g. `mock-seller`) only
authenticate against a FastAPI server running with
ENVIRONMENT=local/development/test — they mint a Profile row
(`seller@ucentralasia.org`, uid `mock-seller-uid`) that has no real
Firebase user behind it, so nobody can actually sign into that account
through the app. Listings created that way are effectively orphaned.

Accounts under the backend's TEST_EMAIL_DOMAIN (see
functions/.env.marketplace-auth-a9e6b) go through the *real* auth path —
send_email_otp / verify_email_otp Cloud Functions, then a Firebase
customToken -> idToken exchange — but always accept the fixed OTP
"123456" instead of emailing a real code. The resulting idToken
authenticates a real Firebase user that the app's own OTP login screen
can sign into with the same email, so anything created under it stays
reachable afterwards.
"""

import requests

CLOUD_FUNCTIONS_BASE_URL = "https://us-central1-marketplace-auth-a9e6b.cloudfunctions.net"
# Android client key from lib/firebase_options.dart in the mobile repo. Firebase
# web/client API keys are not secrets (Firebase Auth is protected by its own
# rules, not by hiding this), so it's fine to keep in the script.
FIREBASE_WEB_API_KEY = "AIzaSyCSapdXha1xjqzSmeWMCNnmzth3zGKXPRg"
TEST_OTP_CODE = "123456"


def login_with_test_email(
    email: str,
    functions_base_url: str = CLOUD_FUNCTIONS_BASE_URL,
    api_key: str = FIREBASE_WEB_API_KEY,
) -> str:
    """Runs the real send_email_otp -> verify_email_otp -> signInWithCustomToken
    flow for a TEST_EMAIL_DOMAIN account and returns a Firebase ID token
    suitable for the `Authorization: Bearer <idToken>` header."""
    send_resp = requests.post(
        f"{functions_base_url}/send_email_otp",
        json={"data": {"email": email}},
        timeout=15,
    )
    if not send_resp.ok:
        raise RuntimeError(f"send_email_otp failed ({send_resp.status_code}): {send_resp.text}")

    verify_resp = requests.post(
        f"{functions_base_url}/verify_email_otp",
        json={"data": {"email": email, "otp": TEST_OTP_CODE}},
        timeout=15,
    )
    if not verify_resp.ok:
        raise RuntimeError(f"verify_email_otp failed ({verify_resp.status_code}): {verify_resp.text}")

    custom_token = verify_resp.json()["result"]["customToken"]

    exchange_resp = requests.post(
        "https://identitytoolkit.googleapis.com/v1/accounts:signInWithCustomToken",
        params={"key": api_key},
        json={"token": custom_token, "returnSecureToken": True},
        timeout=15,
    )
    if not exchange_resp.ok:
        raise RuntimeError(f"Firebase custom token exchange failed ({exchange_resp.status_code}): {exchange_resp.text}")

    return exchange_resp.json()["idToken"]
