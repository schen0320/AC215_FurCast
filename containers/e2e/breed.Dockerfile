FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/matplotlib OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
COPY containers/e2e/breed-env/pyproject.toml containers/e2e/breed-env/uv.lock /environment/
RUN uv sync --project /environment --locked --no-dev
COPY src/model-training/breed_identification/ /app/src/model-training/breed_identification/
COPY src/data-processor/breed_identification/ /app/src/data-processor/breed_identification/
COPY src/model-deploy/breed_identification/ /app/src/model-deploy/breed_identification/
COPY src/ml-workflow/breed_identification/ /app/src/ml-workflow/breed_identification/
COPY src/frontend-app/breed-identification.html /app/src/frontend-app/breed-identification.html
RUN mkdir -p /models/breed
# Model payload is mounted read-only after dvc pull, never baked into the image.
ENV PATH="/environment/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src/model-training:/app/src/data-processor:/app/src/model-deploy:/app/src/ml-workflow" BREED_MODEL_PATH="/models/breed/best_model.pth"
EXPOSE 8080
CMD ["uvicorn", "breed_identification.api:app", "--host", "0.0.0.0", "--port", "8080"]

ENV USER=furcast LOGNAME=furcast HOME=/tmp TORCHINDUCTOR_CACHE_DIR=/tmp/torchinductor
