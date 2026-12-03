# REPRODUCIBILITY

Trạng thái: **Phase 2, Task 2.1 — môi trường thực nghiệm** (2026-11-26). Tài liệu này sẽ được mở rộng ở Phase 5 với các bước chạy thực nghiệm.

## 1. Môi trường đã ghim phiên bản

| Thành phần | Phiên bản | Cách ghim | Đã xác minh |
|---|---|---|---|
| PostgreSQL | 18.7 (Debian 18.7-1.pgdg12+2) | image `pgvector/pgvector@sha256:38681dc6…9782` (tag `0.8.7-pg18-bookworm`, linux/arm64) | `SELECT version()` |
| pgvector | 0.8.7 | như trên | `pg_extension.extversion` |
| Qdrant (hệ được thử) | 1.19.2 (commit `016542aa5d`) | `qdrant/qdrant@sha256:b7b0444c…27ad` | `GET /` |
| Qdrant (đối chứng S13) | 1.20.2 (commit `23065a0bf6`) | `qdrant/qdrant@sha256:d2775927…acbcac` | `GET /` |
| Python | 3.12.11 (do uv quản lý) | `pyproject.toml` (`requires-python ==3.12.*`) + `uv.lock` | `capture_environment.py` |
| Thư viện | psycopg 3.3.9, qdrant-client 1.19.1, numpy 2.5.5, scipy 1.18.1, pyyaml 6.0.4, pytest 9.2.0 | ghim chính xác trong `pyproject.toml`; phụ thuộc bắc cầu ghim trong `uv.lock` | như trên |

**Cấu hình PostgreSQL** (trong `infra/docker-compose.yml`):
- `fsync = on`, `synchronous_commit = on`, `full_page_writes = on`;
- `client_connection_check_interval = 0` (giả định của S8);
- `max_parallel_maintenance_workers = 0`;
- `shared_buffers = 512MB`, `max_connections = 64`.

**Qdrant:** telemetry ẩn danh **tắt** (`QDRANT__TELEMETRY_DISABLED`).

**Tài nguyên:** mỗi container giới hạn 4 CPU / 2 GiB. Mọi cổng chỉ mở trên 127.0.0.1:

| Dịch vụ | Cổng |
|---|---|
| PG | 55432 |
| Qdrant (REST / gRPC) | 56333 / 56334 |
| Qdrant đối chứng | 56433 / 56434 |

**Ảnh chụp môi trường** tại Task 2.1: `artifacts/environment/2026-11-26_task2.1.json`, đạt 6/6 kiểm tra.

## 2. Dựng lại môi trường

