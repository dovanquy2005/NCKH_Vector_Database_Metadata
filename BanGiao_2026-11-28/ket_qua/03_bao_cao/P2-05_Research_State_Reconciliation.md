# P2-05 — Đối soát trạng thái nghiên cứu (Task A)

- **Ngày:** 2026-11-26.
- **Commit nền:** `92b4d7b` (Task B).
- **Nguồn đối soát:** `RESEARCH_STATE.md`, `DECISION_LOG.md`, `CHANGELOG.md`, `REPRODUCIBILITY.md`, `reports/07`, `reports/P2-01`–`P2-04`, `documents/Tien_do_v2.md`, `specs/01`–`08`.
- **Không có** `MASTER_RESEARCH_PROMPT.md` trong thư mục. Nội dung prompt chỉ có trong hội thoại; nó không được coi là nguồn chân lý cho các quyết định khoa học.

## A1. Các điều kiện của gate trước đó

| # | Điều kiện | Trạng thái | Bằng chứng / lý do | Có chặn việc hiện tại? |
|---|---|---|---|---|
| G0-1 | Chủ nhiệm và GVHD duyệt phạm vi B (đã thu hẹp theo D-006) | **OPEN — HUMAN DECISION REQUIRED** | Chưa có văn bản chấp thuận nào trong thư mục | Không chặn phát triển kỹ thuật; **chặn** Phase 3 xác nhận |
| G0-2 | Thuyết minh trang 1–3 | **OPEN — HUMAN DECISION REQUIRED** | PDF chỉ có trang 4–9 (`reports/00`) | Không |
| G0-3 | Quét lại DBLP/ISSTA/FSE 2026 và đọc báo cáo Jepsen về ParticleDB | **OPEN — EVIDENCE REQUIRED** | Chưa làm; DBLP chặn truy cập tự động (`reports/03`) | Không chặn kỹ thuật; **chặn** mọi phát biểu về độ mới trong bản thảo |
| G0-4 | Người thật kiểm tra lại ngẫu nhiên bằng chứng và các preprint 2026 | **OPEN — HUMAN DECISION REQUIRED** | Chưa có. Lưu ý: 6 giả định kỹ thuật đã được kiểm bằng thực nghiệm (dòng S1–S6), nhưng việc đó **không** thay cho việc người kiểm tra lại tài liệu | Không chặn kỹ thuật; chặn bản thảo |
| G0-5 | Phân công người viết reference model A/B độc lập | **OPEN — HUMAN DECISION REQUIRED, BLOCKING** | Chưa có phân công | **Chặn** Task 2.6 (Model A/B), Task F, G2 = GO, và Phase 3 |
| P1-a | Kiểm số trang Higham (specs/07 §3) | **OPEN — EVIDENCE REQUIRED** | Không truy cập được sách | Không: cận γ_d là kết quả chuẩn và ngưỡng đã được kiểm bằng thực nghiệm (sai số khoảng 1e-7, ngưỡng 1e-4). Chỉ chặn việc trích dẫn trong bản thảo |
| P1-b | Kiểm lại claim CODE (PG-05b, PG-07, PG-08) ở pgvector **v0.8.7** | **RESOLVED** | Ngày 2026-11-26 đã tải `src/hnsw.c`, `ivfflat.c`, `hnswinsert.c`, `vector.c` tại tag v0.8.7: `ampredlocks = false` (hnsw.c:289/348, ivfflat.c:206/265); `aminsert = hnswinsert`, ghi qua GenericXLog (hnsw.c:300/364, hnswinsert.c:194); `vector_out` dùng `float_to_shortest_decimal_bufn` (vector.c:284/318), `pq_sendfloat4`/`pq_getmsgfloat4` (vector.c:398/419). CHANGELOG 0.8.7 chỉ sửa IVFFlat build và `avg`. PG-07 còn được xác nhận thực nghiệm trên đúng image 0.8.7 (smoke A1) | — |
| S1–S6 | Sáu giả định smoke test (`reports/P2-01`) | **RESOLVED** (cho đúng phiên bản và cấu hình đã ghim) | A1–A6 đều PASS, chạy hai lần; dữ liệu ở `results/raw/smoke/` | — |

