# DECISION LOG

Mỗi quyết định lớn ghi: quyết định, các phương án đã xét, bằng chứng, lý do khoa học, tác động nguồn lực, hệ quả, khả năng đảo ngược.

---

## D-001 — Phạm vi B, với A là mốc bắt buộc (2026-11-26, Phase 0)

- **Quyết định:** PostgreSQL 18.7 + pgvector 0.8.7 đơn nút làm trước; Qdrant 1.19.2 đơn nút chỉ làm sau khi qua G3. Milvus, cấu hình phân tán, crash và partition chuyển sang công việc tương lai.
- **Phương án đã xét:** A (chỉ PG), B (PG + Qdrant), C (3 DBMS, phân tán, phục hồi).
- **Bằng chứng:** 05; 00 (một máy, 0 dòng code); 02 (Milvus cần ≥ 8 GB và etcd/MinIO/WAL; phần lớn cam kết của Milvus là [R]).
- **Lý do khoa học:** A không đủ tình huống "bất thường hợp lệ" để RQ2 có ý nghĩa. B có hai triết lý hợp đồng tương phản. C vượt quá nguồn lực (≥ 700 gp so với ~360 gp).
- **Tác động nguồn lực:** ~320 gp.
- **Hệ quả:** Thuyết minh nói "một số hệ quản trị" — cần xác nhận lại với trang 1–3 (G0-2).
- **Đảo ngược được:** Có. Quy tắc cắt phần B ngày 31/12/2026; xem xét Milvus ngày 20/01/2027.

## D-002 — Chốt phiên bản (2026-11-26, Phase 0)

- **Quyết định:** PostgreSQL **18.7**, pgvector **0.8.7**, Qdrant **1.19.2** (1.20.2 làm phiên bản đối chứng). Milvus (nếu có) 2.6.26.
- **Phương án đã xét:** giữ đúng phiên bản của v1 (PG 18, pgvector 0.8.6, Qdrant 1.19.x, Milvus 2.6.25); hoặc dùng bản mới nhất (PG 19, Qdrant 1.20.2, Milvus 3.0.6).
- **Bằng chứng:** 02 mục 1 và 4: pgvector 0.8.6 dính CVE-2026-103484; Qdrant 1.19.0–1.19.1 có lỗi #10903; 1.19.2 còn các lỗi #11075 và #11101 đã sửa ở 1.20.0.
- **Lý do khoa học:** Chạy trên 1.19.2 và so với 1.20.2 cho phép dùng lỗi thật làm đối chứng dương (H1c). Với PG, chọn bản minor mới nhất của dòng đã được pgvector hỗ trợ.
- **Hệ quả:** Phải đăng ký trước các lỗi đã biết; không được báo cáo chúng là phát hiện mới.
- **Đảo ngược được:** Có, trước khi đóng băng giao thức (G4).

## D-003 — Đóng góp chính là oracle hai giai đoạn (C2); C4 và C6 không còn là đóng góp (2026-11-26, Phase 0)

