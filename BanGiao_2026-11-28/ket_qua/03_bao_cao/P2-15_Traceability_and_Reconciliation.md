# P2-15 — Truy vết mục tiêu nghiên cứu và đối soát trạng thái kho mã (Master Prompt V2, Task A)

- **Ngày:** 2026-11-27.
- **Phạm vi:** kiểm tra **chỉ đọc**. Không sửa mã hay đặc tả.
- **Commit lúc kiểm:** `eccfa4c`. Commit này gồm phần việc chưa commit của phiên "Phân tích project" (D-014). Phần đó được commit **nguyên trạng**, sau khi pytest và consistency check đều đạt.
- **Ma trận máy đọc được:** `reports/P2-15_Traceability_Matrix.csv`, 26 dòng T01–T26.
- **Nguồn chính:**
  - Thuyết minh (bản scan trang 4–9, mục 8.2–15; đọc trực tiếp ngày 2026-11-27);
  - `reports/00`–`07`, `P2-01`–`P2-14`;
  - `specs/01`–`10`;
  - git log, mã nguồn, các test, `results/`.

## 1. Mục tiêu và nội dung theo Thuyết minh

| Mã | Mục tiêu cụ thể (TM 10.2) | Nội dung (TM 13.1) | Mốc (TM 13.2) |
|---|---|---|---|
| O1 | Khảo sát, xác lập cơ sở nghiên cứu về kiểm định nguyên tử/nhất quán và đặc trưng Vector–Metadata | ND1 | 10/2026 |
| O2 | Đề xuất phương pháp kiểm định dựa trên thao tác đồng thời và lịch sử thực thi | ND2, ND5 | 10/2026, 12/2026 |
| O3 | Xây dựng framework: sinh workload đồng thời, thu lịch sử, kiểm tra thuộc tính | ND3, ND4 | 11/2026, 11–12/2026 |
| O4 | Thực nghiệm trên một số VDBMS nguồn mở; phân tích ảnh hưởng của workload và mức đồng thời đến **tính nhất quán, hiệu năng và chất lượng truy vấn** | ND6, ND7 | 12/2026–01/2027 |
| Sản phẩm | 01 bài báo trên tạp chí 0,75 hoặc 1,0 điểm (HĐGSNN) | — | 02–04/2027 (gửi đăng) |

**Ghi chú:**
- Master Prompt V2 liệt kê 5 mục tiêu. Thuyết minh chỉ có **4**: mục tiêu 4 và 5 của prompt là hai nửa của gạch đầu dòng thứ tư. Không có xung đột nội dung.
- Thuyết minh nêu "phát hiện các trạng thái không nhất quán" và yêu cầu "các sai khác do tính xấp xỉ … được phân tích riêng, không mặc nhiên xem là vi phạm". Điều này khớp với đóng góp C3 (`reports/P2-11`).

## 2. Tóm tắt trạng thái theo ND (chi tiết ở CSV)

| ND | VERIFIED_COMPLETE | IMPLEMENTED_BUT_UNVALIDATED | PARTIALLY_IMPLEMENTED | NOT_IMPLEMENTED | BLOCKED |
|---|---|---|---|---|---|
| ND1 Tổng quan | T01 (8 tài liệu TM), T03 (hợp đồng DBMS) | — | T02 (tài liệu mới, 6 bài ứng viên) | — | — |
| ND2 Mô hình + thuộc tính | — | T04, T05, T06 | — | — | — |
| ND3 Workload | T07 | — | T08 (kịch bản) | T09 (S7/S9/S10, cố ý), T10 (S13, S11-LOAD) | — |
| ND4 Lịch sử | T11, T12 | T13 | — | — | — |
| ND5 Phương pháp kiểm định | T16 (P8, trong phạm vi đã khai báo) | T14 (checker) | T17 (quy mô), T18 (baseline) | — | T15 (Model A/B), T19 (thẩm định độc lập) |
| ND6 Thực nghiệm | — | — | T20 (PG), T21 (Qdrant) | — | — |
| ND7 Phân tích | — | — | T24 (hiệu năng), T25 (chất lượng truy xuất) | T22, T23, T26 | — |

**Không thành phần nào ở trạng thái INCONSISTENT_WITH_SPECIFICATION.** Có ba khoảng trống *giao thức* so với Thuyết minh (§4, R6–R8).

## 3. Checker "chưa xong" và cache phán quyết: giải thích

