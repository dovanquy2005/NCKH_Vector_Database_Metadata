# ĐỢT 1: NỀN TẢNG — MÔ HÌNH, HỢP ĐỒNG & BỘ LỌC CHUẨN (BƯỚC 1, 2, 3)

- **Mục tiêu:** Xây dựng toàn bộ tầng nền tảng độc lập với cơ sở dữ liệu thật (`core/`, `filters/`, `profiles/`, `scenarios/matrix.py`, `adapters/base.py`).
- **Yêu cầu hạ tầng:** **Chưa cần bật Docker.** Toàn bộ logic được kiểm chứng bằng unit test (`pytest`) chạy xanh 100% cục bộ.
- **Tham chiếu PDF:** Mục 1.3, Mục 2, Mục 3, Mục 4, Mục 5, Mục 6.2, Mục 7.2–7.3, Phụ lục A & B.

---

## Task 1.1 — Khởi tạo & Chuẩn hóa Môi trường Phát triển
- **File liên quan:** `pyproject.toml`, `.gitignore`, `README.md`
- **Công việc cụ thể:**
  - [x] Tạo virtual environment Python 3.11+ (`.venv`) và cài đặt editable `pip install -e ".[dev]"`.
  - [x] Xác nhận `pytest`, `ruff`, `mypy` hoạt động bình thường trên khung dự án trống.
  - [x] Chốt quy ước đặt tên, kiểu JSONL (`operation_history.jsonl`) và chuẩn băm `SHA-256` cho config/schema/data.

---

## Task 1.2 — Mô hình Trạng thái, Lược đồ Trace 16 Trường & Truy vết 8 Trường (`core/models.py`, `core/clock.py`)
- **Tham chiếu PDF:** Mục 2.1, 2.3 (Bảng 4, Bảng 5), Mục 7.2 (Bảng 13), Mục 7.3.
- **Công việc cụ thể:**
  - [x] Cài đặt `src/vdb_verifier/core/clock.py`: wrapper dùng `time.monotonic_ns()` (`CLOCK_MONOTONIC`) ghi cặp `(Invoke_TS, Response_TS)` và hàm kiểm tra thứ tự thời gian thực `happens_before(op1, op2) -> Response_TS(op1) < Invoke_TS(op2)`.
  - [x] Cài đặt `src/vdb_verifier/core/models.py` bằng **Pydantic v2** gồm:
    - `Record`: $O = (\text{id}, v, m, \tau)$ bám sát Schema thống nhất (Bảng 12: `id`, `vector`, `version`, `partition_key`, `brand`, `product_name`, `category_id`, `stock_quantity`, `price`, `is_active`).
    - `ClaimProvenance` Enum: `V`, `V_C`, `R`, `A`, `NA`.
    - `OperationType` Enum: `INSERT`, `UPSERT_OVERRIDE`, `UPSERT_MERGE`, `UPDATE_VECTOR`, `UPDATE_META`, `UPDATE_OBJECT`, `DELETE`, `GET`, `QUERY_EXACT`, `SEARCH_EXACT`, `SEARCH_ANN`.
    - `OperationStatus` Enum: `OK`, `ABORTED`, `INDETERMINATE`.
    - `TraceEntry` (**đủ 16 trường** theo Bảng 5): `Experiment_ID`, `Database_Config_ID`, `Workload_Seed`, `Client_ID`, `Session_ID`, `Operation_ID`, `Object_ID`, `Operation_Type`, `Invoke_TS`, `Response_TS`, `Consistency_Level`, `Write_Acknowledgement`, `Operation_Status`, `Inputs`, `Outputs`, `Observed_Version`.
    - `VerdictLabel` Enum (**7 nhãn** theo Bảng 13): `PASS`, `VIOLATION-V`, `VIOLATION-R`, `VIOLATION-APP`, `INDETERMINATE`, `UNKNOWN`, `NOT-OBSERVABLE`.
    - `VerdictRecord` (**đủ 8 trường** theo Mục 7.3): `verdict_id`, `case_id / property_id`, `atomic_scope_id`, `profile_id / evidence_ids`, `observation`, `history`, `oracle`, `reduction`.
    - `ObservationCapabilities` (6 kênh tối thiểu Bảng 4: `EXISTS`, `META`, `VEC`, `TAG`, `SEARCH`, `TIME`).
  - [x] Hỗ trợ serialize/deserialize `TraceEntry` ra/vào JSONL tốc độ cao, không mất dữ liệu kiểu số nguyên 64-bit.

