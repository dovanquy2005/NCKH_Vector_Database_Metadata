# specs/06 — Đặc tả oracle, bộ phân loại, reference model và baseline

- Phiên bản **1.1** (Phase 1, 2026-11-26). Sửa theo bản phản biện (`reports/07` §H): H3, H5, M3, M7, L3, L5, L6, L7, L8.
- Thay thế Tiến độ v1: §2.3 Bảng 5 (vết 16 trường), §3.1 Bảng 7 (cây 5 cổng), §7 (oracle, 7 nhãn, truy vết 8 trường).
- Sửa các lỗi N1, N2, F05; giữ tinh thần "tách lỗi lọc khỏi đọc trễ hợp lệ và sai số ANN" của v1.

## 1. Lược đồ bản ghi lịch sử (JSONL, một dòng cho mỗi thao tác)

Rút gọn từ lược đồ 16 trường của v1. **Không gọi lược đồ này là đóng góp** (D-003). Chỉ giữ các trường mà ngữ nghĩa ở `specs/01` cần, cộng các trường dùng để tái lập.

| Trường | Kiểu | Bắt buộc | Nguồn trong v1 / ghi chú |
|---|---|---|---|
| `run_id` | string (UUID) | có | Experiment_ID |
| `config_hash` | string (SHA-256 của manifest) | có | Database_Config_ID; manifest gồm image digest, `specs/02` profile và tham số workload |
| `seed` | uint64 | có | Workload_Seed |
| `scenario_id` | string (S1…S14) | có | mới |
| `contract_id` | enum của `specs/02` | có | mới, thay Consistency_Level |
| `op_id` | uint64, đơn điệu trong run | có | Operation_ID |
| `client_id` | int | có | Client_ID |
| `session_id` | string | có | Session_ID (PG: backend pid + txid; Qdrant: id kết nối) |
| `type` | enum (`specs/01` §2, cộng `GET_DUAL` cho P1a và `SEARCH` cho cả hai mode — mode ghi trong `inputs.mode`) | có | Operation_Type |
| `key` | int64 hoặc null | có | Object_ID |
| `wid`, `gid` | int hoặc null | với thao tác ghi | mới (phiên bản vector/metadata, `specs/01` §1) |
| `inv_ns`, `resp_ns` | int64, đồng hồ đơn điệu | có | Invoke_TS, Response_TS |
| `status` | `OK` / `ACK` / `FAIL` / `INDET` | có | Operation_Status (thêm ACK) |
| `error` | {code, message} hoặc null | có | mới; SQLSTATE hoặc mã HTTP/gRPC |
| `opid` | int hoặc null | Qdrant | Write_Acknowledgement.operation_id; ghi cả khi `wait_timeout` (QD-13) |
| `collection`, `shard` | string, int | Qdrant | mới: `opid` chỉ so được trong cùng một shard (L7) |
| `settle_ns` | int64 hoặc null | thao tác INDET | mới: thời điểm ổn định (`specs/01` §3, H2) |
| `retry_of` | op_id hoặc null | khi thử lại | mới: các lần thử lại dùng chung `wid` (M4) |
| `backend_pid` | int hoặc null | PG | mới: dùng để tính `settle` |
| `rowcount` | int hoặc null | PG ghi | mới (thu hẹp 𝒮_adm, `specs/01` §5.4c) |
| `inputs` | JSON: `{vec_sha256, meta, query_sha256, query_seq, query_wid, id_filter, filter, k, mode, ef_search, initial_load, phase, variant, client_timeout, settle_delay}` (chỉ các khóa có liên quan) | có | Inputs; vector được tái tạo từ seed qua `wid` / `query_seq`, nên chỉ lưu hash. Cài đặt: `src/harness/tracing.py` (`SCHEMA`, `validate_record`) |
| `outputs` | JSON: `[{id, score, vec_b64?, payload?}]` hoặc `{found, vec_b64, payload}` | với phép đọc | Outputs, giữ nguyên dạng thô |
| `plan` | text hoặc null | PG exact | mới: `EXPLAIN (FORMAT JSON)` cho phép đọc kiểm tra (lấy mẫu) |
| `txn_id` | string hoặc null | PG-TXN-RR | mới: gom các câu lệnh trong cùng giao dịch |