**Nguyên tắc:** không điều kiện nào do con người quyết định được đóng chỉ vì tiến độ kỹ thuật đã đi xa.

## A2. Kế toán đủ 600 lịch sử mô phỏng (`reports/P2-06_Simulation_Accounting.csv`)

**Tái lập.**
- `tools/p8/account_simulation.py` tái sinh corpus bằng chính các hàm của `tools/p8/simulate.py` (không sửa) với seed 20261126.
- Bản tái sinh **khớp từng byte** với `results/raw/p8/sim_histories.jsonl` (`regenerated_identical = true`).
- Mỗi lịch sử có định danh `20261126#i`. Chỉ có một seed RNG cho cả corpus, nên từng lịch sử không thể tái sinh độc lập với các lịch sử trước nó.

**Ground truth không dùng checker đang được đánh giá:**
- **Lịch sử hợp lệ (300):** witness xây dựng, gồm điểm tuyến tính hoá và việc INDET có tác động hay không.
- **Lịch sử đột biến (300):** `tools/groundtruth/brute_lin.py`, một checker vét cạn do **một agent khác** viết chỉ từ định nghĩa bằng lời. Agent đó không đọc nguyên mẫu, mã Porcupine hay bộ mô phỏng. Checker có 17 test tính tay và đã được đối chiếu với phép liệt kê ngây thơ trên 606 khóa có ≤ 8 thao tác. Không có UNKNOWN nào.

| Nhóm | Số lịch sử | Ground truth | Porcupine | Nguyên mẫu (𝒮_adm theo từng phép đọc + Must suy ra từ phép đọc trước) |
|---|---|---|---|---|
| Hợp lệ theo cách xây dựng | 300 | LEGAL (witness) | Ok 300 | PASS 300 |
| Đột biến không hợp lệ | **275** | ILLEGAL (brute-force) | Illegal 275 | VIOLATION 269, **PASS 6** |
| Đột biến vẫn hợp lệ (đột biến tương đương) | **25** | LEGAL (brute-force) | Ok 25 | PASS 25 |
| Sinh lỗi / test đầu vào không hợp lệ / timeout / UNKNOWN | **0** | — | — | — |
| **Tổng** | **600** | | | |

**Toán tử đột biến** (suy ra bằng cách so trước và sau; `simulate.py` không ghi lại):

| Toán tử | Không hợp lệ | Vẫn hợp lệ | Nguyên mẫu bỏ sót |
|---|---|---|---|
| `written_version` (thay kết quả GET bằng một phiên bản (w,w) đã ghi) | 185 | 12 | 3 |
| `torn_pair` | 48 | 0 | 0 |
| `other_observed_state` | 28 | 6 | 2 |
| `set_absent` | 14 | 7 | 1 |

**Kết luận A2:**
1. 25 lịch sử "còn lại" ở `reports/P2-04` là **đột biến vẫn giữ tính hợp lệ**: thay kết quả GET bằng một trạng thái vẫn chấp nhận được. Cả ba checker đều chấp nhận, nên đây là kết quả đúng chứ không phải thiếu sót.
2. Brute-force độc lập **đồng ý tuyệt đối với Porcupine** trên 600/600 lịch sử, và 8/8 lịch sử thật đều tuyến tính hoá được.
3. Nguyên mẫu: **0 dương tính giả** trên 325 lịch sử hợp lệ. Nó bỏ sót 6 trên 275 (2,2%) **so với mục tiêu linearizability toàn cục**. Phân tích 6 trường hợp này ở Task E3 (`reports/P2-08` §5, `tests/regression/`).
4. **Giới hạn:** 300 lịch sử hợp lệ đều đến từ cùng một bộ sinh, với 2 khóa, 3 client và 6 thao tác mỗi client. Không được ngoại suy sang lịch sử lớn hơn hoặc lịch sử có SEARCH.
