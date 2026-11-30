# `packages/ai` — Hirest AI Gateway

Workflow-first AI gateway powered by **LiteLLM** (`BerriAI/litellm`).

## Architectural Rules
- **Single Adapter Boundary:** Only `hirest_ai/litellm_adapter.py` may import `litellm`.
- **Tiered Routing:** `fast` (extraction/classification), `standard` (drafting), `strong` (complex reasoning), with automatic fallback models.
- **Structured Outputs + Bounded Revision:** Every structured call validates against a Pydantic schema and retries at most `max_revisions` (1–2) times on validation error.
- **Budgets & Privacy:** Token/cost limits are enforced per call, PII/secrets are redacted in logs, and external text is wrapped as untrusted data.

## Quick Start

```python
from dotenv import load_dotenv
from pydantic import BaseModel
from hirest_ai import AIGateway, ModelTier

load_dotenv()

class JobSummary(BaseModel):
    role: str
    skills: list[str]

gateway = AIGateway.from_env()
result = gateway.run_structured(
    prompt="Extract the role and top skills from: Senior Python Backend Engineer (FastAPI, Postgres).",
    response_schema=JobSummary,
    tier=ModelTier.FAST,
)
print(result.data)
```
