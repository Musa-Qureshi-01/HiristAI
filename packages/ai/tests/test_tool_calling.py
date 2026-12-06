"""Unit tests for multi-turn tool-calling and LiteLLM exception mapping in hirest_ai."""

from __future__ import annotations

from types import SimpleNamespace

import litellm
import pytest

from hirest_ai import (
    AIGateway,
    AIRequest,
    BudgetExceededError,
    GatewayConfig,
    ModelTier,
    RateLimitError,
    RawCompletion,
    TokenUsage,
    ToolCall,
)
from hirest_ai.litellm_adapter import LiteLLMAdapter, _extract_retry_after_seconds


class _FakeToolLLM:
    def __init__(self) -> None:
        self.requests: list[AIRequest] = []

    def complete(self, request: AIRequest) -> RawCompletion:
        self.requests.append(request)
        return RawCompletion(
            content="",
            model_used=request.model,
            usage=TokenUsage(prompt_tokens=20, completion_tokens=15, total_tokens=35, estimated_cost_usd=0.001),
            tool_calls=[
                ToolCall(id="call_1", name="browser_fill", arguments_json='{"selector": "#name", "value": "Ada"}')
            ],
            finish_reason="tool_calls",
        )

    async def acomplete(self, request: AIRequest) -> RawCompletion:
        return self.complete(request)

    def embed(self, texts, *, model, timeout_seconds=30.0):
        raise NotImplementedError

    async def aembed(self, texts, *, model, timeout_seconds=30.0):
        raise NotImplementedError


def test_gateway_run_tools_turn_passes_tools_and_enforces_budget():
    fake = _FakeToolLLM()
    gw = AIGateway(config=GatewayConfig(max_tokens_per_call=100), client=fake)
    tools = [
        {
            "type": "function",
            "function": {
                "name": "browser_fill",
                "description": "Fill field",
                "parameters": {"type": "object", "properties": {"selector": {"type": "string"}}},
            },
        }
    ]
    res = gw.run_tools_turn(
        messages=[{"role": "user", "content": "Fill form"}],
        tools=tools,
        tier=ModelTier.STANDARD,
    )
    assert len(res.tool_calls) == 1
    assert res.tool_calls[0].name == "browser_fill"
    assert fake.requests[0].tools == tools
    assert fake.requests[0].tool_choice == "auto"


def test_gateway_run_tools_turn_budget_exceeded():
    fake = _FakeToolLLM()
    gw = AIGateway(config=GatewayConfig(max_tokens_per_call=10), client=fake)
    with pytest.raises(BudgetExceededError):
        gw.run_tools_turn(messages=[{"role": "user", "content": "hi"}], tools=[])


def test_litellm_adapter_parses_tool_calls():
    adapter = LiteLLMAdapter(num_retries=0)
    fake_resp = SimpleNamespace(
        model="groq/qwen/qwen3.8-27b",
        choices=[
            SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(
                    content=None,
                    tool_calls=[
                        SimpleNamespace(
                            id="tc_99",
                            function=SimpleNamespace(name="finish_form", arguments='{"status": "ready"}'),
                        )
                    ],
                ),
            )
        ],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
    )
    parsed = adapter._parse_response(fake_resp, "groq/qwen/qwen3.8-27b", 0.0)
    assert parsed.finish_reason == "tool_calls"
    assert parsed.tool_calls == [
        ToolCall(id="tc_99", name="finish_form", arguments_json='{"status": "ready"}')
    ]


def test_extract_retry_after_and_rate_limit_mapping(monkeypatch):
    exc = litellm.RateLimitError(
        message="429 too many requests",
        llm_provider="groq",
        model="groq/qwen/qwen3.8-27b",
    )
    exc.response = SimpleNamespace(headers={"retry-after-ms": "2500"})
    assert _extract_retry_after_seconds(exc) == 2.5

    def _raise_rl(**_kw):
        raise exc

    monkeypatch.setattr(litellm, "completion", _raise_rl)
    adapter = LiteLLMAdapter(num_retries=0)
    with pytest.raises(RateLimitError) as caught:
        adapter.complete(AIRequest(model="groq/qwen/qwen3.8-27b", messages=[{"role": "user", "content": "x"}]))
    assert caught.value.retry_after_seconds == 2.5


def test_unknown_cost_reports_none_and_enforces_failsafe_budget(monkeypatch):
    from hirest_ai.policies import enforce_budget

    monkeypatch.setattr(litellm, "completion_cost", lambda **_kw: (_ for _ in ()).throw(ValueError("unmapped")))
    adapter = LiteLLMAdapter(num_retries=0)
    fake_resp = SimpleNamespace(
        model="groq/qwen/qwen3.8-27b",
        choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="ok", tool_calls=None))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
    )
    parsed = adapter._parse_response(fake_resp, "groq/qwen/qwen3.8-27b", 0.0)
    assert parsed.usage.estimated_cost_usd is None

    combined = TokenUsage(total_tokens=10, estimated_cost_usd=0.01) + parsed.usage
    assert combined.estimated_cost_usd is None

    with pytest.raises(BudgetExceededError):
        enforce_budget(parsed.usage, max_tokens=100, max_cost_usd=0.25, allow_unknown_cost=False)

    with pytest.raises(BudgetExceededError):
        enforce_budget(
            TokenUsage(total_tokens=500, estimated_cost_usd=None),
            max_tokens=1000,
            max_cost_usd=0.25,
            allow_unknown_cost=True,
            unknown_cost_token_cap=200,
        )
