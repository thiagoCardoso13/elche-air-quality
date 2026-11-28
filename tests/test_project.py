from pathlib import Path

import yaml

from airquality import config

ROOT = Path(__file__).resolve().parents[1]


def test_query_asks_for_hourly_up_to_date_data():
    assert config.EEA_QUERY["dataset"] == 1
    assert config.EEA_QUERY["aggregationType"] == "hour"
    assert config.EEA_QUERY["cities"] == ["Elche/Elx"]


def test_airflow_ui_is_only_reachable_from_this_machine():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    ports = [p for s in compose["services"].values() for p in s.get("ports", [])]
    assert ports and all(p.startswith("127.0.0.1:") for p in ports)


def test_image_and_docker_context_stay_in_sync():
    assert "!requirements.txt" in (ROOT / ".dockerignore").read_text()
    assert "apache/airflow:3.4.0-python3.12" in (ROOT / "docker" / "Dockerfile").read_text()


def test_scripts_run_by_docker_and_ci_are_executable():
    # A non-executable init script stops PostgreSQL from starting with the mounted volume.
    for name in (
        "docker/postgres/init.sh",
        "scripts/init-env.sh",
        "scripts/check-dags.sh",
        "scripts/history.sh",
    ):
        assert (ROOT / name).stat().st_mode & 0o111, name


def test_services_come_back_after_a_reboot_but_the_migration_runs_once():
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
    assert services.pop("airflow-init")["restart"] == "no"
    assert {service["restart"] for service in services.values()} == {"unless-stopped"}
