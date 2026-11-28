"""Runs against a real PostgreSQL. Set TEST_DATABASE_URL to a throwaway database."""

import datetime as dt
import os
from decimal import Decimal

import psycopg2
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from airquality.load import load

DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL is not set")

FIRST = dt.datetime(2026, 7, 1, 12)


def write(data_dir, values, published, validity=None):
    rows = len(values)
    start = [FIRST + dt.timedelta(hours=i) for i in range(rows)]
    (data_dir / "raw").mkdir(exist_ok=True)
    pq.write_table(
        pa.table(
            {
                "Samplingpoint": ["ES/SP_test"] * rows,
                "Pollutant": pa.array([8] * rows, pa.int32()),
                "Start": start,
                "End": [s + dt.timedelta(hours=1) for s in start],
                "Value": pa.array(values, pa.decimal128(38, 18)),
                "Unit": ["ug.m-3"] * rows,
                "Validity": validity or [1] * rows,
                "Verification": [3] * rows,
                "ResultTime": [published] * rows,
            }
        ),
        data_dir / "raw" / "SP_test.parquet",
    )


def query(sql):
    connection = psycopg2.connect(DSN)
    try:
        with connection, connection.cursor() as cursor:
            cursor.execute(sql)
            return cursor.fetchall()
    finally:
        connection.close()


@pytest.fixture(autouse=True)
def empty_database():
    connection = psycopg2.connect(DSN)
    with connection, connection.cursor() as cursor:
        cursor.execute("DROP SCHEMA IF EXISTS raw CASCADE")
    connection.close()


def values():
    return [row[0] for row in query("SELECT value FROM raw.measurements ORDER BY start_at")]


def test_loading_twice_changes_nothing(tmp_path):
    write(tmp_path, [Decimal(10), Decimal(20)], dt.datetime(2026, 7, 2))

    assert load(tmp_path, DSN) == {"SP_test.parquet": 2}
    assert load(tmp_path, DSN) == {"SP_test.parquet": 0}
    assert values() == [10, 20]


def test_only_a_newer_publication_replaces_a_value(tmp_path):
    write(tmp_path, [Decimal(10)], dt.datetime(2026, 7, 2))
    load(tmp_path, DSN)

    write(tmp_path, [Decimal(99)], dt.datetime(2026, 7, 1))
    assert load(tmp_path, DSN) == {"SP_test.parquet": 0}
    assert values() == [10]

    write(tmp_path, [Decimal(12), Decimal(30)], dt.datetime(2026, 7, 3))
    assert load(tmp_path, DSN) == {"SP_test.parquet": 2}
    assert values() == [12, 30]


def test_source_hours_are_fixed_utc_plus_one_even_in_summer(tmp_path):
    write(tmp_path, [Decimal(10)], dt.datetime(2026, 7, 2))
    load(tmp_path, DSN)

    [(utc,)] = query("SELECT (start_at AT TIME ZONE 'UTC')::text FROM raw.measurements")
    assert utc == "2026-07-01 11:00:00"


def test_invalid_and_empty_values_are_kept_as_sent(tmp_path):
    write(tmp_path, [Decimal(-999), None], dt.datetime(2026, 7, 2), validity=[-1, -1])
    load(tmp_path, DSN)

    assert values() == [-999, None]
