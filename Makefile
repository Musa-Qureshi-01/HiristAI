# =============================================================================
# HiristAI – Makefile
# Run `make help` to see all available targets.
# =============================================================================

.DEFAULT_GOAL := help
.PHONY: help install dev dev-api dev-web dev-workers build lint format \
        type-check test test-api test-e2e docker-dev docker-build \
        db-migrate db-rollback db-seed clean setup

# ── Colours ───────────────────────────────────────────────────────────────────
BOLD   := \033[1m
RESET  := \033[0m
GREEN  := \033[32m
YELLOW := \033[33m
CYAN   := \033[36m

# ── Config ────────────────────────────────────────────────────────────────────
COMPOSE_DEV  := infrastructure/docker/compose.dev.yml
API_APP      := apps/api/main:app
API_HOST     := 0.0.0.0
API_PORT     := 8000
CELERY_APP   := apps.workers.celery_app:celery

##@ Help

help: ## Show this help message
	@awk 'BEGIN {FS = ":.*##"; printf "\n$(BOLD)Usage:$(RESET)\n  make $(CYAN)<target>$(RESET)\n"} \
		/^[a-zA-Z_0-9-]+:.*?##/ { printf "  $(CYAN)%-20s$(RESET) %s\n", $$1, $$2 } \
		/^##@/ { printf "\n$(BOLD)%s$(RESET)\n", substr($$0, 5) } ' $(MAKEFILE_LIST)

##@ Setup & Installation

setup: ## First-time project setup (copy .env, install deps, run migrations)
	@echo "$(YELLOW)▶ Setting up HiristAI development environment...$(RESET)"
	@if [ ! -f .env ]; then cp .env.example .env; echo "$(GREEN)✔ .env created from .env.example$(RESET)"; \
	else echo "$(YELLOW)⚠ .env already exists, skipping copy$(RESET)"; fi
	$(MAKE) install
	@echo "$(GREEN)✔ Setup complete. Edit .env then run: make dev$(RESET)"

install: ## Install all Node (pnpm) and Python (uv) dependencies
	@echo "$(YELLOW)▶ Installing Node dependencies...$(RESET)"
	pnpm install
	@echo "$(YELLOW)▶ Installing Python dependencies...$(RESET)"
	uv sync --all-packages
	@echo "$(GREEN)✔ All dependencies installed$(RESET)"

##@ Development

dev: ## Start full development stack (Docker infra + API + workers + web)
	@echo "$(YELLOW)▶ Starting development environment...$(RESET)"
	$(MAKE) docker-dev &
	sleep 5
	$(MAKE) dev-api &
	$(MAKE) dev-workers &
	pnpm run dev

dev-api: ## Start FastAPI development server with hot-reload (port 8000)
	@echo "$(YELLOW)▶ Starting FastAPI on $(API_HOST):$(API_PORT)...$(RESET)"
	uv run uvicorn $(API_APP) \
		--host $(API_HOST) \
		--port $(API_PORT) \
		--reload \
		--reload-dir apps/api \
		--reload-dir packages/shared-python \
		--log-level info

dev-web: ## Start Next.js development server with Turbopack (port 3000)
	@echo "$(YELLOW)▶ Starting Next.js dev server...$(RESET)"
	pnpm --filter web dev

dev-workers: ## Start Celery worker with auto-reload (watchfiles)
	@echo "$(YELLOW)▶ Starting Celery workers...$(RESET)"
	uv run watchfiles \
		"celery -A $(CELERY_APP) worker --loglevel=info --concurrency=4" \
		apps/workers packages/shared-python

##@ Build

build: ## Build all apps and packages via Turborepo
	@echo "$(YELLOW)▶ Building all packages...$(RESET)"
	pnpm run build
	@echo "$(GREEN)✔ Build complete$(RESET)"

##@ Code Quality

lint: ## Run ESLint (TypeScript) and Ruff (Python) linters
	@echo "$(YELLOW)▶ Linting TypeScript...$(RESET)"
	pnpm run lint
	@echo "$(YELLOW)▶ Linting Python...$(RESET)"
	uv run ruff check .
	@echo "$(GREEN)✔ Lint passed$(RESET)"

format: ## Auto-format code with Prettier (TS/JS) and Ruff (Python)
	@echo "$(YELLOW)▶ Formatting TypeScript/JavaScript...$(RESET)"
	pnpm run format
	@echo "$(YELLOW)▶ Formatting Python...$(RESET)"
	uv run ruff format .
	uv run ruff check --fix .
	@echo "$(GREEN)✔ Formatting complete$(RESET)"

type-check: ## Run TypeScript (turbo) and mypy (Python) type checks
	@echo "$(YELLOW)▶ Type-checking TypeScript...$(RESET)"
	pnpm run type-check
	@echo "$(YELLOW)▶ Type-checking Python...$(RESET)"
	uv run mypy apps/api apps/workers apps/browser-automation apps/scheduler
	@echo "$(GREEN)✔ Type checks passed$(RESET)"

##@ Testing

test: ## Run all test suites (Python + TypeScript)
	@echo "$(YELLOW)▶ Running all tests...$(RESET)"
	$(MAKE) test-api
	pnpm run test
	@echo "$(GREEN)✔ All tests passed$(RESET)"

test-api: ## Run Python API and worker tests with pytest
	@echo "$(YELLOW)▶ Running Python tests...$(RESET)"
	uv run pytest apps/api/tests apps/workers/tests apps/browser-automation/tests \
		-v --tb=short --no-header

test-e2e: ## Run Playwright end-to-end tests
	@echo "$(YELLOW)▶ Running E2E tests...$(RESET)"
	pnpm --filter web exec playwright test

##@ Docker

docker-dev: ## Start Docker Compose development environment (Postgres + Redis)
	@echo "$(YELLOW)▶ Starting Docker dev services...$(RESET)"
	docker compose -f $(COMPOSE_DEV) up -d
	@echo "$(GREEN)✔ Docker services running$(RESET)"

docker-build: ## Build all Docker images for the monorepo
	@echo "$(YELLOW)▶ Building Docker images...$(RESET)"
	docker compose -f infrastructure/docker/compose.prod.yml build
	@echo "$(GREEN)✔ Docker images built$(RESET)"

##@ Database

db-migrate: ## Apply all pending Alembic migrations
	@echo "$(YELLOW)▶ Running database migrations...$(RESET)"
	uv run alembic -c apps/api/alembic.ini upgrade head
	@echo "$(GREEN)✔ Migrations applied$(RESET)"

db-rollback: ## Rollback the last Alembic migration
	@echo "$(YELLOW)▶ Rolling back last migration...$(RESET)"
	uv run alembic -c apps/api/alembic.ini downgrade -1
	@echo "$(GREEN)✔ Rollback complete$(RESET)"

db-seed: ## Seed the database with development data
	@echo "$(YELLOW)▶ Seeding database...$(RESET)"
	uv run python scripts/database/seed.py
	@echo "$(GREEN)✔ Database seeded$(RESET)"

##@ Maintenance

clean: ## Remove all build artifacts, caches, and temporary files
	@echo "$(YELLOW)▶ Cleaning build artifacts...$(RESET)"
	find . -type d -name ".turbo" -not -path "*/node_modules/*" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".next" -not -path "*/node_modules/*" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "dist" -not -path "*/node_modules/*" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "coverage" -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	@echo "$(GREEN)✔ Clean complete$(RESET)"
