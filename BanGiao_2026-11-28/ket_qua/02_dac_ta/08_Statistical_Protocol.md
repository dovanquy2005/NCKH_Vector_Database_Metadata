# specs/08 — Giao thức thống kê

- Phiên bản **1.1** (Phase 1, 2026-11-26). 1.1 sửa theo bản phản biện M7: chỉ số theo số đếm, họ xác nhận của RQ2 chỉ gồm dữ liệu tổng hợp, bộ sinh lịch sử độc lập, cố định m cho mỗi ô, ghi rõ cận một phía, ô được đánh chỉ số theo kịch bản × profile. Thay thế: Tiến độ v1 §8.3 (tr.15), Bảng 16, Bảng C.2 (tr.20).
- Giải quyết: F08; Phase 1 Task 1.7.
- Bằng chứng: `specs/executable/stats_protocol_check.py` (+ `.out.txt`).
- Trạng thái: PROPOSED. Các ngưỡng đánh dấu ★ sẽ được **đóng băng tại G4**, trước khi chạy dữ liệu xác nhận.

## 1. Đơn vị

| Mục đích | Đơn vị thực nghiệm (độc lập) | Đơn vị phân tích chính | Lý do |
|---|---|---|---|
| RQ1, lịch sử tổng hợp | một lịch sử (một seed) | lịch sử | các lịch sử sinh từ seed khác nhau là độc lập |
| RQ1, đột biến | một (họ đột biến, seed) | thể hiện đột biến | như trên |
| RQ1, lỗi thật (S13) | một (lỗi, phiên bản, seed) | thể hiện | chỉ mang tính minh hoạ, không ước lượng tỷ lệ |
| RQ2 xác nhận | một lịch sử tổng hợp (một seed) | lịch sử | ground truth độc lập (§4) |
| RQ2 mô tả, RQ3 trên DBMS thật | một **run** (container mới, seed mới) | **run** | các phép kiểm trong cùng run có tương quan (trạng thái dữ liệu, cache, compaction) |
| RQ4 | một run | run | — |

## 2. Cách xử lý F08 (ρ không ước lượng được khi không có sự kiện)

- **Phân tích chính ở mức run.** Đại lượng cần ước lượng là π = P(một run có ≥ 1 vi phạm), dùng **cận trên Clopper–Pearson một phía 95%** trên K run.
  - π phụ thuộc vào số phép kiểm mỗi run (m). Vì vậy m được **cố định** cho mỗi ô (qua `ops_per_run` và `read_mix`) và báo cáo kèm kết quả. Không so sánh π giữa các ô có m khác nhau.
  - Cách này **không cần biết ρ**. Mô phỏng (`stats_protocol_check.out.txt`) cho thấy độ phủ đạt mức danh nghĩa 0,95–0,98 ở ρ ∈ {0; 0,1; 0,3}.
  - Ngược lại, cận tính theo từng phép kiểm (bỏ qua cụm) chỉ phủ **0,44–0,52** khi ρ ≥ 0,1.
- **Phân tích phụ ở mức phép kiểm.** Báo cáo tỷ lệ theo phép kiểm **kèm phân tích độ nhạy**: cận trên tính với ρ ∈ {0; 0,01; 0,05; 0,1; 0,2} theo DEFF = 1 + (m − 1)ρ. **Không** ước lượng ρ từ một pilot không có vi phạm (vì ra 0/0, xem `reports/01` F08).
  - Nếu xác nhận có quan sát được vi phạm, ước lượng ICC theo ANOVA kèm khoảng tin cậy, nhưng chỉ ở mức mô tả.
- **Tách nguồn ước lượng:** chạy tự nhiên, tiêm lỗi có kiểm soát (S8, S13) và đột biến tổng hợp. Ba nguồn **không bao giờ gộp** vào một tỷ lệ.
  - Tương quan quan sát được trên đột biến **không** được dùng làm ρ của lỗi tự nhiên.

## 3. Tiêu chí đã đăng ký trước cho RQ1 (đạt / không đạt)

