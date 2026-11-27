# ĐỢT 3: HẠ TẦNG DOCKER, 3 ADAPTERS & PHA PILOT (BƯỚC 4 HẠ TẦNG & BƯỚC 5 PILOT)

- **Mục tiêu:** Dựng hạ tầng thực tế cho cả 3 SUT (kèm tiêm lỗi mạng/crash), lập trình 3 Adapter + thu thập Grey-box Telemetry, chạy **pha Pilot** để hiệu chuẩn toàn bộ thông số thực nghiệm và điền hoàn chỉnh **Bảng A.2** (khóa môi trường) và **Bảng C.2** (ngưỡng thống kê tiền đăng ký).
- **Yêu cầu hạ tầng:** **Cần Docker Desktop / Docker Engine** và cài thêm nhóm gói `pip install -e ".[adapters,dev]"`.
- **Tham chiếu PDF:** Mục 2.3 (Grey-box Telemetry), Mục 4, Mục 6, Mục 8.3, Phụ lục A (Bảng A.2), Phụ lục B, Phụ lục C.2 (Bảng C.2).

---

## Task 3.1 — Dựng Hạ tầng Docker Compose & Thu thập Bản chụp Môi trường (`infra/`)
- **Thứ tự khuyến nghị:** Triển khai và kiểm tra chạy ổn định từng hệ một: **`pgvector` $\rightarrow$ `Qdrant` $\rightarrow$ `Milvus`**.
- **Công việc cụ thể:**
  - [ ] **`infra/pgvector/docker-compose.yml`:**
    - Pin chính xác image PostgreSQL 18 + pgvector `v0.8.6`.
    - Bật tường minh cấu hình độ bền WAL: `synchronous_commit = on`, `fsync = on` (cho `R1–R2`, `PG-06`).
  - [ ] **`infra/qdrant/` (tách biệt theo `QD-08`):**
    - `docker-compose.standalone.yml`: 1 nút Qdrant `1.19.x`.
    - `docker-compose.cluster.yml`: Cụm **3 nút** Qdrant `1.19.x` cấu hình rõ `replication_factor`, `shard_number`, hỗ trợ test `WCF`, `ordering`, `read_consistency`, `Read Affinity`, `shard transfer`.
  - [ ] **`infra/milvus/docker-compose.yml`:**
    - Pin chính xác Milvus `2.6.x` (ví dụ `v2.6.25`), kèm `etcd`, `MinIO` (Object Storage) và WAL (Pulsar/Kafka/Woodpecker/RocksMQ — ghi rõ trong hồ sơ theo `MV-07`).
  - [ ] **`infra/toxiproxy/`:**
    - Cấu hình proxy đứng trước cổng API của 3 SUT để tiêm độ trễ, timeout, rớt kết nối cho `S8` và `S10`.
  - [ ] **Script khóa môi trường (`infra/snapshot_env.py`):**
    - Tự động xuất `environment.json` chứa: container image digest (`sha256:...`), phiên bản SDK, mã băm cấu hình topology, thông số CPU/RAM/OS.
    - Tải lưu trữ cục bộ (archival snapshot) kèm `SHA-256` cho 22 tài liệu `E01–E22` vào `profiles/evidence-snapshots/` để điền **Bảng A.2**.

---

## Task 3.2 — Adapter PostgreSQL 18 + pgvector 0.8.6 (`adapters/pgvector_adapter.py`)
- **Tham chiếu PDF:** Bảng 8a (`PG-01..06`), Bảng 11, Bảng 12, Bảng B.1.
- **Công việc cụ thể:**
  - [ ] Tạo bảng quan hệ thống nhất (Bảng 12): `id BIGINT PRIMARY KEY`, `vector vector(128)`, `version BIGINT NOT NULL`, `partition_key BIGINT` (B-Tree), `brand`, `product_name`, `category_id`, `stock_quantity`, `price`, `is_active`.
  - [ ] Hỗ trợ chuyển đổi cấu hình cô lập (`READ COMMITTED`, `REPEATABLE READ`, `SERIALIZABLE`) và bắt đúng `SQLSTATE 40001` gán `Operation_Status = ABORTED` (kèm retry hợp lệ khi kiểm `P8`).
  - [ ] Tách bạch API:
    - **Trường hợp A:** 1 lệnh `UPDATE` hoặc `INSERT ... ON CONFLICT DO UPDATE` trong 1 khối `BEGIN...COMMIT` sửa đồng thời `vector` và metadata.
    - **Trường hợp B:** 2 giao dịch autocommit rời (cập nhật `vector` rồi mới cập nhật metadata).
  - [ ] Tách bạch Profile A vs. Profile B:
    - **Profile A (Exact):** Không tạo index ANN hoặc `SET LOCAL enable_indexscan = off` (bắt buộc dùng `SET LOCAL` khi có connection pool theo `PG-04`).
    - **Profile B (ANN):** Index HNSW (`vector_cosine_ops`), ghi rõ `m`, `ef_construction`, `hnsw.ef_search`, `hnsw.iterative_scan`, `max_scan_tuples`.
  - [ ] **Grey-box Telemetry:** Lưu `EXPLAIN (ANALYZE, BUFFERS)` cho truy vấn lọc/tìm kiếm và snapshot `pg_stat_activity` / LSN nội bộ.

