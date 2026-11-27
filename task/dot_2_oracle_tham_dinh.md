# ĐỢT 2: ORACLE, HISTORY CHECKER & THẨM ĐỊNH VERIFIER (BƯỚC 4, 5 PHẦN MỀM)

- **Mục tiêu:** Hiện thực hóa toàn bộ bộ não kiểm chứng (`oracle/`, `validation/`) và **thẩm định độ tin cậy của chính Verifier** (trả lời `RQ2` và `RQ3`) trước khi kết nối vào cơ sở dữ liệu thật.
- **Yêu cầu hạ tầng:** **Chưa cần bật Docker.** Kiểm định hoàn toàn trên tập vết tổng hợp có ground-truth (`C1–C4`) và 8 nhóm đột biến.
- **Tham chiếu PDF:** Mục 2.1, Mục 3 (Bảng 6, Bảng 7, Công thức (3)), Mục 7, Mục 8.1, Mục 9.2 (Công thức (6)).

---

## Task 2.1 — Hai Mô hình Tham chiếu Độc lập (`oracle/ref_model_a.py`, `oracle/ref_model_b.py`)
- **Tham chiếu PDF:** Mục 2.1 ($\mathcal{S}_{\text{possible}} = \{S_{\text{old}}, S_{\text{new}}\}$), Mục 7.1, Mục 8.1 (Lớp bảo vệ 1).
- **Công việc cụ thể:**
  - [ ] **Model A (`ref_model_a.py` — Explicit State-Machine / Snapshot Model):**
    - Mô phỏng tường minh trạng thái CSDL $S: \mathcal{I} \rightharpoonup \mathcal{O} \cup \{\bot\}$.
    - Khi gặp thao tác `INDETERMINATE`, phân nhánh tập trạng thái khả dĩ $\{S_{\text{old}}, S_{\text{new}}\}$ (có cơ chế cắt tỉa khi trạng thái được chốt lại bởi thao tác `OK` sau đó).
    - Ở Profile A, tính tập đủ điều kiện $E(S, F)$, tính khoảng cách Cosine chính xác, phân xử hòa tất định theo `id` tăng dần.
  - [ ] **Model B (`ref_model_b.py` — Interval / Version-Set Constraint Model):**
    - Cài đặt theo cấu trúc dữ liệu và thuật toán độc lập hoàn toàn với Model A: theo dõi cửa sổ lịch sử phiên bản $\mathcal{S}_{\text{window}}(Q)$ cho từng `Object_ID` theo khoảng thời gian `[Invoke_TS, Response_TS]`.
    - Kiểm chứng `P1–P7` dựa trên ràng buộc tồn tại phiên bản hợp lệ trong cửa sổ thay vì duyệt nhánh trạng thái toàn cục.
  - [ ] **Bộ đối chiếu Differential (`validation/differential.py`):**
    - Sinh vết ngẫu nhiên và vét cạn trên không gian khóa nhỏ (2–3 khóa, 5–10 thao tác), đối chiếu kết quả Model A vs. Model B.
    - Yêu cầu: **0% bất đồng** trước khi đóng băng mã nguồn.

---

## Task 2.2 — Giao thức Hai Giai đoạn & Cây Quyết định 5 Cổng (`oracle/five_gate.py`)
- **Tham chiếu PDF:** Mục 3.1 (Bảng 7), Mục 3.2 (Công thức (3)), Mục 9.2 (Công thức (6)).
- **Công việc cụ thể:**
  - [ ] Cài đặt đúng logic tuần tự **5 Cổng Quyết định**:
    1. **Cổng 1 (Trạng thái ghi):** `Operation_Status(U) == INDETERMINATE` $\Rightarrow$ gán `INDETERMINATE`, giữ $\{S_{\text{old}}, S_{\text{new}}\}$.
    2. **Cổng 2 (Thời gian & Hợp đồng):** Kiểm tra `Response_TS(U) < Invoke_TS(Q)` và hợp đồng đọc thuộc `[V]`/`[V(c)]` có bắt buộc thấy $U$ không. Nếu không $\Rightarrow$ `PASS` (Permissible Stale Read) hoặc `VIOLATION-R`.
    3. **Cổng 3 (Pha 1 — Profile A Exact/GET):** Kiểm tra trên `GET(x)` / `SEARCH_EXACT(Q, F)`. Nếu thấy bản ghi vi phạm $\neg F(x)$ hoặc bản ghi đã xóa $\Rightarrow$ kết luận **`VIOLATION-V`** (lỗi `P3`/`P5` ở dữ liệu gốc).
    4. **Cổng 4 (Pha 2 — Profile B ANN):** Trên `SEARCH_ANN(Q, F, K)`:
       - Có phần tử $y$ sai bộ lọc $\neg F(y)$ $\Rightarrow$ **`VIOLATION-V`**.
       - Bỏ sót phần tử $z \in \text{TopK}_{\text{exact}}$ $\Rightarrow$ phân loại *ANN Recall Miss*, tính `Recall@K` theo công thức (6), **không** báo lỗi nhất quán.
    5. **Cổng 5 (Pha 2 — Stability):** So sánh hai truy vấn ANN lặp lại $Q_1, Q_2$ (không có ghi xen giữa). Nếu mọi phần tử đều thỏa $F$ nhưng $\text{TopK}(Q_1) \neq \text{TopK}(Q_2)$ $\Rightarrow$ tính chỉ số **Jaccard** $J(Q_1, Q_2)$ theo công thức (3), giữ **`PASS`**.
  - [ ] Kiểm tra đầy đủ 6 `ObservationCapabilities` (Bảng 4) trước khi phán quyết; nếu thiếu kênh bắt buộc thì trả `NOT-OBSERVABLE / N/A` kèm mã lý do.
  - [ ] Đóng gói kết quả vào `VerdictRecord` (**đủ 8 trường truy vết**).

