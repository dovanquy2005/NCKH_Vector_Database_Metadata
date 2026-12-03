# specs/03 — Đặc tả thuộc tính kiểm chứng

- Phiên bản **1.1** (Phase 1, 2026-11-26). Thay thế: Tiến độ v1 Bảng 6 (tr.7) và §3.2 (tr.8).
- Nền hình thức: `specs/01` (𝒮_adm, PossElig, DefElig, MustIn, n_min).
- Nhãn nguồn gốc theo profile: `specs/02` `applicability`. Quy trình phán quyết: `specs/06`.
- Bản 1.1 sửa theo bản phản biện (`reports/07` §H): thêm P0; quy tắc mỗi quan sát chỉ quy cho đúng một thuộc tính (H3); P2-APP theo nhóm nguyên tử (H4); P1a dùng một câu lệnh (H1); số lượng tối thiểu cho P4 (M2); sửa cách viết P1b và P5 (L8).

## Bảng tóm tắt và trạng thái chạy được

"Prototype" là `specs/executable/semantics.py` v1.1. "Phase 2" nghĩa là định nghĩa đã rõ nhưng chỉ kiểm được khi có DBMS thật.

| Mã | Tên | Hàm | Test tối thiểu | Trạng thái |
|---|---|---|---|---|
| W1, W2 | Không trùng khóa; ≤ K | `check_search` | `test_duplicates_and_more_than_k` | prototype |
| W3 | Score khớp khoảng cách tính lại | `check_search` | `test_order_and_score_checks` | prototype |
| W4 | Đúng thứ tự (exact) | `check_search` | `test_order_and_score_checks` | prototype |
| **P0** | Phiên bản chấp nhận được (freshness) | `classify_state_obs`, `check_gets` | `test_stale_read_by_other_client_is_freshness`, `test_new_then_old_inversion` | prototype |
| P1a | Tồn tại nhất quán trong một câu lệnh (PG) | so sánh trực tiếp hai đường đọc | — | Phase 2 |
| P1b | Tồn tại chấp nhận được | `classify_state_obs` | `test_indeterminate_delete`, `test_indet_delete_flip_flop` | prototype |
| P1c | Không biến mất tạm thời khi ghi đè | `classify_state_obs` | `test_torn_read_and_transient_absence` | prototype |
| P2 | Nguyên tử toàn đối tượng (Trường hợp A) | `classify_state_obs` | `test_torn_read_and_transient_absence` | prototype |
| P2-APP | Bất biến nhóm ứng dụng (Trường hợp B) | `group_atomic` + `classify_state_obs` | `test_read_overlapping_second_update`, `ReviewH4GroupAtomicity` | prototype |
| P3 | Soundness của bộ lọc | `check_search` | `test_ann_returning_filtered_out_key_is_a_violation` | prototype |
| P4 | Completeness (exact) | `must_in`, `check_search` | `test_exact_vs_ann_missing_key`, `test_tied_keys_empty_exact_result_violates_cardinality` | prototype |
| P5 | Khả kiến sau xoá / sau khi ra khỏi bộ lọc | `classify_state_obs` | `test_deleted_object_visible_is_p5`, `test_get_after_filter_exit_is_not_a_filter_violation` | prototype |
| P6 | Nguồn gốc giá trị | `decode_vec` | `ReviewM4DecodeByWid` | prototype (giải mã trên vector thật: Phase 2) |
| P7a | Đọc thấy thao tác ghi của chính mình | qua P0 | `test_stale_read_after_ack_is_permitted_anomaly` | prototype |
| P7b | Đọc đơn điệu (một người ghi) | `monotonic_reads` | `test_monotonic_reads` | prototype |
| P8 | Linearizability theo khóa (chỉ thao tác một khóa) | Porcupine v1.3.1 (`tools/p8/`) | lịch sử mô phỏng (300 hợp lệ / 300 đột biến) + 5 đột biến trên lịch sử thật (`reports/P2-04`) | **đưa lại phạm vi** (D-010) |

## Quy tắc quy lỗi — mỗi quan sát chỉ quy cho đúng một thuộc tính (H3)

Khi obs ∉ 𝒮_adm(Q, k), xét **theo thứ tự**, dừng ở điều kiện đầu tiên đúng:

1. 𝒮_adm = ∅ → **HISTORY-INCONSISTENT** (lỗi của lịch sử, không phải của phép đọc).
2. obs = ⊥, và mọi trạng thái chấp nhận được đều ≠ ⊥:
   - có một UPSERT/INSERT chồng lấn Q → **P1c**;
   - ngược lại → **P1b**.
3. obs ≠ ⊥, và mọi trạng thái chấp nhận được đều = ⊥:
   - có một DELETE OK trước Q → **P5**;
   - ngược lại → **P1b**.
