# XÂY DỰNG VÀ ĐÁNH GIÁ BỘ KIỂM THỬ TÍNH NHẤT QUÁN VÀ NGUYÊN TỬ THEO HỢP ĐỒNG CHO HỆ QUẢN TRỊ CSDL VECTOR

> **Phạm vi thực nghiệm (Scope B):** PostgreSQL 18.7 + pgvector 0.8.7 · Qdrant 1.19.2 (SUT) · Qdrant 1.20.2 (Control)  
> **Mã nguồn & dữ liệu tái lập:** `vdb-verifier` (Spec `v1.1`, Bộ Kiểm tra 7 Cổng `1.0.0-refmodel-a`, chiến dịch 10 seeds `runs/campaign_10seeds/`, niêm phong `SHA256SUMS.txt`)

---

## TÓM TẮT (ABSTRACT)

Các hệ quản trị cơ sở dữ liệu vector (Vector Database Management Systems — VDBMS) đóng vai trò hạ tầng cốt lõi trong các hệ thống tìm kiếm ngữ nghĩa và sinh tăng cường truy xuất (RAG), nơi mỗi bản ghi kết hợp đồng thời vector đặc trưng nhiều chiều và siêu dữ liệu có cấu trúc. Tuy nhiên, các bộ đánh giá phổ biến hiện nay chủ yếu đo lường hiệu năng (QPS, độ trễ, `Recall@K`), bỏ qua tính đúng đắn của dữ liệu dưới tải ghi/đọc đồng thời. Ngược lại, việc áp dụng máy móc các công cụ kiểm chứng CSDL truyền thống thường gây **quy lỗi oan (false positive)** do không phân biệt được giữa vi phạm thật của DBMS với: (i) trạng thái đọc trễ hợp lệ theo hợp đồng bất đồng bộ, (ii) sai số bỏ sót tự nhiên của chỉ mục lân cận gần nhất xấp xỉ (ANN/HNSW), và (iii) trạng thái xé đôi phát sinh do lỗi tách lệnh ở tầng ứng dụng.

Đề tài xây dựng **VDB Verifier** — một khung kiểm chứng thực nghiệm hai pha **có xét hợp đồng (contract-aware)** cho VDBMS trên bốn trụ cột: (1) **Hồ sơ hợp đồng truy vết bằng chứng** cho PostgreSQL/pgvector (`PG-AUTOCOMMIT`) và Qdrant (`QD-1NODE-WAIT`, `QD-1NODE-NOWAIT`) với 7 nhãn nguồn gốc mệnh đề; (2) **Mô hình ngữ nghĩa hình thức $\mathcal{S}_{\text{adm}}$** tách phiên bản `(vid, mid)` xử lý tường minh ghi/đọc đồng thời, thao tác mập mờ `INDET/settle_ns`, cập nhật bất đồng bộ `ACK/opid`, tiền điều kiện `rowcount` và ngưỡng hòa số học $\tau = 2\text{e-}4$; (3) **Bộ Kiểm tra 7 Cổng (Cổng 0–6)** phân tách chính xác `VIOLATION-V/R`, `APP-INVARIANT`, `ANN-MISS` và `permitted_anomaly`; và (4) **Cơ chế chống lỗi Oracle (Gate G2)** đối chiếu chéo hai mô hình tham chiếu cài đặt độc lập (`refmodel_a` và `refmodel_b`).

Kết quả thẩm định Gate G2 đạt **trùng khớp tuyệt đối 100% (`10.618 / 10.618` phép đọc, `0` bất đồng, `0` `UNKNOWN`)** trên 1.008 lịch sử qua đủ 3 tầng (18 test chuẩn tính tay, 800 test vi sai ngẫu nhiên và 190 lượt chạy Docker thật). Trên chiến dịch thực nghiệm chính thức gồm **19 cấu hình × 10 seeds (`401–410`) = 190 lượt chạy (21.700 thao tác)**, VDB Verifier phát hiện chính xác **100 / 100** lần vi phạm lỗi nhất quán bộ lọc thực tế `#11075` trên Qdrant `1.19.2` (và `0 / 100` trên bản vá Qdrant `1.20.2`), phân tách sạch **300** trường hợp xé đôi tầng ứng dụng (`P2-APP`) và **185** ca sót Top-10 do HNSW (`P4:ANN-MISS`). So với 4 chiến lược đối chứng (`B1–B4`), Bộ Kiểm tra 7 Cổng đạt **`Precision = 1,000` · `Recall = 1,000` · `F1 = 1,000`**, loại bỏ hoàn toàn 185 báo động giả ANN của `B1`, 8 báo động giả đồng thời của `B4` và 100 ca bỏ lọt lỗi lọc của `B2`, với tổng thời gian chấm Offline toàn bộ 190 lượt chỉ **`6,66 giây`** (trung bình `35 ms/lượt`).

**Từ khóa:** *Vector DBMS, Tính nhất quán theo hợp đồng, Tính nguyên tử vector–metadata, Tuyến tính hóa, Bộ Kiểm tra 7 Cổng, Đối chiếu vi sai, PostgreSQL/pgvector, Qdrant.*

---

## MỤC LỤC

- **Chương 1. Mở đầu**
  - 1.1. Đặt vấn đề và tính cấp thiết của đề tài
  - 1.2. Mục tiêu và phạm vi nghiên cứu (Scope B)
  - 1.3. Câu hỏi nghiên cứu và đóng góp khoa học
  - 1.4. Bố cục báo cáo
- **Chương 2. Tổng quan Nghiên cứu**
  - 2.1. Kiến trúc lưu trữ và truy vấn hỗn hợp trong VDBMS
  - 2.2. Kiểm chứng tính nhất quán và tuyến tính hóa trong CSDL
  - 2.3. Kiểm thử phần mềm và phát hiện lỗi trên VDBMS
  - 2.4. Khoảng trống nghiên cứu và định vị đề tài
- **Chương 3. Phương pháp luận và Kiến trúc Hệ thống Kiểm chứng**
  - 3.1. Kiến trúc kiểm chứng Hai Pha (Online Ghi vết → Offline Chấm bài)
  - 3.2. Hệ 7 nhãn nguồn gốc và Hồ sơ Hợp đồng Nhất quán
  - 3.3. Mô hình hệ thống hình thức $\mathcal{S}_{\text{adm}}$, dung sai số học và hệ thuộc tính
  - 3.4. Bộ Kiểm tra 7 Cổng và Hai Mô hình Tham chiếu độc lập (`refmodel_a` ↔ `refmodel_b`)
  - 3.5. Bộ kịch bản thực nghiệm (`S1–S13`) và 4 chiến lược đối chứng (`B1–B4`)
- **Chương 4. Kết quả Thực nghiệm và Phân tích**
  - 4.1. Thiết lập môi trường Docker khóa cứng và quy mô chiến dịch 10 seeds
  - 4.2. Thẩm định độ tin cậy của Trọng tài tham chiếu (Gate G2)
  - 4.3. Kết quả RQ1 — Tuân thủ tính nguyên tử và tính nhất quán
  - 4.4. Kết quả RQ2 — Đối sánh Bộ Kiểm tra 7 Cổng với 4 Baseline (`B1–B4`)
  - 4.5. Kết quả RQ3 — Hiệu năng chấm Offline
- **Chương 5. Thảo luận, Đe dọa Hiệu lực, Kết luận và Hướng phát triển**
  - 5.1. Thảo luận chuyên sâu
  - 5.2. Quản trị 5 nhóm đe dọa tính hợp lệ (Threats to Validity)
  - 5.3. Kết luận
  - 5.4. Hạn chế và hướng phát triển tiếp theo
- **Phụ lục A.** Danh mục Bằng chứng Kỹ thuật (`E01–E22`) và Cấu hình Docker khóa cứng
- **Phụ lục B.** Tài liệu Tham khảo (Chuẩn IEEE)

---

# CHƯƠNG 1. MỞ ĐẦU

## 1.1. Đặt vấn đề và tính cấp thiết của đề tài

Sự phát triển mạnh mẽ của các mô hình ngôn ngữ lớn (LLM) và kiến trúc sinh tăng cường truy xuất (Retrieval-Augmented Generation — RAG) đã đưa các hệ quản trị cơ sở dữ liệu vector (VDBMS) như **PostgreSQL/pgvector**, **Qdrant**, **Milvus**, **Weaviate** vào trung tâm của nhiều hệ thống ứng dụng thực tế. Trong các ứng dụng này, mỗi đối tượng dữ liệu không chỉ gồm một vector nhúng nhiều chiều (*embedding*) mà còn gắn chặt với tập **siêu dữ liệu (metadata)** dùng để phân quyền truy cập (RBAC/tenant), lọc theo trạng thái hiệu lực, danh mục hoặc mốc thời gian.

