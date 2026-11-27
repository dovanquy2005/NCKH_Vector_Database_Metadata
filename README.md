# VDB Verifier — Bộ Kiểm thử Tính Nhất quán và Nguyên tử cho Vector DBMS

Khung kiểm chứng thực nghiệm cho **PostgreSQL 18 + pgvector 0.8.6**, **Qdrant 1.19.x** và **Milvus 2.6.x**, xây dựng bám sát tài liệu đặc tả [Phuong_phap_luan_VectorDB.pdf](Phuong_phap_luan_VectorDB.pdf).

## Cấu trúc thư mục
- `infra/`: Docker Compose cho 3 hệ quản trị (gồm Qdrant standalone & cluster 3-node) và Toxiproxy tiêm lỗi.
- `profiles/`: Hồ sơ ngữ nghĩa 9 trường (`semantic-profile.json`) và kho bản chụp bằng chứng `E01–E22`.
- `src/vdb_verifier/`: Mã nguồn chính (`core/`, `filters/`, `adapters/`, `scenarios/`, `faults/`, `oracle/`, `validation/`, `runner/`).
- `tests/`: Unit test kiểm định từng Acceptance Gate (`pytest`).
- `task/`: Tài liệu phân rã chi tiết 4 đợt triển khai theo Lộ trình 7 bước.
- `runs/`: Đầu ra 13 Artifacts tái lập cho từng chiến dịch thực nghiệm.

## Lộ trình triển khai chi tiết
Xem tổng quan và danh sách task cụ thể trong thư mục [`task/`](task/README.md):
1. [Đợt 1: Nền tảng (Bước 1, 2, 3)](task/dot_1_nen_tang.md)
2. [Đợt 2: Oracle & Thẩm định Verifier (Bước 4, 5 phần mềm)](task/dot_2_oracle_tham_dinh.md)
3. [Đợt 3: Hạ tầng, Adapters & Pilot (Bước 4 hạ tầng & Pilot)](task/dot_3_ha_tang_adapters_pilot.md)
4. [Đợt 4: Thực nghiệm chính thức & 13 Artifacts (Bước 6, 7)](task/dot_4_thuc_nghiem_chinh_thuc.md)

## Cài đặt nhanh (Đợt 1–2, chưa cần Docker)
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

# NCKH_Vector_Database_Metadata
