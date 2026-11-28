# Elche air quality pipeline

[![CI](https://github.com/thiagoCardoso13/elche-air-quality/actions/workflows/ci.yml/badge.svg)](https://github.com/thiagoCardoso13/elche-air-quality/actions/workflows/ci.yml)

Daily data pipeline for the hourly air quality measurements of Elche (Spain): **Apache Airflow,
dbt and PostgreSQL**, started with Docker Compose. It downloads the data from the European
Environment Agency, loads it without duplicates, builds tested models and records every episode
above an EU threshold or a WHO guideline.

**Live report: <https://thiagocardoso13.github.io/elche-air-quality/>** — rebuilt every day by a
[GitHub Actions job](.github/workflows/report.yml) that runs the same extraction, load and dbt
models. Airflow itself runs locally; the hosted page does not depend on it.

![A pipeline run in the Airflow graph view](docs/demo.gif)

```mermaid
flowchart LR
    EEA[(EEA download service)] --> E[extract_files]
    E -->|Parquet| L[load_files]
    L -->|upsert| R[(raw.measurements)]
    R --> D[dbt_build]
    R --> F[source_freshness]
    D --> M[(analytics marts)]
    M --> A[raise_alerts]
    A --> T[(alerting.alerts)]
```

## What it handles

- **Re-runs are safe.** One row per sampling point and hour; a row is only rewritten by a newer
  publication. A second run on the same data changes nothing.
- **A bad download does no harm.** A file is checked before it replaces the previous copy, and a
  missing series fails the run visibly.
- **Gaps stay visible.** Every hour is present in `int_hourly`, and daily means need 75 % of them.
- **Clock changes.** Source hours are fixed UTC+1; days are Spanish local days of 23, 24 or 25 hours.
- **The law changes during the data.** Each threshold has the dates it applies to, including the
  new EU alert thresholds from 12 December 2026.
- **Tested against a real database.** 26 tests plus dbt data tests, and a CI job that starts the
  whole stack.

## Data

Hourly NO2, O3 and SO2 from two stations in Elche (EEA codes 03065006 and 03065007), up-to-date
dataset, **not yet verified**. Particulate matter is not offered in this feed.

Source: [European Environment Agency (EEA)](https://www.eea.europa.eu/en/legal-notice), reused
under CC BY.

### First results (1 January to 28 November 2026)

| WHO 2021 guideline exceeded | Station 03065006 | Station 03065007 |
|---|---|---|
| O3, daily maximum 8-hour mean above 100 µg/m³ | 123 days | 123 days |
| NO2, 24-hour mean above 25 µg/m³ | 10 days | none |

No EU limit, information or alert threshold was exceeded. WHO guidelines are health
recommendations, not law.

## Loading

Rows go to `raw.measurements`, one per sampling point and hour. Running the pipeline again
changes nothing; a row is only rewritten by a newer publication of the same hour. Invalid
measurements are kept as sent (`validity <= 0`). If one of the six source files is missing,
the extraction fails and nothing is loaded in that run.

```bash
docker compose exec postgres psql -U postgres -d warehouse -c "select count(*) from raw.measurements"
```

## Models (dbt)

| Model | Content |
|---|---|
| `stg_measurements` | Valid measurements with station and pollutant |
| `int_hourly` | Every hour between a series' first and last, so gaps are visible |
| `mart_daily` | Daily mean, min and max by Spanish local day (23 or 25 hours when clocks change); a day is complete with 75 % of its hours |
| `mart_completeness` | Valid hours per series and month |
| `mart_daily_values` | The daily figure each WHO guideline is compared with |
| `mart_exceedances` | One row per episode above a threshold |

The tables are in the `analytics` schema. `dbt build` runs the models and their data tests;
a separate task checks that the newest measured hour is not older than 48 hours.

## Thresholds and alerts

The rules are a dbt seed, [`dbt/seeds/limits.csv`](dbt/seeds/limits.csv), each with the dates
it applies to: EU limit values, information and alert thresholds, and the WHO 2021 short-term
guidelines. Directive (EU) 2024/2881 repeals 2008/50/EC on 12 December 2026 and lowers the
NO2 and SO2 alert thresholds, so both sets are kept and each hour is judged by the rules of its
day. The dates follow the directive; Spain's transposition has not been checked.

Each new episode adds one row to `alerting.alerts`. No notification is sent yet.

An episode above a limit value is not by itself a legal breach (limit values allow a number of
exceedances per year), a WHO guideline is a health recommendation rather than a law, and the
source data is not yet verified.

## Schedule

Every day at 10:00 Spanish time, with retries and time limits. It runs only while this stack
is running: if the machine was off at 10:00, the latest missed run starts when it comes back.
Earlier missed days need no catch-up, because each source file holds the whole year.

```bash
./scripts/history.sh   # the last runs and how long they took
```

## Limitations

- Airflow runs on one machine, not hosted; no notification is sent for alerts. The public report
  starts from an empty database on each run and keeps no alert history.
- GitHub may delay scheduled jobs, and disables them after 60 days without repository activity.
- Source data is provisional and may be corrected by the publisher.
- Each source file holds the current year only, so a run in early January may miss the last
  hours of December.
- Dates of the new EU thresholds follow the directive; Spain's transposition was not checked.

## Run it locally

Needs Docker.

```bash
./scripts/init-env.sh
docker compose up -d --build
```

Open http://localhost:8080 and sign in as `admin`. The password is generated by Airflow:

```bash
docker compose exec airflow-apiserver cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Unpause the `air_quality_daily` DAG in the UI to start the schedule, or trigger it by hand. To download without Airflow
(after the setup under Checks): `PYTHONPATH=src .venv/bin/python -m airquality.extract`.

Stop with `docker compose down`. This setup is meant for local use only.

## Checks

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/ruff check . && .venv/bin/pytest -q
./scripts/check-dags.sh   # with the stack running
```

The database tests are skipped unless `TEST_DATABASE_URL` points to a throwaway PostgreSQL
(they drop the `raw` schema, so never point it at data you want to keep):

```bash
docker run -d --rm --name airq-test-db -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:55432:5432 postgres:17-alpine
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/postgres .venv/bin/pytest -q
```
