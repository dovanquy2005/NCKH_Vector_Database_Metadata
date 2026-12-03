# HƯỚNG DẪN GIAO VIỆC — BẠN 2 (`refmodel_b` — MODEL B)

> **Lưu ý quan trọng (Gate G0-5):**
> - **KHÔNG** trao đổi hay xem code của Bạn 1 (`refmodel_a`) cho đến khi cả 2 nộp xong cho Bạn 3.
> - Chỉ cần cài **Python 3.11+**. **KHÔNG** cần cài Docker, PostgreSQL hay Qdrant (`refmodel_b` chỉ đọc 3 file JSON và xuất 1 file JSONL).
> - Nếu dùng AI hỗ trợ giải thích đặc tả/code, trao đổi trước với nhóm trưởng để **Bạn 1 và Bạn 2 dùng 2 model AI khác nhau** nhằm giữ tính độc lập.

---

## 1. Cấu trúc thư mục này
- `specs/` — **7 file đặc tả** chính thức để bạn dựa vào đó lập trình.
- `sample_bundle_input_only/` — **1 ví dụ đầu vào thật** (`contract.json`, `values.json`, `history.jsonl`, không có đáp án) để test đọc/parse file.
- `refmodel_b/` — **khung package Python sẵn có** (`__init__.py`, `__main__.py` đã khai báo sẵn các tham số CLI). Bạn viết toàn bộ code của mình vào bên trong thư mục này.

---

## 2. Thứ tự đọc tài liệu trong `specs/`
1. **`09_Reference_Model_Interface.md`** *(đọc đầu tiên)* — quy định chính xác đầu vào, đầu ra JSONL và câu lệnh chạy CLI.
2. **`01_System_Model.md`** — công thức toán học của `S_adm`, `Must/May`, `⇒f`, `→o`, `settle_ns`, `rowcount`, `PossElig/DefElig/MustIn`.
3. **`03_Property_Specification.md`** — định nghĩa thuộc tính `P0–P7`, `P2-APP`.
4. **`07_Numerical_Tolerance.md`** — cách tính khoảng cách cosine trong `float64` và ngưỡng hòa `τ = 2e-4`.
5. **`02_Database_Contracts.yaml`**, **`06_Oracle_Specification.md` (§1)**, **`QA_LOG.md`** — tra cứu thêm khi cần.

---

## 3. Hướng thuật toán cho Bạn 2 (`refmodel_b` — bản vét cạn đơn giản)
- Cài đặt **thẳng theo định nghĩa toán học** trong `specs/01_System_Model.md` (duyệt tập con `Must ⊆ E ⊆ May` × sinh thứ tự topo, **không** cần cache hay tối ưu phức tạp — ưu tiên code cực kỳ rõ ràng, dễ đọc, bám sát định nghĩa).
- Nếu `|May \ Must| > 8` hoặc vượt `--budget` (mặc định `10^6` bước/phép đọc), trả ngay `status = "UNKNOWN"`, **không** đoán.
- Phải tất định (cùng input ra đúng 1 output giống hệt nhau, sắp xếp dòng theo `op_id`).

---

## 4. Lệnh chạy bắt buộc khi nộp bài
Chạy từ thư mục gốc này (cùng cấp với `refmodel_b/`), không lỗi import, không gọi mạng:
```bash
python -m refmodel_b --bundle <thu_muc_bundle> --out out_b.jsonl [--budget 1000000] [--op-ids 1,2,3]
```

**Test nhanh khả năng đọc file trên dữ liệu mẫu:**
```bash
python -m refmodel_b --bundle sample_bundle_input_only --out out_b.jsonl
```

Sau khi nhận thêm **14 test case mẫu có đáp án** từ Bạn 3 & Bạn 5, chạy đạt **14/14** rồi nén nộp thư mục **`refmodel_b/`** cho Bạn 3.
