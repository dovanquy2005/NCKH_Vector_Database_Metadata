"""Unified VectorDBAdapter interface explicitly separating Case A (Atomic DBMS update)
from Case B (Multi-operation app workflow) and Profile A (Exact) from Profile B (ANN).

Aligned with Section 2.2, Section 2.3 (Grey-box Telemetry), and Section 6.1.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from vdb_verifier.core.models import (
    AbstractRecord,
    MetadataRecord,
    ObservationCapabilities,
    OperationStatus,
    SearchProfile,
    SUTType,
)
from vdb_verifier.filters.ast import FilterExpr


@dataclass(slots=True)
class AdapterResult:
    """Normalized low-level return envelope from an adapter call."""

    status: OperationStatus
    outputs: dict[str, Any] = field(default_factory=dict)
    write_acknowledgement: dict[str, Any] = field(default_factory=dict)
    internal_version: dict[str, Any] = field(default_factory=dict)
    telemetry: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None


class VectorDBAdapter(ABC):
    """Abstract adapter contract for PostgreSQL/pgvector, Qdrant 1.19.x, and Milvus 2.6.x."""

    sut: SUTType

    @abstractmethod
    def connect(self) -> None:
        """Establish connection/session to the SUT."""

    @abstractmethod
    def close(self) -> None:
        """Close connection/session cleanly."""

    @abstractmethod
    def reset_schema(self, profile: SearchProfile, index_params: dict[str, Any] | None = None) -> None:
        """Recreate table/collection with unified Table 12 schema for Profile A or B."""

    @abstractmethod
    def capabilities(self) -> ObservationCapabilities:
        """Report which of the 6 Observation Primitives (Table 4) are available."""

    # --- Write operations ---

    @abstractmethod
    def insert(
        self,
        record: AbstractRecord,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Insert a new record O=(id, v, m, tau)."""

    @abstractmethod
    def update_point_atomic(
        self,
        record: AbstractRecord,
        mode: str = "override",
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """CASE A (DBMS Atomicity — P2): Single atomic composite update of vector + metadata + tag."""

    @abstractmethod
    def update_vector_only(
        self,
        obj_id: int,
        vector: list[float],
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """CASE B (App-level workflow only — VIOLATION-APP control): Update vector alone."""

    @abstractmethod
    def update_metadata_only(
        self,
        obj_id: int,
        metadata: MetadataRecord,
        version: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """CASE B (App-level workflow only — VIOLATION-APP control): Update metadata/tag alone."""

    @abstractmethod
    def delete(
        self,
        obj_id: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Delete a record by primary key."""

    # --- Read & Search operations (Profile A vs Profile B) ---

    @abstractmethod
    def get_by_id(
        self,
        obj_id: int,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Direct point read by primary key (Stage 1 / EXISTS+META+VEC+TAG)."""

    @abstractmethod
    def query_exact(
        self,
        filter_expr: FilterExpr,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Exact scalar/filter query without approximate vector index (Profile A)."""

    @abstractmethod
    def search_exact(
        self,
        query_vector: list[float],
        top_k: int,
        filter_expr: FilterExpr | None = None,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Stage 1 / Profile A: Exact vector search (SeqScan / exact=true / FLAT)."""

    @abstractmethod
    def search_ann(
        self,
        query_vector: list[float],
        top_k: int,
        filter_expr: FilterExpr | None = None,
        consistency: dict[str, Any] | None = None,
    ) -> AdapterResult:
        """Stage 2 / Profile B: Approximate vector search (HNSW)."""

    # --- Grey-Box Server Telemetry (Section 2.3) ---

    @abstractmethod
    def collect_greybox_telemetry(self) -> dict[str, Any]:
        """Collect server-side internals for root-cause attribution."""