4. vid(obs) và mid(obs) đều xuất hiện trong *một số* trạng thái chấp nhận được, nhưng cặp (vid, mid) thì không → **P2** (đọc rách).
5. Còn lại → **P0** (phiên bản cũ hoặc phiên bản chưa thể có).

Nhãn -V hay -R lấy theo dòng của thuộc tính đó trong `specs/02` `applicability`, ứng với profile của Q. Tất cả các trường hợp trên đều có thể tính được bằng `_charge` trong prototype.

---

## W — Tính hợp lệ của kết quả SEARCH

- **W1** — không trùng khóa.
- **W2** — |R| ≤ K.
- **W3** — |score − d(q, v̂)| ≤ τ_score, khi có cả vector lẫn score.
  - Qdrant Cosine trả về độ tương đồng: d = 1 − score.
- **W4** — mode exact: dãy khoảng cách không giảm, sai lệch tối đa τ.
  - Không áp dụng cho pgvector với `iterative_scan = relaxed_order`; MVP không dùng chế độ này.

## P0 — Phiên bản chấp nhận được (freshness) — **mới trong 1.1**

- obs ∈ 𝒮_adm(Q, k), trong đó Must gồm cả Must_read (`specs/01` §5.5).
- Bắt được:
  - đọc cũ sau một thao tác ghi đã hoàn tất;
  - đảo ngược mới → cũ giữa hai phép đọc;
  - giá trị INDET "sống lại" sau khi đã settle.
- Dưới QD-1NODE-NOWAIT, đọc cũ là được phép (NG). Ở đó P0 chỉ còn kiểm thứ tự WAL.

## P1 — Tồn tại

Một khóa **vắng mặt khỏi top-K** không bao giờ là bằng chứng cho P1 (F04).

- **P1b** — Quan sát tồn tại chỉ lấy từ: (i) `GET(k)`; (ii) `SEARCH` exact với bộ lọc `id = k`, K ≥ 1.
  - Vi phạm khi: obs = ⊥ trong khi ⊥ ∉ 𝒮_adm; hoặc obs ≠ ⊥ trong khi 𝒮_adm = {⊥}.
- **P1a** (chỉ PostgreSQL) — Trong **một câu lệnh SQL**, đường (i) và đường (ii) phải cho cùng kết quả tồn tại và cùng (vid, mid). [V] PG-05a: một câu lệnh có một snapshot.
  - Hai câu lệnh riêng ở READ COMMITTED **không** thuộc P1a.
- **P1c** — obs = ⊥ trong khi mọi trạng thái chấp nhận được đều tồn tại và có một thao tác ghi đè chồng lấn Q.
  - PG: [V]. Qdrant: [R] (QD-01b; tài liệu nói upsert là xoá rồi chèn).

## P2 — Nguyên tử toàn đối tượng (Trường hợp A)

- **Tiền điều kiện:** vector và metadata được đọc trong **cùng một phản hồi**. Hai câu SELECT riêng → NOT-OBSERVABLE (N5).
- **Vi phạm** khi vid(obs) và mid(obs) đều chấp nhận được riêng lẻ, nhưng cặp thì không (quy tắc bước 4).

## P2-APP — Bất biến nhóm ứng dụng (Trường hợp B) — **định nghĩa lại trong 1.1** (H4)

- 𝒮_adm^grp là 𝒮_adm tính trên lịch sử trong đó mỗi nhóm `gid` có ≥ 2 thao tác ghi trên cùng khóa được thay bằng **một** thao tác tổng hợp nguyên tử (`group_atomic`).
- **APP-INVARIANT** ⟺ obs ∈ 𝒮_adm \ 𝒮_adm^grp.
- Một thao tác ghi đứng riêng (nhóm có một phần tử) **không bao giờ** kích hoạt nhãn này.
- APP-INVARIANT là quan sát hợp lệ với DBMS, cho thấy rủi ro của thiết kế phía ứng dụng. Nó không bao giờ được tính là lỗi DBMS.

## P3 — Soundness của bộ lọc (cả exact lẫn ann)

- **P3-weak** (chỉ có id): mọi khóa trả về đều PossElig.
- **P3-strong** (có payload): thêm obs ∈ 𝒮_adm và F(meta(mid(obs))).
  - Nếu obs ∉ 𝒮_adm thì quy theo quy tắc ở trên.
- F được đánh giá trên metadata **mà harness biết**, không phải metadata do hệ trả về.
- Tập con bộ lọc chuẩn: `specs/04` §2.2.

## P4 — Completeness (chỉ mode exact)

- MustIn(Q) ⊆ ids(R), **và** |R| ≥ n_min(Q) = min(K, |{y : DefElig(y)}|).
- Hai khóa có khoảng cách lệch trong τ được coi là hòa. Mọi lựa chọn giữa các khóa hòa đều hợp lệ (N2).
- **Mode ann:** thiếu phần tử MustIn → ANN-MISS; |R| < n_min → ANN-SHORTFALL. Cả hai không phải vi phạm.
- **Tiền điều kiện:** với PG, Cổng 0 phải xác nhận exact plan cho **mọi** mẫu câu truy vấn (H5).

