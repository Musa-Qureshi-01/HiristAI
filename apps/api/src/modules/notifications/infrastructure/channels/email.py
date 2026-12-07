"""Provider-independent email delivery adapter (LocalCapture + optional Resend)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from threading import Lock
from typing import ClassVar, Protocol


@dataclass(frozen=True)
class EmailSendResult:
    status: str  # DELIVERED | RETRY_PENDING | FAILED | DELIVERY_UNCERTAIN | SUPPRESSED
    provider: str
    provider_message_id: str = ""
    error_message: str = ""
    retry_after_seconds: int | None = None


class EmailDeliveryAdapter(Protocol):
    provider_name: str

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        idempotency_key: str,
    ) -> EmailSendResult: ...


class LocalCaptureEmailAdapter:
    """Safe local capture adapter used when RESEND_API_KEY is not configured."""

    provider_name = "local_capture"
    _lock = Lock()
    captured: ClassVar[list[dict[str, str]]] = []

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        idempotency_key: str,
    ) -> EmailSendResult:
        with self._lock:
            self.captured.append(
                {
                    "to_email": to_email,
                    "subject": subject,
                    "text_body": text_body,
                    "idempotency_key": idempotency_key,
                }
            )
            if len(self.captured) > 200:
                self.captured.pop(0)
        return EmailSendResult(
            status="DELIVERED",
            provider=self.provider_name,
            provider_message_id=f"local:{idempotency_key}",
        )


class ResendEmailAdapter:
    """Optional Resend SDK adapter with idempotency-key support and error classification."""

    provider_name = "resend"

    def __init__(self, *, api_key: str | None = None, from_email: str | None = None) -> None:
        self.api_key = api_key or os.getenv("RESEND_API_KEY", "")
        self.from_email = from_email or os.getenv("NOTIFICATION_FROM_EMAIL", "notifications@hiristai.local")
        self.reply_to = os.getenv("NOTIFICATION_REPLY_TO_EMAIL", "")

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        idempotency_key: str,
    ) -> EmailSendResult:
        if not self.api_key:
            return LocalCaptureEmailAdapter().send(
                to_email=to_email,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                idempotency_key=idempotency_key,
            )
        try:
            import resend  # type: ignore[import-not-found]
        except ImportError:
            return EmailSendResult(
                status="FAILED",
                provider=self.provider_name,
                error_message="resend SDK is not installed.",
            )

        resend.api_key = self.api_key
        params: dict[str, object] = {
            "from": self.from_email,
            "to": [to_email],
            "subject": subject,
            "html": html_body,
            "text": text_body,
        }
        if self.reply_to:
            params["reply_to"] = self.reply_to

        try:
            resp = resend.Emails.send(params, options={"idempotency_key": idempotency_key})
            msg_id = str(resp.get("id") if isinstance(resp, dict) else getattr(resp, "id", ""))
            return EmailSendResult(
                status="DELIVERED" if msg_id else "DELIVERY_UNCERTAIN",
                provider=self.provider_name,
                provider_message_id=msg_id,
            )
        except TimeoutError as exc:
            return EmailSendResult(
                status="DELIVERY_UNCERTAIN",
                provider=self.provider_name,
                error_message=str(exc)[:300],
            )
        except Exception as exc:  # noqa: BLE001
            code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
            msg = str(exc)[:300]
            if code == 429:
                return EmailSendResult(
                    status="RETRY_PENDING",
                    provider=self.provider_name,
                    error_message=msg,
                    retry_after_seconds=60,
                )
            if isinstance(code, int) and code >= 500:
                return EmailSendResult(
                    status="RETRY_PENDING",
                    provider=self.provider_name,
                    error_message=msg,
                    retry_after_seconds=30,
                )
            if isinstance(code, int) and 400 <= code < 500:
                return EmailSendResult(
                    status="FAILED",
                    provider=self.provider_name,
                    error_message=msg,
                )
            return EmailSendResult(
                status="DELIVERY_UNCERTAIN",
                provider=self.provider_name,
                error_message=msg,
            )


def get_email_adapter() -> EmailDeliveryAdapter:
    if os.getenv("RESEND_API_KEY", "").strip():
        return ResendEmailAdapter()
    return LocalCaptureEmailAdapter()
