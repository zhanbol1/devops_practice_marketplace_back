import os
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from dotenv import find_dotenv, load_dotenv

# Load environment variables (searches up to the project root .env in local development)
# Avoid loading .env during test execution to prevent test pollution
if not any(runner in sys.modules for runner in ("pytest", "unittest")):
    load_dotenv(find_dotenv())

import firebase_admin
from auth_utils import (
    generate_otp,
    hash_otp,
    is_allowed_university_email,
    is_valid_otp_format,
    normalize_email,
    verify_otp,
)
from firebase_admin import auth, credentials, firestore, initialize_app
from firebase_functions import https_fn

project_id = os.getenv("GCP_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT") or "marketplace-auth-a9e6b"

if not firebase_admin._apps:
    try:
        cred = credentials.ApplicationDefault()
        initialize_app(cred, options={"projectId": project_id})
    except Exception:
        initialize_app(options={"projectId": project_id})


def _get_db():
    return firestore.client()


OTP_COLLECTION = "email_otp_sessions"
OTP_EXPIRY_MINUTES = int(os.getenv("OTP_EXPIRY_MINUTES", "10"))
OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
OTP_RATE_LIMIT_PER_HOUR = int(os.getenv("OTP_RATE_LIMIT_PER_HOUR", "5"))
UNIVERSITY_EMAIL_DOMAIN = os.getenv("UNIVERSITY_EMAIL_DOMAIN", "gmail.com")

# Testing-only domain: lets developers sign in with fabricated addresses
# (e.g. buyer@<TEST_EMAIL_DOMAIN>) using a fixed OTP instead of a real
# inbox, so multiple accounts can be exercised without multiple university
# emails. Disabled unless explicitly configured.
TEST_EMAIL_DOMAIN = os.getenv("TEST_EMAIL_DOMAIN")
TEST_OTP_CODE = "123456"


def _is_allowed_email(email: str) -> bool:
    if is_allowed_university_email(email, UNIVERSITY_EMAIL_DOMAIN):
        return True
    return bool(TEST_EMAIL_DOMAIN) and is_allowed_university_email(email, TEST_EMAIL_DOMAIN)


def _is_test_domain_email(email: str) -> bool:
    return bool(TEST_EMAIL_DOMAIN) and is_allowed_university_email(email, TEST_EMAIL_DOMAIN)


def _otp_hash_secret() -> str:
    secret = os.getenv("OTP_HASH_SECRET")
    if not secret:
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            message="Server is not configured for OTP hashing.",
        )
    return secret


def _send_otp_email(email: str, otp: str) -> None:
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_username = os.getenv("SMTP_USERNAME")
    smtp_password = os.getenv("SMTP_PASSWORD")
    smtp_sender = os.getenv("SMTP_SENDER", smtp_username or "no-reply@university.edu")

    if not smtp_host or not smtp_username or not smtp_password:
        raise ValueError("SMTP credentials (SMTP_USERNAME, SMTP_PASSWORD) are not configured.")

    message = EmailMessage()
    message["Subject"] = "Your verification code"
    message["From"] = smtp_sender
    message["To"] = email
    message.set_content(f"Your one-time verification code is {otp}. It expires in {OTP_EXPIRY_MINUTES} minutes.")

    with smtplib.SMTP(smtp_host, smtp_port) as smtp:
        smtp.starttls()
        smtp.login(smtp_username, smtp_password)
        smtp.send_message(message)


def _check_otp_rate_limit(normalized_email: str) -> None:
    """
    Enforce a rolling-window rate limit for OTP send requests.
    Stores request timestamps under a sub-collection in Firestore.
    Raises HttpsError(RESOURCE_EXHAUSTED) when the limit is exceeded.
    """
    rate_limit_ref = (
        _get_db().collection(OTP_COLLECTION).document(normalized_email).collection("rate_limit").document("state")
    )
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(hours=1)

    state_doc = rate_limit_ref.get()
    if state_doc.exists:
        state = state_doc.to_dict() or {}
        # Filter timestamps within the rolling 1-hour window
        timestamps = [ts for ts in state.get("timestamps", []) if isinstance(ts, datetime) and ts >= window_start]
    else:
        timestamps = []

    if len(timestamps) >= OTP_RATE_LIMIT_PER_HOUR:
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.RESOURCE_EXHAUSTED,
            message="Too many OTP requests. Please wait before requesting a new code.",
        )

    # Record this request
    timestamps.append(now)
    rate_limit_ref.set({"timestamps": timestamps})


