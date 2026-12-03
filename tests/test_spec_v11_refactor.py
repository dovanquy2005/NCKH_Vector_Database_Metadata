"""Unit tests verifying full compliance with BanGiao_2026-11-28 (Spec v1.1)."""

from __future__ import annotations

import base64
from pathlib import Path

import numpy as np
import pytest

from vdb_verifier.adapters.pg_v11 import filter_ast_to_sql, plan_uses_ann_index
from vdb_verifier.adapters.qdrant_rest_v11 import filter_ast_to_qdrant, map_qdrant_write_response
from vdb_verifier.core.contracts import ContractRegistry
from vdb_verifier.core.generator_v11 import (
    DELTA_MIN,
    EPS_DEC_QDRANT,
    NominalKeySteerer,
    decode_vec,
    generate_metadata,
    generate_versioned_vector,
    l2_norm_diff_f64,
    schedule_sha256,
)
from vdb_verifier.core.schema_v11 import (
    HistoryRecord,
    OpStatusV11,
    OpTypeV11,
    PropIDV11,
    VerdictLabelV11,
    load_bundle,
    write_bundle,
)
from vdb_verifier.oracle.checker_v11 import SevenGateChecker
from vdb_verifier.oracle.p8_bruteforce import KeyEvent, check_key_linearizable_bruteforce
from vdb_verifier.scenarios.suite_v11 import (
    DEFERRED_SCENARIOS,
    IN_SCOPE_SCENARIOS,
    build_s12_synthetic_ann_miss_bundle,
    build_s13_bug_11075_filter,
)
from vdb_verifier.validation.baselines_v11 import (
    holm_bonferroni,
    recall_at_k_tie_aware,
    run_baseline_b1_naive_ann,
    run_baseline_b3_contract_unaware,
    run_baseline_b4_sequential,
)


def _b64(vec: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(vec, dtype=np.float32).tobytes()).decode("ascii")


def test_contracts_yaml_loads_pinned_versions_and_profiles() -> None:
    reg = ContractRegistry.load()
    assert reg.spec_version == "1.1"
    assert reg.pinned_versions["postgresql"]["version"] == "18.7"
    assert reg.pinned_versions["pgvector"]["version"] == "0.8.7"
    assert reg.pinned_versions["qdrant_under_test"]["version"] == "1.19.2"
    assert reg.pinned_versions["qdrant_control"]["version"] == "1.20.2"
    assert reg.is_in_scope("PG-AUTOCOMMIT") is True
    assert reg.is_in_scope("QD-1NODE-WAIT") is True
    assert reg.is_in_scope("QD-1NODE-NOWAIT") is True
    assert reg.is_in_scope("PG-TXN-RR") is False
    assert reg.get_semantics("QD-1NODE-NOWAIT") == "async_ordered"
    assert len(reg.claims) == 24


def test_schema_v11_validation_and_bundle_roundtrip(tmp_path: Path) -> None:
    rec = HistoryRecord(
        run_id="r1",
        config_hash="abc",
        seed=401,
        scenario_id="S2",
        contract_id="PG-AUTOCOMMIT",
        op_id=1,
        client_id=0,
        session_id="pg:10",
        type=OpTypeV11.UPSERT,
        key=1,
        wid=1,
        inv_ns=100,
        resp_ns=200,
        status=OpStatusV11.OK,
        rowcount=1,
    )
    bundle_dir = write_bundle(
        tmp_path / "b1",
        [rec],
        {"dim": 4, "vectors": {"1": [1.0, 0.0, 0.0, 0.0]}, "meta": {}, "queries": {}},
        {"contract_id": "PG-AUTOCOMMIT", "semantics": "sync_linearizable", "tau": 2e-4, "tau_score": 1e-4},
    )
    loaded_recs, loaded_vals, loaded_contract = load_bundle(bundle_dir)
    assert len(loaded_recs) == 1
    assert loaded_recs[0].op_id == 1
    assert loaded_vals["dim"] == 4
    assert loaded_contract["semantics"] == "sync_linearizable"

    with pytest.raises(ValueError, match="Clock monotonicity"):
        HistoryRecord(
            run_id="r1",
            config_hash="abc",
            seed=401,
            scenario_id="S2",
            contract_id="PG-AUTOCOMMIT",
            op_id=2,
            client_id=0,
            session_id="pg:10",
            type=OpTypeV11.GET,
            key=1,
            inv_ns=500,
            resp_ns=400,
            status=OpStatusV11.OK,
        )


