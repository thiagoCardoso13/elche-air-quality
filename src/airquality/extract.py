"""Download the current-year Parquet file of every Elche sampling point."""

import logging
import os
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests

from airquality import config

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 90


class ExtractError(RuntimeError):
    """The source answered with something the pipeline cannot use."""


def file_name(url: str) -> str:
    return url.rsplit("/", 1)[-1]


def list_files(session: requests.Session) -> list[str]:
    """Ask the EEA service which Parquet files match the Elche query."""
    response = session.post(config.EEA_API_URL, json=config.EEA_QUERY, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    lines = [line.strip() for line in response.content.decode("utf-8-sig").splitlines()]
    urls = [line for line in lines if line.startswith("https://")]
    if not urls:
        raise ExtractError("the EEA service returned no files")
    for url in urls:
        if not url.startswith(config.EEA_FILE_PREFIX) or not url.endswith(".parquet"):
            raise ExtractError(f"unexpected file address: {url}")
    return sorted(urls)


def inspect_file(path: Path) -> dict:
    """Check a downloaded file and summarise it."""
    try:
        table = pq.read_table(path)
    except Exception as error:
        raise ExtractError(f"{path.name} is not a readable Parquet file") from error
    missing = config.REQUIRED_COLUMNS - set(table.column_names)
    if missing:
        raise ExtractError(f"{path.name} lacks columns: {sorted(missing)}")
    if table.num_rows == 0:
        raise ExtractError(f"{path.name} has no rows")
    return {"rows": table.num_rows, "last_start": pc.max(table["Start"]).as_py().isoformat()}


def download(session: requests.Session, url: str, target_dir: Path) -> dict:
    """Download one file. The previous copy is only replaced by a file that passes the checks."""
    name = file_name(url)
    response = session.get(url, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    partial = target_dir / f".{name}.part"
    partial.write_bytes(response.content)
    try:
        summary = inspect_file(partial)
    except ExtractError as error:
        partial.unlink()
        raise ExtractError(f"{name}: {error}") from error
    os.replace(partial, target_dir / name)
    return {"file": name, **summary}


def extract(data_dir: Path | None = None, session: requests.Session | None = None) -> list[dict]:
    """Download every available file into <data_dir>/raw and return one summary per file."""
    target_dir = (data_dir or config.data_dir()) / "raw"
    target_dir.mkdir(parents=True, exist_ok=True)
    session = session or requests.Session()

    urls = list_files(session)
    summaries = []
    for url in urls:
        summary = download(session, url, target_dir)
        log.info("%(file)s: %(rows)s rows, last hour starts %(last_start)s", summary)
        summaries.append(summary)

    # Checked after downloading, so the files that do exist are still refreshed.
    missing = config.EXPECTED_FILES - {file_name(url) for url in urls}
    if missing:
        raise ExtractError(f"expected files not offered by the source: {sorted(missing)}")
    return summaries


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    extract()
