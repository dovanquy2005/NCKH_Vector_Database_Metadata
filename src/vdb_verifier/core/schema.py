"""Spec v1.1 data models: 21-field HistoryRecord, 11 Verdict labels,
Reference Model bundle I/O (specs/06 & specs/09).
"""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ContractID(StrEnum):
    PG_AUTOCOMMIT = "PG-AUTOCOMMIT"
    QD_1NODE_WAIT = "QD-1NODE-WAIT"
    QD_1NODE_NOWAIT = "QD-1NODE-NOWAIT"


class SemanticsMode(StrEnum):
    SYNC_LINEARIZABLE = "sync_linearizable"
    ASYNC_ORDERED = "async_ordered"


class OpTypeV11(StrEnum):
    INSERT = "INSERT"
    UPSERT = "UPSERT"
    UPDATE_VEC = "UPDATE_VECTOR"
    UPDATE_META = "UPDATE_META"
    DELETE = "DELETE"
    GET = "GET"
    GET_DUAL = "GET_DUAL"
    SEARCH = "SEARCH"
    SEARCH_ID = "SEARCH_ID"


WRITE_OP_TYPES = frozenset(
    {
        OpTypeV11.INSERT,
        OpTypeV11.UPSERT,
        OpTypeV11.UPDATE_VEC,
        OpTypeV11.UPDATE_META,
        OpTypeV11.DELETE,
    }
)
READ_OP_TYPES = frozenset(
    {
        OpTypeV11.GET,
        OpTypeV11.GET_DUAL,
        OpTypeV11.SEARCH,
        OpTypeV11.SEARCH_ID,
    }
)


class OpStatusV11(StrEnum):
    OK = "OK"
    ACK = "ACK"
    FAIL = "FAIL"
    INDET = "INDET"


class PropIDV11(StrEnum):
    W1 = "W1"
    W2 = "W2"
    W3 = "W3"
    W4 = "W4"
    P0 = "P0"
    P1A = "P1a"
    P1B = "P1b"
    P1C = "P1c"
    P2 = "P2"
    P2_APP = "P2-APP"
    P3 = "P3"
    P4 = "P4"
    P5 = "P5"
    P6 = "P6"
    P7A = "P7a"
    P7B = "P7b"
    P8 = "P8"


class VerdictLabelV11(StrEnum):
    """11 standardized verdict labels (specs/06 §3)."""

    PASS = "PASS"
    PASS_COND = "PASS-COND"
    VIOLATION_V = "VIOLATION-V"
    VIOLATION_R = "VIOLATION-R"
    APP_INVARIANT = "APP-INVARIANT"
    ANN_MISS = "ANN-MISS"
    ANN_SHORTFALL = "ANN-SHORTFALL"
    NOT_OBSERVABLE = "NOT-OBSERVABLE"
    UNKNOWN = "UNKNOWN"
    HISTORY_INCONSISTENT = "HISTORY-INCONSISTENT"
    NA = "N/A"


DECISIVE_VERDICTS = frozenset(
    {
        VerdictLabelV11.PASS,
        VerdictLabelV11.PASS_COND,
        VerdictLabelV11.VIOLATION_V,
        VerdictLabelV11.VIOLATION_R,
        VerdictLabelV11.APP_INVARIANT,
    }
)


class ErrorInfo(BaseModel):
    code: str
    message: str


