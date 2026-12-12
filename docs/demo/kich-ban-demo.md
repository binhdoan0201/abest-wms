# Kịch bản demo ABEST WMS

> Kịch bản này dùng **bản web** (Swagger, trình duyệt), chỉ để phát triển. Buổi trình bày dùng client desktop qua TCP socket: xem [huong-dan-demo-hai-may.md](huong-dan-demo-hai-may.md).

Kịch bản này trùng với test e2e `server/tests/e2e/test_demo_flow.py`: test xanh thì kịch bản chạy được.

## Chuẩn bị (khoảng 2 phút)

```bash
docker compose up -d
bash scripts/reset_db.sh
python -m scripts.load_demo
uvicorn server.app.main:app --port 8000      # cửa sổ 1
uvicorn client.app.main:app --port 3000      # cửa sổ 2
```

- Mật khẩu mọi tài khoản: `Demo@123456`.
- «ERP đẩy chứng từ» làm trên Swagger `http://localhost:8000/docs` bằng tài khoản `admin`
  (nút *Authorize*, dán token từ `POST /api/v1/auth/login`).
- Mở sẵn các tab trình duyệt `http://localhost:3000` cho từng vai trò (cửa sổ ẩn danh riêng).

### JSON dán sẵn cho Swagger

Dán nguyên khối, **không gõ tay mã**: gõ nhầm mã NCC (ví dụ `NCC-001` thay vì `SUPP-001`) sinh nhật ký
`FAILED_BUSINESS`, Tổng quan của BGĐ hiện đỏ «chứng từ đồng bộ ERP/TMS bị lỗi» suốt buổi. Nếu lỡ gửi sai,
chạy lại `reset_db.sh` + `load_demo` trước khi quay. Mỗi số chứng từ chỉ gửi được một lần; muốn chạy lại
cùng ngày thì đổi số cuối (`-001` → `-002`).

Phần 2 bước 1, `POST /api/v1/integrations/erp/purchase-orders`:

```json
{
  "erp_po_number": "PO-DEMO-001",
  "warehouse_code": "WH01",
  "supplier_code": "SUPP-001",
  "lines": [{"line_number": 1, "sku_code": "SKU-GEN-008", "uom_code": "SET", "qty_ordered": 10}]
}
```

Phần 3 bước 1, `POST /api/v1/integrations/erp/outbound-orders` (`cutoff_time` phải ở tương lai).
Khối này chỉ dùng cho `SKU-GEN-008` (không quản lý hạn dùng). Với hàng có hạn dùng, cấp phát **chỉ lấy
lô còn hạn sau giờ cắt xe**, nên năm 2099 sẽ loại hết lô; biến thể FEFO dùng JSON riêng ở cuối Phần 3:

```json
{
  "erp_order_number": "SO-DEMO-001",
  "order_type": "SO",
  "warehouse_code": "WH01",
  "customer_code": "CUST-001",
  "cutoff_time": "2099-12-31T17:00:00+07:00",
  "lines": [{"line_number": 1, "sku_code": "SKU-GEN-008", "qty_ordered": 10}]
}
```

Dữ liệu demo đã nạp: tồn trên kệ dãy A02 gồm sữa `SKU-FOOD-001` (lô hết hạn sau 6 ngày và lô sau
90 ngày), bánh mì `SKU-FOOD-002` (lô đã hết hạn), bàn ủi `SKU-ELEC-003`, hộp thủy tinh `SKU-GEN-006`.

## Phần 1 – BGĐ mở đầu (1 phút)

| Ai | Làm gì | Thấy gì |
|---|---|---|
| `bgd` | Đăng nhập | Vào thẳng **Tổng quan**: cảnh báo 1 lô đã hết hạn còn trong kho, 1 lô cận date, SKU dưới mức tối thiểu |

## Phần 2 – Nhập kho có lệch (5 phút)

| # | Ai | Làm gì | Thấy gì |
|---|---|---|---|
| 1 | ERP (`admin`, Swagger) | `POST /api/v1/integrations/erp/purchase-orders`: PO 10 `SKU-GEN-008` đơn vị `SET` | 201, nhật ký đồng bộ `SUCCESS` |
| 2 | `nv_nhan` | **Nhập kho** → mở phiếu nhận từ PO → đếm 8, hư 1 (chọn mã lý do) → nộp | Không thấy số lượng đặt (đếm mù); phiếu chờ duyệt D1, pallet cách ly |
| 3 | `thukho` | **Phê duyệt** → mở hồ sơ → *Yêu cầu đếm lại* | Hồ sơ chuyển `NEED_INFO` |
| 4 | `nv_nhan` | Thử đếm lại | Bị chặn: đếm lại phải người khác |
| 5 | `nv_nhan2` | Đếm lại đủ 10, không hư → nộp | Hồ sơ cũ `SUPERSEDED`; khớp đủ thì phiếu tự duyệt, còn lệch thì thukho duyệt lại |
| 6 | `nv_nhan` | Hoàn tất phiếu | Nhập tồn tại cửa nhận, pallet `STAGED`, sinh task cất hàng, GRN vào hàng đợi gửi ERP |
| 7 | `nv_cat` | **Nhiệm vụ** → task cất hàng đã được giao sẵn → **Mở** → gợi ý vị trí → quét mã vị trí → cất | Pallet `STORED`, task cất hàng hoàn tất |

