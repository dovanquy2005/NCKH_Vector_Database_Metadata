# 07 — Nhật ký thay đổi phương pháp (Tiến độ v1 → đặc tả 1.0)

- Ngày: 2026-11-26 (Phase 1).
- Mỗi dòng ghi: vị trí trong v1, thay đổi, lý do (mã phát hiện ở `reports/01`, mã claim ở `specs/02`), nơi định nghĩa mới, trạng thái.
- Trạng thái:
  - **SPECIFIED**: đã có định nghĩa mới;
  - **TESTED-SPEC**: đã có thêm test trên lịch sử tối thiểu (`specs/executable`; 13/13 ở bản 1.0, 29/29 ở bản 1.1);
  - **OPEN**: còn mở.

## A. Mô hình và ngữ nghĩa

| # | v1 (trang) | Thay đổi | Lý do | Định nghĩa mới | Trạng thái |
|---|---|---|---|---|---|
| M1 | O = (id, v, m, τ), tr.4 | Phiên bản vector và metadata tách riêng: trạng thái = (vid, mid). τ thay bằng `m_wid` | N3 | specs/01 §1 | SPECIFIED |
| M2 | 𝒮_possible = {S_old, S_new}, tr.5 | Thay bằng 𝒮_adm(Q, k) tính từ Must/May, ràng buộc →ₚ và tiền điều kiện suy từ rowcount | F06, F07 | specs/01 §4–5 | TESTED-SPEC |
| M3 | Trạng thái thao tác OK / ABORTED / INDETERMINATE, tr.6 | Thêm `ACK` (Qdrant `wait=false`); đổi ABORTED thành `FAIL`; lỗi WCF và `wait_timeout` là INDET | QD-02, QD-05 | specs/01 §3 | SPECIFIED |
| M4 | Công thức (2a)/(2b), tr.5 | Bỏ việc liệt kê tập quan sát; tập này được tính từ lịch sử. (V₀, M₁) theo thứ tự thời gian thực là VIOLATION | F07 | specs/01 §5.5 | TESTED-SPEC |
| M5 | — | Hồ sơ hợp đồng là tham số của 𝒮_adm: `sync_linearizable`, `async_ordered`, `txn_snapshot` | 02 | specs/01 §7, specs/02 | SPECIFIED |
| M6 | — | Nêu rõ tính bất đối xứng của ANN làm cơ sở cho C2 (dưới dạng giả thuyết) | 03 §4 | specs/01 §6.3 | TESTED-SPEC |

## B. Thuộc tính

| # | v1 | Thay đổi | Lý do | Mới | Trạng thái |
|---|---|---|---|---|---|
| P-1 | P1, tr.7 | Tách P1a [V, chỉ PG], P1b, P1c. Cấm suy "không tồn tại" từ top-K | F04, F10 | specs/03 | TESTED-SPEC (P1b, P1c); P1a chờ PG thật |
| P-2 | P2 | Định nghĩa bằng 𝒮_adm; bắt buộc đọc VEC + META trong một phản hồi | F07, N5 | specs/03 | TESTED-SPEC |
| P-3 | VIOLATION-APP | Đổi thành thuộc tính P2-APP với bất biến gid; nhãn APP-INVARIANT | F07 | specs/03 | TESTED-SPEC |
| P-4 | P3 với 𝒮_window | P3-weak và P3-strong trên 𝒮_adm | F06 | specs/03 | TESTED-SPEC |
| P-5 | P4 chỉ so số lượng; phân xử hòa theo id | MustIn theo tập, dung sai hòa τ; mode ann → ANN-MISS | F05, N2 | specs/03, specs/01 §6.2 | TESTED-SPEC |
| P-6 | P5; Cổng 3 dùng GET | GET trả về khóa sau khi khóa ra khỏi bộ lọc là đúng; chỉ metadata cũ mới là vi phạm | N1 | specs/03, specs/06 §2 | TESTED-SPEC |
| P-7 | P6 dựa trên TAG | Nguồn gốc giá trị dựa trên giải mã vector và `m_wid` | N3 | specs/03, specs/07 §4 | SPECIFIED |
| P-8 | P7 | Thu hẹp còn P7a (đọc thấy ghi của mình) và P7b (đọc đơn điệu, một người ghi) | 05 | specs/03 | SPECIFIED |
| P-9 | P8 | Hoãn | D-004 | — | OPEN (Task 2.9) |
| P-10 | — | Thêm W (trùng khóa, > K, kiểm score, thứ tự) | Task 3.1 ("duplicate", "invalid distance") | specs/03 | TESTED-SPEC (một phần) |