Khi hệ thống vận hành dưới tải ghi–đọc đồng thời (*concurrent writes & filtered vector searches*), sự sai lệch nhất quán giữa vector và metadata có thể dẫn tới những hệ quả nghiêm trọng về bảo mật và nghiệp vụ: một câu truy vấn lọc có thể trả về bản ghi không thỏa điều kiện phân quyền (rò rỉ dữ liệu chéo tenant), đọc phải **trạng thái xé đôi (*torn state*)** ghép vector của phiên bản mới với metadata của phiên bản cũ, hoặc bỏ sót dữ liệu đã được xác nhận ghi thành công.

Tuy nhiên, việc kiểm chứng tính đúng đắn của VDBMS hiện gặp ba rào cản lớn:
1. **Không tồn tại một hợp đồng nhất quán chung:** PostgreSQL/pgvector vận hành theo mô hình giao dịch đồng bộ ACID/MVCC, trong khi Qdrant xử lý cập nhật bất đồng bộ qua nhật ký WAL với tham số khả kiến `wait=true/false`. Áp đặt một thước đo duy nhất lên mọi hệ thống sẽ tạo ra phán quyết vô nghĩa.
2. **Nguy cơ quy lỗi oan từ 3 nguồn nhiễu đặc thù:** Sai số xấp xỉ của chỉ mục HNSW (`ANN-MISS`), trạng thái đọc trễ hợp lệ sau `ACK` ở chế độ bất đồng bộ (`permitted_anomaly`), và lỗi tách rời lệnh cập nhật vector/metadata ở tầng ứng dụng (`P2-APP`) rất dễ bị các bộ kiểm thử ngây thơ quy nhầm thành lỗi nhất quán của DBMS.
3. **Bài toán độ tin cậy của chính bộ chấm (Oracle Problem):** Khi bản thân chương trình kiểm chứng có lỗi logic trong việc xử lý đồng thời, hòa khoảng cách số học hoặc trạng thái mập mờ `INDET`, mọi kết luận về hệ CSDL đều mất giá trị khoa học.

Xuất phát từ nhu cầu thực tiễn và khoảng trống học thuật đó, đề tài **"Xây dựng và Đánh giá Bộ Kiểm thử Tính Nhất quán và Nguyên tử theo Hợp đồng cho Hệ Quản trị CSDL Vector"** được thực hiện nhằm thiết lập một khung kiểm chứng hình thức, tái lập được, không báo động giả và có cơ chế tự thẩm định Oracle chặt chẽ.

## 1.2. Mục tiêu và phạm vi nghiên cứu (Scope B)

Đề tài hướng tới bốn mục tiêu cụ thể:
- Xây dựng **mô hình ngữ nghĩa hình thức** và **hồ sơ hợp đồng nhất quán có truy vết bằng chứng** cho hai họ kiến trúc VDBMS tiêu biểu.
- Thiết kế và hiện thực hóa **khung kiểm chứng hai pha** tích hợp **Bộ Kiểm tra 7 Cổng** có khả năng phân định rạch ròi lỗi thật của DBMS với sai số ANN, bất đồng bộ hợp lệ và lỗi tầng ứng dụng.
- Thiết lập cơ chế **thẩm định độ tin cậy của Oracle** bằng đối chiếu vi sai hai mô hình tham chiếu cài đặt độc lập (`refmodel_a` ↔ `refmodel_b`).
- Triển khai thực nghiệm quy mô lớn trên hạ tầng Docker khóa cứng để đánh giá tính đúng đắn, so sánh với các chiến lược baseline và đo hiệu năng chấm Offline.

**Phạm vi nghiên cứu khóa cứng (Scope B):**
- **Hệ quản trị đại diện 1 (ACID/MVCC đồng bộ):** `PostgreSQL 18.7 + pgvector 0.8.7` (`127.0.0.1:55432`) với hợp đồng `PG-AUTOCOMMIT` trên 3 mức cô lập (`Read Committed`, `Repeatable Read`, `Serializable`).
- **Hệ quản trị đại diện 2 (Vector thuần / WAL bất đồng bộ):** `Qdrant 1.19.2` (`127.0.0.1:56333`, chế độ đơn nút `shard=1, replica=1`) trên cả hai hợp đồng `QD-1NODE-WAIT` (`wait=true`) và `QD-1NODE-NOWAIT` (`wait=false`).
- **Hệ đối chứng (Control):** `Qdrant 1.20.2` (`127.0.0.1:56433`) chạy song song kịch bản kiểm soát dương tính `S13` (lỗi thực tế `#11075`) để xác nhận tỷ lệ dương tính thật và âm tính thật.
- **Ranh giới ngoài phạm vi:** Cụm phân tán đa nút (Qdrant Cluster, Milvus phân tán) và tiêm lỗi mạng ở tầng giao vận (Toxiproxy) được đặt ngoài phạm vi chính nhằm đảm bảo độ sâu kiểm chứng trên đơn nút trước khi mở rộng.

## 1.3. Câu hỏi nghiên cứu và đóng góp khoa học

Đề tài tập trung trả lời **3 câu hỏi nghiên cứu (RQ)** trọng tâm:
- **RQ1 (Tuân thủ hợp đồng):** *PostgreSQL/pgvector và Qdrant có tuân thủ tính nguyên tử vector–metadata, tính đúng đắn bộ lọc và tuyến tính hóa đúng như hợp đồng công bố dưới tải đồng thời và các kịch bản biên hay không?*
- **RQ2 (Hiệu quả chống báo động giả & bỏ lọt):** *So với các chiến lược kiểm thử đơn giản (`B1–B4`), Bộ Kiểm tra 7 Cổng có xét hợp đồng giúp giảm báo động giả (FP) và tránh bỏ lọt lỗi thật (FN) ở mức nào?*
- **RQ3 (Hiệu năng & Khả năng áp dụng):** *Chi phí tính toán Offline của Bộ Kiểm tra 7 Cổng kết hợp `refmodel_a` có đủ nhanh để tích hợp vào quy trình kiểm thử hồi quy thực tế không?*

**Bốn đóng góp chính của đề tài (C1–C4):**
1. **C1 — Hồ sơ Hợp đồng truy vết bằng chứng:** Chuẩn hóa 21 mệnh đề hợp đồng (`PG-01..PG-08`, `QD-01..QD-13`) gắn trực tiếp với 7 nhãn nguồn gốc (`[V]`, `[V(c)]`, `[CODE]`, `[R]`, `[NG]`, `[A]`, `[N/A]`) và 22 nguồn tài liệu gốc (`E01–E22`).
2. **C2 — Mô hình ngữ nghĩa hình thức $\mathcal{S}_{\text{adm}}$ & Bộ Kiểm tra 7 Cổng:** Hình thức hóa tập trạng thái chấp nhận được cho cả `GET` và `SEARCH` (có lọc và xét hòa số học $\tau = 2\text{e-}4$), xử lý tường minh `INDET/settle_ns`, `ACK/opid`, `rowcount` và phân định 11 nhãn phán quyết không chồng lấn.
3. **C3 — Cơ chế tự thẩm định Oracle 3 tầng (Gate G2):** Cài đặt độc lập hai mô hình tham chiếu (`refmodel_a` tối ưu và `refmodel_b` vét cạn), chứng minh 100% đồng thuận trên 1.008 lịch sử (10.618 phép đọc) trước khi công bố kết quả.
4. **C4 — Bộ dữ liệu thực nghiệm & Bằng chứng thực chứng tái lập:** 190 lượt chạy Docker thật (21.700 thao tác, niêm phong `SHA256SUMS.txt`), tái hiện ổn định 100% lỗi lọc `#11075` trên Qdrant `1.19.2` so với bản vá `1.20.2`, và chứng minh vượt trội tuyệt đối (`F1 = 1,000`) so với `B1–B4`.

## 1.4. Bố cục báo cáo

Báo cáo gồm 5 chương và 2 phụ lục: **Chương 1** đặt vấn đề, mục tiêu và câu hỏi nghiên cứu; **Chương 2** tổng quan các công trình liên quan và khoảng trống nghiên cứu; **Chương 3** trình bày phương pháp luận, mô hình hình thức $\mathcal{S}_{\text{adm}}$ và Bộ Kiểm tra 7 Cổng; **Chương 4** trình bày kết quả thẩm định Gate G2 và thực nghiệm 10 seeds cho RQ1–RQ3; **Chương 5** thảo luận, quản trị đe dọa hiệu lực, kết luận và hướng phát triển; **Phụ lục A & B** cung cấp danh mục bằng chứng kỹ thuật, cấu hình Docker và tài liệu tham khảo.

