"""Provider-Agnostic Cold Email Sender Adapter.

Supports:
- Resend official Python SDK (`resend`) — preferred free tier (HTTPS port 443).
- Standard async SMTP (`aiosmtplib`) — configurable fallback.
- Safe Dry-Run mode (`DRY_RUN=true` by default) so no external email leaves the server during initial testing.

All credentials are loaded strictly from server-side `.env` settings (`app.config.settings`).
"""

import asyncio
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Dict, Optional

from app.config import settings
from app.core.logging import logger


@dataclass(frozen=True)
class EmailSendResult:
    ok: bool
    provider: str
    dry_run: bool
    message_id: Optional[str] = None
    transient_error: bool = False
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class EmailSenderInterface(ABC):
    """Swappable interface for cold email delivery providers."""

    @abstractmethod
    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
        from_email: Optional[str] = None,
        reply_to: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> EmailSendResult:
        """Deliver a single email and return a structured `EmailSendResult`."""


class DryRunEmailSender(EmailSenderInterface):
    """Simulates delivery without making external network calls when `DRY_RUN=true`."""

    def __init__(self, target_provider: str) -> None:
        self.target_provider = target_provider

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
        from_email: Optional[str] = None,
        reply_to: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> EmailSendResult:
        sim_id = f"dryrun_{uuid.uuid4().hex[:14]}"
        logger.info(
            "DRY_RUN cold email simulated",
            provider=self.target_provider,
            to_email=to_email,
            subject=subject[:120],
            from_email=from_email or settings.email_from_address,
            simulated_message_id=sim_id,
        )
        return EmailSendResult(
            ok=True,
            provider=f"{self.target_provider}_dry_run",
            dry_run=True,
            message_id=sim_id,
        )


class ResendEmailSender(EmailSenderInterface):
    """Official Resend Python SDK adapter (runs sync SDK call in a thread with timeout)."""

    def __init__(self, api_key: str, default_from: str, default_reply_to: Optional[str] = None) -> None:
        self.api_key = api_key
        self.default_from = default_from
        self.default_reply_to = default_reply_to

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
        from_email: Optional[str] = None,
        reply_to: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> EmailSendResult:
        if not self.api_key:
            return EmailSendResult(
                ok=False,
                provider="resend",
                dry_run=False,
                transient_error=False,
                error_code="MISSING_RESEND_API_KEY",
                error_message="RESEND_API_KEY is not configured on the server.",
            )

        try:
            import resend
        except ImportError:
            return EmailSendResult(
                ok=False,
                provider="resend",
                dry_run=False,
                transient_error=False,
                error_code="RESEND_SDK_MISSING",
                error_message="resend package is not installed.",
            )

        payload: Dict[str, object] = {
            "from": from_email or self.default_from,
            "to": [to_email],
            "subject": subject,
            "text": text_body,
        }
        if html_body:
            payload["html"] = html_body
        eff_reply_to = reply_to or self.default_reply_to
        if eff_reply_to:
            payload["reply_to"] = eff_reply_to
        if headers:
            payload["headers"] = headers

        def _send_sync() -> Dict[str, object]:
            resend.api_key = self.api_key
            return resend.Emails.send(payload)  # type: ignore[arg-type]

        try:
            resp = await asyncio.wait_for(asyncio.to_thread(_send_sync), timeout=15.0)
            msg_id = resp.get("id") if isinstance(resp, dict) else getattr(resp, "id", None)
            if not msg_id:
                return EmailSendResult(
                    ok=False,
                    provider="resend",
                    dry_run=False,
                    transient_error=True,
                    error_code="RESEND_EMPTY_ID",
                    error_message="Resend returned a response without a message id.",
                )
            return EmailSendResult(
                ok=True,
                provider="resend",
                dry_run=False,
                message_id=str(msg_id),
            )
        except asyncio.TimeoutError:
            return EmailSendResult(
                ok=False,
                provider="resend",
                dry_run=False,
                transient_error=True,
                error_code="RESEND_TIMEOUT",
                error_message="Resend API request timed out after 15s.",
            )
        except Exception as exc:
            err_str = str(exc)
            lowered = err_str.lower()
            is_transient = any(tok in lowered for tok in ("429", "rate limit", "timeout", "500", "502", "503", "504", "connection"))
            return EmailSendResult(
                ok=False,
                provider="resend",
                dry_run=False,
                transient_error=is_transient,
                error_code="RESEND_TRANSIENT_ERROR" if is_transient else "RESEND_PERMANENT_ERROR",
                error_message=err_str[:500],
            )


