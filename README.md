# HiristAI – Autonomous Job Hunting Platform

> HiristAI helps candidates discover relevant openings, approve tailored resumes, prepare supported forms, and track what they submitted. The candidate makes the final Submit click.
>
> Start low-level design and coding tasks with the [private beta PRD](docs/prd.md). It identifies the implemented foundation, module requirements, acceptance criteria, and open product decisions.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Repository Structure](#repository-structure)
- [Quick Start](#quick-start)
- [Development](#development)
- [Documentation](#documentation)
- [Contributing](#contributing)

---

## Overview

The India-first private beta targets up to 100 active users. The repository contains job discovery and browsing, candidate profiles and matching, resume tailoring, application preparation and tracking, and related dashboard workflows. See the [private beta PRD](docs/prd.md) for product requirements and release acceptance criteria. New provider access and live collection must be explicitly approved and enabled; the presence of an adapter does not imply that it is active.

---

## Architecture

HiristAI is a modular monolith with an Express API Gateway in front of the FastAPI Core API and Celery processes for background work. TypeScript uses npm workspaces and Turborepo. Python applications and libraries use separate uv projects with local package dependencies.

```text
Browser -> Web (Next.js, 3000) -> API Gateway (Express, 4000)
                                     |
                              Core API (FastAPI, 4001)
                               |                    |
                     PostgreSQL/private S3         Redis
                                                     |
                                              Celery workers
                                             Celery Beat -> Redis
```

The public backend boundary is the Gateway: it verifies Clerk sessions and forwards short-lived internal JWTs to Core. Workers share Core services and database models. Browser automation and document processing are libraries, not separate local service processes. See [architecture](docs/architecture.md) for intended module boundaries and [START_GUIDE.md](docs/START_GUIDE.md) for local runtime topology.

## Repository Structure

| Path | Responsibility |
|---|---|
| `apps/web` | Next.js App Router frontend |
| `apps/api-gateway` | Express authentication, routing and proxy boundary |
| `apps/api` | FastAPI modular Core API |
| `apps/workers` | Celery workers and Beat scheduling; local Redis Compose file |
| `packages/database` | SQLAlchemy models, migrations, database and storage access |
| `packages/ai`, `packages/documents` | AI gateway and document parsing libraries |
| `packages/browser-automation`, `packages/integrations` | Browser execution and provider integration libraries |
| `packages/resume-renderer`, `packages/mcp-tools` | Resume rendering and MCP tooling |
| `packages/auth`, `packages/ui`, `packages/eslint-config`, `packages/typescript-config` | Shared TypeScript utilities, UI and tooling |
| `infrastructure` | Python Dockerfile and Compose configurations |
| `docs` | Requirements, architecture, guides, and implementation context |

## Tech Stack

| Layer | Technology |
|---|---|
| Web | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Gateway and authentication | Express 5, Clerk, Ed25519 internal JWTs |
| Core API | FastAPI, Python 3.12, Uvicorn |
| Background processing | Celery workers and Celery Beat, Redis 7 |
| Database | PostgreSQL, synchronous SQLAlchemy 2, psycopg, Alembic, pgvector |
| Object storage | Private S3-compatible storage |
| AI and documents | LiteLLM via the AI Gateway, Docling, pypdf |
| Browser automation | Playwright |
| Tooling | npm workspaces, Turborepo, uv, ESLint, Ruff, Vitest, pytest |

---

## Quick Start

Use the [local development start guide](docs/START_GUIDE.md) for the complete sequence, including configuration, worker installation, migrations, all six local processes, health checks, and shutdown. The commands below are the repository's declared workflows, not a guarantee that a fresh install or external service is currently available.

### Prerequisites

- Node.js 24 or newer; npm **11.5.2 or a compatible 11.x version** (`^11.5.2` in the root manifest).
- Python 3.12 and uv.
- Docker with Docker Compose, Git, and access to the configured development database and private object storage.

### First-time setup

From the repository root:

```powershell
npm install
uv sync --project apps/api --locked
uv sync --project packages/database --locked
```

For the first-time worker virtual environment and editable installs, follow the exact commands in [START_GUIDE.md](docs/START_GUIDE.md#first-time-setup). The worker does not have a checked-in lockfile. Copy the `.env.example` files in `apps/api`, `apps/api-gateway`, `apps/web`, `apps/workers`, and `packages/ai` to `.env` only if not already present. Configure the development environment as documented; never commit secrets or overwrite an existing local environment file.

After configuring the development database, follow the guide's [migration command](docs/START_GUIDE.md#apply-database-migrations) before starting Core and workers. Keep live-provider flags off unless explicitly approved.

### Individual service development

Run these commands from the repository root in separate terminals, after setup:

| Service | Command |
|---|---|
| Local Redis (6379) | `docker compose -f apps/workers/docker-compose.redis.yml up -d` |
| Core API (4001) | `npm run dev --workspace=@repo/api` |
| API Gateway (4000) | `npm run dev --workspace=api-gateway` |
| Web (3000) | `npm run dev --workspace=web` |
| Celery worker | See [worker command](docs/START_GUIDE.md#terminal-4-celery-worker) |
| Celery Beat (one process) | See [Beat command](docs/START_GUIDE.md#terminal-5-celery-beat) |

Open `http://localhost:3000`; Web uses the Gateway on port 4000, not Core directly. See the guide for health and shutdown commands. There is no Makefile or single all-services start command: `npm run dev` runs the configured Turborepo task, not Redis or the separate Celery processes.

`infrastructure/docker-compose.dev.yml` defines Redis, Core and a worker only; it is not the complete local stack. The JobSpy smoke Compose file and its staging overlay are dedicated test configurations, not the normal development startup; see [Job Search acceptance criteria](docs/job-search/ACCEPTANCE_CRITERIA.md) for the opt-in fixture workflows.

---

## Development

### Available checks and tasks

From the repository root, with dependencies installed:

| Command | Scope |
|---|---|
| `npm run lint` | Configured Turborepo lint tasks |
| `npm run check-types` | Configured Turborepo type-check tasks |
| `npm run build` | Configured Turborepo build tasks |
| `npm run lint --workspace=web` | Web ESLint |
| `npm run check-types --workspace=web` | Web Next.js route type generation and TypeScript |
| `npm run build --workspace=web` | Web production build |
| `npm run gateway:test` | Gateway Vitest suite |
| `npm run gateway:check-types` | Gateway TypeScript check |

For API tests, from `apps/api`:

```powershell
uv run --locked pytest --collect-only
uv run --locked pytest
```

Default API discovery covers `src/modules`. External PostgreSQL, live-provider and renderer tests are opt-in (`--run-postgres`, `--run-live-provider`, `--run-renderer`); the isolated JobSpy staging rehearsal has its own explicit gate. See [CLEANUP_AUDIT.md](CLEANUP_AUDIT.md) for the outstanding M0 locked-install dependency verification and current test results. Do not treat a failed locked sync or missing test dependency as a passing test run.

### Code style

- TypeScript/JavaScript: use ESLint and Prettier; shared configuration lives in `packages/eslint-config` and `packages/typescript-config`.
- Python: follow [code standards](docs/code-standards.md) and the relevant project's Ruff configuration.
- Read the applicable `AGENTS.md` files before changing code; preserve existing contracts and run the relevant checks.

---


## Documentation

| Document | Location |
|---|---|
| Product requirements and LLD handoff | [Private beta PRD](docs/prd.md) |
| Architecture and module boundaries | [Architecture](docs/architecture.md) |
| Delivery sequence and decision log | [Development plan](docs/development-plan.md) |
| Gateway contract | [API reference](docs/api.md) |
| Complete local startup | [Start guide](docs/START_GUIDE.md) |
| Frontend Guide | [apps/web/README.md](apps/web/README.md) |
| Implementation context | [Project context](docs/context.md) |

---

## Contributing

1. Fork the repository and create a feature branch (`git checkout -b feat/your-feature`)
2. Make changes following the code style guidelines
3. Run the relevant checks listed in Development; report any failures or environment blockers.
4. Submit a pull request — the CI pipeline will run automatically

For large changes, open a GitHub Discussion first to align on the approach.

---

## License

Proprietary — All rights reserved. © 2024 HiristAI.
