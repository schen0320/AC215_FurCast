FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/matplotlib OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
COPY containers/team/breed-env/pyproject.toml containers/team/breed-env/uv.lock /environment/
RUN uv sync --project /environment --locked --no-dev
COPY team_components/breed/ /app/
ENV PATH="/environment/.venv/bin:$PATH"
CMD ["python", "-m", "breed_identification.predict", "--help"]

# Numeric host UIDs need a username hint and writable runtime cache directories.
ENV USER=furcast LOGNAME=furcast HOME=/tmp TORCHINDUCTOR_CACHE_DIR=/tmp/torchinductor
