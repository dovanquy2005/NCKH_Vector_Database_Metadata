# ĐỢT 4: THỰC NGHIỆM CHÍNH THỨC, ĐÓNG GÓP MỚI & 13 ARTIFACTS (BƯỚC 6, 7)

- **Mục tiêu:** Triển khai đủ 11 họ kịch bản (`S1–S11`), xác lập bằng chứng đóng góp khoa học mới (Mục 8.2), chạy Chiến dịch Kép (`Profile A` vs. `Profile B`) trên toàn bộ ma trận cấu hình đã khóa ở Đợt 3, rút gọn vết lỗi bằng Delta Debugging, đóng gói **13 Artifacts tái lập** và tổng hợp kết quả trả lời trọn vẹn `RQ1–RQ5`.
- **Tham chiếu PDF:** Mục 5.2 (`S1–S11`, `R0–R3`), Mục 6.1, Mục 8.2 (Bảng 15), Mục 9 (Bảng 17, 7 chỉ số, 13 Artifacts, Bảng 18, Mẫu kết luận chuẩn), Phụ lục C.1.

---

## Task 4.1 — Hiện thực hóa Đủ 11 Họ Kịch bản (`scenarios/s01_*.py` .. `s11_*.py`)
- **Tham chiếu PDF:** Mục 5.2, Phụ lục C.1 (Bảng C.1).
- **Công việc cụ thể:**
  - [ ] **`S1` — Static Existence (`P1`):** Đối chiếu tồn tại ở trạng thái tĩnh giữa `GET/Query` và `SEARCH_EXACT`.
  - [ ] **`S2` — Single-Record Read/Write (`P2`, `P6`):** Đọc/ghi đơn bản ghi có $\delta > 2\varepsilon$, xác minh toàn vẹn vector–metadata–tag.
  - [ ] **`S3` — Filter Soundness & Completeness (`P3`, `P4`):** Quét toàn bộ tổ hợp toán tử Canonical Filter Subset trên cả Profile A (kiểm `P3` + `P4`) và Profile B (kiểm `P3` + đo `Recall@K`).
  - [ ] **`S4` — Delete / Filter-Flip Visibility (`P5`, `P3`, `P7`):** Xóa hoặc cập nhật cờ lọc $F(x) \to \neg F(x)$, sau đó chạy Cây 5 Cổng tại `end(U) < start(Q)`.
  - [ ] **`S5` — Multi-Writer Same-Key Contention (`P2`, `P6`, `P8`):** Nhiều luồng đồng thời qua `Barrier` cùng cập nhật 1 khóa, kiểm tra `P8` (nếu đủ điều kiện kích hoạt).
  - [ ] **`S6` — Independent Field Updates (`P2` — Trường hợp A vs. B):** Chạy đối chứng Trường hợp A (1 lệnh nguyên tử) vs. Trường hợp B (2 lệnh rời, chứng minh phát hiện `VIOLATION-APP`).
  - [ ] **`S7` — Partial Batch Failure (`[R]`):** Tiêm lỗi nửa chừng trong batch nhiều bản ghi (đánh giá mức thăm dò `[R]` cho Qdrant/Milvus).
  - [ ] **`S8` — Timeout, Retry & Idempotency (`P6`, `P8`):** Dùng Toxiproxy gây timeout $\Rightarrow$ phát sinh `INDETERMINATE`, sau đó retry và kiểm tra tính lũy đẳng.
  - [ ] **`S9` — Restart / Crash tại Biên Xác nhận Ghi (`R1`, `R2`):** Gửi lệnh ghi, nhận ack rồi lập tức `docker stop` (`R1`) hoặc `SIGKILL` (`R2`), khởi động lại kiểm tra độ bền dữ liệu.
  - [ ] **`S10` — Replica Failure, Network Partition, Leader/Shard Transfer (`P5`, `P7`, `P8`, `R3`):** Cô lập nút trên Qdrant cluster 3-node và Milvus, kiểm tra hội tụ khả kiến theo `GuaranteeTs`/quorum.
  - [ ] **`S11` — Consistency Level Sensitivity Matrix:** Quét toàn bộ các mức nhất quán (PG: `RC`/`RR`/`SER`; Qdrant: `wait=false` vs `wait=true` + `weak`/`strong` + `1`/`majority`/`all`; Milvus: `Eventually`/`Bounded`/`Session`/`Strong`) để lập bảng so sánh hành vi.

---

## Task 4.2 — Xác lập Bằng chứng Đóng góp Khoa học Mới (Bước 6 — Mục 8.2)
- **Tham chiếu PDF:** Mục 8.2 (Bảng 15: đối chiếu với Jepsen/Knossos/Porcupine, Elle, ANN Benchmarks).
- **Công việc cụ thể:**
  - [ ] Xây dựng bộ ca lỗi lai minh họa (**vector quantization $\delta > 2\varepsilon$ + hybrid metadata filter + `GuaranteeTs`/async `wait`/`WCF`**) chứng minh:
    - Công cụ truyền thống kiểu Jepsen/Porcupine sẽ báo sai (`FPR`) trước sai số lượng tử hóa hoặc xê dịch Top-K ANN.
    - Công cụ kiểu Elle không mô hình hóa được bộ lọc lai trên không gian metric, `GuaranteeTs` hay tách Raft/point.
    - ANN Benchmarks bỏ sót hoàn toàn lỗi nhất quán giao dịch (`P2`, `P3`, `P5`).
  - [ ] Xuất bảng đối chứng thực nghiệm bổ trợ cho Mục 8.2 trong báo cáo.

