# specs/07 — Dung sai số và giải mã phiên bản vector

- Phiên bản **1.1** (Phase 1, 2026-11-26). 1.1: giải mã theo `wid`, các lần thử lại không bị tính là mơ hồ (review M4). Thay thế: Tiến độ v1 §2.1 (tr.4–5), công thức (1) và các ngưỡng 2,70e-6 / 2,21e-2 / 4,45e-2.
- Giải quyết: F09; Phase 1 Task 1.6.
- Bằng chứng chạy được:
  - `specs/executable/tolerance_check.py` (+ `.out.txt`);
  - `reports/evidence/phase0_numeric_checks.py` (+ `.out.txt`).
- Ký hiệu: u = 2⁻²⁴ ≈ 5,96e-8 (float32); γ_d = d·u / (1 − d·u).

## 1. Vì sao bỏ công thức 4·√d·u của v1

- Các ngưỡng của v1 khớp chính xác với 4·√d·u (d = 128). Nhưng đây **không phải cận trường hợp xấu nhất** có chứng minh: thừa số √d đến từ lập luận xác suất (RMS).
- Cận chặt cho sai số khi làm tròn từng phần tử là u·‖v‖. Ngưỡng của v1 lỏng hơn cận này khoảng 45 lần, và cao hơn giá trị đo được khoảng 80 lần (`reports/01` F09).
- Kết luận: không dùng công thức này làm cận tổng quát. Mỗi dung sai bên dưới đều có **(a)** một cận có chứng minh hoặc một nguồn tham chiếu, **(b)** một phép đo thực nghiệm, và **(c)** một hệ số an toàn, được đóng băng trước giai đoạn xác nhận.

## 2. Sinh vector và điều kiện phân biệt phiên bản

- `vec(w)`: lấy mẫu g ~ 𝒩(0, I_d) từ PCG64 với seed = hash(run_seed, key, wid); chuẩn hoá L2 **trong float64**; rồi ép về float32.
- **Điều kiện tách biệt** (thay δ > 2ε của v1 bằng con số cụ thể): bộ sinh dữ liệu từ chối và lấy mẫu lại nếu vector mới cách bất kỳ phiên bản nào trước đó **của cùng khóa** một khoảng < δ_min = 0,1.
  - Lần thử lại (`retry_of`) dùng chung `wid` nên dùng chung vector, và được miễn điều kiện này.
  - Đo thực nghiệm: khoảng cách nhỏ nhất giữa 1.000 phiên bản ngẫu nhiên là 0,649 với d = 32 và 1,043 với d = 128, tức xa δ_min. Vì vậy việc lấy mẫu lại gần như không bao giờ xảy ra; nó chỉ là lưới an toàn.

## 3. Bảng dung sai

| Ký hiệu | Dùng cho | PostgreSQL / pgvector | Qdrant (Cosine, float32, không quantization) | Căn cứ |
|---|---|---|---|---|
| ε_dec | giải mã vector → `wid` (P6, kênh VEC) | **0** — so khớp bit-exact float32 | **1e-4** (chuẩn ‖v̂ − vec(w)‖₂) | PG-07 (CODE): pgvector không chuẩn hoá giá trị lưu, xuất ra round-trip chính xác. QD-10: Qdrant chuẩn hoá lại trong float32. Cận ≈ (d+2)·u = 7,7e-6; đo được 9,9e-8 (d = 128); hệ số an toàn > 10 |
| δ_min | điều kiện tách biệt | 0,1 | 0,1 | δ_min ≫ 2·ε_dec, nên giải mã không mơ hồ |
| τ_score | so score trả về với khoảng cách tính lại phía client (W3) | 1e-4 | 1e-4 (score là similarity: d = 1 − score) | Cận cho tích vô hướng float32: \|fl(x·y) − x·y\| ≤ γ_d·Σ\|xᵢyᵢ\| ≤ γ_d với vector đơn vị (Higham, *Accuracy and Stability of Numerical Algorithms*, §3.1 — cần kiểm số trang trước khi trích). Khoảng cách cosine ≲ 3γ_d = 2,3e-5 (d = 128). Đo được 1,2e-7 |
| τ (tie) | hòa trong MustIn, W4 và recall | 2e-4 | 2e-4 | = 2·τ_score: hai khoảng cách do DBMS tính, mỗi cái có thể lệch τ_score |