---

## Task 1.3 — Bộ Sinh Dữ liệu Vector Tất định Thỏa $\delta > 2\varepsilon$ (`core/generator.py`)
- **Tham chiếu PDF:** Mục 2.1 (Công thức (1)), Mục 6.1 (Bảng 11), Mục 6.2 (Bảng 12).
- **Công việc cụ thể:**
  - [x] Cài đặt hàm sinh tất định `generate_vector(obj_id: int, version: int, seed: int, dim: int = 128) -> np.ndarray`:
    - Kiểu `float32`, chuẩn hóa $L_2 = 1.0$ (cho độ đo `COSINE`).
    - Đảm bảo hai phiên bản liên tiếp $v^{(k)}, v^{(k+1)}$ của cùng `obj_id` thỏa mãn $\delta = \|v^{(k+1)} - v^{(k)}\|_2 > 2\varepsilon$.
  - [x] Khai báo bảng cận $\varepsilon$ tham khảo cho $d=128$:
    - `float32`: $\varepsilon = 2.70 \times 10^{-6}$ ($\delta > 5.39 \times 10^{-6}$)
    - `halfvec` (FP16): $\varepsilon = 2.21 \times 10^{-2}$ ($\delta > 4.42 \times 10^{-2}$)
    - `SQ8`: $\varepsilon = 4.45 \times 10^{-2}$ ($\delta > 8.91 \times 10^{-2}$)
    - Cho phép truyền `epsilon_override` sau khi hiệu chuẩn trong pha Pilot (cho `PQ` / nén động).
  - [x] Cài đặt bộ nhận diện phiên bản `infer_vector_version(v_obs, candidates, epsilon)` trả về phiên bản hợp lệ hoặc `NOT-OBSERVABLE` nếu không đảm bảo điều kiện (1).
  - [x] Cài đặt hàm sinh tập dữ liệu khởi tạo chuẩn (pilot 10.000 bản ghi) + tính mã băm `SHA-256` cố định (`schema_data_hash`).

---

## Task 1.4 — Canonical Filter Subset & 3 Bộ Dịch Bộ lọc (`filters/`)
- **Tham chiếu PDF:** Mục 3 (Bảng Ngôn ngữ Bộ lọc Chuẩn hóa), Bảng 12.
- **Công việc cụ thể:**
  - [x] Cài đặt `src/vdb_verifier/filters/ast.py`:
    - Các node AST: `Eq`, `Neq` (trên `brand`, `category_id`, `is_active`), `Lt`, `Lte`, `Gt`, `Gte`, `Between` (trên `price`), `And`, `Or`, `Not`, `IsNull`, `IsNotNull`.
    - Hàm đánh giá tham chiếu `eval_filter(ast_node, metadata: dict) -> bool` theo đúng ngữ nghĩa 3-valued logic / quy tắc `null` & `missing` để Oracle dùng đối chiếu $S_{\text{ref}}$.
  - [x] Cài đặt `src/vdb_verifier/filters/translators.py` gồm 3 bộ dịch độc lập:
    - `to_postgres_sql(ast_node) -> tuple[str, list[Any]]` (sinh mệnh đề `WHERE` có parameterized query chống SQL injection).
    - `to_qdrant_filter(ast_node) -> dict` (sinh cấu trúc `must` / `should` / `must_not`, `match`, `range`, `is_null` / `is_empty`).
    - `to_milvus_expr(ast_node) -> str` (sinh chuỗi Boolean Expression `==`, `!=`, `&&`, `||`, `is null`).
  - [x] Đảm bảo xử lý nhất quán các trường hợp biên: giá trị `NULL`, chuỗi có ký tự đặc biệt, khoảng `BETWEEN`, phủ định `NOT`.

---

