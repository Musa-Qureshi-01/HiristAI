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

The India-first private beta targets up to 100 active users. Planned capabilities include:

- **Job Discovery** — Scheduled scans of permitted company career pages produce traceable openings for personalized matching. Supplemental sources require explicit access and confidence policies.
- **Application Preparation** — A Chrome extension fills supported forms from approved facts and documents, then stops for the candidate's review and submission.
- **Resume Tailoring** — LLM-driven resume customisation per job description to maximise ATS pass-through rates.
- **Application Tracking** — Unified dashboard showing every job discovered, applied to, and the current status (applied → screening → interview → offer).
- **Scheduled Checks** — Workers check permitted sources twice per weekday and once per weekend day, subject to provider limits.

---

## Architecture

The approved beta uses a modular monolith behind the API Gateway. The layout, stack, and setup sketches below reflect earlier planning. For current boundaries and implementation status, use the [architecture](docs/architecture.md), [development plan](docs/development-plan.md), and [PRD](docs/prd.md).

The platform is a **polyglot monorepo** managed with [Turborepo](https://turbo.build) (TypeScript layer) and [uv workspaces](https://docs.astral.sh/uv/concepts/workspaces/) (Python layer).

```
HiristAI.com/
├── apps/
│   ├── web/                  # Next.js 15 customer-facing frontend & dashboard
│   ├── api/                  # FastAPI async REST + WebSocket backend
│   ├── workers/              # Celery distributed task workers (scraping, AI processing)
│   ├── browser-automation/   # Playwright engine for autonomous form-filling
│   └── scheduler/            # APScheduler / Celery Beat job scheduler
├── packages/
│   ├── design-system/        # Shared React component library (shadcn/ui base)
│   ├── shared-typescript/    # Shared TS utilities, hooks, and constants
│   ├── shared-python/        # Shared Python utilities, models, and helpers
│   ├── contracts/
│   │   ├── typescript/       # API contract types (generated from OpenAPI)
│   │   └── python/           # Pydantic schemas (source of truth)
│   └── config/               # Shared tooling configs (ESLint, TSConfig, etc.)
├── infrastructure/
│   ├── docker/               # Docker Compose files (dev, staging, prod)
│   ├── terraform/            # IaC for cloud resources
│   └── k8s/                  # Kubernetes manifests
├── docs/
│   └── architecture/         # Architecture decision records (ADRs) and diagrams
├── scripts/                  # Developer utility scripts
├── tests/                    # Cross-cutting end-to-end and integration tests
└── .github/                  # CI/CD workflows and PR templates
```

### Request Flow

```
User Browser → Next.js (apps/web)
                  ↓ REST / WebSocket
             FastAPI (apps/api)
                  ↓ Celery tasks via Redis
        ┌─────────┴───────────────────┐
   Celery Workers              Playwright Engine
   (apps/workers)         (apps/browser-automation)
        ↓                            ↓
   PostgreSQL                  Job Boards
   Redis Cache
```

---

## Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | Next.js 15 (App Router) | Web application and dashboard |
| **Styling** | Tailwind CSS + shadcn/ui | UI components and design system |
| **Auth** | Clerk | Authentication and user management |
| **State** | Zustand + TanStack Query | Client state and server-data sync |
| **API** | FastAPI (Python 3.12) | Async REST API and WebSocket |
| **Task Queue** | Celery + Redis | Distributed background task processing |
| **Browser Automation** | Playwright | Headless browser for job applications |
| **Scheduling** | APScheduler / Celery Beat | Cron-like job scheduling |
| **Database** | PostgreSQL 16 (async via asyncpg) | Primary data store |
| **Cache / Broker** | Redis 7 | Caching, Celery broker, and results backend |
| **ORM** | SQLAlchemy 2 (async) + Alembic | DB models and migrations |
| **AI** | OpenAI GPT-4o / Google Gemini | Resume tailoring, job matching, chat |
| **Storage** | S3-compatible (Cloudflare R2) | Resume files and attachments |
| **Email** | Resend | Transactional emails and digests |
| **Observability** | Sentry + OpenTelemetry | Error tracking and distributed tracing |
| **Build** | Turborepo + uv | Monorepo task orchestration |
| **CI/CD** | GitHub Actions | Lint, test, build, and deploy pipelines |
| **IaC** | Terraform + Docker | Infrastructure provisioning and containerisation |

---

## Quick Start

For the complete, current local startup procedure, including environment
configuration, migrations, Redis, Core, Gateway, Web, Celery worker, Celery
Beat, health checks, and shutdown, see the [local development start guide](docs/START_GUIDE.md).

### Prerequisites

- **Node.js** ≥ 24 and **npm** ≥ 11.5
- **Python** ≥ 3.12 and **uv**
- **Docker** and **Docker Compose** ≥ 2.x
- **Git**

### First-time Setup (summary)

```powershell
# 1. Clone the repository
git clone https://github.com/your-org/HiristAI.com.git
cd HiristAI.com

# 2. Install JavaScript dependencies
npm install

# 3. Copy and configure the service environment files
Copy-Item apps/api/.env.example apps/api/.env
Copy-Item apps/api-gateway/.env.example apps/api-gateway/.env
Copy-Item apps/web/.env.example apps/web/.env
Copy-Item apps/workers/.env.example apps/workers/.env
Copy-Item packages/ai/.env.example packages/ai/.env

# 4. Follow docs/START_GUIDE.md for uv setup, migrations, and all services
```

The current local stack uses an external PostgreSQL/S3-compatible development
environment, local Redis, FastAPI, the Express Gateway, Celery worker/Beat, and
Next.js. There is no repository Makefile or single command that starts all of
these processes.

### Individual Service Dev

```bash
make dev-web       # Next.js only (port 3000)
make dev-api       # FastAPI only (port 8000)
make dev-workers   # Celery worker only
```

---

## Development

### Available Make Targets

Run `make help` to see all targets with descriptions.

| Target | Description |
|---|---|
| `make install` | Install all Node and Python dependencies |
| `make dev` | Start full development stack |
| `make build` | Build all apps and packages |
| `make lint` | Run ESLint + Ruff linters |
| `make format` | Auto-format with Prettier + Ruff |
| `make type-check` | TypeScript + mypy type checking |
| `make test` | Run all test suites |
| `make test-api` | Run Python API tests only |
| `make test-e2e` | Run Playwright E2E tests |
| `make db-migrate` | Apply pending database migrations |
| `make db-rollback` | Rollback last migration |
| `make db-seed` | Seed database with development data |
| `make docker-dev` | Start Docker dev environment |
| `make clean` | Remove all build artifacts and caches |

### Code Style

- **TypeScript/JS:** Prettier + ESLint (config in `packages/config/`)
- **Python:** Ruff (format + lint) + mypy (types), configured in `pyproject.toml`
- **Git hooks:** Husky + lint-staged run checks pre-commit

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
3. Ensure all checks pass: `make lint type-check test`
4. Submit a pull request — the CI pipeline will run automatically

For large changes, open a GitHub Discussion first to align on the approach.

---

## License

Proprietary — All rights reserved. © 2024 HiristAI.
