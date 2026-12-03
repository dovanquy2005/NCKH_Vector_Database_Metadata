# P2-10 — Thẩm định vi sai (Task F)

- **Ngày:** 2026-11-26.
- **Trạng thái Task F:** **BLOCKED.**
  - Điều kiện tiên quyết là hai reference model độc lập (A và B).
  - Hai model chưa được viết vì G0-5 (phân công người phát triển độc lập) còn mở và là quyết định của con người (`specs/10`, `reports/P2-05` A1).
  - Báo cáo này **không** chứa kết quả vi sai A↔B nào.
  - Phần đã làm được là phép **tam giác hoá** giữa các oracle *hiện có*. Phép này không thay được Task F.

## 1. Việc Task F đòi hỏi (chưa làm)

| Bước | Mô tả | Điều kiện | Trạng thái |
|---|---|---|---|
| F1 | Model A và Model B cùng đạt 14/14 fixture conformance (`tests/conformance/`) | Có hai model | BLOCKED |
| F2 | Chạy A và B trên cùng corpus (sim v2, sim v1, lịch sử PG thật), so `admissible`, `forced_writes`, `poss_elig`, `def_elig`, `must_in`, `n_min` | F1 | BLOCKED |
| F3 | Mọi bất đồng → phản ví dụ tối thiểu → quyết định *đặc tả nào đúng* do người phản biện (`tasks/Independent_Oracle_Reviewer.md`) | F2 | BLOCKED |
| F4 | Đặt tiêu chí J3: 0 bất đồng chưa giải thích trên corpus validation **chưa từng được nhìn thấy** (bộ mô phỏng: seed 10.000–19.999; run thật: seed 50.000–99.999; `experiments/SEED_MANIFEST.json`) | F3 | BLOCKED |

## 2. Tam giác hoá đã làm được (bằng chứng phát triển, không phải Task F)

| So sánh | Corpus | Kết quả | Độ độc lập |
|---|---|---|---|
| Brute-force (`tools/groundtruth/brute_lin.py`) ↔ Porcupine | sim v1, 600 lịch sử | 600/600 đồng ý | Cao: brute-force do agent khác viết chỉ từ định nghĩa; Porcupine là mã bên ngoài |
| Brute-force ↔ Porcupine | 8 lịch sử PG thật + 2 lịch sử S3/S5 | 10/10 tuyến tính hoá được, cả hai đồng ý | Cao |
| Nguyên mẫu (P0 cục bộ) ↔ ground truth P8 | sim v1 | 0 dương tính giả / 325 lịch sử hợp lệ; bỏ sót 6/275 so với mục tiêu toàn cục (đúng như thiết kế, `tests/regression/late_evidence/`) | Trung bình: hai định nghĩa khác nhau có chủ đích |
| Checker (nguyên mẫu) ↔ nhãn khi xây dựng | sim v2, 180 bundle (`results/raw/sim_v2_check.csv`) | 50/50 hợp lệ được chấp nhận; 130/130 đột biến bị phát hiện | **Thấp**: bộ sinh v2 do agent khác viết, nhưng corpus đã được dùng khi sửa checker |
| Backend nguyên mẫu ↔ fixture conformance | 13 tệp / 14 kỳ vọng | 14/14 | **Thấp**: cùng tác giả |

**Giới hạn của tam giác hoá:**
1. Cả backend nguyên mẫu lẫn kỳ vọng conformance đều xuất phát từ cùng một cách hiểu `specs/01`. Một lỗi đặc tả chung sẽ không lộ ra.
2. Porcupine và brute-force chỉ kiểm phần một khóa (P8). Chúng **không** nói gì về SEARCH (P3, P4), nhóm `gid` (P2) hay hợp đồng async.
3. Sim v2 là corpus phát triển. Muốn có số liệu thẩm định thì phải sinh corpus mới trong dải seed validation, sau khi checker đã được đóng băng.

## 3. Phát hiện vi sai có ích từ tam giác hoá

- **Late evidence (loại A và B):** nguyên mẫu P0 cục bộ không thấy bằng chứng `rowcount` đến muộn, cũng không thấy loại trừ do phép đọc gây ra. Brute-force và Porcupine thì thấy. Quyết định: giữ P0 cục bộ (sound, có thể quy lỗi cho quan sát) và dùng P8 làm mục tiêu toàn cục. Đã có erratum trong `reports/P2-04` và hồi quy 6/6.
- **Ba lỗi checker** (`reports/P2-09` §4) được phát hiện qua đối chiếu với nhãn khi xây dựng và dữ liệu thật, không phải qua vi sai A↔B.

## 4. Điều kiện mở khóa

1. Chủ nhiệm ghép tên vào M1–M5 và chỉ định người viết Model A ≠ người viết Model B ≠ người phản biện (`specs/10` §2). **Đây là quyết định của con người; báo cáo này không suy ra nó.**
2. Hai người viết thực hiện theo `tasks/Reference_Model_A_Implementation.md` và `tasks/Reference_Model_B_Implementation.md`, không đọc mã của nhau hay của nguyên mẫu.
3. Chạy F1→F4 như bảng §1.
