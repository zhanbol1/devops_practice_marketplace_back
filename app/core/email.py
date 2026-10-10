import asyncio
import json
import os
import urllib.error
import urllib.request


class EmailDeliveryError(RuntimeError):
    pass


class EmailSender:
    async def send_login_code(self, recipient: str, code: str, expires_minutes: int) -> None:
        provider = os.getenv("EMAIL_PROVIDER", "").lower()
        if provider != "resend":
            raise EmailDeliveryError(f"Unsupported EMAIL_PROVIDER: {provider or '<unset>'}")
        await asyncio.to_thread(self._send_with_resend, recipient, code, expires_minutes)

    @staticmethod
    def _send_with_resend(recipient: str, code: str, expires_minutes: int) -> None:
        api_key = os.getenv("RESEND_API_KEY")
        sender = os.getenv("EMAIL_FROM")
        if not api_key or not sender:
            raise EmailDeliveryError("Resend credentials are not configured")
        payload = {
            "from": sender,
            "to": [recipient],
            "subject": f"Your Marketplace login code: {code}",
            "html": (
                "<p>Use this code to sign in to Marketplace:</p>"
                f'<p style="font-size:32px;font-weight:700;letter-spacing:6px">{code}</p>'
                f"<p>This code expires in {expires_minutes} minutes. If you did not request it, ignore this email.</p>"
            ),
        }
        request = urllib.request.Request(
            "https://api.resend.com/emails",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                # Cloudflare may reject urllib's default Python-urllib signature
                # before the request reaches Resend (Cloudflare error 1010).
                "User-Agent": "marketplace-backend/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                if response.status >= 300:
                    raise EmailDeliveryError(f"Resend returned HTTP {response.status}")
        except urllib.error.HTTPError as exc:
            response_body = exc.read(2048).decode(errors="replace")
            raise EmailDeliveryError(f"Resend rejected the request (HTTP {exc.code}): {response_body}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise EmailDeliveryError(
                f"Unable to connect to Resend: {exc.reason if hasattr(exc, 'reason') else exc}"
            ) from exc


_email_sender = EmailSender()


def get_email_sender() -> EmailSender:
    return _email_sender
