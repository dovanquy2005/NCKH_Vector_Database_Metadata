# P2-11 — Đánh giá các đóng góp đang hình thành (Task K)

- **Ngày:** 2026-11-26. Cuối Phase 2, trước G2.
- **Đánh số:** C1–C4 dưới đây là đánh số **mới** của Phase 2. Bảng cuối tài liệu ánh xạ sang C1–C6 của Tiến độ v1 / `reports/03` §4.
- **Thang mức độ của phát biểu:**
  - **S0**: chưa có bằng chứng.
  - **S1**: minh hoạ, có ví dụ chạy được.
  - **S2**: bằng chứng phát triển (dữ liệu đã thấy, cùng tác giả).
  - **S3**: thẩm định độc lập (corpus chưa thấy, oracle độc lập).
  - **S4**: xác nhận (giao thức đóng băng).
- **Quy tắc:** không đóng góp nào được phát biểu mạnh hơn mức hiện có. Không phát biểu "đầu tiên" nào trước khi đóng G0-3.

---

## C1. Ngữ nghĩa "tập trạng thái chấp nhận được" cho phép đọc điểm và phép đọc vị từ xấp xỉ dưới đồng thời

| Mục | Nội dung |
|---|---|
| RQ | RQ1 (nền của oracle); gián tiếp RQ2 |
| Bằng chứng hiện có | `specs/01` 1.1 (𝒮_adm, Must/May, ⇒f, →o, settle, bằng chứng rowcount, Must suy ra từ phép đọc trước). Nguyên mẫu đúng với phép liệt kê trực tiếp trên 800 lịch sử. Đối chiếu 600 lịch sử sim v1: **0 dương tính giả**, bỏ sót 6/275 so với linearizability toàn cục (đúng thiết kế). Có 6 ca hồi quy về bằng chứng đến sau |
| Bằng chứng còn thiếu | Hai model độc lập A/B (G0-5). Corpus validation chưa thấy. Hợp đồng async trên Qdrant thật |
| Công trình liên quan | Linearizability (Herlihy–Wing), Porcupine/Knossos (thao tác `:info` / INDET); Adya, Elle (đọc chính xác); Emme/Vbox (vị từ **chính xác**) |
| Giải thích thay thế | "Chỉ là linearizability theo khóa cộng thêm lọc." Phản bác một phần: P3/P4 cần PossElig/MustIn/n_min trên *tập* khóa, mà linearizability theo từng khóa không nói được. Nhưng phần GET thì **đúng là** suy ra được từ P8; phải nói rõ điều này |
| Baseline | P8 (Porcupine) cho phần một khóa; B3/B4 cho phần không xét hợp đồng / không xét đồng thời |
| Thí nghiệm thẩm định | E1 và E2 (`reports/P2-12`), trên corpus validation |
| Điều kiện bác bỏ | Một lịch sử hợp lệ đã được kiểm chứng mà bị gán VIOLATION dưới đặc tả đã đóng băng. Hoặc A và B bất đồng mà không giải thích được bằng mơ hồ đặc tả |
| **Mức hiện tại** | **S2.** Phần GET có S3 một phần (đối chiếu với brute-force độc lập trên 600 lịch sử), nhưng chỉ ở mức 2 khóa / 18 thao tác |

## C2. Quy lỗi theo hợp đồng với nhãn nguồn gốc (V / V(c) / R / NG / NA)

| Mục | Nội dung |
|---|---|
| RQ | RQ2, RQ3 |
| Bằng chứng hiện có | `specs/02` 24 claim, 4 profile. P1-b đã đóng bằng đọc mã v0.8.7. Smoke A1–A6 xác nhận 6 giả định. Checker phát ra VIOLATION-V và VIOLATION-R riêng, APP-INVARIANT tách khỏi DBMS (S6: 18/18 khớp với số đếm thủ công) |
| Bằng chứng còn thiếu | Hai người gán nhãn độc lập và Cohen's κ (`reports/03` §4). Chưa có ca nào trong đó nhãn đổi lớp phán quyết trên dữ liệu **thật** (mọi run thật đều 0 vi phạm). Chưa chạy Qdrant |
| Công trình liên quan | Jepsen (so với cam kết của nhà cung cấp; không có VDBMS) |
| Giải thích thay thế | "Nhãn chỉ là chú thích, không đổi kết quả." Đúng với PG trong Phase 2. Giá trị chỉ lộ ra khi có bất thường. Ứng viên tốt nhất là Qdrant `wait=false` (NG staleness hoặc V(c) ordering) |
| Baseline | B3 (oracle chính xác, không xét hợp đồng) |
| Thí nghiệm thẩm định | E3 (RQ2, lịch sử tổng hợp async) và E5 (Qdrant, S11 profile) |
| Điều kiện bác bỏ | Trên corpus async, B3 cho cùng phán quyết với phương pháp đầy đủ (khoảng tin cậy của Δ chứa 0) |
| **Mức hiện tại** | **S1** (minh hoạ bằng sim v2 async 10/10 và S6 APP-INVARIANT) |

## C3. Tách vi phạm nhất quán khỏi sai số xấp xỉ của ANN (lõi, bất đối xứng "ANN chỉ bỏ sót")