Bỏ **Observed_Version** của v1: phiên bản quan sát là **kết quả suy ra** của checker, không phải dữ liệu thô, nên được ghi vào file phán quyết thay vì vào lịch sử.

## 2. Quy trình phán quyết (thay cây 5 cổng của v1)

Các cổng được áp dụng cho mỗi phép đọc Q và **cho từng thuộc tính** (§4 ghi một dòng cho mỗi cặp phép đọc–thuộc tính). Trong phạm vi một thuộc tính, cổng đầu tiên thất bại quyết định phán quyết. Cổng 0 thất bại thì mọi thuộc tính của Q nhận NOT-OBSERVABLE. Mọi phán quyết đều kèm **lý do** và **bằng chứng tối thiểu** (§4).

| Cổng | Kiểm tra | Phán quyết khi thất bại | Thay thế cổng nào của v1 |
|---|---|---|---|
| **0. Tiền điều kiện** | (a) Bản ghi có đủ các trường bắt buộc. (b) Profile hợp đồng khớp với cấu hình đã ghi. (c) **PG exact, bắt buộc** (H5): mọi phép đọc exact chạy trên **kết nối exact riêng**, có `SET enable_indexscan = off` ở mức **phiên** (`SET LOCAL` ngoài giao dịch không có tác dụng). `EXPLAIN` được chạy cho **mọi** mẫu câu truy vấn khác nhau ở đầu run, cộng trên mẫu ngẫu nhiên; nếu plan nào dùng hnsw/ivfflat thì phép đọc đó NOT-OBSERVABLE. (d) [A-CLK]. (e) [A-ACK]: dữ liệu đầu vào đã được harness kiểm (số chiều, kiểu payload, collection tồn tại) | NOT-OBSERVABLE hoặc N/A | Mới |
| **1. Hợp lệ** (W) | W1, W2, W3, W4 (`specs/03`) | VIOLATION | Mới |
| **2. Nguồn gốc** (P6) | Giải mã vector và metadata của từng phần tử | VIOLATION (giá trị bịa) hoặc NOT-OBSERVABLE (mơ hồ) | Một phần Cổng 3 của v1 |
| **3. Chấp nhận được, theo từng khóa** (P0, P1b, P1c, P2, P3, P5) | Với GET: obs ∈ 𝒮_adm, kể cả Must_read. Với SEARCH: mọi khóa trả về đều PossElig; obs ∈ 𝒮_adm và F(obs) khi có payload. 𝒮_adm = ∅ → HISTORY-INCONSISTENT | VIOLATION, quy cho **đúng một** thuộc tính theo quy tắc ở `specs/03` | Cổng 1–3 của v1, **sửa N1**: dùng 𝒮_adm thay cho "GET trả về x" |
| **4. Completeness** (P4) | MustIn ⊆ ids(R) và \|R\| ≥ n_min | Mode exact → VIOLATION. Mode ann → **ANN-MISS** / **ANN-SHORTFALL** | Cổng 4 của v1, **sửa F05, N2** |
| **5. Giữa các phép đọc** (P1a, P7b) | Cùng snapshot thì kết quả phải giống nhau; đọc đơn điệu | VIOLATION | Mới (Cổng 5 Jaccard của v1 chuyển sang chỉ số, §5) |
| **6. Ứng dụng** (P2-APP) | obs ∈ 𝒮_adm^grp (mỗi nhóm `gid` coi như một thao tác nguyên tử, H4) | APP-INVARIANT | VIOLATION-APP của v1 |
| — | Qua hết các cổng | PASS, hoặc PASS-COND nếu chỉ chấp nhận được khi giả sử một thao tác INDET đã có tác động | INDETERMINATE của v1 (đổi nghĩa, §3) |

**Ngân sách:** nếu việc tính 𝒮_adm vượt ngân sách (số bước DFS, cấu hình trong manifest) → **UNKNOWN**, kèm kích thước |May \ Must|.

## 3. Phân loại phán quyết

