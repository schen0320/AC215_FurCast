FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 TORCH_HOME=/opt/torch OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4
COPY src/model-training/pawpularity/pyproject.toml src/model-training/pawpularity/uv.lock ./
RUN uv sync --locked --no-dev
ENV PATH="/app/.venv/bin:$PATH"
RUN python -c "from torchvision.models import efficientnet_b0, EfficientNet_B0_Weights; efficientnet_b0(weights=EfficientNet_B0_Weights.IMAGENET1K_V1)"
COPY src/model-training/pawpularity/*.py ./
ENV USER=furcast LOGNAME=furcast HOME=/tmp TORCHINDUCTOR_CACHE_DIR=/tmp/torchinductor
CMD ["python", "pawpularity_baseline.py", "--help"]