## C. Hợp đồng và nhãn

| # | v1 | Thay đổi | Lý do | Mới |
|---|---|---|---|---|
| C-1 | PG-05 [R] mâu thuẫn P1 [V] | PG-05a [V] và PG-05b [CODE] | F10, 02 | specs/02 |
| C-2 | P2 × Qdrant [V(c)]/[R] | [R] (QD-01b không được tài liệu xác nhận) | 02 | specs/02 applicability |
| C-3 | — | Thêm nhãn **CODE** (chỉ xác minh qua mã nguồn) và **NG** (tài liệu nói rõ là không đảm bảo) | 02 | specs/02 |
| C-4 | E03, E09 (cho QD-03), E14 (cho MV-06), E16 | Thay hoặc đánh dấu | 02 §6 | evidence_registry.csv |
| C-5 | Phiên bản PG 18 / pgvector 0.8.6 / Qdrant 1.19.x / Milvus 2.6.25 | PG 18.7 / pgvector 0.8.7 / Qdrant 1.19.2 (đối chứng 1.20.2) / Milvus ngoài phạm vi | D-002 | specs/02 pinned_versions |
| C-6 | MV-06 "lộ trình 3.0", nullable 2.6.18+ | Ghi là CONTRADICTED; Milvus ngoài phạm vi | 02 §5 | evidence_registry.csv |

## D. Oracle, phán quyết, kịch bản

| # | v1 | Thay đổi | Lý do | Mới |
|---|---|---|---|---|
| O-1 | Cây 5 cổng, tr.8 | Quy trình 7 cổng (0–6), có tiền điều kiện, W, nguồn gốc, 𝒮_adm, completeness, giữa các phép đọc, ứng dụng | N1, F05, N2 | specs/06 §2 |
| O-2 | 7 nhãn, tr.13–14 | 9 nhãn: thêm PASS-COND (thay nghĩa INDETERMINATE), ANN-MISS/SHORTFALL; APP-INVARIANT thay VIOLATION-APP | — | specs/06 §3 |
| O-3 | Vết 16 trường | 21 trường, không còn được gọi là đóng góp; bỏ Observed_Version (dữ liệu suy ra); thêm `contract_id`, `rowcount`, `opid`, `plan`, `txn_id`, `wid`/`gid` | D-003 | specs/06 §1 |
| O-4 | Không có baseline | B1–B4 | RQ2 | specs/06 §7 |
| O-5 | Hai reference model "độc lập" (chung chung) | Quy định cụ thể: người viết, phần được và không được dùng chung, ba nguồn so sánh | Task 2.6 | specs/06 §6 |
| S-1 | S1–S11; Bảng C.1 thiếu S7; S4 và S11 mâu thuẫn | Ma trận CSV là nguồn chân lý duy nhất; S7 là khám phá; S9, S10 hoãn; thêm S12 (đối chứng âm), S13 (lỗi thật), S14 (VACUUM) | F11 | specs/04, specs/05 |
| S-2 | Không có tham số workload | Bảng tham số, giá trị cơ sở, thiết kế OFAT cộng 2 tương tác, hai dải seed | F02 | specs/04 §3 |
| S-3 | Bảng 12: chỉ mục, lược đồ | Thêm `m_wid`, `batch_id`; bỏ NULL; payload index tạo trước khi nạp dữ liệu | QD-11, N3 | specs/04 §2 |

## E. Dung sai và thống kê

| # | v1 | Thay đổi | Lý do | Mới |
|---|---|---|---|---|
| N-1 | ε theo 4·√d·u | PG: ε_dec = 0 (bit-exact, cần smoke test xác nhận). Qdrant: ε_dec = 1e-4; δ_min = 0,1; τ_score = 1e-4 (cận γ_d); τ = 2e-4 | F09 | specs/07 |
| N-2 | Ước lượng ρ/DEFF từ pilot | Phân tích chính theo run (độ phủ đạt danh nghĩa trong mô phỏng); DEFF chỉ dùng cho phân tích độ nhạy | F08 | specs/08 §2 |
| N-3 | Không hiệu chỉnh so sánh bội | Holm cho họ 8 kiểm định của RQ2 | F08 | specs/08 §4 |
| N-4 | Ngưỡng "xác định qua pilot" | Ngưỡng đăng ký trước: H1a < 1% (≥ 300 lịch sử), S12 < 5% (≥ 59 run), H1b cận dưới ≥ 0,80 (30 thể hiện/họ) | Task 1.7 | specs/08 §3 |
| N-5 | Hiệu năng không được đo | RQ4: chi phí ghi vết và checker, chạy xen kẽ ABAB | F12 | specs/08 §6 |

## F. Trích dẫn

| # | v1 | Thay đổi | Lý do |
|---|---|---|---|
| R-1 | "412 PR của 4 VDBMS…", tr.15 | Sửa theo số liệu gốc; trích bản Internetware '26 | N6 |
| R-2 | APA [1]–[18] và IEEE [1]–[8] lẫn lộn | Một danh mục IEEE duy nhất trong Tiến độ v2; chỉ giữ tài liệu được trích | F13 |
| R-3 | Elle 2020/2021 | 2021 | 03 A2 |

## G. Còn mở sau Phase 1

- P8 (Task 2.9).
- Snapshot chung cho tập kết quả SEARCH.
- S13: xác nhận cách kích hoạt #11075 và #11101.
- PG-07 (bit-exact): cần smoke test xác nhận.
- Cách pgvector tích luỹ khi tính khoảng cách (W3) — NOT VERIFIED, không ảnh hưởng kết luận.

---

## H. Phản biện độc lập đặc tả 1.0 và các sửa đổi ở bản 1.1

- **Phản biện:** một agent chưa từng tham gia viết đặc tả đọc `specs/01`–`08` và nguyên mẫu, rồi cố dựng các lịch sử khiến checker phán sai.
- **Kết quả:** 1 lỗi Critical, 5 High, 8 Medium, 8 Low.
- **Lưu trữ:** báo cáo và probe ở `reports/evidence/phase1_review/`. Probe viết cho API của v1.0 nên không chạy được với v1.1. Mỗi probe đã được chuyển thành test hồi quy trong `test_minimal_histories.py`.
- **Trạng thái xử lý:**
  - **FIXED**: đã sửa trong đặc tả và nguyên mẫu, có test;
  - **FIXED-SPEC**: đã sửa trong đặc tả, chỉ kiểm được ở Phase 2;
  - **ACCEPTED-OPEN**: đã chấp nhận, còn mở.

