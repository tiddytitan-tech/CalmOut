# CalmOut — Single-Container Google Cloud Run Dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY data/ ./data/
COPY prompts/ ./prompts/
COPY src/ ./src/
COPY tests/ ./tests/

# Cloud Run injects PORT (default 8080) and GEMINI_API_KEY at runtime
EXPOSE 8080

CMD ["sh", "-c", "uvicorn src.app:app --host 0.0.0.0 --port ${PORT:-8080}"]
