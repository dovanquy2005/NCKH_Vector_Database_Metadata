# P2-02 — Báo cáo triển khai Task 2.2–2.5 (harness, adapter PostgreSQL, workload, logger)

- **Ngày:** 2026-11-26.
- **Đặc tả:** 1.1.
- **Môi trường:** `REPRODUCIBILITY.md` (PG 18.7 + pgvector 0.8.7, Python 3.12.11).
- **Trạng thái các nhãn:**
  - **IMPLEMENTED** — đã có mã;
  - **TESTED** — có test tự động và test đạt;
  - **NOT IMPLEMENTED** — chưa có mã.
- Không có kết quả nào trong báo cáo này là bằng chứng thực nghiệm về tính đúng của DBMS. Checker chưa tồn tại.

## 1. Kiến trúc (Task 2.2)

```
src/harness/
  filters.py        bộ lọc chuẩn: AST, evaluate (oracle phía harness), to_sql, to_qdrant, random_filter
  workload.py       WorkloadParams, ValueStore (vec/meta tất định, δ_min), generate() -> Schedule
  tracing.py        HistoryLogger (JSONL, thread-safe, op_id toàn cục), SCHEMA, validate_record
  adapters/pg.py    PgTable, PgSession (3 kết nối/client, watchdog INDET + settle, kiểm plan), load_initial
  runner.py         run_pg: nạp ban đầu → index ANN → barrier → N luồng client → manifest
  manifest.py       cấu hình + config_hash; dải seed (specs/08 §7)
  run.py            CLI: PYTHONPATH=src uv run python -m harness.run --seed …
tests/unit/         test_filters, test_workload, test_tracing                  (12 test)
tests/integration/  test_filter_translation, test_pg_adapter, test_end_to_end  (7 test)
```

Mười thành phần mà master prompt đề xuất được ánh xạ như sau:

| Thành phần | Nơi cài đặt | Trạng thái |
|---|---|---|
| Bộ sinh workload | `workload.py` | IMPLEMENTED, TESTED |
| Scheduler | `runner.py` | IMPLEMENTED, TESTED |
| Adapter | `adapters/pg.py` | IMPLEMENTED (chỉ PG), TESTED |
| Logger | `tracing.py` | IMPLEMENTED, TESTED |
| Experiment runner | `runner.py`, `run.py` | IMPLEMENTED, TESTED |
| Reference model, oracle, checker, bộ phân loại | — | **NOT IMPLEMENTED** — Task 2.6–2.8. Reference model A/B chờ G0-5 (cần phân công độc lập) |
| Module phân tích kết quả | — | NOT IMPLEMENTED (Phase 3) |

## 2. Những gì đã cài đặt, đối chiếu với đặc tả

