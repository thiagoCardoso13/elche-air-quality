#!/bin/sh
# Fails if a DAG has import errors or the pipeline DAG never shows up.
set -eu
cd "$(dirname "$0")/.."
run() { docker compose exec -T airflow-dag-processor airflow "$@"; }

tries=0
until run dags list -o plain 2>/dev/null | grep -q air_quality_daily; do
  tries=$((tries + 1))
  if [ "$tries" -ge 30 ]; then
    echo "air_quality_daily not found"
    run dags list-import-errors || true
    exit 1
  fi
  sleep 5
done
run dags list-import-errors
errors=$(run dags list-import-errors -o json 2>/dev/null | tail -n 1)
case "$errors" in
  "[]") echo "air_quality_daily loaded, no import errors" ;;
  *) echo "unexpected import errors: $errors"; exit 1 ;;
esac
