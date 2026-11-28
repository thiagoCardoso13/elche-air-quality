# Elche air quality pipeline: plan

Daily pipeline that downloads hourly air quality measurements for Elche (Spain), loads
them into PostgreSQL, models and tests them with dbt, and raises alerts when a limit is
exceeded. Orchestrated by Apache Airflow, started with a single `docker compose up`.

## Goal

Show data engineering skills with something that can be checked: orchestration (Airflow),
modelling and data tests (dbt), Docker Compose, PostgreSQL and CI. Everything must be free.

## Data source

European Environment Agency (EEA) air quality download service, up-to-date dataset
(E2a, `dataset: 1`). No API key.

1. `POST https://eeadmz1-downloads-api-appservice.azurewebsites.net/ParquetFile/urls`
   with country `ES`, city `Elche/Elx`, `aggregationType: hour` returns Parquet links.
2. Each file holds one sampling point (station + pollutant) for the current year.

Checked on 2026-11-28:

- Two stations: `03065006` and `03065007`, six files in total.
- One file opened, `SP_03065006_8_8.parquet` (NO2, 101 KB): 7955 hourly rows from
  2026-01-01 to 2026-11-28 12:00, last published the same day at 13:41.
- Columns: `Samplingpoint, Pollutant, Start, End, Value, Unit, AggType, Validity,
  Verification, ResultTime, DataCapture, FkObservationLog`.
- 235 rows have `Validity = -1`; the latest one has the placeholder value `-999`.
- `Value` arrives as a decimal object and needs an explicit numeric cast.
- All rows are `Verification = 3` (not verified yet).

Confirmed in phase 1 (all six files downloaded on 2026-11-28):

- Each station has NO2 (code 8), O3 (code 7) and SO2 (code 1), in µg/m³: about 7950 hourly
  rows per file, no duplicated hours, no negative valid values.
- **No PM10 / PM2.5 in this feed.** This does not mean they are not measured: the regional
  network's reports list particulates for station 03065007 (Elx - Parc de Bombers).
- Sampling points do not update at the same time (one was two hours behind the others).
- Hourly `Start` / `End` are in fixed UTC+1, without summer time, as stated by the EEA
  download service (taken from a search result quoting that page). Consistent with the data:
  at 14:04 UTC the newest hour already ended at 15:00.
- Reuse: EEA material is CC BY, free if the European Environment Agency is credited (from
  search results quoting the EEA copyright page and legal notice; re-read before publishing).

Still open:

- Name, coordinates and type of station 03065006 (03065007 is an urban traffic station).
- Each file holds the current year only, so the last hours of December may need the
  verified dataset after the new year.

## Architecture

```
EEA API -> Airflow DAG: extract -> raw Parquet -> load (upsert) -> PostgreSQL raw
        -> dbt build (staging -> intermediate -> marts + tests) -> alert check
```

- **Idempotent loads:** key `(sampling_point, start_at)`, newer `ResultTime` wins. Each
  file contains the year to date, so a missed day is recovered by the next run.
- **Invalid values:** kept in raw, excluded in staging.
- **Layers:** `stg_measurements`, `int_hourly` (gaps made explicit), `mart_daily`,
  `mart_exceedances`, `mart_completeness`.
- **Timestamps:** stored as `timestamptz`, converted from fixed UTC+1.
- **dbt tests:** uniqueness, not null, accepted pollutants, non-negative values,
  freshness of the source.
- **Alerts:** rows in an `alerts` table first; a free notification channel later.

## Limits to alert on

To be verified against the official texts in phase 4 and kept in a dbt seed:

| Pollutant | Rule | Value (µg/m³) |
|---|---|---|
| NO2 | EU hourly limit / alert threshold | 200 / 400 |
| O3 | EU information / alert threshold (1 h) | 180 / 240 |
| SO2 | EU hourly limit | 350 |
| NO2 | WHO 2021 guideline, 24 h mean | 25 |
| SO2 | WHO 2021 guideline, 24 h mean | 40 |
| O3 | WHO 2021 guideline, 8 h mean | 100 |

## Phases

| Phase | Content | Done when |
|---|---|---|
| 0 | Repo skeleton, Docker Compose (Airflow + PostgreSQL), lint, tests, CI | `docker compose up` shows an empty DAG in the Airflow UI; CI green |
| 1 | Extraction, open questions above answered | Six files downloaded; unit tests with a small fixture |
| 2 | Load into PostgreSQL | Running twice gives the same row count |
| 3 | dbt models and tests | `dbt build` passes |
| 4 | Exceedances and alerts | A fixture above a limit creates exactly one alert |
| 5 | Daily schedule, retries, run history | Several consecutive scheduled runs recorded |
| 6 | README with diagram, screenshots and GIF; publish | Public repo, CI green |

## Open decision: public demo

Airflow needs an always-on machine, and no free hosting for it has been chosen. Proposal
for phase 6: a scheduled GitHub Actions job runs the same extraction and dbt models and
publishes a static report to GitHub Pages, while Airflow stays the local orchestrator.
The README must say so plainly.
