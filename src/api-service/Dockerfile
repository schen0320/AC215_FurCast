# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 HOME=/tmp
COPY src/api-service/pyproject.toml src/api-service/uv.lock /environment/
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then export SSL_CERT_FILE=/run/secrets/proxy_ca; fi; \
    uv sync --project /environment --locked --no-dev
ENV PATH="/environment/.venv/bin:$PATH"
COPY src/api-service/server.py /app/src/api-service/server.py
COPY src/frontend-app/index.html /app/src/frontend-app/index.html
COPY src/model-deploy/pawpularity/predict.py /app/src/model-deploy/pawpularity/predict.py
COPY src/model-training/pawpularity/pawpularity_baseline.py /app/src/model-training/pawpularity/pawpularity_baseline.py
EXPOSE 8080
CMD ["python", "src/api-service/server.py", "--host", "0.0.0.0", "--port", "8080"]