| Nhãn | Nghĩa | Tính là "quyết định được"? | Nhãn v1 tương ứng |
|---|---|---|---|
| PASS | Mọi kiểm tra đều đạt mà không cần giả định gì về thao tác INDET | có | PASS |
| PASS-COND | Chỉ đạt nếu giả sử ≥ 1 thao tác INDET đã có tác động. Không phải vi phạm. Báo cáo riêng để minh bạch | có | INDETERMINATE (một phần) |
| VIOLATION-V | Vi phạm một claim có nhãn V hoặc V(c) mà mọi điều kiện cấu hình đều thoả | có | VIOLATION-V |
| VIOLATION-R | Vi phạm một kỳ vọng có nhãn R hoặc CODE | có | VIOLATION-R |
| APP-INVARIANT | Hợp lệ với DBMS, nhưng phá bất biến nhóm của ứng dụng | có (tính riêng, không phải lỗi DBMS) | VIOLATION-APP |
| ANN-MISS / ANN-SHORTFALL | Bỏ sót do xấp xỉ ở mode ann | không áp dụng (là chỉ số recall) | trước gộp trong Cổng 4 |
| NOT-OBSERVABLE | Thiếu kênh quan sát, giải mã mơ hồ, hoặc giả định [A] không đúng | không | NOT-OBSERVABLE |
| UNKNOWN | Hết ngân sách của checker | không | UNKNOWN |
| HISTORY-INCONSISTENT | 𝒮_adm = ∅: một xác nhận ghi mâu thuẫn với mô hình hoặc với các xác nhận khác. Điều tra adapter và mô hình trước; **không** quy cho thuộc tính của phép đọc (L6) | không, báo cáo riêng | — (mới) |
| N/A | Thuộc tính không áp dụng cho profile này | không, loại khỏi mẫu số | N/A |

Một bất thường mà hợp đồng cho phép (nhãn NG, ví dụ đọc cũ sau ACK) được phán là PASS và gắn cờ `permitted_anomaly = true`. RQ2 đếm các cờ này.

**Định nghĩa vận hành (M3):** `permitted_anomaly` ⟺ obs ∈ 𝒮_adm(Q, k; hợp đồng của Q) **và** obs ∉ 𝒮_adm(Q, k; `sync_linearizable`, coi ACK như OK). Hàm chạy được: `classify_state_obs`.

**Quy tắc quy lỗi:** VIOLATION được tách thành -V hoặc -R theo nhãn của claim tương ứng trong `specs/02` `applicability` cho đúng (thuộc tính, profile). Một vi phạm VIOLATION-V **chỉ** được báo cáo ra ngoài sau quy trình điều tra ở Phase 3 Task 3.5.

## 4. Bản ghi phán quyết (thay "truy vết 8 trường" của v1)

Ghi một dòng JSONL cho mỗi (phép đọc, thuộc tính):

`verdict_id`, `run_id`, `config_hash`, `op_id` của Q, `property`, `contract_id`, `claim_ids`, `label`, `reason` (văn bản), `evidence_ops` (danh sách op_id của tập ghi tối thiểu tạo nên Must/May), `admissible_states` (rút gọn), `observed_state`, `checker_version`, `budget_used`.

Checker **phải** trả lời được câu hỏi "vì sao". Một giá trị true/false không đủ (Task 2.7).

## 5. Chỉ số cho mode ANN (không sinh vi phạm)

- **Recall@K** chỉ được tính trên các truy vấn chạy trong **cửa sổ yên tĩnh** (`specs/01` §6.2), theo dạng có xét hòa (L3):
  - recall = min(K, |{ r ∈ R : elig(r) ∧ dist(r) ≤ D_K + τ }|) / min(K, |Eligible|), với D_K là khoảng cách thứ K trong tập hợp lệ;
  - giá trị luôn ≤ 1. Hàm chạy được: `recall_quiescent`.
- **Recall dưới đồng thời:** chỉ báo cáo *cận dưới* = |ids(R) ∩ MustIn| / |MustIn|. Ghi rõ đây không phải recall đúng nghĩa.
- **Jaccard J(Q₁, Q₂)** giữa hai truy vấn ANN lặp lại, không có ghi xen giữa: chỉ dùng mô tả độ ổn định (giữ nguyên ý của v1).

