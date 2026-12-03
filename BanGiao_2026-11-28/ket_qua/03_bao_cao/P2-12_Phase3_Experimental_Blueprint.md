# P2-12 — Bản thiết kế thực nghiệm Phase 3 (Task L)

- **Ngày:** 2026-11-26.
- **Trạng thái:** **BẢN NHÁP.**
  - Không ngưỡng nào ở đây được đóng băng. Các ngưỡng ★ lấy từ `specs/08` và chỉ đóng băng tại G4, trước dữ liệu xác nhận.
  - **Chưa chạy thí nghiệm xác nhận nào.**
  - Phase 3 chỉ được bắt đầu sau khi G2 = GO hoặc CONDITIONAL GO (`DECISION_LOG` D-011).

## 0. Điều kiện tiên quyết chung

| # | Điều kiện | Chặn thí nghiệm |
|---|---|---|
| PR-1 | G0-5: phân công người viết Model A, Model B, người phản biện | E0, E1–E3 (oracle cho thẩm định) |
| PR-2 | Model A và B đạt 14/14 conformance, F2–F4 không còn bất đồng chưa giải thích | E1–E3 |
| PR-3 | Đóng băng checker (gắn tag git, ghi `CHECKER_VERSION`) **trước** khi sinh corpus validation | E1–E3 |
| PR-4 | Adapter Qdrant (`src/harness/adapters/qdrant.py`) + test tích hợp | E4, E5 (phần Qdrant), E3 (phần async thật, chỉ mô tả) |
| PR-5 | Mở rộng quy mô backend (Model A) sao cho tỷ lệ UNKNOWN trên run zipf dưới ngưỡng đặt trong pilot | E5, E6 |
| PR-6 | G0-1 (duyệt phạm vi) | Toàn bộ phần **xác nhận** (Phase 5) |

## E0. Thẩm định vi sai A ↔ B (Task F)

- **Câu hỏi:** hai model độc lập có cho cùng 𝒮_adm và cùng kỳ vọng SEARCH không?
- **Đơn vị:** một truy vấn `GET`/`SEARCH` trong một bundle.
- **Corpus:**
  - sim v2 mới, seed validation của không gian seed mô phỏng (10.000–19.999, `experiments/SEED_MANIFEST.json`);
  - lịch sử PG thật đã có (chỉ mô tả).
- **Ground truth:** không có. Mỗi bất đồng được người phản biện xét theo `specs/01`.
- **Tiêu chí chấp nhận (đề xuất):** 0 bất đồng chưa giải thích. Mỗi bất đồng được giải thích thì sinh ra một QA trong `specs/QA_LOG.md` và một fixture mới.
- **Tài nguyên:** vài giờ máy. Thời gian chủ yếu là công người.

## E1. RQ1-H1a — Soundness trên lịch sử hợp lệ

- **Giả thuyết:** cận trên một phía 95% của tỷ lệ VIOLATION sai < 1 % ★.
- **Đơn vị:** lịch sử (một seed).
- **Ground truth:** hợp lệ theo cách xây dựng (witness của trình mô phỏng độc lập `tools/sim/simulate_v2.py`), kèm brute-force khi khả thi.
- **Cỡ mẫu ★:** ≥ 300 lịch sử cho mỗi họ hợp đồng (sync, async), seed validation của không gian seed mô phỏng (10.000–19.999, `experiments/SEED_MANIFEST.json`).
  - **Sim v2 hiện có (seed 900–939) không được dùng** vì đã thấy trong lúc phát triển.
- **Cần thêm vào bộ sinh:** SEARCH dưới tranh chấp vừa; nhóm `gid`; bất thường NG cho async; INDET có và không có settle.
- **Báo cáo:**
  - độ chính xác trên các trường hợp quyết định được;
  - độ phủ (tỷ lệ UNKNOWN, NOT-OBSERVABLE), **không loại khỏi mẫu số**.
- **Giới hạn:** bộ sinh v2 do một agent viết. Phải ghi rõ đây không phải người. Đề xuất một thành viên M2–M5 rà lại bộ sinh trước khi sinh corpus.

## E2. RQ1-H1b — Độ nhạy với đột biến

- **Giả thuyết:** với mỗi họ đột biến *áp dụng được*, cận dưới một phía 95% của tỷ lệ phát hiện ≥ 0,80 ★ (cần ≥ 28/30).
- **Đơn vị:** thể hiện đột biến (họ, seed).
- **Các họ đột biến:** 13 toán tử của `tools/sim/mutations.py`, cộng các toán tử còn thiếu:
  - W2 (|R| > K);
  - nhóm `gid` ở mức độ khó hơn;
  - đột biến chỉ thấy ở cấp lịch sử (loại A/B).
- **Ground truth:** `guaranteed_illegal` theo cách dựng. Toán tử nào không đảm bảo thì kiểm bằng brute-force; nếu không khả thi thì loại toán tử đó khỏi họ "áp dụng được" và ghi lý do.
- **Cỡ mẫu ★:** 30 thể hiện × mỗi họ × mỗi họ hợp đồng.
- **Quy lỗi:** báo riêng (a) *phát hiện* (có phán quyết xấu bất kỳ ở thao tác bị đột biến hoặc ở cấp lịch sử) và (b) *quy đúng thuộc tính*. Phần (b) chỉ mô tả, vì thứ tự cổng có thể quy về thuộc tính khác một cách hợp lệ (`reports/P2-09` §3).

