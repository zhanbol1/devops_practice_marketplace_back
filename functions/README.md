# Firebase Functions (Python, 2nd gen) - Email OTP Auth

This directory contains the Python Cloud Functions backend implementing passwordless authentication using 6-digit OTP verification codes sent via email and issuing Firebase Custom Tokens.

## ⚡ Callable Functions

- **`send_email_otp`**
  - **Input**: `{ "email": "student@ucentralasia.org" }`
  - **Action**: Validates email domain, generates 6-digit OTP, stores HMAC-SHA256 hash in Firestore, and sends code via SMTP.
  - **Response**: `{ "success": true, "email": "student@ucentralasia.org" }`

- **`verify_email_otp`**
  - **Input**: `{ "email": "student@ucentralasia.org", "otp": "123456" }`
  - **Action**: Verifies OTP hash, checks attempt caps and expiry, deletes single-use OTP session from Firestore, and issues a Firebase `customToken`.
  - **Response**: `{ "customToken": "eyJhbG...", "email": "student@ucentralasia.org" }`

---

## 🔒 Security Behavior

- Restricted to configured university email domain (`UNIVERSITY_EMAIL_DOMAIN`).
- OTP is always a 6-digit numeric code.
- Stored exclusively as HMAC-SHA256 hash in Firestore (plaintext code is never saved).
- OTP expires after `OTP_EXPIRY_MINUTES` (default: 10 minutes) and is strictly single-use.
- Max attempt limit `OTP_MAX_ATTEMPTS` (default: 5) prevents brute-force attacks.

---

## 🧪 Testing

Run tests from project root using `uv`:

```bash
uv run pytest functions/tests
```