class HistoryRecord(BaseModel):
    """21-field history record (specs/06 §1). Observed_Version is intentionally omitted."""

    model_config = ConfigDict(extra="allow")

    run_id: str
    config_hash: str
    seed: int = Field(ge=0)
    scenario_id: str
    contract_id: str
    op_id: int = Field(ge=0)
    client_id: int = Field(ge=0)
    session_id: str
    type: OpTypeV11
    key: int | None = None
    wid: int | None = None
    gid: int | None = None
    inv_ns: int = Field(ge=0)
    resp_ns: int = Field(ge=0)
    status: OpStatusV11
    error: ErrorInfo | dict[str, Any] | None = None
    opid: int | None = None
    collection: str | None = None
    shard: int | None = None
    settle_ns: int | None = None
    retry_of: int | None = None
    backend_pid: int | None = None
    rowcount: int | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    outputs: Any = None
    plan: str | dict[str, Any] | list[Any] | None = None
    txn_id: str | None = None

    @model_validator(mode="after")
    def _validate_invariants(self) -> HistoryRecord:
        """Kiểm tra 3 bất biến thời gian/dữ liệu ngay khi khởi tạo bản ghi lịch sử."""
        # Đồng hồ đơn điệu: thời điểm nhận phản hồi không được nhỏ hơn thời điểm gửi lệnh
        if self.resp_ns < self.inv_ns:
            raise ValueError(f"Clock monotonicity violated: resp_ns ({self.resp_ns}) < inv_ns ({self.inv_ns})")
        # Thời điểm ổn định settle_ns (nếu có) không được trước lúc gửi lệnh
        if self.settle_ns is not None and self.settle_ns < self.inv_ns:
            raise ValueError(f"settle_ns ({self.settle_ns}) < inv_ns ({self.inv_ns})")
        # Mọi lệnh ghi (UPSERT/INSERT/UPDATE/DELETE) bắt buộc phải có mã phiên bản wid
        if self.type in WRITE_OP_TYPES and self.wid is None:
            raise ValueError(f"Write operation {self.type} (op_id={self.op_id}) must carry wid")
        return self


def validate_record(raw: dict[str, Any]) -> HistoryRecord:
    """Kiểm tra hợp lệ 1 dòng JSON thô từ history.jsonl và chuyển thành đối tượng HistoryRecord."""
    return HistoryRecord.model_validate(raw)


class VerdictRecord(BaseModel):
    """Cấu trúc 1 dòng phán quyết cấp phép đọc trong verdicts.jsonl."""

    op_id: int
    property: PropIDV11
    verdict: VerdictLabelV11
    provenance: str
    permitted_anomaly: bool = False
    permitted_property: str | None = None
    reason_code: str = ""
    evidence: dict[str, Any] = Field(default_factory=dict)


class HistoryVerdictRecord(BaseModel):
    """Cấu trúc 1 dòng phán quyết cấp toàn lịch sử trong history_verdicts.jsonl (kiểm P8)."""

    property: PropIDV11 = PropIDV11.P8
    key: int | None = None
    verdict: VerdictLabelV11
    checker: str = "brute_force"
    reason_code: str = ""
    evidence: dict[str, Any] = Field(default_factory=dict)


def write_bundle(
    bundle_dir: Path | str,
    records: list[HistoryRecord],
    values: dict[str, Any],
    contract: dict[str, Any],
) -> Path:
    """Ghi trọn bộ 3 tệp chuẩn Pha 1 (history.jsonl, values.json, contract.json) ra thư mục bundle."""
    out = Path(bundle_dir)
    out.mkdir(parents=True, exist_ok=True)
    # Sắp xếp lịch sử tăng dần theo op_id trước khi ghi JSONL
    with (out / "history.jsonl").open("w", encoding="utf-8") as fh:
        for rec in sorted(records, key=lambda r: r.op_id):
            fh.write(rec.model_dump_json() + "\n")
    (out / "values.json").write_text(json.dumps(values, indent=2), encoding="utf-8")
    (out / "contract.json").write_text(json.dumps(contract, indent=2), encoding="utf-8")
    return out


def load_bundle(
    bundle_dir: Path | str,
) -> tuple[list[HistoryRecord], dict[str, Any], dict[str, Any]]:
    """Đọc và kiểm tra hợp lệ toàn bộ 3 tệp trong 1 thư mục bundle (history, values, contract)."""
    src = Path(bundle_dir)
    records: list[HistoryRecord] = []
    with (src / "history.jsonl").open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(validate_record(json.loads(line)))
    values = json.loads((src / "values.json").read_text(encoding="utf-8"))
    contract = json.loads((src / "contract.json").read_text(encoding="utf-8"))
    return records, values, contract
