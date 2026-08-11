#!/bin/sh
set -e

ROLE="${1:-api}"

if [ "$ROLE" = "api" ]; then
  echo "Running database migrations..."
  alembic upgrade head
  echo "Starting API..."
  exec uvicorn app.main:app --host 0.0.0.0 --port 8000
elif [ "$ROLE" = "worker" ]; then
  echo "Starting Celery worker..."
  exec celery -A app.workers.celery_app.celery_app worker --loglevel=INFO --concurrency=2
elif [ "$ROLE" = "beat" ]; then
  echo "Starting Celery beat..."
  exec celery -A app.workers.celery_app.celery_app beat --loglevel=INFO
else
  exec "$@"
fi
