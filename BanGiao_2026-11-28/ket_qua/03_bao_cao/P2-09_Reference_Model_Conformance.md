# P2-09 — Conformance của reference model; property checker và bộ phân loại (Task F1, G, H)

- **Ngày:** 2026-11-26.
- **Trạng thái:**
  - **Conformance của Model A/B:** **BLOCKED** (G0-5). Hai model chưa tồn tại.
  - **Property checker và bộ phân loại:** **IMPLEMENTED** với backend *nguyên mẫu*. Đã kiểm trên bộ fixture chấp nhận (kết quả **phát triển**).

## 1. Conformance (`specs/09` §5)

| Đối tượng | Fixture (13 tệp / 14 kỳ vọng) | Ghi chú |
|---|---|---|
| Model A | — chưa có | Tài liệu giao việc: `tasks/Reference_Model_A_Implementation.md` |
| Model B | — chưa có | Tài liệu giao việc: `tasks/Reference_Model_B_Implementation.md` |
| Backend nguyên mẫu (`harness.checker.prototype_cli`) | **14/14** | Nguyên mẫu và kỳ vọng của fixture do **cùng một tác giả** viết, nên kết quả này chỉ là phép kiểm *nhất quán*, không phải bằng chứng độc lập. Người phản biện phải tự tính lại ít nhất 3 fixture |

## 2. Property checker (`src/harness/checker/`)

- **Kiến trúc:**
  - `bundle` nạp run thật (tái sinh giá trị theo `schedule_sha256`) hoặc bundle của bộ mô phỏng.
  - `backend` trả 𝒮_adm và kỳ vọng SEARCH theo `specs/09`.
  - `classify` kiểm W1–W4 và P0–P7 theo từng quan sát, đi qua các cổng 0–6.
  - `p8` cho phán quyết cấp lịch sử bằng Porcupine và brute-force.
  - `run` là CLI.
- **Phán quyết được ghi ở hai cấp:**
  - `verdicts.jsonl`: cấp quan sát, mỗi dòng là một cặp (quan sát, thuộc tính).
  - `history_verdicts.jsonl`: P8 và HISTORY-INCONSISTENT. Lý do tách: một lịch sử không tuyến tính hoá được không nhất thiết chỉ ra được *một* quan sát chịu trách nhiệm (`tests/regression/late_evidence/README.md`).
- **Chuỗi bằng chứng trong mỗi bản ghi:** `history_id`, `observation_id`, `operation_id`, `property_id`, `contract_id`, `verdict`, `reason_code`, `reference_model_verdict` (tên backend), `porcupine_verdict` (cấp lịch sử), `supporting_operation_ids`, `counterexample` (trạng thái quan sát được và 𝒮_adm), `numerical_tolerance`, `uncertainty_reason`, `checker_version`.
- **Chính sách nhiều nhãn:** mỗi cặp (quan sát, thuộc tính) có tối đa một phán quyết; một quan sát có thể có phán quyết ở nhiều thuộc tính.
  - Trong một thuộc tính, cổng thất bại đầu tiên quyết định.
  - Quan sát nằm ngoài 𝒮_adm được quy cho đúng một trong P1c, P1b, P5, P2, P0 theo thứ tự ưu tiên ở `specs/03`.
  - P0 được đổi thành P7a khi thao tác ghi bị thiếu là thao tác OK của chính client đó.
- **Nhãn V và R:** lấy từ `specs/02` `applicability`. Ô hỗn hợp "NG …; V(c) …" cho ra V(c) khi quan sát nằm ngoài 𝒮_adm, vì bất thường được cho phép (NG) luôn nằm *bên trong* 𝒮_adm.
- **Ma trận độ phủ:** `reports/P2-09_Property_Coverage.csv` (thuộc tính × kịch bản × hợp đồng × mức hỗ trợ × giới hạn × tình trạng kiểm).

## 3. Kết quả trên bộ fixture chấp nhận

**Lưu ý trung thực:** corpus mô phỏng v2 (seed phát triển 900–939) đã được **nhìn thấy trong lúc phát triển checker**. Ba lỗi checker được phát hiện và sửa nhờ nó, hoặc nhờ dữ liệu thật. Các con số dưới đây vì vậy là **kết quả phát triển / hồi quy**, không phải thẩm định.

