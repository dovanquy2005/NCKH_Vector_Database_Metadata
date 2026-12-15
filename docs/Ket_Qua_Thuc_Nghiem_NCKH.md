# KẾT QUẢ THỰC NGHIỆM VÀ PHÂN TÍCH (CHƯƠNG THỰC NGHIỆM NCKH)

> **Nguồn dữ liệu tái lập:** Toàn bộ số liệu dưới đây được trích xuất trực tiếp từ chiến dịch thực nghiệm chính thức `runs/campaign_10seeds/` (10 hạt giống ngẫu nhiên `401–410`, niêm phong toàn vẹn bằng `SHA256SUMS.txt`, sử dụng Bộ Kiểm tra 7 Cổng phiên bản `1.0.0-refmodel-a`).

---

## 1. Thiết lập môi trường và quy mô thực nghiệm

Thực nghiệm được triển khai trên hạ tầng Docker cô lập tài nguyên (giới hạn `4 CPU / 2 GiB RAM` mỗi container, chỉ lắng nghe trên `127.0.0.1`, tắt hoàn toàn telemetry) với 3 phiên bản hệ quản trị CSDL ghim cứng:

- **PostgreSQL 18.7 + pgvector 0.8.7** (`127.0.0.1:55432`) — kiểm thử hợp đồng `PG-AUTOCOMMIT` (`sync_linearizable`) trên 10 cấu hình (`S1–S6, S8, S12`, bao gồm cả 3 mức cô lập giao dịch `Read Committed`, `Repeatable Read`, `Serializable` trên kịch bản `S2`).
- **Qdrant 1.19.2** (`127.0.0.1:56333`, hệ đang kiểm thử — SUT) — kiểm thử 8 cấu hình gồm `S2, S4, S6` trên cả hai hợp đồng `QD-1NODE-WAIT` (`sync_linearizable`) và `QD-1NODE-NOWAIT` (`async_ordered`), cùng `S12` (kiểm soát âm tính ANN HNSW với `m=4, ef_construct=4, full_scan_threshold=10, hnsw_ef=1` trên 400 điểm) và `S13` (kiểm soát dương tính lỗi thực tế `#11075`).
- **Qdrant 1.20.2** (`127.0.0.1:56433`, hệ đối chứng — Control) — chạy song song đúng kịch bản `S13` (1 cấu hình) nhằm đối chứng phiên bản đã vá lỗi `#11075`.

Tổng quy mô chiến dịch: **19 cấu hình × 10 hạt giống (`401–410`) = 190 lượt chạy độc lập**, tương ứng **21.700 thao tác thực tế** (ghi và đọc) được thực thi trực tiếp lên các container Docker.

---

## 2. Thẩm định độ tin cậy của Trọng tài tham chiếu (Gate G2 — Chống lỗi Oracle)

Trước khi dùng Bộ Kiểm tra 7 Cổng để kết luận về các hệ CSDL, hai mô hình ngữ nghĩa độc lập — **`refmodel_a`** (tối ưu bằng cắt mốc thời gian + DFS nhớ đệm + `bisect_right`) và **`refmodel_b`** (vét cạn trực tiếp theo định nghĩa toán học) — đã được phát triển độc lập hoàn toàn và đối chiếu chéo tự động bằng `diff_model_ab.py` qua đủ 3 tầng kiểm định:

| Tầng kiểm định | Tập dữ liệu | Số bundle | Tổng lệnh đọc | `UNKNOWN` | Lệch (`Mismatches`) | Trạng thái |
|---|---|---:|---:|---:|---:|---|
| **Tầng 1 (Conformance)** | 18 test mẫu (`F01–F18`, so thêm với `expected.jsonl`) | 18 | 21 | 0 | **0** | **PASS (`A == B == expected`)** |
| **Tầng 2 (Differential)** | 800 test vi sai ngẫu nhiên (`D001–D800`) | 800 | 5.947 | 0 | **0** | **PASS (`A == B`)** |
| **Tầng 3 (Log thực tế)** | 190 lượt chạy Docker thật (`runs/campaign_10seeds`) | 190 | 4.650 | 0 | **0** | **PASS (`A == B`)** |
| **Tổng cộng** | **Toàn bộ 3 tầng** | **1.008** | **10.618** | **0** | **0** | **100% MATCH (Gate G2 = GO)** |