def test_generator_v11_separation_decode_and_steerer() -> None:
    v1 = generate_versioned_vector(401, key=1, wid=1, dim=32)
    v2 = generate_versioned_vector(401, key=1, wid=2, existing_vectors=[v1], dim=32)
    assert l2_norm_diff_f64(v1, v2) >= DELTA_MIN

    # PG bit-exact decoding
    assert decode_vec(v1, {1: v1, 2: v2}, system="postgresql+pgvector").wid == 1
    perturbed = v1.copy()
    perturbed[0] += np.float32(1e-5)
    assert decode_vec(perturbed, {1: v1, 2: v2}, system="postgresql+pgvector").status == "FABRICATED"
    # Qdrant tolerance decoding (eps_dec = 1e-4)
    assert decode_vec(perturbed, {1: v1, 2: v2}, system="qdrant", eps_dec=EPS_DEC_QDRANT).wid == 1

    # D-009 NominalKeySteerer
    s1 = NominalKeySteerer(n_keys=100, run_seed=402, initial_fraction=0.8)
    s2 = NominalKeySteerer(n_keys=100, run_seed=402, initial_fraction=0.8)
    assert len(s1.initial_keys) == 80
    assert s1.initial_keys == s2.initial_keys
    k_ins = s1.pick_key("INSERT")
    assert k_ins not in set(s2.initial_keys)
    assert schedule_sha256([{"k": k_ins}]) == schedule_sha256([{"k": k_ins}])


def test_adapter_helpers_pg_and_qdrant() -> None:
    flt = {"op": "AND", "args": [{"op": "EQ", "field": "category", "value": "books"}, {"op": "GTE", "field": "price", "value": 50}]}
    sql, params = filter_ast_to_sql(flt)
    assert "category = %s" in sql and "price >= %s" in sql
    assert params == ["books", 50]

    assert plan_uses_ann_index([{"Plan": {"Node Type": "Index Scan", "Index Name": "idx_items_hnsw"}}]) is True
    assert plan_uses_ann_index([{"Plan": {"Node Type": "Seq Scan"}}]) is False

    q_flt = filter_ast_to_qdrant(flt)
    assert q_flt is not None and "must" in q_flt

    # Qdrant status mapping (specs/02, QD-13)
    st, opid, _ = map_qdrant_write_response(200, {"result": {"status": "completed", "operation_id": 7}})
    assert st == OpStatusV11.OK and opid == 7
    st, opid, _ = map_qdrant_write_response(200, {"result": {"status": "acknowledged", "operation_id": 8}})
    assert st == OpStatusV11.ACK and opid == 8
    st, opid, _ = map_qdrant_write_response(408, {"result": {"operation_id": 9}})
    assert st == OpStatusV11.ACK and opid == 9
    st, _, _ = map_qdrant_write_response(400, {"status": {"error": "bad"}})
    assert st == OpStatusV11.FAIL
    st, _, _ = map_qdrant_write_response(503, {"status": {"error": "unavailable"}})
    assert st == OpStatusV11.INDET