**Ghi chú:**
- Cận γ_d áp dụng cho tổng đệ quy. Tổng theo cặp (pairwise) hoặc SIMD có cận chặt hơn, nên γ_d là giá trị an toàn.
- Cách pgvector tích luỹ khi tính khoảng cách (float hay double) **chưa kiểm** (NOT VERIFIED). Điều này không đổi kết luận, vì cận float32 là trường hợp xấu hơn.
- Với PG, ε_dec = 0 dựa trên một claim **CODE** (PG-07). **Đã được xác nhận** bằng smoke A1 (2026-11-26): 10.000/10.000 vector khớp bit qua cả giao thức nhị phân lẫn text, kể cả giá trị subnormal (`reports/P2-01`). **Tiêu chí chấp nhận G2:** 10.000 vector, ghi rồi đọc lại, 100% khớp bit qua giao thức nhị phân **và** qua giao thức text. Nếu không đạt, chuyển PG sang giải mã theo dung sai như Qdrant.

## 4. Quy tắc giải mã (`decode_vec`)

1. Tập ứng viên C(k, Q) = { wid(w) : key(w) = k, w ghi vector, inv(w) < resp(Q) } ∪ {trạng thái đầu}. Đây là tập các **`wid`**: nhiều lần thử lại cùng một `wid` chỉ là một ứng viên.
2. Với PG: w ∈ C sao cho bytes(v̂) = bytes(vec(w)).
3. Với Qdrant: w ∈ C sao cho ‖v̂ − vec(w)‖₂ ≤ ε_dec.
4. **Kết quả:**
   - đúng một ứng viên → `vid = wid(w)`;
   - không có ứng viên nào → VIOLATION của P6 (giá trị bịa);
   - nhiều hơn một → NOT-OBSERVABLE. Điều kiện §2 làm trường hợp này gần như không thể xảy ra; nếu có, phải điều tra bộ sinh dữ liệu.

## 5. Lượng tử hoá (halfvec, SQ8, PQ, turbo) — ngoài phạm vi MVP, có giao thức sẵn

MVP chỉ dùng float32 và không bật quantization. Oracle chính xác không bao giờ chạy trên dữ liệu đã lượng tử hoá (QD-09; v1 tr.12). Nếu sau này thêm cấu hình có lượng tử hoá:

1. **Hiệu chuẩn** trên đúng dữ liệu và đúng tham số lượng tử hoá (ví dụ quantile của SQ8): ε_q = max ‖v̂ − v‖ trên toàn bộ tập × hệ số 10.
   - SQ8 phụ thuộc dải giá trị dùng để hiệu chuẩn, nên không có hằng số chung. Phase 0 đo được ~1,0e-2 với hiệu chuẩn min/max trên dữ liệu tổng hợp.
2. **Đóng băng** ε_q trong manifest trước giai đoạn xác nhận.
3. **Tách nguồn lỗi:**
   - sai số biểu diễn chỉ ảnh hưởng kênh VEC và W3, xử lý bằng ε_q;
   - sai số truy hồi (ANN) chỉ ảnh hưởng completeness, xử lý bằng ANN-MISS.
   - Hai loại không bao giờ cộng vào nhau trong một phán quyết.
4. **Phân tích độ nhạy:** chạy lại checker với ε_q × {0,5; 2}. Báo cáo số phán quyết thay đổi.

## 6. Độ nhạy (bắt buộc báo cáo trong Phase 3)

Chạy lại toàn bộ checker trên lịch sử pilot với τ_score và τ nhân {0,1; 10}. Nếu có phán quyết VIOLATION nào đổi nhãn, dung sai đang quyết định kết quả. Khi đó phải xem lại ngưỡng **trước** G3, không được sửa sau khi đã nhìn thấy dữ liệu xác nhận.