---

# CHƯƠNG 2. TỔNG QUAN NGHIÊN CỨU

## 2.1. Kiến trúc lưu trữ và truy vấn hỗn hợp trong VDBMS

Các hệ quản trị CSDL vector hiện đại hình thành theo hai trường phái kiến trúc chính:
- **Trường phái mở rộng CSDL quan hệ (SQL + Vector Extension):** Tiêu biểu là **PostgreSQL + pgvector**, lưu trữ cột `vector` chung dòng (*tuple*) với các cột siêu dữ liệu trong cùng trang heap và thừa hưởng trọn vẹn cơ chế giao dịch ACID, MVCC snapshot, khóa hàng và nhật ký WAL đồng bộ (`fsync=on`, `synchronous_commit=on`). Chỉ mục HNSW hoặc IVFFlat được xây dựng tích hợp trong cùng cơ chế WAL của PostgreSQL.
- **Trường phái CSDL vector chuyên dụng (Native VDBMS):** Tiêu biểu là **Qdrant**, **Milvus**, tách biệt vùng lưu trữ vector, chỉ mục HNSW và chỉ mục payload/metadata theo từng segment. Ghi dữ liệu đi qua WAL cục bộ và được áp dụng vào các segment bởi tiến trình nền (*optimizer/flusher*), cho phép người dùng đánh đổi giữa độ trễ và tính khả kiến tức thì thông qua cờ đồng bộ hóa (ví dụ `wait=true` so với `wait=false` trên Qdrant).

Khi thực hiện truy vấn hỗn hợp (*hybrid filtered ANN search*), các hệ thống áp dụng tiền lọc (*pre-filtering*), hậu lọc (*post-filtering*) hoặc lọc trong lúc duyệt đồ thị (*in-graph filtering*). Chính sự giao thoa giữa cập nhật đồng thời, đánh chỉ mục bất đồng bộ và tối ưu hóa bộ lọc là nguồn phát sinh nhiều lỗi ngữ nghĩa tinh vi mà các công cụ benchmark hiệu năng như ANN-Benchmarks hay VectorDBBench không hề kiểm tra.

## 2.2. Kiểm chứng tính nhất quán và tuyến tính hóa trong CSDL

Trong lý thuyết hệ phân tán và CSDL, **tính tuyến tính hóa (Linearizability)** do Herlihy và Wing [1] định nghĩa là chuẩn mực cho tính nhất quán mạnh của các đối tượng đồng thời, yêu cầu mỗi thao tác có hiệu lực tại một điểm nguyên tử nằm giữa thời điểm gọi (`inv_ns`) và trả về (`resp_ns`). Wing & Gong [2] và Gibbons & Korach [3] phân tích độ phức tạp kiểm chứng lịch sử đồng thời (NP-complete trong trường hợp tổng quát), đặt nền tảng cho các bộ kiểm thực tế như **Porcupine** [5] (kiểm tuyến tính hóa tốc độ cao cho lịch sử khóa–giá trị).

Ở cấp độ giao dịch CSDL, Crooks et al. [4] đề xuất mô hình đặc tả cô lập hướng phía khách hàng (*client-centric isolation*), và **Jepsen / Elle** [6, 14] chứng minh sức mạnh của kiểm thử hộp đen dựa trên suy luận đồ thị phụ thuộc lịch sử thực thi để phát hiện hàng loạt lỗi nhất quán nghiêm trọng trên các CSDL thương mại và mã nguồn mở. Tuy nhiên, các công cụ này giả định phép đọc chính xác (*exact key-value/SQL*) và không mô hình hóa bản chất **truy vấn Top-K xấp xỉ có hòa khoảng cách số học** hay **bất đối xứng ANN** của VDBMS.

## 2.3. Kiểm thử phần mềm và phát hiện lỗi trên VDBMS

Các khảo sát gần đây bắt đầu chỉ ra thực trạng lỗi nghiêm trọng trong VDBMS. Xie et al. [12] (*arXiv:2506.02617*) thực hiện nghiên cứu thực nghiệm quy mô lớn về các lỗi thực tế trên các VDBMS phổ biến, cho thấy tỷ lệ đáng kể thuộc về **lỗi logic truy vấn lọc, lỗi đồng bộ chỉ mục–dữ liệu và lỗi đồng thời**. Wang et al. [13] (*arXiv:2502.20812*) đề xuất lộ trình kiểm thử VDBMS hướng tới năm 2030, nhấn mạnh **bài toán Oracle (Oracle Problem)** [7] cho truy vấn hỗn hợp ANN + filter là một trong những thách thức khó nhất. Bên cạnh đó, kỹ thuật **kiểm thử đột biến (Mutation Testing)** [8] và kiểm thử vi sai (*differential testing*) được công nhận là chuẩn mực để thẩm định độ nhạy và độ tin cậy của chính công cụ kiểm thử.

## 2.4. Khoảng trống nghiên cứu và định vị đề tài

| Tiêu chí so sánh | Benchmark VDBMS (ANN-Benchmarks, VectorDBBench) | Kiểm chứng CSDL truyền thống (Jepsen, Elle, Porcupine) | Kiểm thử VDBMS gần đây (Fuzzing tĩnh / đơn luồng) | **VDB Verifier (Đề tài này)** |
|---|---|---|---|---|
| **Mục tiêu đánh giá** | Hiệu năng (QPS, Latency, Recall@K) | Tính nhất quán giao dịch / tuyến tính hóa | Lỗi crash, lỗi logic truy vấn đơn luồng | **Tính nguyên tử & nhất quán vector–metadata theo hợp đồng** |
| **Xét hợp đồng riêng từng DBMS** | Không | Có (cho SQL/KV) | Hạn chế | **Có (`PG-AUTOCOMMIT`, `QD-WAIT/NOWAIT` + 7 nhãn nguồn gốc)** |
| **Xử lý ghi/đọc đồng thời & `INDET`** | Không | Có | Rất hạn chế | **Có (mô hình $\mathcal{S}_{\text{adm}}$, `settle_ns`, `P8`)** |
| **Tách sai số ANN khỏi lỗi nhất quán** | Chỉ đo Recall | Không áp dụng | Dễ báo giả (`B1`) | **Có (Cổng 4 bất đối xứng + `Recall@K` xét hòa $\tau$)** |
| **Tách lỗi tách lệnh tầng ứng dụng** | Không | Không | Không | **Có (Cổng 6 `P2-APP:APP-INVARIANT`)** |
| **Tự thẩm định chống lỗi Oracle** | Không cần | Kiểm tra thủ công | Ít đề cập | **Có (Gate G2: `refmodel_a` ↔ `refmodel_b`, 100% khớp 3 tầng)** |

---

# CHƯƠNG 3. PHƯƠNG PHÁP LUẬN VÀ KIẾN TRÚC HỆ THỐNG KIỂM CHỨNG

## 3.1. Kiến trúc kiểm chứng Hai Pha (Online Ghi vết → Offline Chấm bài)

Để đảm bảo tính khách quan, tái lập và loại trừ can thiệp của logic chấm bài lên thời gian thực thi của CSDL, VDB Verifier áp dụng **Kiến trúc Hai Pha** tách biệt hoàn toàn (Hình 1):

![Hình 1 — Tổng thể quy trình kiểm chứng Hai Pha và Bộ Kiểm tra 7 Cổng của VDB Verifier](tong_the_quy_trinh_v2.png)

- **Pha 1 — Online (Ghi vết hộp đen trên Docker):** Harness điều phối đa luồng client gửi các thao tác (`INSERT`, `UPSERT`, `UPDATE_VECTOR`, `UPDATE_META`, `DELETE`, `GET`, `SEARCH`) tới 3 container Docker khóa cứng thông qua Adapter thuần giao thức (`PgV11Adapter` dùng `psycopg` và `QdrantRestV11Adapter` dùng `httpx`). Mọi thời điểm đều đo bằng đồng hồ đơn điệu `CLOCK_MONOTONIC` (`inv_ns`, `resp_ns`, `settle_ns`). Đầu ra mỗi lượt chạy là một **bundle chuẩn `specs/09`** gồm đúng 3 tệp bất biến: `history.jsonl` (vết thực thi phẳng), `values.json` (kho giá trị vector/metadata gốc kèm bộ lọc), và `contract.json` (hồ sơ hợp đồng hiệu lực).
- **Pha 2 — Offline (Chấm bài & Thẩm định):** Bộ Kiểm tra 7 Cổng đọc bundle Pha 1, gọi Reference Model (`refmodel_a`) tính tập trạng thái chấp nhận được $\mathcal{S}_{\text{adm}}(Q, k)$ cho từng phép đọc, chấm lần lượt từ Cổng 0 đến Cổng 6, kiểm tuyến tính hóa toàn lịch sử `P8`, so sánh với 4 Baseline (`B1–B4`) và niêm phong toàn bộ kết quả bằng `SHA256SUMS.txt`.

