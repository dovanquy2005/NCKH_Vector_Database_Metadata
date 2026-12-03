# B10 — Bàn giao cho Task C và quyết định cuối Giai đoạn 1–2

- **Ngày:** 2026-11-27.
- **Phạm vi đã làm:** Giai đoạn 1 (L02, L01, L03, L12) và Giai đoạn 2 (L04, L09, L06) đọc toàn văn.
- **Đọc thêm vì phụ thuộc:** L05, L07 (Investigation 2 và 4), L13 (Investigation 4), L10, L11 (Investigation 7). Lý do ở `B01`.
- **Chưa đọc:** L08 và L18 thuộc kế hoạch Giai đoạn 2 nhưng là Tier 2, chưa tải theo yêu cầu. Kế hoạch đọc ghi "8 bài Tier 1" cho Giai đoạn 1–2; đó là sai lệch do việc đổi tier khi sàng lọc. Đã ghi nhận ở đây.

## 1. Mức độ hoàn thành đọc

| Chỉ số | Giá trị |
|---|---|
| Bài được giao (Giai đoạn 1–2 theo kế hoạch) | 9 (L02, L01, L03, L12, L04, L09, L06, L08, L18) |
| Đọc toàn văn trong số đó | 7 |
| Không truy cập được (chưa tải, Tier 2) | 2 (L08, L18) |
| Đọc thêm vì phụ thuộc | 5 (L05, L07, L13, L10, L11) |
| Tổng đã đọc toàn văn | **12**. Phần thiếu cục bộ: phụ lục A–F của L11, tech report chứng minh của L10 |
| Đọc một phần | 0 |
| Mục trong sổ bằng chứng | **216** (DEMONSTRATED 117, CLAIMED 63, INFERRED 21, UNKNOWN 9, OUT_OF_SCOPE 6) |
| Định nghĩa hình thức đã trích | **25** (phụ lục B08) |
| Kiểm chéo trên PDF bởi người tổng hợp | L01, L02, L04, L05, L09, L11, L13 (các mệnh đề then chốt; xem cột cuối của B01) |

## 2. Phát hiện khoa học

- **Bài cạnh tranh mạnh nhất về ý tưởng:** L04 (Recall-Bounded Staleness).
  - Bài này phân rã recall loss thành staleness, navigability và δ_ann, và phát biểu bất đối xứng "chỉ bỏ sót".
  - Nhưng nó là white-box, dùng ground truth một snapshot và metadata tĩnh. Quan hệ: COMPLEMENTARY_VERIFICATION_PROBLEM.
- **Phương pháp kiểm định cạnh tranh mạnh nhất:** đặc tả client-centric (L11) cùng kiểm tra vị từ bằng tìm trạng thái (L13).
  - Nếu một ai đó thay phép bằng nhau của L13 bằng quan hệ chấp nhận tập con và thêm real-time, phương pháp đó sẽ mạnh hơn P3/P4. Chưa ai công bố việc này (suy luận L13-E19).
- **Đe doạ lớn nhất cho checker:**
  - (1) checker chưa được thẩm định độc lập (A17, CRITICAL);
  - (2) kiểm SEARCH theo khóa bỏ sót kết quả ghép từ nhiều trạng thái (A15, HIGH);
  - (3) `settle` không có tiền lệ (A11, HIGH).
  - Không có giả định trung tâm nào bị bác bỏ.
- **Đe doạ lớn nhất cho độ mới:** ý tưởng cốt lõi của C1 (tập giá trị chấp nhận được cho mỗi phép đọc) đã có trong Crooks 2017 (L11-E01–E04).
- **Yêu cầu thực nghiệm mới quan trọng nhất:**
  - quyết định và đo độ mù với kết quả SEARCH không giải thích được bằng một snapshot một điểm theo thời gian thực (CH-03);
  - tách lớp "exact-search defect" khỏi vi phạm nhất quán (CH-02).
- **Đóng góp còn sống mạnh nhất:** C3 đã thu hẹp (B07), đi cùng C1 đã thu hẹp.
- **Đóng góp nên loại:** C4 là nguyên lý (NOT_NOVEL); giữ làm bằng chứng thẩm định.
- **Đóng góp cần thu hẹp:** C1 và C3. C2 thiếu bằng chứng.

## 3. Đánh giá thuộc tính (B03)

| Nhóm | Thuộc tính |
|---|---|
| Đã có trong tài liệu (EQUIVALENT / SUBSUMED) | W1, W2, P0, P1b, P1c, P2-APP, P5, P6, P7a, P7b, P8 |
| Điều chỉnh cho vector (VECTOR_SPECIFIC_ADAPTATION) | W4, P1a, P2 |
| Trùng một phần (PARTIAL_OVERLAP) | W3, P3 |
| Có thể mới (POTENTIALLY_NOVEL) | P4 (tính đầy đủ top-K có hòa trên tập trạng thái dưới đồng thời, cùng quan hệ ANN-MISS) |
| Thiếu bằng chứng | — |
| Rủi ro đúng/sai nghiêm trọng | P3/P4: âm tính giả do kiểm theo khóa (A15). P4: quy lỗi sai cho lỗi exact search (A04). P0/P8: phụ thuộc `settle` (A11) |

## 4. Đánh giá mức sẵn sàng

| Khía cạnh | Mức | Lý do |
|---|---|---|
| 1. Độ mới | **THẤP–TRUNG BÌNH** | C1 bị thu hẹp mạnh; C3 còn sống nhưng hẹp; còn 4 bài Tier 2 bắt buộc đọc; G0-3 vẫn mở |
| 2. Đặc tả hình thức | **TRUNG BÌNH** | Nhất quán; có 2 điểm phải quyết (CH-02, CH-03) và 1 giả định cần đo độ nhạy (CH-05) |
| 3. Tính hợp lệ khoa học của checker | **CHƯA SẴN SÀNG** | Một tác giả, dữ liệu phát triển |
| 4. Thẩm định độc lập | **BỊ CHẶN** | G0-5 |
| 5. Thực nghiệm | **CHƯA SẴN SÀNG** | Đóng bởi gate (G2 = NO-GO) |
| 6. Bản thảo | **CHƯA SẴN SÀNG** | Phần related work đã có cơ sở cho 12 bài; phát biểu đóng góp phải viết lại (CH-01) |

## 5. Quyết định cuối Giai đoạn 1–2

- **CONDITIONAL GO** sang giai đoạn đọc tiếp theo và Task C, với các điều kiện:
  - (a) đọc 4 bài Tier 2 bắt buộc (§6) trước khi chốt phát biểu độ mới;
  - (b) chủ nhiệm/GVHD quyết CH-01, CH-03, CH-05, CH-08;
  - (c) G0-3 và G0-5 vẫn mở. **Không đóng G0-3. Không đóng Task B**: còn Giai đoạn 3–5 và các bài Tier 2.
- **Checker:** **giữ nguyên, kèm các đề xuất sửa đã ghi** (CH-02, CH-03, CH-04, CH-05, CH-10). Không có giả định trung tâm nào bị bác bỏ nên không cần thiết kế lại. Không sửa mã trong Task B.

## 6. Quyết định tải Tier 2 / Tier 3

| ID | Bài | Phân loại | Câu hỏi khoa học chưa giải mà bài này trả lời |
|---|---|---|---|
| L16 | P-compositionality (Horn & Kroening 2015) | **REQUIRED_NEXT** | Điều kiện để chia lịch sử theo khóa là sound (A16), và lý do hình thức vì sao SEARCH không chia được (A15) |
| L17 | RAMP (Bailis et al. 2014) | **REQUIRED_NEXT** | Định nghĩa chuẩn của fractured reads / Read Atomicity, cho P2-APP và để đặt tên đúng cho thuộc tính snapshot SEARCH (CH-03) — **ĐÃ ĐỌC** (xem §9) |
| L18 | Manu (PVLDB 2022) | **REQUIRED_NEXT** | VDBMS duy nhất trong danh sách có mô hình nhất quán điều chỉnh được; đã có tiền lệ cho C2 và hợp đồng VDBMS chưa (B08 §3.2) |
| L21 | Big-ANN NeurIPS'23 | **REQUIRED_NEXT** | Ground truth của recall dưới insert/delete (streaming track), cho CH-07 và C3 |
| L14 | Vbox | CONDITIONAL | Chỉ cần nếu theo đuổi CH-12 hoặc nếu L17/L16 cho thấy cần so sánh đọc vị từ dựa trên phụ thuộc |
| L15 | Emme | CONDITIONAL | Đọc vị từ dạng grey-box; cần nếu phản biện hỏi về "unknown eligible records" (B08 §3.1). Có thể phải truy cập qua thư viện |
| L08 | Ghost Echoes | CONDITIONAL / SUPPORTING_ONLY | Chỉ cần nếu muốn phát biểu về P5 vượt mức "trường hợp đặc biệt của P0" |
| L19 | BigVectorBench | SUPPORTING_ONLY | Chỉ số hiệu năng (RQ4); tài liệu tham khảo của Thuyết minh |
| L20 | Filtered-DiskANN | SUPPORTING_ONLY | Bối cảnh filtered ANN; tài liệu tham khảo của Thuyết minh |
| L22 | Amanbayev 2026 | SUPPORTING_ONLY | Recall có lọc của pgvector trên dữ liệu tĩnh (thiết kế selectivity) |
| L23 | V3DB | NOT_REQUIRED | Chỉ để phân biệt thuật ngữ; tóm tắt là đủ |