**Nhận xét:** Hai mô hình cài đặt độc lập cho kết quả **trùng khớp tuyệt đối 10.618 / 10.618 phép đọc** trên 1.008 lịch sử (gồm cả lịch sử đồng bộ, bất đồng bộ, có lệnh `INDET`, có bằng chứng `rowcount` và hòa khoảng cách trong ngưỡng $\tau = 2\text{e-}4$). Điều này loại bỏ rủi ro sai lệch từ phía công cụ chấm (oracle bug), đảm bảo độ tin cậy khoa học cho các kết luận RQ1 và RQ2.

---

## 3. Kết quả RQ1 — Mức độ tuân thủ Tính Nguyên tử và Tính Nhất quán

![Hình 1 — Kết quả thực nghiệm RQ1 trên 190 lượt chạy thật](bieu_do_rq1_ket_qua_thuc_nghiem.png)

### Bảng 1. Tổng hợp kết quả theo từng cấu hình (gộp 10 seeds `401–410`)

| Hệ CSDL | Kịch bản | Hợp đồng | Cô lập | Số lượt | Tổng thao tác | Vi phạm DB (`VIOLATION`) | `P8` | Chi tiết phán quyết (10 seeds) |
|---|---|---|---|---:|---:|---:|---|---|
| PostgreSQL 18.7 | `S1` | `PG-AUTOCOMMIT` | `RC` | 10 | 500 | **0** | `PASS` | `P0:PASS=150; P3:PASS=50; P4:PASS=50` |
| PostgreSQL 18.7 | `S2` | `PG-AUTOCOMMIT` | `RC` | 10 | 850 | **0** | `PASS` | `P0:PASS=400` |
| PostgreSQL 18.7 | `S2` | `PG-AUTOCOMMIT` | `RR` | 10 | 850 | **0** | `PASS` | `P0:PASS=400` |
| PostgreSQL 18.7 | `S2` | `PG-AUTOCOMMIT` | `SER` | 10 | 850 | **0** | `PASS` | `P0:PASS=400` |
| PostgreSQL 18.7 | `S3` | `PG-AUTOCOMMIT` | `RC` | 10 | 500 | **0** | `PASS` | `P3:PASS=100; P4:PASS=100` |
| PostgreSQL 18.7 | `S4` | `PG-AUTOCOMMIT` | `RC` | 10 | 600 | **0** | `PASS` | `P0:PASS=100; P3:PASS=100; P4:PASS=100` |
| PostgreSQL 18.7 | `S5` | `PG-AUTOCOMMIT` | `RC` | 10 | 850 | **0** | `PASS` | `P0:PASS=400` |
| PostgreSQL 18.7 | `S6` | `PG-AUTOCOMMIT` | `RC` | 10 | 700 | **0** | `PASS` | `P0:PASS=100; P2-APP:APP-INVARIANT=100` |
| PostgreSQL 18.7 | `S8` | `PG-AUTOCOMMIT` | `RC` | 10 | 400 | **0** | `PASS` | `P0:PASS=50` |
| PostgreSQL 18.7 | `S12` | `PG-AUTOCOMMIT` | `RC` | 10 | 6.400 | **0** | `PASS` | `P3:PASS=400; P4:PASS=400` |
| Qdrant 1.19.2 | `S2` | `QD-1NODE-WAIT` | — | 10 | 500 | **0** | `PASS` | `P0:PASS=100` |
| Qdrant 1.19.2 | `S4` | `QD-1NODE-WAIT` | — | 10 | 600 | **0** | `PASS` | `P0:PASS=100; P3:PASS=100; P4:PASS=100` |
| Qdrant 1.19.2 | `S6` | `QD-1NODE-WAIT` | — | 10 | 700 | **0** | `PASS` | `P0:PASS=100; P2-APP:APP-INVARIANT=100` |
| Qdrant 1.19.2 | `S2` | `QD-1NODE-NOWAIT` | — | 10 | 900 | **0** | `N/A` | `P0:PASS=400` |
| Qdrant 1.19.2 | `S4` | `QD-1NODE-NOWAIT` | — | 10 | 600 | **0** | `N/A` | `P0:PASS=100; P3:PASS=100; P4:PASS=100` |
| Qdrant 1.19.2 | `S6` | `QD-1NODE-NOWAIT` | — | 10 | 700 | **0** | `N/A` | `P0:PASS=100; P2-APP:APP-INVARIANT=100` |
| Qdrant 1.19.2 | `S12` | `QD-1NODE-WAIT` | — | 10 | 4.400 | **0** | `PASS` | `P3:PASS=400; P4:ANN-MISS=185; P4:PASS=215` |
| **Qdrant 1.19.2** | **`S13`** | **`QD-1NODE-WAIT`** | — | **10** | **400** | **100** | `PASS` | **`P3:VIOLATION-R=100`** |
| **Qdrant 1.20.2** | **`S13`** | **`QD-1NODE-WAIT`** | — | **10** | **400** | **0** | `PASS` | **`P3:PASS=100; P4:PASS=100`** |
| **Tổng cộng** | **19 cấu hình** | — | — | **190** | **21.700** | **100** | — | **100 `VIOLATION-R` · 300 `APP-INVARIANT` · 185 `ANN-MISS`** |

