"""Builds the dbt project on a small fixture. Needs TEST_DATABASE_URL (a throwaway database)."""

import datetime as dt
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import psycopg2
import pytest

from airquality.load import SCHEMA

DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL is not set")

DBT_DIR = Path(__file__).resolve().parents[1] / "dbt"
UTC = dt.UTC
# Clocks go back in Spain on 2026-10-25, so that local day has 25 hours.
DAY_START = dt.datetime(2026, 10, 24, 22, tzinfo=UTC)
GAP_HOUR, INVALID_HOUR = 3, 5


def run_sql(sql, rows=None):
    connection = psycopg2.connect(DSN)
    try:
        with connection, connection.cursor() as cursor:
            if rows is None:
                cursor.execute(sql)
            else:
                cursor.executemany(sql, rows)
            return cursor.fetchall() if cursor.description else None
    finally:
        connection.close()


@pytest.fixture(scope="module", autouse=True)
def built(tmp_path_factory):
    run_sql("DROP SCHEMA IF EXISTS raw CASCADE; DROP SCHEMA IF EXISTS analytics CASCADE")
    run_sql(SCHEMA)
    rows = []
    for hour in range(25):
        if hour == GAP_HOUR:
            continue
        start = DAY_START + dt.timedelta(hours=hour)
        invalid = hour == INVALID_HOUR
        rows.append(
            (
                "ES/SP_03065006_8_8",
                8,
                start,
                start + dt.timedelta(hours=1),
                -999 if invalid else 10,
                "ug.m-3",
                -1 if invalid else 1,
                3,
                dt.datetime(2026, 11, 1),
            )
        )
    run_sql(
        "INSERT INTO raw.measurements (sampling_point, pollutant_code, start_at, end_at, value,"
        " unit, validity, verification, result_time) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        rows,
    )

    url = urlsplit(DSN)
    scratch = tmp_path_factory.mktemp("dbt")
    env = os.environ | {
        "DBT_HOST": url.hostname,
        "DBT_PORT": str(url.port or 5432),
        "DBT_USER": url.username,
        "DBT_PASSWORD": url.password or "",
        "DBT_DBNAME": url.path.lstrip("/"),
        "DBT_TARGET_PATH": str(scratch / "target"),
        "DBT_LOG_PATH": str(scratch / "logs"),
    }
    dbt = shutil.which("dbt", path=str(Path(sys.executable).parent)) or shutil.which("dbt")
    assert dbt, "dbt is not installed (pip install -r requirements-dbt.txt)"
    result = subprocess.run(
        [dbt, "build", "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_gaps_and_invalid_hours_are_visible_but_have_no_value():
    [(hours, valid)] = run_sql("SELECT count(*), count(value_ugm3) FROM analytics.int_hourly")
    assert (hours, valid) == (25, 23)


def test_the_day_the_clocks_go_back_has_25_hours():
    [(date, in_day, valid, mean, complete)] = run_sql(
        "SELECT local_date, hours_in_day, valid_hours, mean_ugm3, is_complete"
        " FROM analytics.mart_daily"
    )
    assert (date, in_day, valid, mean, complete) == (dt.date(2026, 10, 25), 25, 23, 10.0, True)


def test_monthly_completeness():
    [(station, pollutant, percent)] = run_sql(
        "SELECT station_id, pollutant, valid_pct FROM analytics.mart_completeness"
    )
    assert (station, pollutant, float(percent)) == ("03065006", "NO2", 92.0)