- **Quyết định:** C2 là lõi; C3 là nền hình thức; C1 và C5 phục vụ độ chặt chẽ; C4 và C6 trình bày như công cụ hỗ trợ.
- **Bằng chứng:** 03 mục 4. VDBFuzz (ICSE '26) chỉ dùng oracle crash. Vết thực thi kiểu Jepsen/Porcupine đã là chuẩn. DEFF là thống kê chuẩn.
- **Hệ quả:** Bản thảo không được viết "công trình đầu tiên kiểm thử tính nhất quán của VDBMS" khi chưa thoả G0-3.
- **Đảo ngược được:** Có, nếu Phase 3 cho thấy C2 không phân biệt được với baseline (RQ2 bác bỏ). Khi đó báo cáo kết quả âm.

## D-004 — Hoãn P8 (per-key linearizability) (2026-11-26, Phase 0)

- **Phương án đã xét:** tự viết checker (theo v1); tích hợp Porcupine; hoãn.
- **Bằng chứng:** 03 (A11): Porcupine không có sẵn khái niệm timeout, phải tự mã hoá; máy không có Go (00). 02: trên hệ đơn nút, phần đóng góp thêm của P8 nhỏ.
- **Hệ quả:** RQ1–RQ3 dùng P1–P7. Phase 2 Task 2.9 chạy thí nghiệm tương thích nhỏ rồi mới quyết định.
- **Đảo ngược được:** Có.

## D-005 — G0: CONDITIONAL GO (2026-11-26)

- Xem 06 mục 7. Năm điều kiện G0-1 → G0-5 phải thoả trước G1 (06/12/2026).

## D-006 — Đặc tả 1.1 và thu hẹp thêm phạm vi sau phản biện (2026-11-26, Phase 1)

- **Quyết định:**
  - Nâng `specs/01`–`08` lên 1.1 theo bản phản biện độc lập (`reports/07` §H).
  - Loại khỏi phạm vi: **PG-TXN-RR** (P1a dùng một câu lệnh SQL), **S7** (batch, atomicity nhiều khóa), và **S14** khỏi giai đoạn xác nhận.
  - `n_keys` = 1.000, trừ S12.
  - Kịch bản lõi Qdrant không dùng INSERT.
- **Phương án đã xét:**
  - (a) Giữ nguyên phạm vi và sửa ngữ nghĩa `txn_snapshot`, thêm thuộc tính P-BATCH.
  - (b) Cắt như trên.
- **Bằng chứng:**
  - Phản biện H1 (cửa sổ snapshot sai), M5 (S7 ngoài mô hình), C1 (QD-12 chưa kiểm chứng).
  - Mục "feasibility" của bản phản biện.
  - Nguồn lực khoảng 360 giờ-người (05).
- **Lý do khoa học:** P1a vẫn kiểm được hoàn toàn trong một câu lệnh, vì một câu lệnh có một snapshot (PG-05a). Các phần bị cắt không đóng góp vào RQ1/RQ2, mà tăng rủi ro báo sai.
- **Đảo ngược được:** Có. Định nghĩa đúng của `txn_snapshot` và P-BATCH đã được ghi lại để dùng sau.

## D-007 — G1: CONDITIONAL GO (2026-11-26)

- **Căn cứ:** `reports/07` §I. Đặc tả đạt các tiêu chí G1; nguyên mẫu đạt 29/29 test; `consistency_check.py` đạt.
- **Cho phép ngay:**
  - Phase 2 Task 2.1 (hạ tầng);
  - các smoke test xác minh giả định: PG-07, cơ chế `settle` trên PG, QD-12, QD-13, [A-ACK].
- **Chưa cho phép:** viết reference model A/B trước khi thoả G0-5 (phân công), vì cần đảm bảo tính độc lập.
- **Điều kiện còn mở:** G0-1 → G0-5; số trang Higham; kiểm lại claim CODE ở 0.8.7.

## D-008 — Hạ tầng Task 2.1 (2026-11-26, Phase 2)

- **Quyết định:**
  - Dùng image chính thức ghim theo digest arm64: `pgvector/pgvector:0.8.7-pg18-bookworm` (PostgreSQL 18.7 + pgvector 0.8.7, đã xác minh), `qdrant/qdrant:v1.19.2` và `v1.20.2`.
  - Python 3.12.11 do uv quản lý, kèm `uv.lock`. Thư viện ghim chính xác; `qdrant-client` 1.19.1 cùng minor với server.
  - Mỗi container giới hạn 4 CPU / 2 GiB; cổng chỉ mở trên 127.0.0.1; tắt telemetry của Qdrant.
- **Phương án đã xét:**
  - Tự build PostgreSQL + pgvector từ mã nguồn: không cần, vì image chính thức có đúng 18.7 + 0.8.7.
  - Python 3.10 của miniconda: đã cũ; không ghim được qua uv.
  - Đổi context Docker mặc định của máy: **không** làm, dùng biến `DOCKER_CONTEXT` thay thế.
- **Bằng chứng:** `artifacts/environment/2026-11-26_task2.1.json` (6/6 kiểm tra đạt); bảng phiên bản trong `REPRODUCIBILITY.md`.
- **Hệ quả:** VM Docker có 7,66 GiB. Đủ cho PG + 2 Qdrant (đang dùng khoảng 300 MiB khi rảnh). Milvus standalone (≥ 8 GB) sẽ cần nâng bộ nhớ VM nếu sau này được đưa vào.
- **Đảo ngược được:** Có. Phiên bản nằm trong compose và lockfile.

## D-009 — Nạp ban đầu một phần và điều hướng khóa trong bộ sinh (2026-11-26, Phase 2)

- **Quyết định:**
  - `initial_fraction` = 0,8: tập khóa nạp trước được chọn ngẫu nhiên theo seed.
  - INSERT ưu tiên khóa đang trống, DELETE ưu tiên khóa đang có, theo *trạng thái danh nghĩa* (kết quả tuần tự theo thứ tự sinh); mỗi lần chọn thử tối đa 20 khóa.
- **Phương án đã xét:**
  - (a) Nạp 100% khóa: 84–92% INSERT thất bại.
  - (b) Hạ tỷ lệ INSERT: mất trường hợp INSERT thành công.
  - (c) Đọc DBMS để chọn khóa: phá tính tất định của lịch sinh.
- **Bằng chứng:** `reports/P2-02` §3–4. Tỷ lệ INSERT thất bại giảm từ khoảng 90% xuống 12% (uniform) và 25% (zipf).
- **Hệ quả:** lịch sinh vẫn tất định (`schedule_sha256`). Lịch sử có thêm bằng chứng tồn tại và `rowcount = 0`. `specs/04` §3 đã được cập nhật.
- **Đảo ngược được:** Có (đặt `initial_fraction` = 1,0).

## D-010 — Đưa P8 trở lại phạm vi với Porcupine (2026-11-26, Phase 2, Task 2.9; thay D-004)

- **Quyết định:** P8 (linearizability theo khóa) được kiểm bằng Porcupine v1.3.1, chỉ trên thao tác một khóa và dưới `sync_linearizable`. Dưới `async_ordered` là N/A.
- **Bằng chứng:** `reports/P2-04`.
  - Mô hình khớp mà không phải nới giả định nào. INDET được mã hoá thành bước đi không tất định, với `Return = settle`.
  - Trên 300 lịch sử hợp lệ (mô phỏng độc lập), cả Porcupine lẫn nguyên mẫu đều không báo sai.
  - Trên 300 lịch sử đột biến: Porcupine Illegal 275 ⊇ nguyên mẫu VIOLATION 269; 0 bất đồng về tính sound.
  - Trên lịch sử thật: 8/8 Ok; 5/5 đột biến cài vào đều bị phát hiện.
  - Thời gian dưới 1 ms mỗi khóa.
- **Lý do khoa học:** Porcupine bổ sung phần "bằng chứng đến sau" mà 𝒮_adm theo từng phép đọc không thấy, và là oracle độc lập, đã được công nhận, để đối chiếu với reference model A/B.
- **Tài nguyên:** image `golang:1.25-bookworm@sha256:3b4a1151…` (khoảng 814 MB sau giải nén), tải sau khi người dùng đồng ý.
- **Đảo ngược được:** Có. Nếu bỏ P8 thì chỉ mất phần đóng góp nêu trên.

## D-011 — Kiến trúc checker: phán quyết hai cấp, P0 cục bộ cộng P8 toàn cục (2026-11-26, Phase 2, Task E3/G/H)

- **Quyết định:**
  - Checker ghi phán quyết ở hai cấp: `verdicts.jsonl` (cấp quan sát, một phán quyết cho mỗi cặp (quan sát, thuộc tính)) và `history_verdicts.jsonl` (P8, HISTORY-INCONSISTENT).
  - P0 giữ định nghĩa *cục bộ* (𝒮_adm theo từng phép đọc, cộng Must suy ra từ phép đọc trước). Bằng chứng `rowcount` đến sau (loại A) và loại trừ do phép đọc gây ra cho INDET đã settle (loại B) **chỉ** được kiểm ở P8 (QA-006).
  - Checker có giới hạn thời gian cấp run. Phần chưa kiểm được ghi UNKNOWN (`run_time_budget`), không bao giờ đoán.
- **Phương án đã xét:**
  - (a) Đưa bằng chứng đến sau vào P0: mất khả năng chỉ ra *một* quan sát chịu trách nhiệm, và P0 không còn là thuộc tính theo từng phép đọc.
  - (b) Chỉ dùng P8: không áp dụng được cho SEARCH, nhóm `gid` hay hợp đồng async.
- **Bằng chứng:** `reports/P2-05` A2 (6/275 ca bỏ sót của P0 đều là loại A/B); `tests/regression/late_evidence/` 6/6; `reports/P2-09`.
- **Hệ quả:** khi báo cáo RQ1 phải nêu rõ phát hiện nằm ở cấp nào. Tỷ lệ UNKNOWN trở thành chỉ số bắt buộc (zipf: 59,9 % sau 120 s, backend nguyên mẫu).
- **Đảo ngược được:** Có.

## D-012 — G2: NO-GO cho việc vào Phase 3 (2026-11-26)

- **Quyết định:** **G2 = NO-GO.** Chưa được bắt đầu thẩm định Phase 3 (E1–E3 của `reports/P2-12`). Mọi việc Phase 2 không bị chặn vẫn tiếp tục.
- **Lý do chặn (đủ để NO-GO):**
  1. Model A/B chưa tồn tại vì G0-5 (phân công người phát triển độc lập) còn mở. Đây là quyết định của con người, không được suy ra từ tiến độ kỹ thuật.
  2. Vì vậy Task F (vi sai A↔B) và tiêu chí J3 không thực hiện được. Oracle hiện có chỉ là backend nguyên mẫu do cùng tác giả viết với fixture.
- **Đã đạt (không đủ để GO):**
  - Harness PG và 9 kịch bản tất định: S1–S6, S8, S11 (phần PG), S12.
  - Kế toán 600/600 lịch sử mô phỏng với ground truth độc lập.
  - P8 với Porcupine và brute-force (đồng ý 600/600).
  - Checker và bộ phân loại (nguyên mẫu), có giới hạn thời gian.
  - Bộ sinh độc lập v2 và đột biến; hồi quy bằng chứng đến sau; quy lỗi exact/ANN.
  - 94 test pytest đạt, 0 skip; 29 test đặc tả; consistency check; conformance 14/14.
- **Sửa đổi nhỏ nhất để chuyển thành GO hoặc CONDITIONAL GO:**
  1. Chủ nhiệm ghép tên vào M1–M5 và chỉ định người viết A ≠ người viết B ≠ người phản biện (G0-5).
  2. Hai người viết thực hiện `tasks/Reference_Model_A_Implementation.md` và `tasks/Reference_Model_B_Implementation.md`.
  3. Cả hai model đạt 14/14 conformance; chạy F2–F4 (`reports/P2-10`) với 0 bất đồng chưa giải thích.
  4. Gắn tag đóng băng checker trước khi sinh corpus validation.
- **Không chặn G2 nhưng chặn các bước sau:** G0-1 (chặn xác nhận); G0-3 và G0-4 (chặn bản thảo); adapter Qdrant (chặn E4/E5 phần Qdrant); mở rộng quy mô backend (chặn E5/E6 trên tranh chấp nặng).
- **Lịch:** Phase 2 theo kế hoạch kết thúc 27/12/2026. Tiến độ kỹ thuật đang đi trước lịch, nên NO-GO lúc này không làm trễ mốc nếu G0-5 được đóng sớm.
- **Đảo ngược được:** Có. Đánh giá lại G2 ngay khi điều kiện 1–3 đạt.

## D-013 — Viết adapter Qdrant sớm, trong lúc chờ G2 (2026-11-27)

- **Quyết định:** cài `src/harness/adapters/qdrant.py` và chạy S11 phần Qdrant (S2, S4, S6 × QD-1NODE-WAIT/NOWAIT, seed 402) ngay bây giờ. D-001 ("Qdrant chỉ sau G3") được hiểu là: **mọi phát biểu thực nghiệm** về Qdrant vẫn chờ G3. Phần kỹ thuật thì làm sớm được, đúng như danh sách "không bị chặn" của `RESEARCH_STATE`.
- **Lựa chọn kỹ thuật:**
  - REST thuần, không dùng `qdrant-client`, để request nhìn thấy được.
  - Nạp ban đầu bằng `wait=true` ở cả hai profile.
  - Với run có ANN: `indexing_threshold` = 1 KB và chờ HNSW được xây xong.
- **Phương án đã xét cho ANN:**
  - (a) Giữ `indexing_threshold` mặc định (10.000 KB). Khi đó collection nhỏ không có HNSW, và "ANN" chỉ là quét toàn bộ, nên đối chứng exact/ANN (C3) trên Qdrant mất ý nghĩa.
  - (b) Chọn ngưỡng thấp và chờ index. **Đã chọn (b).**
- **Bằng chứng:** `reports/P2-14`. Có 8 test mới; toàn bộ 102 test đạt. S4: 200/200 vector đã được index trước khi bắt đầu.
- **Hệ quả:** S11 NOWAIT cho 0 permitted anomaly, vì không tải thì không có độ trễ áp dụng. Muốn đo C2 cần một biến thể có tải, phải đặc tả trước trong `specs/04`.
- **Đảo ngược được:** Có. Các giá trị cấu hình được ghi trong `config.adapter` của manifest và nằm trong `config_hash`.

## D-014 — Đăng ký trước biến thể S11-LOAD (2026-11-27)

- **Quyết định:** thêm S11-LOAD vào `specs/04` (vẫn bản 1.1, có ghi chú bổ sung) và vào `specs/05`, **trước** khi cài đặt và trước khi có dữ liệu.
  - Cơ chế: một luồng tải `wait=false` ghi lên dải khóa rời `[10⁹, 10⁹ + 20.000)`, payload không bao giờ thoả bộ lọc của kịch bản.
  - Điều tiết bằng chu kỳ gồm M lô B điểm, rồi một điểm canh `wait=true`.
  - Cuối lịch có pha xả.
- **Phương án đã xét:**
  - (a) `prevent_unoptimized = true` để trì hoãn khả kiến (QD-06). Loại: vi phạm `required_config` của cả hai profile Qdrant, và tính năng còn thử nghiệm.
  - (b) Giới hạn CPU của container (`--cpus` thấp). Loại: đổi cấu hình đã ghim ở D-008, và làm chậm phép đọc ngang với việc áp dụng ghi, nên không tạo được độ trễ áp dụng có định hướng.
  - (c) Tải ghi lên chính các khóa của kịch bản. Loại: làm thay đổi trạng thái của khóa đang kiểm, khiến 𝒮_adm khó tính (`specs/01` §5.4e) và lẫn lộn với tranh chấp của S5.
  - (d) Trễ nhân tạo phía client. Loại: không tạo độ trễ áp dụng phía server, tức không phải hiện tượng QD-02-NG.
  - (e) **Đã chọn:** tải trên khóa rời, điều tiết bằng điểm canh. Hàng đợi bị chặn (QD-ORD + QD-02), tham số đo được bằng độ trễ điểm canh L, và có điều kiện cô lập I1–I3 kiểm được.
- **Bảo vệ khỏi việc chọn theo kết quả:** lưới pilot (B, M) và dải mục tiêu của L đã cố định. Quy tắc là chọn mức tải nhỏ nhất đạt dải mục tiêu, chỉ dựa trên L. Nếu không điểm nào đạt thì ghi "thao tác thất bại" và dừng.
- **Phát hiện đi kèm:** checker 0.1.0 chỉ tính `permitted_anomaly` cho GET. Định nghĩa cho SEARCH được thêm vào điều kiện tiên quyết (`specs/04` S11-LOAD §10, QA-007) và áp dụng cho cả hai reference model.
- **Phạm vi phát biểu:** chỉ mô tả, không có kiểm định. Không được báo cáo tần suất đọc cũ như một thuộc tính của Qdrant.
- **Tác động nguồn lực:** ước tính 1–2 ngày công cho cài đặt, pilot (tối đa 27 run S2 ngắn) và 30 run mô tả.
- **Đảo ngược được:** Có, cho đến khi bắt đầu run mô tả đầu tiên. Sau đó, mọi thay đổi phải ghi vào `reports/17`.

## D-015 — Task B, Giai đoạn 1–2: CONDITIONAL GO cho giai đoạn đọc tiếp theo (2026-11-27)

- **Phạm vi:** đây là quyết định về **giai đoạn tài liệu**, không đổi G2 (vẫn NO-GO, D-012). Không đóng G0-3, G0-5 hay Task B.
- **Đã làm:**
  - đọc toàn văn 12 bài Tier 1: 7 bài thuộc Giai đoạn 1–2, cộng 5 bài đọc thêm vì phụ thuộc vào các Investigation 2, 4, 7;
  - viết 12 dossier, sổ bằng chứng 216 mục, và các phân tích B01–B10 (`literature/analysis/`);
  - kiểm chéo trên PDF các kết luận then chốt.
- **Kết luận chính** (`literature/analysis/B07`, `B10`):
  - C1 SURVIVES_WITH_REFINEMENT: ý tưởng tập giá trị chấp nhận được là của Crooks 2017;
  - C2 INSUFFICIENT_EVIDENCE;
  - C3 SURVIVES_WITH_REFINEMENT: L04 là bài toán bổ sung, white-box;
  - C4 NOT_NOVEL (giữ làm bằng chứng thẩm định).
  - Không giả định trung tâm nào của checker bị bác bỏ.
  - Hai rủi ro HIGH: kiểm SEARCH theo khóa bỏ sót kết quả ghép từ nhiều trạng thái (A15); `settle` không có tiền lệ (A11).
- **Đề xuất — CHƯA DUYỆT, CHƯA THỰC HIỆN:** CH-01 đến CH-15 trong `literature/analysis/B09`. Cần chủ nhiệm/GVHD duyệt: CH-01 (thu hẹp đóng góp), CH-02, CH-03 (snapshot SEARCH), CH-05, CH-06, CH-07, CH-08, CH-09, CH-12.
- **Checker:** giữ nguyên, kèm các đề xuất sửa đã ghi. Không đổi mã trong Task B.
- **Điều kiện tiếp theo:**
  - tải và đọc L16, L17, L18, L21 (REQUIRED_NEXT), cần người dùng đồng ý tải;
  - quét G0-3;
  - Task C dùng B03/B06 làm đầu vào.
- **Đảo ngược được:** Có. Đánh giá lại sau khi đọc Tier 2 bắt buộc.

## D-016 — Cài điều kiện tiên quyết S11-LOAD §10 (2026-11-28)

- **Đã cài** (`specs/04` S11-LOAD §10, mục 1–4):
  1. `permitted_anomaly` cho SEARCH (`checker/backend.py` trả thêm tập tham chiếu, `classify.py` `search_permitted`), đúng định nghĩa (a)/(b) của QA-007. Mỗi quan sát có thêm `permitted_property`: thuộc tính mà hợp đồng tham chiếu sẽ quy lỗi (P0, P7a, P2, P1b, P5; P4 cho kết quả exact thiếu khóa Must-in tham chiếu hoặc ít hơn n_min tham chiếu).
  2. Luồng tải `src/harness/adapters/qdrant_load.py`, CTRL `DRAIN` trong adapter Qdrant, `load.jsonl`, khối `load` trong manifest, cờ `under_loaded` / `load_degraded`.
  3. Kiểm tĩnh I1–I2 (`scenarios.check_load_isolation`, gọi khi dựng lịch và lại trong `run_qdrant` trước khi tạo thư mục run); nhãn rò rỉ I3 là P3 VIOLATION, `reason_code = load_key_leak_I3`, không bao giờ là P6.
  4. Test integration S11L-S2 ở cả hai profile (`tests/integration/test_qdrant_adapter.py`), không assert số bất thường.
- **Các điểm đặc tả chưa nói rõ, đã chọn như sau** (không điểm nào đổi phán quyết):
  - `_rng(seed, 9, chu_kỳ, chỉ_số)`: `chỉ_số` là số thứ tự lô trong chu kỳ (0…M−1; điểm canh dùng M). Mỗi lô sinh một ma trận B × d. Giá trị vector tải không ảnh hưởng phép kiểm (I1–I2).
  - Lô tải dùng định dạng `batch` của Qdrant (`ids`, `vectors`, `payloads`).
  - I2 miễn yêu cầu bộ lọc cho SEARCH_ID: `has_id` giới hạn kết quả vào một khóa của kịch bản, mà I1 bảo đảm khóa đó không thuộc dải tải. Hiện không thành viên nào của S11-LOAD dùng SEARCH_ID.
  - Hợp đồng tham chiếu được tính khi ngữ nghĩa là `async_ordered`, **hoặc** khi lịch sử có thao tác ghi ACK (QD-13 `wait_timeout` dưới profile WAIT). Đây đúng là định nghĩa QA-007 và là điều kiện để kiểm được L3. PG không có ACK nên không đổi. Các run WAIT cũ có 0 `wait_timeout`, nên cũng không đổi.
  - L chỉ tính trên điểm canh có nhãn `scenario` (sau W chu kỳ khởi động, trước `DRAIN`). Nếu không điểm canh nào hoàn tất trong lúc kịch bản chạy, L = null và `under_loaded` = null, nghĩa là **chưa đo được**, không phải "thấp".
  - L5 (khám phá): một GET của pha xả là "drain mismatch" khi nó có `permitted_anomaly` hoặc không phải PASS/PASS-COND. Kết quả này ghi ở `summary.drain` và không có nhãn P* riêng.
  - `run_qdrant` từ chối lịch S11L-* nếu không có `load`, và từ chối `load` đi kèm lịch khác.
- **Công khai (quan trọng cho §6 "không chọn theo kết quả"):** trong lúc phát triển đã chạy thử, trong thư mục tạm (không nằm ở `results/raw`, không dùng cho báo cáo):
  - các run: seed 1001; (B, M) ∈ {(500, 1), (500, 4), (5000, 16)}; thành viên S2/S4/S6; cả hai profile;
  - L thấy được:
    - (500, 1) và (500, 4): trung vị L khoảng 5–8 ms, tức `under_loaded`;
    - (5000, 16): **không** điểm canh nào hoàn tất trong lúc S2 chạy (S2 dài khoảng 0,4 s, một chu kỳ khoảng 6 s), nên L chưa đo được. Riêng request lô B = 5000 mất trung vị 376 ms, còn điểm canh khởi động chỉ khoảng 60 ms;
  - số bất thường đã thấy: (500, 1) cho S2 NOWAIT 25 bất thường được phép (P0 23, P7a 2), S4 NOWAIT 5 (P5, P4), WAIT 0, S6 NOWAIT 0. 0 vi phạm ở mọi run.
  - Pilot phải dùng seed khác 1001–1004 (đã dùng trong test). Lần công khai này phải được nhắc lại khi báo cáo S11-LOAD.
- **Rủi ro cho pilot, chưa quyết:** với một luồng gửi duy nhất, Qdrant áp dụng nhanh ngang tốc độ nhận. Do đó lưới pilot có thể không đạt dải [200 ms, 2 s], và ở các điểm lưới lớn, L có thể không đo được vì thành viên ngắn hơn một chu kỳ. Theo §6, nếu xảy ra thì ghi "thao tác thất bại". Mọi sửa đổi (nhiều luồng gửi, tính lại L, kéo dài pha) đều là sửa đặc tả đã đăng ký trước. Nếu có sửa đổi, nó phải được ghi **trước** pilot và phải nói rõ là được viết **sau** khi đã thấy dữ liệu chạy thử ở trên. Quyết định thuộc chủ nhiệm.
- **Đảo ngược được:** Có (chưa có run pilot hay run mô tả nào).


## D-017 — Giao thức chạy pilot S11-LOAD, ghi trước khi chạy (2026-11-28)

- **Bối cảnh:** chủ nhiệm quyết định chạy pilot **đúng như đã đăng ký** (`specs/04` S11-LOAD.6), không sửa đặc tả. Các điểm thủ tục dưới đây §6 chưa nói rõ; chúng được cố định **trước** run pilot đầu tiên, nhưng **sau** các run thử đã công khai ở D-016.
- **Seed:** 2001, 2002, 2003 (dải khám phá; khác 1001–1004 của test và seed thử 1001). Cùng ba seed cho mọi điểm lưới.
- **Ô:** S11L-S2, QD-1NODE-NOWAIT, Qdrant 1.19.2 (cổng 56333), tham số mặc định khác giữ nguyên (`client_timeout` 10 s).
- **Thứ tự:** tăng dần theo B × M. Khi bằng nhau thì B nhỏ trước: (500,1), (500,4), (2000,1), (5000,1), (500,16), (2000,4), (5000,4), (2000,16), (5000,16).
- **Một seed "trong dải"** khi trung vị L ∈ [200 ms, 2.000 ms] **và** p95 L < 5.000 ms, với L lấy từ manifest (`load.sentinel_latency_ms`, chỉ các điểm canh nhãn `scenario`). Nếu không có điểm canh nào hoàn tất trong lúc kịch bản chạy (n = 0), seed đó **không** trong dải: điều kiện không chứng minh được. Run không hợp lệ (`valid_run = false`) hoặc `load_degraded` cũng tính là không trong dải.
- **Dừng:** điểm lưới đầu tiên (theo thứ tự trên) mà cả 3 seed đều trong dải là điểm được chọn, và pilot dừng ở đó. Mỗi điểm lưới chạy đủ 3 seed. Nếu hết lưới mà không điểm nào đạt thì ghi "thao tác thất bại" (§6).
- **Mù kết quả:** **không** chạy checker trên run pilot cho đến khi (B, M) đã được ghi vào log, hoặc kết luận "thao tác thất bại" đã được ghi. Công cụ pilot chỉ đọc manifest.
- **Lưu trữ:** `results/raw/scenarios/S11LOAD_pilot/` (các run và `PILOT_INDEX.json`). Công cụ: `tools/s11load_pilot.py`.

## D-018 — Kết quả pilot S11-LOAD: thao tác thất bại (2026-11-28)

- **Đã chạy:** đủ 9 điểm lưới × 3 seed (2001–2003) = 27 run S11L-S2 NOWAIT theo D-017, từ 00:32:55 đến 00:35:34 UTC. 27/27 run hợp lệ, 0 request tải lỗi. Dữ liệu ở `results/raw/scenarios/S11LOAD_pilot/` (`PILOT_INDEX.json`).
- **Trung vị L trong lúc kịch bản chạy** (ms; seed 2001 / 2002 / 2003):

  | (B, M) | L |
  |---|---|
  | (500, 1) | 6,8 / 6,6 / 6,3 |
  | (500, 4) | 8,0 / 7,0 / 8,3 |
  | (2000, 1) | 21,4 / 18,4 / 19,5 |
  | (5000, 1) | 49,8 / không đo được / không đo được |
  | (500, 16), (2000, 4), (5000, 4), (2000, 16), (5000, 16) | không đo được ở mọi seed: S2 kết thúc (0,5–0,9 s) trước khi chu kỳ đầu sau khởi động xong |

- **Kết luận theo quy tắc đã đăng ký (§6):** không điểm lưới nào có cả 3 seed trong dải [200 ms, 2 s], nên ghi **"thao tác thất bại"**. S11-LOAD dừng ở đây; không chạy 30 run mô tả. C2 trên dữ liệu thật giữ mức S1 (`reports/P2-11`). Không mở rộng lưới.
- **Thông tin mô tả, không dùng để chọn:** trung vị L của các điểm canh khởi động (không phụ thuộc độ dài kịch bản) là 4,6–63,5 ms ở mọi điểm lưới, tối đa ở (5000, 16). Như vậy, ngay cả khi có cửa sổ đo dài hơn, mức tải trong lưới vẫn dưới 200 ms. Điều này khớp với rủi ro đã nêu ở D-016: với một luồng gửi, Qdrant 1.19.2 áp dụng ghi nhanh ngang tốc độ nhận request.
- **Mù kết quả:** checker **chưa** chạy trên run pilot nào. Các run thử trước pilot (D-016) đã cho thấy đọc cũ được phép ở (500, 1) dù L khoảng 7 ms. Kết quả này không được dùng ở đây, và **không được báo cáo** như bằng chứng cho C2: đó là dữ liệu phát triển, ngoài giao thức.
- **Hệ quả:** mọi thiết kế tạo độ trễ khác (nhiều luồng gửi, thước đo thao tác khác, kịch bản dài hơn) đều là một **đăng ký mới** chứ không phải sửa S11-LOAD. Đăng ký đó phải nêu rõ là được viết sau khi đã thấy D-016 và D-018. Quyết định thuộc chủ nhiệm.