**Ground truth:** do **harness** tính từ lịch sử. Vector và metadata của mọi `wid` đều biết trước theo seed, nên MustIn và D_K được tính phía client mà không cần đọc lại DBMS. Mode exact của DBMS được *kiểm* so với ground truth này, chứ không phải là ground truth:
- PG: kết nối exact riêng, `SET enable_indexscan = off` ở mức phiên, Cổng 0(c);
- Qdrant: `exact = true` kèm `quantization.ignore = true` (QD-09).

**Hiệu năng của oracle (L5) — yêu cầu cho Phase 2:**
- MustIn phải tính bằng sắp xếp cộng tìm kiếm nhị phân, O(n log n) mỗi SEARCH;
- 𝒮_adm của từng khóa được cập nhật dần theo các thao tác ghi đã hoàn tất, không tính lại từ S₀;
- `n_keys` = 1.000, trừ S12.

## 6. Reference model (yêu cầu cho Phase 2, Task 2.6)

1. Hai hiện thực **độc lập** của §2, Cổng 3 và Cổng 4 (𝒮_adm, PossElig, DefElig, MustIn), do hai thành viên khác nhau viết (`reports/06` §4: M3 viết model A, M5 viết model B).
   - Không dùng chung mã của phần ngữ nghĩa. Chỉ được dùng chung bộ đọc JSONL và bộ sinh vector theo seed.
2. Ba nguồn so sánh trên fixture:
   - (a) các test trong `specs/executable/test_minimal_histories.py`, phải cho cùng phán quyết, kể cả test vi sai `DifferentialAgainstDefinition`;
   - (b) lịch sử ngẫu nhiên nhỏ (≤ 4 thao tác ghi đồng thời trên một khóa), so sánh vét cạn A, B và nguyên mẫu `specs/executable/semantics.py`;
   - (c) lịch sử thật của pilot.
3. Mọi bất đồng phải được giải quyết **ở mức đặc tả** (sửa đặc tả trước, rồi sửa mã) và ghi vào `reports/07`.

## 7. Baseline cho RQ2

Mọi baseline chạy trên **cùng** tập lịch sử với phương pháp đầy đủ.

| Mã | Mô tả | Tương ứng cách làm có sẵn | Phần đóng góp mà nó tách riêng |
|---|---|---|---|
| B1 | So top-K của ANN với top-K exact: mọi khác biệt là lỗi | Cách đo recall trên dữ liệu tĩnh (03, B3) dùng làm oracle | Tính bất đối xứng ANN (`specs/01` §6.3) |
| B2 | Kiểm completeness chỉ bằng số lượng: |R| = min(K, |Eligible|) | P4 của Tiến độ v1 | Kiểm theo tập (MustIn) |
| B3 | Oracle exact + 𝒮_adm nhưng **bỏ qua** nhãn NG: báo lỗi khi obs ∉ 𝒮_adm(`sync_linearizable`, ACK như OK), tức báo lỗi đúng ở những chỗ `permitted_anomaly = true` | Kiểm "linearizable bất kể hợp đồng" | Phân loại theo hợp đồng (C1) |
| B4 | Bỏ qua tính đồng thời: thay 𝒮_adm bằng trạng thái tuần tự theo thứ tự `resp` | Kiểm tuần tự kiểu "trạng thái tham chiếu đơn" | 𝒮_adm (F06, F07) |

**Đo:** với mỗi run và mỗi baseline:
- số vi phạm được báo;
- trong số đó, bao nhiêu bị phương pháp đầy đủ phán khác. Phần này phải được **xác minh**, bằng ground truth tổng hợp hoặc kiểm tra thủ công một mẫu có khai báo cỡ mẫu trước.

Phân tích thống kê: `specs/08` §4.

## 8. Những gì đặc tả này chưa xử lý (mở)

- Kiểm tra snapshot chung cho toàn bộ tập kết quả của một SEARCH (`specs/01` §8).
- Phép đọc theo vị từ trên dữ liệu đang thay đổi **trong lúc** một batch đang được áp dụng (S7). Phase 1 chỉ đặc tả ở mức khám phá: phán theo từng khóa, nhãn R.
