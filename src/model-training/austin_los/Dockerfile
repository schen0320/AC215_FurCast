FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app
COPY src/model-training/austin_los/requirements-controller.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY src/model-training/austin_los/ /app/src/model-training/austin_los/
COPY src/data-processor/austin_los/ /app/src/data-processor/austin_los/
COPY src/common/ /app/src/common/
COPY src/model-training/austin_los/docker-entrypoint.sh /app/docker-entrypoint.sh
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
WORKDIR /app/src/model-training/austin_los
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD []
