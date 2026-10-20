FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TORCH_HOME=/opt/torch OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 PATH="/app/.venv/bin:$PATH"
COPY team_components/pawpularity/photo_assessment/pyproject.toml team_components/pawpularity/photo_assessment/uv.lock ./
RUN uv sync --locked --no-dev
# Cache the original official pretrained encoder so training needs no runtime network.
RUN python -c "from torchvision.models import efficientnet_b0, EfficientNet_B0_Weights; efficientnet_b0(weights=EfficientNet_B0_Weights.IMAGENET1K_V1)"
COPY team_components/pawpularity/photo_assessment/ /app/
COPY scripts/pawpularity_stage.py /integration/pawpularity_stage.py
CMD ["python", "pawpularity_baseline.py", "--help"]
COPY team_components/pawpularity/snapshot_source.json /app/snapshot_source.json
COPY team_components/pawpularity-data/ /preprocessing/
COPY scripts/pawpularity_prepare.py /integration/pawpularity_prepare.py

# Numeric host UIDs need a username hint and writable runtime cache directories.
ENV USER=furcast LOGNAME=furcast HOME=/tmp TORCHINDUCTOR_CACHE_DIR=/tmp/torchinductor