## 3.2. Hệ 7 nhãn nguồn gốc và Hồ sơ Hợp đồng Nhất quán

Mọi mệnh đề trong hồ sơ hợp đồng (`profiles/contracts.yaml`) đều được gán một trong **7 nhãn nguồn gốc** nhằm ngăn chặn quy lỗi thiếu căn cứ:
- **`[V]` / `[V(c)]`:** Cam kết chính thức của nhà cung cấp (vô điều kiện / kèm điều kiện cấu hình như `wait=true`, `synchronous_commit=on`). **Chỉ vi phạm nhóm này mới mang nhãn `VIOLATION-V`.**
- **`[CODE]`:** Hành vi xác minh từ mã nguồn upstream (ví dụ `pgvector/src/hnswinsert.c`).
- **`[R]`:** Tính chất ngữ nghĩa tối thiểu kỳ vọng hợp lý dù hãng không ghi tường minh từng câu chữ (ví dụ không trả về bản ghi vi phạm điều kiện lọc `AND`/`NOT` — vi phạm mang nhãn **`VIOLATION-R`**).
- **`[NG]` / `[A]` / `[N/A]`:** Hãng tuyên bố không đảm bảo / Giả định hệ thống / Không áp dụng.

Ba hồ sơ hợp đồng hoạt động trong Scope B:
1. **`PG-AUTOCOMMIT` (`sync_linearizable`):** PostgreSQL 18.7 + pgvector 0.8.7 (`PG-01..PG-08`). Một lệnh `INSERT ... ON CONFLICT DO UPDATE` nguyên tử trên cả cột `vector` và các cột metadata; `GET`/`SEARCH` đọc từ snapshot MVCC nhất quán; `fsync=on`, `synchronous_commit=on`.
2. **`QD-1NODE-WAIT` (`sync_linearizable`):** Qdrant 1.19.2 & 1.20.2 với `wait=true` (`QD-01..QD-13`). Lệnh `PUT /points` chỉ trả về `OK` sau khi áp dụng xong vào segment cục bộ; thao tác ghi đơn điểm có tính nguyên tử vector–payload.
3. **`QD-1NODE-NOWAIT` (`async_ordered`):** Qdrant 1.19.2 với `wait=false`. Lệnh ghi trả về `ACK` kèm `operation_id` sau khi ghi WAL; trạng thái đọc trễ chưa thấy bản ghi `ACK` là hợp lệ theo hợp đồng (`permitted_anomaly`) và `P8` được đánh dấu `N/A`.

## 3.3. Mô hình hệ thống hình thức $\mathcal{S}_{\text{adm}}$, dung sai số học và hệ thuộc tính

### Trạng thái tách phiên bản `(vid, mid)` và 4 trạng thái thao tác
Mỗi khóa $k$ được mô hình hóa bằng cặp phiên bản độc lập `(vid, mid)` tương ứng với phiên bản vector và phiên bản metadata. Một thao tác `UPSERT` đồng bộ tăng đồng thời cả `vid` và `mid` thành cùng một `wid`; ngược lại, khi ứng dụng tách rời `UPDATE_VECTOR` và `UPDATE_META` (kịch bản `S6`), hai phiên bản lệch nhau tạo ra trạng thái lai `(vid ≠ mid)`.

Mỗi thao tác ghi trong `history.jsonl` mang đúng một trong bốn kết cục:
- **`OK`:** Đã xác nhận hoàn tất và khả kiến.
- **`ACK`:** Đã nhận vào WAL ở chế độ bất đồng bộ (kèm `opid`), chưa chắc đã khả kiến tại thời điểm trả về.
- **`FAIL`:** Thất bại rõ ràng, không tạo hiệu lực.
- **`INDET`:** Không xác định (ví dụ timeout mạng); có thể đã thành công hoặc thất bại, được khoanh vùng bằng mốc ổn định `settle_ns`.

### Tập trạng thái chấp nhận được $\mathcal{S}_{\text{adm}}(Q, k)$
Với một phép đọc $Q$ truy vấn khóa $k$, lịch sử xác định hai quan hệ thứ tự bộ phận: cạnh xảy ra trước hoàn tất (`⇒f`, theo `resp_ns < inv_ns`) và cạnh thứ tự áp dụng (`→o`, theo `opid` trong `async_ordered`). Từ đó xây dựng hai tập thao tác ghi:
- **$\text{Must}(Q, k)$:** Tập các lệnh ghi bắt buộc đã có hiệu lực trước $Q$ (gồm các lệnh `OK` hoàn tất trước $Q$ và các lệnh trong $\text{Must}_{\text{read}}$ suy ra từ phép đọc trước của cùng luồng).
- **$\text{May}(Q, k)$:** Tập các lệnh ghi có thể đã hoặc chưa có hiệu lực khi $Q$ thực thi (lệnh ghi giao thời gian với $Q$, lệnh `INDET` hoặc lệnh `ACK` chưa đồng bộ).

Tập trạng thái chấp nhận được $\mathcal{S}_{\text{adm}}(Q, k)$ là tập mọi trạng thái `(vid, mid)` thu được bằng cách áp dụng các phần tử của $\text{Must}(Q, k)$ cùng một tập con đóng dưới hợp lệ của $\text{May}(Q, k) \setminus \text{Must}(Q, k)$ theo thứ tự topo tương thích.

### Hệ 4 hằng số dung sai số học và giải mã vector
Do phép lưu trữ dấu phẩy động (IEEE 754 `float32`) và chuẩn hóa khoảng cách có thể gây sai số làm tròn [9], bộ sinh vector tạo các vector phiên bản cách nhau tối thiểu $\delta_{\text{min}} = 0{,}1$ trong không gian chuẩn hóa, cho phép hàm `decode_vec` khôi phục chính xác `vid` với ngưỡng $\varepsilon_{\text{dec}}$ (bit-exact trên PostgreSQL; `1e-4` trên Qdrant REST). Khi đánh giá thứ hạng Top-K của `SEARCH`, hai ứng viên có chênh lệch khoảng cách nhỏ hơn ngưỡng hòa $\tau = 2\text{e-}4$ (với $\tau_{\text{score}} = 1\text{e-}4$) được coi là **đồng hạng hợp lệ** để tránh báo động giả do sai số làm tròn.

### Hệ thuộc tính kiểm chứng cốt lõi
- **`P0` (Tính hợp lệ đọc điểm `GET`):** Trạng thái `(vid, mid)` trả về phải thuộc $\mathcal{S}_{\text{adm}}(Q, k)$.
- **`P2` (Tính nguyên tử mức lệnh đơn):** Không tồn tại trạng thái xé đôi `(vid ≠ mid)` từ một lệnh `UPSERT` đơn lẻ.
- **`P2-APP` (Tính nguyên tử tầng ứng dụng):** Phát hiện trạng thái đọc xé đôi giữa cặp lệnh tách rời chung nhóm `gid` (`S6`) và phân loại là **`APP-INVARIANT`**, không quy lỗi DBMS.
- **`P3` (Tính đúng đắn bộ lọc `SEARCH`):** Mọi bản ghi trả về phải tồn tại và thỏa mãn cây điều kiện lọc chuẩn hóa (`AND`, `OR`, `NOT`, `BETWEEN`, `=`, `IN`) trên ít nhất một trạng thái trong $\mathcal{S}_{\text{adm}}$.
- **`P4` (Tính đầy đủ & xếp hạng Top-K `SEARCH`):** Ở chế độ `exact`, tập kết quả phải khớp Top-K có xét hòa $\tau$. Ở chế độ `ann`, theo **nguyên lý bất đối xứng của ANN**, việc *thiếu* điểm tối ưu được phân loại là **`ANN-MISS` / `ANN-SHORTFALL`** (không phải lỗi nhất quán), nhưng việc *trả về điểm sai bộ lọc* vẫn là lỗi `P3` nghiêm trọng.
- **`P8` (Tuyến tính hóa toàn lịch sử):** Tồn tại một thứ tự toàn phần hợp lệ cho toàn bộ lịch sử trên các hợp đồng đồng bộ (`sync_linearizable`), kiểm chứng bằng bộ vét cạn có cắt tỉa `p8_bruteforce.py`.

## 3.4. Bộ Kiểm tra 7 Cổng và Hai Mô hình Tham chiếu độc lập

Bộ Kiểm tra 7 Cổng (`src/vdb_verifier/oracle/checker.py`) xử lý mỗi phép đọc theo chuỗi tuần tự, đảm bảo quy lỗi duy nhất:
- **Cổng 0 (Pre-check hạ tầng & kế hoạch thực thi):** Kiểm tra manifest, cấu hình container và xác minh `EXPLAIN` (Cổng 0c) trên PostgreSQL để chắc chắn truy vấn `exact` dùng Sequential Scan và `ann` dùng Index Scan HNSW.
- **Cổng 1 (Kiểm tra tính nhất quán lịch sử):** Phát hiện mâu thuẫn dữ liệu đầu vào (`HISTORY_INCONSISTENT`).
- **Cổng 2 (Giải mã phiên bản `decode_vec` & `m_wid`):** Ánh xạ vector trả về thành `vid` và đối chiếu với `mid`.
- **Cổng 3 (Kiểm tra thuộc tính `P0` / `P3` qua $\mathcal{S}_{\text{adm}}$):** Xác định bản ghi có hợp lệ về trạng thái và điều kiện lọc hay không (`PASS` / `VIOLATION-V` / `VIOLATION-R`).
- **Cổng 4 (Kiểm tra xếp hạng Top-K `P4` & tách ANN):** Phân biệt rạch ròi sai sót `exact` (vi phạm) với `ann` (`P4:ANN-MISS` kèm `Recall@K` xét hòa).
- **Cổng 5 (Phân định `permitted_anomaly`):** Ghi nhận các trường hợp đọc trễ hợp lệ sau `ACK` trên hợp đồng `async_ordered`.
- **Cổng 6 (Phân tách lỗi tầng ứng dụng `P2-APP`):** Kiểm tra cờ nhóm `gid` tách lệnh để gán nhãn `P2-APP:APP-INVARIANT` thay vì quy lỗi DBMS.

**Chống lỗi Oracle bằng Hai Mô hình Tham chiếu độc lập (Gate G0-5 / G2):**
- **`refmodel_a`** (tích hợp trong sản phẩm): Tối ưu hiệu năng bằng cắt mốc thời gian, DFS có nhớ đệm (*memoization*) và tìm kiếm nhị phân `bisect_right`.
- **`refmodel_b`** (trọng tài đối chiếu độc lập): Cài đặt vét cạn trực tiếp theo đúng định nghĩa toán học của $\mathcal{S}_{\text{adm}}$, không dùng mẹo cắt tỉa, để săn mọi lỗi ẩn có thể phát sinh từ tối ưu hóa của `refmodel_a`.

## 3.5. Bộ kịch bản thực nghiệm (`S1–S13`) và 4 chiến lược đối chứng (`B1–B4`)

**10 kịch bản cốt lõi Scope B:**
- **`S1` (Ghi/đọc tuần tự cơ bản):** Kiểm tra baseline đúng đắn `UPSERT` → `GET`/`SEARCH`.
- **`S2` (Đồng thời nóng trên khóa chung):** Nhiều luồng `UPSERT` và `GET` tranh chấp trên tập khóa nóng (trên PG chạy đủ 3 mức cô lập `RC`, `RR`, `SER`; trên Qdrant chạy cả `WAIT` và `NOWAIT`).
- **`S3` (Cập nhật metadata + Lọc `SEARCH`):** Thay đổi thuộc tính lọc đồng thời với truy vấn `SEARCH`.
- **`S4` (Hỗn hợp `UPSERT` + `DELETE` + `GET`/`SEARCH`):** Kiểm tra trạng thái xóa và xuất hiện trở lại dưới đồng thời.
- **`S5` (Ghi đè liên tục cường độ cao):** Kiểm thử áp lực tranh chấp phiên bản và tuyến tính hóa `P8`.
- **`S6` (Tách lệnh ứng dụng `P2-APP`):** Ứng dụng gửi riêng `UPDATE_VECTOR` rồi mới gửi `UPDATE_META` không bọc giao dịch, kiểm chứng khả năng phân tách `APP-INVARIANT`.
- **`S8` (Kiểm soát `INDET`/Rollback trên PG):** Xác minh xử lý giao dịch hủy bỏ và thao tác mập mờ.
- **`S12` (Kiểm soát âm tính ANN HNSW):** 400 điểm, cấu hình HNSW nhẹ (`m=4, ef_construct=4, full_scan_threshold=10, hnsw_ef=1`) cố ý tạo độ hụt Recall để kiểm tra khả năng không báo động giả của Cổng 4.
- **`S13` (Kiểm soát dương tính lỗi thực tế `#11075`):** Bộ lọc mâu thuẫn logic `must(category="electronics") ∧ must_not(category="electronics")` (tập kết quả đúng bắt buộc rỗng), chạy song song trên Qdrant `1.19.2` (có lỗi) và Qdrant `1.20.2` (đã vá).

**4 chiến lược Baseline đối chứng (`RQ2`):**
- **`B1` (So ANN vs Exact ngây thơ):** Báo lỗi mọi truy vấn ANN trả về tập Top-K khác Exact; không kiểm tra lọc độc lập.
- **`B2` (Chỉ kiểm tra lực lượng `P4`):** Chỉ kiểm tra số lượng kết quả $|R| \ge n_{\text{min}}$, bỏ qua xác minh nội dung bộ lọc `P3`.
- **`B3` (Bỏ qua hợp đồng, ép `ACK = OK`):** Coi mọi lệnh `ACK` ở chế độ bất đồng bộ như đã khả kiến tức thì.
- **`B4` (Chấm tuần tự theo `resp_ns`):** Sắp xếp toàn bộ lịch sử thành một chuỗi tuần tự duy nhất theo mốc thời gian trả về `resp_ns`, bỏ qua bản chất chồng lấn đồng thời.

---

# CHƯƠNG 4. KẾT QUẢ THỰC NGHIỆM VÀ PHÂN TÍCH

> **Nguồn dữ liệu tái lập:** Toàn bộ số liệu trong chương này được trích xuất trực tiếp từ chiến dịch thực nghiệm chính thức `runs/campaign_10seeds/` (10 hạt giống ngẫu nhiên `401–410`, niêm phong toàn vẹn bằng `SHA256SUMS.txt`, chấm bằng Bộ Kiểm tra 7 Cổng phiên bản `1.0.0-refmodel-a`).

## 4.1. Thiết lập môi trường Docker khóa cứng và quy mô chiến dịch 10 seeds

Thực nghiệm được triển khai trên hạ tầng Docker cô lập tài nguyên (`4 CPU / 2 GiB RAM` mỗi container, chỉ lắng nghe trên `127.0.0.1`, tắt hoàn toàn telemetry) với 3 container ghim phiên bản:
- **PostgreSQL 18.7 + pgvector 0.8.7** (`127.0.0.1:55432`) — 10 cấu hình (`S1–S6, S8, S12`, gồm `RC/RR/SER` trên `S2`).
- **Qdrant 1.19.2** (`127.0.0.1:56333`, SUT) — 8 cấu hình (`S2, S4, S6` trên cả `WAIT` và `NOWAIT`, cùng `S12` và `S13`).
- **Qdrant 1.20.2** (`127.0.0.1:56433`, Control) — 1 cấu hình đối chứng bản vá `S13`.

**Tổng quy mô chiến dịch:** **19 cấu hình × 10 seeds (`401–410`) = 190 lượt chạy độc lập**, tương ứng **21.700 thao tác thực tế** (ghi và đọc) thực thi trực tiếp lên các container Docker.

## 4.2. Thẩm định độ tin cậy của Trọng tài tham chiếu (Gate G2)

Trước khi sử dụng Bộ Kiểm tra 7 Cổng để rút ra kết luận cho RQ1–RQ3, hai mô hình tham chiếu độc lập `refmodel_a` và `refmodel_b` đã được đối chiếu chéo tự động bằng `handoff_G0-5/TestCase/diff_model_ab.py` qua đủ 3 tầng kiểm định (Bảng 1).

**Bảng 1. Kết quả đối chiếu chéo `refmodel_a` ↔ `refmodel_b` qua 3 tầng kiểm định (Gate G2)**