---

## Task 2.3 — Bộ Kiểm tra Tuyến tính hóa Từng khóa `P8` (`oracle/linearizability.py`)
- **Tham chiếu PDF:** Mục 3 (Bảng 6 — `P8`, Quy tắc kích hoạt `P8`), Mục 7.1, Mục 7.2 (`UNKNOWN`).
- **Công việc cụ thể:**
  - [ ] Cài đặt bộ lọc đầu vào: chỉ chấp nhận các thao tác **đơn khóa** (`INSERT`, `UPSERT_*`, `UPDATE_*`, `DELETE`, `GET`); tự động từ chối/cảnh báo nếu có `SEARCH_ANN` đa khóa lẫn vào.
  - [ ] Phân nhóm lịch sử theo từng `Object_ID` (Per-Key) để kiểm tra độc lập.
  - [ ] Cài đặt thuật toán kiểm tra tuyến tính hóa (Wing-Gong / DFS + memoization theo tập thao tác đã tuyến tính hóa) bảo toàn $\text{op}_1 \prec_{\text{rt}} \text{op}_2 \Rightarrow \text{op}_1 \prec_{H_{\text{seq}}} \text{op}_2$, hỗ trợ đúng thao tác `INDETERMINATE` (có thể đã hoặc chưa xảy ra).
  - [ ] **Nguyên tắc Soundness-First:** Bắt buộc cài ngân sách thời gian (`max_time_ms`) và ngân sách không gian trạng thái (`max_states`). Khi chạm trần trước khi tìm được phán quyết, **bắt buộc trả `UNKNOWN`** (tuyệt đối không gộp vào `PASS`).
  - [ ] Ghi lại thống kê: kích thước vết, số trạng thái đã duyệt, thời gian duyệt (phục vụ vẽ đường cong `Decisive Rate` cho `RQ4`).

---

