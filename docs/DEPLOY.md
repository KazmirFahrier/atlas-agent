# Deploying Atlas to GCP Cloud Run

The orchestrator ships an HTTP wrapper (`orchestrator/serve.py`) exposing
`POST /ask`, `GET /files/<name>` and `GET /health`, so it runs unmodified on Cloud Run.

## One-time setup

```bash
gcloud config set project YOUR_PROJECT
gcloud services enable run.googleapis.com artifactregistry.googleapis.com
gcloud secrets create atlas-anthropic-key --data-file=- <<< "$ANTHROPIC_API_KEY"
```

## Build & deploy

```bash
gcloud run deploy atlas-agent \
  --source . \
  --region us-east1 \
  --memory 2Gi --concurrency 8 \
  --allow-unauthenticated \
  --set-secrets ANTHROPIC_API_KEY=atlas-anthropic-key:latest \
  --set-env-vars ATLAS_MODEL=claude-sonnet-5-6
```

`--allow-unauthenticated` lets anyone spend your API credit. Use it for a short demo
only, set a spending limit on the key, and put IAP or an API gateway in front for real use.

Each request starts three tool servers, about 140 MiB in total, so the default 512 MiB
is enough for two requests at a time.

Cloud Run injects `$PORT`; the Dockerfile's `CMD` already binds to it and the
image seeds the DuckDB warehouse at build time.

## Smoke test the deployment

```bash
URL=$(gcloud run services describe atlas-agent --region us-east1 --format='value(status.url)')
curl -s "$URL/health"
curl -s -X POST "$URL/ask" -H 'Content-Type: application/json' \
  -d '{"question":"Total spend by campaign last quarter"}' | jq .
```

## Moving from DuckDB to BigQuery (production)

Swap `mcp_servers/sql_exec/server.py` to use the BigQuery client and point it at
a dataset. The row cap carries over. The read-only protection does not, because it
relies on DuckDB: use a service account that can only read approved views, and set a
limit on bytes billed, since every query costs money. This aligns
with the target stack (BigQuery / dbt / semantic layer).

## Notes

* Persistent memory (`SqliteMemoryStore`) is per-instance on Cloud Run; for
  multi-instance use, back it with Cloud SQL or Memorystore (Redis).
* The filesystem is kept in memory. Sessions and generated files are gone when an
  instance stops, and a download only works on the instance that made the file.
* The warehouse is seeded when the image is built, so its dates age with the image.
* The image serves the API only, not the page in `ui/`.
* The Python sandbox uses POSIX rlimits. For untrusted code at scale, run the
  py-sandbox server as a separate Cloud Run job wrapped in gVisor.
