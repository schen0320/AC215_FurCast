# Austin LOS training image for local docker runs and Vertex AI custom jobs.
# Build from the repo root:
#   docker build --platform linux/amd64 -f src/model-training/austin_los/Dockerfile \
#     --build-arg GIT_SHA=$(git rev-parse HEAD) -t austin-los-train .
FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv

# libgomp1: OpenMP runtime needed by LightGBM (planned next model); installed now so it is not forgotten later.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*

ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HOME=/tmp MPLCONFIGDIR=/tmp/matplotlib WANDB_DIR=/tmp FURCAST_ROOT=/tmp/furcast

WORKDIR /app
# The lockfile references the dev path dependencies too, so their (small) sources are copied for resolution;
# --no-dev keeps them, pytest and dvc out of the environment.
COPY src/data-processor/austin_los/ /app/src/data-processor/austin_los/
COPY src/model-deploy/austin_los/ /app/src/model-deploy/austin_los/
COPY src/ml-workflow/austin_los/ /app/src/ml-workflow/austin_los/
COPY src/model-training/austin_los/ /app/src/model-training/austin_los/
RUN uv sync --project src/model-training/austin_los --locked --no-dev

ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA \
    PATH="/app/src/model-training/austin_los/.venv/bin:$PATH"
# Relative --config paths such as configs/cox_cs.yaml resolve against this directory.
WORKDIR /app/src/model-training/austin_los
ENTRYPOINT ["los-cox-train"]
