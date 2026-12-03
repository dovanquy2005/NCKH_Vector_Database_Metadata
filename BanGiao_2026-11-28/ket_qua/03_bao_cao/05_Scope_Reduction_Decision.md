# 05 — Quyết định thu hẹp phạm vi

- Ngày: 2026-11-26 · Trạng thái: **DECIDED (Phase 0)**, có thể xem lại tại Gate G3.
- Đầu vào: 01 (F01–F03), 02 (hợp đồng DBMS), 03 (độ mới), 04 (RQ), 00 (hạ tầng).

## 1. Ràng buộc thực tế

- **Nhân lực:** 5 sinh viên, đồng thời đang học. Giả định khoảng **8 giờ/người/tuần** trong 12/2026–01/2027 (giai đoạn có thi cuối kỳ), tức khoảng 40 gp/tuần cho cả nhóm, ~360 gp đến hết 31/01/2027. Đây là **giả định**; chủ nhiệm cần xác nhận.
- **Thời gian:** Thuyết minh đặt thực nghiệm vào 12/2026–01/2027, viết báo cáo và bài báo vào 02–04/2027 (TM tr.8–9). Tết Nguyên đán rơi vào đầu tháng 2/2027.
- **Hạ tầng:** một máy M1 Max 64 GB (00). Chưa kiểm kê máy của các thành viên khác.
- **Hiện trạng:** 0 dòng code (00).

## 2. Đánh giá ba phương án

Thang: 1 (thấp) – 5 (cao). Công sức tính cho Phase 1–4, đã gồm kiểm thử.

| Tiêu chí | A — MVP (PG/pgvector) | B — Mục tiêu (PG + Qdrant đơn nút) | C — Mở rộng (3 DBMS, phân tán, crash, partition) |
|---|---|---|---|
| Công sức ước lượng | ~200 gp | ~320 gp | ≥ 700 gp |
| Vừa với ~360 gp | Có, dư nhiều | Có, sát | Không |
| Giá trị khoa học | 2 — PG có MVCC mạnh, lịch sử hợp lệ chiếm gần hết; RQ2 gần như không có tình huống "đọc cũ hợp lệ" để đo | 4 — có hai triết lý hợp đồng tương phản (giao dịch SQL đồng bộ và cập nhật bất đồng bộ có tham số `wait`/`ordering`), đủ để RQ2 có ý nghĩa | 5 về lý thuyết, nhưng phần tăng thêm phụ thuộc vào việc tìm ra lỗi phân tán, vốn không chắc chắn |
| Rủi ro cài đặt | 1 | 3 — thêm một adapter, phải kiểm chứng ngữ nghĩa `wait`, chuẩn hoá cosine | 5 — Milvus cần etcd, MinIO, WAL; tiêm lỗi mạng trên macOS phải qua VM; P8 cần checker ngoài (Go) |
| Khả năng công bố (tạp chí trong danh mục HĐGSNN 0,75–1,0 điểm) | 2 — một hệ, phần lớn kết quả PASS | 3–4 — đủ cho bài báo phương pháp + so sánh hai hệ | 4 nếu xong, nhưng xác suất xong thấp |

## 3. Quyết định

**Chọn phạm vi B, với A là mốc bắt buộc phải đạt trước.**

1. **Mốc A (bắt buộc, trước Gate G3 ~10/01/2027):** PostgreSQL 18 + pgvector (phiên bản chốt theo 02), đơn nút, profile exact và ANN (HNSW), các thuộc tính cốt lõi, reference model, checker, phân loại, mutation testing, pilot.
2. **Phần B (chỉ khi qua G3):** thêm Qdrant đơn nút, gồm cấu hình `wait=true` và `wait=false`, exact (`exact=true`) và HNSW. Đây là phần làm RQ2 có ý nghĩa.
3. **Loại khỏi phạm vi chính (chuyển thành công việc tương lai):** Milvus; mọi cấu hình phân tán/nhân bản; R2–R3 (crash, partition); Delta Debugging tự động; grey-box telemetry ngoài `EXPLAIN` của PG.
4. **Milvus:** chỉ đánh giá khả thi ở Phase 4 Task 4.2, **chỉ khi** phần B đã xong trước 20/01/2027.

## 4. Thuộc tính và kịch bản giữ lại (sơ bộ; chốt ở Phase 1)

| Thuộc tính (Tiến độ v1) | Quyết định | Lý do |
|---|---|---|
| P1 Existence | Giữ, viết lại (F04) | Cốt lõi; quan sát được trên cả hai hệ. |
| P2 Whole-object visibility | Giữ | Đây là trọng tâm của tên đề tài (vector–metadata). |
| P3 Filter soundness | Giữ, định nghĩa lại 𝒮_window (F06) | Cốt lõi; áp dụng cho cả exact và ANN. |
| P4 Filter completeness | Giữ, viết lại theo tập (F05, N2) | Chỉ ở profile exact. |
| P5 Delete visibility | Giữ, sửa Cổng 3 (N1) | Cốt lõi; tương phản rõ giữa PG và Qdrant `wait=false`. |
| P6 Version binding | Giữ, mã hoá phiên bản vào vector (N3) | Cần cho P2 và P7. |
| P7 Session / monotonic | Giữ **dạng thu hẹp**: read-your-writes trong một client | Đủ cho RQ2; monotonic reads giữa nhiều client để sau. |
| P8 Per-key linearizability | **Hoãn**, chờ thí nghiệm tương thích (Phase 2 Task 2.9) | Cần checker ngoài, phải xử lý ngoại lệ hợp đồng; giá trị tăng thêm thấp trên hệ đơn nút. |

| Kịch bản | Quyết định |
|---|---|
| S1–S6, S8 | Giữ (S8 thu hẹp: timeout do client đặt, không tiêm lỗi mạng). |
| S7 (batch lỗi một phần) | Giữ ở mức khám phá trên PG (giao dịch) và Qdrant (batch upsert), nhãn [R]. |
| S9, S10 (crash, partition) | Loại khỏi phạm vi chính. |
| S11 (độ nhạy theo mức nhất quán) | Giữ cho Qdrant (`wait`) và PG (mức cô lập). Đây là trục chính của RQ2. |

## 5. Điều kiện xem lại quyết định

- Nếu đến 31/12/2026 mốc A chưa có vòng lặp end-to-end chạy được (sinh workload → PG → ghi vết → checker): bỏ phần B, dồn lực vào A + RQ1 và RQ4. RQ2 khi đó chỉ chạy trên PG với nhiều mức cô lập.
- Nếu 03 phát hiện công trình đã công bố làm đúng đóng góp phân loại theo hợp đồng trên VDBMS: chuyển trọng tâm sang tái lập và so sánh, cùng phần chưa ai làm (xem G0).
