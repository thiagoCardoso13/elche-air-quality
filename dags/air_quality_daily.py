"""Daily air quality pipeline for Elche. Extract, load, model and alert, once a day."""

from datetime import timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, task

DBT = (
    "/opt/airflow/dbt-venv/bin/dbt {command}"
    " --project-dir /opt/airflow/dbt --profiles-dir /opt/airflow/dbt"
)

with DAG(
    dag_id="air_quality_daily",
    description="Hourly air quality measurements for Elche, processed once a day",
    start_date=pendulum.datetime(2026, 11, 1, tz="Europe/Madrid"),
    # 10:00 Spanish time. No catch-up: each source file holds the whole year, so one run
    # recovers every missed day.
    schedule="0 10 * * *",
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=1),
    default_args={"execution_timeout": timedelta(minutes=15)},
    tags=["air-quality", "elche"],
):

    @task(retries=3, retry_delay=timedelta(minutes=5))
    def extract_files() -> list[dict]:
        from airquality.extract import extract

        return extract()

    @task(retries=2, retry_delay=timedelta(minutes=1))
    def load_files() -> dict[str, int]:
        from airquality.load import load

        return load()

    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=DBT.format(command="build"),
        retries=1,
        retry_delay=timedelta(minutes=1),
    )

    @task(retries=2, retry_delay=timedelta(minutes=1))
    def raise_alerts() -> int:
        from airquality.alerts import raise_alerts

        return raise_alerts()

    # Separate from the build: stale source data fails the run but the models still refresh.
    source_freshness = BashOperator(
        task_id="source_freshness", bash_command=DBT.format(command="source freshness")
    )

    extract_files() >> load_files() >> [dbt_build, source_freshness]
    dbt_build >> raise_alerts()
