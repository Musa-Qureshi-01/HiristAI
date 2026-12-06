"""Typed contracts, protocols, and exceptions for the Hirest AI Gateway."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, Field


class ModelTier(StrEnum):
    """Logical capability tiers routed to concrete provider models."""

    FAST = "fast"
    STANDARD = "standard"
    STRONG = "strong"


class TokenUsage(BaseModel):
    """Token and cost accounting for a single AI execution (`None` = unknown pricing)."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float | None = None

    def __add__(self, other: TokenUsage) -> TokenUsage:
        if self.total_tokens == 0 and self.estimated_cost_usd is None:
            combined_cost = other.estimated_cost_usd
        elif other.total_tokens == 0 and other.estimated_cost_usd is None:
            combined_cost = self.estimated_cost_usd
        elif self.estimated_cost_usd is not None and other.estimated_cost_usd is not None:
            combined_cost = self.estimated_cost_usd + other.estimated_cost_usd
        else:
            combined_cost = None
        return TokenUsage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
            estimated_cost_usd=combined_cost,
        )


class ToolCall(BaseModel):
    """Normalized tool/function call emitted by an LLM provider."""

    id: str
    name: str
    arguments_json: str = "{}"


class AIRequest(BaseModel):
    """Provider-agnostic request sent to an LLMClient adapter."""

    model: str
    fallbacks: list[str] = Field(default_factory=list)
    messages: list[dict[str, Any]]
    temperature: float = 0.1
    max_tokens: int = 1024
    timeout_seconds: float = 30.0
    json_mode: bool = False
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None


class RawCompletion(BaseModel):
    """Raw normalized completion returned by an LLMClient adapter."""

    content: str
    model_used: str
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0
    tool_calls: list[ToolCall] = Field(default_factory=list)
    finish_reason: str | None = None


class AIResponse[T: BaseModel](BaseModel):
    """Validated domain response returned by AIGateway."""

    data: T
    model_used: str
    tier: ModelTier
    attempts: int = 1
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0


class TextResponse(BaseModel):
    """Unstructured text response returned by AIGateway."""

    text: str
    model_used: str
    tier: ModelTier
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0


class EmbeddingResponse(BaseModel):
    """Vector embedding response returned by AIGateway."""

    vectors: list[list[float]]
    model_used: str
    dimensions: int
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0


class AIGatewayError(Exception):
    """Base exception for all AI Gateway failures."""


class ProviderError(AIGatewayError):
    """Raised when the underlying LLM provider fails after retries/fallbacks."""


class RateLimitError(ProviderError):
    """Raised when the LLM provider throttles requests (HTTP 429)."""

    def __init__(self, message: str, *, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class BudgetExceededError(AIGatewayError):
    """Raised when a request or response exceeds configured token or cost caps."""


class ValidationRevisionExhaustedError(AIGatewayError):
    """Raised when structured output fails Pydantic validation after max_revisions."""


class LLMClient(Protocol):
    """Port implemented by concrete LLM adapters (e.g. LiteLLMAdapter)."""

    def complete(self, request: AIRequest) -> RawCompletion:
        """Execute a synchronous completion request."""
        ...

    async def acomplete(self, request: AIRequest) -> RawCompletion:
        """Execute an asynchronous completion request."""
        ...

    def embed(self, texts: list[str], *, model: str, timeout_seconds: float = 30.0) -> EmbeddingResponse:
        """Generate embedding vectors for a batch of texts."""
        ...

    async def aembed(
        self, texts: list[str], *, model: str, timeout_seconds: float = 30.0
    ) -> EmbeddingResponse:
        """Asynchronously generate embedding vectors for a batch of texts."""
        ...
