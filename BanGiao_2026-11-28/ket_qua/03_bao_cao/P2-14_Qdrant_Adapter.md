# P2-14 — Adapter Qdrant và S11 phần Qdrant

- **Ngày:** 2026-11-27. Làm trong thời gian chờ G2 (việc "không bị chặn" của `RESEARCH_STATE`).
- **Trạng thái:** **IMPLEMENTED, TESTED; kết quả phát triển.** Seed 402 thuộc dải development (`specs/08` §7). Checker vẫn dùng backend nguyên mẫu (cùng tác giả), nên mọi kết luận ở đây chỉ đạt mức S2.
- **Mã:** `src/harness/adapters/qdrant.py`, `src/harness/runner.py` (`run_qdrant`, vòng lặp dùng chung `_execute`), `src/harness/run.py` (`--system qdrant`, `--contract`).
- **Test:** `tests/integration/test_qdrant_adapter.py` (8 test). Toàn bộ: `uv run pytest -q` → **102 passed**.
- **Dữ liệu:** `results/raw/scenarios/S11/S11_qdrant_seed402.json` và 6 run `r20261127T0726*`; kết quả checker ở `results/raw/check_cache/<run_id>/`.

## 1. Thiết kế

| Mục | Lựa chọn | Căn cứ |
|---|---|---|
| Giao thức | REST thuần (`http.client`), một kết nối keep-alive cho mỗi client | Request nhìn thấy được, giống smoke A3–A5. Ánh xạ trạng thái không phụ thuộc thư viện client |
| Collection | Cosine, float32, không quantization; `shard_number` 1, `replication_factor` 1; `prevent_unoptimized` false | `specs/02` QD-1NODE-*, QD-06, QD-09 |
| Payload index | `category` integer, `brand` keyword, `price` float, `batch_id` integer, tạo **trước** khi nạp dữ liệu | `specs/04` §2.1 |
| HNSW | `m` 16, `ef_construct` 100 (mặc định, ghi rõ). Khi lịch có SEARCH_ANN thì `indexing_threshold` = 1 KB và chờ đến khi collection `green` và `indexed_vectors_count ≥ points_count` | Với ngưỡng mặc định 10.000 KB, collection nhỏ (S4: 200 điểm) không bao giờ có HNSW, nên "ANN" thực chất là quét toàn bộ. Xem D-013 |
| Search exact | `/points/query` với `exact: true`, `quantization.ignore: true`, `indexed_only: false` | QD-09 |
| Search ANN | `hnsw_ef` = `ef_search` của thao tác, `indexed_only: false` | `specs/04` §2.1 |
| SEARCH_ID | Search exact với `has_id: [k]`, `limit` 1 | Đường đọc thứ hai của P1b |
| UPDATE_META | `PUT /points/payload` (ghi đè toàn bộ payload) | Giống `UPDATE` trên PG: mọi trường metadata kèm `m_wid` |
| Nạp ban đầu | `wait=true`, lô 500, ở **cả hai** profile | Run bắt đầu từ trạng thái đã áp dụng |
| Không hỗ trợ | INSERT (QD-12 là R; `specs/04` §3), GET_DUAL (P1a là NA), CTRL HOLD_LOCK | Adapter và `run_qdrant` từ chối ngay, trước khi tạo thư mục run |

### Ánh xạ trạng thái (`specs/02` contract_profiles)

| Phản hồi | Trạng thái | Ghi chú |
|---|---|---|
| HTTP 200, `completed` | OK | `wait=true` |
| HTTP 200, `acknowledged` | ACK | `wait=false` |
| HTTP 200, `wait_timeout` có `operation_id` | ACK | QD-13 |
| HTTP 200, `wait_timeout` không có `operation_id` | INDET | |
| HTTP 4xx | FAIL | [A-ACK]. Với `wait=true`, cập nhật điểm không tồn tại trả **404**; thao tác không có tác động, nên FAIL là đúng ngữ nghĩa |
| HTTP 5xx, client timeout, mất kết nối | INDET | Qdrant không có cơ chế `settle`, nên `settle_ns` luôn rỗng |

