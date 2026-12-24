FROM python:3.12-slim AS builder

WORKDIR /app

# Install uv by copying the static binaries from the official image.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Use uv's cache across layers for faster rebuilds.
RUN mkdir -p /root/.cache/uv

# First copy only dependency metadata so we leverage Docker layer caching.
COPY pyproject.toml uv.lock ./

# Pre-install transitive dependencies without the source tree to maximize cache hits.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-editable

# Now copy the project sources and install them into the virtual environment.
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-editable

FROM python:3.12-slim

WORKDIR /app


RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Keep uv available in the runtime image for tooling (optional but handy).
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy the fully synced virtual environment and application code from the builder.
COPY --from=builder /app /app

ENV VIRTUAL_ENV=/app/.venv
ENV PATH="${VIRTUAL_ENV}/bin:${PATH}"

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]