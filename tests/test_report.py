"""The public report. The database test needs TEST_DATABASE_URL (a throwaway database)."""

import datetime as dt
import json

import psycopg2
import pytest
from dbt_helpers import DSN, dbt_build, insert_hours, reset_database

from airquality.report import collect, render

NOW = dt.datetime(2026, 11, 28, 12, tzinfo=dt.UTC)


def embedded_data(page):
    start = page.index('type="application/json">') + len('type="application/json">')
    return json.loads(page[start : page.index("</script>", start)])


def test_values_cannot_break_out_of_the_data_element():
    page = render({"stations": ["</script><script>alert(1)</script>"]}, NOW)

    assert "<script>alert(1)" not in page
    assert embedded_data(page)["stations"] == ["</script><script>alert(1)</script>"]


@pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL is not set")
def test_report_counts_days_above_the_guideline(tmp_path):
    reset_database()
    # Two full Spanish days of ozone: one above the 100 guideline, one below.
    insert_hours(
        "ES/SP_03065006_14_6", 7, dt.datetime(2026, 6, 9, 22, tzinfo=dt.UTC), [120] * 24 + [50] * 24
    )
    dbt_build(tmp_path)

    connection = psycopg2.connect(DSN)
    try:
        data = collect(connection)
    finally:
        connection.close()

    ozone = data["charts"][0]
    assert ozone["pollutant"] == "O3"
    assert ozone["days"] == {"03065006": 2}
    # The second day starts with windows that still contain the high hours of the first.
    assert ozone["above"] == {"03065006": 2}
    assert data["eu_episodes"] == 0
    assert (data["from"], data["to"]) == ("2026-01-01", "2026-06-11")
    assert embedded_data(render(data, NOW))["completeness"][0]["valid_pct"] == 100.0
