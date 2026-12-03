# P2-01 — Smoke test cho các giả định của đặc tả 1.1

- **Ngày:** 2026-11-26.
- **Môi trường:** `artifacts/environment/2026-11-26_task2.1.json` — PostgreSQL 18.7 + pgvector 0.8.7, Qdrant 1.19.2, đơn nút, Docker Desktop arm64.
- **Mã:** `experiments/smoke/` (`common.py`, `smoke_pg_bitexact.py`, `smoke_pg_exact_plan.py`, `smoke_pg_settle.py`, `_blocked_writer.py`, `smoke_qdrant.py`).
- **Dữ liệu thô:** `results/raw/smoke/A1…A6_*.json`.
- **Chạy lại:** từ `experiments/smoke/`, gọi `uv run python <script>`. Toàn bộ 6 test đã được chạy **hai lần**, cả hai lần đều đạt. Mỗi test tự tạo và tự xoá bảng/collection của mình; sau khi chạy không còn đối tượng nào sót lại.

**Lưu ý phạm vi:** đây là smoke test **xác minh giả định**, không phải thực nghiệm. Kết quả cho biết các giả định đúng trên đúng phiên bản và cấu hình đã ghim. Kết quả **không** suy rộng được sang phiên bản khác hay sang cấu hình nhiều nút.

## Tóm tắt

| Mã | Giả định (nguồn) | Kết quả | Hệ quả cho đặc tả |
|---|---|---|---|
| A1 | PG-07: pgvector trả vector float4 bit-exact (`specs/07` §3, tiêu chí G2) | **PASS** — 10.000/10.000 khớp bit qua cả `vector_send` (nhị phân) lẫn `emb::text`. Gồm 1.000 vector "khó": độ lớn từ 1e-44 (subnormal) đến 3e38; không vector nào bị từ chối | ε_dec = 0 cho PG được xác nhận thực nghiệm. PG-07 nâng từ CODE lên **CODE + quan sát thực nghiệm** |
| A2 | Cơ chế `settle` trên PG (`specs/01` §3, review H2) và giả định `client_connection_check_interval = 0` (`specs/04` S8) | **PASS** — 10/10 lần lặp. (a) Sau khi client bị `SIGKILL`, backend vẫn ở trạng thái `active` và chờ `Lock`. (b) Nhả khóa trước khi terminate → UPDATE bị bỏ ngang **vẫn commit** (đúng là INDET-đã-có-tác-động). (c) Terminate trước khi nhả khóa → **không bao giờ** có tác động, kể cả 1 s sau. Độ trễ settle 0,9–16,5 ms | Cơ chế `settle` dùng được cho S8. Mô hình INDET + `settle` được xác nhận |
| A3 | QD-12: ngữ nghĩa của `update_mode = insert_only` | **PASS** — `insert_only` lên point đã tồn tại trả HTTP 200, `status = completed`, nhưng point **không bị ghi đè** (no-op âm thầm). `insert_only` lên point chưa tồn tại thì chèn. `update_only` lên point chưa tồn tại → `completed`, không chèn | Mô hình 1.1 (INSERT không có tiền điều kiện; no-op nếu đã tồn tại) **đúng**. Nếu dùng tiền điều kiện kiểu PG như bản 1.0 thì sẽ ra lỗi Critical C1 — bản phản biện đoán đúng |
| A4 | QD-13: `wait_timeout` có kèm `operation_id` | **PASS** — phản hồi HTTP 200, `{"operation_id": 9, "status": "wait_timeout"}`. Sau barrier, thao tác **đã được áp dụng** | `wait_timeout` được ghi là **ACK có `opid`**, không phải INDET |
| A5 | [A-ACK]: thao tác ACK chỉ có tác động hoặc là no-op, theo thứ tự WAL | **PASS** — (1) dữ liệu đầu vào sai bị từ chối **đồng bộ**: sai số chiều → 400, collection không tồn tại → 404, không bao giờ nhận ACK. (2) `update_vectors` và `overwrite_payload` lên point không tồn tại, với `wait=false`, được ACK rồi thành no-op, không chặn thao tác sau. (3) 2.000 thao tác `wait=false` ngẫu nhiên (upsert / update_vectors / overwrite_payload / delete trên 50 khóa): đều ACK, `operation_id` tăng nghiêm ngặt, trạng thái cuối khớp **0 sai lệch** với mô hình tuần tự theo `opid` | Giả định [A-ACK] và claim QD-ORD được củng cố bằng thực nghiệm. Mô hình "UPDATE lên ⊥ = no-op" khớp hành vi thật |
| A6 | Cổng 0(c): kết nối exact không bao giờ dùng HNSW (review H5) | **PASS** — đối chứng dương: kết nối mặc định dùng HNSW. Kết nối exact (`SET enable_indexscan = off` ở mức phiên) không dùng HNSW ở cả 5 mẫu câu: top-K, lọc `=`, lọc `IN`, P1a trong một câu lệnh, và prepared statement bị ép dùng generic plan. Kết quả exact khớp ground truth phía client 50/50 truy vấn (5 truy vấn có hòa) | Thiết kế kết nối exact riêng được xác nhận |

