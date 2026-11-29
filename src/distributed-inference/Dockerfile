FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm AS base
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/web PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HOME=/tmp MPLCONFIGDIR=/tmp/matplotlib OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 \
    PATH="/opt/web/bin:$PATH" \
    PYTHONPATH="/app/src/distributed-inference:/app/src/module-api:/app/src/model-deploy/austin_los"
RUN groupadd --gid 65532 furcast \
    && useradd --uid 65532 --gid 65532 --home-dir /tmp --no-create-home --shell /usr/sbin/nologin furcast
COPY src/module-api/pyproject.toml src/module-api/uv.lock /app/src/module-api/
RUN uv sync --locked --project /app/src/module-api
COPY src/module-api/app.py src/module-api/backends.py /app/src/module-api/
COPY src/model-deploy/austin_los/prediction_schema.py /app/src/model-deploy/austin_los/
COPY src/distributed-inference/furcast_serving /app/src/distributed-inference/furcast_serving
EXPOSE 8080

FROM base AS gateway
RUN --mount=type=bind,source=src/frontend-app,target=/frontend \
    source_page=/frontend/previous_demo_html/breed-identification.html \
    && if [ ! -f "$source_page" ]; then source_page=/frontend/breed-identification.html; fi \
    && install -D -m 644 "$source_page" /app/src/frontend-app/breed-identification.html
USER furcast:furcast
HEALTHCHECK --interval=15s --timeout=3s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/api/health', timeout=2)"]
CMD ["uvicorn", "furcast_serving.gateway:app", "--host", "0.0.0.0", "--port", "8080", "--limit-concurrency", "64", "--no-access-log"]

FROM base AS model-base
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -o 65532 -g 65532 /models \
    && printf "%s\n" "import site; site.addsitedir('/opt/model/lib/python3.12/site-packages')" \
        > /opt/web/lib/python3.12/site-packages/furcast-model.pth
ENV UV_PROJECT_ENVIRONMENT=/opt/model
HEALTHCHECK --interval=15s --timeout=3s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/health', timeout=2)"]
CMD ["uvicorn", "furcast_serving.service:create_from_env", "--factory", "--host", "0.0.0.0", "--port", "8080", "--limit-concurrency", "16", "--no-access-log"]

FROM model-base AS breed
COPY src/distributed-inference/breed-runtime/pyproject.toml src/distributed-inference/breed-runtime/uv.lock /build/breed/
RUN uv sync --locked --no-dev --project /build/breed
COPY src/model-training/breed_identification/ /app/src/model-training/breed_identification/
COPY src/data-processor/breed_identification/ /app/src/data-processor/breed_identification/
COPY src/model-deploy/breed_identification/ /app/src/model-deploy/breed_identification/
ENV PYTHONPATH="/app/src/model-training:$PYTHONPATH" FURCAST_MODEL=breed
USER furcast:furcast

FROM model-base AS pawpularity
COPY src/model-training/pawpularity/pyproject.toml src/model-training/pawpularity/uv.lock /build/pawpularity/
RUN uv sync --locked --no-dev --project /build/pawpularity
COPY src/model-training/pawpularity/pawpularity_baseline.py /app/src/model-training/pawpularity/
ENV PYTHONPATH="/app/src/model-training/pawpularity:$PYTHONPATH" FURCAST_MODEL=pawpularity
USER furcast:furcast

FROM model-base AS adoption-speed
COPY src/model-training/adoption_prediction/pyproject.toml src/model-training/adoption_prediction/uv.lock /build/adoption/
RUN uv sync --locked --no-dev --project /build/adoption
COPY src/model-deploy/adoption_prediction/predict.py /app/src/model-deploy/adoption_prediction/
ENV PYTHONPATH="/app/src/model-deploy:$PYTHONPATH" FURCAST_MODEL=adoption-speed
USER furcast:furcast

FROM model-base AS austin
COPY src/data-processor/austin_los/ /app/src/data-processor/austin_los/
COPY src/model-training/austin_los/ /app/src/model-training/austin_los/
COPY src/model-deploy/austin_los/ /app/src/model-deploy/austin_los/
COPY src/ml-workflow/austin_los/ /app/src/ml-workflow/austin_los/
COPY src/deploy/cloud-run/austin/server.py src/deploy/cloud-run/austin/artifacts.py src/deploy/cloud-run/austin/sample_request.json /app/src/deploy/cloud-run/austin/
RUN uv sync --locked --no-dev --project /app/src/model-training/austin_los \
    && ln -s /app/src/model-deploy/austin_los /app/los_cox_deploy
ENV PYTHONPATH="/app:/app/src/deploy/cloud-run/austin:$PYTHONPATH" FURCAST_ROOT=/app FURCAST_MODEL=austin
USER furcast:furcast
