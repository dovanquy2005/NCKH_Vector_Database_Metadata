# P2-13 — Quy lỗi: sai tính nhất quán hay sai số xấp xỉ của ANN? (Task I)

- **Ngày:** 2026-11-26.
- **Dữ liệu:** `results/raw/attribution_cases.json`, sinh bởi `tools/attribution_cases.py`. Test: `tests/integration/test_checker.py::test_attribution_cases_synthetic`.
- **Trạng thái:** **IMPLEMENTED; kết quả phát triển.** Ba ca thật, bốn ca tổng hợp. Các ca tổng hợp do cùng tác giả với checker viết.

## 1. Quy tắc quy lỗi (`specs/03` P3/P4, `specs/06`)

- **ANN chỉ được phép *bỏ sót*.**
  - Khóa bắt buộc (MustIn) vắng mặt trong kết quả ANN → `ANN-MISS`.
  - Thiếu số lượng (|R| < n_min) → `ANN-SHORTFALL`.
- **ANN không được trả về khóa không đủ điều kiện.** Khóa ngoài PossElig → `VIOLATION` của P3, dù truy vấn là ANN hay exact.
- **Recall chỉ được tính khi mọi 𝒮_adm là singleton** (QA-001). Nếu không, ANN-MISS là cận dưới.
- **Baseline B1** (so ANN với kết quả exact gần nhất về thời gian, không xét trạng thái) dùng để đối chứng.

## 2. Kết quả

| Ca | Nguồn | Kỳ vọng | Checker | Baseline B1 báo lỗi |
|---|---|---|---|---|
| 1. Exact đúng, ANN thiếu | THẬT, S12 (`r20261126T043916_fd1b8f`) | exact PASS; ANN chỉ ANN-* | exact P3 PASS 200; ANN: P4 ANN-MISS 600, ANN-SHORTFALL 200; **0 vi phạm** | **600** |
| 2. Exact đúng, ANN đủ | THẬT, S3 tĩnh (`r20261126T055824_78a4df`) | PASS | P3 PASS 60 / 60 | 0 |
| 5a. Bộ lọc đổi điều kiện (đồng thời) | THẬT, S3 đồng thời | PASS | P3 PASS 30 / 30 | 0 |
| 3. Vi phạm, không có ANN | TỔNG HỢP | P3 VIOLATION-V | P3 VIOLATION-V; thêm **P4 VIOLATION-V** | 0 |
| 4. Lỗi ANN và vi phạm cùng lúc | TỔNG HỢP | P3 VIOLATION-V **và** P4 ANN-MISS | đúng như kỳ vọng | 0 |
| 5b. Khóa rời bộ lọc đồng thời với search | TỔNG HỢP | PASS cho cả hai kết quả | P3 PASS 2 | 0 |
| 6. Trạng thái không so sánh được | TỔNG HỢP | PASS | P3 PASS 2 | **1** |

## 3. Diễn giải

- **Ca 1:**
  - Checker quy 800 sai khác cho ANN và không gán vi phạm DBMS nào.
  - B1 báo 600 "lỗi". Toàn bộ là sai số xấp xỉ mà B1 không phân biệt được với lỗi nhất quán.
- **Ca 4:**
  - Vi phạm và lỗi xấp xỉ được báo **riêng rẽ**: ANN-MISS không che vi phạm, vi phạm không bị đổ cho ANN.
  - Đây là tính chất cần cho đóng góp C3 (`reports/P2-11`).
- **Ca 6:**
  - B1 so hai truy vấn nhìn thấy hai trạng thái khác nhau nên báo nhầm.
  - Checker so mỗi kết quả với 𝒮_adm *của chính nó* nên không báo.
- **Ca 3:**
  - Checker gán thêm P4 VIOLATION-V cho cùng quan sát: khóa must-in bị thay bằng khóa không đủ điều kiện, vì vậy P4 cũng thất bại.
  - Theo chính sách nhiều nhãn (`reports/P2-09` §2) đây là hai thuộc tính khác nhau, không phải đếm trùng. Tuy vậy, khi đếm "số vi phạm" ở Phase 3 phải đếm theo *quan sát*, không theo cặp (quan sát, thuộc tính). Đã ghi vào blueprint (`reports/P2-12` E3).

## 4. Giới hạn

1. Chưa có ca **thật** nào có vi phạm; mọi vi phạm đều là tổng hợp. Khả năng phát hiện trên DBMS thật chỉ được ước lượng qua cài lỗi (Phase 3, E2).
2. S12 chỉ có HNSW với `ef_search` mặc định trên PG. Chưa có Qdrant ANN thật, vì các kịch bản Qdrant chưa được chạy trong Phase 2.
3. Mức "đúng" ở các ca tổng hợp dựa trên lời giải thích ground truth của cùng tác giả. Người phản biện độc lập cần kiểm lại ca 3, 4 và 6.