**Khuyến nghị tải ngay:** L16, L17, L18, L21. Cả 4 đều có liên kết mở đã kiểm trong `Literature_Download_List.md`.

## 7. Sửa đổi với hồ sơ sàng lọc (ghi nhận, không ghi đè kết quả sàng lọc)

1. **L03:** đã có bản chính thức ở Internetware '26 (DOI 10.1145/3834680.3834694). Đã sửa trong `Literature_Paper_Selection.csv` và `Literature_Download_List.md`. Đây là lỗi của bước sàng lọc ngày 27/11; ghi chú Phase 0 vốn đúng.
2. **L09** bị đánh giá quá cao khi sàng lọc. "Inconsistency window" không có phương pháp đo; 0 ms là theo định nghĩa (L09-E04–E06). Quan hệ thực: bằng chứng nền yếu, không phải PARTIAL_OVERLAP với phương pháp.
3. **L05** không đe doạ giả định "exact là oracle", vì checker không dùng giả định đó (L05-E17). Đe doạ thực chỉ là quy lỗi sai cho lỗi exact (CH-02) và cho B1.
4. **L04:** ma trận ở `reports/03` ghi "vector–metadata ✓" và "đồng thời ✓". Thực tế: metadata tĩnh, và chỉ đo khi cache rỗng (L04-E03, E04). Cần sửa `reports/03` khi cập nhật ma trận độ mới. Lần này chưa sửa, vì đó là báo cáo đã đăng ký.
5. **L12:** "Elle xử lý `:info`" trong ghi chú cũ không được Elle (L10) hay báo cáo Jepsen hỗ trợ (L10-E18, L12-E17). Cần nguồn mã Jepsen nếu muốn trích.
6. **L13:** PDF không ghi venue; "SCCP 2026" chỉ đến từ trang chương trình hội thảo.

## 8. Việc làm tiếp theo (chạy được ngay)

1. **[Người dùng đồng ý]** Tải L16, L17, L18, L21 vào `literature/papers/`, cập nhật manifest.
2. Đọc L16, L17, L18, L21 theo cùng giao thức (dossier và sổ bằng chứng). Rồi cập nhật B03, B07, B08.
3. **[Chủ nhiệm/GVHD]** Quyết CH-01 (thu hẹp đóng góp), CH-03 (snapshot SEARCH: thêm thuộc tính hay đo độ mù), CH-05 và CH-08. Ghi thành quyết định D-xxx khi đã duyệt.
4. **Task C** (kiểm từng thuộc tính theo 10 mục) dùng `B03` và `B06` làm đầu vào. Ưu tiên P3, P4, P2, P0.
5. Giai đoạn 3–5 của kế hoạch đọc: phần còn lại của Tier 2/3 theo §6; quét G0-3.

## 9. Cập nhật sau khi đọc 4 bài Tier 2 bắt buộc (2026-11-27)

### Bài đã đọc