### Bốn phát hiện chính từ RQ1

1. **Phát hiện ổn định 100% lỗi nhất quán bộ lọc thực tế (`#11075`) trên Qdrant 1.19.2:**
   Trên kịch bản `S13` với điều kiện lọc mâu thuẫn logic `must(category="electronics") ∧ must_not(category="electronics")` (tập kết quả đúng bắt buộc phải rỗng), Qdrant `1.19.2` trả về các bản ghi vi phạm điều kiện lọc ở **100 / 100 phép truy vấn `SEARCH`** trên cả 10/10 seeds (gồm cả `exact` và `ann`). Bộ Kiểm tra 7 Cổng bắt chính xác toàn bộ **100 vi phạm** ở Cổng 3 với nhãn **`P3:VIOLATION-R`** (`reason_code: "filter_or_state_unsound"`). Khi chạy y hệt kịch bản này trên phiên bản đã vá **Qdrant 1.20.2**, số vi phạm giảm về **`0 / 100`** (`P3:PASS=100; P4:PASS=100`), khẳng định tỷ lệ dương tính thật 100% và tỷ lệ báo động giả 0%.
2. **Đảm bảo tính nguyên tử mức lệnh đơn (`0` vi phạm DB):**
   Ở các kịch bản ghi đồng thời `UPSERT` (`S1–S5, S8`), cả PostgreSQL `18.7/pgvector 0.8.7` lẫn Qdrant `1.19.2` đều không xảy ra hiện tượng xé đôi vector–metadata trong một thao tác đơn lẻ (`0` vi phạm `P0/P2`) và đạt chuẩn tuyến tính hóa toàn lịch sử `P8 = PASS` trên mọi hợp đồng đồng bộ (`N/A` trên `NOWAIT`).
3. **Phân tách chính xác hiện tượng mất nguyên tử tầng ứng dụng (`P2-APP`):**
   Trong kịch bản `S6` (ứng dụng tách rời `UPDATE_VECTOR` và `UPDATE_META` thành hai lệnh riêng biệt chung nhóm `gid` không bọc giao dịch), cả PostgreSQL và Qdrant (`WAIT`/`NOWAIT`) đều xuất hiện trạng thái đọc xé đôi ở giữa hai lệnh (**30 / 190 lượt = 300 phép `GET`**). Cổng 6 phân loại chính xác toàn bộ 300 trường hợp này là **`P2-APP:APP-INVARIANT`** thay vì quy lỗi oan cho hệ CSDL (`violations = 0`).
