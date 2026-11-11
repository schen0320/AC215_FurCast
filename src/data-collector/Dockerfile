FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app
RUN pip install --no-cache-dir google-cloud-storage==3.17.1
COPY src/common/ /app/common/
COPY src/data-collector/ /app/src/data-collector/
COPY src/data-collector/docker-entrypoint.sh /app/docker-entrypoint.sh
WORKDIR /app/src/data-collector
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD []
