FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.11-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY *.py ./
COPY baselines/ ./baselines/
COPY scripts/ ./scripts/
CMD ["python", "-m", "baselines.run", "--help"]

# Numeric host UIDs need a username hint and writable runtime cache directories.
ENV USER=furcast LOGNAME=furcast HOME=/tmp TORCHINDUCTOR_CACHE_DIR=/tmp/torchinductor
