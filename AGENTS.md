<!-- BEGIN:turborepo-agent-rules -->

# This is NOT the Turborepo you know

Turborepo configuration, task behavior, and CLI commands can vary between installed versions and may differ from your training data. Resolve the `turbo` package from this file's directory or relevant workspace; in monorepos, it may not be visible from the repository root. For example, run `node -p "require.resolve('turbo/package.json')"` from a workspace that depends on `turbo`.

Read `docs/README.md` inside that installed package first, then read the relevant pages from its `docs/` directory before changing Turborepo configuration or commands. Heed deprecation notices. These bundled docs match the installed package version and are available without network access.

This block is written and re-added by `turbo` before repository-scoped commands when an AI agent is detected. In the Turborepo source repository, its template is defined in `crates/turborepo-cli/src/cli/agent_guidance.rs`. Removing the managed block while updates are enabled means a later qualifying invocation will add it again. Set `"agentGuidance": true` in the root `turbo.json` or `turbo.jsonc` to opt in; this does not remove an existing block. Keep the block committed with your work to avoid an uncommitted change on the next agent invocation.
<!-- END:turborepo-agent-rules -->

# HiristAI engineering instructions

These rules apply across the repository. Read any more specific nested `AGENTS.md` and follow both. Keep the managed Turborepo block above intact.

## Context first

Before application-code changes, do a read-only repository orientation. Read `README.md`, `docs/context.md`, `docs/architecture.md`, `docs/code-standards.md`, all five current `docs/project-context/` documents, and the relevant task specification. Validate claims against current source, manifests, migrations, tests, worker/deployment wiring and configuration; docs are maps, not proof. Map entrypoints, callers, direct/transitive imports, shared packages, API/database contracts, tasks, queues and downstream consumers. Note contradictions and unknowns. Treat a local `career-ops` checkout as read-only reference, never as a dependency or authority over HiristAI architecture.

## Dependency-aware plan

For Job Search, start with [the feature specification](docs/job-search/SPEC.md). Compare the local `career-ops` discovery, fetching, scheduling and storage paths with their HiristAI owners. Record which patterns fit and why. Keep the reference checkout read-only and implement within HiristAI's licensing and package boundaries.

Before each implementation milestone, present a concise file-level impact plan: owners and callers, contracts, schema/backfill/rollback implications, compatibility/security risks and required checks. Search every caller and runtime/deployment reference before changing/removing a provider, route, task, queue, model, configuration key or module. Preserve existing providers and public contracts by default; favor additive migrations and explicit deprecation. Do not infer a module is unused from one entrypoint.

## Approval gate

Use **analyze → propose → wait for explicit approval → implement**. The initial phase is read-only and gives dependency findings, ordered milestones, risks and acceptance/validation checks. Do not edit application code, migrations, dependencies, configuration, deployment files or operational state until the user approves that milestone. Approval for one milestone does not authorize later or unrelated work. If evidence expands scope, changes a data/security boundary, or invalidates the plan, stop and request approval for the revised plan. User-requested documentation edits are authorized within their stated scope.

## Boundaries and safety

Job Search owns company/source discovery, job collection, normalization, persistence and listing lifecycle. Keep it independent of candidate profiles/resumes, matching, applications, tracking and frontend behavior. Reuse existing patterns and shared packages.

Treat source metadata, URLs, redirects, ATS responses, job descriptions and model outputs as untrusted. Validate outbound destinations at connection time and after redirects; bound time, body size and concurrency; enforce per-source limits, retries/backoff and circuit breakers. Respect authorized access and source terms. Do not bypass login, CAPTCHA or other access controls. Browser extraction is read-only.

AI extraction is a bounded, last-resort fallback: minimize input, treat it as data rather than instructions, require schema-constrained output, validate deterministically, cap cost, and never let the model initiate network access or writes or fabricate facts. Keep secrets and unnecessary content out of logs. Administrative actions must use trusted, auditable operator identity, never caller-supplied roles. New discovery/scheduling capabilities must have safe-off flags until security gates pass. Never call an unprobed job verified.

## Validation and reporting

At each handoff, identify the approved milestone, files and contracts affected, checks actually run, unresolved decisions and next approval needed. Link to the owning source or specification so the next agent can resume without duplicating the architecture review. Recheck dependencies that changed since the previous milestone.

For approved changes run relevant checks and security/regression coverage; report only checks actually run. Review the final diff/status, preserve unrelated edits, and summarize changes, checks and gaps. If a check cannot run, say why.