---

## Task 3.3 — Adapter Qdrant 1.19.x (`adapters/qdrant_adapter.py`)
- **Tham chiếu PDF:** Bảng 8b (`QD-01..08`), Bảng 11, Bảng 12, Bảng B.2.
- **Công việc cụ thể:**
  - [ ] Tạo collection `size=128`, `Cosine`, payload indexes cho `partition_key`, `brand`, `category_id`, `price`, `is_active`.
  - [ ] Ánh xạ đầy đủ tham số nhất quán vào `TraceEntry.Consistency_Level` và `Write_Acknowledgement`: `wait` (`true`/`false`), `write_consistency_factor (WCF)`, `ordering` (`weak`/`medium`/`strong`), `read_consistency` (`1`/`majority`/`quorum`/`all`), `Read Affinity`, `prevent_unoptimized`.
  - [ ] Xử lý chuẩn `QD-05`: Khi lệnh ghi trả lỗi do không đủ `WCF` hoặc timeout $\Rightarrow$ bắt buộc gán `Operation_Status = INDETERMINATE` (không được gán `ABORTED`) và ghi lại `op_num` / trạng thái `acknowledged`/`completed`.
  - [ ] Tách bạch API:
    - **Trường hợp A:** 1 lệnh `Upsert Point` đơn lẻ chứa cả vector và payload (`wait=true`).
    - **Trường hợp B:** Gọi rời `update_vectors` rồi `set_payload`.
  - [ ] Tách bạch Profile A (`params.exact = true`) vs. Profile B (HNSW, ghi rõ `m`, `ef_construct`, `hnsw_ef`, quantization, trạng thái optimizer).
  - [ ] **Grey-box Telemetry:** Ghi nhận `/telemetry`, trạng thái cluster/shard transfer và optimizer status.

---

## Task 3.4 — Adapter Milvus 2.6.x (`adapters/milvus_adapter.py`)
- **Tham chiếu PDF:** Bảng 8c (`MV-01..07`), Bảng 11, Bảng 12, Bảng B.3.
- **Công việc cụ thể:**
  - [ ] Tạo collection `INT64` PK (`autoID=False`), `FLOAT_VECTOR(128)` (`COSINE`), các trường scalar chuẩn (bật `nullable` cho trường test `IS NULL`).
  - [ ] Tuân thủ `MV-01` & `MV-05`: Không giả định `Insert` trùng PK sẽ ném lỗi; dùng `Upsert` (phân biệt rõ chế độ `override` vs. `merge` / `partial_update=True`) để cập nhật.
  - [ ] Hỗ trợ đầy đủ 4 mức nhất quán (`Strong`, `Bounded`, `Session`, `Eventually`), ghi lại chính xác `mutation_timestamp` (từ Coordinator), `GuaranteeTs` của truy vấn đọc, và trạng thái load của collection/partition.
  - [ ] Tách bạch Profile A (chỉ mục `FLAT` vét cạn 100% hoặc `Query`) vs. Profile B (chỉ mục `HNSW`, ghi rõ `M`, `efConstruction`, `ef`, trạng thái segment `Growing`/`Sealed`).
  - [ ] **Grey-box Telemetry:** Ghi nhận `ServiceTime` của QueryNode, `GuaranteeTs`, trạng thái segment và log compaction của DataCoord.

---