| Mục | Nội dung |
|---|---|
| RQ | RQ2 (chính), RQ1 |
| Bằng chứng hiện có | `reports/P2-13`. S12 thật: 800 sai khác ANN, **0** bị quy sai thành vi phạm, trong khi B1 báo 600. Ca 4 tổng hợp: vi phạm và ANN-MISS được báo riêng. Ca 6: trạng thái không so sánh được, B1 báo nhầm, checker không |
| Bằng chứng còn thiếu | Ca thật có vi phạm (chỉ có thể có qua cài lỗi). Qdrant HNSW. Corpus tổng hợp có cài sai số ANN để đo FA/MD theo `specs/08` §4. Đối chứng âm khi hạ `ef_search` |
| Công trình liên quan | Recall vs. exact trên dữ liệu tĩnh (Amanbayev'26, FANNBench); recall-bounded staleness (arXiv:2610.15130, thiết kế chỉ mục); VDBFuzz (oracle crash; tự nêu oracle đúng là việc tương lai) |
| Giải thích thay thế | "B1 là baseline rơm." Biện pháp: B1 tương ứng với cách đo recall đã công bố. Thêm B2 (nguyên văn Tiến độ v1) |
| Baseline | B1, B2 |
| Thí nghiệm thẩm định | E3 (8 kiểm định, Holm) và đối chứng âm `ef_search` trong E5 |
| Điều kiện bác bỏ | Mọi khoảng tin cậy của Δ_B1, Δ_B2 chứa 0. Hoặc phương pháp gán VIOLATION cho một sai khác chỉ do ANN trên corpus có ground truth |
| **Mức hiện tại** | **S1–S2.** Có dữ liệu thật (S12), nhưng chỉ có PG, chỉ có `ef_search` mặc định, và ca vi phạm chỉ là tổng hợp |

## C4. Thẩm định oracle bằng ground truth độc lập, đột biến, và tính bổ sung giữa kiểm tra cục bộ (𝒮_adm) và toàn cục (P8)

| Mục | Nội dung |
|---|---|
| RQ | RQ1, RQ4 |
| Bằng chứng hiện có | Kế toán đủ 600/600 (`reports/P2-05` A2, `P2-06`); brute-force độc lập = Porcupine 600/600. Phát hiện **mới** và có thể công bố: kiểm tra theo từng phép đọc là sound nhưng bỏ sót bằng chứng đến sau (loại A) và loại trừ do phép đọc gây ra (loại B). Hai loại này chỉ thấy được ở cấp lịch sử, nên báo cáo hai cấp (`verdicts` / `history_verdicts`). sim v2: 130/130 đột biến bị phát hiện (phát triển). Chi phí: zipf 59,9 % UNKNOWN sau 120 s, trong khi Porcupine < 1 ms/khóa |
| Bằng chứng còn thiếu | Đột biến theo `specs/08` H1b (30 thể hiện × họ) trên corpus validation. Đột biến cho SEARCH/nhóm `gid` đủ số lượng. Lỗi thật (S13) |
| Công trình liên quan | Thẩm định checker cô lập bằng lỗi đã biết (Elle, Plume, MTC); P-compositionality của Porcupine |
| Giải thích thay thế | "Loại A/B chỉ là lỗi cài đặt của nguyên mẫu." Đã loại trừ một phần: phản ví dụ tối thiểu được dựng tay (`tests/regression/late_evidence/minimal_*.json`) cho thấy đó là hệ quả của *định nghĩa* cục bộ, không phải lỗi mã |
| Baseline | Porcupine / brute-force (toàn cục) |
| Thí nghiệm thẩm định | E1, E2, E6 |
| Điều kiện bác bỏ | Một lịch sử mà P0 cục bộ gán VIOLATION trong khi brute-force nói LINEARIZABLE (mất tính sound). Hoặc H1b: cận dưới < 0,80 cho một họ áp dụng được |
| **Mức hiện tại** | **S2** cho tỷ lệ phát hiện. **S3** cho phát hiện "cục bộ ⊂ toàn cục" (dựa trên oracle độc lập), trong phạm vi corpus nhỏ |

---

## Ánh xạ với đánh số cũ

| Phase 2 | Tiến độ v1 / `reports/03` | Ghi chú |
|---|---|---|
| C1 | C3 (hệ thuộc tính P1–P8) | Đã nâng thành ngữ nghĩa hình thức, đúng điều kiện `reports/03` đặt ra |
| C2 | C1 (hợp đồng + nhãn nguồn gốc) | Vẫn ở mức phương pháp |
| C3 | C2 (oracle hai giai đoạn) | Vẫn là đóng góp chính |
| C4 | C5 (thẩm định) | Thêm phát hiện cục bộ/toàn cục |
| — | C4 (vết 16 trường), C6 (DEFF) | Không phải đóng góp (giữ quyết định của `reports/03`) |

## Kết luận

- Đóng góp chính vẫn là **C3**, với **C1** làm nền.
- Ở cuối Phase 2, **không đóng góp nào vượt mức S2** cho phần cốt lõi.
- Nguyên nhân chặn chung:
  1. thiếu hai reference model độc lập (G0-5);
  2. chưa có adapter Qdrant;
  3. chưa có corpus validation chưa từng thấy.
- **Phát biểu được phép dùng lúc này** (ví dụ cho báo cáo tiến độ):

> "Nguyên mẫu checker đã chạy trên lịch sử pgvector thật và trên dữ liệu mô phỏng. Trong dữ liệu phát triển, nó không báo nhầm sai số ANN thành vi phạm nhất quán, trong khi baseline so sánh trực tiếp với kết quả exact báo nhầm 600 trường hợp. Kết quả này chưa được thẩm định độc lập."
