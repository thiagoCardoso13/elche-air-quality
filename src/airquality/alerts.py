"""Record one alert for every new exceedance episode found by dbt."""

import logging

import psycopg2

from airquality import config

log = logging.getLogger(__name__)

SCHEMA = """
CREATE SCHEMA IF NOT EXISTS alerting;
CREATE TABLE IF NOT EXISTS alerting.alerts (
    rule_id        text             NOT NULL,
    sampling_point text             NOT NULL,
    started_at     timestamptz      NOT NULL,
    ended_at       timestamptz      NOT NULL,
    station_id     text             NOT NULL,
    pollutant      text             NOT NULL,
    kind           text             NOT NULL,
    threshold_ugm3 double precision NOT NULL,
    peak_ugm3      double precision NOT NULL,
    detected_at    timestamptz      NOT NULL DEFAULT now(),
    PRIMARY KEY (rule_id, sampling_point, started_at)
);
"""

COLUMNS = (
    "rule_id, sampling_point, started_at, ended_at, station_id, pollutant, kind,"
    " threshold_ugm3, peak_ugm3"
)

INSERT_NEW = f"""
INSERT INTO alerting.alerts ({COLUMNS})
SELECT {COLUMNS} FROM analytics.mart_exceedances
ON CONFLICT (rule_id, sampling_point, started_at) DO NOTHING
RETURNING rule_id, station_id, started_at, peak_ugm3
"""

# An episode that is still running keeps one alert, with its end and peak brought up to date.
UPDATE_KNOWN = """
UPDATE alerting.alerts AS a
SET ended_at = e.ended_at, peak_ugm3 = e.peak_ugm3
FROM analytics.mart_exceedances AS e
WHERE (a.rule_id, a.sampling_point, a.started_at) = (e.rule_id, e.sampling_point, e.started_at)
  AND (a.ended_at, a.peak_ugm3) IS DISTINCT FROM (e.ended_at, e.peak_ugm3)
"""

LOG_LIMIT = 20


def raise_alerts(dsn: str | None = None) -> int:
    """Returns the number of new alerts. Alerts are history and are never deleted."""
    connection = psycopg2.connect(dsn or config.warehouse_dsn())
    try:
        with connection, connection.cursor() as cursor:
            cursor.execute(SCHEMA)
            cursor.execute(UPDATE_KNOWN)
            cursor.execute(INSERT_NEW)
            new = cursor.fetchall()
        for rule_id, station_id, started_at, peak in sorted(new, key=lambda r: r[2])[-LOG_LIMIT:]:
            log.warning(
                "%s at station %s from %s, peak %.1f µg/m³",
                rule_id,
                station_id,
                started_at.isoformat(),
                peak,
            )
        log.info("%s new alerts", len(new))
        return len(new)
    finally:
        connection.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise_alerts()
