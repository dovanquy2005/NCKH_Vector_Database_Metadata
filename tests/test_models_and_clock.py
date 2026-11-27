"""Unit tests for Task 1.2: 16-field Trace, 8-field Verdict, and CLOCK_MONOTONIC."""

from __future__ import annotations

import json

import pytest

from vdb_verifier.core.clock import TimeInterval, happens_before, now_monotonic_ns
from vdb_verifier.core.models import (
    ClaimProvenance,
    OperationStatus,
    OperationType,
    TraceEntry,
    VerdictLabel,
    VerdictRecord,
)


def test_monotonic_clock_and_precedence() -> None:
    t0 = now_monotonic_ns()
    t1 = now_monotonic_ns()
    assert t1 >= t0

    op1 = TimeInterval(invoke_ts=100, response_ts=200)
    op2 = TimeInterval(invoke_ts=201, response_ts=300)
    op3 = TimeInterval(invoke_ts=150, response_ts=250)

    assert op1.happens_before(op2)
    assert happens_before(op1.response_ts, op2.invoke_ts)
    assert not op2.happens_before(op1)
    assert op1.is_concurrent_with(op3)

    with pytest.raises(ValueError):
        TimeInterval(invoke_ts=300, response_ts=200)


def test_trace_entry_has_exact_16_fields_and_roundtrips_jsonl() -> None:
    entry = TraceEntry(
        Experiment_ID="exp-001",
        Database_Config_ID="a" * 64,
        Workload_Seed=42,
        Client_ID="worker-1",
        Session_ID="sess-1",
        Operation_ID=1,
        Object_ID=101,
        Operation_Type=OperationType.UPDATE_OBJECT,
        Invoke_TS=1000,
        Response_TS=1500,
        Consistency_Level={"isolation_level": "SERIALIZABLE"},
        Write_Acknowledgement={"committed": True},
        Operation_Status=OperationStatus.OK,
        Inputs={"tag": 2},
        Outputs={"rows_affected": 1},
        Observed_Version={"v_ver": 2, "m_ver": 2, "tag_obs": 2},
    )

    line = entry.to_jsonl_line()
    parsed_dict = json.loads(line)
    assert len(parsed_dict) == 16
    assert set(parsed_dict.keys()) == {
        "Experiment_ID",
        "Database_Config_ID",
        "Workload_Seed",
        "Client_ID",
        "Session_ID",
        "Operation_ID",
        "Object_ID",
        "Operation_Type",
        "Invoke_TS",
        "Response_TS",
        "Consistency_Level",
        "Write_Acknowledgement",
        "Operation_Status",
        "Inputs",
        "Outputs",
        "Observed_Version",
    }

    restored = TraceEntry.from_jsonl_line(line)
    assert restored == entry


def test_trace_entry_rejects_inverted_timestamps() -> None:
    with pytest.raises(ValueError):
        TraceEntry(
            Experiment_ID="exp-001",
            Database_Config_ID="b" * 64,
            Workload_Seed=1,
            Client_ID=0,
            Session_ID="s0",
            Operation_ID=1,
            Object_ID=1,
            Operation_Type=OperationType.GET,
            Invoke_TS=500,
            Response_TS=400,
            Operation_Status=OperationStatus.ABORTED,
        )


def test_verdict_7_labels_and_8_traceability_fields() -> None:
    assert len(VerdictLabel) == 7
    verdict = VerdictRecord(
        label=VerdictLabel.VIOLATION_V,
        reason_code="TORN_OBJECT",
        verdict_id={"id": "PG-P2-01", "config_hash": "c" * 64, "run_id": "run-1"},
        case_property={"case_id": "S2", "property_id": "P2", "provenance": ClaimProvenance.VENDOR},
        atomic_scope_id={"scope": "SQL Row Scope", "operation_ids": [10, 11]},
        profile_evidence={"profile_id": "pgvector-18-0.8.6-primary", "evidence_ids": ["E01", "E04"]},
        observation={"read_path": "GET", "consistency_level": "SERIALIZABLE", "raw_output": {}},
        history={"invoke_ts": 100, "response_ts": 200, "status": "OK", "retries": 0},
        oracle={"model_version": "0.1.0", "states_explored": 4},
        reduction={"minimized_trace_path": "minimized_traces/PG-P2-01.jsonl", "replay_rate": 1.0},
    )
    assert verdict.label == VerdictLabel.VIOLATION_V
