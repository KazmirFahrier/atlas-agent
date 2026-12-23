FROM python:3.11-slim

WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -c requirements.lock -e .
RUN python data/seed.py

# Cloud Run sets $PORT; the orchestrator exposes a small HTTP wrapper in serve mode.
ENV PORT=8080
CMD ["python", "-m", "orchestrator.serve"]
