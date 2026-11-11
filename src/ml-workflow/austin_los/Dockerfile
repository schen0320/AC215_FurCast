FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app
COPY src/ml-workflow/austin_los/requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir -r /tmp/requirements.lock
COPY src/ml-workflow/austin_los/ /app/src/ml-workflow/austin_los/
COPY src/model-training/austin_los/submit.py /app/src/model-training/austin_los/submit.py
COPY src/ml-workflow/austin_los/docker-entrypoint.sh /app/docker-entrypoint.sh
WORKDIR /app/src/ml-workflow/austin_los
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD []
