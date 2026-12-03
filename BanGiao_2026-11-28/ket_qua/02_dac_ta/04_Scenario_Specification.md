# specs/04 — Đặc tả kịch bản, lược đồ dữ liệu và không gian tham số workload

- Phiên bản **1.1** (Phase 1, 2026-11-26). Sửa theo bản phản biện (`reports/07` §H): S7 hoãn (M5), S14 chỉ khám phá, bỏ PG-TXN-RR (H1), S8 có `settle` và `retry_of` (H2, M4), Qdrant không dùng INSERT (C1), `n_keys` = 1.000 trừ S12 (khả thi), S13 có ngày dừng cứng.
- Thay thế: Tiến độ v1 §5.2 (S1–S11, tr.12), Bảng 12 (tr.12–13), Bảng C.1 (tr.19–20).
- Giải quyết: F02 (không gian tham số workload), F11 (S7 bị thiếu, ánh xạ S4/S11 mâu thuẫn).
- **Bổ sung 2026-11-27 (vẫn bản 1.1):** S11-LOAD, đăng ký trước (D-014, QA-007). Điều kiện tiên quyết §10 đã cài ngày 2026-11-28 (D-016, QA-008). Pilot ngày 2026-11-28: **thao tác thất bại** (D-017, D-018); S11-LOAD dừng. Không mục nào khác thay đổi.
- Ma trận thuộc tính × kịch bản là **nguồn chân lý duy nhất**: `specs/05_Property_Scenario_Matrix.csv`. Nếu tài liệu này mâu thuẫn với CSV thì sửa tài liệu này.

## 1. Danh mục kịch bản

Mã S1–S11 giữ như v1 để truy vết; thêm S12–S14.

| Mã | Tên | Trạng thái | Thuộc tính chính |
|---|---|---|---|
| S1 | Tồn tại ở trạng thái yên tĩnh | Lõi | P1a, P1b |
| S2 | Đọc/ghi một đối tượng, nhiều phiên bản | Lõi | P2, P6, P7a, P7b |
| S3 | Bộ lọc: soundness và completeness | Lõi | W, P3, P4 |
| S4 | Khả kiến sau xoá và sau khi ra khỏi bộ lọc | Lõi | P5, P3, P1b |
| S5 | Nhiều client ghi tranh chấp cùng khóa | Lõi | P2, P6, P1c |
| S6 | Trường hợp A so với Trường hợp B | Lõi | P2, P2-APP |
| S7 | Batch và lỗi một phần | **Hoãn** (atomicity nhiều khóa nằm ngoài mô hình, `specs/01` §8) | — |
| S8 | Timeout, retry, thao tác mập mờ | Lõi | P1b, P2, P6 (PASS-COND) |
| S9 | Restart/crash tại biên xác nhận ghi | **Hoãn** (R1–R2) | — |
| S10 | Lỗi bản sao, chia cắt mạng | **Hoãn** (R3) | — |
| S11 | Độ nhạy theo cấu hình nhất quán | Lõi (trục của RQ2) | chạy lại S2, S4, S6 dưới mọi profile |
| S11-LOAD | **Mới (2026-11-27)** — S11 có tải nền trên Qdrant | Biến thể mô tả của S11 (RQ2/RQ3); đăng ký trước; pilot 2026-11-28: thao tác thất bại (D-018), dừng | như S11, chỉ trên hai profile Qdrant |
| S12 | **Mới** — đối chứng âm cho ANN | Lõi (RQ1, RQ2) | P3, P4 (ANN-MISS) |
| S13 | **Mới** — đối chứng dương bằng lỗi thật đã biết (Qdrant) | Lõi khi có phần B | P3 |
| S14 | **Mới** — VACUUM chạy đồng thời (PG) | Khám phá, **không** thuộc giai đoạn xác nhận; chỉ chạy nếu còn thời gian | W, P3, P5 |

Ghi chú F11: định nghĩa S11 của v1 ở tr.12 ("ma trận nhạy cảm theo các mức nhất quán") được giữ. Ánh xạ "S5, S11 → P6/P8" ở Bảng C.1 bị bỏ.

## 2. Lược đồ dữ liệu và bộ lọc chuẩn

### 2.1. Lược đồ (giống nhau trên hai hệ)

| Trường logic | PostgreSQL 18.7 / pgvector 0.8.7 | Qdrant 1.19.2 | Giá trị sinh ra |
|---|---|---|---|
| `id` | `BIGINT PRIMARY KEY` | point id uint64 | 1…N |
| vector | `vector(d)`, toán tử `<=>` (cosine) | dense, `size = d`, Cosine, datatype float32, **không** quantization | `specs/07` §2 |
| `category` | `INTEGER NOT NULL` + B-tree | payload integer + payload index (tạo **trước** khi nạp dữ liệu) | đều trên [0, C); C điều khiển độ chọn lọc |
| `brand` | `TEXT NOT NULL` | payload keyword + index | 1 trong 20 giá trị |
| `price` | `DOUBLE PRECISION NOT NULL` | payload float + index | đều trên [0, 100) |
| `is_active` | `BOOLEAN NOT NULL` | payload bool | Bernoulli(0,7) |
| `batch_id` | `BIGINT NOT NULL DEFAULT 0` | payload integer + index | chỉ dùng trong S7 |
| `m_wid` | `BIGINT NOT NULL` | payload integer | `wid` của lần ghi metadata (`specs/01`) |
| `created_at` | — | payload datetime | **chỉ dùng trong S13** |

- **Không có trường nullable** trong MVP (`specs/01` §8).
- Chỉ mục ANN, khi dùng (mode ann):
  - PG: HNSW `vector_cosine_ops`, `m = 16`, `ef_construction = 64`;
  - Qdrant: HNSW mặc định (`m = 16`, `ef_construct = 100`).
- `ef_search` / `hnsw_ef` là tham số của từng truy vấn, ghi vào `inputs`. Không có giá trị nào được chọn để "so sánh hiệu năng công bằng" giữa hai hệ (giữ nguyên tắc của v1, tr.12).

### 2.2. Tập con bộ lọc chuẩn (canonical filter subset)

```
F    ::= atom | F AND F | F OR F | NOT atom      (độ sâu ≤ 2)
atom ::= category = c | category IN {c1..cj} | brand = s
       | price BETWEEN a AND b | is_active = b | batch_id = n
```

Dạng JSON chuẩn của AST (QA-002): `{"op":"eq","field":f,"value":v}`, `{"op":"in","field":f,"values":[…]}`, `{"op":"between","field":"price","lo":a,"hi":b}`, `{"op":"and"|"or","args":[…]}`, `{"op":"not","arg":atom}`. Bộ đánh giá tham chiếu là `src/harness/filters.py`; bộ mô phỏng v2 có bộ đánh giá riêng, độc lập.

| Toán tử | PostgreSQL | Qdrant |
|---|---|---|
| `=` (số nguyên, keyword, bool) | `col = v` | `{"key": col, "match": {"value": v}}` |
| `IN` | `col = ANY(ARRAY[...])` | `match: {any: [...]}` |
| `BETWEEN` | `col BETWEEN a AND b` | `range: {gte: a, lte: b}` |
| `AND` / `OR` / `NOT atom` | `AND` / `OR` / `NOT (...)` | `must` / `should` / `must_not` |

- Bộ dịch cần một **test đơn vị riêng**: so kết quả của cùng một F trên PG, trên Qdrant (`exact = true`) và trên bộ đánh giá phía harness, dùng dữ liệu tĩnh.
- Vì mọi trường đều NOT NULL, `NOT` và `must_not` có cùng ngữ nghĩa trên hai hệ.

## 3. Không gian tham số workload (giải quyết F02)

| Tham số | Ứng viên | Cơ sở (base) | Ghi chú |
|---|---|---|---|
| `n_keys` | 1.000; 10.000 | 1.000 | 10.000 **chỉ** cho S12 (chi phí oracle SEARCH, review L5) |
| `initial_fraction` | 0,8; 1,0 | 0,8 | **Mới (Phase 2):** tỷ lệ khóa được nạp trước khi chạy, chọn ngẫu nhiên theo seed. Phần còn lại bắt đầu ở ⊥, để INSERT có khóa trống và GET có trường hợp không tồn tại |
| `d` | 32; 128 | 128 | 32 để chạy smoke nhanh |
| `clients` | 1, 2, 4, 8 | 4 | cùng một máy ([A-CLK]) |
| `rw_ratio` (đọc/ghi) | 90/10, 50/50, 10/90 | 50/50 | |
| `write_mix` (UPSERT/UPD_VEC/UPD_META/DELETE/INSERT) | — | PG: 40/20/20/10/10; **Qdrant: 50/20/20/10/0** | Qdrant không dùng INSERT, vì ngữ nghĩa `insert_only` chưa kiểm chứng (QD-12); DELETE được bù bằng UPSERT |
| `read_mix` (GET/SEARCH exact/SEARCH ann) | — | 40/30/30 | |
| `key_dist` | uniform; zipf(s = 0,99) | uniform | zipf để tạo tranh chấp |
| `hot_fraction` | 1% khóa nhận 50% thao tác | tắt | dùng trong S5 |
| `max_inflight_per_key` | 2; 4 | 4 | scheduler ép giới hạn này, để 𝒮_adm tính được |
| `selectivity` (C) | ~1%, ~10%, ~50% | ~10% | đo selectivity thực tế và ghi lại |
| `K` | 1; 10 | 10 | |
| `ops_per_run` | 2.000; 5.000; 20.000 | 5.000 | giới hạn thời gian 180 s mỗi run |
| `client_timeout` | 0,2 s; 2 s; 10 s | PG 2 s; Qdrant 10 s | 0,2 s chỉ dùng trong S8 trên PG (có `settle`); Qdrant dùng timeout lớn vì INDET không settle được |
| `profile` | PG-AUTOCOMMIT (RC / RR / SER), QD-1NODE-WAIT, QD-1NODE-NOWAIT | PG-AUTOCOMMIT (RC) | S11 chạy hết các profile; PG-TXN-RR ngoài phạm vi |
| `seed` | pilot 1.000–1.999; xác nhận ≥ 100.000 | — | hai dải **không giao nhau** |

**Chọn khóa cho INSERT / DELETE (Phase 2):**
- Bộ sinh dữ liệu giữ một *trạng thái danh nghĩa*, tức kết quả tuần tự theo thứ tự sinh lịch.
- INSERT ưu tiên khóa đang trống trong trạng thái danh nghĩa; DELETE ưu tiên khóa đang có. Mỗi lần chọn thử tối đa 20 khóa.
- Mục đích duy nhất là giảm thao tác lãng phí; kết quả thật do lịch sử ghi lại.
- Đo được: tỷ lệ INSERT thất bại giảm từ khoảng 90% xuống 12–25% (`reports/P2-02`).

**Thiết kế rút gọn:**
- Pilot thay đổi một yếu tố mỗi lần quanh cơ sở (OFAT), thêm 2 tương tác có chủ đích: `clients × key_dist` và `profile × rw_ratio`.
- Ma trận cho giai đoạn xác nhận được chốt ở G4, dựa trên thời gian chạy đo được (`specs/08` §5).
- Không chạy đầy đủ mọi tổ hợp.

**Tách hai loại workload:**
- **Kịch bản tất định**: lịch trình cố định theo seed, có hàng rào (barrier) giữa các bước, nên kết quả mong đợi tính trước được. Dùng cho S1, S2, S4, S6, S8, S12, S13 và cho ground truth của RQ1.
- **Workload ngẫu nhiên có tải**: dùng cho S3, S5, S11, S14 và phần đo của RQ2–RQ4.

## 4. Định nghĩa từng kịch bản

**Cài đặt (Phase 2):** S1, S2, S4, S6, S8 và S12 nằm trong `src/harness/scenarios.py`; chạy bằng `python -m harness.run --scenario <S>`. Mỗi kịch bản có test kiểm tra kết quả mong đợi trong `tests/integration/test_scenarios.py`, và báo cáo ở `reports/P2-03`.

Chi tiết cài đặt:
- S4 dùng vector hiện tại của chính khóa k làm truy vấn, để nếu k còn thoả F thì k chắc chắn đứng đầu kết quả.
- S12 không dùng bộ lọc.
- S8 có ba biến thể:
  - APPLIED: `settle_delay` = 0,8 s, khóa được nhả ở 0,4 s;
  - NEVER: terminate ngay khi client bỏ cuộc;
  - RETRY: thử lại với cùng `wid`, có `retry_of`.
- Chưa cài đặt: S3, S5, S11 (hiện có workload ngẫu nhiên cùng tuỳ chọn `--isolation` thay thế), S13 (cần Qdrant), S14.

Với mỗi kịch bản: mục đích → thiết lập → thao tác → kết quả mong đợi theo profile. Kết quả mong đợi được suy ra từ `specs/02` `applicability`; ở đây chỉ nêu điểm đặc thù.

### S1 — Tồn tại ở trạng thái yên tĩnh
- **Thiết lập:** nạp N khóa, xoá ngẫu nhiên 10% (OK), chờ yên tĩnh.
- **Thao tác:** với mẫu khóa, gồm cả khóa đã xoá: GET(k) và SEARCH exact với `id = k`. Ở PG, chạy thêm cả hai đường đọc trong **một câu lệnh SQL** (hai CTE) cho P1a.
- **Mong đợi:** mọi profile cho kết quả khớp trạng thái tham chiếu. Không có bất thường được cho phép.

### S2 — Đọc/ghi một đối tượng, nhiều phiên bản
- **Thao tác:** một client ghi tuần tự 50 phiên bản lên khóa k (UPSERT, UPDATE_VECTOR, UPDATE_META xen kẽ). 1–3 client đọc GET liên tục.
- **Mong đợi:** P2, P6 đúng ở mọi profile. P7a/P7b đúng ở profile đồng bộ. Ở QD-1NODE-NOWAIT, đọc cũ là được phép (NG), nhưng đọc lùi phiên bản (P7b) được gắn nhãn R.