| Bộ dữ liệu | Kết quả |
|---|---|
| sim v2, 40 bundle hợp lệ (sync) | 40/40 được chấp nhận (không có VIOLATION, HISTORY-INCONSISTENT hay P8 vi phạm) |
| sim v2, 10 bundle hợp lệ (async) | 10/10 được chấp nhận **sau khi sửa lỗi W3** (trước đó 10/10 dương tính giả); 1 bất thường được cho phép |
| sim v2, 130 bundle đột biến (13 toán tử × 10, đều được ghi là `guaranteed_illegal`) | **130/130 bị phát hiện**: 110 tại đúng thao tác bị đột biến, 20 ở cấp lịch sử (đảo `rowcount`, bằng chứng đến sau) |
| Lịch sử PG thật (S1, S2, S3, S4, S5, S6, S8, S12, RANDOM uniform) | 0 VIOLATION. S6: 18 APP-INVARIANT (khớp với số đếm thủ công). S8: 12 PASS-COND. S12: 0 vi phạm, 600 ANN-MISS, 200 ANN-SHORTFALL. P8 PASS ở mọi run (Porcupine và brute-force) |
| RANDOM zipf (khóa nóng 448 thao tác) | Lượt đầu **không xong sau hơn 12 phút** và bị dừng. Đã thêm giới hạn thời gian cấp run: phần chưa kiểm → UNKNOWN. Kết quả lượt có giới hạn 120 s: xem §5 |

**Thuộc tính được quy lỗi so với thuộc tính khai báo của toán tử:** khớp ở 9/13 toán tử. Bốn trường hợp khác được giải thích theo đặc tả:
- `realtime_precedence` → **P6**: cổng nguồn gốc (cổng 2) đứng trước cổng chấp nhận được (cổng 3).
- `stale_get` / `session_backwards` → **P7a / P0**: dưới hợp đồng đồng bộ, P0 có Must suy ra từ phép đọc trước bắt được trước P7b.
- `flip_rowcount` / `late_evidence` → cấp lịch sử (P8), kèm triệu chứng ở cấp quan sát.

## 4. Lỗi checker đã tìm và sửa trong Phase 2 (không lỗi nào được che đi)

1. **P1a dương tính giả** (40/60 trên S1 thật): phần search của `GET_DUAL` chỉ mang `m_wid`, nhưng checker so cả payload. Đã sửa bằng `decode(full_payload=False)`.
2. **W3 dương tính giả trên Qdrant** (10/10 bundle async): checker không đổi độ tương đồng sang khoảng cách như `specs/03` W3 yêu cầu (QA-003).
3. **Phân tích nhãn hỗn hợp NG/V(c)** (P5 dưới `QD-1NODE-NOWAIT`): checker sẽ trả PASS cho một vi phạm thứ tự. Đã sửa `violation_label`. Lỗi này được phát hiện khi viết test, trước khi có dữ liệu làm lộ ra.

## 5. Chi phí (dữ liệu sơ bộ cho RQ4)

- Hầu hết các run chỉ mất 0,3–11 giây. S12 (10.000 khóa, 800 SEARCH) mất 67 giây.
- **RANDOM zipf: lượt không có giới hạn không xong sau hơn 12 phút.**
  - Nguyên nhân: Must suy ra từ phép đọc trước (`forced_writes`, chi phí tỷ lệ với số thao tác ghi ứng viên nhân số lần DFS) trên khóa nóng có hàng trăm thao tác chồng lấn.
  - Lượt chạy lại với `--time-budget 120` (`results/raw/check_cache/r20261126T034508_56fe73/summary.json`): xong trong 122,06 s. Trong 2.536 phán quyết cấp quan sát có **1.519 UNKNOWN (59,9 %)** (P3 908, P0 611), 1.017 PASS, 0 VIOLATION. P8 cấp lịch sử: PASS (Porcupine `Ok`, brute-force `LINEARIZABLE`).
  - Porcupine kiểm cùng lịch sử dưới 1 ms mỗi khóa.
  - Kết luận sơ bộ: backend nguyên mẫu **không mở rộng được** cho tranh chấp nặng. Đây là điều kiện cho thiết kế của Model A (`tasks/`).
