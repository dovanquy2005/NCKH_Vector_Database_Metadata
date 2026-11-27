"""SUT x P1-P8 Applicability Matrix and Scenario Matrix Generator.

Aligned with Section 5.1 (Table 9), Section 5.2 (S1-S11), and Appendix C.1.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vdb_verifier.core.models import (
    ClaimProvenance,
    PropertyID,
    SearchProfile,
    SemanticProfile,
    SUTType,
)


@dataclass(frozen=True, slots=True)
class ApplicabilityCell:
    """Single cell in the SUT x P1-P8 matrix with provenance and N/A reason."""

    sut: SUTType
    property_id: PropertyID
    provenance: ClaimProvenance
    applicable: bool
    reason: str


@dataclass(frozen=True, slots=True)
class ScenarioSpec:
    """Metadata describing one of the 11 scenario families S1-S11 (Section 5.2)."""

    scenario_id: str
    name: str
    properties: tuple[PropertyID, ...]
    supports_profile_a: bool = True
    supports_profile_b: bool = False
    is_case_b_control: bool = False
    is_exploratory_only: bool = False


SCENARIO_CATALOG: tuple[ScenarioSpec, ...] = (
    ScenarioSpec("S1", "Static Cross-Path Existence", (PropertyID.P1,), True, False),
    ScenarioSpec("S2", "Single-Record Read/Write (delta > 2*eps)", (PropertyID.P2, PropertyID.P6), True, False),
    ScenarioSpec("S3", "Filter Soundness & Completeness", (PropertyID.P3, PropertyID.P4), True, True),
    ScenarioSpec("S4", "Delete & Filter-Flip Visibility", (PropertyID.P5, PropertyID.P3, PropertyID.P7), True, True),
    ScenarioSpec("S5", "Multi-Writer Same-Key Contention", (PropertyID.P2, PropertyID.P6, PropertyID.P8), True, False),
    ScenarioSpec("S6", "Independent Field Updates (Case A vs Case B)", (PropertyID.P2,), True, False, is_case_b_control=True),
    ScenarioSpec("S7", "Partial Batch Failure", (PropertyID.P2,), True, False, is_exploratory_only=True),
    ScenarioSpec("S8", "Timeout, Retry & Idempotency", (PropertyID.P6, PropertyID.P8), True, False),
    ScenarioSpec("S9", "Restart/Crash at Write-Ack Boundary (R1-R2)", (PropertyID.P1, PropertyID.P6), True, False),
    ScenarioSpec("S10", "Replica Failure, Partition & Shard Transfer (R3)", (PropertyID.P5, PropertyID.P7, PropertyID.P8), True, True),
    ScenarioSpec("S11", "Consistency Level Sensitivity Matrix", (PropertyID.P5, PropertyID.P7, PropertyID.P8), True, True),
)


@dataclass(frozen=True, slots=True)
class PlannedTestCase:
    """Single filtered entry in the executable test matrix."""

    sut: SUTType
    profile_id: str
    scenario_id: str
    property_id: PropertyID
    search_profile: SearchProfile
    provenance: ClaimProvenance
    applicable: bool
    reason: str


def load_semantic_profile(path: str | Path) -> SemanticProfile:
    """Load and validate a 9-field SemanticProfile JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return SemanticProfile.model_validate(data)