### S3 — Bộ lọc: soundness và completeness
- **Thao tác:** tạo truy vấn ngẫu nhiên theo §2.2, ở các mức selectivity đã định, chạy cả mode exact lẫn ann. Có biến thể yên tĩnh và biến thể có ghi đồng thời.
- **Mong đợi:** W và P3 đúng ở mọi mode. P4 đúng ở mode exact. Mode ann sinh ANN-MISS / ANN-SHORTFALL (đo recall).

### S4 — Khả kiến sau xoá và sau khi ra khỏi bộ lọc
- **Thao tác:** client A gọi DELETE(k), hoặc UPDATE_META đưa k ra khỏi F. Sau hàng rào, client B gọi GET(k) và SEARCH(F) ở cả hai mode.
- **Mong đợi:**
  - Profile đồng bộ: k không xuất hiện (P5); GET thấy metadata mới (sửa N1).
  - QD-1NODE-NOWAIT: thấy k là PASS, gắn `permitted_anomaly`.

### S5 — Nhiều client ghi tranh chấp cùng khóa
- **Thao tác:** 2–8 client cùng UPSERT trên một tập khóa nóng (`hot_fraction`), có client đọc xen kẽ.
- **Mong đợi:** mọi phép đọc thuộc 𝒮_adm (P2, P1c, P6). Không kiểm linearizability giữa các phép đọc (P8 đã hoãn).

### S6 — Trường hợp A so với Trường hợp B
- **Thao tác:** cùng một lịch trình cập nhật đối tượng, chạy hai lần:
  - (A) bằng một UPSERT;
  - (B) bằng UPDATE_VECTOR rồi UPDATE_META, cùng `gid`.
- **Mong đợi:** (A) không có trạng thái rách. (B) có thể ra APP-INVARIANT, không bao giờ quy cho DBMS. Riêng (V₀, M₁) ở profile đồng bộ là VIOLATION (`specs/01` §5.5).

### S7 — Batch và lỗi một phần — **HOÃN** (v1.1)
Kịch bản này kiểm atomicity nhiều khóa, vốn nằm ngoài mô hình theo từng khóa (`specs/01` §8). Nếu mở lại sau này, phải định nghĩa trước một thuộc tính riêng: P-BATCH, số phần tử thấy được ∈ {0, M}; PG [V] PG-01, Qdrant [R] QD-07. Kịch bản cũng cần hồ sơ ghi giao dịch riêng cho PG.

### S8 — Timeout, retry, thao tác mập mờ
- **Gây INDET (chỉ trên PG trong phạm vi lõi):**
  - Một session giữ khóa dòng bằng `SELECT … FOR UPDATE`. Client ghi bị chặn, rồi timeout phía client với `client_timeout = 0,2 s`.
  - Harness ghi `settle` theo `specs/01` §3: `pg_terminate_backend` lên pid đã ghi nhận, rồi thăm `pg_stat_activity` đến khi pid biến mất.
  - Một biến thể nhả khóa **trước** khi gọi terminate, để thao tác có cơ hội commit.
  - Giả định [A]: với `client_connection_check_interval = 0`, backend không tự huỷ khi client ngắt kết nối. Phải kiểm trong smoke test.
- **Qdrant (khám phá):** `wait = true` với `timeout` nhỏ → `wait_timeout`. Ghi ACK nếu có `operation_id` (QD-13), ngược lại ghi INDET không có `settle`.
- **Retry:** thao tác thử lại có `retry_of` trỏ về thao tác gốc và dùng **chung `wid`** (`specs/01` §1). Giải mã theo `wid` nên không bị mơ hồ.
- **Mong đợi:** không có VIOLATION. Quan sát chỉ giải thích được nếu thao tác INDET đã có tác động → PASS-COND. Thao tác INDET "lật" giữa hai phép đọc → VIOLATION của P0 hoặc P1b.

### S11 — Độ nhạy theo cấu hình nhất quán
- Chạy S2, S4, S6 dưới: PG-AUTOCOMMIT ở RC, RR, SER; QD-1NODE-WAIT; QD-1NODE-NOWAIT.
- **Đầu ra:** tần suất bất thường được cho phép và tần suất vi phạm, theo từng profile. Đây là dữ liệu chính của RQ2 (baseline B3).
- **Ghi chú (2026-11-27, `reports/P2-14`):** khi không có tải, QD-1NODE-NOWAIT cho **0** bất thường được cho phép. Biến thể có tải là S11-LOAD, ngay dưới đây.