## Task 2.4 — Bộ Rút gọn Vết Lỗi Delta Debugging (`oracle/delta_debug.py`)
- **Tham chiếu PDF:** Mục 1.2 (`RQ5`), Mục 7.3 (Trường #8 `reduction`), Mục 9.3 (`minimized_traces/`).
- **Công việc cụ thể:**
  - [ ] Cài đặt thuật toán `ddmin` rút gọn chuỗi `Operation_ID` trong một lịch sử có `VIOLATION` xuống vết phản ví dụ tối giản vẫn tái hiện đúng nhãn vi phạm trên Oracle.
  - [ ] Đảm bảo bảo toàn ràng buộc nhân quả cơ bản (không cắt mất bước khởi tạo bản ghi cần thiết nếu không còn tái hiện được).
  - [ ] Hỗ trợ xuất vết tối giản ra `minimized_traces/<verdict_id>.jsonl`.

---

## Task 2.5 — Tập Vết Giả lập Ground-Truth `C1–C4` (`validation/corpus_c1_c4.py`)
- **Tham chiếu PDF:** Mục 1.2 (`RQ2`), Mục 8.1 (Lớp bảo vệ 2).
- **Công việc cụ thể:**
  - [ ] Xây dựng bộ sinh 4 tập vết chuẩn hóa có nhãn ground-truth:
    - **`C1` (Valid Atomic / SERIALIZABLE):** Lịch sử hợp lệ, bao gồm cả abort `SQLSTATE 40001` $\Rightarrow$ Verifier bắt buộc trả **`PASS`** (đo `FPR`).
    - **`C2` (Injected Violations):** Cấy chủ đích lỗi *torn object* (`P2`), *filter bypass* (`P3`), *stale delete* (`P5`), *missing record* (`P1`), *non-linearizable read* (`P8`) $\Rightarrow$ bắt buộc trả **`VIOLATION-V`** (đo `FNR`).
    - **`C3` (Legitimate Stale Reads & ANN Drift):** Đọc cũ hợp lệ dưới `Eventual`/`Bounded`/`wait=false`, bỏ sót Top-K trên ANN, hoặc xê dịch Top-K giữa $Q_1, Q_2$ $\Rightarrow$ bắt buộc trả **`PASS`** (kiểm soát `FPR` chống bắt oan).
    - **`C4` (Ambiguous Timeouts / WCF Errors):** Lệnh ghi `INDETERMINATE` có thể partial apply $\Rightarrow$ bắt buộc trả **`INDETERMINATE`**.
  - [ ] Tính tự động báo cáo `FPR`, `FNR`, `Decisive Rate`, `Inconclusive Rate`.

---

## Task 2.6 — Kiểm thử Đột biến 8 Nhóm Lỗi (`validation/mutants.py`)
- **Tham chiếu PDF:** Mục 1.2 (`RQ3`), Mục 8.1 (Lớp bảo vệ 3), Mục 9.2 (`Mutation Sensitivity`).
- **Công việc cụ thể:**
  - [ ] Cài đặt trình tạo đột biến (Mutant Harness) phủ đủ **8 nhóm lỗi**:
    1. **Semantic:** Nhầm lẫn mức nhất quán / đánh đồng `[R]` thành `[V]`.
    2. **State:** Mất trạng thái hoặc ghi đè sai khóa.
    3. **Atomicity:** Phá vỡ nguyên tử vector–metadata (sinh torn state `(V1, M0)`).
    4. **Filter:** Bỏ sót điều kiện lọc hoặc sai logic `NULL`/khoảng số học.
    5. **Visibility:** Đọc thấy bản ghi đã xóa sau `COMMIT`/`wait=true`/`GuaranteeTs`.
    6. **Concurrency:** Đảo thứ tự cập nhật đồng thời / lost update.
    7. **Recovery:** Mất dữ liệu đã xác nhận sau mô phỏng crash `R1–R2`.
    8. **Observation:** Thiếu `TAG`, vi phạm $\delta \le 2\varepsilon$, lệch đồng hồ.
  - [ ] Lập danh sách tường minh và **đóng băng** các đột biến tương đương / `N/A` (loại khỏi mẫu số khi tính `Killed / Applicable`).
  - [ ] Xuất báo cáo `mutation_report.json` theo từng nhóm kèm khoảng tin cậy.

---

## Task 2.7 — Module Thống kê Cụm DEFF (`validation/stats_deff.py`)
- **Tham chiếu PDF:** Mục 8.3 (Công thức (4), (5), Bảng 16), Phụ lục C.2.
- **Công việc cụ thể:**
  - [ ] Cài đặt tính $n_{\text{ind}} = \lceil \ln(\alpha) / \ln(1 - p) \rceil$, quy tắc `Rule-of-Three` ($p_{\text{upper}} \approx 3 / n_{\text{ind}}$).
  - [ ] Cài đặt ước lượng hệ số tương quan nội cụm $\rho$ (ANOVA / ICC) từ kết quả nhiều run Pilot, tính $\text{DEFF} = 1 + (m - 1)\rho$, $N_{\text{clustered}} = \lceil n_{\text{ind}} \times \text{DEFF} \rceil$, và $K_{\text{runs}} = \lceil N_{\text{clustered}} / m \rceil$.
  - [ ] Cài đặt khoảng tin cậy nhị thức có hiệu chỉnh cụm (Wilson / Clopper-Pearson hiệu chỉnh kích thước mẫu hiệu dụng).
  - [ ] Unit test kiểm chứng khớp 100% các con số trong **Bảng 16** của PDF.

---

## Tiêu chí Nghiệm thu Đợt 2 (Acceptance Gate 4 & 5 — phần mềm)
- [ ] Model A và Model B đạt **100% đồng thuận** trên toàn bộ tập kiểm thử đối chiếu.
- [ ] Trên `C1` và `C3`: **`FPR = 0%`** (không báo oan bất kỳ ca hợp lệ nào).
- [ ] Trên `C2`: **`FNR = 0%`** (phát hiện đủ mọi lớp lỗi mục tiêu).
- [ ] Trên `C4`: Trả về **`INDETERMINATE`** chính xác 100%.
- [ ] `stats_deff.py` tái tạo khớp hoàn toàn Bảng 16.
- [ ] Đóng băng mã nguồn Verifier & danh mục đột biến tương đương trước khi chuyển sang Đợt 3.
