# 04 — Câu hỏi nghiên cứu và giả thuyết (bản đề xuất Phase 0)

- Ngày: 2026-11-26 · Trạng thái: **PROPOSED** — sẽ được đóng băng ở Phase 5 Task 5.1, trước khi chạy thực nghiệm xác nhận.
- Thay thế RQ1–RQ5 của Tiến độ v1 (tr.4). Bảng ánh xạ ở cuối tài liệu.

## Nguyên tắc chọn câu hỏi

1. Mỗi câu hỏi phải **bác bỏ được** bằng dữ liệu mà nhóm thực sự thu được trong 12/2026–01/2027.
2. Không câu hỏi nào được phụ thuộc vào việc *tìm ra lỗi DBMS*. Tìm ra lỗi là kết quả phụ, không phải điều kiện thành công: PostgreSQL MVCC rất có thể không có vi phạm nào trong miền thử.
3. Đóng góp chính nằm ở **phương pháp phân loại** (phân biệt vi phạm thật với sai số ANN, đọc cũ hợp lệ, lỗi ứng dụng và kết quả mập mờ), vì đây là phần đo được bằng ground truth.

## Định nghĩa chung

- **Lịch sử (history):** chuỗi bản ghi thao tác JSONL của một lần chạy, gồm thời điểm gọi/trả về đơn điệu, đầu vào, đầu ra và trạng thái.
- **Run:** một lần thực thi với một seed, một cấu hình và một SUT. Đây là **đơn vị thực nghiệm** (cụm). Các phép kiểm trong cùng run không độc lập với nhau.
- **Nhãn phán quyết:** dùng tập nhãn của Tiến độ v1 (tr.13–14): PASS, VIOLATION-V, VIOLATION-R, VIOLATION-APP, INDETERMINATE, UNKNOWN, NOT-OBSERVABLE/N/A. Phase 1 có thể gộp bớt.
- **Ground truth:** nhãn đúng biết trước, có được từ bốn nguồn:
  - (a) lịch sử tổng hợp có nhãn;
  - (b) đột biến tiêm vào lịch sử, adapter hoặc mô hình;
  - (c) **đối chứng âm**: cấu hình mà hợp đồng *cho phép* bất thường (Qdrant `wait=false`; hạ `ef_search` để gây recall loss nặng mà không có lỗi), trong đó nhãn đúng là PASS hoặc "ANN miss";
  - (d) **đối chứng dương bằng lỗi thật đã biết**, đã đăng ký trước. Ví dụ: Qdrant #11075 (`must_not` bị bỏ qua khi trùng với `must` có chỉ mục) và #11101 (bộ lọc datetime), có trong 1.19.2 và đã sửa ở 1.20.0 (02, mục 4).

---

## RQ1 — Độ đúng của bộ phân loại

**Câu hỏi.** Khi so với ground truth, bộ phân loại theo hợp đồng (contract-aware) dựa trên oracle tìm kiếm chính xác có gán đúng nhãn cho các lịch sử hợp lệ, vi phạm, lỗi ứng dụng, sai số ANN và kết quả mập mờ hay không?