@https_fn.on_call()
def send_email_otp(req: https_fn.CallableRequest):
    email = req.data.get("email", "") if isinstance(req.data, dict) else ""

    if not email or not _is_allowed_email(email):
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            message=f"A valid @{UNIVERSITY_EMAIL_DOMAIN.lstrip('@')} email is required.",
        )

    normalized_email = normalize_email(email)
    is_test_account = _is_test_domain_email(normalized_email)

    # Enforce rate limit before generating and sending OTP
    _check_otp_rate_limit(normalized_email)

    otp = TEST_OTP_CODE if is_test_account else generate_otp()

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=OTP_EXPIRY_MINUTES)

    _get_db().collection(OTP_COLLECTION).document(normalized_email).set(
        {
            "otp_hash": hash_otp(otp, _otp_hash_secret()),
            "created_at": now,
            "expires_at": expires_at,
            "attempts": 0,
        }
    )

    if is_test_account:
        # Fake test-domain account: never send a real email, the caller
        # already knows to use TEST_OTP_CODE.
        return {"success": True, "email": normalized_email}

    try:
        _send_otp_email(normalized_email, otp)
    except Exception as e:
        print(f"ERROR sending email: {e}")
        _get_db().collection(OTP_COLLECTION).document(normalized_email).delete()
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.INTERNAL,
            message=f"Could not send verification code: {e}",
        )

    return {"success": True, "email": normalized_email}


@https_fn.on_call()
def verify_email_otp(req: https_fn.CallableRequest):
    data = req.data if isinstance(req.data, dict) else {}
    email = data.get("email", "")
    otp = data.get("otp", "")

    if not email or not otp:
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            message="email and otp are required.",
        )

    if not _is_allowed_email(email):
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.PERMISSION_DENIED,
            message="Email domain is not allowed.",
        )

    if not is_valid_otp_format(otp):
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            message="OTP must be a 6-digit code.",
        )

    normalized_email = normalize_email(email)
    doc_ref = _get_db().collection(OTP_COLLECTION).document(normalized_email)
    doc = doc_ref.get()

    if not doc.exists:
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.NOT_FOUND,
            message="No verification request found.",
        )

    session = doc.to_dict() or {}
    expires_at = session.get("expires_at")
    attempts = int(session.get("attempts", 0))

    if attempts >= OTP_MAX_ATTEMPTS:
        doc_ref.delete()
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.PERMISSION_DENIED,
            message="Too many attempts. Request a new OTP.",
        )

    now = datetime.now(timezone.utc)

    if not isinstance(expires_at, datetime) or expires_at < now:
        doc_ref.delete()
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.DEADLINE_EXCEEDED,
            message="OTP expired. Request a new one.",
        )

    if not verify_otp(otp, session.get("otp_hash", ""), _otp_hash_secret()):
        doc_ref.update({"attempts": firestore.Increment(1)})
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.PERMISSION_DENIED,
            message="Invalid OTP.",
        )

    try:
        user = auth.get_user_by_email(normalized_email)
    except auth.UserNotFoundError:
        user = auth.create_user(email=normalized_email, email_verified=True)

    try:
        custom_token = auth.create_custom_token(user.uid).decode("utf-8")
    except Exception as e:
        raise https_fn.HttpsError(
            code=https_fn.FunctionsErrorCode.INTERNAL,
            message=f"Could not create session: {e}",
        )

    doc_ref.delete()

    return {"customToken": custom_token, "email": normalized_email}
