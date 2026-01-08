FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    sqlite3 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src/ ./src/

RUN pip install --no-cache-dir -e .

RUN mkdir -p /app/data /app/reports

ENV PYTHONUNBUFFERED=1
ENV DATABASE_PATH=/app/data/properties.db

EXPOSE 8080

CMD ["property-agent", "schedule"]
