FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/matplotlib OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PATH="/app/.venv/bin:$PATH"
COPY team_components/austin/pyproject.toml team_components/austin/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY team_components/austin/ /app/
COPY scripts/team_stage.py /integration/team_stage.py
CMD ["python", "scripts/train_baselines.py", "--help"]

# Numeric host UIDs need a username hint and writable runtime cache directories.
ENV USER=furcast LOGNAME=furcast HOME=/tmp TORCHINDUCTOR_CACHE_DIR=/tmp/torchinductor
