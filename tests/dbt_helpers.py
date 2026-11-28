"""Shared by the tests that build the dbt project on a throwaway database."""

import datetime as dt
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import psycopg2

from airquality.load import SCHEMA

DSN = os.environ.get("TEST_DATABASE_URL")
DBT_DIR = Path(__file__).resolve().parents[1] / "dbt"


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


def reset_database():
    run_sql(
        "DROP SCHEMA IF EXISTS raw CASCADE; DROP SCHEMA IF EXISTS analytics CASCADE;"
        " DROP SCHEMA IF EXISTS alerting CASCADE"
    )
    run_sql(SCHEMA)


def insert_hours(sampling_point, code, first, values):
    """values: one per hour from `first`; None leaves a gap."""
    rows = []
    for offset, value in enumerate(values):
        if value is None:
            continue
        start = first + dt.timedelta(hours=offset)
        validity = -1 if value == -999 else 1
        rows.append(
            (
                sampling_point,
                code,
                start,
                start + dt.timedelta(hours=1),
                value,
                "ug.m-3",
                validity,
                3,
                dt.datetime(2026, 11, 1),
            )
        )
    run_sql(
        "INSERT INTO raw.measurements (sampling_point, pollutant_code, start_at, end_at, value,"
        " unit, validity, verification, result_time) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        rows,
    )


def dbt_build(scratch: Path):
    url = urlsplit(DSN)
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
