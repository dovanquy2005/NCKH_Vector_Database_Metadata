# P2-04 — Task 2.9: đánh giá Porcupine cho P8 (linearizability theo khóa)

- **Ngày:** 2026-11-26.
- **Câu hỏi:** Porcupine có hỗ trợ được ngữ nghĩa thao tác của đề tài (đọc/ghi theo từng khóa, thao tác INDET, bằng chứng `rowcount`) mà không vi phạm giả định của mô hình hay không? Nếu có, có nên đưa P8 trở lại phạm vi không? (`DECISION_LOG` D-004 đã hoãn P8.)

## Công cụ và mã

| Thành phần | Mô tả |
|---|---|
| Checker | Porcupine **v1.3.1** (`github.com/anishathalye/porcupine`, MIT), ghim trong `tools/p8/porcupine_check/go.sum` |
| Build | Image `golang:1.25-bookworm@sha256:3b4a1151…6437` (go 1.25.14, linux/arm64). Image và module được tải sau khi bạn đồng ý. Checker chạy với `--network none` |
| Mô hình | `tools/p8/porcupine_check/main.go` (`NondeterministicModel`, chia theo khóa) |
| Bộ xuất lịch sử | `tools/p8/export_history.py` |
| Trình mô phỏng độc lập | `tools/p8/simulate.py` |
| Bộ chạy | `tools/p8/run_porcupine.py` |
| Dữ liệu | `results/raw/p8/` |

## 1. Phân tích tương thích (mô hình của đề tài so với giả định của Porcupine)

| Yêu cầu của đề tài | Porcupine | Cách mã hoá | Kết luận |
|---|---|---|---|
| Trạng thái theo khóa là ⊥ hoặc (vid, mid) | Mô hình người dùng tự định nghĩa | `state{present, vid, mid}` | Tương thích |
| Kiểm từng khóa riêng | Hỗ trợ phân hoạch theo khóa (P-compositionality) | Gom thao tác theo khóa, kiểm từng khóa với giới hạn thời gian | Tương thích |
| Thao tác INDET (có thể có hoặc không có tác động) | **Không có sẵn** (03, A11) | `NondeterministicModel`: bước đi trả {không đổi, đã áp dụng}. `Return = settle` (tác động, nếu có, xảy ra trước `settle`); nếu không có `settle` thì `Return` = cuối lịch sử | Tương thích, với cách mã hoá trên |
| Bằng chứng `rowcount` | Có thể đặt làm tiền điều kiện trong `Step` | `rowcount = 1` hoặc `0` → bước đi bất hợp lệ nếu sai | Tương thích |
| FAIL (chắc chắn không có tác động) | — | Loại khỏi lịch sử | Tương thích (đúng cho PG; thao tác bị rollback) |
| SEARCH, GET_DUAL (đọc nhiều khóa hoặc đọc suy ra) | Mô hình theo khóa không biểu diễn được | **Loại ra.** P8 chỉ áp dụng cho thao tác trên một khóa (`specs/03`, v1: "cấm đưa ANN Search đa khóa") | Giới hạn đã biết |
| Hợp đồng `async_ordered` (Qdrant `wait=false`) | Linearizability không phải hợp đồng của chế độ này | — | **Không áp dụng** (N/A) |
| Hết ngân sách | `CheckOperationsTimeout` trả `Unknown` | Ánh xạ sang UNKNOWN | Tương thích |

## 2. Thí nghiệm tương thích trên lịch sử mô phỏng

Trình mô phỏng **không** dùng 𝒮_adm. Mỗi thao tác có tác động nhận một điểm tuyến tính hoá ngẫu nhiên trong cửa sổ của nó. Thao tác INDET có tác động với xác suất 1/2, trong khoảng [call, settle]. Vì vậy mọi lịch sử chưa đột biến đều **tuyến tính hoá được theo cách xây dựng** (ground truth). Mỗi lịch sử gồm 2 khóa, 3 client, 6 thao tác/client, xác suất INDET 15%. Lịch sử đột biến thay một kết quả GET bằng một trạng thái khóa đó từng có thật, hoặc một cặp rách.

