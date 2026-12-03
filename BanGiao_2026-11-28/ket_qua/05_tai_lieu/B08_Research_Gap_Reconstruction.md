# B08 — Dựng lại khoảng trống nghiên cứu (chỉ từ bằng chứng toàn văn)

- **Ngày:** 2026-11-27.
- **Phạm vi:** 12 bài Tier 1 đã đọc toàn văn. Mọi mệnh đề đều có mã bằng chứng trong `B02_Evidence_Ledger.csv`. Không dùng mệnh đề tuyệt đối ("đầu tiên", "chưa ai làm").

## 1. Kiến thức đã có

- **Kiểm tra lịch sử black-box cho CSDL giao dịch:**
  - đồ thị phụ thuộc kiểu Adya, recoverability nhờ giá trị duy nhất, suy thứ tự phiên bản từ real-time, có xử lý giao dịch indeterminate (L10-E01, E02, E05, E08);
  - đặc tả hướng client bằng read states và "tập giá trị chấp nhận được" (L11-E01–E04);
  - kiểm serializability có range predicate bằng tìm trạng thái, khi biết trạng thái đầu và cuối (L13-E01–E05).
- **Jepsen** đã áp dụng các phương pháp đó cho một CSDL "AI" đa mô hình, tìm được 96 issue, gồm bất nhất giữa các đường truy cập và lỗi predicate (L12-E07, E12, E13).
- **Độ tin cậy của VDBMS:**
  - phân loại lỗi trên 1.463 lỗi / 15 hệ, có lớp Filter Abnormality và Index Update Not Synchronized (L03-E01, E05, E06);
  - fuzzing với oracle crash trên 8 hệ, gồm pgvector và Qdrant (L01-E03, E11).
- **ANN có lọc:**
  - các chiến lược pre/post/inline-filter, và việc post-filter có thể trả thiếu một cách hợp lệ (L07-E01, E02);
  - recall có lọc so với ground truth exact trên dữ liệu tĩnh (L06-E05, E09);
  - bất đối xứng "chỉ bỏ sót" cho đồ thị label-blind đã hội tụ (L04-E17).
- **Exact k-NN** có thể sai về số học trên đầu vào đối nghịch, kể cả pgvector 0.8.7 và Qdrant 1.20.1 (L05-E07–E09).

## 2. Giới hạn mà chính các công trình nêu hoặc lộ ra

- Elle bỏ qua predicate (L10-E16). Crooks không có thuật toán kiểm (L11-E16) và chỉ xét giao dịch committed (L11-E09).
- L13:
  - đòi kết quả vị từ **bằng đúng** và cần trạng thái cuối;
  - không có ranking/top-k/ANN, không có real-time, không có kết quả không xác định (L13-E02, E07–E09).
- Roadmap VDBMS:
  - nêu là chưa giải: oracle cho tính đúng của kết quả, MR cho "state consistency" khi có chèn và truy vấn, và sự mơ hồ của ANN (L02-E06–E08);
  - không nhắc tới đồng thời hay nhất quán (L02-E10).
- VDBFuzz chỉ có oracle crash; tác giả để oracle tính đúng cho hướng tương lai (L01-E03, E04).
- Nghiên cứu lỗi VDBMS không đề xuất oracle (L03-E13), và không có khái niệm nguyên tử hay nhất quán (L03-E14).
- L04 là white-box, dùng ground truth một snapshot, metadata tĩnh, và δ_ann chưa đo (L04-E03–E06, E12).
- L06 và L09:
  - đánh giá trên dữ liệu tĩnh, không có người đọc đồng thời (L06-E08; L09-E07);
  - "inconsistency window" của L09 không có phương pháp đo (L09-E04–E06).
- Jepsen không đánh giá vector search của ParticleDB (L12-E14).

## 3. So sánh chưa giải quyết được với bằng chứng hiện có

1. **Có checker đọc vị từ nào đã chấp nhận kết quả thiếu (tập con) chưa?**
   - Chưa đọc: Vbox (L14), Emme (L15); chưa đọc kỹ các đặc tả "relaxed" của cấu trúc dữ liệu đồng thời.
   - Nếu đã có, phần (ii) của C3 chỉ còn là áp dụng.
2. ~~Manu/Milvus (L18)~~ — **ĐÃ GIẢI QUYẾT (L18):** Manu định nghĩa delta consistency với một tham số τ nhưng không kiểm chứng; không có cập nhật từng phần hay khái niệm nguyên tử vector–metadata (L18-E03, E10, E11, E15, E16).
3. ~~Big-ANN 2023 (L21)~~ — **ĐÃ GIẢI QUYẾT (L21):** ground truth là snapshot tập đang sống tại thời điểm truy vấn; tìm kiếm chạy giữa các lô, không đồng thời (p.4; L21-E04, E05, E20). Điều này ủng hộ CH-07.
4. **Bản Internetware '26 của L03 có khác bản arXiv không?** Chưa đọc bản chính thức.
5. **Tài liệu ngoài 23 bài đã chọn** (DBLP/ISSTA/FSE 2026; G0-3) chưa được quét có hệ thống.

