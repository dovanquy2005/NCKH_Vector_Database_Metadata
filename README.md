<div align="center">

# VDB Verifier

**Khung Kiểm thử Tính Nhất quán và Nguyên tử theo Hợp đồng cho Hệ Quản trị CSDL Vector**

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL_18.7-pgvector_0.8.7-336791?style=flat-square&logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Qdrant](https://img.shields.io/badge/Qdrant-1.19.2_%2F_1.20.2-DC244C?style=flat-square)](https://qdrant.tech/)
[![Gate G2](https://img.shields.io/badge/Gate_G2-100%25_Match_(10%2C618_reads)-16A34A?style=flat-square)](#thẩm-định-oracle-gate-g2)
[![F1 Score](https://img.shields.io/badge/7--Gate_Checker-F1_%3D_1.000-0F2544?style=flat-square)](#kết-quả-thực-nghiệm-10-seeds)
[![Spec](https://img.shields.io/badge/Spec-v1.1_(Scope_B)-475569?style=flat-square)](docs/Bao_Cao_NCKH.pdf)

<p>
  <a href="#kiến-trúc-hai-pha">Kiến trúc</a> •
  <a href="#kết-quả-thực-nghiệm-10-seeds">Kết quả thực nghiệm</a> •
  <a href="#cấu-trúc-mã-nguồn">Cấu trúc mã nguồn</a> •
  <a href="#hướng-dẫn-chạy-nhanh">Chạy nhanh</a> •
  <a href="#tài-liệu--báo-cáo">Tài liệu &amp; Báo cáo</a>
</p>

</div>

---

## Tổng quan

**VDB Verifier** là khung kiểm chứng thực nghiệm hai pha **có xét hợp đồng (contract-aware)** cho các hệ quản trị cơ sở dữ liệu vector (VDBMS). Thay vì đánh đồng mọi sai lệch thành lỗi hệ thống, khung kiểm thử phân định rạch ròi giữa:

- **Vi phạm thật của DBMS (`VIOLATION-V` / `VIOLATION-R`):** sai lệch nguyên tử vector–metadata hoặc trả về bản ghi vi phạm điều kiện lọc.
- **Đọc trễ hợp lệ theo hợp đồng (`permitted_anomaly`):** trạng thái chưa khả kiến ngay sau `ACK` ở chế độ bất đồng bộ (`QD-1NODE-NOWAIT`).
- **Sai số xấp xỉ chỉ mục ANN (`P4:ANN-MISS`):** độ hụt Top-K tự nhiên của HNSW kèm chỉ số `Recall@K` có xét hòa số học ($\tau = 2\times 10^{-4}$).
- **Lỗi tách lệnh tầng ứng dụng (`P2-APP:APP-INVARIANT`):** trạng thái xé đôi do ứng dụng gửi rời `UPDATE_VECTOR` và `UPDATE_META` ngoài giao dịch.

### Phạm vi Hệ thống khóa cứng (Scope B)

| Container | Phiên bản | Cổng cục bộ | Hợp đồng kiểm thử | Vai trò |
|---|---|---:|---|---|
| `vdb_pgvector_18_7` | PostgreSQL 18.7 + pgvector 0.8.7 | `127.0.0.1:55432` | `PG-AUTOCOMMIT` (`RC`, `RR`, `SER`) | SUT (ACID / MVCC đồng bộ) |
| `vdb_qdrant_1_19_2` | Qdrant v1.19.2 (đơn nút) | `127.0.0.1:56333` | `QD-1NODE-WAIT` & `QD-1NODE-NOWAIT` | SUT (WAL bất đồng bộ + lỗi `#11075`) |
| `vdb_qdrant_1_20_2` | Qdrant v1.20.2 (đơn nút) | `127.0.0.1:56433` | `QD-1NODE-WAIT` | Control (đối chứng bản vá `#11075`) |

---

## Kiến trúc Hai Pha

<div align="center">
  <img src="docs/tong_the_quy_trinh_v2.png?v=2" alt="Kiến trúc kiểm chứng Hai Pha và Bộ Kiểm tra 7 Cổng" width="96%">
  <p><em>Pha 1 (Online) ghi vết hộp đen trên Docker thành bundle bất biến <code>specs/09</code> → Pha 2 (Offline) chấm bằng <code>refmodel_a</code> + Bộ Kiểm tra 7 Cổng &amp; <code>P8</code>.</em></p>
</div>

---

## Kết quả Thực nghiệm (10 Seeds: `401–410`)

Chiến dịch chính thức thực thi **19 cấu hình × 10 seeds = 190 lượt chạy độc lập (21.700 thao tác thực tế)**, niêm phong toàn vẹn bằng `SHA256SUMS.txt` và lưu trữ trọn gói tại [**GitHub Release `v1.1-results`**](https://github.com/dovanquy2005/NCKH_Vector_Database_Metadata/releases/tag/v1.1-results) (`campaign_10seeds_v1.1.zip`, 8,87 MB).

### Thẩm định Oracle (Gate G2)

Đối chiếu chéo độc lập giữa **`refmodel_a`** (tối ưu DFS nhớ đệm + `bisect_right`) và **`refmodel_b`** (vét cạn trực tiếp theo định nghĩa toán học $\mathcal{S}_{\text{adm}}$):

| Tầng kiểm định | Tập dữ liệu | Số bundle | Tổng lệnh đọc | `UNKNOWN` | Lệch (`Mismatches`) | Kết quả |
|---|---|---:|---:|---:|---:|:---:|
| **Tầng 1 — Conformance** | 18 test mẫu (`F01–F18` + `expected.jsonl`) | 18 | 21 | 0 | **0** | PASS |
| **Tầng 2 — Differential** | 800 test vi sai ngẫu nhiên (`D001–D800`) | 800 | 5.947 | 0 | **0** | PASS |
| **Tầng 3 — Log thực tế** | 190 lượt chạy Docker (`runs/campaign_10seeds`) | 190 | 4.650 | 0 | **0** | PASS |
| **Tổng cộng** | **Toàn bộ 3 tầng** | **1.008** | **10.618** | **0** | **0** | **100% MATCH** |

### Đối sánh Bộ Kiểm tra 7 Cổng vs 4 Baseline (`RQ2`)

| Phương pháp | Lỗi thật (`TP`) | Báo giả (`FP`) | Bỏ lọt (`FN`) | Precision | Recall | F1-score |
|---|---:|---:|---:|---:|---:|---:|
| **Checker 7 Cổng (Đề xuất)** | **100** | **0** | **0** | **1,000** | **1,000** | **1,000** |
| `B1` — So ANN vs Exact ngây thơ | 0 | 185 | 100 | 0,000 | 0,000 | 0,000 |
| `B2` — Chỉ kiểm tra lực lượng `P4` | 0 | 0 | 100 | 0,000 | 0,000 | 0,000 |
| `B3` — Bỏ qua hợp đồng (`ACK = OK`) | 100 | 0* | 0 | 1,000* | 1,000 | 1,000* |
| `B4` — Chấm tuần tự theo `resp_ns` | 100 | 8 | 0 | 0,926 | 1,000 | 0,962 |

> **Điểm nổi bật:**
> - **RQ1:** Bắt **100/100** lỗi lọc thực tế `#11075` (`P3:VIOLATION-R`) trên Qdrant `1.19.2` và **`0/100`** trên bản vá `1.20.2`; `0` vi phạm nguyên tử lệnh đơn (`P8 = PASS`); tách chuẩn `300 P2-APP:APP-INVARIANT` và `185 P4:ANN-MISS` (`Recall@10 = 0,759 ± 0,040`).
> - **RQ3:** Chấm Offline toàn bộ 190 lượt (4.650 phép đọc) chỉ trong **`6,66 giây`** (trung bình `35 ms/lượt`, trung vị `7,4 ms/lượt`, `0% UNKNOWN`).

<details>
<summary><strong>Xem biểu đồ thực nghiệm RQ1 và RQ2</strong></summary>
<br>
<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/bieu_do_rq1_ket_qua_thuc_nghiem.png" alt="Biểu đồ RQ1" width="100%"><br>
      <em>Hình 1. Kết quả thực nghiệm RQ1 trên 190 lượt chạy thật.</em>
    </td>
    <td align="center" width="50%">
      <img src="docs/bieu_do_rq2_so_sanh_baseline.png" alt="Biểu đồ RQ2" width="100%"><br>
      <em>Hình 2. Đối sánh 7 Cổng vs B1–B4 và phân phối Recall@10.</em>
    </td>
  </tr>
</table>
</details>

---

## Cấu trúc Mã nguồn

```text
NCKH_Vector_Database_Metadata/
├── infra/
│   └── docker-compose.yml              # 3 container khóa cứng (4 CPU / 2 GiB, 127.0.0.1)
├── profiles/
│   └── contracts.yaml                  # Nguồn chân lý hợp đồng & ma trận 7 nhãn nguồn gốc
├── src/vdb_verifier/
│   ├── core/                           # schema.py, contracts.py, generator.py (δ_min=0.1)
│   ├── adapters/                       # pg.py (psycopg + EXPLAIN), qdrant_rest.py (httpx)
│   ├── oracle/
│   │   ├── checker.py                  # Bộ Kiểm tra 7 Cổng (Cổng 0–6)
│   │   ├── p8_bruteforce.py            # Bộ kiểm tuyến tính hóa toàn lịch sử P8
│   │   └── refmodel_a/                 # Reference Model A tích hợp chính thức
│   ├── scenarios/suite.py              # Bộ kịch bản S1–S6, S8, S11, S12, S13
│   ├── runner/                         # campaign.py (đa seed + SHA256), live_demo.py
│   └── validation/                     # baselines.py (B1–B4), generate_fuzz_800.py
├── handoff_G0-5/TestCase/              # Bộ thẩm định Gate G2 (18 mẫu + 800 vi sai + model A/B)
├── tests/test_verifier.py              # Unit test kiểm định đặc tả v1.1 (7/7 passed)
└── docs/                               # Báo cáo hoàn chỉnh (PDF/HTML/MD) & biểu đồ
```

---

## Hướng dẫn Chạy nhanh

```powershell
# 1. Khởi chạy 3 container Docker (PostgreSQL 18.7, Qdrant 1.19.2, Qdrant 1.20.2)
docker compose -f infra/docker-compose.yml up -d

# 2. Chạy unit test kiểm định khung v1.1
.venv\Scripts\pytest tests/test_verifier.py -v

# 3. Đối chiếu chéo Gate G2 (refmodel_a vs refmodel_b) trên bộ conformance & differential
.venv\Scripts\python handoff_G0-5\TestCase\diff_model_ab.py

# 4. Chạy lại chiến dịch thực nghiệm chính thức 10 seeds (190 lượt chạy)
.venv\Scripts\python -m vdb_verifier.runner.campaign --seeds 401-410 --out-dir runs/campaign_10seeds
```

---

## Tài liệu & Báo cáo

| Tài liệu | Mô tả |
|---|---|
| [Bao_Cao_NCKH.pdf](docs/Bao_Cao_NCKH.pdf) | Báo cáo tổng hợp hoàn chỉnh 5 chương + Phụ lục + 3 biểu đồ (bản PDF in ấn) |
| [Bao_Cao_NCKH_HoanChinh.md](docs/Bao_Cao_NCKH_HoanChinh.md) | Bản toàn văn Markdown đọc trực tiếp trên GitHub |
| [Ket_Qua_Thuc_Nghiem_NCKH.md](docs/Ket_Qua_Thuc_Nghiem_NCKH.md) | Báo cáo chi tiết chương thực nghiệm 10 seeds (`RQ1–RQ3`) |
| [Phuong_phap_luan_VectorDB_v2_HoanChinh.pdf](docs/Phuong_phap_luan_VectorDB_v2_HoanChinh.pdf) | Tài liệu đặc tả hình thức & phương pháp luận chi tiết |
| [Release `v1.1-results` (`campaign_10seeds_v1.1.zip`)](https://github.com/dovanquy2005/NCKH_Vector_Database_Metadata/releases/tag/v1.1-results) | Trọn bộ 190 lượt chạy Docker thật (1.333 file, 8,87 MB) + CSV + `SHA256SUMS.txt` |