## E3. RQ2 — Giá trị của quy lỗi theo hợp đồng so với B1–B4

- **Giả thuyết H2:** Δ_b = FA_b − FA_đầy đủ > 0 ở ít nhất một cấu hình, cho mỗi b ∈ {B1, B2, B3, B4}.
- **Đơn vị:** lịch sử tổng hợp (ghép cặp: cùng lịch sử, mọi chiến lược).
- **Ground truth:** trình mô phỏng, với bất thường được cho phép, sai số ANN cài sẵn, cập nhật hai lệnh, INDET và vi phạm thật đều được ghi nhãn khi dựng.
- **Chỉ số:**
  - FA và MD trên 1.000 phép kiểm, đếm **theo quan sát**, không theo cặp (quan sát, thuộc tính). Lý do: tránh đếm trùng như ca 3 ở `reports/P2-13`.
  - Bootstrap 10.000 lần; kiểm định hoán vị đổi dấu; Holm trên 8 kiểm định.
- **Việc cần làm trước:** cài B2, B3, B4. Hiện **chỉ có B1** (`tools/attribution_cases.py`).
- **Run thật (S11, S12):** chỉ mô tả. Lấy 20 bất đồng cho mỗi baseline để 2 người thẩm tra, báo Cohen's κ.
- **Bác bỏ:** mọi khoảng tin cậy chứa 0. Khi đó báo cáo đây là kết quả âm.

## E4. RQ1-H1c — Lỗi thật đã biết (S13)

- **Giả thuyết:** phát hiện trên Qdrant 1.19.2 và PASS trên 1.20.2, cho mỗi lỗi đã đăng ký mà kịch bản chạm tới.
- **Đơn vị:** (lỗi, phiên bản, seed); ≥ 10 seed cho mỗi lỗi. Chỉ mang tính minh hoạ.
- **Điều kiện:** PR-4. Phải xác minh bằng đọc mã / issue rằng lỗi chạm tới được bằng black-box.
- **Bác bỏ hoặc trung thực:** nếu không tái hiện được thì ghi "không tái hiện", không bỏ qua.

## E5. RQ3 — Mô tả trên DBMS thật (pilot ở Phase 3; xác nhận ở Phase 5)

- **Ô:** (SUT, profile, kịch bản).
  - PG: S2, S4, S5, S6, S8, S11 × {RC, RR, SER}, S12.
  - Qdrant: WAIT, NOWAIT, sau PR-4.
- **Đơn vị:** run (container mới, seed mới); m cố định cho mỗi ô.
- **Pilot (seed 1.000–49.999):** đo thời gian run và thời gian checker, tỷ lệ UNKNOWN, decisive rate; chọn số ô. **Không** dùng pilot để kết luận.
- **Cỡ mẫu xác nhận ★:** K = 59 run cho mỗi ô (Phase 5). Số ô do ngân sách máy quyết định.
- **Đối chứng âm C3:** S12 với `ef_search` ∈ {mặc định, thấp}. Kỳ vọng: 0 VIOLATION, ANN-MISS tăng.

## E6. RQ4 — Chi phí

- Ghi vết bật/tắt, xen kẽ ABAB, ≥ 10 lần mỗi cấu hình.
- Thời gian và bộ nhớ đỉnh của checker theo độ dài lịch sử và mức tranh chấp (uniform vs. zipf). So backend nguyên mẫu, Model A và Porcupine.
- **Dữ liệu sơ bộ đã có (Phase 2, chỉ mô tả):**
  - run thường 0,3–11 s; S12 67 s;
  - zipf không xong sau 12 phút; với giới hạn 120 s còn 59,9 % UNKNOWN.
- Chỉ mô tả; không dùng như benchmark DBMS.

## Tài nguyên ước tính (chưa cam kết)

| Hạng mục | Ước tính |
|---|---|
| Máy | 1 máy Apple Silicon, VM Docker 7,66 GiB; đủ cho PG + 2 Qdrant |
| Công người | Model A khoảng 40 giờ-người, Model B khoảng 30 giờ-người (theo `tasks/`). Người phản biện, adapter Qdrant, B2–B4: chưa ước tính chính thức (đoán thô: 10–20 giờ mỗi phần) |
| Thời gian máy | E1–E3: vài giờ (nếu chi phí checker trên lịch sử tổng hợp tương tự sim v2). E5: phụ thuộc PR-5 |

## Giới hạn chung

1. Một máy, một nút. Không suy rộng sang chế độ phân tán.
2. Ground truth của E1–E3 là tổng hợp. Mức độ giống thực tế của bộ sinh là giả định.
3. Đột biến là lỗi nhân tạo; lỗi thật (E4) quá ít để ước lượng tỷ lệ.
4. Milvus nằm ngoài phạm vi (D-006).