## 4. Cơ hội nghiên cứu (trong phạm vi đã duyệt)

- Trong các bài đã đọc, **không có phương pháp nào** đồng thời:
  - (a) kiểm lịch sử client **black-box** của VDBMS thật;
  - (b) dưới cập nhật và truy vấn **đồng thời**;
  - (c) với kết quả là **top-K có lọc ở cả mode exact lẫn ANN**;
  - (d) phán soundness và khả kiến **tất định**, trong khi không quy bỏ sót ANN thành vi phạm;
  - (e) xử lý cặp vector–metadata có cập nhật độc lập và thao tác ghi không xác định.
- Mỗi thành phần (a), (b), (e) đã có tiền lệ riêng ở CSDL giao dịch. Phần kết hợp (c) với (d) trên tập trạng thái chấp nhận được là phần không có tiền lệ trong phạm vi đã đọc.

## 5. Đóng góp đề xuất (nếu thẩm định sau này thành công)

- Xem B07, mục "Đóng góp nhỏ nhất còn bảo vệ được": C1 (thu hẹp) cộng C3 (thu hẹp), cộng kết quả thực nghiệm mô tả trên pgvector và Qdrant (RQ3).
- **Phải nêu rõ:**
  - phương pháp *yếu hơn* đặc tả snapshot đơn của Crooks/L13 đối với kết quả SEARCH ghép từ nhiều trạng thái (B05 H1);
  - ANN-MISS không tách staleness khỏi navigability (L04).

## 6. Bằng chứng cần có

1. **Hình thức:** chứng minh (hoặc phản ví dụ) rằng P3 và P4 là điều kiện cần (sound) của đặc tả snapshot đơn có quan hệ chấp nhận tập con.
2. **Thẩm định checker:**
   - Model A/B độc lập (G0-5) và Task F;
   - corpus chưa thấy có các họ đột biến lấy từ phân loại lỗi: Filter Abnormality, Index Update Not Synchronized, access-path inconsistency, vi phạm snapshot một điểm theo thời gian thực của SEARCH (B09 CH-08).
3. **Thực nghiệm:**
   - E3 (B1–B4, Holm);
   - S12 trên Qdrant;
   - S11-LOAD;
   - đối chứng âm `ef_search`;
   - recall@k trên cửa sổ yên tĩnh.
4. **Tài liệu:** đọc các bài REQUIRED_NEXT của Tier 2 (B10); quét G0-3.

## Phụ lục — Định nghĩa hình thức đã trích (25 mục)

| # | Định nghĩa | Nguồn |
|---|---|---|
| 1 | Recall R_q(t), loss L_τ, L*_τ | L04 p.2 §II (L04-E01) |
| 2 | Assumption 2 (luật suy giảm per-merge) | L04 p.3 (L04-E07) |
| 3 | Theorem 3 | L04 p.3 (L04-E08) |
| 4 | Lemma 7 (recall post-filter) | L04 p.4 (L04-E10) |
| 5 | Assumption 4 (β, result contract) | L04 p.4 (L04-E18) |
| 6 | Theorem 8 (phân rã loss) | L04 p.5 (L04-E12) |
| 7 | Lịch sử H = (T, SO, M, s_I, s_F) | L13 p.3 (L13-E01) |
| 8 | Def. 3.1 Serializability (có predicate) | L13 p.3 (L13-E02) |
| 9 | Def. 3.2 DFA | L13 p.3 |
| 10 | Theorem 3.3 | L13 p.4 (L13-E05) |
| 11 | Read states (Def. 2) | L11 p.4 (L11-E02) |
| 12 | PREREAD (Def. 3) | L11 p.4 (L11-E03) |
| 13 | COMPLETE (Def. 4) | L11 p.4 (L11-E03) |
| 14 | Định nghĩa mức cô lập qua commit test (Def. 5) | L11 p.4 (L11-E04) |
| 15 | Bảng commit test | L11 Table 1 (L11-E05) |
| 16 | Strict serializability | L11 p.3, p.6 (L11-E07) |
| 17 | Read Atomic (Def. 7) | L11 p.6 (L11-E08) |
| 18 | Recoverability | L10 §2.1 (L10-E02) |
| 19 | Traceability | L10 §2.1 (L10-E03) |
| 20 | Trace-recoverable | L10 §3.2.3 (L10-E04) |
| 21 | Observation / interpretation | L10 §3.2.1–3.2.2 (L10-E05) |
| 22 | Theorem 3.1 | L10 §3.3.2 (L10-E06) |
| 23 | Ràng buộc version order | L10 §3.1.3 (L10-E09) |
| 24 | Ground truth số hữu tỉ và chấm điểm theo membership | L05 §2–3 (L05-E02, E04) |
| 25 | Filtered Recall@k | L06 §3.2 (L06-E05) |