## Phần 3 – Xuất kho (5 phút)

| # | Ai | Làm gì | Thấy gì |
|---|---|---|---|
| 1 | ERP (`admin`, Swagger) | `POST /api/v1/integrations/erp/outbound-orders`: SO 10 `SKU-GEN-008`, khách hàng mẫu | 201, đơn `NEW` |
| 2 | `thukho` | **Xuất kho** → cấp phát → tạo phiên soạn giao `nv_soan` | Hàng chuyển sang «đã giữ»; task soạn hàng giao cho nv_soan |
| 3 | `nv_soan` | **Soạn hàng** → xác nhận từng dòng | Đơn `PICKED`, task soạn hoàn tất |
| 4 | `nv_dongoi` | **Đóng gói** → tạo kiện → lập GI | Tạo kiện xong đơn «Sẵn sàng giao»; lập GI thì TMS cấp vận đơn |
| 5 | `nv_dongoi` | Xác nhận xuất (có chữ ký tài xế) | Đơn `SHIPPED`, trừ tồn, GI vào hàng đợi gửi ERP |
| 6 | `quanly` | Swagger `POST /api/v1/integrations/sync-logs/process` | GRN, GI gửi ERP `SUCCESS` |
| 7 | `bgd` | Tải lại **Tổng quan** | Task xong hôm nay tăng; có 1 GI đã xuất, 1 phiếu nhận đã hoàn tất |

**Biến thể nếu còn thời gian**

*FEFO* — cuối lệnh `python -m scripts.load_demo` có in sẵn 2 khối JSON với `cutoff_time` là 17:00 **ngày mai**
(tính theo ngày nạp dữ liệu). Dán từng khối vào `POST /api/v1/integrations/erp/outbound-orders`, rồi `thukho`
bấm **Cấp phát FEFO** cho từng đơn:

| Đơn | Thấy gì |
|---|---|
| `SO-FEFO-SUA` (10 `SKU-FOOD-001`) | «Giữ 10 tại LOC-A02-01, lô DEMO-SUA-A»: lô hết hạn sớm nhất được lấy trước, lô DEMO-SUA-B (90 ngày) để lại |
| `SO-FEFO-BANH` (10 `SKU-FOOD-002`) | Lỗi «Không đủ tồn kho khả dụng…», đơn giữ «Mới tạo»: lô bánh mì duy nhất đã hết hạn nên không được cấp phát |

Nếu không có bản in của `load_demo`, lấy khối JSON của Phần 3 bước 1, đổi `sku_code`, `erp_order_number` và đặt
`cutoff_time` là ngày mai, ví dụ `"2026-12-08T17:00:00+07:00"`. Không dùng ngày sau hạn lô DEMO-SUA-A
(ngày nạp + 6 ngày), nếu không sữa sẽ lấy lô B hoặc báo thiếu.

*TMS lỗi* — làm trên một đơn đã soạn xong (ví dụ `SO-FEFO-SUA` sau khi soạn):

1. `admin`: `POST /api/v1/integrations/mock/failures` với `{"system": "TMS", "error_category": "TECHNICAL_ERROR", "times": 1}`.
2. `nv_dongoi`: tạo kiện → **Lập phiếu GI**. Thẻ hiện «Trạng thái đơn: Chờ vận đơn», «Mã vận đơn TMS: chờ vận đơn».
3. `nv_dongoi`: **Xác nhận xuất kho** → bị chặn `OUTBOUND_WAYBILL_REQUIRED`, thẻ vẫn giữ số GI.
4. `quanly`: `POST /api/v1/integrations/sync-logs/process` **một lần** → TMS cấp vận đơn (`SUCCESS`).
5. `nv_dongoi`: chọn lại phiếu GI (đơn hiện «Chờ vận đơn» trong danh sách) → **Xác nhận xuất kho** → đơn «Đã xuất kho»
   với mã vận đơn TMS.

`times` là số lần TMS trả lỗi, tính cả lần lập GI. Để `times: 3` thì phải chạy hàng đợi 3 lần mới có vận đơn.

## Phần 4 – Kiểm kê (3 phút)

| # | Ai | Làm gì | Thấy gì |
|---|---|---|---|
| 1 | `thukho` | **Kiểm kê** → tạo phiếu cho `LOC-A02-04` | Vị trí khóa `COUNTING_LOCKED`, sinh task kiểm kê |
| 2 | `nv_kiemke` | Đếm mù 37 (hệ thống 40) | Không thấy số hệ thống; lệch tạo hồ sơ duyệt |
| 3 | `thukho` | Duyệt hồ sơ → đóng phiếu | Tồn điều chỉnh 40 → 37, vị trí mở khóa |
