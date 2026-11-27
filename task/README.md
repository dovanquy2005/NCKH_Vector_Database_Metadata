# LỘ TRÌNH PHÂN RÃ TRIỂN KHAI DỰ ÁN (`VDB-VERIFIER`)

Thư mục này phân rã toàn bộ phần thực thi mã nguồn và thực nghiệm của đề tài **"Xây dựng và đánh giá bộ kiểm thử tính nhất quán và nguyên tử cho hệ quản trị cơ sở dữ liệu Vector"** (dựa trên [Phuong_phap_luan_VectorDB.pdf](../Phuong_phap_luan_VectorDB.pdf)) thành **4 đợt triển khai cuốn chiếu**, ánh xạ đầy đủ **7 Acceptance Gates** (Bảng 17) và **5 Câu hỏi Nghiên cứu (`RQ1–RQ5`)**.

---

## Tổng quan 4 Đợt Triển khai

| Đợt | Tên giai đoạn | Ánh xạ Lộ trình 7 Bước (Bảng 17) | Cần Docker? | Đầu ra chốt Gate | File chi tiết |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Đợt 1** | **Nền tảng (Core, Filters, Profiles)** | Bước 1, Bước 2, Bước 3 | Không | Schema 16 trường, Generator $\delta > 2\varepsilon$, Canonical Filter 3 hệ, 3 `semantic-profile.json`, Ma trận `SUT × P1–P8` + unit test xanh 100%. | [dot_1_nen_tang.md](dot_1_nen_tang.md) |
| **Đợt 2** | **Oracle & Thẩm định Verifier** | Bước 4 (phần mềm), Bước 5 (phần mềm) | Không | 2 Reference Model độc lập đối chiếu khớp 100%, Cây 5 Cổng, Checker `P8` (`UNKNOWN` budget), `C1–C4` (FPR/FNR), 8 nhóm đột biến. | [dot_2_oracle_tham_dinh.md](dot_2_oracle_tham_dinh.md) |
| **Đợt 3** | **Hạ tầng, Adapters & Pha Pilot** | Bước 4 (hạ tầng), Bước 5 (Pilot) | Có | Docker Compose 3 SUT + Toxiproxy, 3 Adapter + Grey-box Telemetry, điền hoàn chỉnh **Bảng A.2** & **Bảng C.2** ($\rho$, `DEFF`, `K_runs`, `HNSW params`). | [dot_3_ha_tang_adapters_pilot.md](dot_3_ha_tang_adapters_pilot.md) |
| **Đợt 4** | **Thực nghiệm Chính thức & 13 Artifacts** | Bước 6, Bước 7 | Có | Chứng minh đóng góp mới (Mục 8.2), chạy đủ `S1–S11`, `R0–R3` qua Profile A/B, Delta Debugging, đóng gói **13 Artifacts** & kết luận chuẩn. | [dot_4_thuc_nghiem_chinh_thuc.md](dot_4_thuc_nghiem_chinh_thuc.md) |

---

## Nguyên tắc Kỷ luật Thực thi (Bắt buộc)
1. **Không vượt rào Acceptance Gate:** Chỉ chuyển sang Đợt tiếp theo khi toàn bộ tiêu chí nghiệm thu (`[x]`) và `pytest` của Đợt hiện tại đã đạt.
2. **Đóng băng trước khi chạy thật:** Mọi đột biến tương đương/N/A (Đợt 2) và ngưỡng thống kê `DEFF`/`K_runs` (Đợt 3) phải được khóa cứng vào manifest **trước** khi xem dữ liệu chạy chính thức (Đợt 4).
3. **Chuỗi truy vết 6 mắt xích:** Mọi phán quyết đầu ra đều phải truy ngược được:
   `Verdict ← Test Case (S1–S11) ← Property (P1–P8) ← Atomic Scope ← Semantic Profile ← Evidence ID (E01–E22)`.