- `opid` = `UpdateResult.operation_id` (vị trí trong WAL, QD-ORD). `rowcount` không bao giờ được báo.
- Kết quả SEARCH ghi thêm `point_version`, tức `version` mà Qdrant trả về cho mỗi điểm. Checker chưa dùng trường này; đây là bằng chứng phụ cho thứ tự WAL.
- **Kết nối nhàn rỗi:** server đóng các kết nối keep-alive không dùng. Nếu gửi request trên một kết nối đã bị đóng, harness sẽ ghi INDET dù server chưa hề nhận request. Vì vậy, kết nối nhàn rỗi quá 1 s được mở lại **trước** khi lấy `inv_ns`.

## 2. Kiểm tra trên Qdrant 1.19.2

`tests/integration/test_qdrant_adapter.py`:

1. **Profile WAIT:** UPSERT → OK có `opid`. UPDATE_VECTOR / UPDATE_META điểm thiếu → FAIL (404). DELETE điểm thiếu → OK.
2. **Đọc lại giá trị:** vector khớp trong ε_dec = 1e-4 (QD-10); payload khớp đúng. `1 − score` khớp khoảng cách cosine trong 1e-4.
3. **Profile NOWAIT:** 11 thao tác ghi → 11 ACK, `opid` tăng nghiêm ngặt. Ghi lên điểm thiếu vẫn được ACK, khớp smoke A5.
4. **Server không với tới được:** INDET, không phải FAIL.
5. S2 (cả hai profile), S4 (có HNSW thật), S6: run hợp lệ, đúng schema, và checker không cho VIOLATION hay HISTORY-INCONSISTENT nào.
6. Kịch bản có INSERT hoặc GET_DUAL (S1) bị từ chối.

## 3. Kết quả S11 phần Qdrant (seed 402)

| Kịch bản | Profile | Run | Thao tác ghi (sau nạp) | Phán quyết | Permitted anomaly | P8 |
|---|---|---|---|---|---|---|
| S2 | WAIT | `…072611_51176a` | 50 OK | P0 PASS 353 | 0 | PASS (Porcupine Ok, brute-force LINEARIZABLE) |
| S4 | WAIT | `…072612_bb86be` | 20 OK | P0 PASS 20, P3 PASS 40 | 0 | PASS |
| S6 | WAIT | `…072613_383273` | 30 OK | P0 PASS 384, **P2-APP APP-INVARIANT 16** | 0 | PASS |
| S2 | NOWAIT | `…072615_f6a6bf` | 50 ACK | P0 PASS 353 | **0** | N/A (đúng `specs/02`) |
| S4 | NOWAIT | `…072616_b5588d` | 20 ACK | P0 PASS 20, P3 PASS 40 | **0** | N/A |
| S6 | NOWAIT | `…072618_8c6271` | 30 ACK | P0 PASS 390, P2-APP APP-INVARIANT 10 | **0** | N/A |

- 6/6 run hợp lệ; 0 INDET, 0 FAIL, 0 `wait_timeout`.
- S4: 200/200 vector đã nằm trong segment có HNSW trước khi các client bắt đầu.
- S6 Case B cho APP-INVARIANT ở cả hai profile và không bao giờ bị quy cho DBMS. Số lượng phụ thuộc thời điểm đọc, nên chỉ mang tính mô tả.

## 4. Diễn giải và giới hạn

1. **Phát hiện quan trọng cho C2/RQ2:** với `wait=false`, **không quan sát được lần đọc cũ nào** (0 permitted anomaly ở S2, S4, S6). Trên Qdrant đơn nút không tải, thao tác ACK được áp dụng trước lần đọc tiếp theo, kể cả khi lần đọc đó nằm ngay sau barrier.
   - Như vậy, S11 ở dạng hiện tại **chưa tạo ra** dữ liệu cho thấy giá trị của quy lỗi theo hợp đồng (C2 vẫn ở mức S1, `reports/P2-11`).
   - Để có bất thường được phép, cần tạo độ trễ áp dụng, ví dụ bằng các lô `wait=false` lớn chạy nền như smoke A4. Đây là thay đổi về kịch bản. Nó đã được **đăng ký trước** ngày 2026-11-27 thành `specs/04` S11-LOAD (D-014), trước khi cài đặt.
