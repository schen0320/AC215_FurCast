FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp MPLCONFIGDIR=/tmp/matplotlib FURCAST_ROOT=/workspace
COPY src/ /app/src/
RUN uv sync --project src/model-training/austin_los --locked
ENV PATH="/app/src/model-training/austin_los/.venv/bin:$PATH"