| Mã | Mức | Vấn đề | Xử lý | Nơi sửa | Trạng thái |
|---|---|---|---|---|---|
| C1 | Critical | Tiền điều kiện INSERT trên Qdrant chưa kiểm chứng làm 𝒮_adm = ∅ | Tiền điều kiện chỉ suy từ bằng chứng (`rowcount`). Thêm claim QD-12 (NOT VERIFIED). Kịch bản lõi Qdrant không dùng INSERT | specs/01 §2, specs/02, specs/04 §3; `ReviewC1InsertPrecondition` | FIXED |
| H1 | High | Cửa sổ snapshot của txn_snapshot neo sai câu lệnh | Bỏ PG-TXN-RR khỏi phạm vi; P1a dùng một câu lệnh SQL. Ghi lại định nghĩa đúng (`SELECT pg_current_snapshot()`) để dùng sau này | specs/01 §7, specs/02, specs/03, specs/04 | FIXED-SPEC |
| H2 | High | Thao tác INDET không có giới hạn thời gian → UNKNOWN, hoặc giá trị cũ "sống lại" vẫn được chấp nhận | Thêm `settle` (PG: `pg_terminate_backend` + thăm `pg_stat_activity`); tách cạnh ép buộc ⇒f với cạnh thứ tự →o; Qdrant `wait_timeout` kèm `opid` → ACK (QD-13) | specs/01 §3–4, specs/06 §1; `ReviewH2SettleTime` | FIXED (cơ chế PG chờ smoke test) |
| H3 | High | Chưa có quy tắc quy một quan sát vi phạm cho thuộc tính nào; đọc cũ dưới QD-WAIT bị gắn R | Thêm **P0 (freshness)** và quy tắc thứ tự ưu tiên: mỗi quan sát chỉ quy cho một thuộc tính | specs/03, specs/02, specs/06; `ReviewH3Attribution`, `_charge` | FIXED |
| H4 | High | APP-INVARIANT bắn ra ở các thao tác cập nhật đứng riêng | Định nghĩa bằng nhóm nguyên tử: obs ∈ 𝒮_adm \ 𝒮_adm^grp | specs/03, `group_atomic`; `ReviewH4GroupAtomicity` | FIXED |
| H5 | High | Mode exact trên PG không được bảo đảm (`SET LOCAL` ngoài giao dịch không có tác dụng; plan chỉ lấy mẫu) | Kết nối exact riêng với `SET` ở mức phiên; `EXPLAIN` mọi mẫu câu truy vấn; Cổng 0(c) bắt buộc. Ground truth do harness tính | specs/06 §2, §5 | FIXED-SPEC |
| M1 | Med-High | Kiểm từng phép đọc riêng bỏ sót đảo ngược mới → cũ và INDET "lật" | Must suy ra từ phép đọc trước (`forced_writes`, `check_gets`) | specs/01 §5.5; `ReviewM1ReadInducedMust` | FIXED |
| M2 | Medium | Nhiều thuộc tính chưa chạy được | Thêm W3, W4, n_min, ANN-SHORTFALL, `decode_vec`, `monotonic_reads`, `recall_quiescent`. Bảng ở specs/03 ghi rõ phần nào phải chờ Phase 2 | semantics.py; 7 test mới | FIXED (P1a: Phase 2) |
| M3 | Medium | `permitted_anomaly` chưa có định nghĩa vận hành | obs ∈ 𝒮_adm(hợp đồng) ∧ obs ∉ 𝒮_adm(sync, ACK như OK); B3 định nghĩa theo đó | specs/06 §3, §7 | FIXED |
| M4 | Medium | Retry "cùng `wid`" mâu thuẫn với tính duy nhất của `wid` | `wid` duy nhất cho mỗi lần ghi **logic**; thêm `retry_of`; giải mã theo `wid` | specs/01 §1, specs/07 §2/§4; `ReviewM4DecodeByWid` | FIXED |
| M5 | Medium | S7 kiểm atomicity nhiều khóa, vốn ngoài mô hình | Hoãn S7 | specs/04, specs/05 | FIXED |
| M6 | Medium | Thao tác ACK có thể "thất bại về sau" | Thêm giả định [A-ACK]; Cổng 0(e) kiểm dữ liệu đầu vào | specs/01 §3, specs/02, specs/06 | ACCEPTED-OPEN (là giả định, cần smoke test) |
| M7 | Medium | Thống kê: 0/0; ground truth vòng tròn; tính độc lập của bộ sinh lịch sử; π phụ thuộc m; không ghi rõ cận một phía; định nghĩa ô | Đổi sang số đếm; họ xác nhận RQ2 chỉ dùng dữ liệu tổng hợp; trình mô phỏng độc lập; cố định m; ghi "một phía"; ô = SUT × profile × kịch bản | specs/08, reports/04 | FIXED |
| M8 | Medium | W không có dòng trong bảng applicability | Thêm dòng W1/W2, W3, W4 | specs/02 | FIXED |
| L1 | Low | Claim CODE kiểm ở tag 0.8.6, trong khi phiên bản chốt là 0.8.7 | Đánh dấu "RE-VERIFY at v0.8.7" | specs/02 | ACCEPTED-OPEN (Phase 2) |
| L2 | Low | P6 không dẫn claim | Đã dẫn PG-01, PG-07, QD-01, QD-10 | specs/02 | FIXED |
| L3 | Low | Recall có thể > 1 | Dùng dạng có xét hòa, luôn ≤ 1 | specs/06 §5; `recall_quiescent` | FIXED |
| L4 | Low | τ mặc định 1e-6 | Bỏ giá trị mặc định | semantics.py | FIXED |
| L5 | Low | Oracle SEARCH O(n²) | Yêu cầu cho Phase 2: O(n log n), cập nhật dần; `n_keys` = 1.000 trừ S12 | specs/06 §5, specs/04 §3 | FIXED-SPEC |
| L6 | Low | 𝒮_adm = ∅ bị quy cho phép đọc | Thêm nhãn HISTORY-INCONSISTENT | specs/01 §5.4, specs/06 §3 | FIXED |
| L7 | Low | Thiếu trường `collection` / `shard` | Đã thêm, cùng `settle_ns`, `retry_of`, `backend_pid` | specs/06 §1 | FIXED |
| L8 | Low | Lỗi biên tập và mâu thuẫn chéo | Phạm vi S1–S14; hàng S11 của CSV; cách viết P5, P1b; cổng theo từng thuộc tính; bỏ điều kiện 3 vô nghĩa; Qdrant dùng `overwrite_payload`; 5xx → INDET. Số trang Higham **vẫn chưa kiểm** | nhiều tệp; `executable/consistency_check.py` đạt | FIXED (trừ số trang Higham) |