def test_checker_v11_c3_ann_miss_vs_exact_violation_and_b1() -> None:
    checker = SevenGateChecker()

    # S12 ANN mode: 0 violations, P4 = ANN-MISS, B1 = 1 false alarm
    recs_ann, vals, contract, gt = build_s12_synthetic_ann_miss_bundle(mode="ann", drop_top_hit=True)
    verdicts_ann, _, summary_ann = checker.check_bundle(recs_ann, vals, contract)
    assert summary_ann["violations"] == 0
    assert any(v.property == PropIDV11.P4 and v.verdict == VerdictLabelV11.ANN_MISS for v in verdicts_ann)
    assert run_baseline_b1_naive_ann(recs_ann, vals, gt) == 1

    # Exact mode: missing MustIn MUST be flagged as VIOLATION
    recs_ex, vals_ex, contract_ex, _ = build_s12_synthetic_ann_miss_bundle(mode="exact", drop_top_hit=True)
    verdicts_ex, _, summary_ex = checker.check_bundle(recs_ex, vals_ex, contract_ex)
    assert summary_ex["violations"] == 1
    assert any(
        v.property == PropIDV11.P4 and v.verdict in (VerdictLabelV11.VIOLATION_V, VerdictLabelV11.VIOLATION_R)
        for v in verdicts_ex
    )


def test_checker_v11_s6_app_invariant_and_s8_pass_cond_and_async_permitted() -> None:
    checker = SevenGateChecker()
    v1 = generate_versioned_vector(402, 1, 1, dim=8)
    v2 = generate_versioned_vector(402, 1, 2, existing_vectors=[v1], dim=8)
    m1 = generate_metadata(402, 1, 1)
    m2 = generate_metadata(402, 1, 2)
    vals = {
        "dim": 8,
        "vectors": {"1": v1.tolist(), "2": v2.tolist()},
        "meta": {"1": m1, "2": m2},
        "queries": {},
    }

    # S6: Two-statement update (gid=10) -> intermediate (v2, m1) is APP-INVARIANT, 0 DBMS violations
    s6_recs = [
        HistoryRecord(run_id="s6", config_hash="c", seed=402, scenario_id="S6", contract_id="PG-AUTOCOMMIT", op_id=1, client_id=0, session_id="s", type=OpTypeV11.UPSERT, key=1, wid=1, inv_ns=10, resp_ns=20, status=OpStatusV11.OK, rowcount=1),
        HistoryRecord(run_id="s6", config_hash="c", seed=402, scenario_id="S6", contract_id="PG-AUTOCOMMIT", op_id=2, client_id=0, session_id="s", type=OpTypeV11.UPDATE_VEC, key=1, wid=2, gid=10, inv_ns=30, resp_ns=40, status=OpStatusV11.OK, rowcount=1),
        HistoryRecord(run_id="s6", config_hash="c", seed=402, scenario_id="S6", contract_id="PG-AUTOCOMMIT", op_id=3, client_id=1, session_id="s", type=OpTypeV11.GET, key=1, inv_ns=45, resp_ns=55, status=OpStatusV11.OK, outputs={"found": True, "vec_b64": _b64(v2), "payload": m1}),
        HistoryRecord(run_id="s6", config_hash="c", seed=402, scenario_id="S6", contract_id="PG-AUTOCOMMIT", op_id=4, client_id=0, session_id="s", type=OpTypeV11.UPDATE_META, key=1, wid=2, gid=10, inv_ns=60, resp_ns=70, status=OpStatusV11.OK, rowcount=1),
    ]
    v_s6, _, sum_s6 = checker.check_bundle(
        s6_recs, vals, {"contract_id": "PG-AUTOCOMMIT", "semantics": "sync_linearizable", "tau": 2e-4, "tau_score": 1e-4}
    )
    assert sum_s6["violations"] == 0
    assert v_s6[0].verdict == VerdictLabelV11.APP_INVARIANT

    # S8: INDET write with settle_ns -> observing v2 yields PASS-COND
    s8_recs = [
        HistoryRecord(run_id="s8", config_hash="c", seed=402, scenario_id="S8", contract_id="PG-AUTOCOMMIT", op_id=1, client_id=0, session_id="s", type=OpTypeV11.UPSERT, key=1, wid=1, inv_ns=10, resp_ns=20, status=OpStatusV11.OK, rowcount=1),
        HistoryRecord(run_id="s8", config_hash="c", seed=402, scenario_id="S8", contract_id="PG-AUTOCOMMIT", op_id=2, client_id=0, session_id="s", type=OpTypeV11.UPSERT, key=1, wid=2, inv_ns=30, resp_ns=40, settle_ns=50, status=OpStatusV11.INDET),
        HistoryRecord(run_id="s8", config_hash="c", seed=402, scenario_id="S8", contract_id="PG-AUTOCOMMIT", op_id=3, client_id=1, session_id="s", type=OpTypeV11.GET, key=1, inv_ns=60, resp_ns=70, status=OpStatusV11.OK, outputs={"found": True, "vec_b64": _b64(v2), "payload": m2}),
    ]
    v_s8, _, sum_s8 = checker.check_bundle(
        s8_recs, vals, {"contract_id": "PG-AUTOCOMMIT", "semantics": "sync_linearizable", "tau": 2e-4, "tau_score": 1e-4}
    )
    assert sum_s8["violations"] == 0
    assert v_s8[0].verdict == VerdictLabelV11.PASS_COND

    # Qdrant NOWAIT (async_ordered): stale read after ACK -> PASS + permitted_anomaly=True, P8=N/A, B3 flags violation
    qd_recs = [
        HistoryRecord(run_id="qd", config_hash="c", seed=402, scenario_id="S11", contract_id="QD-1NODE-NOWAIT", op_id=1, client_id=0, session_id="q", type=OpTypeV11.UPSERT, key=1, wid=1, opid=1, inv_ns=10, resp_ns=20, status=OpStatusV11.OK),
        HistoryRecord(run_id="qd", config_hash="c", seed=402, scenario_id="S11", contract_id="QD-1NODE-NOWAIT", op_id=2, client_id=0, session_id="q", type=OpTypeV11.UPSERT, key=1, wid=2, opid=2, inv_ns=30, resp_ns=40, status=OpStatusV11.ACK),
        HistoryRecord(run_id="qd", config_hash="c", seed=402, scenario_id="S11", contract_id="QD-1NODE-NOWAIT", op_id=3, client_id=1, session_id="q", type=OpTypeV11.GET, key=1, inv_ns=50, resp_ns=60, status=OpStatusV11.OK, outputs={"found": True, "vec_b64": _b64(v1), "payload": m1}),
    ]
    qd_contract = {"contract_id": "QD-1NODE-NOWAIT", "semantics": "async_ordered", "tau": 2e-4, "tau_score": 1e-4}
    v_qd, _, sum_qd = checker.check_bundle(qd_recs, vals, qd_contract)
    assert sum_qd["violations"] == 0
    assert sum_qd["permitted_anomalies"] == 1
    assert sum_qd["p8"] == "N/A"
    assert v_qd[0].permitted_anomaly is True
    assert run_baseline_b3_contract_unaware(checker, qd_recs, vals, qd_contract) == 1
    assert run_baseline_b4_sequential(checker, qd_recs, vals, qd_contract) == 0


