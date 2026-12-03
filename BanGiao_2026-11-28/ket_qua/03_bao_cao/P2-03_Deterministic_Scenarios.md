# P2-03 — Các kịch bản tất định S1, S2, S4, S6, S8, S12 (PostgreSQL)

- **Ngày:** 2026-11-26.
- **Đặc tả:** 1.1 (`specs/04` §4).
- **Mã:** `src/harness/scenarios.py`; phần runner và adapter đã được mở rộng để hỗ trợ.
- **Test:** `tests/integration/test_scenarios.py`.
- **Dữ liệu:** `results/raw/scenarios/`, seed 401 (dải phát triển).

**Lưu ý phạm vi:** các "kiểm tra kết quả mong đợi" dưới đây chỉ là **kiểm tra hợp lý** trong những tình huống yên tĩnh hoặc tuần tự, nơi trạng thái danh nghĩa bằng trạng thái thật. Chúng không thay thế checker 𝒮_adm (Task 2.6–2.8), và không phải bằng chứng thực nghiệm cho RQ nào.

## 1. Cơ chế

- **Pha và barrier.** Mỗi kịch bản là một chuỗi pha. Trong một pha, các client chạy song song; BARRIER kết thúc pha cho mọi client. Số pha được ghi trong manifest.
- **Thao tác điều khiển** (`CTRL`): `HOLD_LOCK`, `RELEASE_LOCK` (`SELECT … FOR UPDATE` trong một giao dịch riêng) và `SLEEP`. Chúng chỉ tác động lên thời điểm, không thay đổi dữ liệu. Chúng được ghi vào `manifest.control_actions`, không ghi vào lịch sử.
- **Trạng thái danh nghĩa:** bộ dựng kịch bản theo dõi trạng thái của từng khóa. Thao tác ghi có kết quả không biết trước (S8) được đánh dấu `nominal=False`.
- **Thao tác mới trong adapter:**
  - `SEARCH_ID` (P1b, đường (ii): tìm kiếm exact với `id = k`);
  - `SEARCH` không bộ lọc (S12);
  - truy vấn bằng vector của một `wid` (`query_wid`, S4);
  - `client_timeout` và `settle_delay` riêng cho từng thao tác (S8);
  - `retry_of` được ánh xạ sang `op_id` của thao tác gốc.

## 2. Lỗi tìm thấy và đã sửa nhờ S8

**Lỗi:** ở biến thể APPLIED, câu lệnh bị bỏ ngang vẫn hoàn tất bình thường. Watchdog sau đó gọi `pg_terminate_backend` lên backend lúc này đang rảnh. psycopg chưa có I/O nào kể từ đó nên chưa biết kết nối đã chết. Kết quả là thao tác **kế tiếp** của client chạy trên kết nối chết, nhận lỗi 57P01, và **bị ghi nhầm là INDET**, dù câu lệnh đó chưa hề được gửi tới server. Lần chạy đầu cho 16 INDET thay vì 12.

**Sửa:** sau mỗi INDET do watchdog gây ra, adapter **bắt buộc** mở lại đúng kết nối có backend vừa bị terminate (`_repair(force=…)`). Sau khi sửa: đúng 12 INDET, tất cả đều do thiết kế.

**Bài học cho đặc tả:** một harness có lỗi như vậy sẽ sinh INDET giả. Với ngữ nghĩa 𝒮_adm, INDET giả không gây VIOLATION sai (INDET chỉ nới tập chấp nhận được), nhưng làm giảm tỷ lệ quyết định được (decisive rate). Đây là ví dụ cụ thể cho thấy cần thẩm định chính harness (RQ1, Phase 3).

## 3. Kết quả ở kích thước mặc định (seed 401)

