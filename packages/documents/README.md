# `packages/documents` — Hirest Document Parsing

Structured PDF and DOCX extraction powered by **Docling** (`docling-project/docling`), isolated behind a `DocumentParser` port for async execution in `apps/workers`.

## Architectural Rules
- **Single Adapter Boundary:** Only `hirest_documents/docling_adapter.py` may import `docling`.
- **Worker-Only Runtime:** Never import `packages/documents` into `apps/api` synchronous HTTP handlers. Keep `apps/api` upload validation fast and run `DocumentParsingService` in `apps/workers` (`resume` queue).

## Quick Start

```python
from pathlib import Path
from hirest_documents import DocumentParsingService

service = DocumentParsingService()
result = service.parse_bytes(Path("resume.pdf").read_bytes(), filename="resume.pdf")
print(result.markdown)
```