### S11-LOAD — S11 có tải nền trên Qdrant (đăng ký trước 2026-11-27; D-014, QA-007)

**Trạng thái:** SPECIFIED; điều kiện tiên quyết §10 IMPLEMENTED ngày 2026-11-28 (D-016, QA-008); pilot RUN 2026-11-28 → **thao tác thất bại** (không điểm lưới nào đạt dải L; D-017, D-018), không chạy run mô tả. Mọi tham số có dấu ★ chỉ được chọn trong pilot (§S11-LOAD.6) và phải được đóng băng trong `DECISION_LOG` trước run mô tả đầu tiên.

#### S11-LOAD.1. Mục đích

Tạo **độ trễ áp dụng** (apply lag) giữa lúc thao tác ghi `wait=false` được ACK và lúc nó trở nên đọc được, để quan sát bất thường mà hợp đồng cho phép (QD-02-NG). Dữ liệu phục vụ ba việc:
1. Kiểm rằng checker gán các bất thường đó nhãn PASS kèm `permitted_anomaly = true`, không gán VIOLATION. Đây là minh hoạ cho đóng góp C2 (`reports/P2-11`).
2. Cung cấp lịch sử thật để đếm số quan sát mà baseline B3 báo lỗi (`specs/06`: B3 báo lỗi đúng ở các quan sát có `permitted_anomaly = true`). Phần này là mô tả, thuộc RQ2/E3 ở mức "run thật".
3. Kiểm đối chứng: dưới cùng mức tải, profile `wait=true` không có bất thường như vậy.

S11-LOAD **không** ước lượng "tần suất đọc cũ của Qdrant": tần suất đó phụ thuộc mức tải do harness chọn (§S11-LOAD.8).

#### S11-LOAD.2. Ô thực nghiệm

| Trục | Giá trị |
|---|---|
| SUT | Qdrant 1.19.2 (cổng 56333). PG không thuộc S11-LOAD, vì mọi profile PG là đồng bộ |
| Profile | QD-1NODE-WAIT, QD-1NODE-NOWAIT |
| Kịch bản thành viên | S2, S4, S6, với **tham số mặc định** của từng kịch bản. Thêm một pha xả (§S11-LOAD.4) |
| Tải | một mức tải ★ (B, M), chọn trong pilot. Thêm mức "không tải" chính là S11, dùng làm đối chiếu |
| Seed | pilot: 1.000–49.999. Run mô tả: dải tương tự, khác các seed pilot. Dải xác nhận (≥ 100.000) chỉ dùng nếu S11-LOAD được đưa vào giao thức ở G4 |
| Số run | pilot: tối đa 3 seed cho mỗi điểm lưới. Mô tả: m = 5 seed cho mỗi ô (thành viên × profile), tức 30 run |

#### S11-LOAD.3. Luồng tải

- **Thực thể:** một luồng tải duy nhất của harness, chạy song song với các client của kịch bản. Luồng tải không phải client của kịch bản và có kết nối HTTP riêng.
- **Khóa:** dải id riêng `[10⁹, 10⁹ + P)`, với P = 20.000. Dải này rời hẳn khỏi mọi khóa của kịch bản (1…`n_keys`). Mỗi lô ghi đè id theo vòng, nên số điểm trong collection bị chặn bởi `n_keys + P`.
- **Giá trị:**
  - vector: đơn vị, chiều `d` như kịch bản, sinh từ luồng ngẫu nhiên riêng `_rng(seed, 9, chu_kỳ, chỉ_số)`;
  - payload cố định `{category: -1, brand: "load", price: -1.0, is_active: false, batch_id: 1, m_wid: 0}`.
  - Giá trị `category = -1` và `price = -1.0` nằm ngoài miền sinh của workload (§2.1).
- **Chu kỳ tải** (điều tiết bằng điểm canh, không dùng tốc độ cố định):
  1. M ★ lô `upsert` `wait=false`, mỗi lô B ★ điểm, gửi liên tiếp;
  2. một **điểm canh** (sentinel): upsert một điểm trong dải tải với `wait=true` và `timeout=600`. Theo QD-ORD và QD-02, khi điểm canh trả `completed` thì mọi thao tác đứng trước nó trong WAL đã được áp dụng. Vì vậy hàng đợi chưa áp dụng không bao giờ vượt quá M lô cộng với các thao tác của kịch bản.
- **Thời điểm:**
  - Luồng tải bắt đầu **sau** khi nạp ban đầu xong và collection đã `green`.
  - Có W = 3 chu kỳ khởi động trước khi barrier đầu tiên của kịch bản được mở, để hàng đợi đã tồn tại khi pha 0 bắt đầu.
  - Luồng tải dừng khi mọi client đã xong pha cuối của kịch bản thành viên (trước pha xả).
