"""Contract loader for Spec v1.1 (BanGiao_2026-11-28, specs/02_Database_Contracts.yaml).

Single source of truth for:
  - pinned_versions (PG 18.7 / pgvector 0.8.7, Qdrant 1.19.2 SUT & 1.20.2 control)
  - contract_profiles (PG-AUTOCOMMIT, QD-1NODE-WAIT, QD-1NODE-NOWAIT)
  - claims (24 claims with provenance V, V(c), CODE, R, NG, A, NA)
  - applicability matrix (property x profile -> provenance label)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONTRACTS_PATH = Path(__file__).resolve().parents[3] / "profiles" / "contracts.yaml"

# Provenance labels that map to VIOLATION-V vs VIOLATION-R
VENDOR_PROVENANCE = frozenset({"V", "V(c)"})
RESEARCH_PROVENANCE = frozenset({"R", "CODE"})
NON_GUARANTEE_PROVENANCE = frozenset({"NG"})


class ContractRegistry:
    """Bộ nạp và tra cứu hồ sơ hợp đồng từ profiles/contracts.yaml."""

    def __init__(self, raw: dict[str, Any], source_path: Path | None = None) -> None:
        # Lưu toàn bộ dữ liệu YAML gốc và tách sẵn thành các bảng tra cứu nhanh
        self.raw = raw
        self.source_path = source_path
        self.spec_version: str = str(raw.get("spec_version", "1.1"))
        self.pinned_versions: dict[str, Any] = raw.get("pinned_versions", {})
        self.profiles: dict[str, Any] = raw.get("contract_profiles", {})
        self.claims: dict[str, dict[str, Any]] = {
            c["id"]: c for c in raw.get("claims", []) if "id" in c
        }
        self.applicability: dict[str, dict[str, Any]] = raw.get("applicability", {})

    @classmethod
    def load(cls, path: Path | str | None = None) -> ContractRegistry:
        """Đọc file YAML hợp đồng (mặc định profiles/contracts.yaml) và trả về ContractRegistry."""
        target = Path(path) if path is not None else DEFAULT_CONTRACTS_PATH
        with target.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        if not isinstance(data, dict):
            raise ValueError(f"Invalid contracts YAML at {target}")
        return cls(raw=data, source_path=target)

    def get_profile(self, contract_id: str) -> dict[str, Any]:
        """Lấy cấu hình chi tiết của một hồ sơ hợp đồng (vd: PG-AUTOCOMMIT, QD-1NODE-WAIT)."""
        if contract_id not in self.profiles:
            raise KeyError(f"Unknown contract_id: {contract_id!r}")
        return self.profiles[contract_id]

    def get_semantics(self, contract_id: str) -> str:
        """Trả về chế độ ngữ nghĩa S_adm của hợp đồng: 'sync_linearizable' hoặc 'async_ordered'."""
        return str(self.get_profile(contract_id)["semantics"])

    def is_in_scope(self, contract_id: str) -> bool:
        """Kiểm tra hồ sơ hợp đồng có nằm trong phạm vi thực nghiệm chính (Scope B) hay không."""
        prof = self.get_profile(contract_id)
        scope_note = str(prof.get("scope", ""))
        return "OUT OF SCOPE" not in scope_note.upper()

    def get_provenance(self, prop: str, contract_id: str) -> str:
        """Tra nhãn nguồn gốc (V, V(c), CODE, R, NG, NA) cho cặp (thuộc tính, hợp đồng)."""
        # Chuẩn hóa khóa W1/W2 theo đúng tên trong file YAML
        prop_key = prop
        if prop in ("W1", "W2") and "W1/W2" in self.applicability:
            prop_key = "W1/W2"
        entry = self.applicability.get(prop_key, {})
        if not isinstance(entry, dict):
            return "R"
        cell = entry.get(contract_id)
        if isinstance(cell, dict):
            return str(cell.get("label", "R"))
        if isinstance(cell, str):
            return cell
        # Dự phòng: lấy nhãn mặc định cấp thuộc tính nếu không có theo từng profile
        if "label" in entry:
            return str(entry["label"])
        return "R"

    def violation_label_for(self, prop: str, contract_id: str) -> str:
        """Ánh xạ vi phạm thành VIOLATION-V (nếu hãng cam kết V/V(c)) hoặc VIOLATION-R (nếu R/CODE)."""
        prov = self.get_provenance(prop, contract_id)
        if prov in VENDOR_PROVENANCE:
            return "VIOLATION-V"
        return "VIOLATION-R"

    def contract_json(
        self,
        contract_id: str,
        tau: float = 2e-4,
        tau_score: float = 1e-4,
    ) -> dict[str, Any]:
        """Tạo nội dung file contract.json chuẩn đầu vào cho Reference Model (Pha 1 -> Pha 2)."""
        return {
            "contract_id": contract_id,
            "semantics": self.get_semantics(contract_id),
            "tau": tau,
            "tau_score": tau_score,
        }