| Giả thuyết | Dữ liệu | Tiêu chí ★ | Cỡ mẫu tối thiểu | Căn cứ số |
|---|---|---|---|---|
| H1a soundness (lịch sử tổng hợp hợp lệ) | lịch sử hợp lệ, gồm cả bất thường được cho phép (NG). Sinh bằng một **trình mô phỏng độc lập**: thực thi tuần tự có điểm tuyến tính hoá ngẫu nhiên trong [inv, resp], kết quả INDET/ACK ngẫu nhiên. **Không** liệt kê từ 𝒮_adm, nếu không thì phép kiểm thành vòng tròn | 0 VIOLATION sai; **cận trên một phía 95%** < **1%** | **≥ 300 lịch sử cho mỗi họ hợp đồng** (sync, async) | 0/299 → 0,0100; 0/300 → 0,0099 |
| H1a trên DBMS thật (đối chứng âm S12) | run S12 | 0 VIOLATION; **cận trên một phía 95%** < **5%** | **≥ 59 run cho mỗi SUT** | 0/59 → 0,0495 (hai phía 97,5% sẽ là 0,0606) |
| H1b sensitivity | thể hiện đột biến, theo từng họ | **cận dưới một phía 95%** của tỷ lệ phát hiện ≥ **0,80** | **30 thể hiện cho mỗi họ** (cần ≥ 28/30; cận dưới 0,8047) | `stats_protocol_check.out.txt`. Nếu dùng khoảng hai phía thì 28/30 cho 0,779 < 0,80 — vì vậy phải ghi rõ là một phía |
| H1c lỗi thật | S13 | phát hiện trên 1.19.2 **và** PASS trên 1.20.2 | ≥ 10 seed cho mỗi lỗi | chỉ minh hoạ |

Với H1a và H1b: báo cáo **cả** độ chính xác trên các trường hợp quyết định được, **và** độ phủ trên toàn bộ trường hợp (tỷ lệ NOT-OBSERVABLE và UNKNOWN). Không âm thầm loại các trường hợp này khỏi mẫu số (Task 3.3).

## 4. Phân tích xác nhận cho RQ2

- **Dữ liệu xác nhận — chỉ lịch sử tổng hợp** từ trình mô phỏng độc lập (§3, H1a), có cài sẵn: bất thường được cho phép, sai số ANN (danh sách kết quả bị bỏ sót có chủ đích), cập nhật hai lệnh (Trường hợp B), thao tác INDET, và vi phạm thật. Ở đây ground truth độc lập với cả phương pháp lẫn baseline.
  - Run S12 và S11 trên DBMS thật **không** thuộc họ xác nhận: ground truth của chúng giả định DBMS đúng và hợp đồng đúng như mô tả, nên phép so sánh là vòng tròn (M7.2). Chúng là **phép kiểm hợp lý** (sanity check), chỉ mô tả.
- **Chỉ số chính, dạng số đếm (M7.1):** với mỗi lịch sử h và chiến lược s ∈ {đầy đủ, B1, B2, B3, B4}:
  - FA_s(h) = **số** phán quyết VIOLATION sai trên 1.000 phép kiểm;
  - MD_s(h) = **số** vi phạm thật bị bỏ sót trên 1.000 phép kiểm.
  - Dùng số đếm, không dùng tỷ lệ trên số VIOLATION, nên không có trường hợp 0/0.
- **So sánh:** Δ_b(h) = FA_b(h) − FA_đầy đủ(h), ghép cặp theo lịch sử.
  - Khoảng tin cậy: bootstrap theo lịch sử, 10.000 lần lấy mẫu lại, seed cố định.
  - Giá trị p: kiểm định hoán vị đổi dấu trên Δ_b.
- **Họ giả thuyết xác nhận:** 4 baseline × 2 họ hợp đồng (sync, async) = **8** kiểm định, hiệu chỉnh **Holm** ở α = 0,05. Mọi so sánh khác là khám phá và phải ghi nhãn như vậy.
- **Run thật:** báo cáo số trường hợp bất đồng giữa các chiến lược. Lấy ngẫu nhiên **20 trường hợp bất đồng cho mỗi baseline** (★, giảm từ 50 vì lý do khả thi) để 2 người thẩm tra độc lập, báo cáo Cohen's κ.

## 5. RQ3 — mô tả, có cận

