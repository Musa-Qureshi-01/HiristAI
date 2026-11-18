# HiristAI – Autonomous Job Hunting Platform

> **Apply smarter, not harder.** HiristAI automates the entire job search pipeline — from discovering relevant listings and tailoring your resume, to submitting applications and tracking outcomes — so candidates can focus on interview prep, not form-filling.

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

HiristAI is a production-grade SaaS platform that acts as an autonomous job-hunting agent for candidates. Key capabilities include:

- **AI-Powered Job Discovery** — Continuously scrapes and indexes job listings from major boards (LinkedIn, Indeed, Wellfound, etc.) using intelligent keyword expansion and semantic matching.
- **Automated Applications** — Browser automation fills out and submits job applications on behalf of the user using a live-action Playwright engine.
- **Resume Tailoring** — LLM-driven resume customisation per job description to maximise ATS pass-through rates.
- **Application Tracking** — Unified dashboard showing every job discovered, applied to, and the current status (applied → screening → interview → offer).
- **Smart Scheduling** — Scheduled workers keep the pipeline running 24/7 with configurable cadence and daily digests.

---

## Architecture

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

### Prerequisites

- **Node.js** ≥ 20 and **pnpm** ≥ 9
- **Python** ≥ 3.12 and **uv** ≥ 0.5
- **Docker** and **Docker Compose** ≥ 2.x
- **GNU Make**

### First-time Setup

```bash
# 1. Clone the repository
git clone https://github.com/your-org/HiristAI.com.git
cd HiristAI.com

# 2. Run the interactive first-time setup
make setup

# 3. Copy and configure environment variables
cp .env.example .env
# Edit .env with your API keys and secrets

# 4. Start the full development environment
make dev
```

`make dev` starts:
- PostgreSQL and Redis via Docker Compose
- FastAPI dev server with hot-reload (`uvicorn --reload`)
- Celery worker with auto-reload
- Next.js dev server with Turbopack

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
| Architecture Overview | [docs/architecture/overview.md](docs/architecture/overview.md) |
| Architecture Decision Records | [docs/architecture/adr/](docs/architecture/adr/) |
| API Reference | [docs/api/](docs/api/) (or run `make dev-api` → `localhost:8000/docs`) |
| Frontend Guide | [apps/web/README.md](apps/web/README.md) |
| Browser Automation | [apps/browser-automation/README.md](apps/browser-automation/README.md) |
| Infrastructure | [infrastructure/README.md](infrastructure/README.md) |
| Deployment | [docs/deployment.md](docs/deployment.md) |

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
