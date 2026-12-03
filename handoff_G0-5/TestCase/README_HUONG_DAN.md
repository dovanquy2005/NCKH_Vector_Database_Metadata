# HƯỚNG DẪN GIAO VIỆC — BẠN 3 (TEST CASE & ĐỐI CHIẾU) + BẠN 5 (KIỂM CHÉO & GVHD)

---

## Đợt 1 — Soạn & kiểm chéo 14 test case mẫu (Bạn 3 + Bạn 5)
1. Mở thư mục mẫu `template_F01_concurrent_get/` để xem cấu trúc 4 file (`contract.json`, `values.json`, `history.jsonl`, `expected.jsonl`).
2. **Bạn 3** copy thư mục mẫu đó ra 14 thư mục (`F01` → `F14`), mỗi thư mục sửa 1–2 chỗ để test đủ các luật trong `specs/01_System_Model.md`:
   - `F01–F02`: `GET` tuần tự & `GET` song song (`sync_linearizable`)
   - `F03–F04`: Lệnh ghi `FAIL` & lệnh ghi `INDET` có `settle_ns` (`strict_admissible`)
   - `F05–F06`: `UPDATE_VEC` / `UPDATE_META` tách lẻ & `DELETE`
   - `F07–F08`: Bằng chứng `rowcount = 0/1` & ca mâu thuẫn (`HISTORY_INCONSISTENT`)
   - `F09–F10`: Hợp đồng `async_ordered` (Qdrant `ACK` + `opid` + `reference_admissible`)
   - `F11–F14`: `SEARCH` kiểm `poss_elig`, `def_elig`, `must_in`, `n_min` và hòa khoảng cách trong `τ = 2e-4`.
3. **Bạn 5** nhận 3 file đề bài (chưa xem `expected.jsonl` của Bạn 3), tự tính tay lại rồi so với Bạn 3. Khớp 100% thì chốt gửi trọn bộ 14 thư mục này cho **Bạn 1** và **Bạn 2**.

---

## Đợt 3 — Chạy đối chiếu `Model A ↔ Model B` để mở Gate `G2` (Bạn 3)
Khi Bạn 1 nộp `refmodel_a/` và Bạn 2 nộp `refmodel_b/`, đặt 2 thư mục đó cùng cấp với file `diff_model_ab.py` rồi chạy **1 lệnh duy nhất**:

```bash
# 1) Chấm cả 2 model trên bộ 14 test case mẫu (có so với expected.jsonl):
python diff_model_ab.py --bundles <thu_muc_chua_14_test>

# 2) Chấm đối chiếu A <-> B trên bộ đề kín hoặc 19 thư mục log thật từ Bạn 4:
python diff_model_ab.py --bundles <thu_muc_chua_log_that>
```

- Nếu báo **`0 mismatches`** trên toàn bộ test → ký xác nhận hoàn thành **Task F** → **Gate `G2 = GO`!**
- Nếu có dòng lệch → gửi đúng tên bundle + `op_id` bị lệch về cho Bạn 1 & Bạn 2 kiểm tra *(không gửi code của bên này cho bên kia)*.
