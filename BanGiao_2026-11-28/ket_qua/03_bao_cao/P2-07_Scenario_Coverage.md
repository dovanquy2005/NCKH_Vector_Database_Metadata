# P2-07 — Độ phủ kịch bản tất định (Task C)

- **Ngày:** 2026-11-26.
- **Nguồn định nghĩa:** `specs/04` §4 (canonical).
- **Manifest máy đọc được:** `experiments/scenarios/SCENARIO_MANIFEST.json`, sinh bằng `tools/scenario_manifest.py`.
- **Ma trận thuộc tính × kịch bản:** `specs/05`; `consistency_check` đạt.

## 1. Tình trạng từng kịch bản (phạm vi PostgreSQL)

| Kịch bản | Định nghĩa canonical (rút gọn) | Trạng thái | Pha | Client | Thao tác ghi vết (mặc định) | Test |
|---|---|---|---|---|---|---|
| S1 | Tồn tại ở trạng thái yên tĩnh | IMPLEMENTED, TESTED | 2 | 2 | 400 | `test_s1_static_existence` |
| S2 | Một người ghi, nhiều phiên bản | IMPLEMENTED, TESTED (×3 mức cô lập) | 2 | 3 | 423 | `test_s2_single_writer_versions[*]` |
| **S3** | Bộ lọc: soundness / completeness; yên tĩnh và có ghi đồng thời | **IMPLEMENTED, TESTED (mới)** | 3 | 4 | 800 | `test_s3_filter_soundness_and_completeness` |
| S4 | Khả kiến sau xoá / sau khi ra khỏi bộ lọc | IMPLEMENTED, TESTED (×3) | 40 | 2 | 280 | `test_s4_delete_and_filter_exit[*]` |
| **S5** | Nhiều client ghi tranh chấp trên khóa nóng | **IMPLEMENTED, TESTED (mới)** | 2 | 6 | 420 | `test_s5_contended_hot_keys` |
| S6 | Case A so với Case B | IMPLEMENTED, TESTED (×3) | 20 | 2 | 450 | `test_s6_case_a_vs_case_b[*]` |
| S7 | Batch | **DEFERRED** (D-006: atomicity nhiều khóa nằm ngoài mô hình) | — | — | — | — |
| S8 | INDET có chủ đích | IMPLEMENTED, TESTED | 64 | 3 | 112 | `test_s8_induced_indeterminate_writes` |
| S9, S10 | Crash / partition | **DEFERRED** (ngoài phạm vi) | — | — | — | — |
| **S11** | Độ nhạy theo profile: chạy lại S2, S4, S6 | **IMPLEMENTED, TESTED** cho PG RC/RR/SER và Qdrant WAIT/NOWAIT (2026-11-27, `reports/P2-14`) | — | — | 9 + 6 run | test S2/S4/S6 với tham số mức cô lập; `test_isolation_level_is_applied` |
| S12 | Đối chứng âm ANN | IMPLEMENTED, TESTED | 1 | 1 | 10.800 | `test_s12_ann_negative_control` |
| S13 | Lỗi thật đã biết của Qdrant | **NOT IMPLEMENTED** (cần Qdrant; vẫn trong phạm vi B) | — | — | — | — |
| S14 | VACUUM chạy đồng thời | **NOT IMPLEMENTED** (khám phá, tuỳ chọn) | — | — | — | — |

## 2. Ba kịch bản mới

### S3 — Bộ lọc

- **Hợp đồng:** PG-AUTOCOMMIT (RC). **Thuộc tính:** W, P3, P4 (chính); P0, P6, P8 (phụ).
- **Trạng thái đầu:** 500 khóa, nạp đủ 100%; 10 category, 20 brand.
- **Thao tác:**
  - 3 lớp selectivity, mỗi lớp 10 truy vấn, chạy cả exact lẫn ANN:
    - `sel_1pct`: AND(category, brand IN 2);
    - `sel_10pct`: category =;
    - `sel_50pct`: category IN 5.
  - Ba pha, chạy **cùng** một tập truy vấn với cùng vector truy vấn:
    1. yên tĩnh;
    2. 2 người ghi đổi category (70%) hoặc UPSERT (30%), tổng 120 thao tác, chạy song song với 2 người đọc;
    3. yên tĩnh.
  - Pha được ngăn bằng barrier; không dùng sleep.
