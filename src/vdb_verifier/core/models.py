"""Core Pydantic models for abstract state O=(id, v, m, tau), 16-field Trace,
7 Verdict labels, 8-field Verdict Traceability, and 9-field Semantic Profiles.

Aligned with Phuong_phap_luan_VectorDB.pdf (Tables 3, 4, 5, 6, 12, 13, B.1).
"""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ClaimProvenance(StrEnum):
    """Claim Provenance Taxonomy (Table 3)."""

    VENDOR = "V"
    VENDOR_CONDITIONAL = "V(c)"
    RESEARCH = "R"
    ASSUMPTION = "A"
    NOT_APPLICABLE = "N/A"


class SUTType(StrEnum):
    """Systems Under Test covered by the framework."""

    PGVECTOR = "pgvector"
    QDRANT = "qdrant"
    MILVUS = "milvus"


class PropertyID(StrEnum):
    """Eight formal verification properties (Table 6)."""

    P1 = "P1"  # Existence Atomicity
    P2 = "P2"  # Whole-Object Visibility
    P3 = "P3"  # Filter Soundness
    P4 = "P4"  # Filter Completeness
    P5 = "P5"  # Delete Visibility
    P6 = "P6"  # Version Binding
    P7 = "P7"  # Visibility Bound / Session
    P8 = "P8"  # Per-Key Linearizability


class SearchProfile(StrEnum):
    """Dual-Profile Experimental Design (Table 11)."""

    PROFILE_A_EXACT = "Profile_A"
    PROFILE_B_ANN = "Profile_B"


class RecoveryLevel(StrEnum):
    """Four recovery levels R0-R3 (Section 5.2)."""

    R0 = "R0"
    R1 = "R1"
    R2 = "R2"
    R3 = "R3"


class OperationType(StrEnum):
    """Normalized operation types (Table 5, field #08)."""

    INSERT = "INSERT"
    UPSERT_OVERRIDE = "UPSERT_OVERRIDE"
    UPSERT_MERGE = "UPSERT_MERGE"
    UPDATE_VECTOR = "UPDATE_VECTOR"
    UPDATE_META = "UPDATE_META"
    UPDATE_OBJECT = "UPDATE_OBJECT"
    DELETE = "DELETE"
    GET = "GET"
    QUERY_EXACT = "QUERY_EXACT"
    SEARCH_EXACT = "SEARCH_EXACT"
    SEARCH_ANN = "SEARCH_ANN"


class OperationStatus(StrEnum):
    """Execution outcome status (Table 5, field #13)."""

    OK = "OK"
    ABORTED = "ABORTED"
    INDETERMINATE = "INDETERMINATE"


class VerdictLabel(StrEnum):
    """Seven standardized verdict labels (Table 13)."""

    PASS = "PASS"
    VIOLATION_V = "VIOLATION-V"
    VIOLATION_R = "VIOLATION-R"
    VIOLATION_APP = "VIOLATION-APP"
    INDETERMINATE = "INDETERMINATE"
    UNKNOWN = "UNKNOWN"
    NOT_OBSERVABLE = "NOT-OBSERVABLE"


class ObservationCapabilities(BaseModel):
    """Six minimum observation primitives (Table 4)."""

    exists: bool = Field(default=True, alias="EXISTS")
    meta: bool = Field(default=True, alias="META")
    vec: bool = Field(default=True, alias="VEC")
    tag: bool = Field(default=True, alias="TAG")
    search: bool = Field(default=True, alias="SEARCH")
    time: bool = Field(default=True, alias="TIME")

    model_config = ConfigDict(populate_by_name=True)


class MetadataRecord(BaseModel):
    """Unified physical schema metadata fields across 3 SUTs (Table 12)."""

    partition_key: int
    brand: str | None = None
    product_name: str | None = None
    category_id: int | None = None
    stock_quantity: int | None = None
    price: float | None = None
    is_active: bool | None = None

    def to_filter_dict(self) -> dict[str, Any]:
        return self.model_dump()


class AbstractRecord(BaseModel):
    """Abstract logical record O = (id, v, m, tau) (Section 2.1 & Table 12)."""

    id: int = Field(ge=0)
    vector: list[float]
    metadata: MetadataRecord
    version: int = Field(ge=0, description="Monotonic generation tag tau assigned by harness.")


