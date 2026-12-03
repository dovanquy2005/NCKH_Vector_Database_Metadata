# specs/09 — Giao diện công khai của reference model (Model A, Model B)

- **Phiên bản giao diện:** **1.0** (2026-11-26).
- **Trạng thái:** FROZEN cho đợt triển khai đầu tiên. Mọi thay đổi phải tăng số phiên bản và ghi vào `DECISION_LOG`.
- **Ngữ nghĩa** lấy từ `specs/01` (1.1), `specs/03` (1.1), `specs/07` (1.1). Tài liệu này chỉ quy định **đầu vào, đầu ra và hành vi biên**, không quy định thuật toán.

## 1. Vai trò

Reference model trả lời **câu hỏi ngữ nghĩa**: với một phép đọc Q trong lịch sử H dưới hợp đồng c, trạng thái nào là chấp nhận được, và phép SEARCH được kỳ vọng ra sao.

Reference model **không** phán vi phạm và không gán nhãn V/R/APP. Việc đó thuộc property checker và bộ phân loại (`specs/06`). Tách như vậy để hai model có thể so trực tiếp với nhau, và với Porcupine hoặc checker brute-force, ở mức ngữ nghĩa.

## 2. Đầu vào: một *bundle* (thư mục)

| Tệp | Nội dung | Định nghĩa |
|---|---|---|
| `history.jsonl` | Bản ghi lịch sử | `specs/06` §1; kiểm bằng `harness.tracing.validate_record` |
| `values.json` | `{"dim": d, "vectors": {wid: [float, …]}, "meta": {wid: {category, brand, price, is_active, batch_id, m_wid}}, "queries": {query_seq: [float, …]}}` | Vector là giá trị float32 viết dưới dạng số thực; khoảng cách tính bằng float64 (`specs/07`) |
| `contract.json` | `{"contract_id": …, "semantics": "sync_linearizable" \| "async_ordered", "tau": 2e-4, "tau_score": 1e-4}` | `specs/02` `contract_profiles` |

Quy ước bắt buộc:
- Trạng thái của khóa trước thao tác đầu tiên là ⊥. Lần nạp ban đầu có mặt trong lịch sử như các UPSERT OK.
- Thao tác FAIL không có tác động.
- `settle_ns` của thao tác INDET (nếu có) và `opid` của thao tác ACK được dùng đúng như `specs/01` §3–4.
- Truy vấn SEARCH xác định vector truy vấn bằng `inputs.query_seq` (tra trong `values.queries`), hoặc bằng `inputs.query_wid` (tra trong `values.vectors`).
- `inputs.filter` là AST chuẩn (`specs/04` §2.2), hoặc `null` nghĩa là TRUE. `inputs.id_filter` nghĩa là bộ lọc `id = k`.

## 3. Đầu ra: JSONL, một dòng cho mỗi phép đọc

### 3.1. GET

```json
{"op_id": 123, "kind": "GET", "key": 7, "status": "OK",
 "admissible": [null, [12, 12], [12, 15]],
 "strict_admissible": [[12, 12]],
 "reference_admissible": [[12, 12]],
 "forced_writes": [45, 51],
 "budget_used": 812}
```

- `status` ∈ {`OK`, `UNKNOWN` (hết ngân sách), `HISTORY_INCONSISTENT` (𝒮_adm = ∅)}.
- `admissible`: 𝒮_adm(Q, k), **kể cả Must_read** (`specs/01` §5.5). Mảng được sắp theo thứ tự chuẩn: `null` trước, rồi tăng dần theo (vid, mid).
- `strict_admissible`: 𝒮_adm khi coi mọi INDET là không có tác động (dùng cho PASS-COND).
- `reference_admissible`: 𝒮_adm dưới `sync_linearizable`, coi ACK như OK (dùng cho `permitted_anomaly`). Chỉ bắt buộc khi `semantics = async_ordered`; ngược lại để `null`.
- `forced_writes`: tập op_id thao tác ghi bị ép bởi chính quan sát của Q. Chỉ bắt buộc khi quan sát của Q thuộc `admissible`; ngược lại để `null`.

### 3.2. SEARCH (gồm SEARCH_ID và GET_DUAL phần search)

```json
{"op_id": 200, "kind": "SEARCH", "status": "OK",
 "poss_elig": [3, 7, 9], "def_elig": [3, 9],
 "must_in": [3], "n_min": 2,
 "d_min": {"3": 0.12, "7": 0.40, "9": 0.31},
 "d_max": {"3": 0.12, "9": 0.33},
 "per_key_admissible": {"3": [[4, 4]], "7": [null, [8, 8]], "9": [[2, 2], [2, 6]]},
 "budget_used": 5021}
```

- Mọi khái niệm theo đúng `specs/01` §6.2.
- `per_key_admissible` là **bắt buộc** cho các khóa có xuất hiện trong output của phép đọc. Với các khóa khác thì tuỳ chọn.
- `d_min` và `d_max` tính bằng float64. So sánh dùng dung sai `tau` trong `contract.json`.

## 4. Giao diện chạy

```
python -m refmodel_<a|b> --bundle DIR --out OUT.jsonl [--budget N] [--op-ids 1,2,3]
```

- **Tất định:** cùng đầu vào phải cho cùng đầu ra, kể cả thứ tự dòng (sắp theo `op_id`).
- **Ngân sách:** `--budget` là giới hạn bước tính trên mỗi phép đọc, mặc định 10⁶. Khi vượt ngân sách, trả `UNKNOWN`; **không** được đoán.
- **Phụ thuộc:** chỉ Python 3.12 với các gói đã có trong `uv.lock`. Không gọi mạng; không đọc DBMS.

## 5. Tiêu chí chấp nhận (cho mỗi model, kiểm độc lập)

1. Đạt mọi fixture trong `tests/conformance/fixtures/`. Kỳ vọng của các fixture được suy ra **bằng tay** từ `specs/01`, kèm lý do; ai là người chuẩn bị được ghi rõ trong từng fixture.
2. Trên corpus `results/raw/sim_v2/` (bộ mô phỏng độc lập): với mọi GET trong bundle hợp lệ, quan sát phải ∈ `admissible`; với mọi SEARCH trong bundle hợp lệ, mọi khóa trả về phải ∈ `poss_elig`.
3. Trên mọi lịch sử chỉ gồm thao tác một khóa: tồn tại một quan sát ∉ `admissible` ⟹ Porcupine và brute-force đều nói NOT_LINEARIZABLE. Chiều ngược lại **không** bắt buộc (`reports/P2-05` A2).
4. Thời gian: corpus `sim_v2` dưới 10 phút. Mỗi run thật mặc định (khoảng 6.000 bản ghi) dưới 30 phút cho Model A. Model B được phép chậm hơn và chỉ chạy trên lịch sử bị giới hạn kích thước (xem `tasks/`).

## 6. Ngoài phạm vi của giao diện

- P8 (linearizability toàn cục): thuộc Porcupine và brute-force.
- Kiểm W1–W4: thuộc checker.
- Nhãn V/R, NG, APP: thuộc bộ phân loại.
- Snapshot chung cho nhiều khóa.