4. **Phân tách sai số xấp xỉ ANN khỏi lỗi nhất quán (`S12`):**
   Trên Qdrant `1.19.2` cấu hình HNSW nhẹ (`m=4, ef_construct=4, hnsw_ef=1`), chỉ số `Recall@10` có xét hòa đạt trung bình **`0,759 ± 0,040`** (dao động `0,690–0,805` qua 10 seeds), phát sinh **185 lần sót Top-10** trên tổng 200 truy vấn ANN. Cổng 4 phân loại chuẩn xác toàn bộ 185 lần này thành **`P4:ANN-MISS`** (`0` báo động giả vi phạm nhất quán).

---

## 4. Kết quả RQ2 — Đối sánh Bộ Kiểm tra 7 Cổng với 4 Baseline (`B1–B4`)

![Hình 2 — Đối sánh RQ2 giữa Bộ Kiểm tra 7 Cổng và 4 Baseline B1–B4 cùng Recall@10](bieu_do_rq2_so_sanh_baseline.png)

### Bảng 2. Đối sánh độ chính xác phát hiện lỗi trên 190 lượt chạy (100 lỗi thật `#11075`)

| Phương pháp kiểm chứng | Lỗi thật (`TP`) | Báo động giả (`FP`) | Bỏ lọt (`FN`) | Precision | Recall | F1-score | Nguyên nhân sai lệch |
|---|---:|---:|---:|---:|---:|---:|---|
| **Checker 7 Cổng (Đề xuất)** | **100** | **0** | **0** | **1,000** | **1,000** | **1,000** | Tách chuẩn `185 ANN-MISS`, `300 APP-INVARIANT`, đồng thời & hợp đồng. |
| **`B1` (So ANN vs Exact ngây thơ)** | 0 | **185** | 100 | 0,000 | 0,000 | 0,000 | Đổ oan 185 ca sai số HNSW trên `S12` thành lỗi; không kiểm lọc `P3`. |
| **`B2` (Chỉ đếm số lượng P4)** | 0 | 0 | **100** | 0,000 | 0,000 | 0,000 | Chỉ kiểm `|R| ≥ n_min`, bỏ lọt hoàn toàn cả 100 lỗi lọc `P3` và `ANN-MISS`. |
| **`B3` (Bỏ qua hợp đồng, ép `ACK=OK`)** | 100 | 0\* | 0 | 1,000\* | 1,000 | 1,000\* | *Xem thảo luận mục 5 về đặc thù môi trường đơn nút cục bộ.* |
| **`B4` (Chấm tuần tự theo `resp_ns`)** | 100 | **8** | 0 | 0,926 | 1,000 | 0,962 | Báo động giả 8 ca trên 6 lượt ghi/đọc đồng thời (`PG S2 RC/RR/SER`, `PG S5 RC`). |