**Kiểm tra bổ sung của tác giả đặc tả (sau phản biện):**
- Viết lại DFS với bộ nhớ đệm theo (các thao tác còn lại, các force-predecessor bị loại, trạng thái), và thêm **test vi sai** so với phép liệt kê trực tiếp từ định nghĩa: 400 lịch sử ngẫu nhiên × 2 hợp đồng, tất cả khớp.
- Đột biến bỏ cơ chế loại trừ theo cạnh thứ tự làm 9 trường hợp con thất bại, nên test có khả năng phát hiện lỗi.
- Khóa nhớ đệm cũ (chưa có thành phần "bị loại") cũng cho kết quả đúng: chỉ thao tác INDET mới bị loại qua cạnh thứ tự, và INDET không bao giờ là force-predecessor. Thành phần mới được giữ để phòng thủ.
- **Tổng số test của nguyên mẫu: 29, tất cả đạt.**

## I. Đánh giá Gate G1 (2026-11-26)

| Tiêu chí G1 (Phase 1) | Kết quả | Bằng chứng |
|---|---|---|
| Mỗi thuộc tính được giữ có định nghĩa chạy được | **Đạt** — trừ P1a và giải mã trên vector thật, vốn đã được định nghĩa và chỉ chờ DBMS | specs/03 bảng tóm tắt; 29 test |
| Mỗi kịch bản được giữ có kết quả mong đợi rõ ràng | **Đạt có điều kiện** — cách kích hoạt S13 NOT VERIFIED (có ngày dừng cứng 20/01/2027) | specs/04 |
| Mỗi cam kết riêng của DBMS có bằng chứng, hoặc được đánh dấu chưa kiểm | **Đạt** — QD-12, QD-13 NOT VERIFIED; claim CODE cần kiểm lại ở 0.8.7 | specs/02, evidence_registry.csv |
| Ánh xạ thuộc tính ↔ kịch bản nhất quán | **Đạt** | `consistency_check.py` |
| Kết quả mập mờ được định nghĩa hình thức | **Đạt** — INDET kèm `settle`, PASS-COND, HISTORY-INCONSISTENT, UNKNOWN, NOT-OBSERVABLE | specs/01, specs/06 |
| Phạm vi khả thi | **Đạt có điều kiện** — đã cắt thêm PG-TXN-RR, S7, S14 (phần xác nhận), `n_keys`; vẫn phụ thuộc giờ công thực tế (G0-5) | specs/04, reports/05 |

**Quyết định G1: CONDITIONAL GO** (DECISION_LOG D-007).
- Đặc tả đủ chặt để bắt đầu Phase 2, nhưng còn **5 điều kiện G0 do con người thực hiện** chưa được đáp ứng.
- **Cho phép ngay:** Task 2.1 (hạ tầng, Docker, ghim phiên bản) và các smoke test xác minh giả định:
  - PG-07 round-trip bit-exact;
  - cơ chế `settle` trên PG;
  - QD-12 (`insert_only`);
  - QD-13 (`wait_timeout` có kèm `operation_id`);
  - [A-ACK].
- **Chưa cho phép:** viết reference model A/B trước khi chủ nhiệm phân công (G0-5), vì tính độc lập của hai model phụ thuộc vào việc ai viết model nào.