- **Giả thuyết H1a (soundness):** trên các lịch sử hợp lệ, tỷ lệ gán sai nhãn VIOLATION-V có cận trên 95% thấp hơn ngưỡng p₀. p₀ đóng băng trước khi chạy (đề xuất 1%, xem 08).
- **Giả thuyết H1b (sensitivity):** với mỗi họ đột biến *áp dụng được*, tỷ lệ bị phát hiện (killed/applicable) có cận dưới 95% cao hơn ngưỡng k₀ (đóng băng trước).
- **Biến độc lập:** họ đột biến; thuộc tính (P*); SUT và cấu hình nhất quán; mức đồng thời; phiên bản oracle.
- **Biến phụ thuộc:** TP / FP / TN / FN; tỷ lệ INDETERMINATE và UNKNOWN; độ chính xác phân loại trên lịch sử quyết định được **và** độ phủ trên toàn bộ lịch sử (không loại INDETERMINATE khỏi mẫu số một cách che giấu).
- **Baseline:** không áp dụng (đây là kiểm định tuyệt đối với ground truth). So sánh với baseline nằm ở RQ2.
- **Đơn vị thực nghiệm:** lịch sử được sinh từ một seed. Phân tích theo cụm = seed.
- **Phân tích thống kê:** khoảng Clopper–Pearson theo đơn vị độc lập; khi có cụm thì dùng bootstrap theo cụm. Báo cáo cả hai ngưỡng.
- **Điều kiện bác bỏ:** chỉ cần một lịch sử hợp lệ đã xác minh bị gán VIOLATION-V dưới đặc tả đã đóng băng là bác bỏ H1a cho thuộc tính đó. Nếu một họ đột biến áp dụng được có cận dưới < k₀ thì bác bỏ H1b cho họ đó.
- **Giả thuyết H1c (lỗi thật):** với mỗi lỗi thật đã đăng ký mà kịch bản có thể chạm tới, khung kiểm thử phát hiện được lỗi đó trên phiên bản bị lỗi và báo PASS trên phiên bản đã sửa (1.19.2 vs. 1.20.2). Nếu không tái hiện được thì phải báo cáo đúng là không tái hiện được, không được bỏ qua.
- **Giới hạn:** đột biến là lỗi *nhân tạo*; độ nhạy với đột biến không bằng độ nhạy với lỗi thật. H1c chỉ có vài lỗi thật nên chỉ mang tính minh hoạ, không đủ để ước lượng tỷ lệ. Ground truth phụ thuộc vào cách nhóm hiểu hợp đồng (xem 02).

## RQ2 — Giá trị của việc phân loại theo hợp đồng so với chiến lược đơn giản

**Câu hỏi.** Trên lịch sử thực thi thật của các SUT, so với các chiến lược kiểm thử đơn giản hơn, phân loại theo hợp đồng giảm được bao nhiêu trường hợp quy lỗi sai?

- **Giả thuyết H2:** trong ít nhất một cấu hình mà hợp đồng cho phép bất thường (đọc cũ, ANN bỏ sót, cập nhật hai lệnh), mỗi baseline B1–B4 báo vi phạm nhiều hơn phương pháp đầy đủ, và phần chênh lệch được xác minh là quy lỗi sai.
- **Baseline (cùng một lịch sử, phân tích ghép cặp):**
  - B1: so trực tiếp top-K của ANN với top-K chính xác. Mọi khác biệt đều tính là lỗi.
  - B2: kiểm tra bộ lọc chỉ bằng số lượng (P4 theo nguyên văn Tiến độ v1).
  - B3: oracle chính xác nhưng **không** xét hợp đồng (mọi lần đọc cũ đều tính là lỗi).
  - B4: xét hợp đồng nhưng **không** xét đồng thời (coi lịch sử là tuần tự theo thời điểm trả về).
- **Biến độc lập:** chiến lược kiểm tra (đầy đủ, B1–B4); SUT; cấu hình nhất quán; profile (exact/ANN); mức đồng thời.
- **Biến phụ thuộc:** số vi phạm được báo; số trong đó bị bác bỏ khi xét lại bằng oracle đầy đủ cộng hợp đồng đã kiểm chứng; tỷ lệ quy lỗi sai.
- **Đơn vị thực nghiệm (cập nhật Phase 1, `specs/08` §4):** phần **xác nhận** dùng lịch sử tổng hợp từ trình mô phỏng độc lập (đơn vị: lịch sử), vì chỉ ở đó ground truth mới độc lập với phương pháp. Run trên DBMS thật (S11, S12) chỉ là phép kiểm hợp lý, để mô tả. So sánh ghép cặp vì cùng một lịch sử được chấm bởi mọi chiến lược.
- **Phân tích thống kê:** số phán quyết sai trên 1.000 phép kiểm; hiệu số ghép cặp; khoảng tin cậy bootstrap; kiểm định hoán vị đổi dấu. Họ xác nhận = 4 baseline × 2 họ hợp đồng = 8 kiểm định, hiệu chỉnh Holm.
- **Điều kiện bác bỏ:** nếu ở mọi cấu hình, khoảng tin cậy của hiệu số đều chứa 0, thì cơ chế theo hợp đồng không tạo khác biệt thực tế. Đây vẫn là một **kết quả âm có thể công bố** và phải được báo cáo đúng như vậy.
- **Giới hạn:** nhóm tự định nghĩa baseline, nên có rủi ro "baseline rơm" (baseline yếu cố ý). Biện pháp: mỗi baseline phải tương ứng với một cách làm đã có trong tài liệu (B1 ≈ cách đo recall, B2 ≈ nguyên văn Tiến độ v1); xem 03.