| Nhóm | Porcupine | Nguyên mẫu `semantics.py` (𝒮_adm theo từng phép đọc + Must suy ra từ phép đọc trước) | Số lịch sử |
|---|---|---|---|
| Hợp lệ (ground truth: tuyến tính hoá được) | Ok | PASS | **300 / 300** |
| Đột biến | Illegal | VIOLATION | 269 |
| Đột biến | Illegal | **PASS** | **6** |
| Đột biến | Ok | PASS | 25 (đột biến tình cờ vẫn chấp nhận được) |
| Bất kỳ | Ok | VIOLATION | **0** |

**Diễn giải:**
1. **Không báo sai** trên 300 lịch sử hợp lệ, ở **cả hai** checker. Với nguyên mẫu, đây là tín hiệu sớm cho H1a (soundness). Cỡ mẫu còn nhỏ và đây chỉ là nguyên mẫu, chưa phải reference model chính thức.
2. **Không có bất đồng về tính sound:** mỗi khi nguyên mẫu báo VIOLATION, Porcupine cũng báo Illegal. Điều này phù hợp với `specs/01` §5.4(a): 𝒮_adm là điều kiện **cần**.
3. **Nguyên mẫu không đầy đủ:** nó bỏ sót 6/275 lịch sử không tuyến tính hoá được (2,2%). Cả 6 trường hợp đã xem đều cùng một dạng — **bằng chứng đến sau**:
   - Một thao tác ghi OK **kết thúc sau** phép đọc, mang `rowcount` (ví dụ UPDATE với `rowcount = 0`, hoặc DELETE với `rowcount = 0`), chứng tỏ khóa đang vắng mặt vào lúc nó chạy.
   - Bằng chứng đó loại bỏ thứ tự duy nhất có thể giải thích quan sát của phép đọc trước.
   - 𝒮_adm theo từng phép đọc chỉ xét các thao tác *tính đến* lúc đọc, nên không thấy ràng buộc này. Ví dụ đầy đủ ở lịch sử 426, 417 và 315 trong `results/raw/p8/`.

**Thời gian:** tối đa 0,29 ms cho mỗi khóa.

## 3. Lịch sử thật (PostgreSQL 18.7 + pgvector 0.8.7)

| Run | Kịch bản | Số khóa | Thao tác một khóa | Nhiều thao tác nhất trên một khóa | Kết quả | Thời gian tối đa mỗi khóa |
|---|---|---|---|---|---|---|
| r…034503 | RANDOM uniform | 999 | 4.207 | 12 | **Ok** | 0,27 ms |
| r…034508 | RANDOM zipf | 957 | 4.228 | **448** | **Ok** | 0,22 ms |
| r…043858 | S1 | 200 | 280 | 3 | Ok | 0,09 ms |
| r…043900 | S2 | 20 | 423 | 404 | Ok | 0,22 ms |
| r…043901 | S4 | 200 | 240 | 3 | Ok | 0,19 ms |
| r…043903 | S6 | 20 | 450 | 23 | Ok | 0,10 ms |
| r…043905 | S8 (12 INDET) | 12 | 112 | 10 | Ok | 0,03 ms |
| r…043916 | S12 | 10.000 | 10.000 | 1 | Ok | 0,88 ms |

**Đối chứng dương trên chính các lịch sử thật** (cài một đột biến rồi kiểm lại):

| Đột biến | Kết quả |
|---|---|
| M1: đọc cũ — người đọc S2 thấy phiên bản đầu sau nhiều lần ghi | **Illegal** |
| M2: đọc rách — S6 Case A thấy (vid mới, mid cũ) | **Illegal** |
| M3: bỏ một thao tác INDET (APPLIED) đã có tác động ở S8 | **Illegal** |
| M4: dữ liệu đã xoá "sống lại" — RANDOM zipf, GET sau DELETE (`rowcount` = 1) thấy trạng thái trước khi xoá | **Illegal** |
| M5: đảo `rowcount` 1 → 0 của một UPDATE | **Illegal** |

