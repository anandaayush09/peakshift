import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from smartmeters.ingest import extract_zip, ingest, main
from smartmeters.spark import get_spark

FIXTURE = Path(__file__).parent / "fixtures" / "lcl_sample.csv"


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    parquet_dir = tmp_path_factory.mktemp("parquet")
    return ingest(FIXTURE, parquet_dir), parquet_dir


def test_every_csv_row_is_kept(run):
    summary, _ = run

    assert summary["csv_rows"] == 10
    assert summary["parquet_rows"] == 10
    assert summary["rows_match"]


def test_problem_rows_are_counted_not_dropped(run):
    summary, _ = run

    assert summary["kwh_null_literal"] == 1
    assert summary["kwh_unparsed_other"] == 1
    assert summary["ts_unparsed"] == 1


def test_duplicates_are_counted(run):
    summary, _ = run

    # Two repeated keys: one repeats the kWh too (exact), one has a different kWh (key only).
    assert summary["key_duplicates"] == 2
    assert summary["exact_duplicates"] == 1


def test_rows_by_group_and_year(run):
    summary, _ = run

    assert summary["rows_by_group_year"] == {"Std|2012": 5, "ToU|2013": 4, "ToU|None": 1}


def test_partitioned_by_year_and_month(run):
    _, parquet_dir = run

    folders = {p.name for p in parquet_dir.glob("year=*/month=*")}

    assert {"month=10", "month=1", "month=2"} <= folders


def test_kwh_is_typed_and_padding_is_trimmed(run):
    _, parquet_dir = run
    readings = get_spark("test").read.parquet(str(parquet_dir))

    first = readings.where("household_id = 'MAC900001' AND ts = '2012-10-12 00:30:00'").first()

    assert first.kwh == 0.5


def make_zip(path: Path) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("readings.csv", "a,b\n1,2\n")
    return path


def test_extract_zip_returns_the_csv_and_clears_a_leftover_partial_folder(tmp_path):
    out_dir = tmp_path / "lcl"
    leftover = tmp_path / "lcl.partial"
    leftover.mkdir()
    (leftover / "old.csv").write_text("stale")

    csv_path = extract_zip(make_zip(tmp_path / "data.zip"), out_dir)

    assert csv_path == out_dir / "readings.csv"
    assert csv_path.read_text() == "a,b\n1,2\n"
    assert not leftover.exists()


def test_main_extracts_ingests_and_writes_the_summary(tmp_path):
    zip_path = tmp_path / "data.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(FIXTURE, "lcl_sample.csv")
    summary_path = tmp_path / "results" / "summary.json"

    main(zip_path, tmp_path / "interim", tmp_path / "parquet", summary_path)

    summary = json.loads(summary_path.read_text())
    assert summary["csv_rows"] == summary["parquet_rows"] == 10
    assert summary["rows_match"] is True
    assert summary["extract_seconds"] >= 0
    assert (tmp_path / "parquet").is_dir()


def test_stopped_extraction_leaves_no_folder_that_a_rerun_would_trust(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "7z")

    monkeypatch.setattr("smartmeters.ingest.subprocess.run", fail)
    out_dir = tmp_path / "lcl"

    with pytest.raises(subprocess.CalledProcessError):
        extract_zip(make_zip(tmp_path / "data.zip"), out_dir)

    assert not out_dir.exists()
