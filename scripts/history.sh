#!/bin/sh
# Last runs of the pipeline, newest first. Needs the stack running.
set -eu
cd "$(dirname "$0")/.."
docker compose exec -T postgres psql -U postgres -d airflow -c "
  select run_type, state,
         to_char(start_date at time zone 'Europe/Madrid', 'YYYY-MM-DD HH24:MI') as started_madrid,
         round(extract(epoch from end_date - start_date)) as seconds
  from dag_run
  where dag_id = 'air_quality_daily'
  order by start_date desc
  limit ${1:-14}"
