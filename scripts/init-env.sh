#!/bin/sh
# Writes a local .env with random secrets. Never overwrites an existing one.
set -eu
cd "$(dirname "$0")/.."
if [ -e .env ]; then
  echo ".env already exists, nothing changed"
  exit 0
fi
umask 077
hex() { openssl rand -hex 24; }
{
  echo "POSTGRES_PASSWORD=$(hex)"
  echo "AIRFLOW_DB_PASSWORD=$(hex)"
  echo "WAREHOUSE_DB_PASSWORD=$(hex)"
  echo "AIRFLOW_FERNET_KEY=$(openssl rand -base64 32 | tr '+/' '-_')"
  echo "AIRFLOW_JWT_SECRET=$(hex)"
  echo "AIRFLOW_API_SECRET_KEY=$(hex)"
} > .env
echo ".env created"