| Kịch bản | Thao tác ghi vết | Số pha | Thời gian chạy | Trạng thái | Kiểm tra hợp lý (cũng là test tự động) |
|---|---|---|---|---|---|
| **S1** tồn tại ở trạng thái yên tĩnh (200 khóa, xoá 20, mẫu 60) | 400 | 2 | 0,09 s | toàn OK | GET tìm thấy ⟺ khóa chưa bị xoá; `SEARCH_ID` trả `[k]` hoặc `[]` tương ứng; `GET_DUAL`: GET và search trong cùng câu lệnh luôn khớp (P1a) |
| **S2** một người ghi 50 phiên bản, 2 người đọc | 423 | 2 | 0,10 s | toàn OK | mọi quan sát là một phiên bản có thật trong chuỗi ghi; chỉ số phiên bản không giảm với mỗi người đọc (P7b); người ghi đọc thấy thao tác ghi của chính mình (P7a); lần đọc cuối thấy phiên bản cuối |
| **S4** xoá / ra khỏi bộ lọc, 20 vòng | 280 | 40 | 0,09 s | toàn OK | sau DELETE: GET không thấy; sau khi ra khỏi bộ lọc: GET thấy metadata **mới** (N1); khóa không xuất hiện trong kết quả exact lẫn ANN với F cũ; mọi phần tử trả về đều thoả F |
| **S6** Case A và Case B, 10 vòng × 20 lần đọc | 450 | 20 | 0,32 s | toàn OK | Case A: chỉ thấy trạng thái cũ hoặc mới (không đọc rách); Case B: chỉ thấy (V₀,M₀), (V₁,M₀) hoặc (V₁,M₁), **không bao giờ** (V₀,M₁). **18/200 lần đọc Case B thấy trạng thái trung gian (V₁,M₀)** — lộ diện APP-INVARIANT có thật |
| **S8** INDET có chủ đích, 4 vòng × 3 biến thể | 112 | 64 | 9,5 s | 12 INDET (đều do thiết kế), còn lại OK | mọi INDET có `settle ≥ resp`; APPLIED: lần đọc sau thấy giá trị INDET (tác động sau khi client đã bỏ cuộc); NEVER: không bao giờ thấy; RETRY: lần thử lại OK với cùng `wid`, `retry_of` đúng; sau UPSERT kế tiếp không có giá trị nào "sống lại" |
| **S12** đối chứng âm ANN (10.000 khóa, 200 truy vấn) | 10.800 | 1 | 3,7 s | toàn OK | exact khớp ground truth phía client (có xét hòa); ANN chỉ trả id có thật, không trùng; recall@10 trung bình: exact **1,00**; ANN `ef` = 1 **0,03** (100% trả thiếu); `ef` = 10 **0,25**; `ef` = 40 **0,55** |

Không có thao tác exact nào dùng HNSW (`plan_ann_index_used` = 0 ở mọi run).

**Về recall của S12:** recall thấp ở `ef` = 40 là có thể hiểu được. Dữ liệu là vector Gauss ngẫu nhiên 128 chiều, không có cấu trúc cụm, đây là trường hợp khó cho HNSW. Điều này **có lợi** cho đối chứng âm: có rất nhiều phần tử ANN bỏ sót, trong khi không có vi phạm thật nào. Báo cáo này **không** đưa ra nhận định gì về hiệu năng ANN của pgvector.

## 4. Kiểm thử

`uv run pytest` → **25 passed** (12 unit + 13 tích hợp), chạy hai lần liên tiếp đều đạt. Lượt chạy thứ hai sau khi sửa lỗi S8 cũng đạt.

## 5. Những gì vẫn chưa có

- **S3, S5:** hiện được bao phủ một phần bởi workload ngẫu nhiên `RANDOM` (bộ lọc ngẫu nhiên, zipf). Chưa có phiên bản tất định riêng.
- **S11:** có thể chạy S2/S4/S6 với `--isolation repeatable read` hoặc `serializable`. Ma trận profile đầy đủ cần Qdrant.
- **S13** (cần adapter Qdrant, Phase 4) và **S14** (khám phá).
- **Checker:** các kiểm tra ở mục 3 là kiểm tra hợp lý viết tay. Phán quyết theo 𝒮_adm, nhãn V/R và baseline B1–B4 cần Task 2.6–2.8.