**Diễn giải:**
- Trên các lịch sử đã chạy, mọi thao tác một khóa của PostgreSQL đều tuyến tính hoá được theo từng khóa. Đây là kết quả **mô tả, khám phá**: seed thuộc dải phát triển, cỡ mẫu nhỏ, và không phải dữ liệu xác nhận.
- Theo `specs/08`, kết quả này không được phát biểu thành "PG đúng". Nó chỉ cho thấy checker hoạt động và nhạy với 5 loại lỗi đã cài.

## 4. Quyết định về P8 (`DECISION_LOG` D-010)

**Đưa P8 trở lại phạm vi, có giới hạn:**
- Chỉ áp dụng cho thao tác một khóa (UPSERT, INSERT, UPDATE_VECTOR, UPDATE_META, DELETE, GET).
- Chỉ dưới hợp đồng `sync_linearizable`: PG-AUTOCOMMIT, và Qdrant `wait=true` một nút khi có phần B.
- Dùng Porcupine v1.3.1 với cách mã hoá ở §1. Dưới `async_ordered` thì P8 là N/A.

**Lý do:**
1. Mô hình khớp mà không phải nới giả định nào; INDET được mã hoá đúng nhờ `settle`.
2. Chi phí không đáng kể (dưới 1 ms mỗi khóa).
3. Porcupine bổ sung đúng phần mà 𝒮_adm theo từng phép đọc còn thiếu: bằng chứng đến sau. Đã đo được 2,2% trường hợp trên lịch sử mô phỏng.
4. Porcupine cũng là một **oracle độc lập, đã được công nhận**, để đối chiếu với reference model A/B (Task 2.6). Điều này đáp ứng một phần yêu cầu "tránh lỗi tương quan" của Task 2.6.

**Giới hạn được ghi lại:**
- Không kiểm SEARCH hay tính nhất quán snapshot giữa nhiều khóa.
- Thao tác INDET không có `settle` bị kéo dài tới cuối lịch sử, làm checker kém nhạy hơn. Vấn đề này không xảy ra ở PG nhờ cơ chế `settle`.
- Porcupine là phụ thuộc bên ngoài viết bằng Go, chạy trong container.

## 5. Hệ quả cho các phase sau

- **RQ1:** thêm nguồn đối chứng thứ tư cho checker — "checker đầy đủ" (Porcupine). Có thể báo cáo độ phủ của 𝒮_adm theo từng phép đọc so với linearizability đầy đủ: khoảng 97,8% trên dữ liệu mô phỏng hiện tại.
- **Task 2.6:** reference model A/B phải khớp với Porcupine trên mọi lịch sử chỉ gồm thao tác một khóa. Phán VIOLATION mà Porcupine nói Ok là **lỗi của model**.
- **Trình mô phỏng `simulate.py`** là mầm cho bộ sinh độc lập mà H1a cần (`specs/08` §3). Cần mở rộng thêm SEARCH, nhiều khóa và nhóm `gid`.

---

## Đính chính (2026-11-26, Task E3 — `tests/regression/late_evidence/README.md`)

**Điều cần đính chính:** §2 (mục "Diễn giải", ý 3) mô tả cả sáu trường hợp nguyên mẫu bỏ sót là cùng một dạng "bằng chứng đến sau". Kết luận đó được rút ra sau khi xem ba trường hợp. Phân tích đầy đủ, có thu nhỏ lịch sử và kiểm tra rằng nguyên nhân được giữ nguyên, cho thấy **hai loại**:
- **Loại A** (315, 417, 426, 495): bằng chứng `rowcount` của một thao tác ghi OK chạy **sau hoặc chồng lấn** phép đọc. Thao tác đó không thuộc Must của phép đọc.
- **Loại B** (537, 551): thiếu **phép loại trừ** suy ra từ phép đọc trước, đối với thao tác INDET đã settle.

**Điều không thay đổi:** kết luận về P8 (D-010) và các số liệu của §2–3 vẫn giữ nguyên.

**Thêm:** ground truth độc lập (`tools/groundtruth/brute_lin.py`) khớp với Porcupine trên 600/600 lịch sử (`reports/P2-05`).
