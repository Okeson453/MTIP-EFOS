"""Official xAI Grok client with retries, fallback, tools, and schema checks.

This client never fabricates model output. Missing keys, timeouts, invalid JSON,
and schema failures raise. Callers must suspend trade proposals rather than
invent agent decisions.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from mtip.config import Settings
from mtip.core.errors import ConfigurationError, SigningIsolationError
from mtip.events.retry import retry_async
from mtip.integrations.grok.sanitize import wrap_untrusted_payload
from mtip.integrations.grok.schemas import GrokCallResult, GrokStructuredResponse, GrokUsage
from mtip.logging import get_logger
from mtip.security.signing import FORBIDDEN_SECRET_MARKERS

logger = get_logger(__name__)

ToolHandler = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]

RETRYABLE_STATUS = frozenset({408, 409, 429, 500, 502, 503, 504})


class GrokUnavailableError(ConfigurationError):
    def __init__(self, message: str) -> None:
        super().__init__(message)


class GrokResponseError(ValueError):
    """Raised when xAI returns a payload that cannot be trusted as a decision."""


class GrokClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._lock = asyncio.Lock()
        self._last_call_at = 0.0

    @property
    def configured(self) -> bool:
        return self._settings.grok_configured

    def _headers(self) -> dict[str, str]:
        if not self._settings.xai_api_key:
            raise GrokUnavailableError("MTIP_XAI_API_KEY is not configured")
        return {
            "Authorization": f"Bearer {self._settings.xai_api_key.get_secret_value()}",
            "Content-Type": "application/json",
        }

    def reject_secret_material(self, payload: dict[str, Any]) -> None:
        lowered = {str(key).lower() for key in payload}
        for marker in FORBIDDEN_SECRET_MARKERS:
            if marker in lowered:
                raise SigningIsolationError("Grok payloads must never include key material")
        encoded = json.dumps(payload, default=str).lower()
        for marker in FORBIDDEN_SECRET_MARKERS:
            if marker in encoded:
                raise SigningIsolationError("Grok payloads must never include key material")

    def estimate_cost(
        self,
        *,
        prompt_tokens: int | None,
        completion_tokens: int | None,
    ) -> Decimal | None:
        if prompt_tokens is None or completion_tokens is None:
            return None
        input_rate = self._settings.xai_input_cost_per_million
        output_rate = self._settings.xai_output_cost_per_million
        if input_rate is None or output_rate is None:
            return None
        million = Decimal("1000000")
        return (Decimal(prompt_tokens) * input_rate / million) + (
            Decimal(completion_tokens) * output_rate / million
        )

    async def complete_structured(
        self,
        *,
        agent: str,
        system_prompt: str,
        user_payload: dict[str, Any],
        model: str | None = None,
    ) -> GrokStructuredResponse:
        result = await self.complete_agent(
            agent=agent,
            system_prompt=system_prompt,
            user_payload=user_payload,
            schema=GrokStructuredResponse,
            model=model,
        )
        parsed = GrokStructuredResponse.model_validate(result.payload)
        if parsed.agent != agent:
            raise GrokResponseError("Grok response agent does not match the requested agent")
        return parsed

    async def complete_agent(
        self,
        *,
        agent: str,
        system_prompt: str,
        user_payload: dict[str, Any],
        schema: type[BaseModel],
        model: str | None = None,
        fallback_model: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_handler: ToolHandler | None = None,
    ) -> GrokCallResult:
        self.reject_secret_material(user_payload)
        if not self.configured:
            raise GrokUnavailableError("Grok is unavailable: API key is not configured")

        primary = model or self._settings.xai_reasoning_model
        fallback = fallback_model or self._settings.xai_fallback_model
        try:
            return await self._complete_with_model(
                agent=agent,
                system_prompt=system_prompt,
                user_payload=user_payload,
                schema=schema,
                model=primary,
                fallback_used=False,
                tools=tools,
                tool_handler=tool_handler,
            )
        except (GrokUnavailableError, GrokResponseError, httpx.HTTPError, TimeoutError) as exc:
            if not fallback or fallback == primary:
                raise
            logger.warning(
                "grok_model_fallback",
                agent=agent,
                primary=primary,
                fallback=fallback,
                error=str(exc),
            )
            return await self._complete_with_model(
                agent=agent,
                system_prompt=system_prompt,
                user_payload=user_payload,
                schema=schema,
                model=fallback,
                fallback_used=True,
                tools=tools,
                tool_handler=tool_handler,
            )

    async def _complete_with_model(
        self,
        *,
        agent: str,
        system_prompt: str,
        user_payload: dict[str, Any],
        schema: type[BaseModel],
        model: str,
        fallback_used: bool,
        tools: list[dict[str, Any]] | None,
        tool_handler: ToolHandler | None,
    ) -> GrokCallResult:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": wrap_untrusted_payload(user_payload)},
        ]
        tool_calls = 0
        usage = GrokUsage(model=model, fallback_model_used=fallback_used)
        content = ""
        for _round in range(3):
            data = await self._post_chat(
                model=model,
                messages=messages,
                schema=schema,
                tools=tools if tool_handler is not None else None,
            )
            usage = _merge_usage(usage, data, model=model, fallback_used=fallback_used)
            choice = (data.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            requested_tools = message.get("tool_calls") or []
            if requested_tools and tool_handler is not None:
                messages.append(
                    {
                        "role": "assistant",
                        "content": message.get("content"),
                        "tool_calls": requested_tools,
                    }
                )
                for call in requested_tools:
                    tool_calls += 1
                    function = call.get("function") or {}
                    name = str(function.get("name") or "")
                    raw_args = function.get("arguments") or "{}"
                    try:
                        args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                    except json.JSONDecodeError as exc:
                        raise GrokResponseError("Grok tool arguments were not valid JSON") from exc
                    result = await tool_handler(name, args)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.get("id"),
                            "content": json.dumps(result, default=str),
                        }
                    )
                continue
            raw_content = message.get("content")
            if not isinstance(raw_content, str) or not raw_content.strip():
                raise GrokResponseError("Grok returned an empty structured response")
            content = raw_content
            break
        else:
            raise GrokResponseError("Grok tool loop exceeded the allowed rounds")

        try:
            parsed = schema.model_validate_json(content)
        except ValidationError as exc:
            raise GrokResponseError("Grok response failed schema validation") from exc
        payload = parsed.model_dump(mode="json")
        if payload.get("agent") != agent:
            raise GrokResponseError("Grok response agent does not match the requested agent")
        usage.tool_calls = tool_calls
        usage.cost_usd = self.estimate_cost(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
        )
        return GrokCallResult(payload=payload, usage=usage, raw_content=content)

    async def _post_chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        schema: type[BaseModel],
        tools: list[dict[str, Any]] | None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "strict": True,
                    "schema": _strict_schema(schema),
                },
            },
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        async def _send() -> dict[str, Any]:
            await self._respect_rate_limit()
            timeout = httpx.Timeout(self._settings.xai_timeout_seconds)
            async with httpx.AsyncClient(
                base_url=self._settings.xai_base_url, timeout=timeout
            ) as client:
                response = await client.post(
                    "/chat/completions", headers=self._headers(), json=body
                )
                if response.status_code in RETRYABLE_STATUS:
                    raise httpx.HTTPStatusError(
                        f"xAI retryable status {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                if response.status_code == 400 and body["response_format"]["type"] == "json_schema":
                    body["response_format"] = {"type": "json_object"}
                    response = await client.post(
                        "/chat/completions", headers=self._headers(), json=body
                    )
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise GrokResponseError("xAI response was not a JSON object")
                return data

        try:
            return await retry_async(
                _send,
                max_retries=self._settings.xai_max_retries,
                base_ms=self._settings.xai_retry_base_ms,
                retry_on=(httpx.HTTPError, TimeoutError, OSError),
            )
        except httpx.HTTPError as exc:
            raise GrokUnavailableError(f"xAI API unavailable: {exc}") from exc

    async def _respect_rate_limit(self) -> None:
        interval = max(self._settings.xai_min_interval_ms, 0) / 1000.0
        async with self._lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            wait_for = interval - (now - self._last_call_at)
            if wait_for > 0:
                await asyncio.sleep(wait_for)
            self._last_call_at = loop.time()


def _strict_schema(schema: type[BaseModel]) -> dict[str, Any]:
    raw = schema.model_json_schema()
    raw.pop("title", None)
    return raw


def _merge_usage(
    current: GrokUsage,
    data: dict[str, Any],
    *,
    model: str,
    fallback_used: bool,
) -> GrokUsage:
    usage = data.get("usage") or {}
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    total = usage.get("total_tokens")
    prompt_tokens = int(prompt) if isinstance(prompt, int) else current.prompt_tokens
    completion_tokens = (
        int(completion) if isinstance(completion, int) else current.completion_tokens
    )
    if isinstance(prompt, int) and current.prompt_tokens:
        prompt_tokens = current.prompt_tokens + prompt
    if isinstance(completion, int) and current.completion_tokens:
        completion_tokens = current.completion_tokens + completion
    total_tokens = int(total) if isinstance(total, int) else current.total_tokens
    if prompt_tokens is not None and completion_tokens is not None:
        total_tokens = prompt_tokens + completion_tokens
    request_id = data.get("id")
    return GrokUsage(
        model=str(data.get("model") or model),
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        request_id=str(request_id) if request_id else current.request_id,
        fallback_model_used=fallback_used,
        tool_calls=current.tool_calls,
    )
