"""Step 1 & 6: Bundle I/O, validation, vector decoding, and deterministic JSONL output."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import json
import math
from pathlib import Path
import struct
from typing import Any

WRITE_TYPES = frozenset({"UPSERT", "INSERT", "UPDATE_VECTOR", "UPDATE_META", "DELETE"})
VECTOR_WRITE_TYPES = frozenset({"UPSERT", "INSERT", "UPDATE_VECTOR"})
META_WRITE_TYPES = frozenset({"UPSERT", "INSERT", "UPDATE_META"})
READ_TYPES = frozenset({"GET", "SEARCH", "SEARCH_ID", "GET_DUAL"})
SEARCH_TYPES = frozenset({"SEARCH", "SEARCH_ID", "GET_DUAL"})
VALID_STATUSES = frozenset({"OK", "ACK", "FAIL", "INDET"})
VALID_SEMANTICS = frozenset({"sync_linearizable", "async_ordered"})


class BundleValidationError(ValueError):
    """Raised when an input bundle violates the specs/09 or specs/06 contract."""


@dataclass(frozen=True, slots=True)
class Contract:
    contract_id: str
    semantics: str
    tau: float
    tau_score: float
    epsilon_dec: float
    wal_ordered: bool


@dataclass(frozen=True, slots=True)
class Operation:
    op_id: int
    op_type: str
    key: int | None
    wid: int | None
    gid: int | None
    inv_ns: int
    resp_ns: int
    status: str
    opid: int | None
    collection: str | None
    shard: int | None
    settle_ns: int | None
    retry_of: int | None
    rowcount: int | None
    inputs: dict[str, Any]
    outputs: Any


@dataclass(frozen=True, slots=True)
class Values:
    dim: int
    vectors: dict[int, tuple[float, ...]]
    vector_bytes: dict[int, bytes]
    meta: dict[int, dict[str, Any]]
    queries: dict[int, tuple[float, ...]]


@dataclass(frozen=True, slots=True)
class Bundle:
    contract: Contract
    values: Values
    operations: tuple[Operation, ...]


def _require_int(value: Any, field: str, *, allow_none: bool = False) -> int | None:
    if value is None:
        if allow_none:
            return None
        raise BundleValidationError(f"Missing required integer field '{field}'")
    if isinstance(value, bool) or not isinstance(value, int):
        raise BundleValidationError(f"Field '{field}' must be int, got {type(value).__name__}")
    return value


def _require_float(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BundleValidationError(f"Field '{field}' must be numeric, got {type(value).__name__}")
    f = float(value)
    if not math.isfinite(f):
        raise BundleValidationError(f"Field '{field}' must be finite, got {value!r}")
    return f


def _parse_int_key(raw_key: Any, container_name: str) -> int:
    try:
        if isinstance(raw_key, bool):
            raise ValueError("bool is not a valid int key")
        return int(raw_key)
    except (TypeError, ValueError) as exc:
        raise BundleValidationError(
            f"Invalid integer key {raw_key!r} in '{container_name}'"
        ) from exc


def _parse_vector(raw_vec: Any, dim: int, label: str) -> tuple[tuple[float, ...], bytes]:
    if not isinstance(raw_vec, list) or len(raw_vec) != dim:
        got = len(raw_vec) if isinstance(raw_vec, list) else type(raw_vec).__name__
        raise BundleValidationError(f"Vector {label} must have length {dim}, got {got}")
    floats: list[float] = []
    for i, x in enumerate(raw_vec):
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            raise BundleValidationError(f"Vector {label}[{i}] must be numeric")
        fx = float(x)
        if not math.isfinite(fx):
            raise BundleValidationError(f"Vector {label}[{i}] must be finite")
        floats.append(fx)
    packed = struct.pack(f"<{dim}f", *floats)
    f32_tuple = struct.unpack(f"<{dim}f", packed)
    return f32_tuple, packed


def _default_epsilon_dec(contract_id: str) -> float:
    upper = contract_id.upper()
    if upper.startswith("PG"):
        return 0.0
    if upper.startswith("QD") or "QDRANT" in upper:
        return 1e-4
    return 1e-4


def load_contract(path: Path) -> Contract:
    if not path.is_file():
        raise BundleValidationError(f"Missing contract file: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BundleValidationError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise BundleValidationError(f"{path} must contain a JSON object")

    contract_id = raw.get("contract_id")
    if not isinstance(contract_id, str) or not contract_id:
        raise BundleValidationError("contract.json missing non-empty string 'contract_id'")

    semantics = raw.get("semantics")
    if semantics not in VALID_SEMANTICS:
        raise BundleValidationError(
            f"Unsupported contract semantics {semantics!r}; expected one of {sorted(VALID_SEMANTICS)}"
        )

    tau = _require_float(raw.get("tau", 2e-4), "tau")
    tau_score = _require_float(raw.get("tau_score", 1e-4), "tau_score")
    if tau < 0 or tau_score < 0:
        raise BundleValidationError("tau and tau_score must be non-negative")

    raw_eps = raw.get("epsilon_dec", raw.get("eps_dec"))
    epsilon_dec = (
        _default_epsilon_dec(contract_id)
        if raw_eps is None
        else _require_float(raw_eps, "epsilon_dec")
    )
    if epsilon_dec < 0:
        raise BundleValidationError("epsilon_dec must be non-negative")

    raw_wal = raw.get("wal_ordered")
    if raw_wal is None:
        wal_ordered = semantics == "async_ordered"
    elif isinstance(raw_wal, bool):
        wal_ordered = raw_wal
    else:
        raise BundleValidationError("contract.json 'wal_ordered' must be bool if provided")

    return Contract(
        contract_id=contract_id,
        semantics=semantics,
        tau=tau,
        tau_score=tau_score,
        epsilon_dec=epsilon_dec,
        wal_ordered=wal_ordered,
    )


def load_values(path: Path) -> Values:
    if not path.is_file():
        raise BundleValidationError(f"Missing values file: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BundleValidationError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise BundleValidationError(f"{path} must contain a JSON object")

    dim = _require_int(raw.get("dim"), "dim")
    assert dim is not None
    if dim <= 0:
        raise BundleValidationError(f"values.json 'dim' must be positive, got {dim}")

    raw_vectors = raw.get("vectors", {})
    if not isinstance(raw_vectors, dict):
        raise BundleValidationError("values.json 'vectors' must be an object")
    vectors: dict[int, tuple[float, ...]] = {}
    vector_bytes: dict[int, bytes] = {}
    for k_raw, v_raw in raw_vectors.items():
        wid = _parse_int_key(k_raw, "vectors")
        vec, packed = _parse_vector(v_raw, dim, f"vectors[{wid}]")
        vectors[wid] = vec
        vector_bytes[wid] = packed

    raw_meta = raw.get("meta", {})
    if not isinstance(raw_meta, dict):
        raise BundleValidationError("values.json 'meta' must be an object")
    meta: dict[int, dict[str, Any]] = {}
    for k_raw, m_raw in raw_meta.items():
        wid = _parse_int_key(k_raw, "meta")
        if not isinstance(m_raw, dict):
            raise BundleValidationError(f"values.json meta[{wid}] must be an object")
        meta[wid] = m_raw

    raw_queries = raw.get("queries", {})
    if not isinstance(raw_queries, dict):
        raise BundleValidationError("values.json 'queries' must be an object")
    queries: dict[int, tuple[float, ...]] = {}
    for k_raw, q_raw in raw_queries.items():
        qseq = _parse_int_key(k_raw, "queries")
        qvec, _ = _parse_vector(q_raw, dim, f"queries[{qseq}]")
        queries[qseq] = qvec

    return Values(
        dim=dim,
        vectors=vectors,
        vector_bytes=vector_bytes,
        meta=meta,
        queries=queries,
    )


def load_history(path: Path, values: Values) -> tuple[Operation, ...]:
    if not path.is_file():
        raise BundleValidationError(f"Missing history file: {path}")

    ops: list[Operation] = []
    seen_op_ids: set[int] = set()

    with path.open("r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                rec = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise BundleValidationError(f"Invalid JSON at {path}:{line_no}: {exc}") from exc
            if not isinstance(rec, dict):
                raise BundleValidationError(f"Record at {path}:{line_no} must be a JSON object")

            op_id = _require_int(rec.get("op_id"), f"line {line_no} op_id")
            assert op_id is not None
            if op_id in seen_op_ids:
                raise BundleValidationError(f"Duplicate op_id {op_id} at {path}:{line_no}")
            seen_op_ids.add(op_id)

            op_type = rec.get("type")
            if not isinstance(op_type, str) or (
                op_type not in WRITE_TYPES and op_type not in READ_TYPES
            ):
                raise BundleValidationError(f"Unknown op type {op_type!r} at op_id={op_id}")

            status = rec.get("status")
            if status not in VALID_STATUSES:
                raise BundleValidationError(f"Invalid status {status!r} at op_id={op_id}")

            inv_ns = _require_int(rec.get("inv_ns"), f"op {op_id} inv_ns")
            resp_ns = _require_int(rec.get("resp_ns"), f"op {op_id} resp_ns")
            assert inv_ns is not None and resp_ns is not None
            if resp_ns < inv_ns:
                raise BundleValidationError(
                    f"resp_ns ({resp_ns}) < inv_ns ({inv_ns}) at op_id={op_id}"
                )

            key = _require_int(rec.get("key"), f"op {op_id} key", allow_none=True)
            wid = _require_int(rec.get("wid"), f"op {op_id} wid", allow_none=True)
            gid = _require_int(rec.get("gid"), f"op {op_id} gid", allow_none=True)
            opid = _require_int(rec.get("opid"), f"op {op_id} opid", allow_none=True)
            shard = _require_int(rec.get("shard"), f"op {op_id} shard", allow_none=True)
            settle_ns = _require_int(rec.get("settle_ns"), f"op {op_id} settle_ns", allow_none=True)
            retry_of = _require_int(rec.get("retry_of"), f"op {op_id} retry_of", allow_none=True)
            rowcount = _require_int(rec.get("rowcount"), f"op {op_id} rowcount", allow_none=True)

            collection = rec.get("collection")
            if collection is not None and not isinstance(collection, str):
                raise BundleValidationError(f"op {op_id} 'collection' must be string or null")

            inputs = rec.get("inputs")
            if inputs is None:
                inputs = {}
            elif not isinstance(inputs, dict):
                raise BundleValidationError(f"op {op_id} 'inputs' must be an object")

            if op_type in WRITE_TYPES:
                if key is None:
                    raise BundleValidationError(f"Write op {op_id} ({op_type}) missing 'key'")
                if op_type != "DELETE" and wid is None:
                    raise BundleValidationError(f"Write op {op_id} ({op_type}) missing 'wid'")
                if op_type in VECTOR_WRITE_TYPES and wid is not None and wid not in values.vectors:
                    raise BundleValidationError(
                        f"Write op {op_id} ({op_type}) references missing vector wid={wid}"
                    )
                if op_type in META_WRITE_TYPES and wid is not None and wid not in values.meta:
                    raise BundleValidationError(
                        f"Write op {op_id} ({op_type}) references missing meta wid={wid}"
                    )
            elif op_type == "GET":
                if key is None:
                    raise BundleValidationError(f"GET op {op_id} missing 'key'")
            elif op_type in SEARCH_TYPES:
                qseq = inputs.get("query_seq")
                qwid = inputs.get("query_wid")
                if qseq is not None:
                    qseq_int = _parse_int_key(qseq, f"op {op_id} inputs.query_seq")
                    if qseq_int not in values.queries:
                        raise BundleValidationError(
                            f"SEARCH op {op_id} references missing query_seq={qseq_int}"
                        )
                elif qwid is not None:
                    qwid_int = _parse_int_key(qwid, f"op {op_id} inputs.query_wid")
                    if qwid_int not in values.vectors:
                        raise BundleValidationError(
                            f"SEARCH op {op_id} references missing query_wid={qwid_int}"
                        )
                else:
                    raise BundleValidationError(
                        f"SEARCH op {op_id} missing both 'query_seq' and 'query_wid'"
                    )

            ops.append(
                Operation(
                    op_id=op_id,
                    op_type=op_type,
                    key=key,
                    wid=wid,
                    gid=gid,
                    inv_ns=inv_ns,
                    resp_ns=resp_ns,
                    status=status,
                    opid=opid,
                    collection=collection,
                    shard=shard,
                    settle_ns=settle_ns,
                    retry_of=retry_of,
                    rowcount=rowcount,
                    inputs=inputs,
                    outputs=rec.get("outputs"),
                )
            )

    return tuple(ops)


def load_bundle(bundle_dir: Path) -> Bundle:
    """Load and validate contract.json, values.json, and history.jsonl from `bundle_dir`."""
    bundle_path = Path(bundle_dir)
    if not bundle_path.is_dir():
        raise BundleValidationError(f"Bundle directory does not exist: {bundle_path}")
    contract = load_contract(bundle_path / "contract.json")
    values = load_values(bundle_path / "values.json")
    operations = load_history(bundle_path / "history.jsonl", values)
    return Bundle(contract=contract, values=values, operations=operations)


def write_output(records: list[dict[str, Any]], out_path: Path) -> None:
    """Write deterministic UTF-8 JSONL with LF line endings."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(rec, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        for rec in records
    ]
    payload = ("\n".join(lines) + "\n") if lines else ""
    target.write_text(payload, encoding="utf-8", newline="\n")


