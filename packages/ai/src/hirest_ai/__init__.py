"""Public interface for the Hirest AI Gateway package."""

from hirest_ai.config import GatewayConfig
from hirest_ai.contracts import (
    AIGatewayError,
    AIRequest,
    AIResponse,
    BudgetExceededError,
    EmbeddingResponse,
    LLMClient,
    ModelTier,
    ProviderError,
    RawCompletion,
    TextResponse,
    TokenUsage,
    ValidationRevisionExhaustedError,
)
from hirest_ai.gateway import AIGateway
from hirest_ai.policies import redact_sensitive_text, wrap_untrusted_text
from hirest_ai.prompts.registry import PromptRegistry, PromptTemplate

__all__ = [
    "AIGateway",
    "AIGatewayError",
    "AIRequest",
    "AIResponse",
    "BudgetExceededError",
    "EmbeddingResponse",
    "GatewayConfig",
    "LLMClient",
    "ModelTier",
    "PromptRegistry",
    "PromptTemplate",
    "ProviderError",
    "RawCompletion",
    "TextResponse",
    "TokenUsage",
    "ValidationRevisionExhaustedError",
    "redact_sensitive_text",
    "wrap_untrusted_text",
]
