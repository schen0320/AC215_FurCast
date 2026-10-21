FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /environment
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp USER=furcast LOGNAME=furcast
COPY containers/dvc/pyproject.toml containers/dvc/uv.lock ./
RUN uv sync --locked --no-dev
ENV PATH="/environment/.venv/bin:$PATH"
COPY scripts/ /source/scripts/
COPY src/ /source/src/
COPY containers/ /source/containers/
COPY compose.yaml /source/
COPY .dvc/config /source/.dvc/config
COPY raw/pawpularity.zip.dvc /source/raw/pawpularity.zip.dvc
COPY raw/austin_los/raw_austin.dvc /source/raw/austin_los/raw_austin.dvc
COPY results/pawpularity/reference.dvc /source/results/pawpularity/reference.dvc
COPY results/petfinder_adoption/preprocessing.dvc /source/results/petfinder_adoption/preprocessing.dvc
COPY results/breed_identification/preprocessing.dvc /source/results/breed_identification/preprocessing.dvc
COPY results/breed_identification/experiments/product_v1.dvc /source/results/breed_identification/experiments/product_v1.dvc