2. Nạp ban đầu dùng `wait=true` ở cả hai profile. Trạng thái đầu vì vậy đã xác định, nhưng phần nạp không đóng góp bất thường nào.
3. Chưa chạy S1 (dùng GET_DUAL), S3, S5, S8, S12, S13 trên Qdrant. S12 cần pilot để chọn `hnsw_ef` sao cho recall < 0,5.
4. Không có `settle`: mọi INDET trên Qdrant kéo dài đến cuối lịch sử. Điều này đúng (sound) nhưng làm checker kém nhạy hơn. Trong các run này chưa có INDET nào.
5. Checker dùng backend nguyên mẫu; kết quả cần được kiểm lại bằng Model A/B sau khi đóng G0-5.

## 5. S11-LOAD: điều kiện tiên quyết §10 (2026-11-28, D-016)

| Mục §10 | Cài ở | Test |
|---|---|---|
| 1. `permitted_anomaly` cho SEARCH (QA-007 (a), (b)) và `permitted_property` | `checker/backend.py` (tập tham chiếu), `checker/classify.py` `search_permitted` | `test_checker.py`: đọc cũ sau DELETE ACK là PASS kèm cờ (P5, P4); cùng lịch sử nhưng DELETE OK là VIOLATION; ACK do `wait_timeout` dưới WAIT cũng có cờ (L3, QA-008) |
| 2. Luồng tải, CTRL `DRAIN`, `load.jsonl`, `under_loaded` / `load_degraded` | `adapters/qdrant_load.py`, `adapters/qdrant.py`, `runner.run_qdrant(load=…)` | `test_qdrant_adapter.py::test_s11l_s2_short_run_meets_l1` (hai profile) |
| 3. Kiểm tĩnh I1–I2; nhãn I3 | `scenarios.check_load_isolation`; `classify.py` (`load_key_leak_I3`, luôn là P3) | `tests/unit/test_load_isolation.py`; `test_checker.py::test_load_key_leak_is_p3_not_p6` |
| 4. Test integration S11L-S2, không assert số bất thường | như trên | 11/11 test Qdrant đạt |

- Toàn bộ: `uv run pytest -q` → **115 passed**.
- Các run thử trong lúc phát triển (seed 1001, ngoài `results/raw`) **không phải dữ liệu pilot**. Chúng được công khai đầy đủ ở D-016, vì đã cho thấy L và số bất thường trước pilot.
- **Rủi ro cho pilot (D-016):** một luồng gửi duy nhất có thể không đạt dải L đã đăng ký. Ở (B, M) lớn, thành viên ngắn hơn một chu kỳ tải nên L không đo được. Chủ nhiệm cần quyết định trước khi chạy pilot.

## 6. Pilot S11-LOAD (2026-11-28, D-017, D-018)

- Đã chạy 27 run S11L-S2 NOWAIT (9 điểm lưới × seed 2001–2003), tất cả hợp lệ.
- Trung vị L trong lúc chạy:
  - (500, 1): 6–7 ms;
  - (500, 4): 7–8 ms;
  - (2000, 1): 18–21 ms;
  - (5000, 1): 50 ms ở seed 2001, không đo được ở 2 seed còn lại;
  - 5 điểm lớn hơn: không đo được, vì S2 kết thúc trước chu kỳ đầu sau khởi động.
- L lúc khởi động tối đa 63,5 ms.
- **Thao tác thất bại** theo §6: S11-LOAD dừng, C2 trên dữ liệu thật giữ mức S1. Muốn có bất thường được phép trên dữ liệu thật thì cần một đăng ký mới (D-018).

