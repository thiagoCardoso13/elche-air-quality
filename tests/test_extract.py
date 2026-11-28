import datetime as dt
import io

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from airquality import config
from airquality.extract import ExtractError, extract, list_files


def parquet_bytes(rows=2, drop=()):
    start = [dt.datetime(2026, 1, 1, hour) for hour in range(rows)]
    columns = {
        "Samplingpoint": ["ES/SP_test"] * rows,
        "Pollutant": [8] * rows,
        "Start": start,
        "End": [s + dt.timedelta(hours=1) for s in start],
        "Value": [10.0] * rows,
        "Unit": ["ug.m-3"] * rows,
        "Validity": [1] * rows,
        "Verification": [3] * rows,
        "ResultTime": [dt.datetime(2026, 1, 2)] * rows,
    }
    for name in drop:
        del columns[name]
    buffer = io.BytesIO()
    pq.write_table(pa.table(columns), buffer)
    return buffer.getvalue()


class Response:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self, names=None, content=None, listing=None):
        names = sorted(config.EXPECTED_FILES) if names is None else names
        urls = [f"{config.EEA_FILE_PREFIX}ES/{name}" for name in names]
        self.listing = listing or "\r\n".join(["﻿ParquetFileUrl", *urls]).encode("utf-8")
        self.content = parquet_bytes() if content is None else content

    def post(self, url, json, timeout):
        return Response(self.listing)

    def get(self, url, timeout):
        return Response(self.content)


def test_extract_saves_every_file_and_summarises_it(tmp_path):
    summaries = extract(tmp_path, FakeSession())

    assert {s["file"] for s in summaries} == config.EXPECTED_FILES
    assert {p.name for p in (tmp_path / "raw").iterdir()} == config.EXPECTED_FILES
    assert summaries[0]["rows"] == 2
    assert summaries[0]["last_start"] == "2026-01-01T01:00:00"


@pytest.mark.parametrize(
    "bad", [b"<html>error</html>", parquet_bytes(rows=0), parquet_bytes(drop=["Value"])]
)
def test_a_bad_download_keeps_the_previous_copy(tmp_path, bad):
    extract(tmp_path, FakeSession())
    before = {p.name: p.read_bytes() for p in (tmp_path / "raw").iterdir()}

    with pytest.raises(ExtractError):
        extract(tmp_path, FakeSession(content=bad))

    assert {p.name: p.read_bytes() for p in (tmp_path / "raw").iterdir()} == before


def test_a_missing_sampling_point_fails_after_saving_the_others(tmp_path):
    names = sorted(config.EXPECTED_FILES)[1:]

    with pytest.raises(ExtractError, match="not offered"):
        extract(tmp_path, FakeSession(names=names))

    assert len(list((tmp_path / "raw").iterdir())) == len(names)


@pytest.mark.parametrize(
    "listing", [b"ParquetFileUrl\r\n", b"ParquetFileUrl\r\nhttps://example.com/a.parquet\r\n"]
)
def test_empty_or_foreign_listings_are_rejected(listing):
    with pytest.raises(ExtractError):
        list_files(FakeSession(listing=listing))
