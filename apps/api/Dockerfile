# =============================================================================
# Stage 1: builder — install dependencies via uv
# =============================================================================
FROM python:3.12-slim AS builder

# Install uv
RUN pip install --no-cache-dir uv

WORKDIR /build

# Copy dependency manifest first (layer caching)
COPY pyproject.toml ./

# Install production deps into an isolated venv
RUN uv sync --no-dev --frozen

# =============================================================================
# Stage 2: production — lean final image
# =============================================================================
FROM python:3.12-slim AS production

# Non-root user for security
RUN addgroup --system app && adduser --system --ingroup app app

WORKDIR /app

# Copy the virtual-env produced by the builder
COPY --from=builder /build/.venv /app/.venv

# Make venv the active Python
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Copy application source
COPY app/ ./app/
COPY alembic.ini ./
COPY migrations/ ./migrations/

# Change ownership to non-root user
RUN chown -R app:app /app
USER app

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
