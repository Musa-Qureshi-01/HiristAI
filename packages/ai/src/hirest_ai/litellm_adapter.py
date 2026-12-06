"""LiteLLM adapter — the ONLY module allowed to import litellm."""

from __future__ import annotations

import logging
import time
from typing import Any

import litellm

from hirest_ai.contracts import (
    AIRequest,
    EmbeddingResponse,
    LLMClient,
    ProviderError,
    RawCompletion,
    TokenUsage,
)
from hirest_ai.policies import redact_sensitive_text

logger = logging.getLogger(__name__)

# Keep LiteLLM quiet and disable background telemetry in worker/API processes.
litellm.suppress_debug_info = True
litellm.telemetry = False


class LiteLLMAdapter(LLMClient):
    """Concrete LLMClient backed by the open-source LiteLLM Python SDK."""

    def __init__(self, *, num_retries: int = 1) -> None:
        self._num_retries = num_retries

    def complete(self, request: AIRequest) -> RawCompletion:
        """Run a synchronous LiteLLM completion with fallback routing."""
        started = time.perf_counter()
        kwargs = self._build_kwargs(request)
        try:
            response = litellm.completion(**kwargs)
        except Exception as exc:
            safe_msg = redact_sensitive_text(str(exc))
            logger.warning("LiteLLM completion failed for %s: %s", request.model, safe_msg)
            raise ProviderError(f"LiteLLM completion failed: {safe_msg}") from exc
        return self._parse_response(response, request.model, started)

    async def acomplete(self, request: AIRequest) -> RawCompletion:
        """Run an asynchronous LiteLLM completion with fallback routing."""
        started = time.perf_counter()
        kwargs = self._build_kwargs(request)
        try:
            response = await litellm.acompletion(**kwargs)
        except Exception as exc:
            safe_msg = redact_sensitive_text(str(exc))
            logger.warning("LiteLLM acompletion failed for %s: %s", request.model, safe_msg)
            raise ProviderError(f"LiteLLM acompletion failed: {safe_msg}") from exc
        return self._parse_response(response, request.model, started)

    def _build_kwargs(self, request: AIRequest) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": request.messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "timeout": request.timeout_seconds,
            "num_retries": self._num_retries,
        }
        if request.fallbacks:
            kwargs["fallbacks"] = request.fallbacks
        if request.json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        return kwargs

    def _parse_response(
        self,
        response: Any,
        requested_model: str,
        started: float,
    ) -> RawCompletion:
        latency_ms = (time.perf_counter() - started) * 1000.0
        content = response.choices[0].message.content or ""
        model_used = getattr(response, "model", None) or requested_model

        raw_usage = getattr(response, "usage", None)
        prompt_tokens = int(getattr(raw_usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(raw_usage, "completion_tokens", 0) or 0)
        total_tokens = int(getattr(raw_usage, "total_tokens", 0) or (prompt_tokens + completion_tokens))

        try:
            cost_usd = float(litellm.completion_cost(completion_response=response) or 0.0)
        except (ValueError, TypeError, KeyError):
            cost_usd = 0.0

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