## Các phát hiện phụ (ghi lại để dùng sau)

1. **Nhận định H5 của người phản biện là đúng.** Ngoài giao dịch, `SET LOCAL enable_indexscan = off` chỉ sinh cảnh báo "SET LOCAL can only be used in transaction blocks". `enable_indexscan` vẫn là `on`, và truy vấn vẫn dùng HNSW. Nếu đặc tả 1.0 được cài đặt nguyên văn, mode exact trên PG sẽ âm thầm chạy ANN và sinh ra hàng loạt VIOLATION-V giả cho P4.
2. **Trên kết nối exact, PG vẫn dùng chỉ mục B-tree** (`category`, khóa chính) qua bitmap scan. Đây là đường chính xác, không ảnh hưởng tính đúng.
3. **Không gây được `wait_timeout` của Qdrant trong cấu hình cơ sở.** 40 batch × 5.000 point được áp dụng gần như tức thì; yêu cầu thăm dò `wait=true&timeout=1` luôn hoàn tất trong khoảng 20 ms. Chỉ gây được khi bật `prevent_unoptimized` (thử nghiệm, QD-06), và chỉ dùng cách này để quan sát định dạng phản hồi.
   - Hệ quả: trong các profile lõi, `wait_timeout` sẽ hiếm. INDET trên Qdrant chủ yếu đến từ timeout phía client hoặc mất kết nối, và các trường hợp đó **không có** `opid`.
   - Giữ quyết định ở `specs/04`: Qdrant dùng `client_timeout` lớn, và S8 trên Qdrant chỉ là khám phá.
4. **Khi `wait=true`, Qdrant không phân biệt được no-op với thao tác có tác động.** Cả hai đều trả `completed` (ví dụ `insert_only` / `update_only`). Do đó adapter Qdrant không có thông tin tương đương `rowcount`, và 𝒮_adm trên Qdrant sẽ rộng hơn trên PG. Đây là giới hạn của khả năng quan sát; nó sẽ được ghi vào phần threats to validity.

## Giới hạn

- A2 dùng `SIGKILL` lên process client để mô phỏng việc client bỏ ngang. Các kiểu lỗi mạng khác (mất gói, chia cắt) **không** được kiểm.
- A4 chỉ quan sát được `wait_timeout` dưới `prevent_unoptimized`. Định dạng `UpdateResult` được giả định là như nhau ở mọi nguyên nhân timeout, vì API reference 1.19 định nghĩa một kiểu duy nhất.
- A5 dùng một client tuần tự. Thứ tự WAL khi nhiều client gửi đồng thời chưa được kiểm ở đây; thực nghiệm S5 và S11 sẽ kiểm.
- Mọi kết quả chỉ đúng với Qdrant 1.19.2 và PG 18.7 / pgvector 0.8.7 trên arm64.