## P5 — Khả kiến sau xoá và sau khi ra khỏi bộ lọc

- Gọi U là một DELETE(k), hoặc một UPDATE_META đưa k ra khỏi F, với U OK và U ≺ Q.
- Khi đó U ∈ Must(Q, k). Nếu không còn thao tác ghi nào khác trên k chồng lấn Q, mọi trạng thái chấp nhận được đều là ⊥ (DELETE) hoặc ¬F (UPDATE_META).
- **Vi phạm:**
  - GET thấy khóa còn tồn tại sau DELETE → P5 (quy tắc bước 3);
  - SEARCH lọc theo F trả về khóa → P3.
- GET trả về khóa đã ra khỏi F, kèm metadata **mới**, là đúng (N1). Kèm metadata cũ thì là P0.
- QD-1NODE-NOWAIT với U ở trạng thái ACK: thấy khóa là PASS và gắn `permitted_anomaly` (QD-02-NG).

## P6 — Nguồn gốc giá trị

- `decode_vec` (`specs/07` §4) phải trả về đúng một `wid`, và `m̂.m_wid` phải là một `wid` có thật, được gọi trước `resp(Q)`. m̂ phải khớp meta(m_wid) trên mọi trường nghiệp vụ.
- Kết quả giải mã:
  - không giải mã được → VIOLATION (giá trị bịa);
  - mơ hồ → NOT-OBSERVABLE.
- Các lần retry dùng chung `wid`, nên luôn là **một** ứng viên (M4).

## P7 — Bảo đảm theo phiên (thu hẹp)

- **P7a** — client c đọc k sau thao tác ghi w ≺ Q của chính c.
  - Dưới `sync_linearizable`: đây là hệ quả của P0, báo cáo riêng theo nhãn.
  - Dưới `async_ordered`: NG, chỉ đếm tần suất.
- **P7b** — kịch bản có **một người ghi tuần tự** cho mỗi khóa. Với hai phép đọc Q₁ ≺ Q₂ của cùng client, chỉ số phiên bản quan sát được không giảm.
  - Dưới `sync_linearizable`, P0 với Must_read đã bao hàm P7b. P7b được giữ riêng chủ yếu cho `async_ordered`, nhãn [R].

## P8 — Linearizability theo khóa (đưa lại phạm vi, D-010; `reports/P2-04`)

- **Phạm vi:** các thao tác UPSERT, INSERT, UPDATE_VECTOR, UPDATE_META, DELETE và GET trên **một** khóa, dưới hợp đồng `sync_linearizable`. SEARCH và GET_DUAL bị loại ra.
- **Định nghĩa:** với mỗi khóa, tồn tại một thứ tự tuần tự của các thao tác (bỏ FAIL) sao cho:
  - thứ tự đó tôn trọng ≺;
  - mọi GET trả đúng trạng thái tại điểm của nó;
  - mọi bằng chứng `rowcount` đều đúng;
  - mỗi thao tác INDET hoặc có tác động trước `settle` của nó, hoặc không có tác động.
- **Checker:** Porcupine v1.3.1 với `NondeterministicModel` (`tools/p8/porcupine_check/main.go`). Hết ngân sách → UNKNOWN.
- **Quan hệ với P0:** P8 mạnh hơn P0 với Must suy ra từ phép đọc trước. Trên dữ liệu mô phỏng, P0 bắt được 269/275 lịch sử không tuyến tính hoá được; phần còn lại là loại "bằng chứng đến sau". Một vi phạm P8 mà không đồng thời là vi phạm P0 được báo là P8.

---

## Đối chiếu với Tiến độ v1

| v1 (tr.7) | Bản 1.1 |
|---|---|
| P1 `Exists_GET ⇔ Exists_SEARCH_EXACT ⇔ S_ref ≠ ⊥` | P1a (một câu lệnh, chỉ PG), P1b, P1c. Không suy "không tồn tại" từ top-K |
| P2 {(V₀,M₀),(V₁,M₁)}; (2b) | P2 = đọc rách theo 𝒮_adm; P0 = phiên bản cũ; P2-APP = theo nhóm nguyên tử |
| P3 với 𝒮_window | P3-weak/strong trên 𝒮_adm |
| P4 chỉ so số lượng; hòa xử theo id | MustIn + n_min; dung sai hòa τ |
| P5; Cổng 3 dùng GET | Sửa N1 |
| P6 dựa TAG trong metadata | Giải mã vector + `m_wid`; giải mã theo `wid` |
| P7 nhiều dạng | P7a, P7b |
| P8 | Hoãn |
| — | W, P0 (mới) |
