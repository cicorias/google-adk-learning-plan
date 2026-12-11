# @file 11
# One image for every platform service; SERVICE=claim|parts|dms|labor|oem selects the role (services/entry.py).
# Built remotely by Cloud Build (`mise run deploy:build`), so no local Docker is needed.
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONPATH=/app:/app/agents
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN useradd --uid 10001 --no-create-home app && chown -R app /app
USER app
ENV PATH="/app/.venv/bin:$PATH" SERVICE=claim
CMD ["python", "-m", "services.entry"]
