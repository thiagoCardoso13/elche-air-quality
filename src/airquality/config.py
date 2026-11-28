"""Settings for the data source."""

import os
from pathlib import Path

EEA_API_URL = "https://eeadmz1-downloads-api-appservice.azurewebsites.net/ParquetFile/urls"

# Files are only downloaded from the EEA storage account.
EEA_FILE_PREFIX = "https://eeadmz1batchservice02.blob.core.windows.net/airquality-p/"

# E2a: up-to-date, not yet verified measurements.
EEA_QUERY = {
    "countries": ["ES"],
    "cities": ["Elche/Elx"],
    "pollutants": ["NO2", "PM10", "PM2.5", "O3", "SO2"],
    "dataset": 1,
    "aggregationType": "hour",
}

# EEA pollutant codes, from the service's /Pollutant endpoint.
POLLUTANTS = {1: "SO2", 7: "O3", 8: "NO2"}

# Two stations (03065006, 03065007), three pollutants each. A missing one is an error.
EXPECTED_FILES = frozenset(
    f"SP_{station}_{series}.parquet"
    for station in ("03065006", "03065007")
    for series in ("1_38", "14_6", "8_8")
)

REQUIRED_COLUMNS = frozenset(
    {
        "Samplingpoint",
        "Pollutant",
        "Start",
        "End",
        "Value",
        "Unit",
        "Validity",
        "Verification",
        "ResultTime",
    }
)

# Hourly Start/End are stated by the EEA in fixed UTC+1, with no summer time.
SOURCE_UTC_OFFSET_HOURS = 1


def data_dir() -> Path:
    return Path(os.environ.get("AIRQUALITY_DATA_DIR", "data"))


def warehouse_dsn() -> str:
    dsn = os.environ.get("WAREHOUSE_DSN")
    if not dsn:
        raise RuntimeError("WAREHOUSE_DSN is not set")
    return dsn