- **Ghi vết:** không ghi vào `history.jsonl`. Mỗi request ghi một dòng vào `load.jsonl` gồm `kind` (BATCH | SENTINEL), `cycle`, `n_points`, dải id, `inv_ns`, `resp_ns`, HTTP status, `UpdateResult.status`, `operation_id`. Manifest ghi (B, M, P, W), số chu kỳ và phân phối độ trễ điểm canh.
- **Lỗi của luồng tải:** một request tải lỗi (4xx, 5xx, timeout) **không** làm dừng run. Lỗi được đếm trong manifest. Run có trên 1 % request tải lỗi bị đánh dấu `load_degraded`, được báo cáo riêng và không bị loại một cách âm thầm.

#### S11-LOAD.4. Lịch của kịch bản

- Lịch = lịch của thành viên (S2/S4/S6, tham số mặc định) cộng một **pha xả** ở cuối:
  1. barrier;
  2. CTRL `DRAIN` (client 0): dừng luồng tải, gửi một điểm canh `wait=true`, chờ `completed`;
  3. barrier;
  4. mỗi khóa mà kịch bản đã ghi được client 1 đọc lại bằng GET đúng một lần.
- `scenario_id` = `S11L-<thành viên>`, ví dụ `S11L-S2`. Tham số tải nằm trong `config` nên có trong `config_hash`. Lịch phải tái tạo được từ (`scenario_id`, seed) như mọi kịch bản khác.

#### S11-LOAD.5. Điều kiện cô lập (luồng tải không làm thay đổi phép kiểm)

Phép kiểm theo từng khóa (`specs/01`) chỉ đúng khi bỏ luồng tải ra khỏi lịch sử, nếu cả ba điều kiện sau thoả:

- **I1 — Khóa rời nhau:** không thao tác nào của kịch bản chạm vào dải tải. Kiểm tĩnh khi dựng lịch.
- **I2 — Bộ lọc không bao giờ chọn điểm tải:** với mọi SEARCH của thành viên, F(payload tải) = false theo `src/harness/filters.py`. Mọi SEARCH phải có bộ lọc (không có SEARCH không lọc). Kiểm tĩnh khi dựng lịch; vi phạm thì harness từ chối chạy.
  - S4 dùng `category = c` với c ∈ [0, C), nên thoả I2. S2 và S6 không có SEARCH.
- **I3 — Không rò rỉ:** nếu một kết quả đọc của kịch bản chứa id thuộc dải tải, quan sát đó được gắn **VIOLATION-V(c) của P3**: điểm trả về không thoả F (QD-02, QD-09 cho exact; P3 là V(c) ở cả hai profile Qdrant). Quan sát này phải qua quy trình điều tra Phase 3 Task 3.5. Nó **không** được quy thành lỗi provenance P6, và run **không** bị loại.

Trong điều kiện I1–I3, thao tác tải chỉ tác động đến khóa của kịch bản qua **thời điểm** áp dụng (thứ tự WAL), không qua trạng thái. Đây chính là cơ chế cần tạo ra.

#### S11-LOAD.6. Pilot và điều kiện thao tác thành công (manipulation check)

- **Thước đo thao tác:** L = `resp − inv` của các điểm canh trong lúc kịch bản chạy, tức thời gian chờ để hàng đợi phía trước được áp dụng. Báo cáo trung vị và p95 cho mỗi run.
- **Lưới pilot:** B ∈ {500, 2.000, 5.000} điểm; M ∈ {1, 4, 16} lô. Chạy theo thứ tự tải tăng dần (B × M), mỗi điểm lưới tối đa 3 seed, chỉ trên S2 NOWAIT.
- **Dải mục tiêu (đăng ký trước):** trung vị L ∈ [200 ms, 2 s] **và** p95 L < 5 s, tức một nửa `client_timeout` 10 s của Qdrant. Điều kiện thứ hai giữ cho thao tác `wait=true` của profile WAIT ít bị INDET.
- **Quy tắc chọn:** chọn điểm lưới có B × M nhỏ nhất mà cả 3 seed đều nằm trong dải mục tiêu. Ghi (B, M) vào `DECISION_LOG` **trước** run mô tả đầu tiên. Sau đó không đổi.
- **Không chọn theo kết quả:** việc chọn (B, M) chỉ được dựa vào L, **không** dựa vào số bất thường hay số vi phạm.
- **Nếu không điểm lưới nào đạt:** ghi "thao tác thất bại". S11-LOAD dừng ở đó, và C2 trên dữ liệu thật giữ mức S1. Không mở rộng lưới sau khi đã thấy số bất thường.
- **Kiểm thao tác cho từng run mô tả:** run có trung vị L < 200 ms được gắn `under_loaded` và báo cáo riêng, không loại bỏ.

