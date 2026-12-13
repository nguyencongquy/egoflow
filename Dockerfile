FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    N1_HOST=0.0.0.0 \
    N1_PORT=8080 \
    N1_DB_PATH=/data/studio.sqlite3 \
    N1_SAMPLE_DIR=/data/sample-nuscenes

RUN useradd --create-home --shell /bin/bash appuser && mkdir -p /data && chown -R appuser:appuser /data

WORKDIR /app
COPY pyproject.toml ./
COPY n1_02b ./n1_02b

RUN chown -R appuser:appuser /app
USER appuser

VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=3)"

CMD ["python", "-m", "n1_02b", "serve"]
