"""Write a self-contained HTML report from the dbt marts."""

import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg2

from airquality import config

log = logging.getLogger(__name__)

TEMPLATE = Path(__file__).with_name("report_template.html")
MADRID = ZoneInfo("Europe/Madrid")

# The daily figure shown for each pollutant, and the WHO guideline it is compared with.
CHARTS = [
    ("O3", "8h_max", "who_o3_8h", "Ozone", "highest 8-hour mean of each day"),
    ("NO2", "24h", "who_no2_24h", "Nitrogen dioxide", "daily 24-hour mean"),
    ("SO2", "24h", "who_so2_24h", "Sulphur dioxide", "daily 24-hour mean"),
]


def collect(connection) -> dict:
    """Read everything the report shows. Figures cover the newest year in the data."""
    with connection, connection.cursor() as cursor:
        cursor.execute("SELECT max(start_at), max(local_date) FROM analytics.int_hourly")
        newest, last_date = cursor.fetchone()
        if newest is None:
            raise RuntimeError("there is no data to report")
        first_date = last_date.replace(month=1, day=1)

        cursor.execute("SELECT DISTINCT station_id FROM analytics.int_hourly ORDER BY 1")
        stations = [row[0] for row in cursor.fetchall()]

        charts = []
        for pollutant, averaging, rule_id, title, measure in CHARTS:
            cursor.execute(
                "SELECT threshold_ugm3 FROM analytics.limits WHERE rule_id = %s", (rule_id,)
            )
            [guideline] = cursor.fetchone()
            cursor.execute(
                "SELECT station_id, local_date, value_ugm3 FROM analytics.mart_daily_values"
                " WHERE pollutant = %s AND averaging = %s AND local_date >= %s"
                " ORDER BY local_date",
                (pollutant, averaging, first_date),
            )
            values = {station: {} for station in stations}
            for station, day, value in cursor.fetchall():
                values[station][day.isoformat()] = round(value, 1)
            charts.append(
                {
                    "pollutant": pollutant,
                    "title": title,
                    "measure": measure,
                    "guideline": guideline,
                    "values": values,
                    "days": {s: len(v) for s, v in values.items()},
                    "above": {s: sum(x > guideline for x in v.values()) for s, v in values.items()},
                }
            )

        cursor.execute(
            "SELECT count(*) FROM analytics.mart_exceedances"
            " WHERE kind <> 'who_guideline' AND started_at >= %s",
            (datetime.combine(first_date, datetime.min.time(), MADRID),),
        )
        [eu_episodes] = cursor.fetchone()

        cursor.execute(
            "SELECT station_id, pollutant, sum(valid_hours), sum(hours)"
            " FROM analytics.mart_completeness WHERE month >= %s GROUP BY 1, 2 ORDER BY 1, 2",
            (first_date,),
        )
        completeness = [
            {"station": s, "pollutant": p, "valid_pct": round(float(100 * valid / hours), 1)}
            for s, p, valid, hours in cursor.fetchall()
        ]

    return {
        "from": first_date.isoformat(),
        "to": last_date.isoformat(),
        "newest_hour": newest.astimezone(MADRID).strftime("%Y-%m-%d %H:%M"),
        "stations": stations,
        "charts": charts,
        "eu_episodes": eu_episodes,
        "completeness": completeness,
    }


def render(data: dict, generated_at: datetime) -> str:
    data = data | {"generated_at": generated_at.astimezone(MADRID).strftime("%Y-%m-%d %H:%M")}
    # "<" is escaped so that no value can close the script element holding the data.
    payload = json.dumps(data).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", payload)


def write_report(target: Path, dsn: str | None = None) -> None:
    connection = psycopg2.connect(dsn or config.warehouse_dsn())
    try:
        data = collect(connection)
    finally:
        connection.close()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(data, datetime.now(MADRID)), encoding="utf-8")
    log.info("report written to %s (newest hour %s)", target, data["newest_hour"])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    write_report(Path(sys.argv[1] if len(sys.argv) > 1 else "site/index.html"))
