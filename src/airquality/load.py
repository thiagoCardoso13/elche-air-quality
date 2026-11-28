"""Load the downloaded Parquet files into PostgreSQL. Running it again changes nothing."""

import csv
import io
import logging
from datetime import timedelta, timezone
from pathlib import Path

import psycopg2
import pyarrow.parquet as pq

from airquality import config

log = logging.getLogger(__name__)

SOURCE_TZ = timezone(timedelta(hours=config.SOURCE_UTC_OFFSET_HOURS))

SCHEMA = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.measurements (
    sampling_point text        NOT NULL,
    pollutant_code integer     NOT NULL,
    start_at       timestamptz NOT NULL,
    end_at         timestamptz NOT NULL,
    value          numeric,
    unit           text        NOT NULL,
    validity       integer     NOT NULL,
    verification   integer     NOT NULL,
    -- publication time as sent by the source, whose time zone is not documented
    result_time    timestamp   NOT NULL,
    loaded_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (sampling_point, start_at)
);
"""

COLUMNS = (
    "sampling_point, pollutant_code, start_at, end_at, value, unit, validity, verification,"
    " result_time"
)

# A row is only rewritten by a newer publication of the same hour.
UPSERT = f"""
INSERT INTO raw.measurements AS m ({COLUMNS})
SELECT DISTINCT ON (sampling_point, start_at) {COLUMNS}
FROM incoming
ORDER BY sampling_point, start_at, result_time DESC
ON CONFLICT (sampling_point, start_at) DO UPDATE SET
    pollutant_code = excluded.pollutant_code,
    end_at = excluded.end_at,
    value = excluded.value,
    unit = excluded.unit,
    validity = excluded.validity,
    verification = excluded.verification,
    result_time = excluded.result_time,
    loaded_at = now()
WHERE excluded.result_time > m.result_time
"""


def to_csv(path: Path) -> io.StringIO:
    """Read one source file as CSV rows in the order of COLUMNS."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for row in pq.read_table(path).to_pylist():
        writer.writerow(
            [
                row["Samplingpoint"],
                row["Pollutant"],
                row["Start"].replace(tzinfo=SOURCE_TZ).isoformat(),
                row["End"].replace(tzinfo=SOURCE_TZ).isoformat(),
                row["Value"],  # None is written as an empty field, which COPY reads as NULL
                row["Unit"],
                row["Validity"],
                row["Verification"],
                row["ResultTime"].isoformat(),
            ]
        )
    buffer.seek(0)
    return buffer


def load_file(connection, path: Path) -> int:
    """Upsert one file in its own transaction. Returns the number of new or updated rows."""
    with connection, connection.cursor() as cursor:
        cursor.execute(
            "CREATE TEMP TABLE incoming (LIKE raw.measurements INCLUDING DEFAULTS) ON COMMIT DROP"
        )
        cursor.copy_expert(f"COPY incoming ({COLUMNS}) FROM STDIN WITH (FORMAT csv)", to_csv(path))
        cursor.execute(UPSERT)
        return cursor.rowcount


def load(data_dir: Path | None = None, dsn: str | None = None) -> dict[str, int]:
    """Load every file in <data_dir>/raw. Returns changed rows per file."""
    files = sorted(((data_dir or config.data_dir()) / "raw").glob("*.parquet"))
    if not files:
        raise RuntimeError("no downloaded files to load")
    connection = psycopg2.connect(dsn or config.warehouse_dsn())
    try:
        with connection, connection.cursor() as cursor:
            cursor.execute(SCHEMA)
        changed = {}
        for path in files:
            changed[path.name] = load_file(connection, path)
            log.info("%s: %s rows new or updated", path.name, changed[path.name])
        return changed
    finally:
        connection.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    load()