class TraceEntry(BaseModel):
    """16-Field Execution Trace Schema (Table 5)."""

    experiment_id: str = Field(alias="Experiment_ID")
    database_config_id: str = Field(alias="Database_Config_ID")
    workload_seed: int = Field(ge=0, alias="Workload_Seed")
    client_id: str | int = Field(alias="Client_ID")
    session_id: str = Field(alias="Session_ID")
    operation_id: int = Field(ge=0, alias="Operation_ID")
    object_id: int | list[int] = Field(alias="Object_ID")
    operation_type: OperationType = Field(alias="Operation_Type")
    invoke_ts: int = Field(ge=0, alias="Invoke_TS")
    response_ts: int = Field(ge=0, alias="Response_TS")
    consistency_level: dict[str, Any] = Field(default_factory=dict, alias="Consistency_Level")
    write_acknowledgement: dict[str, Any] = Field(
        default_factory=dict, alias="Write_Acknowledgement"
    )
    operation_status: OperationStatus = Field(alias="Operation_Status")
    inputs: dict[str, Any] = Field(default_factory=dict, alias="Inputs")
    outputs: dict[str, Any] = Field(default_factory=dict, alias="Outputs")
    observed_version: dict[str, Any] = Field(default_factory=dict, alias="Observed_Version")

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="after")
    def validate_timestamps(self) -> TraceEntry:
        if self.response_ts < self.invoke_ts:
            raise ValueError(
                f"Response_TS ({self.response_ts}) < Invoke_TS ({self.invoke_ts}) "
                f"for Operation_ID={self.operation_id}"
            )
        return self

    def to_jsonl_line(self) -> str:
        """Serialize with canonical 16 field aliases for operation_history.jsonl."""
        return self.model_dump_json(by_alias=True)

    @classmethod
    def from_jsonl_line(cls, line: str) -> TraceEntry:
        return cls.model_validate_json(line)


class VerdictRecord(BaseModel):
    """8-Field Verdict Traceability Schema (Section 7.3)."""

    label: VerdictLabel
    reason_code: str | None = None

    # 8 mandatory traceability fields (Section 7.3):
    verdict_id: dict[str, Any] = Field(
        description="(1) verdict_id with config_hash and run_id"
    )
    case_property: dict[str, Any] = Field(
        description="(2) case_id (S1-S11), property_id (P1-P8), provenance (V/R/A)"
    )
    atomic_scope_id: dict[str, Any] = Field(
        description="(3) atomic_scope_id and list of Operation_IDs"
    )
    profile_evidence: dict[str, Any] = Field(
        description="(4) profile_id, evidence_ids (E01-E22), tag, snapshot"
    )
    observation: dict[str, Any] = Field(
        description="(5) read_path, consistency_level, raw_output"
    )
    history: dict[str, Any] = Field(
        description="(6) monotonic TS pairs, status, retries, fault_context"
    )
    oracle: dict[str, Any] = Field(
        description="(7) model/checker version, explored states"
    )
    reduction: dict[str, Any] = Field(
        description="(8) minimized_trace_path (Delta Debugging) and Replay_Rate"
    )


class ContractClaim(BaseModel):
    """Single vendor/research/assumption contract statement (Tables 8a-8c)."""

    claim_id: str  # e.g., PG-01, QD-05, MV-03
    provenance: ClaimProvenance
    summary: str
    scope_and_impact: str
    evidence_ids: list[str] = Field(min_length=1)


class SemanticProfile(BaseModel):
    """9-Field Semantic Profile Schema (Section 4 & Appendix B.1)."""

    profile_id: str
    sut: SUTType
    release: str
    topology: str
    api_path: str

    # 9 mandatory template fields (Table B.1):
    vendor_baseline: dict[str, Any]
    model_topology: dict[str, Any]
    consistency_knobs: dict[str, Any]
    write_semantics: dict[str, Any]
    read_search_path: dict[str, Any]
    atomic_scope: dict[str, Any]
    canonical_filter: dict[str, Any]
    observation_map: dict[str, Any]
    fault_recovery: dict[str, Any]

    claims: list[ContractClaim] = Field(default_factory=list)

    def config_hash(self) -> str:
        """Compute deterministic SHA-256 hash of this semantic profile."""
        payload = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_sha256_json(data: Any) -> str:
    """Compute canonical SHA-256 hex digest for any JSON-serializable object."""
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
