# RESEARCH STATE

_Cập nhật lần cuối: 2026-11-28: cài điều kiện tiên quyết S11-LOAD §10 (D-016, QA-008); pilot S11-LOAD cho kết quả thao tác thất bại (D-017, D-018). Trước đó (2026-11-27): adapter Qdrant và S11 phần Qdrant (D-013); đăng ký trước S11-LOAD (D-014); truy vết mục tiêu và đối soát theo Master Prompt V2 Task A (`reports/P2-15`). Trạng thái G2 không đổi._

## Giai đoạn hiện tại

**Phase 2: phần kỹ thuật không bị chặn đã HOÀN THÀNH. G2 = NO-GO cho việc vào Phase 3** (`DECISION_LOG` D-012).
- Lý do chặn duy nhất: Model A/B chưa có, vì **G0-5 (phân công người phát triển độc lập)** còn mở. Vì vậy Task F (vi sai) và tiêu chí J3 chưa thực hiện được.
- Git (cục bộ, không có remote): `92b4d7b` (nền) → `e2234ed` (hoàn tất Phase 2) → `eccfa4c` (D-014, việc của phiên khác, commit nguyên trạng) → commit P2-15.
- Truy vết 4 mục tiêu TM / ND1–ND7: `reports/P2-15` (+ CSV 26 dòng). 6 VERIFIED_COMPLETE, 5 IMPLEMENTED_BUT_UNVALIDATED, 8 PARTIALLY_IMPLEMENTED, 5 NOT_IMPLEMENTED, 2 BLOCKED, 0 INCONSISTENT_WITH_SPECIFICATION.
- Sàng lọc tài liệu (2026-11-27): `literature/Literature_*` — bản SciSpace có 59 mục / 44 tác phẩm, **0 tài liệu về VDBMS**; chọn 23 bài để đọc toàn văn (Tier 1: 12), 0 DIRECT_COMPETITOR theo tóm tắt (sơ bộ). Bằng chứng một phần cho G0-3: Jepsen ParticleDB không đánh giá tìm kiếm vector; SCCP 2026 không có bài VDBMS. G0-3 **vẫn mở** (chưa quét DBLP/ISSTA/FSE có hệ thống, chưa đọc toàn văn).
- **Task B Giai đoạn 1–2 (2026-11-27, D-015):** đã đọc toàn văn 12 bài Tier 1 (`literature/dossiers/`, `literature/analysis/B01–B10`; 216 mục bằng chứng). Đóng góp: C1 và C3 còn sống sau khi thu hẹp; C2 thiếu bằng chứng; C4 không mới. Rủi ro HIGH: SEARCH kiểm theo khóa (A15), `settle` (A11). Quyết định giai đoạn tài liệu: **CONDITIONAL GO**. Đề xuất CH-01…CH-15 **chưa duyệt**. Đã đọc thêm 4 bài Tier 2 bắt buộc (L16, L17, L18, L21; tổng 16 bài, 291 mục bằng chứng): không lật lại C1/C3; H1 được đặt lại tên là vi phạm snapshot một điểm theo thời gian thực (không phải fractured read); thêm đề xuất CH-16…CH-18 (chưa duyệt). Bước tiếp: duyệt CH-01/03/05/08/16; Task C; quét G0-3 (vẫn mở).
- **Chờ chủ nhiệm duyệt:** ánh xạ RQ1–RQ5 của Master Prompt V2 sang RQ1–RQ4 đã đăng ký (`reports/P2-15` §5); khoảng trống giao thức R7 (độ nhạy theo workload) và R8 (recall@k).

## Đã hoàn thành trong Phase 2

| Task | Kết quả | Hiện vật |
|---|---|---|
| 2.1 | Hạ tầng ghim digest (PG 18.7 + pgvector 0.8.7; Qdrant 1.19.2/1.20.2), 6/6 kiểm tra | `REPRODUCIBILITY.md`, D-008 |
| Smoke | A1–A6 PASS | `reports/P2-01` |
| 2.2–2.5 | Harness PG, workload theo seed, logger | `reports/P2-02`, D-009 |
| Kịch bản | S1, S2, S3, S4, S5, S6, S8, S11 (PG RC/RR/SER), S12 | `reports/P2-03`, `P2-07` |
| 2.9 | P8 với Porcupine v1.3.1 | `reports/P2-04` (+ erratum), D-010 |
| A | Đối soát gate; kế toán 600/600 lịch sử với ground truth độc lập; brute-force = Porcupine 600/600 | `reports/P2-05`, `P2-06` |
| B | Commit nền `92b4d7b` | — |
| D | Giao diện model, giao thức độc lập, giao việc | `specs/09`, `specs/10`, `tasks/`, `reports/P2-08` |
| E | Bộ sinh v2 + 13 toán tử đột biến; 6 ca hồi quy bằng chứng đến sau; quản lý seed | `tools/sim/`, `tests/regression/`, `experiments/SEED_MANIFEST.json` |
| G, H | Checker và bộ phân loại (backend nguyên mẫu), phán quyết hai cấp, giới hạn thời gian | `src/harness/checker/`, `reports/P2-09`, D-011 |
| I | Quy lỗi exact/ANN: 7 ca, đều khớp kỳ vọng; B1 báo nhầm 600 trên S12 | `reports/P2-13` |
| K, L | Đánh giá đóng góp (mức cao nhất S2); bản thiết kế Phase 3 (chưa đóng băng) | `reports/P2-11`, `P2-12` |
| Qdrant | Adapter QD-1NODE-WAIT/NOWAIT; S11 phần Qdrant 6/6 run hợp lệ, 0 VIOLATION, **0 permitted anomaly ở NOWAIT** | `reports/P2-14`, D-013 |

