# P2-08 — Thiết kế reference model và bố cục các oracle (Task D)

- **Ngày:** 2026-11-26.
- **Trạng thái:**
  - Giao diện và tài liệu giao việc: **COMPLETED**.
  - Model A/B: **NOT IMPLEMENTED**, có chủ đích, vì G0-5 (phân công người viết) vẫn mở.

## 1. Các nguồn phán đoán hiện có, và vai trò của từng nguồn

| Nguồn | Phạm vi ngữ nghĩa | Ai viết | Quan hệ độc lập | Vai trò |
|---|---|---|---|---|
| Nguyên mẫu `specs/executable/semantics.py` | 𝒮_adm theo từng phép đọc + Must suy ra từ phép đọc trước; SEARCH (PossElig, DefElig, MustIn) | Tác giả đặc tả (phiên AI chính) | **Không** độc lập với đặc tả, vì cùng một tác giả | Định nghĩa chạy được; **backend tạm thời** của property checker (`src/harness/checker/`), được gắn nhãn `PROTOTYPE` trong mọi phán quyết. **Không** được đổi tên thành Model A hay Model B |
| Porcupine v1.3.1 | Linearizability theo khóa, thao tác một khóa, hợp đồng `sync_linearizable` | Bên ngoài (đã công bố, MIT) | Độc lập về cài đặt; cách mã hoá INDET và `rowcount` là của đề tài | Oracle toàn cục cho P8 |
| Brute-force `tools/groundtruth/brute_lin.py` | Như Porcupine | Agent riêng, chỉ được giao định nghĩa bằng lời, không đọc mã nào khác | Độc lập về cài đặt với nguyên mẫu và Porcupine; dùng chung định nghĩa | Ground truth cho lịch sử nhỏ; đối chiếu Porcupine (600/600 khớp) |
| Bộ mô phỏng v1/v2 (`tools/p8/simulate.py`, `tools/sim/`) | Sinh lịch sử **hợp lệ theo cách xây dựng**, có witness | v1: tác giả đặc tả; v2: agent riêng | Không dùng logic phán quyết nào | Nguồn ground truth độc lập với mọi checker |
| **Model A** (chưa có) | Toàn bộ `specs/09` | Người được phân công (đề xuất M3) | Theo `specs/10` | Reference model 1 |
| **Model B** (chưa có) | Toàn bộ `specs/09`, có giới hạn hoàn chỉnh | Người được phân công (đề xuất M5) | Theo `specs/10` | Reference model 2 |

## 2. Vì sao giao diện tách "ngữ nghĩa" khỏi "phán quyết"

- **Model trả về tập trạng thái chấp nhận được** (`specs/09` §3), không trả về nhãn vi phạm. Nhờ vậy có thể so Model A, Model B, nguyên mẫu, brute-force và Porcupine trên **cùng một đại lượng**: quan sát có thuộc 𝒮_adm hay không. Khác biệt về cách gán nhãn không làm nhiễu phép so sánh.
- **Property checker và bộ phân loại dùng chung cho mọi backend.** Một lỗi trong bộ phân loại vì vậy là *lỗi chung* cho mọi backend. Lỗi loại này được kiểm riêng bằng fixture của bộ phân loại (Task H) và bằng các trường hợp ở Task I.

## 3. Khác biệt về kiểu lỗi (vì sao chọn hai họ thuật toán này)

| Điểm có thể sai | Model A (mô phỏng vận hành tiến theo thời gian) | Model B (liệt kê tập con × hoán vị) | Nguyên mẫu (DFS theo từng phép đọc, có nhớ đệm) |
|---|---|---|---|
| Nhớ đệm hoặc cắt nhánh không sound | Có thể (gộp cấu hình) | **Không có nhớ đệm** | Có thể (khóa nhớ đệm) |
| Cách tính Must_read | Giữ cấu hình đã sinh ra quan sát trước | Liệt kê lại từ đầu | Cấm từng thao tác ghi (`forced_writes`) |
| Xử lý `settle` và →o | Theo thời điểm, khi duyệt sự kiện | Kiểm trên hoán vị đã sinh | Loại trừ khi thêm thao tác |
| Giới hạn | Thời gian chạy | |May \ Must| ≤ 8 → ngoài giới hạn là UNKNOWN | Ngân sách số bước |

## 4. Rủi ro lỗi chung còn lại (công bố trung thực)

1. **Cùng đặc tả:** một chỗ mơ hồ trong `specs/01` có thể làm cả hai model hiểu sai giống nhau. Biện pháp: `specs/QA_LOG.md`; fixture tính tay; đối chiếu với brute-force và Porcupine trên phần chúng áp dụng được.
2. **Cùng nền AI:** nếu cả hai người dùng trợ lý AI cùng một model nền (`specs/10` §4).
3. **Cùng fixture:** kỳ vọng của fixture do tác giả đặc tả, cũng là người viết nguyên mẫu, suy ra. Biện pháp: người phản biện tự tính lại ít nhất 3 fixture.

## 5. Phản ví dụ "bằng chứng đến sau" (Task E3)

Chi tiết nằm ở `tests/regression/late_evidence/README.md`; tóm tắt ở `reports/P2-10` khi Task F chạy được. Theo yêu cầu của `specs/09` §5, tiêu chí 3, model **không** bắt buộc phải phát hiện loại này. Đây là phần việc của P8.

## 6. Việc tiếp theo, chặn bởi G0-5

1. Chủ nhiệm phân công người viết Model A và Model B (khác nhau), cùng người phản biện.
2. Ghi vào `DECISION_LOG` commit đóng băng đặc tả và fixture.
3. Hai người làm theo `tasks/Reference_Model_A_Implementation.md` và `tasks/Reference_Model_B_Implementation.md`.
4. Sau điểm kiểm tra độc lập, người phản biện chạy Task F.