| Yêu cầu | Nguồn | Cài đặt | Bằng chứng |
|---|---|---|---|
| Lược đồ, kiểu dữ liệu, bộ lọc chuẩn | specs/04 §2 | `PgTable.create`, `filters.py` | `test_filter_translation`: 300 bộ lọc ngẫu nhiên trên 2.000 bản ghi; **PG, Qdrant 1.19.2 (scroll, có payload index) và bộ đánh giá trả về đúng cùng một tập id ở cả 300 bộ lọc**. Hơn 50% bộ lọc không tầm thường |
| Vector và metadata tất định, δ_min, `wid` duy nhất | specs/01 §1, specs/07 §2 | `ValueStore`, `generate` | `test_workload`: lịch sinh tất định; `wid` duy nhất; δ_min đúng với mọi cặp phiên bản (gồm cả khóa nóng dưới zipf, hơn 30 phiên bản) |
| Không gian tham số workload | specs/04 §3 | `WorkloadParams`, CLI | `test_mix_proportions…`: tỷ lệ đọc 0,5 ± 0,02, tỷ lệ UPSERT 0,4 ± 0,03 |
| Ánh xạ trạng thái OK / FAIL / INDET, `rowcount` | specs/01 §3, specs/02 PG-AUTOCOMMIT | `PgSession.run` | `test_status_mapping_and_rowcount`: INSERT trùng khóa → FAIL 23505; DELETE và UPDATE trên khóa không tồn tại → OK, `rowcount = 0` |
| INDET khi client timeout, có `settle` | specs/01 §3 (H2), smoke A2 | watchdog `threading.Timer` → `pg_terminate_backend` → thăm `pg_stat_activity` | `test_client_timeout…`: INDET ở khoảng 0,3 s; `settle_ns ≥ resp_ns`; không có tác động muộn; session tự kết nối lại |
| Đọc bit-exact | PG-07, smoke A1 | `vector_send` → base64 float32 little-endian | `test_get_is_bit_exact…` |
| P1a trong một câu lệnh | specs/03 P1a | `GET_DUAL` (hai CTE) | `test_get_is_bit_exact_and_get_dual_single_snapshot` |
| Cổng 0(c): kết nối exact riêng, kiểm plan | specs/06 §2 (H5), smoke A6 | `SET enable_indexscan = off` ở mức phiên; `EXPLAIN` lần đầu cho mỗi dạng bộ lọc, sau đó cứ 50 thao tác exact kiểm lại một lần | `test_exact_search_plan…`, `test_concurrent_run…`; chạy thử: khoảng 2.400 lần kiểm plan, 0 lần dùng HNSW |
| Lịch sử JSONL đúng lược đồ, đầy đủ | specs/06 §1, Task 2.5 | `HistoryLogger`, `validate_record` | `test_concurrent_run…`: số bản ghi bằng số mong đợi; mọi bản ghi hợp lệ; `op_id` duy nhất; thứ tự chương trình của từng client được giữ |
| Tái lập | Task 2.4, G2 | `schedule_sha256`, `config_hash` | Lịch sinh lại từ manifest có cùng hash. Hai lần chạy 1 client cùng cấu hình cho **cùng** dãy (loại, khóa, trạng thái, rowcount, output) |
| Giới hạn số ghi đồng thời trên một khóa | specs/04 §3 | semaphore theo khóa; `inv_ns` lấy **sau** khi giành được semaphore | — (kiểm gián tiếp qua lượt chạy zipf) |

**Kết quả test:** `uv run pytest` → **19 passed**, chạy hai lần liên tiếp đều đạt. Ngoài ra 29 test của nguyên mẫu đặc tả và `consistency_check` vẫn đạt.

## 3. Chạy thử (seed thuộc dải *phát triển*, không phải pilot)

Cấu hình cơ sở: 1.000 khóa, d = 128, 5.000 thao tác, đọc/ghi 50/50, K = 10, `ef_search` = 40, READ COMMITTED. Dữ liệu ở `results/raw/shakedown/`.

| Run | Seed | Client | Phân phối khóa | Tỷ lệ nạp ban đầu | Bản ghi | Thời gian chạy (s) | ops/s | Số lần kiểm plan | Dùng HNSW trong exact | INDET | INSERT thất bại |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r…034337 | 101 | 4 | uniform | 1,0 | 6000/6000 | 2,57 | 1947 | 416 | 0 | 0 | 224/244 |
| r…034342 | 102 | 4 | zipf | 1,0 | 6000/6000 | 2,29 | 2188 | 363 | 0 | 0 | 205/244 |
| r…034346 | 103 | 8 | uniform | 1,0 | 6000/6000 | 1,93 | 2588 | 420 | 0 | 0 | 229/249 |
| r…034433 | 104 | 4 | uniform | 0,8 | 5800/5800 | 2,49 | 2006 | 402 | 0 | 0 | 203/242 |
| r…034503 | 105 | 4 | uniform | 0,8 + điều hướng | 5800/5800 | 2,28 | 2195 | 396 | 0 | 0 | 32/268 |
| r…034508 | 106 | 4 | zipf | 0,8 + điều hướng | 5800/5800 | 2,29 | 2187 | 415 | 0 | 0 | 65/264 |

- Run 101–104 dùng bộ sinh trước khi có tính năng điều hướng khóa (§4.1). Chúng được giữ lại như dữ liệu thô của harness, không dùng cho phân tích.
- **Độ trễ** (run 101, 4 client): UPSERT p50/p95/p99 = 2,4 / 3,1 / 4,0 ms; GET 0,6 / 1,0 / 1,7 ms; SEARCH exact và ann khoảng 1,25 / 1,8 / 2,5 ms. Đây là số đo đã bao gồm chi phí ghi vết. Chi phí *tương đối* của ghi vết (RQ4) chưa được đo.
- **Kích thước kết quả SEARCH:** khoảng 6% rỗng (bộ lọc AND quá chọn lọc), khoảng 89% đủ K, ở cả exact lẫn ann.
- Với `client_timeout` = 2 s, **không có INDET tự nhiên**, vì độ trễ lớn nhất chỉ vài ms. INDET chỉ xuất hiện trong S8 (khi được gây ra có chủ đích).

