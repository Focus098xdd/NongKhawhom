FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies and the khawhom console script.
COPY pyproject.toml ./
COPY src ./src
RUN pip install . \
    && mkdir -p /app/data \
    && useradd --create-home --shell /bin/sh appuser \
    && chown -R appuser:appuser /app

USER appuser

# GitHub webhook receiver (only listening when GITHUB_ENABLED=true).
EXPOSE 8000

CMD ["khawhom"]
