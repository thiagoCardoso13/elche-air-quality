"""Builds the dbt project on a small fixture. Needs TEST_DATABASE_URL (a throwaway database)."""

import datetime as dt

import pytest
from dbt_helpers import DSN, dbt_build, insert_hours, reset_database, run_sql

pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL is not set")

# Clocks go back in Spain on 2026-10-25, so that local day has 25 hours.
DAY_START = dt.datetime(2026, 10, 24, 22, tzinfo=dt.UTC)


@pytest.fixture(scope="module", autouse=True)
def built(tmp_path_factory):
    reset_database()
    values = [10] * 25
    values[3] = None  # gap
    values[5] = -999  # invalid
    insert_hours("ES/SP_03065006_8_8", 8, DAY_START, values)
    dbt_build(tmp_path_factory.mktemp("dbt"))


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
