FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 HOME=/tmp MPLCONFIGDIR=/tmp/matplotlib \
    FURCAST_ROOT=/app

COPY src/data-processor/austin_los/ src/data-processor/austin_los/
COPY src/model-training/austin_los/ src/model-training/austin_los/
COPY src/model-deploy/austin_los/ src/model-deploy/austin_los/
COPY src/ml-workflow/austin_los/ src/ml-workflow/austin_los/
RUN uv sync --locked --project src/model-training/austin_los
ENV PATH="/app/src/model-training/austin_los/.venv/bin:$PATH"

COPY results/austin_los/product_v1.dvc results/austin_los/austin_current_competing.dvc results/austin_los/
COPY src/deploy/cloud-run/austin/server.py src/deploy/cloud-run/austin/artifacts.py \
     src/deploy/cloud-run/austin/sample_request.json src/deploy/cloud-run/austin/

USER 65532:65532
CMD ["python", "/app/src/deploy/cloud-run/austin/server.py"]