def _decode_raw_vector(outputs: dict[str, Any], dim: int) -> tuple[bytes, tuple[float, ...]] | None:
    vec_b64 = outputs.get("vec_b64")
    if isinstance(vec_b64, str):
        try:
            raw = base64.b64decode(vec_b64, validate=True)
        except Exception:
            return None
        if len(raw) != dim * 4:
            return None
        return raw, struct.unpack(f"<{dim}f", raw)

    vec_list = outputs.get("vec")
    if isinstance(vec_list, list) and len(vec_list) == dim:
        try:
            floats = [float(x) for x in vec_list]
            if not all(math.isfinite(x) for x in floats):
                return None
            raw = struct.pack(f"<{dim}f", *floats)
            return raw, struct.unpack(f"<{dim}f", raw)
        except (TypeError, ValueError, struct.error):
            return None
    return None


def _exact_field_equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    return a == b


def decode_get_observation(
    read_op: Operation,
    all_key_writes: tuple[Operation, ...],
    values: Values,
    contract: Contract,
) -> tuple[bool, tuple[int, int] | None]:
    """Decode a GET observation into (ok_to_decode, state) per specs/07 §4 & specs/03 P6."""
    if read_op.status != "OK" or not isinstance(read_op.outputs, dict):
        return False, None

    outputs = read_op.outputs
    found = outputs.get("found")
    if found is False:
        return True, None
    if found is not True:
        return False, None

    vec_candidates: set[int] = set()
    meta_candidates: set[int] = set()
    for w in all_key_writes:
        if w.inv_ns < read_op.resp_ns and w.wid is not None:
            if w.op_type in VECTOR_WRITE_TYPES:
                vec_candidates.add(w.wid)
            if w.op_type in META_WRITE_TYPES:
                meta_candidates.add(w.wid)

    vid: int | None = None
    decoded_vec = _decode_raw_vector(outputs, values.dim)
    if decoded_vec is not None:
        raw_bytes, vec_vals = decoded_vec
        matched_vids: list[int] = []
        if contract.epsilon_dec == 0.0:
            for cand_wid in vec_candidates:
                if values.vector_bytes.get(cand_wid) == raw_bytes:
                    matched_vids.append(cand_wid)
        else:
            eps_sq = contract.epsilon_dec * contract.epsilon_dec
            for cand_wid in vec_candidates:
                cand_vec = values.vectors.get(cand_wid)
                if cand_vec is None:
                    continue
                dist_sq = sum((a - b) * (a - b) for a, b in zip(vec_vals, cand_vec))
                if dist_sq <= eps_sq:
                    matched_vids.append(cand_wid)
        if len(matched_vids) != 1:
            return False, None
        vid = matched_vids[0]
    elif isinstance(outputs.get("vid"), int) and not isinstance(outputs.get("vid"), bool):
        cand_vid = outputs["vid"]
        if cand_vid not in vec_candidates:
            return False, None
        vid = cand_vid
    else:
        return False, None

    payload = outputs.get("payload")
    if isinstance(payload, dict):
        raw_mwid = payload.get("m_wid")
        if isinstance(raw_mwid, bool) or not isinstance(raw_mwid, int):
            return False, None
        mid = raw_mwid
        if mid not in meta_candidates:
            return False, None
        expected_meta = values.meta.get(mid)
        if expected_meta is None:
            return False, None
        for field_name, expected_val in expected_meta.items():
            if field_name not in payload or not _exact_field_equal(payload[field_name], expected_val):
                return False, None
    elif isinstance(outputs.get("mid"), int) and not isinstance(outputs.get("mid"), bool):
        cand_mid = outputs["mid"]
        if cand_mid not in meta_candidates:
            return False, None
        mid = cand_mid
    else:
        return False, None

    return True, (vid, mid)