## RQ3 — Khả năng áp dụng và kết quả quan sát trên các SUT

**Câu hỏi.** Trên mỗi SUT và cấu hình đã khai báo, những thuộc tính nào áp dụng được, quan sát được và quyết định được? Trong miền đã chạy, có quan sát được vi phạm hợp đồng nào không?

- **Giả thuyết:** câu hỏi mô tả; không có giả thuyết định hướng. Với cặp (SUT, thuộc tính) không quan sát thấy vi phạm, báo cáo cận trên của tần suất vi phạm.
- **Biến độc lập:** SUT; cấu hình nhất quán; kịch bản; mức đồng thời và tranh chấp.
- **Biến phụ thuộc:** ma trận áp dụng được (từ 02); tỷ lệ quyết định được (decisive rate) cho từng ô; số vi phạm theo từng nhãn; cận trên 95% khi bằng 0, tính theo run có phân tích độ nhạy theo ρ (08).
- **Đơn vị thực nghiệm:** run.
- **Điều kiện bác bỏ:** không áp dụng cho phần mô tả. Mọi tuyên bố "SUT X vi phạm hợp đồng Y" phải qua quy trình điều tra ở Phase 3 Task 3.5 (tái hiện được, hợp đồng đã kiểm chứng, adapter đã loại trừ).
- **Giới hạn:** chỉ có giá trị trong (phiên bản, topology, cấu hình, quy mô) đã chạy. Không suy rộng sang chế độ phân tán.

## RQ4 — Chi phí của phương pháp

**Câu hỏi.** Việc ghi vết và kiểm tra tốn bao nhiêu chi phí, và chi phí đó tăng theo độ dài lịch sử và mức tranh chấp như thế nào?

- **Biến phụ thuộc:** thông lượng (ops/s) và độ trễ p50/p95/p99 khi bật/tắt ghi vết; thời gian chạy và bộ nhớ đỉnh của reference model và checker; nếu giữ P8 thì thêm tỷ lệ UNKNOWN theo độ dài lịch sử.
- **Baseline:** cùng workload khi tắt ghi vết.
- **Phân tích thống kê:** trung vị và khoảng tứ phân vị qua các run lặp lại; báo cáo thuần mô tả.
- **Điều kiện bác bỏ:** không có (câu hỏi định lượng). Ràng buộc trình bày: **không** được diễn giải các số này thành benchmark hiệu năng DBMS (đáp ứng F12).

---

## Ánh xạ với RQ của Tiến độ v1

| Tiến độ v1 (tr.4) | Bản đề xuất | Lý do |
|---|---|---|
| RQ1 (thuộc tính nào áp dụng cho SUT nào) | RQ3 | Giữ, chuyển thành câu hỏi mô tả. |
| RQ2 (độ tin cậy oracle trên C1–C4) | RQ1 | Giữ, là câu hỏi trung tâm. |
| RQ3 (độ nhạy với 8 nhóm đột biến) | RQ1 (H1b) | Gộp vào RQ1. |
| RQ4 (quy mô checker, UNKNOWN) | RQ4 | Giữ, mở rộng sang chi phí ghi vết (F12). |
| RQ5 (kịch bản nào gây vi phạm, Delta Debugging) | RQ3 (phần khám phá) | Hạ xuống khám phá; Delta Debugging tự động chuyển sang mở rộng. |
| — | RQ2 (mới) | Thiếu trong v1: không có baseline nên không đo được "giá trị gia tăng" của phân loại theo hợp đồng. |