- **Đã có:** property checker và bộ phân loại (`src/harness/checker/`, `CHECKER_VERSION` 0.1.0, backend nguyên mẫu). Các cache ở `results/raw/check_cache/` do chính checker này sinh ra:
  - 3 run ngày 26/11: zipf, S12, S3;
  - 6 run Qdrant ngày 27/11.
- **Chưa có:** hai reference model **độc lập** A/B (G0-5), cùng phép thẩm định vi sai (Task F).
- **Cách diễn đạt đúng:** "checker đã cài đặt nhưng chưa được thẩm định độc lập". Không được nói "checker chưa có", cũng không được nói "checker đã được kiểm chứng".
- **Kiểm tái lập ngày 2026-11-27:** chạy lại checker trên 3 run (S3 PG, S4 Qdrant WAIT, S6 Qdrant NOWAIT). Số phán quyết, permitted anomaly, phán quyết cấp lịch sử và `checker_version` đều **trùng khớp 3/3** với cache.

## 4. Đối soát: sai khác giữa kho mã và các báo cáo trước

| # | Phát hiện | Mức | Xử lý |
|---|---|---|---|
| R1 | `RESEARCH_STATE.md` vẫn ghi "phần việc sau `92b4d7b` chưa commit" và "commit trạng thái hiện tại (cần đồng ý)", trong khi đã có `e2234ed` và `eccfa4c` | Lỗi thời | Sửa trong lần cập nhật này |
| R2 | Phiên "Phân tích project" để lại D-014, QA-007, `specs/04` S11-LOAD, `specs/05` chưa commit | Quy trình | Commit nguyên trạng (`eccfa4c`) sau khi kiểm |
| R3 | Master Prompt V2 yêu cầu S1–S8 và S11–S13. Trong đó S7 bị **DEFERRED có chủ đích** (D-006: nguyên tử nhiều khóa nằm ngoài mô hình) và S13 **chưa cài**. S14 là tuỳ chọn | Phạm vi | Giữ D-006. Muốn đảo phải có quyết định của chủ nhiệm |
| R4 | `reports/P2-07` dòng S13 ghi "cần Qdrant", nhưng adapter đã có từ 27/11 | Lỗi thời nhẹ | Trạng thái vẫn NOT IMPLEMENTED. Lý do chặn đổi thành: chưa xác nhận cách kích hoạt lỗi |
| R5 | Prompt nói đã có "reference models". Kho mã **không có** `src/refmodel_a` hay `src/refmodel_b`. Đây là cố ý (G0-5) | Trạng thái | Ghi đúng là BLOCKED |
| R6 | Prompt V2 đề xuất RQ1–RQ5 mới. Câu hỏi đã đăng ký là RQ1–RQ4 (`reports/04`, `specs/08`). Ánh xạ ở §5 | Quản trị | **Cần chủ nhiệm duyệt.** Không tự đổi số RQ (đúng yêu cầu của prompt) |
| R7 | Thuyết minh mục tiêu 4 / ND7 đòi phân tích ảnh hưởng của workload và mức đồng thời đến tính nhất quán và hiệu năng. Giao thức đã đăng ký **không có** thí nghiệm nào thay đổi có hệ thống số client, tỷ lệ đọc/ghi hay mức tranh chấp. RQ4 chỉ đo chi phí; R8 cấm so hiệu năng *giữa* các DBMS | Khoảng trống giao thức | Task H: bổ sung một thiết kế khám phá nhỏ, đăng ký trước, **so trong cùng một DBMS** |
| R8 | Chất lượng truy vấn (TM mục 12) mới chỉ có số đếm ANN-MISS / ANN-SHORTFALL; chưa tính recall@k | Khoảng trống chỉ số | Tính recall@k chỉ trên truy vấn có mọi 𝒮_adm là singleton (QA-001) |
| R9 | Mức đồng thời thực tế (đo lại 27/11 trên 30 run): S4 và S8 có 0 % thao tác chồng lấn với client khác, S6 khoảng 20 %, S1/S2/S3/S5 0,90–1,00 | Thông tin | Đúng thiết kế: S4/S8 kiểm thứ tự thời gian thực, không phải tải đồng thời. Báo cáo kịch bản (Task D) phải nói rõ |
| R10 | Shakedown 101–104 (trước D-009) có 84–92 % INSERT không có tác động. Đây là dữ liệu lịch sử, đã bị thay thế | Thông tin | Không dùng cho phân tích. Đã ghi ở `reports/P2-02` |
| R11 | Trên Qdrant: 0 INDET, 0 FAIL, 0 `wait_timeout` trong 6 run. Đường INDET chỉ được kiểm bằng test "server không với tới được" | Hạn chế bằng chứng | Ghi vào hạn chế. Không tạo INDET nhân tạo khi chưa có kịch bản đăng ký |
| R12 | Không có bản ghi nào trong 30 lịch sử có `resp_ns < inv_ns`. Mỗi hình dạng truy vấn exact có một bản ghi `plan` đã kiểm | Xác nhận | — |
| R13 | Số test: **102 passed, 0 skipped** (chạy lại 27/11), khớp với báo cáo | Xác nhận | — |
| R14 | Thuyết minh chứa họ tên thành viên (dữ liệu cá nhân) | Quyền riêng tư | Không chép tên vào báo cáo. G0-5 vẫn chỉ dùng mã M1–M5 |