class SmtpEmailSender(EmailSenderInterface):
    """Standard async SMTP (`aiosmtplib`) fallback adapter."""

    def __init__(
        self,
        *,
        host: Optional[str],
        port: int,
        username: Optional[str],
        password: Optional[str],
        use_tls: bool,
        default_from: str,
        default_reply_to: Optional[str] = None,
    ) -> None:
        self.host = (host or "").strip()
        self.port = port
        self.username = username
        self.password = password
        self.use_tls = use_tls
        self.default_from = default_from
        self.default_reply_to = default_reply_to

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: Optional[str] = None,
        from_email: Optional[str] = None,
        reply_to: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> EmailSendResult:
        if not self.host:
            return EmailSendResult(
                ok=False,
                provider="smtp",
                dry_run=False,
                transient_error=False,
                error_code="MISSING_SMTP_HOST",
                error_message="SMTP_HOST is not configured on the server.",
            )

        try:
            import aiosmtplib
        except ImportError:
            return EmailSendResult(
                ok=False,
                provider="smtp",
                dry_run=False,
                transient_error=False,
                error_code="AIOSMTPLIB_MISSING",
                error_message="aiosmtplib package is not installed.",
            )

        msg = EmailMessage()
        msg["From"] = from_email or self.default_from
        msg["To"] = to_email
        msg["Subject"] = subject
        eff_reply_to = reply_to or self.default_reply_to
        if eff_reply_to:
            msg["Reply-To"] = eff_reply_to
        if headers:
            for k, v in headers.items():
                msg[k] = v
        msg.set_content(text_body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")

        try:
            await asyncio.wait_for(
                aiosmtplib.send(
                    msg,
                    hostname=self.host,
                    port=self.port,
                    username=self.username or None,
                    password=self.password or None,
                    start_tls=self.use_tls and self.port != 465,
                    use_tls=self.use_tls and self.port == 465,
                ),
                timeout=15.0,
            )
            return EmailSendResult(
                ok=True,
                provider="smtp",
                dry_run=False,
                message_id=msg.get("Message-ID") or f"smtp_{uuid.uuid4().hex[:12]}",
            )
        except Exception as exc:
            err_str = str(exc)
            lowered = err_str.lower()
            is_transient = any(tok in lowered for tok in ("timeout", "421", "450", "451", "452", "temporarily", "connection"))
            return EmailSendResult(
                ok=False,
                provider="smtp",
                dry_run=False,
                transient_error=is_transient,
                error_code="SMTP_TRANSIENT_ERROR" if is_transient else "SMTP_PERMANENT_ERROR",
                error_message=err_str[:500],
            )


def get_email_sender(force_dry_run: Optional[bool] = None) -> EmailSenderInterface:
    """Factory returning DryRunEmailSender when `DRY_RUN=true`, otherwise Resend or SMTP."""
    provider = (settings.email_provider or "resend").strip().lower()
    is_dry = settings.email_dry_run if force_dry_run is None else force_dry_run
    if is_dry:
        return DryRunEmailSender(target_provider=provider)

    from_addr = (settings.email_from_address or settings.resend_from_email).strip()
    if provider == "smtp":
        return SmtpEmailSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user,
            password=settings.smtp_password,
            use_tls=settings.smtp_use_tls,
            default_from=from_addr,
            default_reply_to=settings.email_reply_to,
        )
    return ResendEmailSender(
        api_key=(settings.resend_api_key or "").strip(),
        default_from=from_addr,
        default_reply_to=settings.email_reply_to,
    )