#### S11-LOAD.7. Kết quả mong đợi (đăng ký trước)

| Mã | Ô | Mong đợi | Nếu sai |
|---|---|---|---|
| L1 | Mọi ô | 0 VIOLATION-*, 0 HISTORY-INCONSISTENT, 0 rò rỉ I3 | Điều tra theo Task 3.5: tái hiện, đối chiếu hợp đồng, loại trừ lỗi adapter |
| L2 | NOWAIT, S2 và S4, run không `under_loaded` | Số quan sát có `permitted_anomaly = true` **> 0** ở ít nhất 4/5 seed mỗi ô. Dạng mong đợi: S2 thấy phiên bản cũ (P0, P7a là NG); S4 thấy khóa đã xoá hoặc metadata trước khi ra khỏi bộ lọc (P5 là NG, `specs/04` S4) | Báo cáo đúng như vậy. Thao tác tạo độ trễ thành công nhưng các phép đọc không rơi vào cửa sổ trễ: đây là giới hạn của thiết kế lịch, không phải bằng chứng Qdrant mạnh hơn hợp đồng |
| L3 | WAIT, mọi thành viên | `permitted_anomaly = true` chỉ được xuất hiện ở quan sát mà thao tác ghi bị thiếu là ACK do `wait_timeout` (QD-13). Ngoài trường hợp đó phải bằng 0 | Nếu có ở quan sát khác thì đó là lỗi checker hoặc lỗi adapter, vì với thao tác OK thì bất thường như vậy không được phép |
| L4 | NOWAIT | P7b (chỉ S2, một người ghi): 0 lần đọc lùi phiên bản. Nhãn R, suy ra từ QD-ORD | VIOLATION-R; điều tra |
| L5 | Mọi ô, pha xả | Mọi GET của pha xả thấy đúng trạng thái danh nghĩa cuối cùng (mọi ACK đã được áp dụng) | **Khám phá:** suy luận này đi qua nhiều khóa (QD-ORD + QD-02), nằm ngoài mô hình theo từng khóa. Ghi là "drain mismatch" để điều tra, không gán nhãn P* |
| L6 | WAIT | P8 PASS. NOWAIT: P8 N/A | Theo D-010 |

#### S11-LOAD.8. Đầu ra và cách báo cáo

- Cho mỗi run:
  - số quan sát theo nhãn;
  - số quan sát có `permitted_anomaly = true`, tách theo thuộc tính bị bỏ qua (P0 / P5 / P7a);
  - L (trung vị, p95);
  - số `wait_timeout`, INDET, request tải lỗi;
  - cờ `under_loaded` / `load_degraded`.
- Cho mỗi ô: trung vị và khoảng (min–max) qua 5 seed. **Không** có kiểm định giả thuyết, vì đây là phần mô tả (`reports/04` RQ2: run thật chỉ để kiểm tính hợp lý).
- **B3:** khi B3 đã được cài, chạy nó trên cùng các lịch sử và báo số quan sát mà B3 gắn lỗi, kèm hiệu số so với phương pháp đầy đủ. Lấy 20 bất đồng mỗi ô để hai người thẩm tra độc lập, báo Cohen's κ (`reports/P2-12` E3). Trước khi có B3, chỉ báo cáo số `permitted_anomaly`.
- **Không được viết:**
  - "Qdrant trả dữ liệu cũ với tần suất x %": tần suất phụ thuộc vào (B, M);
  - "phương pháp giảm x % báo động giả" như một ước lượng tổng quát: chỉ đúng với lịch sử thật đã chạy.
- **Được viết:** "Dưới tải (B, M) trên Qdrant 1.19.2 đơn nút, `wait=false` cho n đọc cũ đúng như hợp đồng cho phép. Checker không gán vi phạm cho đọc cũ nào; B3 gán m."

#### S11-LOAD.9. Đe doạ hiệu lực