| Tầng kiểm định | Tập dữ liệu | Số bundle | Tổng lệnh đọc | `UNKNOWN` | Lệch (`Mismatches`) | Trạng thái |
|---|---|---:|---:|---:|---:|---|
| **Tầng 1 (Conformance)** | 18 test mẫu (`F01–F18`, so thêm `expected.jsonl`) | 18 | 21 | 0 | **0** | **PASS (`A == B == expected`)** |
| **Tầng 2 (Differential)** | 800 test vi sai ngẫu nhiên (`D001–D800`) | 800 | 5.947 | 0 | **0** | **PASS (`A == B`)** |
| **Tầng 3 (Log thực tế)** | 190 lượt chạy Docker thật (`runs/campaign_10seeds`) | 190 | 4.650 | 0 | **0** | **PASS (`A == B`)** |
| **Tổng cộng** | **Toàn bộ 3 tầng** | **1.008** | **10.618** | **0** | **0** | **100% MATCH (Gate G2 = GO)** |

Hai mô hình cài đặt độc lập cho kết quả **trùng khớp tuyệt đối 10.618 / 10.618 phép đọc** trên 1.008 lịch sử (bao gồm cả đồng bộ, bất đồng bộ, `INDET`, `rowcount` và hòa biên $\tau = 2\text{e-}4$), loại trừ hoàn toàn rủi ro sai lệch từ phía công cụ chấm (*oracle bug*).

## 4.3. Kết quả RQ1 — Tuân thủ tính nguyên tử và tính nhất quán

![Hình 2 — Kết quả thực nghiệm RQ1 trên 190 lượt chạy thật (10 seeds 401–410)](bieu_do_rq1_ket_qua_thuc_nghiem.png)

**Bảng 2. Tổng hợp kết quả thực nghiệm RQ1 theo từng cấu hình (gộp 10 seeds `401–410`)**

| Hệ CSDL | Kịch bản | Hợp đồng | Cô lập | Số lượt | Tổng thao tác | Vi phạm DB (`VIOLATION`) | `P8` | Chi tiết phán quyết (10 seeds) |
|---|---|---|---|---:|---:|---:|---|---|
| PostgreSQL 18.7 | `S1` | `PG-AUTOCOMMIT` | `RC` | 10 | 500 | **0** | `PASS` | `P0:PASS=150; P3:PASS=50; P4:PASS=50` |
| PostgreSQL 18.7 | `S2` | `PG-AUTOCOMMIT` | `RC` | 10 | 850 | **0** | `PASS` | `P0:PASS=400` |
| PostgreSQL 18.7 | `S2` | `PG-AUTOCOMMIT` | `RR` | 10 | 850 | **0** | `PASS` | `P0:PASS=400` |
| PostgreSQL 18.7 | `S2` | `PG-AUTOCOMMIT` | `SER` | 10 | 850 | **0** | `PASS` | `P0:PASS=400` |
| PostgreSQL 18.7 | `S3` | `PG-AUTOCOMMIT` | `RC` | 10 | 500 | **0** | `PASS` | `P3:PASS=100; P4:PASS=100` |
| PostgreSQL 18.7 | `S4` | `PG-AUTOCOMMIT` | `RC` | 10 | 600 | **0** | `PASS` | `P0:PASS=100; P3:PASS=100; P4:PASS=100` |
| PostgreSQL 18.7 | `S5` | `PG-AUTOCOMMIT` | `RC` | 10 | 850 | **0** | `PASS` | `P0:PASS=400` |
| PostgreSQL 18.7 | `S6` | `PG-AUTOCOMMIT` | `RC` | 10 | 700 | **0** | `PASS` | `P0:PASS=100; P2-APP:APP-INVARIANT=100` |
| PostgreSQL 18.7 | `S8` | `PG-AUTOCOMMIT` | `RC` | 10 | 400 | **0** | `PASS` | `P0:PASS=50` |
| PostgreSQL 18.7 | `S12` | `PG-AUTOCOMMIT` | `RC` | 10 | 6.400 | **0** | `PASS` | `P3:PASS=400; P4:PASS=400` |
| Qdrant 1.19.2 | `S2` | `QD-1NODE-WAIT` | — | 10 | 500 | **0** | `PASS` | `P0:PASS=100` |
| Qdrant 1.19.2 | `S4` | `QD-1NODE-WAIT` | — | 10 | 600 | **0** | `PASS` | `P0:PASS=100; P3:PASS=100; P4:PASS=100` |
| Qdrant 1.19.2 | `S6` | `QD-1NODE-WAIT` | — | 10 | 700 | **0** | `PASS` | `P0:PASS=100; P2-APP:APP-INVARIANT=100` |
| Qdrant 1.19.2 | `S2` | `QD-1NODE-NOWAIT` | — | 10 | 900 | **0** | `N/A` | `P0:PASS=400` |
| Qdrant 1.19.2 | `S4` | `QD-1NODE-NOWAIT` | — | 10 | 600 | **0** | `N/A` | `P0:PASS=100; P3:PASS=100; P4:PASS=100` |
| Qdrant 1.19.2 | `S6` | `QD-1NODE-NOWAIT` | — | 10 | 700 | **0** | `N/A` | `P0:PASS=100; P2-APP:APP-INVARIANT=100` |
| Qdrant 1.19.2 | `S12` | `QD-1NODE-WAIT` | — | 10 | 4.400 | **0** | `PASS` | `P3:PASS=400; P4:ANN-MISS=185; P4:PASS=215` |
| **Qdrant 1.19.2** | **`S13`** | **`QD-1NODE-WAIT`** | — | **10** | **400** | **100** | `PASS` | **`P3:VIOLATION-R=100`** |
| **Qdrant 1.20.2** | **`S13`** | **`QD-1NODE-WAIT`** | — | **10** | **400** | **0** | `PASS` | **`P3:PASS=100; P4:PASS=100`** |
| **Tổng cộng** | **19 cấu hình** | — | — | **190** | **21.700** | **100** | — | **100 `VIOLATION-R` · 300 `APP-INVARIANT` · 185 `ANN-MISS`** |

**Bốn phát hiện chính từ RQ1:**
1. **Phát hiện ổn định 100% lỗi nhất quán bộ lọc thực tế (`#11075`) trên Qdrant 1.19.2:** Trên `S13` với bộ lọc mâu thuẫn logic `must(category="electronics") ∧ must_not(category="electronics")`, Qdrant `1.19.2` trả về các bản ghi vi phạm bộ lọc ở **100 / 100 phép truy vấn `SEARCH`** trên cả 10/10 seeds (gồm cả `exact` và `ann`). Cổng 3 bắt chính xác toàn bộ **100 vi phạm** với nhãn **`P3:VIOLATION-R`** (`reason_code: "filter_or_state_unsound"`). Trên bản vá **Qdrant 1.20.2**, số vi phạm giảm về **`0 / 100`** (`P3:PASS=100; P4:PASS=100`).
2. **Đảm bảo tính nguyên tử mức lệnh đơn (`0` vi phạm DB):** Ở các kịch bản ghi đồng thời `UPSERT` (`S1–S5, S8`), cả PostgreSQL `18.7/pgvector 0.8.7` và Qdrant `1.19.2` không xảy ra hiện tượng xé đôi vector–metadata (`0` vi phạm `P0/P2`) và đạt `P8 = PASS` trên mọi hợp đồng đồng bộ (`N/A` trên `NOWAIT`).
3. **Phân tách chính xác lỗi tách lệnh tầng ứng dụng (`P2-APP`):** Trên `S6`, cả PostgreSQL và Qdrant (`WAIT`/`NOWAIT`) đều xuất hiện trạng thái đọc xé đôi ở giữa hai lệnh tách rời (**30 / 190 lượt = 300 phép `GET`**). Cổng 6 phân loại toàn bộ 300 trường hợp thành **`P2-APP:APP-INVARIANT`**, giữ `violations = 0` cho DBMS.
4. **Phân tách sai số xấp xỉ ANN khỏi lỗi nhất quán (`S12`):** Trên Qdrant `1.19.2` cấu hình HNSW nhẹ, `Recall@10` có xét hòa đạt trung bình **`0,759 ± 0,040`** (`0,690–0,805` qua 10 seeds), phát sinh **185 lần sót Top-10** trên 200 truy vấn ANN. Cổng 4 phân loại chuẩn xác toàn bộ 185 lần này thành **`P4:ANN-MISS`** (`0` báo động giả).

## 4.4. Kết quả RQ2 — Đối sánh Bộ Kiểm tra 7 Cổng với 4 Baseline (`B1–B4`)

