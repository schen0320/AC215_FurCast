FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1
COPY src/data-processor/pawpularity/pyproject.toml src/data-processor/pawpularity/uv.lock ./
RUN uv sync --locked --no-dev
COPY src/data-processor/pawpularity/*.py ./
COPY src/data-processor/pawpularity/config/ ./config/
ENV PATH="/app/.venv/bin:$PATH"
CMD ["python", "validate_pawpularity_outputs.py", "--help"]
