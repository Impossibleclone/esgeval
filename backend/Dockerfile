# syntax=docker/dockerfile:1.4
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies (required for psycopg2 and other packages)
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Persist pip's wheel cache in a BuildKit cache mount so a requirements change
# re-downloads only the *new* wheels. `timeout/retries` keep the slow-network
# case from failing. An optional `pip-cache` additional context (see
# docker-compose.yml) seeds the cache from a host pip cache so the first build
# does not re-download everything.
RUN --mount=type=cache,target=/root/.cache/pip \
    --mount=type=bind,from=pip-cache,target=/seed/pip \
    sh -c 'if [ -d /seed/pip ]; then cp -rn /seed/pip/. /root/.cache/pip/ 2>/dev/null || true; fi && pip install --timeout 120 --retries 8 -r requirements.txt'

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