## 5. Ánh xạ RQ của Prompt V2 sang RQ đã đăng ký (đề xuất, **chưa duyệt**)

| RQ trong Prompt V2 | RQ đã đăng ký | Khoảng trống |
|---|---|---|
| RQ1 Đặc tả thuộc tính | Không có RQ riêng. Là nền của RQ1 cũ (`specs/01`, `specs/03`) | Câu hỏi mang tính kiến tạo. Trả lời bằng đặc tả cộng với bằng chứng các thuộc tính tách biệt nhau (Task C), không cần kiểm định thống kê |
| RQ2 Hiệu quả kiểm định | RQ1 (H1a, H1b, H1c) | Không |
| RQ3 Áp dụng trên nhiều hệ | RQ3 (mô tả) | Thêm ma trận áp dụng PG/Qdrant |
| RQ4 Độ nhạy theo workload | **Không có** | R7 |
| RQ5 Hiệu năng, chất lượng truy xuất, tách lỗi ANN | RQ2 (giá trị so với baseline) và RQ4 (chi phí) | R7, R8 |

**Khuyến nghị:**
- Giữ nguyên số và giả thuyết của RQ1–RQ4 đã đăng ký (đã đóng băng một phần ở `specs/08`).
- Thêm **RQ5 khám phá** cho độ nhạy theo workload (gồm cả hiệu năng trong cùng một DBMS).
- Dùng bảng trên làm bảng đối chiếu trong bản thảo.
- Việc này cần chủ nhiệm/GVHD duyệt và sẽ ghi thành quyết định riêng. Lần cập nhật này **không** thực hiện việc đó.

## 6. Hàng đợi việc theo thứ tự phụ thuộc

| Thứ tự | Việc | Bị chặn? |
|---|---|---|
| 1 | Task B: tổng quan cập nhật, 6 bài ứng viên, ma trận prior-art | Không (G0-3 vẫn cần con người kiểm) |
| 2 | Task C: kiểm từng thuộc tính theo 10 mục | Không |
| 3 | Task D: báo cáo kịch bản, gồm R9 và các điều kiện "test đạt mà không kiểm gì" | Không |
| 4 | Baseline B2–B4; recall@k (R8) | Không |
| 5 | Task H: thiết kế RQ/độ nhạy (R6, R7) | Cần duyệt mapping |
| 6 | Task E/F: Model A/B, thẩm định độc lập | **BLOCKED** (G0-5) |
| 7 | Task I/J: pilot rồi thực nghiệm đầy đủ | Sau 6 |
| 8 | Task K: bản thảo | Sau 7 (theo TM: 02–04/2027) |

## 7. Tiến độ so với Thuyết minh

| Mốc TM | Hạn | Thực tế ngày 2026-11-27 |
|---|---|---|
| 1–2 Khảo sát, mô hình dữ liệu, thuộc tính | 10/2026 | Xong ở mức đặc tả (Phase 0–1). Còn mở G0-3 và G0-4 |
| 3 Bộ sinh workload | 11/2026 | **Đạt** (T07, T08) |
| 4 Thu lịch sử | 11–12/2026 | **Đạt** cho PG và Qdrant (T11–T13) |
| 5 Phương pháp kiểm định | 12/2026 | Checker có; còn thiếu thẩm định độc lập. Rủi ro trễ nếu G0-5 không đóng trước giữa 12/2026 |
| 6–7 Thực nghiệm, phân tích | 12/2026–01/2027 | Chưa bắt đầu, đúng theo gate |
| 8 Bài báo | 02–04/2027 | Chưa bắt đầu |