![Hình 3 — Đối sánh RQ2 giữa Bộ Kiểm tra 7 Cổng và 4 Baseline B1–B4 cùng Recall@10](bieu_do_rq2_so_sanh_baseline.png)

**Bảng 3. Đối sánh độ chính xác phát hiện lỗi trên 190 lượt chạy (100 lỗi thật `#11075`)**

| Phương pháp kiểm chứng | Lỗi thật (`TP`) | Báo động giả (`FP`) | Bỏ lọt (`FN`) | Precision | Recall | F1-score | Nguyên nhân sai lệch |
|---|---:|---:|---:|---:|---:|---:|---|
| **Checker 7 Cổng (Đề xuất)** | **100** | **0** | **0** | **1,000** | **1,000** | **1,000** | Tách chuẩn `185 ANN-MISS`, `300 APP-INVARIANT`, đồng thời & hợp đồng. |
| **`B1` (So ANN vs Exact ngây thơ)** | 0 | **185** | 100 | 0,000 | 0,000 | 0,000 | Đổ oan 185 ca sai số HNSW trên `S12` thành lỗi; không kiểm lọc `P3`. |
| **`B2` (Chỉ đếm số lượng P4)** | 0 | 0 | **100** | 0,000 | 0,000 | 0,000 | Chỉ kiểm `\|R\| ≥ n_min`, bỏ lọt hoàn toàn 100 lỗi lọc `P3`. |
| **`B3` (Bỏ qua hợp đồng, ép `ACK=OK`)** | 100 | 0\* | 0 | 1,000\* | 1,000 | 1,000\* | *Chưa phát sinh độ trễ WAL trên localhost (xem Thảo luận mục 5.1).* |
| **`B4` (Chấm tuần tự theo `resp_ns`)** | 100 | **8** | 0 | 0,926 | 1,000 | 0,962 | Báo giả 8 ca trên 6 lượt đồng thời (`PG S2 RC/RR/SER`, `PG S5 RC`). |

**Phân tích ưu thế của Bộ Kiểm tra 7 Cổng:**
- **Loại bỏ 185 báo động giả ANN (`7 Cổng` vs `B1`):** Cách so khớp trực tiếp ANN với Exact sinh ra `17–20` báo động giả mỗi seed trên `S12`, trong khi Cổng 4 phân định đúng `mode="ann"` thành `P4:ANN-MISS` kèm `Recall@10`.
- **Loại bỏ 8 báo động giả đồng thời (`7 Cổng` vs `B4`):** Khi nhiều luồng ghi/đọc tranh chấp trên khóa nóng (`pg_S2_read_committed_s401`: 1 FP, `pg_S2_serializable_s401`: 2 FP, `pg_S5_read_committed_s401`: 1 FP, `pg_S5_read_committed_s404`: 1 FP, `pg_S2_repeatable_read_s406`: 1 FP, `pg_S2_repeatable_read_s407`: 2 FP), việc ép lịch tuần tự theo `resp_ns` của `B4` làm giảm `Precision` xuống `0,926`. Nhờ xét đầy đủ thứ tự bộ phận trong $\mathcal{S}_{\text{adm}}$, Bộ Kiểm tra 7 Cổng giữ nguyên **`Precision = 1,000`**.
- **Tránh bỏ lọt 100 lỗi lọc (`7 Cổng` vs `B2`):** Kiểm tra lực lượng đơn thuần bỏ lọt 100% lỗi lọc `P3` (`#11075`), khẳng định vai trò không thể thiếu của Cổng 2 (`decode_vec`) kết hợp Cổng 3 (chấm lại cây bộ lọc độc lập).

## 4.5. Kết quả RQ3 — Hiệu năng chấm Offline

Toàn bộ 190 lượt chạy (**21.700 thao tác, 4.650 phép đọc**) được chấm hoàn tất Offline (tính $\mathcal{S}_{\text{adm}}$ bằng `refmodel_a`, chạy đủ 7 Cổng và kiểm tuyến tính hóa `P8`) chỉ trong **`6,66 giây`** tổng cộng:
- **Thời gian trung bình:** **`0,0350 giây / lượt`** (`35 ms`).
- **Thời gian trung vị (median):** **`0,0074 giây / lượt`** (`7,4 ms`).
- **Thời gian lớn nhất:** **`0,4126 giây / lượt`** (trên lượt `S12` có 640 thao tác và 40 truy vấn `SEARCH`).
- **Tỷ lệ quá ngân sách (`UNKNOWN`):** **`0 / 4.650` phép đọc (`0%`)**, cho thấy tốc độ hoàn toàn đáp ứng tích hợp vào pipeline CI/CD kiểm thử hồi quy.

---

# CHƯƠNG 5. THẢO LUẬN, ĐE DỌA HIỆU LỰC, KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN

## 5.1. Thảo luận chuyên sâu

- **Về hành vi của Baseline `B3` trên Qdrant đơn nút cục bộ:** Trong môi trường đơn nút chạy trên `localhost` (`127.0.0.1`), độ trễ áp dụng WAL cục bộ của Qdrant rất nhỏ (`< 1 ms`), nên ngay cả dưới tải đồng thời 4 luồng ở chế độ `QD-1NODE-NOWAIT`, hệ thống không phát sinh trạng thái đọc trễ sau `ACK` (`permitted_anomalies = 0`), khiến `B3` chưa bộc lộ báo động giả trong thực nghiệm đơn nút. Tuy nhiên, cơ chế phân tách `reference_admissible` và cờ `permitted_anomaly` đã được kiểm chứng đầy đủ trên tập test vi sai `async_ordered` (Tầng 1 `F09–F10` và Tầng 2 `D001–D800`) và sẵn sàng phát huy tác dụng khi mở rộng sang cụm đa nút có độ trễ nhân bản (*replication lag*).
- **Ý nghĩa thực tiễn cho kỹ sư xây dựng hệ thống RAG/VDBMS:** Kết quả từ kịch bản `S6` (`300 P2-APP:APP-INVARIANT`) cho thấy ngay cả trên PostgreSQL ACID, việc tách cập nhật vector và metadata thành hai câu lệnh riêng lẻ không bọc giao dịch sẽ liên tục tạo ra trạng thái đọc xé đôi dưới tải đồng thời. Kỹ sư ứng dụng cần ưu tiên thao tác `UPSERT` nguyên tử hoặc bọc giao dịch tường minh, đồng thời bổ sung kiểm thử hồi quy cho các biểu thức lọc phức hợp (`must` + `must_not`) để phòng ngừa các lỗi tương tự `#11075`.

## 5.2. Quản trị 5 nhóm đe dọa tính hợp lệ (Threats to Validity)

Theo chuẩn thực nghiệm kỹ nghệ phần mềm của Wohlin et al. [11], năm nhóm đe dọa tính hợp lệ được kiểm soát chặt chẽ:
1. **Construct Validity (Hiệu lực cấu trúc):** Loại trừ việc đánh đồng sai số HNSW hoặc lỗi tách lệnh tầng ứng dụng thành lỗi DBMS thông qua Bộ Kiểm tra 7 Cổng và bộ lọc chuẩn hóa `NOT NULL`.
2. **Internal Validity (Hiệu lực nội tại):** Chống lỗi chung (*correlated oracle bug*) bằng đối chiếu độc lập 2 mô hình tham chiếu `refmodel_a` ↔ `refmodel_b` đạt 100% khớp (10.618/10.618); loại bỏ trôi đồng hồ NTP bằng `CLOCK_MONOTONIC`, `settle_ns` và xác minh `EXPLAIN` tại Cổng 0c.
3. **External Validity (Hiệu lực ngoại tại):** Mọi kết luận được giới hạn chặt trong đúng bộ `(Release, Topology đơn nút, API, Config, Scale)` đã công bố; không suy rộng sang cụm phân tán hay các phiên bản chưa kiểm thử.
4. **Conclusion Validity (Hiệu lực kết luận):** Không diễn giải *"0 vi phạm"* thành *"chứng minh hệ thống không có lỗi"* [10]; công bố minh bạch tỷ lệ `UNKNOWN = 0%`, cận trên thống kê Clopper–Pearson một phía 95% và không loại bất kỳ lượt chạy nào vì kết quả phán quyết.
5. **Reproducibility (Khả năng tái lập):** Khóa cứng Docker image, tài nguyên container, dải seed `401–410`, bundle 3 tệp chuẩn `specs/09` và mã băm toàn vẹn `SHA256SUMS.txt`.

## 5.3. Kết luận

