FROM python:3.11-slim-trixie AS excerpts
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FOLIO_DB=/data/folio.db
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates libcurl4t64 libssl3t64 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 folio && mkdir /data && chown folio:folio /data
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY folio/__init__.py folio/models.py ./folio/
RUN python -m folio.models
COPY folio/ ./folio/
COPY web/ ./web/
COPY examples/ ./examples/
USER folio
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=4s CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/healthz',timeout=3)"
CMD ["python","-m","uvicorn","folio.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]

FROM excerpts AS assistant
USER root
RUN python -m folio.local --install
USER folio
CMD ["python","-m","folio.local","--host","0.0.0.0"]
