FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /environment
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp USER=furcast LOGNAME=furcast \
    DVC_SITE_CACHE_DIR=/tmp/dvc-site-cache DVC_NO_ANALYTICS=1
COPY containers/dvc/pyproject.toml containers/dvc/uv.lock ./
RUN uv sync --locked --no-dev
ENV PATH="/environment/.venv/bin:$PATH"
ENTRYPOINT ["python", "/source/scripts/fetch_models.py"]