## Task 1.5 — Hồ sơ Ngữ nghĩa 9 Trường & Kho Bằng chứng (`profiles/`)
- **Tham chiếu PDF:** Mục 4 (Bảng 8a, 8b, 8c), Phụ lục A (Bảng A.1 `E01–E22`), Phụ lục B (Bảng B.1).
- **Công việc cụ thể:**
  - [x] Định nghĩa Pydantic schema `SemanticProfile` đủ **9 trường** theo Bảng B.1: `vendor_baseline`, `model_topology`, `consistency_knobs`, `write_semantics`, `read_search_path`, `atomic_scope`, `canonical_filter`, `observation_map`, `fault_recovery` + danh sách `claims` (`PG-01..06`, `QD-01..08`, `MV-01..07`) gắn mã `[V]/[V(c)]/[R]/[A]/[N/A]` và `evidence_ids (E01–E22)`.
  - [x] Khởi tạo 3 file cấu hình chuẩn:
    - `profiles/pgvector.profile.json`
    - `profiles/qdrant.profile.json`
    - `profiles/milvus.profile.json`
  - [x] Khởi tạo `profiles/evidence_manifest.json` liệt kê đủ 22 nguồn `E01–E22` (URL gốc, mệnh đề hỗ trợ, trường chờ `snapshot_path` và `sha256` để điền khi chụp lưu trữ).

---

## Task 1.6 — Giao diện Adapter Thống nhất & Ma trận Khả dụng (`adapters/base.py`, `scenarios/matrix.py`)
- **Tham chiếu PDF:** Mục 2.2 (Trường hợp A vs. B), Mục 5.1 (Bảng 9), Mục 5.2 (Bảng 10, `R0–R3`, `S1–S11`).
- **Công việc cụ thể:**
  - [x] Cài đặt `src/vdb_verifier/adapters/base.py`:
    - Lớp trừu tượng `VectorDBAdapter` tách rõ:
      - **Trường hợp A (Atomic Composite Update):** `update_point_atomic(id, vector, metadata, tag, consistency)` (kiểm chứng `P2`).
      - **Trường hợp B (Multi-Operation Workflow):** `update_vector_only(...)` và `update_metadata_only(...)` (chỉ làm đối chứng `VIOLATION-APP`, tuyệt đối không trộn vào Trường hợp A).
      - Các thao tác chuẩn: `insert`, `upsert_override`, `upsert_merge`, `delete`, `get_by_id`, `query_exact`, `search_exact` (Profile A), `search_ann` (Profile B), `collect_greybox_telemetry()`.
  - [x] Cài đặt `src/vdb_verifier/scenarios/matrix.py`:
    - Ánh xạ **Ma trận Khả dụng `SUT × P1–P8`** (Bảng 9) dựa trên `SemanticProfile`.
    - Hàm `build_test_matrix(profiles, scenarios, configs)` tự động sinh danh sách test case hợp lệ và gắn nhãn `[N/A]` kèm mã lý do cho các tổ hợp không áp dụng (ví dụ: `P4` trên Profile B ANN; `P8 [V]` trên Milvus concurrent upsert merge).

---

## Task 1.7 — Bộ Unit Test Nghiệm thu Đợt 1 (`tests/`)
- **Công việc cụ thể:**
  - [x] `tests/test_models_and_clock.py`: Kiểm tra đủ 16 trường Trace, 8 trường Verdict, tính đơn điệu `CLOCK_MONOTONIC`, phân tách `ABORTED` vs `INDETERMINATE`.
  - [x] `tests/test_generator_epsilon.py`: Kiểm tra tính tất định theo `Workload_Seed`, chuẩn hóa $L_2 = 1.0$, khoảng cách $\delta > 2\varepsilon$ trên `float32`/`halfvec`/`SQ8`, và phát hiện `NOT-OBSERVABLE` khi vi phạm (1).
  - [x] `tests/test_filter_translators.py`: Kiểm tra dịch đúng toàn bộ toán tử Canonical Filter Subset sang cả 3 hệ (`PG`, `Qdrant`, `Milvus`) và kiểm tra tính nhất quán của `eval_filter`.
  - [x] `tests/test_profiles_and_matrix.py`: Validate 3 file `*.profile.json`, kiểm tra đủ 22 mã `E01–E22`, và xác minh Ma trận Khả dụng khớp 100% Bảng 9.

---

## Tiêu chí Nghiệm thu Đợt 1 (Acceptance Gates 1, 2, 3)
- [x] `pytest` chạy **xanh 100%** (không cần Docker).
- [x] `ruff check` không có lỗi lint.
- [x] Không có rò rỉ giữa Trường hợp A và Trường hợp B trong `adapters/base.py`.
- [x] Mọi mệnh đề trong 3 file `profiles/*.profile.json` đều truy vết được về `E01–E22`.