| ID | Đã đọc | Bằng chứng | Kết luận chính |
|---|---|---|---|
| L16 P-compositionality | 15/15 trang | 17 mục | Chia theo khóa chỉ là phát biểu, không có chứng minh trong bản cục bộ; chỉ cho spec tất định và lịch sử đầy đủ. P8 theo khóa đúng nhờ Herlihy–Wing locality, kèm lập luận cho `settle` mà dự án phải tự viết (CH-16). SEARCH phá vỡ việc chia (H1) |
| L17 RAMP | 12/12 | 18 mục | H1 **không** phải fractured read; tên đúng là snapshot một điểm theo thời gian thực. P2-APP rộng hơn RA (CH-17) |
| L18 Manu | 14/14 | 20 mục | Delta consistency với một τ (0 = mạnh, ∞ = cuối cùng), không được kiểm; không có cập nhật từng phần. Là tiền lệ cho *hợp đồng* nhất quán của VDBMS, không cho phương pháp. C2 giữ INSUFFICIENT_EVIDENCE |
| L21 Big-ANN 2023 | 10/10 | 20 mục | Streaming track cố ý tránh đồng thời; ground truth là snapshot tại ranh giới bước; recall không phân biệt bỏ sót với kết quả sai. Recall streaming từng bị tính sai vì lỗi cache. Ủng hộ CH-07 và C3 |

### Số liệu cập nhật

| Chỉ số | Giá trị |
|---|---|
| Bài đã đọc toàn văn | **16** (12 Tier 1 và 4 Tier 2/3 bắt buộc) |
| Mục bằng chứng | **291** (DEMONSTRATED 153, CLAIMED 87, INFERRED 30, UNKNOWN 14, OUT_OF_SCOPE 7) |
| Định nghĩa hình thức thêm | Def. 6 P-compositionality (L16), fractured reads / RA (L17 §3.1), delta consistency (L18 §3.4), Definition 1 recall (L21). Tổng khoảng **29** |

### Quyết định Tier 2/3 còn lại (không đổi)

| ID | Bài | Phân loại |
|---|---|---|
| L14 | Vbox | CONDITIONAL |
| L15 | Emme | CONDITIONAL |
| L08 | Ghost Echoes | CONDITIONAL / SUPPORTING_ONLY |
| L19 | BigVectorBench | SUPPORTING_ONLY |
| L20 | Filtered-DiskANN | SUPPORTING_ONLY |
| L22 | Amanbayev 2026 | SUPPORTING_ONLY |
| L23 | V3DB | NOT_REQUIRED |

Không có bài nào trong số này bắt buộc phải đọc trước Task C.

### Đánh giá mức sẵn sàng (cập nhật)

- **Độ mới:** **TRUNG BÌNH–THẤP** (nhích lên từ THẤP–TRUNG BÌNH).
  - Không bài Tier 2 nào lật lại C1 hay C3 (đã thu hẹp).
  - L21 và L18 củng cố khoảng trống: benchmark chuẩn tránh đồng thời; hợp đồng VDBMS chưa được kiểm.
  - G0-3 (quét DBLP/ISSTA/FSE) vẫn mở. Đây là rào cản còn lại cho mọi phát biểu độ mới.
- Các khía cạnh khác không đổi.

### Quyết định

- **CONDITIONAL GO** cho Task C. Tài liệu Tier 2 bắt buộc đã đọc xong; điều kiện (a) của §5 đã thoả.
- **Còn lại:**
  - (b) chủ nhiệm/GVHD quyết CH-01, CH-03, CH-05, CH-08, CH-16;
  - (c) G0-3 và G0-5 vẫn mở.
- **Task B chưa đóng:** Giai đoạn 3–5 còn các bài CONDITIONAL/SUPPORTING, và còn việc quét G0-3.
- **Checker:** giữ nguyên, kèm các đề xuất sửa đã ghi (thêm CH-16, CH-17).

### Việc tiếp theo

1. **[Chủ nhiệm/GVHD]** Duyệt CH-01 (thu hẹp đóng góp), CH-03 (snapshot một điểm cho SEARCH), CH-05 (độ nhạy theo `settle`), CH-08 (họ đột biến), CH-16 (lập luận chia theo khóa).
2. **Task C:** kiểm từng thuộc tính theo 10 mục, đầu vào là `B03` và `B06`. Ưu tiên P3/P4 (CH-02, CH-03), P2/P2-APP (CH-17), P8 (CH-16).
3. **G0-3:** quét DBLP/ISSTA/FSE/VLDB 2026 với từ khoá "vector database" kết hợp consistency / testing / oracle, trước mọi phát biểu độ mới trong bản thảo.
