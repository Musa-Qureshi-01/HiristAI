"""Configuration for the Hirest AI Gateway."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from hirest_ai.contracts import ModelTier


class GatewayConfig(BaseSettings):
    """Environment-backed configuration for model routing, budgets, and retries."""

    model_config = SettingsConfigDict(
        env_prefix="HIREST_AI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    fast_model: str = "groq/openai/gpt-oss-20b"
    standard_model: str = "groq/qwen/qwen3.8-27b"
    strong_model: str = "groq/openai/gpt-oss-120b"
    embedding_model: str = "gemini/gemini-embedding-001"

    fast_fallbacks: list[str] = Field(default_factory=lambda: ["groq/qwen/qwen3.8-27b"])
    standard_fallbacks: list[str] = Field(default_factory=lambda: ["groq/openai/gpt-oss-20b"])
    strong_fallbacks: list[str] = Field(default_factory=lambda: ["groq/qwen/qwen3.8-27b"])

    timeout_seconds: float = 30.0
    provider_retries: int = Field(default=1, ge=0, le=3)
    max_revisions: int = Field(default=2, ge=0, le=2)

    max_tokens_per_call: int = Field(default=16384, ge=1)
    max_cost_usd_per_call: float = Field(default=0.25, ge=0.0)
    allow_unknown_cost: bool = True
    unknown_cost_token_cap: int = Field(default=8192, ge=1)

    def resolve_models(self, tier: ModelTier) -> tuple[str, list[str]]:
        """Return (primary_model, fallback_models) for the requested tier."""
        routes: dict[ModelTier, tuple[str, list[str]]] = {
            ModelTier.FAST: (self.fast_model, self.fast_fallbacks),
            ModelTier.STANDARD: (self.standard_model, self.standard_fallbacks),
            ModelTier.STRONG: (self.strong_model, self.strong_fallbacks),
        }
        primary, fallbacks = routes[tier]
        return primary, list(fallbacks)
