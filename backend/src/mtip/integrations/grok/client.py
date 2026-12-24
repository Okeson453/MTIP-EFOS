"""Official xAI API client skeleton.

Phase 1 provides configuration, schema validation, and isolation guarantees.
Live agent calls are wired in Phase 7. This client never accepts private keys.
"""

from __future__ import annotations

from typing import Any

import httpx

from mtip.config import Settings
from mtip.core.errors import ConfigurationError, SigningIsolationError
from mtip.integrations.grok.sanitize import wrap_untrusted_payload
from mtip.integrations.grok.schemas import GrokStructuredResponse
from mtip.security.signing import FORBIDDEN_SECRET_MARKERS


class GrokClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def configured(self) -> bool:
        return self._settings.grok_configured

    def _headers(self) -> dict[str, str]:
        if not self._settings.xai_api_key:
            raise ConfigurationError("MTIP_XAI_API_KEY is not configured")
        return {
            "Authorization": f"Bearer {self._settings.xai_api_key.get_secret_value()}",
            "Content-Type": "application/json",
        }

    def reject_secret_material(self, payload: dict[str, Any]) -> None:
        lowered = {str(key).lower() for key in payload}
        for marker in FORBIDDEN_SECRET_MARKERS:
            if marker in lowered:
                raise SigningIsolationError("Grok payloads must never include key material")

    async def complete_structured(
        self,
        *,
        agent: str,
        system_prompt: str,
        user_payload: dict[str, Any],
        model: str | None = None,
    ) -> GrokStructuredResponse:
        """Call the official xAI API and validate the structured response.

        Not invoked by Phase 1 request paths. Present so Phase 7 can attach
        agents without inventing a second client.
        """
        self.reject_secret_material(user_payload)
        if not self.configured:
            raise ConfigurationError("Grok is unavailable: API key is not configured")

        chosen_model = model or self._settings.xai_reasoning_model
        body = {
            "model": chosen_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": wrap_untrusted_payload(user_payload)},
            ],
            "response_format": {"type": "json_object"},
        }
        timeout = httpx.Timeout(self._settings.xai_timeout_seconds)
        async with httpx.AsyncClient(
            base_url=self._settings.xai_base_url, timeout=timeout
        ) as client:
            response = await client.post("/chat/completions", headers=self._headers(), json=body)
            response.raise_for_status()
            data = response.json()

        content = data["choices"][0]["message"]["content"]
        parsed = GrokStructuredResponse.model_validate_json(content)
        if parsed.agent != agent:
            raise ValueError("Grok response agent does not match the requested agent")
        return parsed