- **Mức tải do harness chọn:** đã xử lý bằng §S11-LOAD.6 (chọn theo L, không theo kết quả) và §S11-LOAD.8 (giới hạn cách phát biểu).
- **Tranh chấp CPU:** luồng tải, optimizer (S4 có `indexing_threshold` thấp, D-013) và các client harness cùng chạy trên một máy, nên thời gian có nhiễu. Độ đúng của phán quyết không bị ảnh hưởng, vì checker chỉ dùng `monotonic_ns` trên một host ([A-CLK]), nhưng L bị ảnh hưởng. Ghi `segments_count`, `optimizer_status` và số chu kỳ tải vào manifest.
- **Cô lập:** cả lập luận I1–I3 lẫn mô hình theo từng khóa giả định rằng thao tác trên khóa khác chỉ ảnh hưởng đến thời điểm, không ảnh hưởng trạng thái. Nếu giả định này sai thì đó là lỗi DBMS, và I3 cùng L5 sẽ bắt được.
- **Không cài lỗi:** S11-LOAD không tiêm lỗi. Độ nhạy của checker đo ở E2 (đột biến), không đo ở đây.

#### S11-LOAD.10. Điều kiện tiên quyết trước run mô tả đầu tiên

1. **`permitted_anomaly` cho SEARCH.** Checker 0.1.0 chỉ tính cờ này cho GET (`classify.py` `check_get`). Cần bổ sung cho SEARCH:
   - Định nghĩa: một quan sát SEARCH có `permitted_anomaly = true` khi nó đạt dưới hợp đồng của run, nhưng **không** đạt dưới hợp đồng tham chiếu `sync_linearizable` có ACK coi như OK (cùng phép dựng như B3, `specs/06`).
   - Cụ thể, phải có ít nhất một trong hai điều sau:
     - (a) trạng thái quan sát được của một khóa trong kết quả nằm ngoài 𝒮_adm tham chiếu của khóa đó, hoặc nằm ngoài PossElig tham chiếu;
     - (b) với mode exact: có khóa thuộc MustIn tham chiếu bị thiếu, hoặc |R| < n_min tham chiếu.
   - Nếu không bổ sung, S4 sẽ đếm thiếu số bất thường được phép (chỉ GET được tính), và L2 / B3 bị lệch.
   - Định nghĩa này áp dụng cho checker và cho cả hai reference model (QA-007).
2. **Pha xả và CTRL `DRAIN`** trong adapter Qdrant; ghi `load.jsonl`; các cờ `under_loaded` / `load_degraded` trong manifest.
3. **Kiểm tĩnh I1–I2** khi dựng lịch, và nhãn rò rỉ I3 trong checker.
4. Test integration: một run S11L-S2 rất ngắn, ở cả hai profile, đạt L1. **Không** assert số bất thường, vì số đó phụ thuộc thời gian.

### S12 — Đối chứng âm cho ANN
- **Thao tác:** dữ liệu tĩnh, yên tĩnh. Mode ann với `ef_search` / `hnsw_ef` rất thấp (chọn trong pilot sao cho recall < 0,5), K = 10.
- **Mong đợi:** phương pháp đầy đủ cho **0** vi phạm và nhiều ANN-MISS. B1 báo vi phạm ở mọi truy vấn có bỏ sót. Đây là phép kiểm bác bỏ H1a/H2.

### S13 — Đối chứng dương bằng lỗi thật đã biết (Qdrant 1.19.2 so với 1.20.2)

| Lỗi | Mô tả trong release notes | Cách kích hoạt (**NOT VERIFIED** — M1 phải xác nhận từ issue/PR trên GitHub trước Phase 4) | Mong đợi |
|---|---|---|---|
| #11075 | `must_not` bị bỏ qua khi trùng một điều kiện `must` có chỉ mục | Bộ lọc `must: [brand = X]`, `must_not: [brand = X]`, có payload index trên `brand`. Kết quả đúng là **rỗng** | 1.19.2: P3 VIOLATION (nếu tái hiện được). 1.20.2: PASS |
| #11101 | Bộ lọc datetime có micro giây cho kết quả khác nhau khi có và không có payload index | So bộ lọc khoảng trên `created_at` giữa collection có index và collection không có index, với ground truth phía harness | 1.19.2: khác ground truth. 1.20.2: khớp |

- Hai lỗi này được **đăng ký trước là lỗi đã biết** (`DECISION_LOG` D-002). Không được báo cáo là phát hiện mới.
- **Ngày dừng cứng:** nếu đến 20/01/2027 chưa xác nhận được cách kích hoạt, ghi H1c là "không tái hiện được" và dừng.
- Nếu không tái hiện được thì báo cáo đúng là không tái hiện được (H1c).

### S14 — VACUUM chạy đồng thời (PG, khám phá)
- **Thao tác:** workload S3/S4 cộng một vòng lặp `VACUUM` trên bảng có chỉ mục HNSW.
- **Mong đợi:** PASS trên 0.8.7. Lỗi khi đọc (iterative scan trong lúc vacuum, đã sửa trên master nhưng chưa phát hành) được ghi là `FAIL` của phép đọc, không phải vi phạm. Đây là bối cảnh từ CHANGELOG của 0.8.3/0.8.4.
