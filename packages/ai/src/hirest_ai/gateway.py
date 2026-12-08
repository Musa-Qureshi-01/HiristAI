"""AIGateway facade: routing, structured validation, bounded revision, and budgets."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, TypeVar

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from hirest_ai.config import GatewayConfig
from hirest_ai.contracts import (
    AIRequest,
    AIResponse,
    EmbeddingResponse,
    LLMClient,
    ModelTier,
    RawCompletion,
    TextResponse,
    TokenUsage,
    ValidationRevisionExhaustedError,
)
from hirest_ai.litellm_adapter import LiteLLMAdapter
from hirest_ai.policies import enforce_budget
from hirest_ai.prompts.registry import PromptRegistry

T = TypeVar("T", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _strip_json_fences(raw: str) -> str:
    return _CODE_FENCE_RE.sub("", raw.strip())


def _structured_messages(
    prompt: str,
    system_prompt: str,
    response_schema: type[BaseModel],
) -> list[dict[str, str]]:
    schema_json = json.dumps(response_schema.model_json_schema(), indent=2)
    return [
        {
            "role": "system",
            "content": (
                f"{system_prompt}\n\n"
                "You MUST respond with a single valid JSON object matching this JSON Schema:\n"
                f"{schema_json}"
            ),
        },
        {"role": "user", "content": prompt},
    ]


def _append_revision_feedback(
    messages: list[dict[str, str]],
    raw_content: str,
    error: str,
) -> None:
    messages.append({"role": "assistant", "content": raw_content})
    messages.append(
        {
            "role": "user",
            "content": (
                f"Your previous JSON failed schema validation with this error:\n{error}\n"
                "Return ONLY corrected valid JSON matching the schema."
            ),
        }
    )


class AIGateway:
    """Workflow-first facade for all AI capabilities in Hirest AI."""

    def __init__(
        self,
        *,
        config: GatewayConfig | None = None,
        client: LLMClient | None = None,
        prompts: PromptRegistry | None = None,
    ) -> None:
        self.config = config or GatewayConfig()
        self.client: LLMClient = client or LiteLLMAdapter(num_retries=self.config.provider_retries)
        self.prompts = prompts or PromptRegistry.default()

    @classmethod
    def from_env(cls, env_file: str | None = ".env") -> AIGateway:
        """Load environment variables (e.g. GROQ_API_KEY) and build a configured gateway."""
        package_env = Path(__file__).resolve().parents[2] / ".env"
        if env_file:
            load_dotenv(env_file, override=False)
        if env_file == ".env" and package_env.is_file():
            load_dotenv(package_env, override=False)
        resolved_env = env_file
        if env_file == ".env" and not Path(env_file).is_file() and package_env.is_file():
            resolved_env = str(package_env)
        config = GatewayConfig(_env_file=resolved_env) if resolved_env else GatewayConfig()
        return cls(config=config)

    def _build_request(
        self,
        *,
        messages: list[dict[str, Any]],
        tier: ModelTier,
        temperature: float,
        max_tokens: int | None,
        json_mode: bool,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
    ) -> AIRequest:
        primary, fallbacks = self.config.resolve_models(tier)
        token_cap = min(max_tokens or self.config.max_tokens_per_call, self.config.max_tokens_per_call)
        return AIRequest(
            model=primary,
            fallbacks=fallbacks,
            messages=messages,
            temperature=temperature,
            max_tokens=token_cap,
            timeout_seconds=self.config.timeout_seconds,
            json_mode=json_mode,
            tools=tools,
            tool_choice=tool_choice,
        )

    def _check_budget(self, usage: TokenUsage) -> None:
        enforce_budget(
            usage,
            max_tokens=self.config.max_tokens_per_call,
            max_cost_usd=self.config.max_cost_usd_per_call,
            allow_unknown_cost=self.config.allow_unknown_cost,
            unknown_cost_token_cap=self.config.unknown_cost_token_cap,
        )

    def _try_parse_structured(
        self,
        *,
        raw: RawCompletion,
        response_schema: type[T],
        tier: ModelTier,
        attempt: int,
        total_usage: TokenUsage,
        total_latency_ms: float,
    ) -> AIResponse[T] | ValidationError:
        try:
            parsed = response_schema.model_validate_json(_strip_json_fences(raw.content))
            return AIResponse(
                data=parsed,
                model_used=raw.model_used,
                tier=tier,
                attempts=attempt,
                usage=total_usage,
                latency_ms=total_latency_ms,
            )
        except ValidationError as exc:
            return exc

    def run_text(
        self,
        *,
        prompt: str,
        system_prompt: str = "You are a precise assistant for Hirest AI.",
        tier: ModelTier = ModelTier.FAST,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> TextResponse:
        """Run a synchronous plain-text completion with tier routing and budget enforcement."""
        request = self._build_request(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            tier=tier,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=False,
        )
        raw = self.client.complete(request)
        self._check_budget(raw.usage)
        return TextResponse(
            text=raw.content,
            model_used=raw.model_used,
            tier=tier,
            usage=raw.usage,
            latency_ms=raw.latency_ms,
        )

    async def arun_text(
        self,
        *,
        prompt: str,
        system_prompt: str = "You are a precise assistant for Hirest AI.",
        tier: ModelTier = ModelTier.FAST,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> TextResponse:
        """Run an asynchronous plain-text completion with tier routing and budget enforcement."""
        request = self._build_request(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            tier=tier,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=False,
        )
        raw = await self.client.acomplete(request)
        self._check_budget(raw.usage)
        return TextResponse(
            text=raw.content,
            model_used=raw.model_used,
            tier=tier,
            usage=raw.usage,
            latency_ms=raw.latency_ms,
        )

    def run_structured(
        self,
        *,
        prompt: str,
        response_schema: type[T],
        system_prompt: str = "Return strictly valid JSON matching the requested schema.",
        tier: ModelTier = ModelTier.FAST,
        temperature: float = 0.1,
        max_tokens: int | None = None,
    ) -> AIResponse[T]:
        """Run a synchronous structured completion with Pydantic validation and bounded retries."""
        messages = _structured_messages(prompt, system_prompt, response_schema)
        total_usage = TokenUsage()
        total_latency_ms = 0.0
        last_error = ""
        max_attempts = 1 + self.config.max_revisions

        for attempt in range(1, max_attempts + 1):
            request = self._build_request(
                messages=messages,
                tier=tier,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=True,
            )
            raw = self.client.complete(request)
            total_usage = total_usage + raw.usage
            total_latency_ms += raw.latency_ms
            self._check_budget(total_usage)

            outcome = self._try_parse_structured(
                raw=raw,
                response_schema=response_schema,
                tier=tier,
                attempt=attempt,
                total_usage=total_usage,
                total_latency_ms=total_latency_ms,
            )
            if isinstance(outcome, AIResponse):
                return outcome
            last_error = str(outcome)
            if attempt < max_attempts:
                _append_revision_feedback(messages, raw.content, last_error)

        raise ValidationRevisionExhaustedError(
            f"Failed {response_schema.__name__} validation after {max_attempts} attempts: {last_error}"
        )

    async def arun_structured(
        self,
        *,
        prompt: str,
        response_schema: type[T],
        system_prompt: str = "Return strictly valid JSON matching the requested schema.",
        tier: ModelTier = ModelTier.FAST,
        temperature: float = 0.1,
        max_tokens: int | None = None,
    ) -> AIResponse[T]:
        """Run an asynchronous structured completion with Pydantic validation and bounded retries."""
        messages = _structured_messages(prompt, system_prompt, response_schema)
        total_usage = TokenUsage()
        total_latency_ms = 0.0
        last_error = ""
        max_attempts = 1 + self.config.max_revisions

        for attempt in range(1, max_attempts + 1):
            request = self._build_request(
                messages=messages,
                tier=tier,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=True,
            )
            raw = await self.client.acomplete(request)
            total_usage = total_usage + raw.usage
            total_latency_ms += raw.latency_ms
            self._check_budget(total_usage)

            outcome = self._try_parse_structured(
                raw=raw,
                response_schema=response_schema,
                tier=tier,
                attempt=attempt,
                total_usage=total_usage,
                total_latency_ms=total_latency_ms,
            )
            if isinstance(outcome, AIResponse):
                return outcome
            last_error = str(outcome)
            if attempt < max_attempts:
                _append_revision_feedback(messages, raw.content, last_error)

        raise ValidationRevisionExhaustedError(
            f"Failed {response_schema.__name__} validation after {max_attempts} attempts: {last_error}"
        )

    def run_tools_turn(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tier: ModelTier = ModelTier.STANDARD,
        tool_choice: str | dict[str, Any] | None = "auto",
        temperature: float = 0.1,
        max_tokens: int | None = None,
    ) -> RawCompletion:
        """Run a single synchronous tool-calling turn with budget enforcement."""
        request = self._build_request(
            messages=messages,
            tier=tier,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=False,
            tools=tools,
            tool_choice=tool_choice,
        )
        raw = self.client.complete(request)
        self._check_budget(raw.usage)
        return raw

    async def arun_tools_turn(
        self,
        *,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tier: ModelTier = ModelTier.STANDARD,
        tool_choice: str | dict[str, Any] | None = "auto",
        temperature: float = 0.1,
        max_tokens: int | None = None,
    ) -> RawCompletion:
        """Run a single asynchronous tool-calling turn with budget enforcement."""
        request = self._build_request(
            messages=messages,
            tier=tier,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=False,
            tools=tools,
            tool_choice=tool_choice,
        )
        raw = await self.client.acomplete(request)
        self._check_budget(raw.usage)
        return raw

    def run_prompt(
        self,
        *,
        prompt_id: str,
        version: str,
        variables: dict[str, Any],
        response_schema: type[T],
        tier: ModelTier | None = None,
    ) -> AIResponse[T]:
        """Render a versioned prompt from PromptRegistry and execute run_structured."""
        template = self.prompts.get(prompt_id, version)
        return self.run_structured(
            prompt=template.render(**variables),
            system_prompt=template.system_prompt,
            response_schema=response_schema,
            tier=tier or ModelTier(template.recommended_tier),
        )

    async def arun_prompt(
        self,
        *,
        prompt_id: str,
        version: str,
        variables: dict[str, Any],
        response_schema: type[T],
        tier: ModelTier | None = None,
    ) -> AIResponse[T]:
        """Render a versioned prompt from PromptRegistry and execute arun_structured."""
        template = self.prompts.get(prompt_id, version)
        return await self.arun_structured(
            prompt=template.render(**variables),
            system_prompt=template.system_prompt,
            response_schema=response_schema,
            tier=tier or ModelTier(template.recommended_tier),
        )

    def embed(self, texts: list[str], *, model: str | None = None) -> EmbeddingResponse:
        """Generate vector embeddings using the configured embedding model."""
        if not texts:
            return EmbeddingResponse(vectors=[], model_used=model or self.config.embedding_model, dimensions=0)
        chosen = model or self.config.embedding_model
        res = self.client.embed(texts, model=chosen, timeout_seconds=self.config.timeout_seconds)
        self._check_budget(res.usage)
        return res

    async def aembed(self, texts: list[str], *, model: str | None = None) -> EmbeddingResponse:
        """Asynchronously generate vector embeddings using the configured embedding model."""
        if not texts:
            return EmbeddingResponse(vectors=[], model_used=model or self.config.embedding_model, dimensions=0)
        chosen = model or self.config.embedding_model
        res = await self.client.aembed(texts, model=chosen, timeout_seconds=self.config.timeout_seconds)
        self._check_budget(res.usage)
        return res
