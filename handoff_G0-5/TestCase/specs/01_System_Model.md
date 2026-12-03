# specs/01 — Mô hình hệ thống, lịch sử thực thi và tập trạng thái chấp nhận được

- Phiên bản đặc tả: **1.1 (Phase 1, 2026-11-26)** · Trạng thái: PROPOSED → đóng băng tại G4.
- Thay thế: Tiến độ v1 §2.1–2.3 (tr.4–6) và ký hiệu 𝒮_window (tr.7) chưa được định nghĩa.
- Giải quyết: F04, F06, F07, N1, N3 (`reports/01`); C1, H1, H2, M1, M4, M6, L6, L8 của bản phản biện (`reports/07` §H).
- Nguyên mẫu chạy được: `specs/executable/semantics.py` v1.1, kiểm bằng `test_minimal_histories.py` (29 test). Trong đó có một test vi sai so DFS với phép liệt kê trực tiếp từ định nghĩa §5 trên 800 lịch sử ngẫu nhiên.

Quy ước: "phải" là bắt buộc; [V], [V(c)], [R], [CODE], [NG], [A] là nhãn nguồn gốc (`specs/02`).

---

## 1. Đối tượng và trạng thái

- Không gian khóa 𝒦 ⊂ ℕ (uint64), hữu hạn và khai báo trước cho mỗi run.
- Mỗi **lần ghi logic** w có một định danh `wid(w)` do harness cấp, **duy nhất trong run**.
  - Các lần **thử lại** (retry) của cùng một lần ghi logic có `retry_of` trỏ về thao tác gốc và **dùng chung `wid`** với nó. Vì vậy chúng mang cùng giá trị và lặp lại không đổi kết quả (M4).
- Giá trị do harness sinh **tất định** theo `wid`:
  - `vec(w) = V(seed, key, wid)`, kiểu float32^d (`specs/07` §2);
  - `meta(w)` = các trường nghiệp vụ (`specs/04` §2) cộng trường harness `m_wid = wid(w)`.
- **Trạng thái của một khóa** là ⊥ hoặc một cặp `(vid, mid)`, trong đó `vid` và `mid` là `wid` của các lần ghi đã tạo ra vector và metadata hiện tại. Phiên bản vector và metadata là **riêng biệt** (N3).

## 2. Thao tác

| Loại | Tác động f_w lên khóa k | PostgreSQL | Qdrant |
|---|---|---|---|
| `UPSERT` | S(k) := (w, w) | `INSERT … ON CONFLICT (id) DO UPDATE` | `upsert` |
| `INSERT` | nếu S(k) = ⊥ thì S(k) := (w, w); ngược lại không đổi | `INSERT` (trùng khóa → 23505 → FAIL) | `upsert` với `update_mode = insert_only` |
| `UPDATE_VECTOR` | nếu S(k) = (v, m) thì (w, m); nếu ⊥ thì không đổi | `UPDATE … SET embedding` | `update_vectors` |
| `UPDATE_META` | nếu S(k) = (v, m) thì (v, w); nếu ⊥ thì không đổi | `UPDATE … SET <các cột metadata>` | **`overwrite_payload`** (không phải `set_payload`, vì lệnh đó trộn payload) |
| `DELETE` | S(k) := ⊥ | `DELETE` | `delete` (points selector) |
| `GET` | đọc | `SELECT … WHERE id = k` | `retrieve` với `with_vector`, `with_payload` |
| `SEARCH(q, F, K, mode)` | đọc nhiều khóa | `specs/06` §5 | `query` / `search` |

**Tiền điều kiện chỉ được suy ra từ bằng chứng**, không bao giờ từ riêng loại thao tác (C1):
- `rowcount = 1` với INSERT nghĩa là khóa đang ⊥; với UPDATE_* hoặc DELETE nghĩa là khóa đang tồn tại.
- `rowcount = 0` với INSERT nghĩa là khóa đang tồn tại và không có tác động; với UPDATE_* hoặc DELETE nghĩa là khóa đang ⊥ và không có tác động.
- PostgreSQL trả `rowcount` cho mọi lệnh ghi.
- Qdrant không trả `rowcount`. Ngữ nghĩa của `insert_only` khi point đã tồn tại là **NOT VERIFIED** (claim QD-12). Vì vậy mô hình dùng tác động không có tiền điều kiện ghi ở bảng trên, và kịch bản lõi trên Qdrant **không dùng INSERT** (`specs/04` §3).

Thao tác ghi kiểu UPSERT hoặc INSERT thay **cả** vector lẫn metadata trong một tác động: đây là đơn vị nguyên tử mà P2 kiểm (Trường hợp A). Trường hợp B gồm `UPDATE_VECTOR` và `UPDATE_META` cùng `gid` (nhóm ứng dụng). Hai thao tác này không nguyên tử theo bất kỳ hợp đồng DBMS nào.

## 3. Bản ghi lịch sử và trạng thái thao tác

Lược đồ đầy đủ ở `specs/06` §1. Các trường dùng cho ngữ nghĩa: `client`, `type`, `key`, `wid`, `gid`, `retry_of`, `inv`, `resp` (đồng hồ đơn điệu), `status`, `opid`, `shard`, `rowcount`, `settle`, `output`.

| `status` | Ý nghĩa | PostgreSQL | Qdrant |
|---|---|---|---|
| `OK` | đã áp dụng trước `resp` | COMMIT thành công | `completed` với `wait = true` |
| `ACK` | đã nhận và sẽ áp dụng theo thứ tự WAL, chưa chắc đã áp dụng | — | `acknowledged` với `wait = false`; `wait_timeout` kèm `operation_id` (QD-13, **đã quan sát** ở smoke A4, `reports/P2-01`) |
| `FAIL` | chắc chắn không áp dụng | lỗi kèm rollback: 40001, 40P01, 23505, lỗi dữ liệu đầu vào | lỗi 4xx kiểm tra dữ liệu đầu vào |
| `INDET` | không biết đã áp dụng hay chưa | timeout phía client, mất kết nối | timeout, mất kết nối, lỗi WCF, lỗi 5xx, `wait_timeout` không có `operation_id` |

**Thời điểm ổn định `settle` cho thao tác INDET (H2).** Đây là thời điểm mà từ đó thao tác chắc chắn **không thể còn** có tác động. Harness ghi lại khi xác định được:
- **PostgreSQL:** sau khi client timeout, một kết nối điều khiển gọi `pg_terminate_backend(pid)` lên backend đã ghi nhận của client, rồi thăm `pg_stat_activity` cho đến khi `pid` biến mất. `settle` là thời điểm quan sát được việc đó. Nếu lệnh đã commit trước đó thì tác động nằm trước `settle`; nếu chưa thì sẽ không bao giờ có tác động.
- **Qdrant:** không có cơ chế tương đương. INDET không có `operation_id` thì **không** có `settle`. Do đó kịch bản lõi trên Qdrant dùng `client_timeout` lớn, để INDET hiếm khi xảy ra (`specs/04` §3).

**Giả định [A-ACK] (M6)** — đã được củng cố bằng smoke A5 (`reports/P2-01`). Một thao tác ACK được xử lý xong theo thứ tự WAL: hoặc có tác động, hoặc là no-op. Tài liệu Qdrant nói một yêu cầu `wait = false` "có thể thất bại về sau". Harness loại trừ các nguyên nhân thất bại đã biết: đúng số chiều, đúng kiểu payload, collection đã tồn tại, không bật strict mode. Cổng 0 (`specs/06`) kiểm tra các điều kiện này.

**Giả định [A-CLK].** Mọi client chạy trên **cùng một máy** và dùng chung một đồng hồ đơn điệu toàn hệ thống. Nếu không thoả, mọi kiểm tra phụ thuộc thứ tự thời gian thực trả NOT-OBSERVABLE.

## 4. Hai quan hệ giữa các thao tác ghi trên cùng một khóa

- **Thứ tự thời gian thực:** e₁ ≺ e₂ ⟺ resp(e₁) < inv(e₂).
- **Cạnh ép buộc** w₁ ⇒f w₂ ("nếu w₂ có tác động thì w₁ đã có tác động trước nó"):
  1. `status(w₁) = OK` và w₁ ≺ w₂; hoặc
  2. hợp đồng có `wal_ordered` (QD-ORD), hai thao tác cùng shard, `opid(w₁) < opid(w₂)`, và w₁ ∈ {OK, ACK}.
- **Cạnh thứ tự** w₁ →o w₂ ("nếu cả hai đều có tác động thì w₁ trước"): mọi cạnh ép buộc, **cộng** các cặp có `status(w₁) = INDET`, `settle(w₁)` đã biết, và `settle(w₁) < inv(w₂)`.
  - Cạnh thứ tự **không** kéo w₁ vào tập tác động (H2).
- INDET hoặc ACK không có `opid` và không có `settle` thì không sinh cạnh nào: tác động của nó có thể ở bất kỳ đâu sau `inv`, hoặc không bao giờ xảy ra.

## 5. Tập trạng thái chấp nhận được 𝒮_adm

Cho phép đọc Q và khóa k. W_k là tập thao tác ghi không FAIL trên khóa k.

### 5.1. Must và May
- **Must(Q, k)** = { w ∈ W_k : status(w) = OK ∧ w ≺ Q } ∪ **Must_read(Q, k)** (§5.5).
- **May(Q, k)** = { w ∈ W_k : inv(w) < resp(Q) }.

### 5.2. Tập tác động và trình tự
Một tập tác động D thoả:
1. Must ⊆ D ⊆ May;
2. D đóng xuống theo ⇒f: nếu w₂ ∈ D và w₁ ⇒f w₂ thì w₁ ∈ D. Hệ quả: nếu w₁ ∉ May thì không thao tác nào đứng sau w₁ theo ⇒f có thể thuộc D.

Một **trình tự** σ là một mở rộng tuyến tính của →o trên D sao cho mọi tiền điều kiện (§2) đúng khi áp dụng lần lượt từ S₀(k).

### 5.3. Định nghĩa
> 𝒮_adm(Q, k) = { apply(σ, S₀(k)) : σ là trình tự hợp lệ trên một tập tác động D nào đó }.

### 5.4. Tính chất
- **(a) Điều kiện cần (sound)** dưới `sync_linearizable`: một quan sát ∉ 𝒮_adm thì không tồn tại thứ tự tuần tự hoá nào thoả hợp đồng.
  - Đây là suy diễn từ các claim [V] (snapshot theo câu lệnh, khả kiến sau COMMIT; PG-01, PG-02), **không** phải câu chữ của nhà cung cấp.
- **(b) Theo khóa:** các thao tác ghi trên khóa khác nhau thì giao hoán.
- **(c) Đơn điệu theo bằng chứng:** thêm `opid`, `rowcount` hay `settle` chỉ có thể thu hẹp 𝒮_adm.
- **(d) 𝒮_adm = ∅** nghĩa là chính **lịch sử** mâu thuẫn: một xác nhận ghi trái với mô hình, hoặc tiền điều kiện sai. Phán **HISTORY-INCONSISTENT**, không quy cho thuộc tính của phép đọc (L6).
- **(e) Độ phức tạp:**
  - DFS được nhớ đệm theo (các thao tác còn lại, các force-predecessor bị loại, trạng thái), nên chi phí tăng theo số thao tác *chưa có thứ tự*, không theo độ dài lịch sử.
  - Harness giới hạn `max_inflight_per_key` và ghi `settle`.
  - Hết ngân sách → UNKNOWN.

### 5.5. Must suy ra từ phép đọc trước (M1)
Dưới `sync_linearizable`:
- Nếu một phép đọc R đã hoàn tất, R ≺ Q, cùng khóa, và quan sát của R (đã PASS / PASS-COND / APP-INVARIANT) **chỉ** tạo ra được khi w thuộc D, thì w ∈ Must_read(Q, k).
- Cách tính: w được coi là bị ép khi cấm w thì quan sát của R không còn đạt được.
- Quy tắc này bắt được:
  - đảo ngược mới → cũ giữa hai phép đọc;
  - thao tác INDET "lật": một phép đọc thấy nó đã có tác động, phép đọc sau lại thấy nó chưa có.
- Hàm chạy được: `check_gets`.
- Không áp dụng cho `async_ordered`: ở đó, tính đơn điệu giữa các client là kỳ vọng [R] (P7b).

### 5.6. Phản ví dụ tối thiểu cho (2b) của v1 (F07)
Trạng thái đầu (V₀, M₀). w₁ = UPDATE_VECTOR, OK trong [1, 2]; w₂ = UPDATE_META, OK trong [3, 4].
- Phép đọc trong [5, 6]: 𝒮_adm = {(V₁, M₁)}. Thấy (V₀, M₁) là VIOLATION.
- Phép đọc trong [2,5; 3,5]: 𝒮_adm = {(V₁, M₀), (V₁, M₁)}.
  - (V₀, M₁) là VIOLATION.
  - (V₁, M₀) là APP-INVARIANT, không quy lỗi DBMS.
- Nếu w₁ là INDET: thấy (V₀, M₁) là PASS.

## 6. Ngữ nghĩa phép đọc

### 6.1. GET(k)
obs là ⊥ hoặc (`decode_vec(v̂)`, `m̂.m_wid`). Quy tắc giải mã ở `specs/07` §4.

### 6.2. SEARCH(q, F, K, mode)
Với từng khóa y:
- `elig(s)` ⟺ s ≠ ⊥ ∧ F(meta(mid(s))), trong đó metadata là metadata **harness biết** cho lần ghi `mid`, không phải metadata do hệ trả về;
- `dist(s)` = d(q, vec(vid(s))), tính phía client;
- PossElig(y) ⟺ ∃ s ∈ 𝒮_adm(Q, y) : elig(s);
- DefElig(y) ⟺ 𝒮_adm(Q, y) ≠ ∅ ∧ ∀ s : elig(s);
- D_min(y) = min{ dist(s) : elig(s) }; D_max(y) = max{ dist(s) } (dùng khi DefElig(y));
- MustIn(Q) = { y : DefElig(y) ∧ |{ z ≠ y : PossElig(z) ∧ D_min(z) ≤ D_max(y) + τ }| < K };
- **Số lượng tối thiểu:** n_min(Q) = min(K, |{ y : DefElig(y) }|).
  - MustIn có thể rỗng khi có hòa ở biên. Quy tắc số lượng vẫn bắt được một kết quả rỗng sai (M2).

**Cửa sổ yên tĩnh (sửa ngày 2026-11-26, QA-001):** một phép đọc Q nằm trong cửa sổ yên tĩnh khi mọi 𝒮_adm(Q, y) đều **đơn phần tử**. Đây là điều kiện được kiểm trực tiếp (trường `recall_comparable` của checker).
- Bản 1.1 viết rằng "không có thao tác ghi chồng lấn Q và mọi thao tác ghi trước Q đều OK/FAIL/INDET đã settle" thì suy ra điều này. **Suy luận đó sai.**
  - Hai thao tác ghi OK trên cùng một khóa, chồng lấn *nhau*, đều xong trước Q, vẫn cho hai trạng thái chấp nhận được.
  - Một thao tác INDET đã settle nhưng không bị ép bởi phép đọc nào vẫn là "có thể có tác động".
- Chỉ khi điều kiện đơn phần tử thoả, MustIn ∪ {phần tử hòa ở biên} mới là top-K chính xác, và recall mới được tính (`specs/06` §5).

### 6.3. Tính bất đối xứng của ANN — giả thuyết thiết kế của C2
Thuật toán xấp xỉ chỉ có thể **bỏ sót** khóa. Nó không làm xuất hiện trạng thái không chấp nhận được, hay một khóa không thoả F. Do đó:
- soundness (W, P0–P3, P5, P6) được phán **tất định** ở cả hai mode;
- completeness (P4) chỉ là yêu cầu ở mode exact;
- ở mode ann, phần thiếu là **ANN-MISS / ANN-SHORTFALL**.

RQ1 và RQ2 kiểm định giả thuyết này.

## 7. Hồ sơ hợp đồng

| Mã | Must | Cạnh | Đọc | Dùng cho |
|---|---|---|---|---|
| `sync_linearizable` | OK đã hoàn tất trước Q, cộng Must_read | ⇒f thời gian thực; →o từ INDET đã settle | trạng thái tại một điểm trong [inv, resp] | PG autocommit (RC / RR / SER); Qdrant 1 nút, `wait = true` |
| `async_ordered` | OK (nếu có) | ⇒f thời gian thực + `opid`; →o từ INDET đã settle | trạng thái đã áp dụng hiện tại | Qdrant 1 nút, `wait = false` |

- **P1a (cùng snapshot) chỉ dùng một câu lệnh SQL**, ví dụ một `SELECT` gồm hai CTE: đọc theo id và tìm kiếm exact với `id = k`. Một câu lệnh có một snapshot (PG-02), nên **không cần** hồ sơ `txn_snapshot`.
- `txn_snapshot` (giao dịch RR nhiều câu lệnh) bị **loại khỏi phạm vi** (H1, quyết định D-006). Nếu sau này dùng lại:
  - cửa sổ đọc là [inv, resp] của câu lệnh đầu tiên **lấy snapshot**, không tính `SET` / `SHOW` / `LOCK`;
  - harness phải mở giao dịch bằng `SELECT pg_current_snapshot()` để cố định điểm đó.

## 8. Ngoài phạm vi

- Nhiều shard, bản sao, chia cắt mạng, crash và phục hồi (R1–R3).
- Snapshot chung cho toàn bộ tập kết quả của một SEARCH nhiều khóa, và atomicity nhiều khóa (S7 đã hoãn).
- Trường nullable; giao dịch nhiều câu lệnh (`txn_snapshot`).
- Linearizability đầy đủ giữa các phép đọc (P8). §5.5 chỉ là một phần tăng cường có tính sound.
