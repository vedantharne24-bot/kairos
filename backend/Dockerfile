# Build context: repository root (see docker-compose.yml)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv

# Shared ML package (training + inference) first, for better layer caching.
COPY ml/pyproject.toml ml/pyproject.toml
COPY ml/kairos_ml ml/kairos_ml
COPY backend/requirements.txt backend/requirements.txt
RUN cd backend && pip install -r requirements.txt

COPY backend backend
COPY database database
# Trained artifacts (if present) and the dataset location; the entrypoint trains if none exist.
COPY ml/models ml/models
COPY ml/data ml/data

RUN useradd --create-home --uid 1000 kairos && chown -R kairos:kairos /srv
USER kairos
WORKDIR /srv/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

ENTRYPOINT ["sh", "/srv/backend/docker-entrypoint.sh"]
