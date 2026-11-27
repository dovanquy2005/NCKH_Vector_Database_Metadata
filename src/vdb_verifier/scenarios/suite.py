"""Executable 11 Scenario Families (S1-S11) emitting 16-field Execution Traces.

Aligned with Section 5.2, Table 5, Table 11 (Dual-Profile), and Appendix C.1.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from vdb_verifier.adapters.base import AdapterResult, VectorDBAdapter
from vdb_verifier.core.clock import now_monotonic_ns
from vdb_verifier.core.generator import (
    REFERENCE_EPSILON_L2,
    QuantizationMode,
    generate_record,
    infer_vector_version,
)
from vdb_verifier.core.models import (
    AbstractRecord,
    OperationStatus,
    OperationType,
    SearchProfile,
    TraceEntry,
)
from vdb_verifier.faults.injector import FaultInjector
from vdb_verifier.filters.ast import And, Between, Eq, FilterExpr, IsNull, Or


@dataclass(slots=True)
class ScenarioRunOutput:
    """Captured 16-field trace, filter map, and telemetry from executing one scenario."""

    scenario_id: str
    search_profile: SearchProfile
    traces: list[TraceEntry] = field(default_factory=list)
    filters_by_op: dict[int, FilterExpr] = field(default_factory=dict)
    greybox_telemetry: dict[str, Any] = field(default_factory=dict)
    extra_metrics: dict[str, Any] = field(default_factory=dict)


class TraceRecorder:
    """Thread-safe 16-field trace recorder using CLOCK_MONOTONIC."""

    def __init__(
        self,
        experiment_id: str,
        database_config_id: str,
        workload_seed: int,
        epsilon: float = REFERENCE_EPSILON_L2[QuantizationMode.FLOAT32],
    ) -> None:
        self.experiment_id = experiment_id
        self.database_config_id = database_config_id
        self.workload_seed = workload_seed
        self.epsilon = epsilon
        self._lock = threading.Lock()
        self._op_seq = 0
        self.traces: list[TraceEntry] = []
        self.filters_by_op: dict[int, FilterExpr] = {}
        self._vector_history: dict[int, dict[int, list[float]]] = {}

    def register_vector_version(self, obj_id: int, version: int, vector: list[float]) -> None:
        with self._lock:
            self._vector_history.setdefault(obj_id, {})[version] = vector

    def record(
        self,
        *,
        client_id: str,
        session_id: str,
        object_id: int | list[int],
        operation_type: OperationType,
        invoke_ts: int,
        response_ts: int,
        consistency: dict[str, Any],
        inputs: dict[str, Any],
        result: AdapterResult,
        filter_expr: FilterExpr | None = None,
        fault_context_id: str | None = None,
    ) -> TraceEntry:
        with self._lock:
            self._op_seq += 1
            op_id = self._op_seq

            obs_ver: dict[str, Any] = {}
            if fault_context_id:
                obs_ver["fault_context_id"] = fault_context_id
            if result.internal_version:
                obs_ver["internal_version"] = result.internal_version

            # Infer (v_ver, m_ver, tag_obs) on single-record GET using epsilon & TAG
            if (
                operation_type == OperationType.GET
                and result.status == OperationStatus.OK
                and isinstance(object_id, int)
                and result.outputs.get("exists")
                and isinstance(result.outputs.get("record"), dict)
            ):
                rec = result.outputs["record"]
                tag_obs = rec.get("version")
                meta = rec.get("metadata") or {}
                m_ver = None
                pname = meta.get("product_name")
                if isinstance(pname, str) and "_v" in pname:
                    try:
                        m_ver = int(pname.rsplit("_v", 1)[1])
                    except ValueError:
                        m_ver = tag_obs
                else:
                    m_ver = tag_obs

                v_obs = rec.get("vector")
                candidates = self._vector_history.get(object_id, {})
                v_ver = (
                    infer_vector_version(v_obs, candidates, self.epsilon)
                    if (v_obs and candidates)
                    else tag_obs
                )
                obs_ver.update({"v_ver": v_ver, "m_ver": m_ver, "tag_obs": tag_obs})

            entry = TraceEntry(
                Experiment_ID=self.experiment_id,
                Database_Config_ID=self.database_config_id,
                Workload_Seed=self.workload_seed,
                Client_ID=client_id,
                Session_ID=session_id,
                Operation_ID=op_id,
                Object_ID=object_id,
                Operation_Type=operation_type,
                Invoke_TS=invoke_ts,
                Response_TS=response_ts,
                Consistency_Level=consistency,
                Write_Acknowledgement=result.write_acknowledgement,
                Operation_Status=result.status,
                Inputs=inputs,
                Outputs=result.outputs,
                Observed_Version=obs_ver,
            )
            self.traces.append(entry)
            if filter_expr is not None:
                self.filters_by_op[op_id] = filter_expr
            return entry


def _exec_write(
    adapter: VectorDBAdapter,
    rec_tr: TraceRecorder,
    record: AbstractRecord,
    op_type: OperationType,
    client_id: str = "c0",
    session_id: str = "s0",
    consistency: dict[str, Any] | None = None,
    mode: str = "override",
) -> TraceEntry:
    cons = consistency or {}
    rec_tr.register_vector_version(record.id, record.version, record.vector)
    t0 = now_monotonic_ns()
    if op_type == OperationType.INSERT:
        res = adapter.insert(record, consistency=cons)
    else:
        res = adapter.update_point_atomic(record, mode=mode, consistency=cons)
    t1 = now_monotonic_ns()
    return rec_tr.record(
        client_id=client_id,
        session_id=session_id,
        object_id=record.id,
        operation_type=op_type,
        invoke_ts=t0,
        response_ts=t1,
        consistency=cons,
        inputs={"record": record.model_dump(), "version": record.version, "mode": mode},
        result=res,
    )


def _exec_get(
    adapter: VectorDBAdapter,
    rec_tr: TraceRecorder,
    obj_id: int,
    client_id: str = "c0",
    session_id: str = "s0",
    consistency: dict[str, Any] | None = None,
) -> TraceEntry:
    cons = consistency or {}
    t0 = now_monotonic_ns()
    res = adapter.get_by_id(obj_id, consistency=cons)
    t1 = now_monotonic_ns()
    return rec_tr.record(
        client_id=client_id,
        session_id=session_id,
        object_id=obj_id,
        operation_type=OperationType.GET,
        invoke_ts=t0,
        response_ts=t1,
        consistency=cons,
        inputs={},
        result=res,
    )


def run_scenario(
    scenario_id: str,
    adapter: VectorDBAdapter,
    *,
    experiment_id: str,
    database_config_id: str,
    workload_seed: int,
    search_profile: SearchProfile = SearchProfile.PROFILE_A_EXACT,
    consistency: dict[str, Any] | None = None,
    injector: FaultInjector | None = None,
    target_container: str | None = None,
    dim: int = 128,
) -> ScenarioRunOutput:
    """Execute one of the 11 scenario families S1-S11 against an active VectorDBAdapter."""
    cons = consistency or {}
    tr = TraceRecorder(experiment_id, database_config_id, workload_seed)
    sid = scenario_id.upper()
    extra: dict[str, Any] = {}

    if sid == "S1":
        # Static Cross-Path Existence (P1): insert 5 records, cross-check GET vs SEARCH_EXACT
        recs = [generate_record(i, version=1, workload_seed=workload_seed, dim=dim, allow_nulls=False) for i in range(1, 6)]
        for r in recs:
            _exec_write(adapter, tr, r, OperationType.INSERT, consistency=cons)
        for r in recs:
            _exec_get(adapter, tr, r.id, consistency=cons)
        t0 = now_monotonic_ns()
        res_s = adapter.search_exact(recs[0].vector, top_k=10, consistency=cons)
        t1 = now_monotonic_ns()
        tr.record(
            client_id="c0", session_id="s0", object_id=[r.id for r in recs],
            operation_type=OperationType.SEARCH_EXACT, invoke_ts=t0, response_ts=t1,
            consistency=cons, inputs={"top_k": 10}, result=res_s,
        )

    elif sid == "S2":
        # Single-Record Read/Write with delta > 2*epsilon (P2, P6)
        r1 = generate_record(1, version=1, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        r2 = generate_record(1, version=2, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        _exec_write(adapter, tr, r1, OperationType.INSERT, consistency=cons)
        _exec_get(adapter, tr, 1, consistency=cons)
        _exec_write(adapter, tr, r2, OperationType.UPDATE_OBJECT, consistency=cons)
        _exec_get(adapter, tr, 1, consistency=cons)

    elif sid == "S3":
        # Filter Soundness & Completeness (P3, P4) across Profile A / Profile B
        recs = []
        for i in range(1, 11):
            r = generate_record(i, version=1, workload_seed=workload_seed, dim=dim, allow_nulls=True)
            r.metadata.is_active = (i % 2 == 0)
            r.metadata.price = float(i * 10.0)
            recs.append(r)
            _exec_write(adapter, tr, r, OperationType.INSERT, consistency=cons)

        f_expr = Or((And((Eq("is_active", True), Between("price", 20.0, 80.0))), IsNull("brand")))
        t0 = now_monotonic_ns()
        if search_profile == SearchProfile.PROFILE_A_EXACT:
            res = adapter.search_exact(recs[0].vector, top_k=10, filter_expr=f_expr, consistency=cons)
            op_t = OperationType.SEARCH_EXACT
        else:
            res = adapter.search_ann(recs[0].vector, top_k=10, filter_expr=f_expr, consistency=cons)
            op_t = OperationType.SEARCH_ANN
        t1 = now_monotonic_ns()
        tr.record(
            client_id="c0", session_id="s0", object_id=[r.id for r in recs],
            operation_type=op_t, invoke_ts=t0, response_ts=t1,
            consistency=cons, inputs={"top_k": 10}, result=res, filter_expr=f_expr,
        )

    elif sid == "S4":
        # Delete & Filter-Flip Visibility (P5, P3, P7)
        r1 = generate_record(1, version=1, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        r1.metadata.is_active = True
        r2 = generate_record(2, version=1, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        r2.metadata.is_active = True
        _exec_write(adapter, tr, r1, OperationType.INSERT, consistency=cons)
        _exec_write(adapter, tr, r2, OperationType.INSERT, consistency=cons)

        # Delete id=1
        t0 = now_monotonic_ns()
        del_res = adapter.delete(1, consistency=cons)
        t1 = now_monotonic_ns()
        tr.record(
            client_id="c0", session_id="s0", object_id=1,
            operation_type=OperationType.DELETE, invoke_ts=t0, response_ts=t1,
            consistency=cons, inputs={}, result=del_res,
        )
        # Flip id=2 is_active -> False
        r2_off = generate_record(2, version=2, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        r2_off.metadata.is_active = False
        _exec_write(adapter, tr, r2_off, OperationType.UPDATE_OBJECT, consistency=cons)

        # Stage 1 exact check + optional Stage 2 ANN check
        f_active = Eq("is_active", True)
        _exec_get(adapter, tr, 1, consistency=cons)
        t0 = now_monotonic_ns()
        res_ex = adapter.search_exact(r1.vector, top_k=5, filter_expr=f_active, consistency=cons)
        t1 = now_monotonic_ns()
        tr.record(
            client_id="c0", session_id="s0", object_id=[1, 2],
            operation_type=OperationType.SEARCH_EXACT, invoke_ts=t0, response_ts=t1,
            consistency=cons, inputs={"top_k": 5}, result=res_ex, filter_expr=f_active,
        )
        if search_profile == SearchProfile.PROFILE_B_ANN:
            t0 = now_monotonic_ns()
            res_ann = adapter.search_ann(r1.vector, top_k=5, filter_expr=f_active, consistency=cons)
            t1 = now_monotonic_ns()
            tr.record(
                client_id="c0", session_id="s0", object_id=[1, 2],
                operation_type=OperationType.SEARCH_ANN, invoke_ts=t0, response_ts=t1,
                consistency=cons, inputs={"top_k": 5}, result=res_ann, filter_expr=f_active,
            )

    elif sid == "S5":
        # Multi-Writer Same-Key Contention (P2, P6, P8) with Barrier synchronization
        r0 = generate_record(1, version=1, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        _exec_write(adapter, tr, r0, OperationType.INSERT, consistency=cons)
        barrier = threading.Barrier(3)

        def _worker(wid: int) -> None:
            r_new = generate_record(1, version=wid + 1, workload_seed=workload_seed, dim=dim, allow_nulls=False)
            barrier.wait()
            _exec_write(
                adapter, tr, r_new, OperationType.UPDATE_OBJECT,
                client_id=f"w{wid}", session_id=f"s{wid}", consistency=cons,
            )
            _exec_get(adapter, tr, 1, client_id=f"w{wid}", session_id=f"s{wid}", consistency=cons)

        threads = [threading.Thread(target=_worker, args=(i,)) for i in range(1, 4)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()

    elif sid == "S6":
        # Independent Field Updates: Case A (Atomic DBMS) vs Case B (Multi-Op App Control)
        r1 = generate_record(1, version=1, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        r2 = generate_record(1, version=2, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        _exec_write(adapter, tr, r1, OperationType.INSERT, consistency=cons)

        # Case A atomic composite update
        _exec_write(adapter, tr, r2, OperationType.UPDATE_OBJECT, consistency=cons)
        _exec_get(adapter, tr, 1, consistency=cons)

        # Case B non-atomic 2-step workflow (for VIOLATION-APP control)
        r3 = generate_record(1, version=3, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        tr.register_vector_version(1, 3, r3.vector)
        t0 = now_monotonic_ns()
        res_v = adapter.update_vector_only(1, r3.vector, consistency=cons)
        t1 = now_monotonic_ns()
        tr.record(
            client_id="app-case-b", session_id="s-case-b", object_id=1,
            operation_type=OperationType.UPDATE_VECTOR, invoke_ts=t0, response_ts=t1,
            consistency=cons, inputs={"version": 3, "case": "B"}, result=res_v,
        )
        # Interleaved read observes torn (V3, M2) -> expected VIOLATION-APP, not DBMS bug
        mid_read = _exec_get(adapter, tr, 1, client_id="reader-case-b", session_id="s-case-b", consistency=cons)
        extra["case_b_interleaved_observed"] = mid_read.observed_version
        t0 = now_monotonic_ns()
        res_m = adapter.update_metadata_only(1, r3.metadata, version=3, consistency=cons)
        t1 = now_monotonic_ns()
        tr.record(
            client_id="app-case-b", session_id="s-case-b", object_id=1,
            operation_type=OperationType.UPDATE_META, invoke_ts=t0, response_ts=t1,
            consistency=cons, inputs={"version": 3, "case": "B"}, result=res_m,
        )

    elif sid in {"S7", "S8", "S9", "S10", "S11"}:
        # S7 (batch exploratory), S8 (timeout/retry), S9 (R1/R2 crash), S10 (R3 partition), S11 (consistency matrix)
        r1 = generate_record(1, version=1, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        _exec_write(adapter, tr, r1, OperationType.INSERT, consistency=cons)

        if sid == "S9" and injector is not None and target_container:
            ev = injector.graceful_restart(target_container)
            extra["fault_event"] = ev.fault_context_id
        elif sid == "S10" and injector is not None and target_container:
            ev1 = injector.partition_container(target_container)
            ev2 = injector.heal_partition(target_container)
            extra["fault_events"] = [ev1.fault_context_id, ev2.fault_context_id]
        elif sid == "S8" and injector is not None:
            ev = injector.inject_toxiproxy_timeout("sut_proxy", timeout_ms=2000)
            extra["fault_event"] = ev.fault_context_id

        # Retry / idempotent upsert + verification GET
        r2 = generate_record(1, version=2, workload_seed=workload_seed, dim=dim, allow_nulls=False)
        _exec_write(adapter, tr, r2, OperationType.UPSERT_OVERRIDE, consistency=cons)
        _exec_write(adapter, tr, r2, OperationType.UPSERT_OVERRIDE, consistency=cons)  # idempotent retry
        _exec_get(adapter, tr, 1, consistency=cons)

    else:
        raise ValueError(f"Unknown scenario_id: {scenario_id}. Expected S1..S11.")

    telemetry = {}
    try:
        telemetry = adapter.collect_greybox_telemetry()
    except Exception as exc:  # noqa: BLE001
        telemetry = {"telemetry_error": str(exc)}

    return ScenarioRunOutput(
        scenario_id=sid,
        search_profile=search_profile,
        traces=tr.traces,
        filters_by_op=tr.filters_by_op,
        greybox_telemetry=telemetry,
        extra_metrics=extra,
    )