## Task 3.5 — Bộ Tiêm Lỗi Hạ tầng (`faults/injector.py`)
- **Tham chiếu PDF:** Mục 5.2 (4 cấp phục hồi `R0–R3`, kịch bản `S8–S10`).
- **Công việc cụ thể:**
  - [ ] **`R1` (Graceful Restart):** `docker stop` $\rightarrow$ `docker start` tại biên xác nhận ghi.
  - [ ] **`R2` (Abrupt Crash):** `docker kill -s SIGKILL` ngay sau khi nhận ack ghi (khi đã khóa WAL/fsync/Object Storage).
  - [ ] **`R3` (Network Partition / Timeout / Shard Transfer):**
    - Dùng `Toxiproxy` tiêm độ trễ vượt timeout client (tạo `INDETERMINATE` cho `S8`).
    - Dùng `docker network disconnect` / `connect` cô lập 1 node Qdrant cluster hoặc QueryNode/WAL của Milvus (cho `S10`), ghi nhận mốc hội tụ `GuaranteeTs`/quorum.
  - [ ] Xuất lịch trình tiêm lỗi đầy đủ ra `seed_scheduler_fault_schedule.json`.

---

## Task 3.6 — Chạy Pha Pilot & Hoàn thiện Bảng A.2, Bảng C.2
- **Tham chiếu PDF:** Mục 6.1 (Nguyên tắc không gán cứng siêu tham số HNSW), Mục 8.3 (Quy trình 6 bước), Phụ lục A.2 & C.2.
- **Công việc cụ thể:**
  - [ ] Khởi chạy bộ dữ liệu pilot chuẩn **10.000 bản ghi** ($d=128$, `float32`, $L_2 = 1.0$, khóa `SHA-256`).
  - [ ] Hiệu chuẩn $\varepsilon$ thực tế nếu có cấu hình nén động/`PQ` ($\varepsilon = \max_i \|\hat{v}_i - v_i\| \times \text{hệ số an toàn}$).
  - [ ] Đo 7 đại lượng tiền đăng ký trong **Bảng C.2** trên từng SUT:
    1. **FPR Bound:** Chạy thử trên `C1`, `C3` và tập lịch sử chuẩn để đo tương quan nội cụm $\rho$ $\Rightarrow$ tính `n_ind`, `DEFF`, `K_runs`.
    2. **Mutation Sensitivity:** Chạy 8 nhóm đột biến qua nhiều seed, chốt khoảng tin cậy.
    3. **Checker `UNKNOWN` Ceiling:** Vẽ đường cong thời gian duyệt trạng thái theo số thao tác/khóa và mức tranh chấp (`RQ4`) $\Rightarrow$ chốt ngưỡng độ dài lịch sử tối đa.
    4. **Coverage Saturation:** Tăng dần `Workload_Seed` đến khi độ lợi biên trạng thái mới bão hòa.
    5. **Replay Budget:** Đo tỷ lệ tái hiện thành công khi khóa `Workload_Seed` + `Barrier` để chốt số lần replay mục tiêu.
    6. **Runtime & Operations Budget:** Đo chu kỳ kích hoạt optimizer/compaction/WAL nền của từng SUT để chốt thời lượng mỗi run.
    7. **ANN Stability Baseline:** Đo phân phối nền của $J(Q_1, Q_2)$ và `Recall@K` trong Profile B khi không có lỗi (trước/trong/sau compaction) và chốt siêu tham số HNSW riêng cho từng SUT.
  - [ ] Đóng băng toàn bộ giá trị Bảng A.2 & Bảng C.2 vào `test-manifest.json` trước khi chuyển sang Đợt 4.

---

## Tiêu chí Nghiệm thu Đợt 3 (Acceptance Gate 4 hạ tầng & Gate 5 Pilot)
- [ ] Cả 3 Adapter vượt qua bài smoke test đọc/ghi, dịch bộ lọc thật trên DB thật, ghi đủ **16 trường Trace** + **Grey-box Telemetry**.
- [ ] Tiêm lỗi `R1`, `R2`, `R3` hoạt động ổn định và tự phục hồi được môi trường sau mỗi run.
- [ ] **Bảng A.2** và **Bảng C.2** được điền đầy đủ bằng số liệu đo thực tế từ pha Pilot (không còn giá trị `[Xác định qua Pilot]`).
- [ ] Đóng băng `test-manifest.json` trước khi chạy chiến dịch chính thức.
