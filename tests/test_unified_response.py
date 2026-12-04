"""Tests for the /unified response builder (no database needed)."""

from datetime import date, datetime

from serving.query_api import build_unified_response

NOW = datetime(2026, 12, 4, 12, 0, 0)
HISTORY = [{"fecha": date(2026, 12, 4), "total_muestras": 3, "promedio_ecg": 2.0, "max_ecg": 3.0, "min_ecg": 1.0}]
# Same shape and order (newest first) as the cardiac_anomalies query.
ALERTS = [
    {"timestamp": datetime(2026, 12, 4, 11, 59, 50), "ecg_value": 1.5},
    {"timestamp": datetime(2026, 12, 4, 11, 59, 0), "ecg_value": 1.4},
    {"timestamp": datetime(2026, 12, 4, 11, 0, 0), "ecg_value": 1.3},
]


def test_existing_contract_is_preserved() -> None:
    last_run = {"run_at": NOW, "processed_until": NOW}

    response = build_unified_response("PACIENTE-100", HISTORY, ALERTS, last_run, NOW)

    assert response["patient_id"] == "PACIENTE-100"
    assert response["architecture_principle"] == "Lambda Merge (Batch Precision + Speed Immediacy)"
    assert response["clinical_view"] == {
        "historical_trend_batch": HISTORY,
        "critical_alerts_today_speed": ALERTS,
    }


def test_horizon_splits_alerts_and_reports_age() -> None:
    # Batch covered data up to 11:59:30, i.e. 30 s before NOW.
    last_run = {"run_at": datetime(2026, 12, 4, 11, 59, 40), "processed_until": datetime(2026, 12, 4, 11, 59, 30)}

    horizon = build_unified_response("PACIENTE-100", HISTORY, ALERTS, last_run, NOW)["batch_horizon"]

    assert horizon["status"] == "ok"
    assert horizon["processed_until"] == datetime(2026, 12, 4, 11, 59, 30)
    assert horizon["last_run_at"] == datetime(2026, 12, 4, 11, 59, 40)
    assert horizon["age_seconds"] == 30.0
    # Only the alert at 11:59:50 is newer than what batch has processed.
    assert horizon["speed_alerts_after_horizon"] == [ALERTS[0]]


def test_stale_batch_has_large_age() -> None:
    # Scheduler stopped: the horizon froze 3 minutes and 1 second ago.
    last_run = {"run_at": datetime(2026, 12, 4, 11, 57, 0), "processed_until": datetime(2026, 12, 4, 11, 56, 59)}

    horizon = build_unified_response("PACIENTE-100", HISTORY, ALERTS, last_run, NOW)["batch_horizon"]

    assert horizon["age_seconds"] == 181.0
    assert horizon["speed_alerts_after_horizon"] == ALERTS[:2]


def test_batch_never_ran_is_explicit() -> None:
    horizon = build_unified_response("PACIENTE-100", [], ALERTS, None, NOW)["batch_horizon"]

    assert horizon["status"] == "never_run"
    assert horizon["processed_until"] is None
    assert horizon["age_seconds"] is None
    # With no batch coverage, every speed alert is beyond the horizon.
    assert horizon["speed_alerts_after_horizon"] == ALERTS


def test_run_without_timestamps_has_unknown_horizon() -> None:
    last_run = {"run_at": NOW, "processed_until": None}

    horizon = build_unified_response("PACIENTE-100", HISTORY, ALERTS, last_run, NOW)["batch_horizon"]

    assert horizon["status"] == "unknown_horizon"
    assert horizon["last_run_at"] == NOW
    assert horizon["age_seconds"] is None
    assert horizon["speed_alerts_after_horizon"] == ALERTS