## 4. Quyết định thiết kế trong lúc triển khai

1. **Nạp ban đầu một phần (`initial_fraction` = 0,8) và điều hướng khóa cho INSERT/DELETE theo trạng thái danh nghĩa.**
   - Khi nạp đủ 100% khóa, 84–92% INSERT thất bại vì trùng khóa (run 101–104).
   - Sau khi sửa, tỷ lệ thất bại còn 12% (uniform) và 25% (zipf, có tranh chấp). Lịch sử có thêm khoảng 12% GET gặp khóa không tồn tại và khoảng 14% UPDATE có `rowcount = 0`, đều là bằng chứng hữu ích cho P1b và cho việc cắt nhánh 𝒮_adm.
   - Điều hướng chỉ dùng trạng thái danh nghĩa, không đọc DBMS, nên lịch sinh vẫn tất định.
   - Ghi trong `DECISION_LOG` D-009 và `specs/04` §3.
2. **Chính sách kiểm plan:** `EXPLAIN` cho dạng bộ lọc lần đầu xuất hiện trong mỗi session, cộng một mẫu cố định (mỗi 50 thao tác exact). Toàn bộ là khoảng 8% số thao tác exact. Kết quả nằm trong trường `plan` của bản ghi; checker phán NOT-OBSERVABLE nếu `ann_index_used` đúng.
3. **INDET đã có quyết định thì không đổi:** khi watchdog đã kích hoạt, thao tác là INDET, kể cả khi câu lệnh hoàn tất ngay sau đó. INDET yếu hơn OK nên luôn an toàn; `settle` là cận trên của thời điểm tác động.
4. **Lần nạp ban đầu được ghi như các thao tác UPSERT OK** (client -1), mỗi bản ghi mang khoảng [inv, commit] của batch tương ứng, nên S₀ = ⊥ với mọi khóa. Nhờ vậy checker không cần trường hợp đặc biệt cho trạng thái đầu.

## 5. Sai lệch so với đặc tả và các giới hạn

- **Thêm vào lược đồ** (đã ghi lại ở `specs/06` §1):
  - loại `GET_DUAL`;
  - loại `SEARCH` cho cả hai mode, với `inputs.mode`;
  - các khóa mới trong `inputs`: `query_seq`, `initial_load`.
- **Chưa cài đặt:** Case B (nhóm `gid` nhiều thao tác), các kịch bản tất định S1–S8/S11–S13 (hiện chỉ có workload ngẫu nhiên `RANDOM`), và adapter Qdrant (Phase 4).
- **Kiểm plan chỉ lấy mẫu sau lần đầu.** Một plan thay đổi giữa hai lần kiểm sẽ không bị phát hiện. Rủi ro thấp vì kết nối exact không bao giờ có lựa chọn dùng HNSW (smoke A6), nhưng đây không phải bảo đảm tuyệt đối.
- **Số đo thời gian** thực hiện trên Docker Desktop macOS, không cô lập CPU. Chỉ dùng được để so sánh tương đối (`reports/06` R8).

## 6. Tình trạng so với Gate G2

| Tiêu chí G2 | Tình trạng |
|---|---|
| Môi trường DB tái lập được | **Đạt** (Task 2.1, `REPRODUCIBILITY.md`) |
| Workload tất định, chạy lại được | **Đạt** (`schedule_sha256`; run 1 client cho kết quả giống hệt) |
| Lịch sử thực thi đầy đủ | **Đạt** (đủ bản ghi, đúng lược đồ) |
| Profile exact được xác minh độc lập | **Đạt** (smoke A6 + kiểm plan trong adapter) |
| Test của các thuộc tính được giữ đều đạt | **Chưa** — cần checker (Task 2.7) |
| Reference model khớp nhau trên fixture | **Chưa** — Task 2.6, chờ G0-5 |
| Không nhầm vi phạm DBMS với lỗi ứng dụng hay sai số ANN | **Chưa** — cần bộ phân loại (Task 2.8) |

**Kết luận:** G2 chưa thể đánh giá. Phần hạ tầng của Phase 2 đã xong; phần lõi khoa học (Task 2.6–2.8) chưa bắt đầu.
