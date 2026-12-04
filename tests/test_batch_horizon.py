"""Tests for the batch horizon: the latest sample a batch run has covered."""

import json
from datetime import datetime
from pathlib import Path

from batch.batch_daily_processor import compute_processed_until, load_day_records


def write_jsonl(path: Path, rows: list[dict]) -> Path:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def test_processed_until_is_latest_timestamp_in_file(tmp_path: Path) -> None:
    # Timestamps written out of order on purpose: the horizon is the max, not the last line.
    file_path = write_jsonl(
        tmp_path / "raw_ecg.jsonl",
        [
            {"patient_id": "PRUEBA-A", "ecg_value": 1.0, "timestamp": "2026-12-04T10:00:00.000000"},
            {"patient_id": "PRUEBA-B", "ecg_value": 4.0, "timestamp": "2026-12-04T10:00:05.250000"},
            {"patient_id": "PRUEBA-A", "ecg_value": 2.0, "timestamp": "2026-12-04T10:00:02.000000"},
        ],
    )

    df = load_day_records(str(file_path))

    assert len(df) == 3
    assert compute_processed_until(df) == datetime(2026, 12, 4, 10, 0, 5, 250000)


def test_processed_until_handles_timestamps_without_microseconds(tmp_path: Path) -> None:
    # datetime.isoformat() drops ".000000" when microsecond == 0. If such a value
    # comes first, pandas must not infer that format and discard the others as NaT.
    file_path = write_jsonl(
        tmp_path / "raw_ecg.jsonl",
        [
            {"patient_id": "PRUEBA-A", "ecg_value": 1.0, "timestamp": "2026-12-04T10:00:00"},
            {"patient_id": "PRUEBA-A", "ecg_value": 2.0, "timestamp": "2026-12-04T10:00:05.250000"},
        ],
    )

    assert compute_processed_until(load_day_records(str(file_path))) == datetime(2026, 12, 4, 10, 0, 5, 250000)


def test_processed_until_is_none_for_empty_data(tmp_path: Path) -> None:
    file_path = tmp_path / "raw_ecg.jsonl"
    file_path.write_text("", encoding="utf-8")

    assert compute_processed_until(load_day_records(str(file_path))) is None