## Chưa làm / bị chặn

| Việc | Trạng thái | Chặn bởi |
|---|---|---|
| Model A, Model B (Task 2.6) | **NOT STARTED, cố ý** | G0-5 |
| Task F (vi sai A↔B) | **BLOCKED** | Model A/B |
| S11-LOAD: S11 có tải trên Qdrant (để có đọc cũ được phép) | **STOPPED: thao tác thất bại** ở pilot 2026-11-28 (D-018). Trung vị L tối đa khoảng 50 ms trong lúc chạy, khoảng 63 ms lúc khởi động | Mọi thiết kế tạo độ trễ khác là một đăng ký mới (D-018); chủ nhiệm quyết định |
| S13 (lỗi thật #11075/#11101), S12 trên Qdrant | NOT IMPLEMENTED | Adapter đã có; còn phải xác nhận cách kích hoạt lỗi và chọn `hnsw_ef` qua pilot |
| Baseline B2, B3, B4 | NOT IMPLEMENTED (mới có B1) | Không bị chặn |
| Mở rộng quy mô backend cho tranh chấp nặng | OPEN: zipf 59,9 % UNKNOWN sau 120 s | Thiết kế Model A |
| S7, S9, S10, S13, S14 | Xem `reports/P2-07` | — |

## Điều kiện gate còn mở (`reports/P2-05` A1)

| # | Việc | Loại | Chặn |
|---|---|---|---|
| G0-1 | Chủ nhiệm và GVHD duyệt phạm vi B | Con người | Phase 3 xác nhận |
| G0-2 | Thuyết minh trang 1–3 | Con người | — |
| G0-3 | Quét lại DBLP/ISSTA/FSE 2026; đọc báo cáo Jepsen ParticleDB | Bằng chứng | Mọi phát biểu về độ mới |
| G0-4 | Người kiểm tra lại bằng chứng và preprint 2026 | Con người | Bản thảo |
| **G0-5** | **Phân công M1–M5; người viết A ≠ B ≠ người phản biện** | **Con người, CHẶN** | **Model A/B, Task F, G2** |
| P1-a | Số trang Higham | Bằng chứng | Trích dẫn trong bản thảo |
| ~~P1-b~~ | ~~Claim CODE ở v0.8.7~~ | Đã đóng | — |

## Kết quả kiểm thử (2026-11-26, chạy lại khi kết thúc)

- `uv run pytest -q`: **115 passed, 0 skipped** (2026-11-28, gồm 11 test Qdrant và 6 test cô lập S11-LOAD).
- `specs/executable/test_minimal_histories.py`: 29 OK. `consistency_check.py`: đạt.
- Conformance của backend nguyên mẫu: 14/14 (cùng tác giả, chỉ là phép kiểm nhất quán).
- Hồi quy late evidence: 7 test đạt.
- Lịch sử PG thật: 0 VIOLATION; P8 PASS mọi run.

## Vấn đề đang chặn

1. G0-5 (con người).
2. Chi phí backend nguyên mẫu trên khóa nóng (kỹ thuật; đưa vào thiết kế Model A).

## Việc làm tiếp theo

1. **Con người:** chủ nhiệm đóng G0-5 (ghép tên M1–M5, chỉ định người viết A, B và người phản biện theo `specs/10`).
2. **Không bị chặn, có thể làm ngay:**
   - cài baseline B2–B4 (cần cho E3);
   - ~~viết adapter Qdrant và chạy S11 phần Qdrant~~ (xong 2026-11-27); S11-LOAD: §10 đã cài (D-016), pilot cho kết quả thao tác thất bại (D-018); tiếp theo: S12 và S13 trên Qdrant;
   - mở rộng bộ sinh v2 theo `reports/P2-12` E1 (SEARCH dưới tranh chấp, nhóm `gid`, NG async);
   - Master Prompt V2: Task B (tổng quan, 6 bài ứng viên), Task C (kiểm thuộc tính), Task D (kịch bản) theo `reports/P2-15` §6.
3. Sau G0-5: thực hiện `tasks/`, chạy F1–F4, rồi đánh giá lại G2.
