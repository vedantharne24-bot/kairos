# Demo college ERP (Student Information System + Assignment Portal). Build context: repository root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CAMPUS_DATABASE_URL=sqlite:////srv/college/data/campus.db \
    CAMPUS_UPLOAD_DIR=/srv/college/data/uploads

WORKDIR /srv/college
COPY college/pyproject.toml pyproject.toml
COPY college/campus campus
RUN pip install .

COPY college/docker-entrypoint.sh docker-entrypoint.sh
RUN useradd --create-home --uid 1001 campus && mkdir -p /srv/college/data && chown -R campus:campus /srv/college
USER campus
EXPOSE 8100
VOLUME ["/srv/college/data"]

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8100/health', timeout=4).status == 200 else 1)"

ENTRYPOINT ["sh", "/srv/college/docker-entrypoint.sh"]