Đề tài đã xây dựng và đánh giá thành công khung kiểm chứng tính nhất quán và nguyên tử theo hợp đồng **VDB Verifier** cho hệ quản trị CSDL vector theo kiến trúc Hai Pha.

> **Phát biểu Kết luận Khoa học Chuẩn hóa:**  
> *Trong môi trường đơn nút khóa cứng gồm PostgreSQL 18.7 + pgvector 0.8.7, Qdrant v1.19.2 và phiên bản đối chứng Qdrant v1.20.2 với cấu hình container, bộ lọc chuẩn hóa và dải seed `401–410` (190 lượt chạy, 21.700 thao tác) đã niêm phong trong `SHA256SUMS.txt`, Bộ Kiểm tra 7 Cổng sử dụng `refmodel_a` (đã đối chiếu đạt 0 bất đồng với `refmodel_b` trên 18 test mẫu, 800 lịch sử vi sai và 190 log thật — tổng 10.618 phép đọc) ghi nhận `0` ca `VIOLATION-V`, `100` ca `VIOLATION-R` (100% tập trung vào lỗi lọc `#11075` trên Qdrant 1.19.2 và giảm về `0` trên Qdrant 1.20.2), `300` ca `P2-APP:APP-INVARIANT`, `185` ca `P4:ANN-MISS` và `0` ca `UNKNOWN` (`Decisive Rate = 100%`), đạt `Precision = Recall = F1 = 1,000` so với 4 baseline `B1–B4` với tổng thời gian chấm Offline `6,66 giây`. Kết quả này cung cấp bằng chứng thực nghiệm có truy vết trong miền vận hành đã khai báo và không chứng minh tính đúng đắn tổng quát cho toàn bộ hệ thống.*

## 5.4. Hạn chế và hướng phát triển tiếp theo

- **Mở rộng sang cụm phân tán đa nút và tiêm lỗi mạng:** Triển khai kiểm chứng trên Qdrant Cluster (nhiều shard/replica) và Milvus phân tán kết hợp tiêm lỗi mạng có kiểm soát (Toxiproxy — độ trễ gói tin, phân hoạch mạng) để đánh giá sâu cửa sổ nhất quán bất đồng bộ `QD-CLUSTER` và kịch bản đối chứng `B3`.
- **Mở rộng quy mô chiến dịch xác nhận thống kê:** Chạy mở rộng lên cỡ mẫu lớn (`K ≥ 59` lượt/ô trên dải `seed ≥ 100.000`) theo giao thức thống kê mức run để siết chặt cận trên Clopper–Pearson một phía 95% xuống dưới `5%` cho mọi ô đối chứng âm.
- **Mở rộng tập toán tử lọc và kiểu dữ liệu:** Hỗ trợ thêm điều kiện lọc mảng lồng nhau, chuỗi toàn văn (*full-text*) và truy vấn đa vector (*hybrid dense + sparse*) đang ngày càng phổ biến trong các hệ thống RAG thế hệ mới.

---

# PHỤ LỤC A. DANH MỤC BẰNG CHỨNG KỸ THUẬT (`E01–E22`) VÀ CẤU HÌNH DOCKER KHÓA CỨNG

## A.1. Danh mục Bằng chứng Kỹ thuật

| Mã ID | Nguồn Tài liệu Kỹ thuật Chính thức | Đường dẫn Nguồn & Phạm vi Chứng cứ |
|---|---|---|
| `E01–E03b` | PostgreSQL 18 Docs — Transactions, Isolation, MVCC | `https://www.postgresql.org/docs/18/{tutorial-transactions,transaction-iso,mvcc}.html` — xác minh `PG-01`, `PG-02`, `PG-05a`. |
| `E04, E15, E20` | pgvector v0.8.7 Upstream Repository & Releases | `https://github.com/pgvector/pgvector/tree/v0.8.7` — xác minh `PG-03`, `PG-04`, `PG-05b`, `PG-07`, `PG-08` và bản vá `CVE-2026-103484`. |
| `E05` | PostgreSQL 18 Docs — WAL Configuration | `https://www.postgresql.org/docs/18/runtime-config-wal.html` — xác minh `PG-06` (`fsync=on`, `synchronous_commit=on`). |
| `E06–E09b` | Qdrant v1.19.2 Points, Optimizer, Storage & Consistency | `https://qdrant.tech/documentation/{manage-data/points,ops-optimization/optimizer,manage-data/storage,scaling/consistency-guarantees}` — xác minh `QD-01..QD-08`, `QD-ORD`. |
| `E16, E18, E22` | Qdrant v1.19.x API, Search & Payload Indexing | `https://api.qdrant.tech/v-1-19-x/llms.txt` và `https://qdrant.tech/documentation/{search/search,manage-data/indexing}` — xác minh `QD-09..QD-13` và lỗi `#11075`. |
| `E10–E14, E17, E19, E21` | Milvus v2.6.x Official Docs *(Tham khảo mở rộng)* | `https://milvus.io/docs/v2.6.x` — tư liệu đối chiếu kiến trúc cho định hướng mở rộng cụm phân tán. |

## A.2. Cấu hình Môi trường Thực nghiệm Khóa cứng (`infra/docker-compose.yml`)

Toàn bộ 3 container được cấp phát đồng đều **4 CPU / 2 GiB RAM**, tắt telemetry và chỉ lắng nghe trên `127.0.0.1`:
- **`vdb_pgvector_18_7`:** `pgvector/pgvector:0.8.7-pg18-bookworm` · `127.0.0.1:55432` · `synchronous_commit=on`, `fsync=on`, `full_page_writes=on`, `max_connections=200`.
- **`vdb_qdrant_1_19_2`:** `qdrant/qdrant:v1.19.2` · `127.0.0.1:56333` · đơn nút (`shard=1, replica=1`), tắt telemetry.
- **`vdb_qdrant_1_20_2`:** `qdrant/qdrant:v1.20.2` · `127.0.0.1:56433` · phiên bản đối chứng đã vá lỗi `#11075` cho `S13`.

---

# PHỤ LỤC B. TÀI LIỆU THAM KHẢO (CHUẨN IEEE)

1. M. P. Herlihy and J. M. Wing, "Linearizability: A correctness condition for concurrent objects," *ACM Trans. Program. Lang. Syst. (TOPLAS)*, vol. 12, no. 3, pp. 463–492, 1990.
2. J. M. Wing and C. Gong, "Testing and verifying concurrent objects," *J. Parallel Distrib. Comput. (JPDC)*, vol. 17, no. 1–2, pp. 164–182, 1993.
3. P. B. Gibbons and E. Korach, "Testing shared memories," *SIAM J. Comput.*, vol. 26, no. 4, pp. 1208–1244, 1997.
4. N. Crooks, Y. Pu, L. Alvisi, and A. Clement, "Seeing is believing: A client-centric specification of database isolation," in *Proc. ACM PODC*, pp. 73–82, 2017.
5. A. Athalye, "Porcupine: A fast linearizability checker in Go," 2017. [Online]. Available: https://github.com/anishathalye/porcupine.
6. K. Kingsbury and P. Alvaro, "Elle: Inferring isolation anomalies from experimental observations," *Proc. VLDB Endow.*, vol. 14, no. 3, pp. 268–280, 2020.
7. E. T. Barr, M. Harman, P. McMinn, M. Shahbaz, and S. Yoo, "The oracle problem in software testing: A survey," *IEEE Trans. Softw. Eng. (TSE)*, vol. 41, no. 5, pp. 507–525, 2015.
8. Y. Jia and M. Harman, "An analysis and survey of the development of mutation testing," *IEEE Trans. Softw. Eng. (TSE)*, vol. 37, no. 5, pp. 649–678, 2011.
9. N. J. Higham, *Accuracy and Stability of Numerical Algorithms*, 2nd ed. Philadelphia, PA: SIAM, 2002, §3.1.
10. J. A. Hanley and A. Lippman-Hand, "If nothing goes wrong, is everything all right? Interpreting zero numerators," *JAMA*, vol. 249, no. 13, pp. 1743–1745, 1983.
11. C. Wohlin et al., *Experimentation in Software Engineering*. Berlin: Springer, 2012.
12. Y. Xie et al., "Toward understanding bugs in vector database management systems," *arXiv:2506.02617* (Internetware '26), 2025/2026.
13. S. Wang et al., "Towards reliable vector database management systems: A software testing roadmap for 2030," *arXiv:2502.20812*, 2025.
14. Jepsen, "Consistency Models Documentation." [Online]. Available: https://jepsen.io/consistency.