- **Kết quả hợp lệ:**
  - mọi phần tử trả về thoả F và là một phiên bản có thật, ở mọi pha;
  - ở pha yên tĩnh, kết quả exact = ground truth của harness (có xét hòa, τ = 2e-4), còn ANN ⊆ tập hợp lệ.
- **Kết quả không hợp lệ:** phần tử sai bộ lọc; trạng thái không có thật; exact thiếu hoặc thừa ở pha yên tĩnh.
- **Kết quả không xác định:** pha có ghi đồng thời chỉ được kiểm soundness. Completeness của pha này cần 𝒮_adm, tức checker (Task G).

### S5 — Khóa nóng

- **Hợp đồng:** PG-AUTOCOMMIT. **Thuộc tính:** P0, P1c, P2, P6, P8.
- **Thao tác:** 4 người ghi × 40 UPSERT trên 5 khóa nóng, cùng 2 người đọc × 100 GET, trong một pha. Sau barrier, mỗi người đọc đọc lại mọi khóa nóng.
- **Kết quả hợp lệ:**
  - không bao giờ thấy khóa vắng mặt (P1c);
  - không đọc rách (vid = mid, P2);
  - chỉ thấy phiên bản UPSERT có thật (P6);
  - ở pha cuối, mọi người đọc thấy cùng một trạng thái;
  - P8 đúng theo từng khóa.
- **Kết quả không hợp lệ:** vi phạm bất kỳ điều nào ở trên.
- **Bằng chứng P8** (run `r…055826`): **Porcupine Ok và brute-force độc lập LINEARIZABLE**. Run S3 `r…055824` cũng cho kết quả tương tự.

### S11 — Mức cô lập

- **Thao tác:** chạy S2, S4, S6 dưới `read committed`, `repeatable read` và `serializable` (`--scenario S11`), tổng 9 run, có tệp chỉ mục `results/raw/scenarios/S11/S11_seed402.json`.
- **Kết quả:** 9/9 run hợp lệ. Không có lỗi 40001 nào, vì mỗi thao tác là một câu lệnh autocommit riêng. Mọi kiểm tra của S2/S4/S6 đều đạt ở cả 3 mức cô lập.
- **Kiểm tiền điều kiện:** `test_isolation_level_is_applied` xác nhận `SHOW transaction_isolation` trả đúng mức yêu cầu trên cả hai kết nối của session.
- **Giới hạn:**
  - Phần Qdrant (`QD-1NODE-WAIT`, `NOWAIT`) đã chạy ngày 2026-11-27: 6/6 run hợp lệ, 0 VIOLATION, nhưng **0 permitted anomaly** ở NOWAIT vì không có tải (`reports/P2-14`).
  - Với thao tác một câu lệnh, ba mức cô lập của PG được kỳ vọng cho cùng hành vi (PG-02). Vì vậy S11 trên PG chủ yếu kiểm rằng harness không làm sai khi đổi mức cô lập. Giá trị chính của S11 cho RQ2 đến từ Qdrant `wait=false`.

## 3. Tái lập

- **Lệnh chạy:** `PYTHONPATH=src uv run python -m harness.run --scenario <S1|S2|S3|S4|S5|S6|S8|S11|S12> --seed <seed>`.
- **Lịch sử mẫu:** `results/raw/scenarios/` (seed 401 và 402) và `results/raw/scenarios/S11/`. Hash của các tệp lớn nằm trong `results/RAW_DATA_MANIFEST.csv`.
- **Test:** `uv run pytest tests/integration/test_scenarios.py`, tổng 15 test, gồm cả S11 tham số hoá theo mức cô lập.

## 4. Giới hạn chung

- Các test kịch bản là **kiểm tra hợp lý** cho những tình huống yên tĩnh hoặc tuần tự. Chúng không thay thế checker 𝒮_adm.
- Pha có ghi đồng thời của S3 và S5 chỉ được kiểm bằng các điều kiện cần, cộng P8 (Porcupine và brute-force).