Yêu cầu: Docker (Docker Desktop trên macOS), [uv](https://docs.astral.sh/uv/), có mạng để tải image và thư viện.

1. Tạo tệp mật khẩu thử nghiệm cục bộ. Tệp này không được commit:

   ```bash
   cp infra/.env.example infra/.env
   ```

   Sau đó sửa `PG_PASSWORD` trong `infra/.env` thành một chuỗi ngẫu nhiên.

2. Trên macOS, trỏ Docker CLI tới Docker Desktop cho phiên shell hiện tại:

   ```bash
   export DOCKER_CONTEXT=desktop-linux
   ```

3. Khởi động PostgreSQL và Qdrant hệ được thử:

   ```bash
   docker compose -f infra/docker-compose.yml --env-file infra/.env up -d --wait pg qdrant
   ```

4. Cài môi trường Python từ lockfile:

   ```bash
   uv sync
   ```

5. Ghi lại môi trường và kiểm tra các phiên bản đã ghim (exit code ≠ 0 nếu sai):

   ```bash
   uv run python tools/capture_environment.py
   ```

6. Chạy các kiểm tra của đặc tả:

   ```bash
   cd specs/executable && uv run python -m unittest test_minimal_histories
   ```

7. Bật bản đối chứng Qdrant 1.20.2 khi chạy S13:

   ```bash
   docker compose -f infra/docker-compose.yml --env-file infra/.env --profile control up -d --wait qdrant-control
   ```

## 2a. Chạy trên Qdrant (adapter, 2026-11-27)

- Một kịch bản, một profile:

  ```bash
  PYTHONPATH=src uv run python -m harness.run --system qdrant --contract QD-1NODE-NOWAIT --scenario S2 --seed 402
  ```

- S11 phần Qdrant (S2/S4/S6 × WAIT/NOWAIT):

  ```bash
  PYTHONPATH=src uv run python -m harness.run --system qdrant --scenario S11 --seed 402 --out results/raw/scenarios/S11
  ```

- S11-LOAD (`specs/04` S11-LOAD; cần `--load-b` và `--load-m`). Một điểm lưới pilot (S2, NOWAIT):

  ```bash
  PYTHONPATH=src uv run python -m harness.run --system qdrant --contract QD-1NODE-NOWAIT --scenario S11L-S2 --load-b 500 --load-m 1 --seed SEED
  ```

  Toàn bộ ô mô tả (S2/S4/S6 × hai profile) với (B, M) đã đóng băng:

  ```bash
  PYTHONPATH=src uv run python -m harness.run --system qdrant --scenario S11-LOAD --load-b B --load-m M --seed SEED
  ```

  Pilot (D-017, kết quả D-018): `PYTHONPATH=src uv run python tools/s11load_pilot.py`. Lệnh này chỉ đọc manifest, không chạy checker.

  Mỗi run có thêm `load.jsonl` và khối `load` trong `manifest.json`. Checker ghi `permitted_by_property` và `drain` vào `summary.json`.
- Kiểm một run: `PYTHONPATH=src uv run python -m harness.checker.run RUN_DIR`.
- Bản đối chứng 1.20.2: thêm `--qdrant-url http://127.0.0.1:56433`.
- Cấu hình collection, index và tham số search được ghi trong `config.adapter` của `manifest.json` (`reports/P2-14` §1).

## 2b. Checker P8 (Porcupine, Task 2.9)

- **Toolchain:** `golang@sha256:3b4a11519ad929d1e1d261a12cff056f0c85b735253d7d861346b9c6f8b36437` (go 1.25.14, linux/arm64).
- **Module:** `github.com/anishathalye/porcupine` v1.3.1, ghim trong `tools/p8/porcupine_check/go.sum`.
- **Build** (bản build nằm ở `tools/p8/bin/`, đã có trong `.gitignore`):

  ```bash
  docker run --rm -v "$PWD/tools/p8:/src" -v nckh_gomod:/go/pkg/mod -w /src/porcupine_check golang@sha256:3b4a11519ad929d1e1d261a12cff056f0c85b735253d7d861346b9c6f8b36437 go build -o /src/bin/p8check .
  ```

- **Chạy** (checker chạy trong container với `--network none`):
  - xuất lịch sử: `PYTHONPATH=src uv run python tools/p8/export_history.py RUN_DIR OUT.jsonl`
  - kiểm: `uv run python tools/p8/run_porcupine.py OUT.jsonl`

## 2c. Checker, bộ mô phỏng v2, conformance (Phase 2 hoàn tất)

- **Toàn bộ test** (cần PG và Qdrant đang chạy cho phần `integration`):

  ```bash
  DOCKER_CONTEXT=desktop-linux docker compose -f infra/docker-compose.yml up -d
  uv run pytest -q
  ```

  Kết quả ngày 2026-11-26: 94 passed, 0 skipped.
- **Test đặc tả:** `cd specs/executable && uv run python test_minimal_histories.py` (29 OK); `cd specs && uv run python executable/consistency_check.py`.
- **Conformance của một backend theo `specs/09`:** `uv run python tests/conformance/run_conformance.py harness.checker.prototype_cli`. Model A/B, khi có, sẽ dùng `refmodel_a` / `refmodel_b`.
- **Checker trên một run:** `PYTHONPATH=src uv run python -m harness.checker.run RUN_DIR [--out OUT_DIR] [--no-porcupine] [--time-budget 900]` (mặc định 900 s; phần chưa kiểm → UNKNOWN). Kết quả gồm `verdicts.jsonl`, `history_verdicts.jsonl`, `summary.json`.
  - Giá trị vector được tái sinh từ `schedule_sha256`, nên chỉ cần `history.jsonl` và manifest của run.
- **Bộ mô phỏng v2:** `tools/sim/simulate_v2.py` sinh bundle; `tools/check_sim_v2.py` → `results/raw/sim_v2_check.csv`.
- **Kế toán 600 lịch sử:** `uv run python tools/p8/account_simulation.py` (tái sinh khớp từng byte, ghi `reports/P2-06_Simulation_Accounting.csv`).
- **Manifest:** `tools/raw_manifest.py` (hash mọi tệp thô, kể cả tệp bị `.gitignore`), `tools/seed_manifest.py`, `tools/scenario_manifest.py`.
- **Kiểm tra trước khi tin một số liệu:** đối chiếu sha256 trong `results/RAW_DATA_MANIFEST.csv`; đối chiếu `checker_version` trong `summary.json`.

## 3. Lưu ý về tính hợp lệ

- Mọi số đo hiệu năng chỉ có giá trị trên phần cứng đã ghi trong ảnh chụp môi trường: Apple M1 Max, VM Docker có 10 vCPU và 7,66 GiB.
  - Docker Desktop trên macOS thêm một lớp ảo hoá, nên chỉ báo cáo chi phí **tương đối** (`reports/06` R8).
- Volume dữ liệu được giữ giữa các lần chạy. Mỗi run thực nghiệm phải tạo bảng/collection mới với tên chứa `run_id`. Việc dọn dẹp do harness đảm nhiệm (Phase 2).
- Image arm64 khác image amd64. Nếu chạy trên máy x86, phải ghi digest amd64 tương ứng; không dùng lại digest ở trên.