def evaluate_applicability(
    sut: SUTType,
    prop: PropertyID,
    search_profile: SearchProfile,
    config: dict[str, Any] | None = None,
) -> ApplicabilityCell:
    """Evaluate Table 9 applicability for (SUT, Property, SearchProfile, Config)."""
    cfg = config or {}

    # Universal rule: P4 (Filter Completeness) is N/A on ANN (Profile B)
    if prop == PropertyID.P4 and search_profile == SearchProfile.PROFILE_B_ANN:
        return ApplicabilityCell(
            sut, prop, ClaimProvenance.NOT_APPLICABLE, False,
            "P4 (Filter Completeness) is N/A under ANN Profile B; measured via Recall@K instead.",
        )

    if sut == SUTType.PGVECTOR:
        if prop == PropertyID.P1:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR, True, "Single SQL MVCC snapshot (PG-05).")
        if prop == PropertyID.P2:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR, True, "Same tuple/tx ACID (PG-01, PG-03).")
        if prop == PropertyID.P3:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR, True, "SQL WHERE holds on Exact and HNSW/IVFFlat (PG-04).")
        if prop == PropertyID.P4:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "Exact Sequential Scan verified via EXPLAIN (PG-04).")
        if prop == PropertyID.P5:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR, True, "Post-COMMIT delete invisible on primary (PG-01, PG-02).")
        if prop == PropertyID.P6:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "Version column follows MVCC snapshot (PG-02).")
        if prop == PropertyID.P7:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "SQL snapshot isolation level (PG-02).")
        if prop == PropertyID.P8:
            iso = str(cfg.get("isolation_level", "SERIALIZABLE")).upper()
            if iso == "SERIALIZABLE":
                return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "Single-key SERIALIZABLE with 40001 retry (PG-02).")
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, f"Non-serializable isolation ({iso}) evaluated as [R].")

    if sut == SUTType.QDRANT:
        wait = bool(cfg.get("wait", True))
        ordering = str(cfg.get("ordering", "weak")).lower()
        read_cons = str(cfg.get("read_consistency", "1")).lower()
        strong_read = read_cons in {"all", "majority", "quorum"}

        if prop == PropertyID.P1:
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, "Cross-check Retrieve vs Exact Search (QD-03).")
        if prop == PropertyID.P2:
            prov = ClaimProvenance.VENDOR_CONDITIONAL if wait else ClaimProvenance.RESEARCH
            return ApplicabilityCell(sut, prop, prov, True, "Single-point Upsert with wait=true (QD-01); not batch.")
        if prop == PropertyID.P3:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "Payload filter soundness on canonical types.")
        if prop == PropertyID.P4:
            if wait:
                return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "exact=true with wait=true (QD-02, E18).")
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, "wait=false may return stale set; exploratory [R].")
        if prop == PropertyID.P5:
            if wait and strong_read:
                return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "wait=true + strong read_consistency (QD-02, QD-04).")
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, "Default async/weak read_consistency is [R].")
        if prop == PropertyID.P6:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "payload.version round-trip fidelity (QD-01).")
        if prop == PropertyID.P7:
            prov = ClaimProvenance.VENDOR_CONDITIONAL if wait else ClaimProvenance.RESEARCH
            return ApplicabilityCell(sut, prop, prov, True, "Controlled by wait=true, ordering, read_consistency, Read Affinity (QD-04).")
        if prop == PropertyID.P8:
            if wait and ordering == "strong" and strong_read:
                return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "ordering=strong + read=all/majority/quorum (QD-04, excl. shard transfer).")
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, "Default ordering!=strong is exploratory [R] (QD-03).")

    if sut == SUTType.MILVUS:
        level = str(cfg.get("consistency_level", "Bounded"))
        concurrent_merge = bool(cfg.get("concurrent_upsert_merge", False))

        if prop == PropertyID.P1:
            prov = ClaimProvenance.VENDOR_CONDITIONAL if level == "Strong" else ClaimProvenance.RESEARCH
            return ApplicabilityCell(sut, prop, prov, True, "Query vs FLAT Search on loaded collection (MV-02).")
        if prop == PropertyID.P2:
            if concurrent_merge:
                return ApplicabilityCell(sut, prop, ClaimProvenance.NOT_APPLICABLE, False, "Concurrent same-key Upsert merge is N/A per MV-05.")
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, "Single-entity DML exploratory [R] (MV-05).")
        if prop == PropertyID.P3:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "Scalar filter soundness at valid snapshot.")
        if prop == PropertyID.P4:
            if level == "Strong":
                return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "FLAT Search / full Query at Strong (MV-02, E19).")
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, f"Non-Strong level ({level}) completeness is [R].")
        if prop == PropertyID.P5:
            if level in {"Strong", "Session"}:
                return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, f"{level} with GuaranteeTs >= ts(Del) on loaded collection (MV-02, MV-03).")
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, f"{level} stale delete visibility is [R] (MV-02).")
        if prop == PropertyID.P6:
            return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "Scalar version visible per GuaranteeTs (MV-03).")
        if prop == PropertyID.P7:
            if level in {"Strong", "Session"}:
                return ApplicabilityCell(sut, prop, ClaimProvenance.VENDOR_CONDITIONAL, True, "Strong/Session GuaranteeTs <= ServiceTime (MV-03).")
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, f"{level} visibility bound is [R].")
        if prop == PropertyID.P8:
            return ApplicabilityCell(sut, prop, ClaimProvenance.RESEARCH, True, "No global linearizability claim for concurrent same-key Upserts (MV-05).")

    raise ValueError(f"Unhandled combination: sut={sut}, prop={prop}")


def build_test_matrix(
    profile: SemanticProfile,
    config: dict[str, Any] | None = None,
    scenarios: tuple[ScenarioSpec, ...] = SCENARIO_CATALOG,
    include_na: bool = True,
) -> list[PlannedTestCase]:
    """Generate filtered test cases for a SemanticProfile across S1-S11 and Profile A/B."""
    planned: list[PlannedTestCase] = []
    for scenario in scenarios:
        search_profiles: list[SearchProfile] = []
        if scenario.supports_profile_a:
            search_profiles.append(SearchProfile.PROFILE_A_EXACT)
        if scenario.supports_profile_b:
            search_profiles.append(SearchProfile.PROFILE_B_ANN)

        for sp in search_profiles:
            for prop in scenario.properties:
                cell = evaluate_applicability(profile.sut, prop, sp, config=config)
                prov = ClaimProvenance.RESEARCH if scenario.is_exploratory_only and cell.applicable else cell.provenance
                if not cell.applicable and not include_na:
                    continue
                planned.append(
                    PlannedTestCase(
                        sut=profile.sut,
                        profile_id=profile.profile_id,
                        scenario_id=scenario.scenario_id,
                        property_id=prop,
                        search_profile=sp,
                        provenance=prov,
                        applicable=cell.applicable,
                        reason=cell.reason,
                    )
                )
    return planned