---

## Task 4.3 — Bộ Điều phối Chiến dịch Kép & Đóng gói 13 Artifacts (`runner/`)
- **Tham chiếu PDF:** Mục 6.1 (Bảng 11), Mục 9.3 (13 Artifacts).
- **Công việc cụ thể:**
  - [ ] Cài đặt `runner/executor.py`:
    - Chạy tuần tự theo `test-manifest.json` đã khóa ở Đợt 3: giữ nguyên 100% tập vector, truy vấn, bộ lọc $F$, `Workload_Seed` giữa **Profile A (Exact)** và **Profile B (ANN)**.
    - Tự động thu thập `operation_history.jsonl` (16 trường) + Grey-box Telemetry cho mỗi run.
    - Khi phát hiện bất kỳ `VIOLATION-V` hoặc `VIOLATION-R` nào $\Rightarrow$ tự động kích hoạt `delta_debug.py` để rút gọn vết tối giản và chạy lặp lại theo `Replay Budget` để tính `Replay Rate`.
  - [ ] Cài đặt `runner/packager.py` đóng gói **đủ 13 thành phần bắt buộc** vào `runs/<Experiment_ID>/`:
    1. `test-manifest.json`
    2. `semantic-profile.json`
    3. `evidence-snapshots/`
    4. `environment.json`
    5. Container image digests (trong `environment.json`)
    6. Config hash
    7. Schema / data hash
    8. `operation_history.jsonl` (16 trường)
    9. `violations.json` (phán quyết 8 trường)
    10. `minimized_traces/`
    11. `oracle_checker_build` (git commit hash + version build)
    12. `mutation_report.json`
    13. `seed_scheduler_fault_schedule.json`
  - [ ] Cài đặt `runner/cli.py` (`vdb-verify validate`, `vdb-verify pilot`, `vdb-verify run`, `vdb-verify report`).

---

## Task 4.4 — Phân tích 7 Chỉ số, Nguyên nhân Gốc rễ & Viết Kết luận Chuẩn
- **Tham chiếu PDF:** Mục 1.2 (`RQ1–RQ5`), Mục 9.2 (7 chỉ số & Quy tắc Cross-SUT), Mục 9.3 (Bảng 18 & Mẫu phát biểu kết luận chuẩn).
- **Công việc cụ thể:**
  - [ ] Viết script tổng hợp (`runner/report.py`) tính tách biệt đủ **7 chỉ số phân tích**:
    1. `Violation Rate` phân tầng theo `(SUT, P1–P8, Config, Run)`, tách rạch ròi `VIOLATION-V`, `VIOLATION-R`, `VIOLATION-APP`.
    2. `Decisive Rate = (PASS + VIOLATION) / Applicable` (tuyệt đối không gộp `UNKNOWN`/`INDETERMINATE` vào `PASS`).
    3. `FPR` kèm khoảng tin cậy 95% hiệu chỉnh cụm `DEFF` qua $K$ run độc lập.
    4. `Mutation Sensitivity` (`Killed / Applicable`) theo 8 nhóm đột biến.
    5. `Recall@K` (công thức (6)) và độ ổn định `Jaccard` $J(Q_1, Q_2)$ (công thức (3)) cho Profile B.
    6. `Recovery Time` (cho `S9–S10`, `R1–R3`).
    7. `Replay Rate` cho các vết tối giản.
  - [ ] **Tuân thủ Quy tắc Cross-SUT:** Chỉ so sánh trực tiếp các hệ trong cùng lớp ngữ nghĩa tương thích; trình bày khác biệt triết lý (ACID MVCC đồng bộ vs. `GuaranteeTs` vs. `WCF`/async) dưới dạng case study bổ trợ.
  - [ ] Phân tích nguyên nhân gốc rễ (Root-Cause Attribution) dựa trên **Grey-box Server Telemetry** đã thu thập kèm theo mỗi vết tối giản.
  - [ ] Hoàn thiện bảng trả lời cho đủ **`RQ1–RQ5`** và viết phần kết luận theo đúng **Mẫu Phát biểu Kết luận Chuẩn hóa** (trang 17 PDF), rà soát đủ 5 nhóm đe dọa tính hợp lệ (Bảng 18).

---

## Tiêu chí Nghiệm thu Đợt 4 (Acceptance Gates 6 & 7 — Hoàn tất Đề tài)
- [ ] Chạy hoàn tất toàn bộ ma trận `S1–S11`, `R0–R3` trên cả 3 SUT (Profile A & Profile B) theo đúng số run $K_{\text{runs}}$ đã khóa ở Bảng C.2.
- [ ] Mọi `VIOLATION-V` (nếu có) đều có đủ: mã `E01–E22`, kết quả Pha 1 (`GET`/`Exact`), vết tối giản `minimized_traces/`, `Replay Rate` và Grey-box Telemetry đi kèm.
- [ ] Mỗi chiến dịch trong `runs/` chứa đầy đủ **13/13 Artifacts** và kiểm tra tái lập (re-run từ `Workload_Seed`) thành công.
- [ ] Đủ bảng biểu, biểu đồ và số liệu trả lời trọn vẹn `RQ1–RQ5` cho báo cáo cuối kỳ / hội đồng.
