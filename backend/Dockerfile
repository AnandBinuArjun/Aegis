FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Create non-root user for container hardening
RUN groupadd --system aegis && useradd --system --gid aegis --create-home aegis

COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .

COPY app ./app
COPY workers ./workers
COPY migrations ./migrations
COPY alembic.ini ./

RUN mkdir -p /app/data/evidence_store && chown -R aegis:aegis /app

USER aegis

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
