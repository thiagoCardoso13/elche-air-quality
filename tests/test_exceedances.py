"""Exceedance rules and alerts. Needs TEST_DATABASE_URL (a throwaway database)."""

import datetime as dt

import pytest
from dbt_helpers import DSN, dbt_build, insert_hours, reset_database, run_sql

from airquality.alerts import raise_alerts

pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL is not set")

NO2, O3 = "ES/SP_03065006_8_8", "ES/SP_03065006_14_6"


def noon(month, day):
    return dt.datetime(2026, month, day, 10, tzinfo=dt.UTC)


@pytest.fixture(scope="module", autouse=True)
def built(tmp_path_factory):
    reset_database()
    # Three hours above 200 under the old rules, then under the new ones.
    insert_hours(NO2, 8, noon(7, 1), [210, 230, 220])
    insert_hours(NO2, 8, noon(12, 15), [210, 230, 220])
    # Two hours are not enough for an alert threshold.
    insert_hours(NO2, 8, noon(12, 20), [210, 210])
    # Exactly on the threshold is not above it.
    insert_hours(NO2, 8, noon(8, 1), [200])
    # A full local day of ozone at 120: above the 8-hour guideline only.
    insert_hours(O3, 7, dt.datetime(2026, 6, 9, 22, tzinfo=dt.UTC), [120] * 24)
    dbt_build(tmp_path_factory.mktemp("dbt"))


def episodes(where):
    return run_sql(
        "SELECT rule_id, (started_at AT TIME ZONE 'UTC')::text FROM analytics.mart_exceedances"
        f" WHERE {where} ORDER BY 1, 2"
    )


def test_consecutive_hours_are_one_episode_under_the_rules_of_that_day():
    assert episodes("averaging = '1h'") == [
        ("eu_no2_alert_2024", "2026-12-15 10:00:00"),
        ("eu_no2_hourly_limit", "2026-07-01 10:00:00"),
        ("eu_no2_hourly_limit", "2026-12-15 10:00:00"),
        ("eu_no2_hourly_limit", "2026-12-20 10:00:00"),
        ("eu_no2_information_2024", "2026-12-15 10:00:00"),
        ("eu_no2_information_2024", "2026-12-20 10:00:00"),
    ]


def test_eight_hour_guideline_needs_a_nearly_complete_day():
    assert episodes("pollutant = 'O3'") == [("who_o3_8h", "2026-06-09 22:00:00")]


def test_incomplete_days_give_no_daily_exceedance():
    assert episodes("rule_id = 'who_no2_24h'") == []


def test_each_episode_raises_exactly_one_alert():
    [(expected,)] = run_sql("SELECT count(*) FROM analytics.mart_exceedances")

    assert raise_alerts(DSN) == expected
    assert raise_alerts(DSN) == 0
    assert run_sql("SELECT count(*) FROM alerting.alerts") == [(expected,)]


def test_a_longer_episode_updates_its_alert():
    raise_alerts(DSN)
    run_sql("UPDATE analytics.mart_exceedances SET peak_ugm3 = 999 WHERE rule_id = 'who_o3_8h'")

    assert raise_alerts(DSN) == 0
    assert run_sql("SELECT peak_ugm3 FROM alerting.alerts WHERE rule_id = 'who_o3_8h'") == [(999,)]
