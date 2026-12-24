"""Telegram Bot API sender. Missing credentials stay fail-closed."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from mtip.config import Settings
from mtip.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TelegramResult:
    configured: bool
    status: str
    sent: bool
    provider_message_id: str | None
    error: str | None


class TelegramSender:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._client = client

    @property
    def configured(self) -> bool:
        return self.settings.telegram_configured

    def status_payload(self) -> dict[str, Any]:
        if not self.configured:
            return {
                "configured": False,
                "status": "unconfigured",
                "sent": False,
                "reason": (
                    "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required. "
                    "Delivery receipts are never fabricated."
                ),
            }
        return {
            "configured": True,
            "status": "configured",
            "sent": False,
            "reason": None,
        }

    async def send(self, text: str) -> TelegramResult:
        if not self.configured:
            return TelegramResult(
                configured=False,
                status="unconfigured",
                sent=False,
                provider_message_id=None,
                error="telegram_unconfigured",
            )
        token = self.settings.telegram_bot_token
        chat_id = self.settings.telegram_chat_id
        if token is None or not chat_id:
            return TelegramResult(
                configured=False,
                status="unconfigured",
                sent=False,
                provider_message_id=None,
                error="telegram_unconfigured",
            )
        url = f"https://api.telegram.org/bot{token.get_secret_value()}/sendMessage"
        payload = {"chat_id": chat_id, "text": text[:3500], "disable_web_page_preview": True}
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=10.0)
        try:
            response = await client.post(url, json=payload)
            body: dict[str, Any]
            try:
                parsed = response.json()
                body = parsed if isinstance(parsed, dict) else {}
            except ValueError:
                body = {}
            raw_result = body.get("result")
            result = raw_result if isinstance(raw_result, dict) else {}
            message_id = result.get("message_id")
            if response.status_code == 200 and body.get("ok") is True and message_id is not None:
                return TelegramResult(
                    configured=True,
                    status="sent",
                    sent=True,
                    provider_message_id=str(message_id),
                    error=None,
                )
            error = str(body.get("description") or f"http_{response.status_code}")
            logger.warning("telegram_send_failed", status_code=response.status_code, error=error)
            return TelegramResult(
                configured=True,
                status="failed",
                sent=False,
                provider_message_id=None,
                error=error[:1024],
            )
        except httpx.HTTPError as exc:
            logger.warning("telegram_send_error", error=str(exc))
            return TelegramResult(
                configured=True,
                status="failed",
                sent=False,
                provider_message_id=None,
                error=str(exc)[:1024],
            )
        finally:
            if owns_client:
                await client.aclose()
