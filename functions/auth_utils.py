import hashlib
import hmac
import re
import secrets

OTP_REGEX = re.compile(r"^[0-9]{6}$")
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def is_allowed_university_email(email: str, allowed_domain: str) -> bool:
    normalized_email = normalize_email(email)
    domain = allowed_domain.strip().lower().lstrip("@")
    return bool(EMAIL_REGEX.match(normalized_email)) and normalized_email.endswith(f"@{domain}")


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(otp: str, secret_key: str) -> str:
    digest = hmac.new(secret_key.encode("utf-8"), otp.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest


def is_valid_otp_format(otp: str) -> bool:
    return bool(OTP_REGEX.match(otp))


def verify_otp(candidate_otp: str, expected_hash: str, secret_key: str) -> bool:
    if not is_valid_otp_format(candidate_otp):
        return False

    calculated_hash = hash_otp(candidate_otp, secret_key)
    return hmac.compare_digest(calculated_hash, expected_hash)
