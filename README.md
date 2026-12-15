# VDB Verifier — Khung Kiểm thử Tính Nhất quán theo Hợp đồng cho Vector DBMS (Spec v1.1)

Khung kiểm chứng thực nghiệm **Scope B** (Đặc tả `v1.1`, Bộ Kiểm tra **7 Cổng** `1.0.0-refmodel-a`) đánh giá tính nguyên tử và tính nhất quán giữa vector và metadata trên **PostgreSQL 18.7 + pgvector 0.8.7** và **Qdrant 1.19.2** (kèm **Qdrant 1.20.2** làm phiên bản đối chứng lỗi thật `S13 / #11075`).

---

## Phạm vi & Phiên bản đã ghim (`D-001`, `D-002`, `D-008`)

- **PostgreSQL 18.7 + pgvector 0.8.7** (`127.0.0.1:55432`) — hợp đồng `PG-AUTOCOMMIT` (`sync_linearizable`), kiểm thử các kịch bản `S1–S6, S8, S12` (gồm cả 3 mức cô lập `Read Committed`, `Repeatable Read`, `Serializable` trên `S2`).
- **Qdrant 1.19.2** (`127.0.0.1:56333`, SUT đơn nút) — hợp đồng `QD-1NODE-WAIT` (`sync_linearizable`) và `QD-1NODE-NOWAIT` (`async_ordered`) trên `S2, S4, S6`, kèm `S12` (kiểm soát âm tính HNSW) và `S13` (lỗi lọc thực tế `#11075`).
- **Qdrant 1.20.2** (`127.0.0.1:56433`, hệ đối chứng — Control) — chạy song song `S13` nhằm xác nhận bản vá lỗi `#11075`.

---

## Tóm tắt kết quả thực nghiệm chính thức (10 seeds `401–410`)

- **Gate G2 (Chống lỗi Oracle — `refmodel_a` vs `refmodel_b`):** Trùng khớp **100% (`10.618 / 10.618` phép đọc, `0` mismatch, `0` `UNKNOWN`)** trên toàn bộ 3 tầng kiểm định (18 conformance `F01–F18` + 800 differential `D001–D800` + 190 lượt chạy Docker thật).
- **RQ1 (Tuân thủ hợp đồng trên 190 lượt chạy / 21.700 thao tác):**
  - Bắt chính xác **100 / 100** vi phạm lọc `#11075` (`P3:VIOLATION-R`) trên **Qdrant 1.19.2**, và **`0 / 100`** trên bản vá **Qdrant 1.20.2**.
  - `0` vi phạm tính nguyên tử mức lệnh đơn (`P0/P2`) và `P8 = PASS` trên mọi hợp đồng đồng bộ.
  - Phân tách chính xác **300** trường hợp xé đôi tầng ứng dụng (`P2-APP:APP-INVARIANT` trên `S6`) và **185** trường hợp sót Top-10 do xấp xỉ HNSW (`P4:ANN-MISS` trên `S12`, `Recall@10 = 0,759 ± 0,040`).
- **RQ2 (Đối sánh 7 Cổng vs 4 Baseline `B1–B4`):** Bộ Kiểm tra 7 Cổng đạt **`Precision = 1,000` · `Recall = 1,000` · `F1 = 1,000`**, loại bỏ hoàn toàn **185 báo động giả ANN** của `B1`, **8 báo động giả đồng thời** của `B4`, và **100 ca bỏ lọt lỗi lọc** của `B2`.
- **RQ3 (Hiệu năng chấm Offline):** Chấm xong toàn bộ 190 lượt chạy (4.650 phép đọc) trong **`6,66 giây`** (trung bình `35 ms/lượt`, trung vị `7,4 ms/lượt`).

Xem chi tiết báo cáo và biểu đồ tại [docs/Ket_Qua_Thuc_Nghiem_NCKH.md](docs/Ket_Qua_Thuc_Nghiem_NCKH.md).

---

## Cấu trúc thư mục chính

- `infra/docker-compose.yml`: Hạ tầng Docker hợp nhất 3 container (ghim phiên bản, lắng nghe `127.0.0.1`, tắt telemetry, giới hạn `4 CPU / 2 GiB`).
- `profiles/contracts.yaml`: Nguồn chân lý duy nhất cho hợp đồng (`PG-AUTOCOMMIT`, `QD-1NODE-WAIT`, `QD-1NODE-NOWAIT`), 24 claim và ma trận nguồn gốc.
- `src/vdb_verifier/`:
  - `core/contracts.py`, `core/schema.py`, `core/generator.py`: Lược đồ 21 trường JSONL, bundle `specs/09`, bộ sinh vector `δ_min = 0.1`, giải mã `decode_vec` (PG bit-exact / Qdrant `1e-4`), điều hướng khóa `D-009`.
  - `adapters/pg.py`, `adapters/qdrant_rest.py`: Adapter PG (kết nối exact riêng + `EXPLAIN` Cổng 0c + `settle` cho `INDET`) và Adapter Qdrant REST thuần (`httpx`, `OK/ACK/FAIL/INDET`).
  - `oracle/checker.py`, `oracle/p8_bruteforce.py`, `oracle/refmodel_a/`: Bộ Kiểm tra **7 Cổng (0–6)** tích hợp `refmodel_a`, 11 nhãn phán quyết, `permitted_anomaly` và kiểm tuyến tính hóa toàn lịch sử `P8`.
  - `scenarios/suite.py`: Bộ kịch bản `S1–S6, S8, S11, S12, S13`.
  - `runner/campaign.py`, `runner/live_demo.py`: Bộ chạy chiến dịch đa seed (xuất `run_verdict_table.csv`, `baseline_comparison.csv`, `SHA256SUMS.txt`) và demo trực tiếp.
  - `validation/baselines.py`, `validation/generate_fuzz_800.py`: 4 Baseline (`B1–B4`), `Recall@k` có xét hòa, Holm–Bonferroni, và bộ sinh 800 test vi sai.
- `handoff_G0-5/TestCase/`: Bộ thẩm định Gate G2 gồm `specs/`, `conformance_18_tests/`, `differential_800_tests/`, `refmodel_a/`, `refmodel_b/` và `diff_model_ab.py`.
- `docs/`: Tài liệu phương pháp luận (`Phuong_phap_luan_VectorDB_v2_HoanChinh.pdf`), sơ đồ quy trình (`tong_the_quy_trinh_v2.png`), báo cáo thực nghiệm (`Ket_Qua_Thuc_Nghiem_NCKH.md`) và biểu đồ `RQ1`/`RQ2`.
- `tests/test_verifier.py`: Bộ unit test kiểm định đặc tả `v1.1`.

---

## Hướng dẫn chạy nhanh

```powershell
# 1. Khởi chạy 3 container Docker (PostgreSQL 18.7 + Qdrant 1.19.2 + Qdrant 1.20.2)
docker compose -f infra/docker-compose.yml up -d

# 2. Chạy unit test kiểm định khung v1.1
.venv\Scripts\pytest tests/test_verifier.py -v

# 3. Đối chiếu chéo Gate G2 (refmodel_a vs refmodel_b) trên bộ conformance & differential
.venv\Scripts\python handoff_G0-5\TestCase\diff_model_ab.py

# 4. Chạy lại chiến dịch thực nghiệm chính thức 10 seeds (190 lượt chạy)
.venv\Scripts\python -m vdb_verifier.runner.campaign --seeds 401-410 --out-dir runs/campaign_10seeds
```
