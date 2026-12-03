# ket_qua — tệp kết quả bàn giao (chốt 2026-11-28)

Đọc trước: `../BAN_GIAO_2026-11-28.md` (đầy đủ) hoặc `../BAN_GIAO_2026-11-28.pdf` (tóm tắt).

| Thư mục | Nội dung | Bắt đầu từ |
|---|---|---|
| `01_trang_thai/` | Trạng thái nghiên cứu, nhật ký quyết định D-001…D-018, changelog, hướng dẫn tái lập | `RESEARCH_STATE.md` |
| `02_dac_ta/` | Đặc tả `specs/01`–`10` (bản 1.1), hợp đồng YAML, ma trận thuộc tính × kịch bản, QA_LOG, nguyên mẫu ngữ nghĩa | `04_Scenario_Specification.md`, `06_Oracle_Specification.md` |
| `03_bao_cao/` | Báo cáo câu hỏi nghiên cứu, phạm vi, thay đổi phương pháp; báo cáo Phase 2 P2-01…P2-15 | `P2-11` (đóng góp), `P2-13` (exact/ANN), `P2-14` (Qdrant, S11-LOAD) |
| `04_ket_qua/` | Bảng phán quyết 23 run thật (`run_verdict_table.csv`), summary checker, manifest mọi run, chỉ mục S11, pilot S11-LOAD (`PILOT_INDEX.json` + 27 manifest), ca quy lỗi, kết quả sim v2, manifest kịch bản / seed / dữ liệu thô, ảnh chụp môi trường | `run_verdict_table.csv`, `S11LOAD_pilot/PILOT_INDEX.json` |
| `05_tai_lieu/` | Task B: ma trận tiền lệ theo thuộc tính (B03), phản biện độ mới (B07), khoảng trống (B08), bàn giao Task C (B10), danh sách bài | `B10_Task_C_Handoff.md` |

- Lịch sử thô (`history.jsonl`) không có trong gói. Hash của từng tệp nằm trong `04_ket_qua/RAW_DATA_MANIFEST.csv`; bản gốc ở `results/raw/` của kho mã.
- Summary của 15 run PG chưa có trong `check_cache` được tạo lại ngày 2026-11-28 bằng checker hiện tại, không chạy Porcupine (P8 lấy từ brute-force).
- Kiểm toàn vẹn: `shasum -a 256 -c SHA256SUMS.txt` (chạy trong thư mục này).
