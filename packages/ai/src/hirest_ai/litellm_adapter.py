"""LiteLLM adapter — the ONLY module allowed to import litellm."""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import litellm

from hirest_ai.contracts import (
    AIRequest,
    EmbeddingResponse,
    LLMClient,
    ProviderError,
    RateLimitError,
    RawCompletion,
    TokenUsage,
    ToolCall,
)
from hirest_ai.policies import redact_sensitive_text

logger = logging.getLogger(__name__)

# Keep LiteLLM quiet and disable background telemetry in worker/API processes.
litellm.suppress_debug_info = True
litellm.telemetry = False


_RETRY_IN_RE = re.compile(r"try again in\s+([0-9]+(?:\.[0-9]+)?)\s*(ms|s)\b", re.IGNORECASE)


def _extract_retry_after_seconds(exc: Exception) -> float | None:
    """Extract Retry-After delay in seconds from LiteLLM/HTTP exception headers or message."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers:
        ms = headers.get("retry-after-ms") or headers.get("Retry-After-Ms")
        if ms is not None:
            try:
                return max(0.0, float(ms) / 1000.0)
            except (TypeError, ValueError):
                pass
        sec = headers.get("retry-after") or headers.get("Retry-After")
        if sec is not None:
            try:
                return max(0.0, float(sec))
            except (TypeError, ValueError):
                pass
    match = _RETRY_IN_RE.search(str(exc))
    if match:
        val = float(match.group(1))
        unit = match.group(2).lower()
        return max(0.0, val / 1000.0 if unit == "ms" else val + 0.5)
    return None


def supports_tool_calling(model: str) -> bool:
    """Check whether the configured LiteLLM model supports OpenAI-style tool calling."""
    try:
        return bool(litellm.supports_function_calling(model=model))
    except Exception:
        return False


class LiteLLMAdapter(LLMClient):
    """Concrete LLMClient backed by the open-source LiteLLM Python SDK."""

    def __init__(self, *, num_retries: int = 1, log_error_details: bool = True) -> None:
        self._num_retries = num_retries
        self._log_error_details = log_error_details

    def complete(self, request: AIRequest) -> RawCompletion:
        """Run a synchronous LiteLLM completion with deterministic fallback routing."""
        started = time.perf_counter()
        models = [request.model, *request.fallbacks]
        last_exc: Exception | None = None
        for idx, model_name in enumerate(models):
            kwargs = self._build_kwargs(request, model_override=model_name)
            try:
                response = litellm.completion(**kwargs)
                return self._parse_response(response, model_name, started)
            except litellm.RateLimitError as exc:
                safe_msg = redact_sensitive_text(str(exc))
                logger.warning("LiteLLM rate limited on %s: %s", model_name, safe_msg)
                last_exc = RateLimitError(
                    f"LiteLLM rate limited: {safe_msg}",
                    retry_after_seconds=_extract_retry_after_seconds(exc),
                )
                if idx == len(models) - 1:
                    raise last_exc from exc
            except Exception as exc:
                safe_msg = redact_sensitive_text(str(exc))
                logger.warning("LiteLLM completion failed for %s: %s", model_name, safe_msg)
                last_exc = ProviderError(f"LiteLLM completion failed: {safe_msg}")
                if idx == len(models) - 1:
                    raise last_exc from exc
        assert last_exc is not None
        raise last_exc

    async def acomplete(self, request: AIRequest) -> RawCompletion:
        """Run an asynchronous LiteLLM completion with deterministic fallback routing."""
        started = time.perf_counter()
        models = [request.model, *request.fallbacks]
        last_exc: Exception | None = None
        for idx, model_name in enumerate(models):
            kwargs = self._build_kwargs(request, model_override=model_name)
            try:
                response = await litellm.acompletion(**kwargs)
                return self._parse_response(response, model_name, started)
            except litellm.RateLimitError as exc:
                safe_msg = redact_sensitive_text(str(exc)) if self._log_error_details else type(exc).__name__
                logger.warning("LiteLLM async rate limited on %s: %s", model_name, safe_msg)
                last_exc = RateLimitError(
                    f"LiteLLM async rate limited: {safe_msg}",
                    retry_after_seconds=_extract_retry_after_seconds(exc),
                )
                if idx == len(models) - 1:
                    raise last_exc from exc
            except Exception as exc:
                safe_msg = redact_sensitive_text(str(exc)) if self._log_error_details else type(exc).__name__
                logger.warning("LiteLLM acompletion failed for %s: %s", model_name, safe_msg)
                last_exc = ProviderError(f"LiteLLM acompletion failed: {safe_msg}")
                if idx == len(models) - 1:
                    raise last_exc from exc
        assert last_exc is not None
        raise last_exc

    def _build_kwargs(self, request: AIRequest, *, model_override: str | None = None) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": model_override or request.model,
            "messages": request.messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "timeout": request.timeout_seconds,
            "num_retries": self._num_retries,
        }
        if request.json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        if request.tools:
            kwargs["tools"] = request.tools
        if request.tool_choice is not None:
            kwargs["tool_choice"] = request.tool_choice
        return kwargs

    def _parse_response(
        self,
        response: Any,
        requested_model: str,
        started: float,
    ) -> RawCompletion:
        latency_ms = (time.perf_counter() - started) * 1000.0
        choice = response.choices[0]
        message = choice.message
        content = getattr(message, "content", None) or ""
        finish_reason = getattr(choice, "finish_reason", None)
        model_used = getattr(response, "model", None) or requested_model

        raw_tool_calls = getattr(message, "tool_calls", None) or []
        parsed_tool_calls: list[ToolCall] = []
        for idx, tc in enumerate(raw_tool_calls):
            fn = getattr(tc, "function", None)
            if fn is None and isinstance(tc, dict):
                fn = tc.get("function", {})
                tc_id = tc.get("id") or f"call_{idx}"
                tc_name = fn.get("name", "")
                tc_args = fn.get("arguments", "{}")
            else:
                tc_id = getattr(tc, "id", None) or f"call_{idx}"
                tc_name = getattr(fn, "name", "") if fn else ""
                tc_args = getattr(fn, "arguments", "{}") if fn else "{}"
            parsed_tool_calls.append(
                ToolCall(id=str(tc_id), name=str(tc_name), arguments_json=str(tc_args or "{}"))
            )

        raw_usage = getattr(response, "usage", None)
        prompt_tokens = int(getattr(raw_usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(raw_usage, "completion_tokens", 0) or 0)
        total_tokens = int(getattr(raw_usage, "total_tokens", 0) or (prompt_tokens + completion_tokens))

        cost_usd: float | None
        try:
            raw_cost = litellm.completion_cost(completion_response=response)
            cost_usd = float(raw_cost) if raw_cost is not None else None
        except Exception:
            cost_usd = None

        return RawCompletion(
            content=content,
            model_used=model_used,
            usage=TokenUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                estimated_cost_usd=cost_usd,
            ),
            latency_ms=latency_ms,
            tool_calls=parsed_tool_calls,
            finish_reason=finish_reason,
        )

    def embed(
        self,
        texts: list[str],
        *,
        model: str,
        timeout_seconds: float = 30.0,
    ) -> EmbeddingResponse:
        started = time.perf_counter()
        try:
            response = litellm.embedding(model=model, input=texts, timeout=timeout_seconds)
        except Exception as exc:
            safe_msg = redact_sensitive_text(str(exc))
            logger.warning("LiteLLM embedding failed for %s: %s", model, safe_msg)
            raise ProviderError(f"LiteLLM embedding failed: {safe_msg}") from exc
        return self._parse_embedding(response, model, started)

    async def aembed(
        self,
        texts: list[str],
        *,
        model: str,
        timeout_seconds: float = 30.0,
    ) -> EmbeddingResponse:
        started = time.perf_counter()
        try:
            response = await litellm.aembedding(model=model, input=texts, timeout=timeout_seconds)
        except Exception as exc:
            safe_msg = redact_sensitive_text(str(exc))
            logger.warning("LiteLLM aembedding failed for %s: %s", model, safe_msg)
            raise ProviderError(f"LiteLLM aembedding failed: {safe_msg}") from exc
        return self._parse_embedding(response, model, started)

    def _parse_embedding(
        self,
        response: Any,
        requested_model: str,
        started: float,
    ) -> EmbeddingResponse:
        latency_ms = (time.perf_counter() - started) * 1000.0
        vectors = [list(item["embedding"]) for item in response.data]
        dims = len(vectors[0]) if vectors else 0
        raw_usage = getattr(response, "usage", None)
        prompt_tokens = int(getattr(raw_usage, "prompt_tokens", 0) or 0)
        total_tokens = int(getattr(raw_usage, "total_tokens", prompt_tokens) or prompt_tokens)
        return EmbeddingResponse(
            vectors=vectors,
            model_used=getattr(response, "model", None) or requested_model,
            dimensions=dims,
            usage=TokenUsage(prompt_tokens=prompt_tokens, total_tokens=total_tokens),
            latency_ms=latency_ms,
        )