def test_p8_bruteforce_late_rowcount_and_stats_helpers() -> None:
    # Type-A late rowcount contradiction: DELETE rowcount=1 after absent key -> HISTORY-INCONSISTENT
    evs = [
        KeyEvent(op_id=1, op_type="DELETE", inv_ns=10, resp_ns=20, status="OK", wid=1, rowcount=1, settle_ns=None),
    ]
    verdict, _ = check_key_linearizable_bruteforce(evs)
    assert verdict == VerdictLabelV11.HISTORY_INCONSISTENT

    # Tie-aware recall <= 1.0 (L3)
    r = recall_at_k_tie_aware([1, 2, 3], {1: 0.1, 2: 0.2, 3: 0.20005}, k=2, tau=2e-4)
    assert r == 1.0

    # Holm-Bonferroni correction (8 tests)
    holm = holm_bonferroni([0.001, 0.01, 0.04, 0.2, 0.5, 0.6, 0.7, 0.9], alpha=0.05)
    assert holm[0]["reject"] is True
    assert holm[7]["reject"] is False

    # Scope B scenario catalog check
    assert "S12" in IN_SCOPE_SCENARIOS and "S13" in IN_SCOPE_SCENARIOS
    assert set(DEFERRED_SCENARIOS) == {"S7", "S9", "S10"}
    f11075 = build_s13_bug_11075_filter("electronics")
    assert "must" in f11075 and "must_not" in f11075
