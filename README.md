# VDB Verifier — Khung Kiểm thử Tính Nhất quán theo Hợp đồng cho Vector DBMS (Spec v1.1)

Khung kiểm chứng thực nghiệm **Scope B** (theo chuẩn bàn giao [BanGiao_2026-11-28](BanGiao_2026-11-28/BAN_GIAO_2026-11-28.md) — Đặc tả `v1.1`) cho **PostgreSQL 18.7 + pgvector 0.8.7** và **Qdrant 1.19.2** (kèm **Qdrant 1.20.2** làm phiên bản đối chứng lỗi thật `S13`).

## Phạm vi & Phiên bản đã ghim (`D-001`, `D-002`, `D-008`)
- **PostgreSQL 18.7 + pgvector 0.8.7** (`127.0.0.1:55432`) — vá CVE-2026-103484 của bản `0.8.6`.
- **Qdrant 1.19.2** (`127.0.0.1:56333`, SUT đơn nút) và **Qdrant 1.20.2** (`127.0.0.1:56433`, đối chứng `S13`).
- **Ngoài phạm vi chính** (đã lưu trữ tại `_archive_v1/`): Milvus, Qdrant cluster 3-node, tiêm lỗi mạng Toxiproxy (`S9/S10`), batch nhiều khóa (`S7`), Delta Debugging.

## Cấu trúc thư mục chính
- `infra/docker-compose.yml`: Hạ tầng Docker hợp nhất 3 container (ghim phiên bản, tắt telemetry, giới hạn 4 CPU / 2 GiB).
- `profiles/contracts.yaml`: Nguồn chân lý duy nhất cho hợp đồng (`PG-AUTOCOMMIT`, `QD-1NODE-WAIT`, `QD-1NODE-NOWAIT`), 24 claim và ma trận nhãn nguồn gốc (`V / V(c) / CODE / R / NG / A / NA`).
- `src/vdb_verifier/`:
  - `core/contracts.py`, `core/schema_v11.py`, `core/generator_v11.py`: Lược đồ 21 trường JSONL, bundle `specs/09`, bộ sinh vector `δ_min = 0.1`, giải mã `decode_vec` (PG bit-exact / Qdrant `1e-4`), điều hướng khóa `D-009` (`initial_fraction = 0.8`).
  - `adapters/pg_v11.py`, `adapters/qdrant_rest_v11.py`: Adapter PG (kết nối exact riêng + `EXPLAIN` Cổng 0c + `settle` cho `INDET`) và Adapter Qdrant REST thuần (`httpx`, `OK/ACK/FAIL/INDET`, `QD-11/QD-13`).
  - `oracle/prototype_semantics.py`, `oracle/checker_v11.py`, `oracle/p8_bruteforce.py`: Checker **7 Cổng (0–6)**, 11 nhãn phán quyết, `permitted_anomaly` (GET & SEARCH), báo cáo 2 cấp (`verdicts` + `history_verdicts` P8). *(Lưu ý: `prototype_semantics.py` là nguyên mẫu — Reference Model A/B độc lập tuân thủ `specs/09` chờ đóng Gate **G0-5**.)*
  - `scenarios/suite_v11.py`: Bộ kịch bản `S1–S6, S8, S11, S12, S13`.
  - `validation/baselines_v11.py`: 4 Baseline (`B1–B4`), `recall@k` có xét hòa (`≤ 1.0`), hiệu chỉnh **Holm–Bonferroni**.
- `tests/test_spec_v11_refactor.py`: Bộ unit test kiểm định đầy đủ đặc tả `v1.1`.

## Chạy nhanh
```bash
docker compose -f infra/docker-compose.yml up -d
.venv\Scripts\pytest tests/test_spec_v11_refactor.py -v
```