### Phân tích chi tiết ưu thế của Bộ Kiểm tra 7 Cổng
- **Loại bỏ hoàn toàn 185 báo động giả do ANN (`7 Cổng` vs `B1`):** Trong thực tế vận hành Vector DBMS, chỉ mục HNSW luôn đánh đổi giữa tốc độ và `Recall@K`. Cách làm ngây thơ `B1` (so khớp trực tiếp kết quả ANN với Exact) sinh ra tới **185 báo động giả** trên 10 seeds (`17–20` báo động giả/seed), trong khi Checker 7 Cổng nhận diện đúng chế độ `mode="ann"` ở Cổng 4 để ghi nhận `P4:ANN-MISS` kèm điểm `Recall@10` minh bạch.
- **Loại bỏ hoàn toàn 8 báo động giả do đồng thời (`7 Cổng` vs `B4`):** Khi nhiều luồng client vừa ghi vừa đọc đồng thời trên khóa nóng (`pg_S2_read_committed_s401`: 1 FP, `pg_S2_serializable_s401`: 2 FP, `pg_S5_read_committed_s401`: 1 FP, `pg_S5_read_committed_s404`: 1 FP, `pg_S2_repeatable_read_s406`: 1 FP, `pg_S2_repeatable_read_s407`: 2 FP), cách chấm tuần tự `B4` xếp lịch theo `resp_ns` đã kết luận nhầm 8 phép đọc hợp lệ là vi phạm (`Precision` giảm còn `0,926`). Nhờ mô hình tập trạng thái khả dĩ $\mathcal{S}_{\text{adm}}$ xét đầy đủ thứ tự bộ phận (`⇒f` / `→o`), Bộ Kiểm tra 7 Cổng đạt **`Precision = 1,000`**.
- **Tránh bỏ lọt lỗi lọc (`7 Cổng` vs `B2`):** Việc chỉ kiểm tra số lượng bản ghi trả về (`B2`) bỏ lọt 100% lỗi lọc `P3` (`#11075`), khẳng định sự cần thiết của Cổng 2 (giải mã định danh `decode_vec` + `m_wid`) kết hợp Cổng 3 (chấm lại cây bộ lọc độc lập từ `values.json`).

---

## 5. Kết quả RQ3 — Hiệu năng chấm Offline, Thảo luận và Hạn chế

### 5.1. Hiệu năng xử lý Offline của `refmodel_a` + Bộ Kiểm tra 7 Cổng
Toàn bộ 190 lượt chạy (21.700 thao tác, 4.650 phép đọc) được chấm hoàn tất Offline (tính $\mathcal{S}_{\text{adm}}$, xuất `out_a.jsonl`, chạy đủ 7 Cổng và kiểm tuyến tính hóa `P8`) chỉ trong **`6,66 giây`** tổng cộng:
- **Thời gian trung bình:** **`0,0350 giây / lượt`** (`35 ms`).
- **Thời gian trung vị (median):** **`0,0074 giây / lượt`** (`7,4 ms`).
- **Thời gian lớn nhất:** **`0,4126 giây / lượt`** (trên lượt `S12` có 640 thao tác và 40 truy vấn `SEARCH`).
- **Tỷ lệ quá ngân sách (`UNKNOWN`):** **`0 / 4.650` phép đọc (`0%`)**.

### 5.2. Thảo luận trung thực và Hạn chế phạm vi
- **Về Baseline `B3` trên Qdrant đơn nút cục bộ:** Trong thực nghiệm đơn nút chạy trên `localhost` (`127.0.0.1`), độ trễ áp dụng WAL cục bộ của Qdrant rất nhỏ (`< 1 ms`), nên ngay cả dưới tải đồng thời 4 luồng ở chế độ `QD-1NODE-NOWAIT`, hệ thống không phát sinh trạng thái đọc trễ sau `ACK` (`permitted_anomalies = 0`), khiến `B3` chưa bộc lộ báo động giả trong môi trường đơn nút. Tuy nhiên, cơ chế phân tách `reference_admissible` và cờ `permitted_anomaly` đã được kiểm chứng đầy đủ trên tập test vi sai `async_ordered` (Tầng 1 `F09–F10` và Tầng 2 `D001–D800`) và sẵn sàng phát huy tác dụng khi mở rộng sang môi trường cụm đa nút (multi-node replication lag) hoặc mạng có độ trễ cao.
- **Hướng phát triển tiếp theo:** Mở rộng kiểm thử lên cụm phân tán đa nút (Qdrant Cluster, Milvus), tích hợp tiêm lỗi mạng có kiểm soát (network partition / packet delay) để đánh giá sâu cửa sổ nhất quán bất đồng bộ `QD-CLUSTER` và kịch bản `B3`.