- **Ô = (SUT, profile, kịch bản)**, vì mỗi run sinh dữ liệu cho mọi thuộc tính (M7.6). Với mỗi ô và mỗi thuộc tính: số run có ≥ 1 VIOLATION-V và số run có ≥ 1 VIOLATION-R, trên tổng K run, kèm cận Clopper–Pearson một phía.
- Decisive rate = (PASS + PASS-COND + VIOLATION-*) / (số trường hợp áp dụng được), cũng theo từng ô.
- **Cỡ mẫu ★:** mặc định K = 59 run cho mỗi ô xác nhận (cận 5% khi không có vi phạm). Số ô được chốt tại G4 theo thời gian chạy đo trong pilot:
  - ví dụ: 3 phút/run × 59 run ≈ 3 giờ/ô; ngân sách khoảng 60 giờ máy → tối đa khoảng 20 ô.
  - **Cập nhật Phase 2 (đo thật, `reports/P2-02`):** một run cơ sở (5.000 thao tác, 4 client, PG) chạy khoảng 2,3–2,6 s, cộng khoảng 0,3 s nạp dữ liệu. Thời gian máy chạy DBMS vì vậy không còn là ràng buộc. Ràng buộc mới là thời gian chạy của checker trên lịch sử, sẽ đo ở Phase 3 (RQ4).
  - Ô nào không đủ ngân sách thì **giảm số ô**, không giảm K.

## 6. RQ4 — chi phí

- Mỗi cấu hình chạy ≥ 10 lần. Bật/tắt ghi vết được **xen kẽ** (ABAB) trên cùng máy, để kiểm soát trôi hiệu năng.
- Báo cáo trung vị, khoảng tứ phân vị, p50/p95/p99 của độ trễ, thông lượng, thời gian và bộ nhớ đỉnh của checker theo độ dài lịch sử.
- Chỉ mô tả. Không so hiệu năng giữa các DBMS (`reports/06` R8).

## 7. Khám phá và xác nhận

| Giai đoạn | Dải seed | Vai trò |
|---|---|---|
| Smoke, unit, fixture | 0–999 | phát triển |
| Pilot (Phase 3, Phase 4) | 1.000–49.999 | **khám phá**: chọn tham số, đo thời gian, hiệu chuẩn dung sai |
| Thẩm định khung kiểm thử (Phase 3: RQ1) | 50.000–99.999 | chỉ dùng cho thẩm định oracle; không dùng cho RQ3 |
| Xác nhận (Phase 5) | ≥ 100.000, chưa dùng bao giờ | **xác nhận**: giao thức đã đóng băng ở G4 |

- Không gộp dữ liệu pilot vào dữ liệu xác nhận.
- Bộ mô phỏng có không gian seed riêng, cùng danh sách các seed đã dùng: `experiments/SEED_MANIFEST.json` (Task E4). Seed 20261126 của corpus mô phỏng v1 là seed phát triển cũ, **bị loại** khỏi mọi phân tích xác nhận dù giá trị số của nó lớn.
- Mọi sai lệch sau khi đóng băng được ghi vào `reports/17` kèm lý do.
- Không có quy tắc dừng thích ứng: cỡ mẫu cố định từ trước.

## 8. Tiêu chí loại run

**Loại** một run (kèm log lý do, giữ nguyên dữ liệu thô) **chỉ khi**:
1. container hoặc DBMS bị khởi động lại ngoài ý muốn trong lúc run;
2. cấu hình thực tế khác manifest (Cổng 0);
3. harness gặp lỗi nội bộ (exception của harness, không phải của DBMS).

Không bao giờ loại run vì kết quả của nó, kể cả run có VIOLATION. Số run bị loại được báo cáo theo từng ô.

## 9. Đối chiếu với Tiến độ v1

| v1 | Bản 1.0 |
|---|---|
| Ước lượng ρ và DEFF từ pilot (Bảng C.2) | Không ước lượng ρ khi không có sự kiện. Dùng phân tích chính theo run (không cần ρ), cộng độ nhạy theo ρ |
| Bảng 16 (đúng về số học) | Giữ làm minh hoạ cho phân tích phụ |
| Không có hiệu chỉnh so sánh bội | Holm cho họ 8 kiểm định của RQ2; mọi so sánh khác ghi nhãn khám phá |
| 7 tham số "xác định qua pilot" | Các ngưỡng chính được chốt **ngay bây giờ** (★, đóng băng ở G4). Pilot chỉ chọn số ô và hiệu chuẩn dung sai |
