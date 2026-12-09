# Job Search implementation plan

Use the [master prompt](prompts/MASTER_PROMPT.md) and one phase prompt at a time. The [existing handoff](IMPLEMENTATION.md) owns the M1–M7 milestone boundaries. Phase numbers identify work packets. Execute packets in numeric order. An approved optional AI packet can be deferred with fallback disabled and zero model calls. Record that decision before lifecycle work.

| Milestone | Packet and prerequisite | Approval output |
| --- | --- | --- |
| Analysis | [00 Analysis](prompts/00-analysis.md) begins read-only | File-level impact, verified dependencies, unresolved decisions and first approval request |
| M1 then M2 | [01 Stabilization](prompts/01-stabilization.md) after analysis | First approve canonical worker imports and verification truth. Separately approve operator identity and outbound security changes. |
| M3 | [02 Database](prompts/02-database.md), [03 Company discovery](prompts/03-company-discovery.md), [04 Career pages](prompts/04-career-page-discovery.md) after stabilization | Approve the registry delta and validation policy. Each later milestone owns any additional schema it needs. |
| M4 | [05 Worker integration](prompts/05-worker-integration.md) after M1 verification, M2 safeguards and the M3 source identity and eligibility contract | Staggered rolling 24-hour dispatch and recovery under fixture load, feature flag off |
| M5 | [06 Extraction](prompts/06-extraction-providers.md), [07 AI fallback](prompts/07-ai-fallback.md), [08 Lifecycle](prompts/08-ingestion-lifecycle.md) after source and run contracts are defined | Validate deterministic extraction and lifecycle first. Optional AI activation is independent. |
| M6 | [09 Final validation](prompts/09-final-validation.md) after the approved path passes its targeted checks | Compatibility evidence and rollback rehearsal, followed by a separate operational decision on the canary |
| M7 | [10 Legacy cleanup](prompts/10-legacy-cleanup.md) after canary evidence | Consumer inventory and explicit deletion approval |

Each approval names the exact work packets and files it covers. Record outcomes in [progress](PROGRESS.md), including partial implementations and skipped checks.
