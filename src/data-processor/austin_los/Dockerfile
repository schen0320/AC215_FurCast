FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 MPLCONFIGDIR=/tmp/matplotlib
COPY src/data-processor/austin_los/ /app/src/data-processor/austin_los/
COPY src/model-training/austin_los/ /app/src/model-training/austin_los/
COPY src/model-deploy/austin_los/ /app/src/model-deploy/austin_los/
COPY src/ml-workflow/austin_los/ /app/src/ml-workflow/austin_los/
RUN uv sync --project src/model-training/austin_los --locked --no-dev
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA PATH="/app/src/model-training/austin_los/.venv/bin:$PATH"
WORKDIR /app/src/data-processor/austin_los
COPY src/common/ /app/common/
COPY src/data-processor/austin_los/docker-entrypoint.sh /app/docker-entrypoint.sh
ENV PYTHONPATH=/app AUSTIN_PYTHON=/app/src/model-training/austin_los/.venv/bin/python
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD []
