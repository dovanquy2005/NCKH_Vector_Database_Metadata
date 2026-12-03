# CHANGELOG

Tài liệu gốc (`Thuyết minh.pdf`, `Tiến độ_v1.pdf`) **không bị sửa**; mã SHA-256 ghi trong `reports/00_Project_Inventory.md`.

## 2026-11-26 — Phase 0 (đánh giá lại độc lập)

**Thêm mới**
- `reports/00` → `reports/06`: kiểm kê; kiểm tra lại audit (16 phát hiện cũ + N1–N6); kiểm chứng hợp đồng DBMS; tổng quan tài liệu và ma trận độ mới; câu hỏi nghiên cứu; quyết định phạm vi; kế hoạch thực thi và G0.
- `reports/evidence/phase0_numeric_checks.py` (+ `.out.txt`): tính lại Bảng 16; kiểm tra các ngưỡng ε.
- `literature/evidence_registry.csv`: E01–E22 và N01–N07.
- `literature/official_docs/verification_*.md`: ghi chú kiểm chứng từng hệ.
- `literature/literature_review_notes_2026-11-26.md`: ghi chú tổng quan tài liệu đầy đủ.
- `RESEARCH_STATE.md`, `DECISION_LOG.md`, `CHANGELOG.md`.

**Chưa thay đổi:** chưa có mã nguồn, cấu hình hay thực nghiệm nào (đúng phạm vi Phase 0).

## 2026-11-26 — Phase 1 (sửa phương pháp)

**Thêm mới**
- `specs/01`–`specs/08` (bản 1.0, sau đó 1.1 sau phản biện):
  - mô hình 𝒮_adm;
  - hợp đồng YAML (24 claim, 4 profile);
  - thuộc tính W, P0–P7 (P8 hoãn);
  - kịch bản S1–S14 và ma trận CSV;
  - oracle 7 cổng, 10 nhãn phán quyết, baseline B1–B4;
  - dung sai;
  - giao thức thống kê.
- `specs/executable/`:
  - `semantics.py` (nguyên mẫu đặc tả 1.1);
  - `test_minimal_histories.py` (29 test, tất cả đạt);
  - `tolerance_check.py`, `stats_protocol_check.py`, `consistency_check.py` (+ `.out.txt`).
- `reports/07_Methodology_Change_Log.md` (§A–G: v1 → 1.0; §H: phản biện; §I: G1).
- `reports/evidence/phase1_review/`: bản phản biện độc lập và probe.
- `documents/Tien_do_v2.md`.

**Sửa**
- `reports/04` (đơn vị phân tích của RQ2 và ground truth).

**Không thay đổi:** tài liệu gốc (PDF).

## 2026-11-26 — Phase 2, Task 2.1 (hạ tầng)

**Thêm mới**
- `infra/docker-compose.yml`: image ghim theo digest; giới hạn tài nguyên; cổng localhost; profile `control` cho Qdrant 1.20.2.
- `infra/postgres-init/01_extension.sql`; `infra/.env.example`. `infra/.env` có mật khẩu ngẫu nhiên, nằm trong `.gitignore`.
- `pyproject.toml` và `uv.lock` (Python 3.12.11, thư viện ghim chính xác).
- `tools/capture_environment.py`: ghi môi trường và kiểm 6 kỳ vọng đã ghim. Ảnh chụp lưu ở `artifacts/environment/2026-11-26_task2.1.json`.
- `REPRODUCIBILITY.md`, `.gitignore`. Thư mục đã `git init`, **chưa có commit nào**.

**Kết quả:** PostgreSQL 18.7, pgvector 0.8.7 và Qdrant 1.19.2 / 1.20.2 chạy được và đã xác minh. 29/29 test của đặc tả đạt trên Python 3.12.

## 2026-11-26 — Phase 2, smoke test cho các giả định

**Thêm mới**
- `experiments/smoke/` (6 test A1–A6).
- `results/raw/smoke/*.json`.
- `reports/P2-01_Assumption_Smoke_Tests.md`.

**Kết quả:** 6/6 PASS, đã chạy hai lần. Không còn đối tượng thử nghiệm nào sót lại.

**Sửa đặc tả theo kết quả**
- `specs/02`: QD-12, QD-13 chuyển sang "EMPIRICALLY OBSERVED"; ghi bằng chứng cho [A-ACK] và PG-07.
- `specs/01` §3: `wait_timeout` có `opid` → ACK.
- `specs/07` §3: ε = 0 cho PG đã được xác nhận.

## 2026-11-26 — Phase 2, Task 2.2–2.5 (harness)

**Thêm mới**
- `src/harness/`: `filters`, `workload`, `tracing`, `adapters/pg`, `runner`, `manifest`, `run` (CLI).
- `tests/unit/` (12 test) và `tests/integration/` (7 test). Toàn bộ 19 test đạt, chạy hai lần.
- `results/raw/shakedown/`: 6 lượt chạy thử, seed thuộc dải phát triển 101–106.
- `reports/P2-02_Implementation_Report.md`.

**Sửa**
- `pyproject.toml` (cấu hình pytest).
- `specs/04` §3 (`initial_fraction`, điều hướng khóa); `specs/06` §1 (`GET_DUAL`, các khóa của `inputs`); `specs/08` §5 (thời gian chạy đo được).
- `DECISION_LOG` D-009.

**Chưa làm:** Task 2.6–2.9 (reference model, checker, bộ phân loại, thí nghiệm với Porcupine). Reference model đang chờ G0-5.

## 2026-11-26 — Phase 2, các kịch bản tất định

**Thêm mới**
- `src/harness/scenarios.py`: S1, S2, S4, S6, S8, S12; bộ dựng kịch bản theo pha, barrier và thao tác điều khiển.
- `tests/integration/test_scenarios.py`: 6 test kiểm tra kết quả mong đợi.
- `results/raw/scenarios/` (seed 401).
- `reports/P2-03_Deterministic_Scenarios.md`.

**Sửa**
- `adapters/pg.py`: thêm `SEARCH_ID`, truy vấn không bộ lọc, `query_wid`, timeout và `settle_delay` riêng từng thao tác, `retry_of`, thao tác `control()`.
- **Sửa lỗi:** sau mỗi INDET do watchdog gây ra, bắt buộc mở lại kết nối có backend đã bị terminate. Trước đó thao tác kế tiếp bị ghi nhầm là INDET.
- `runner.py`: hỗ trợ BARRIER và CTRL; `barrier.abort()` khi có lỗi; `control_actions` và `phases` trong manifest.
- `workload.py`: tách hàm `initial_load`; thêm `set_meta`. Hash của lịch sinh không đổi.
- `run.py`: tuỳ chọn `--scenario S1|S2|S4|S6|S8|S12`.
- `specs/04` §4 và `specs/06` §1 (các khóa `inputs`).

**Kiểm thử:** 25/25 đạt, chạy hai lần.

## 2026-11-26 — Phase 2, Task 2.9 (Porcupine / P8)

**Thêm mới**
- `tools/p8/`: `export_history.py`, `simulate.py` (trình mô phỏng độc lập), `run_porcupine.py`, `porcupine_check/` (Go, Porcupine v1.3.1, có `go.sum`).
- `results/raw/p8/`.
- `reports/P2-04_Linearizability_Checker_Assessment.md`.

**Quyết định:** D-010 — đưa P8 trở lại phạm vi.

**Sửa**
- `specs/02` (dòng applicability của P8); `specs/03` (P8); `specs/05` (cột P8); `consistency_check` (P8 không còn được miễn).
- `.gitignore` (thêm `tools/p8/bin/`).

**Tải về sau khi người dùng đồng ý:** image `golang:1.25-bookworm` (digest được ghi lại); module Porcupine v1.3.1 qua proxy.golang.org.

## 2026-11-26 — Phase 2, hoàn tất (Task A–L, G2)

**Git:** commit nền `92b4d7b` (Task B, chỉ cục bộ, không có remote). Mọi thay đổi dưới đây **chưa commit**.

**Thêm mới**
- Báo cáo:
  - `reports/P2-05` (đối soát gate, kế toán 600 lịch sử), `P2-06` (CSV 600 dòng);
  - `P2-07` (độ phủ kịch bản), `P2-08` (thiết kế reference model);
  - `P2-09` (+ CSV độ phủ thuộc tính), `P2-10` (vi sai: BLOCKED), `P2-13` (quy lỗi exact/ANN);
  - `P2-11` (đóng góp), `P2-12` (blueprint Phase 3).
- Đặc tả: `specs/09` (giao diện reference model), `specs/10` (giao thức độc lập), `specs/QA_LOG.md` (QA-001…006).
- `tasks/`: giao việc Model A, Model B, người phản biện. **Chưa có model nào được viết** (G0-5).
- Kịch bản S3, S5, S11 (PG RC/RR/SER) và manifest `experiments/scenarios/SCENARIO_MANIFEST.json`.
- Checker `src/harness/checker/` (bundle, backend nguyên mẫu, classify, p8, run, prototype_cli), `CHECKER_VERSION` 0.1.0.
- Công cụ:
  - `tools/groundtruth/brute_lin.py` (oracle vét cạn độc lập);
  - `tools/sim/` (bộ sinh v2 + 13 toán tử đột biến);
  - `tools/late_evidence.py`, `tools/check_sim_v2.py`, `tools/attribution_cases.py`;
  - `tools/p8/account_simulation.py`, `tools/seed_manifest.py`, `tools/scenario_manifest.py`.
- Test: `tests/conformance/` (13 fixture), `tests/regression/` (late evidence 6 ca), `tests/integration/test_checker.py`. Tổng cộng 94 test pytest đạt.
- `experiments/SEED_MANIFEST.json`: dải seed đã đóng băng; seed cũ 20261126 bị loại khỏi phân tích xác nhận.

**Sửa**
- `specs/01` §6.2: định nghĩa cửa sổ yên tĩnh (QA-001). `specs/04` §2.2: dạng JSON của bộ lọc (QA-002).
- `specs/02`: QD-12/QD-13 đã quan sát được; claim CODE được kiểm lại ở v0.8.7 (P1-b đóng).
- `specs/08` §7: tách không gian seed cho bộ mô phỏng.
- `reports/P2-04`: thêm erratum về bằng chứng đến sau (loại A/B).
- Ba lỗi checker (`reports/P2-09` §4).

**Quyết định:** D-011 (checker hai cấp), D-012 (G2 = NO-GO).

## 2026-11-27 — Adapter Qdrant (việc không bị chặn trong lúc chờ G2)

**Thêm mới**
- `src/harness/adapters/qdrant.py`: profile QD-1NODE-WAIT/NOWAIT; ánh xạ trạng thái OK/ACK/FAIL/INDET theo `specs/02`; `opid` lấy từ `operation_id`; giải mã vector trong ε_dec.
- `run_qdrant` trong `src/harness/runner.py`. Vòng lặp thực thi và manifest được tách thành `_execute`, dùng chung cho PG và Qdrant; `run_pg` giữ nguyên chữ ký.
- `harness.run`: thêm `--system qdrant`, `--contract`, `--qdrant-url`. `--client-timeout` mặc định 2 s cho PG và 10 s cho Qdrant. Workload RANDOM trên Qdrant dùng `write_mix` 50/20/20/10/0. `--scenario S11` với `--system qdrant` chạy S2/S4/S6 × hai profile.
- `tests/integration/test_qdrant_adapter.py` (8 test).
- S11 phần Qdrant, seed 402: `results/raw/scenarios/S11/S11_qdrant_seed402.json` và 6 run; kết quả checker ở `results/raw/check_cache/`.
- `reports/P2-14_Qdrant_Adapter.md`. Quyết định D-013.

**Sửa**
- `tools/scenario_manifest.py`: thêm hệ và contract cho mỗi run; S11 có thêm profile Qdrant. Đã sinh lại `experiments/scenarios/SCENARIO_MANIFEST.json` và `results/RAW_DATA_MANIFEST.csv`.
- `reports/P2-07` (S11), `RESEARCH_STATE.md`, `REPRODUCIBILITY.md`.

**Kết quả:** 102 test pytest đạt. S11 Qdrant: 6/6 run hợp lệ, 0 VIOLATION. P8 PASS ở WAIT, N/A ở NOWAIT. **0 permitted anomaly ở NOWAIT** (xem `reports/P2-14` §4).

## 2026-11-27 — Đặc tả S11-LOAD (đăng ký trước)

**Thêm mới**
- `specs/04` mục **S11-LOAD**, gồm:
  - §1–4: mục đích, các ô thực nghiệm, luồng tải điều tiết bằng điểm canh, pha xả;
  - §5: điều kiện cô lập I1–I3;
  - §6: pilot và manipulation check theo độ trễ điểm canh L;
  - §7: kết quả mong đợi L1–L6;
  - §8–9: cách báo cáo và đe doạ hiệu lực;
  - §10: điều kiện tiên quyết.
- `specs/05`: dòng `S11-LOAD` (`variant-descriptive`; hai profile Qdrant).
- `specs/QA_LOG.md`: QA-007, kèm định nghĩa `permitted_anomaly` cho SEARCH.
- Quyết định D-014.

**Không thay đổi:** mã nguồn. S11-LOAD **chưa được cài đặt**. `consistency_check.py` đạt; 102 test đạt.

## 2026-11-27 — Master Prompt V2, Task A (truy vết và đối soát)

- Commit `eccfa4c`: phần việc D-014 / QA-007 / S11-LOAD của phiên "Phân tích project", giữ nguyên trạng (pytest 102 đạt, consistency check đạt trước khi commit).
- **Thêm:** `reports/P2-15_Traceability_and_Reconciliation.md` và `reports/P2-15_Traceability_Matrix.csv`. Chỉ kiểm tra, không đổi mã hay đặc tả.
- **Kiểm lại:**
  - 102 test pytest đạt;
  - cache checker tái lập 3/3;
  - 30 lịch sử: 0 bản ghi có timestamp sai;
  - đo mức chồng lấn giữa client cho từng run.
- **Sửa:** các dòng lỗi thời về git trong `RESEARCH_STATE.md` (R1).

## 2026-11-27 — Sàng lọc tài liệu (bản tổng quan SciSpace và tìm bổ sung)

- **Thêm vào `literature/`:**
  - `Literature_SciSpace_Audit.md`;
  - `Literature_Paper_Selection.csv` (23 bài);
  - `Literature_Download_List.md`;
  - `Literature_Excluded_Papers.csv` (70 dòng, gồm 15 mục trùng);
  - `Literature_Reading_Plan.md`.
- **Kiểm metadata:** Crossref API, arXiv API, trang chính thức; kiểm HTTP cho mọi liên kết PDF. Chưa tải bài nào; bản PDF SciSpace giữ nguyên (SHA-256 ghi trong audit).
- `.gitignore`: thêm `literature/papers/` cho các bản PDF sẽ tải sau (bản quyền).
- Không đổi mã, đặc tả, checker hay giao thức.
- (2026-11-27, theo yêu cầu) Đã tải 12 bài Tier 1 vào `literature/papers/`. Thư mục này nằm ngoài git; mã SHA-256 ghi ở `literature/Literature_Download_Manifest.csv`. Đã cập nhật cột trạng thái trong `Literature_Paper_Selection.csv`.

## 2026-11-27 — Task B, Giai đoạn 1–2 (đọc toàn văn và phản biện độ mới)

- **Thêm:**
  - `literature/dossiers/L01, L02, L03, L04, L05, L06, L07, L09, L10, L11, L12, L13_FullText_Dossier.md`;
  - `literature/analysis/ledger_parts/*.csv` và `B02_Evidence_Ledger.csv` (216 mục);
  - `B01_FullText_Reading_Progress.csv`, `B03_Property_Level_Prior_Art_Matrix.csv`, `B04_Method_Level_Comparison.md`, `B05_Closest_Competing_Methods.md`, `B06_Scientific_Assumption_Register.csv`, `B07_Adversarial_Novelty_Elimination.md`, `B08_Research_Gap_Reconstruction.md`, `B09_Experimental_Protocol_Implications.md`, `B10_Task_C_Handoff.md`.
- **Sửa:** `Literature_Paper_Selection.csv` và `Literature_Download_List.md` (L03 đã có bản chính thức ở Internetware '26, DOI 10.1145/3834680.3834694).
- **Quyết định:** D-015 (CONDITIONAL GO cho giai đoạn tài liệu; đề xuất CH-01…CH-15 chưa duyệt).
- **Không đổi:** mã, đặc tả, giao thức, seed, nhãn, gate. Không commit PDF.

## 2026-11-27 — Task B: đọc 4 bài Tier 2 bắt buộc

- Tải (theo yêu cầu) L16, L17, L18, L21 vào `literature/papers/` (ngoài git); SHA-256 ghi ở `Literature_Download_Manifest.csv`.
- **Thêm:** dossier L16, L17, L18, L21; ledger_parts tương ứng. `B02_Evidence_Ledger.csv` nay có 291 mục.
- **Cập nhật:** B01, B03 (P2-APP, P3, P4, P8), B05 (tên gọi của H1), B06 (A15, A16), B07, B08 §3, B09 (CH-03, CH-07; thêm CH-16, CH-17, CH-18), B10 §9.
- **Sửa thuật ngữ:** bỏ "fractured snapshot"; dùng "snapshot một điểm theo thời gian thực" (L17-E16).
- Không đổi mã, đặc tả hay giao thức.

## 2026-11-28 — S11-LOAD: cài điều kiện tiên quyết §10

**Thêm mới**
- `src/harness/adapters/qdrant_load.py`: luồng tải (`LoadStream`), chu kỳ M lô `wait=false` rồi một điểm canh `wait=true`, `load.jsonl`, tóm tắt cho manifest.
- `src/harness/scenarios.py`: `S11L-S2`, `S11L-S4`, `S11L-S6` (thành viên + pha xả), `check_load_isolation` (I1–I2), `lookup()`.
- `tests/unit/test_load_isolation.py` (6 test); thêm 4 test checker (`tests/integration/test_checker.py`) và 3 test Qdrant (`tests/integration/test_qdrant_adapter.py`).

**Sửa**
- Checker:
  - `permitted_anomaly` cho SEARCH và trường `permitted_property`;
  - tham chiếu được tính cả khi lịch sử có ACK dưới profile đồng bộ;
  - nhãn rò rỉ I3;
  - `summary.json` có thêm `permitted_by_property` và `drain` (L5). `permitted_anomalies` nay đếm số quan sát khác nhau.
- `adapters/qdrant.py`: CTRL `DRAIN`.
- `runner.run_qdrant`: tham số `load`, khối `load`, `under_loaded`, `load_degraded` trong manifest.
- `run.py`: `--scenario S11L-*` và `--scenario S11-LOAD` với `--load-b`, `--load-m`.
- `checker/bundle.py`, `tools/p8/export_history.py`: tìm lịch qua `scenarios.lookup`.
- `specs/04`: chỉ sửa dòng trạng thái của S11-LOAD. QA-008, D-016.

**Kết quả:** `uv run pytest -q` → 115 passed; `consistency_check.py` đạt. Chưa chạy pilot; mọi run thử nằm ngoài `results/raw` và được công khai ở D-016.

## 2026-11-28 — Pilot S11-LOAD

- **Thêm:**
  - `tools/s11load_pilot.py`;
  - `results/raw/scenarios/S11LOAD_pilot/`: 27 run, `PILOT_INDEX.json`;
  - D-017 (giao thức, ghi trước khi chạy) và D-018 (kết quả).
- **Kết quả:** **thao tác thất bại**. Không điểm lưới (B, M) nào có trung vị L trong [200 ms, 2 s] ở cả 3 seed. Giá trị đo được tối đa khoảng 50 ms; 5/9 điểm không đo được L trong lúc S2 chạy. S11-LOAD dừng theo §6; không chạy run mô tả; chưa chạy checker trên run pilot.
- `specs/04`: chỉ sửa dòng trạng thái S11-LOAD. Không đổi mã harness hay checker.

