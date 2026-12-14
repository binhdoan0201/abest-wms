# Socket server ABEST WMS: giao thức gói tin TCP

Server và client nói chuyện trực tiếp qua **TCP socket**: server mở một socket lắng nghe trên địa chỉ IP và cổng, nhận kết nối từ client, nhận gói tin (chuỗi hoặc file), xử lý rồi gửi gói kết quả về đúng kết nối đó. Không dùng HTTP, HTTPS hay API web.

## 1. Chạy

```bash
# Máy chủ: CSDL PostgreSQL phải chạy trước (docker compose up -d db)
python -m server.socket_app                 # lắng nghe 0.0.0.0:9000
python -m server.socket_app --port 9100     # đổi cổng (hoặc SOCKET_PORT trong .env)

# Máy client: client desktop (cửa sổ) hoặc client dòng lệnh để thử
python -m desktop --host 192.168.1.15 --port 9000
python -m scripts.socket_client --host 192.168.1.15 --port 9000
```

Client desktop (màn hình theo vai trò, nhật ký gói tin) được mô tả ở [client-desktop.md](client-desktop.md).

Khi khởi động, server in địa chỉ lắng nghe, mọi địa chỉ IPv4 của máy (client trong mạng LAN dùng một trong các địa chỉ này) và CSDL đang dùng. Sau đó, mỗi kết nối và mỗi gói tin được ghi một dòng:

```
18:20:36 [+] Kết nối #1 từ 10.101.26.197:63839 (đang mở: 1)
18:20:36     #1 ← LOGIN                     94 B [admin] → 200 OK, 762 B, 262 ms
18:20:36     #1 ← ERP_PUSH_PO              288 B + file po-demo-001.json (194 B) [admin] → 201 OK, 1.0 KB, 33 ms
18:20:36 [-] Đóng kết nối #1 10.101.26.197:63839 sau 2 gói tin, client đóng kết nối (đang mở: 0)
```

Server không ghi mật khẩu, token hay nội dung gói tin ra màn hình.

**Hai máy trong mạng LAN:** trên máy chủ, mở cổng 9000 cho Windows Firewall (PowerShell chạy quyền Administrator):

```powershell
New-NetFirewallRule -DisplayName "ABEST WMS socket 9000" -Direction Inbound -Protocol TCP -LocalPort 9000 -Action Allow
```

## 2. Khuôn gói tin

TCP là luồng byte, không giữ ranh giới gói tin. Vì vậy mỗi gói tin tự ghi độ dài của nó:

```
+------------------+--------------------------+-------------------------------+
| 4 byte: độ dài N | N byte: phần đầu (JSON)  | file.size byte: nội dung file |
| (big-endian)     | mã hóa UTF-8             | (chỉ có khi phần đầu có file) |
+------------------+--------------------------+-------------------------------+
```

Bên nhận đọc 4 byte độ dài, đọc cho đủ N byte phần đầu, rồi đọc đủ `file.size` byte nếu có file. Giới hạn: phần đầu 8 MB, file 20 MB. Gói sai khuôn dạng thì server trả `PROTOCOL_ERROR` rồi đóng kết nối đó; các client khác vẫn được phục vụ bình thường.

**Gói chuỗi (client → server):**

```json
{"v": 1, "id": 7, "cmd": "GRN_SUBMIT", "data": {"grn_id": "6f1c…", "body": {"version_no": 3}}}
```

**Gói file:** phần đầu có thêm `"file": {"name": "po.json", "size": 194}`, ngay sau đó là 194 byte nội dung file. Các lệnh `ERP_PUSH_*` đọc file JSON này làm chứng từ ERP gửi sang.

**Gói kết quả (server → client):**

```json
{"v": 1, "id": 7, "cmd": "GRN_SUBMIT", "ok": true,  "status": 200, "data": {…}, "meta": {"request_id": "…"}}
{"v": 1, "id": 7, "cmd": "GRN_SUBMIT", "ok": false, "status": 409, "error": {"code": "…", "message": "…", "details": {}}}
```

- `id` do client đặt, server trả lại nguyên giá trị để client ghép đúng câu trả lời.
- `status` theo cùng quy ước mã như tài liệu `docs/api` (200, 201, 401, 403, 404, 409, 422, 500).
- Danh sách có phân trang trả thêm `meta.page`, `meta.page_size`, `meta.total`.

**Dữ liệu của lệnh (`data`):** mã đối tượng (`grn_id`, `order_id`…) và tham số lọc (`status`, `page`…) nằm thẳng trong `data`. Tham số lọc đều tùy chọn. Thân yêu cầu nằm ở `data.body`, có các trường giống phần "Request" trong `docs/api/<phân hệ>.md`.

**Phiên đăng nhập gắn với kết nối:** sau `LOGIN` thành công, các gói sau trên cùng kết nối không cần gửi token. Mỗi kết nối một phiên, nên hai máy đăng nhập hai tài khoản khác nhau không lẫn nhau. `LOGOUT` xóa phiên của kết nối. Muốn gửi token tường minh thì đặt `"token"` ở phần đầu gói.

## 3. Mã lỗi của tầng socket

| Mã | status | Khi nào |
|---|---|---|
| `PROTOCOL_ERROR` | 400 | Gói sai khuôn dạng; server đóng kết nối |
| `PROTOCOL_VERSION` | 400 | `v` khác phiên bản server |
| `UNKNOWN_COMMAND` | 404 | Không có lệnh này (gửi `HELP` để xem) |
| `AUTH_REQUIRED` | 401 | Chưa đăng nhập trên kết nối này |
| `FORBIDDEN` | 403 | Vai trò không có quyền của lệnh; admin bị chặn khỏi nghiệp vụ kho |
| `VALIDATION_ERROR` | 422 | Thiếu tham số, sai kiểu (UUID, số, ngày), `body` sai schema |
| `INTERNAL_SERVER_ERROR` | 500 | Lỗi ngoài dự kiến; server ghi chi tiết, luồng phục vụ không sập |

Các mã nghiệp vụ (`SOD_VIOLATION`, `VERSION_CONFLICT`, `INVENTORY_INSUFFICIENT_QTY`…) giữ nguyên như đặc tả.

## 4. Mô đun

| Mô đun | Vai trò |
|---|---|
| `netproto/protocol.py` | Đóng gói, mở gói tin trên socket (độ dài, JSON, file) |
| `netproto/client.py` | `SocketClient`: kết nối, gửi lệnh, nhận kết quả, nhật ký gói tin; dùng chung cho mọi client |
| `server/socket_app/server.py` | `ThreadingTCPServer`: mỗi client một luồng, ghi nhật ký kết nối và gói tin |
| `server/socket_app/dispatcher.py` | Bộ phân loại lệnh: tra bảng lệnh, mở phiên CSDL, xác thực, kiểm quyền, gọi hàm xử lý, đổi kết quả sang JSON, commit hoặc rollback |
| `server/socket_app/registry.py` | Khai báo lệnh: tên, nhóm, mô tả, mã quyền cần có, mã trạng thái khi thành công, có nhận file không |
| `server/socket_app/context.py` | Ngữ cảnh một gói tin: người dùng đăng nhập, đọc tham số (UUID, số, giới hạn), thân lệnh kiểm theo schema |
| `server/socket_app/handlers/*.py` | Hàm xử lý lệnh, mỗi phân hệ một file; gọi thẳng service hoặc `usecases` của phân hệ |
| `server/socket_app/commands.py` | Bảng lệnh đầy đủ (gom từ `handlers/`) |
| `server/socket_app/__main__.py` | Điểm chạy: kiểm CSDL, in IP và cổng, phục vụ tới khi Ctrl+C |
| `scripts/socket_client.py` | Client dòng lệnh để thử và demo |
| `desktop/` | Client desktop Tkinter (xem `client-desktop.md`) |
| `server/app/modules/*` | Nghiệp vụ của các phân hệ (service, repository, schema); dùng chung với bản web |

Socket server **không dùng FastAPI, Starlette hay bất kỳ thành phần web nào**: chỉ có thư viện chuẩn `socketserver`, Pydantic (kiểm dữ liệu), SQLAlchemy (CSDL) và tầng nghiệp vụ của các phân hệ. Luồng một lệnh:

```
gói tin → dispatcher (tra lệnh, xác thực, kiểm quyền) → handlers/<phân hệ>.py → service / usecases → CSDL
```

Bản web và socket server là hai lối vào của cùng một tầng nghiệp vụ. Phần luật nằm ở router web trước đây (kiểm vai trò, kho, ghép kết quả) đã chuyển xuống `usecases.py` của phân hệ (Nhiệm vụ, Tồn kho, Phê duyệt) để hai bên gọi chung. Các test giữ điều đó:

- `test_socket_server_does_not_load_fastapi`: nạp socket server trong một tiến trình riêng, không được có `fastapi`, `starlette`, `uvicorn` trong bộ nhớ.
- `test_every_business_function_has_a_socket_command`: mọi chức năng của bản web đều có lệnh socket.
- `test_socket_matches_web_for_every_read`: với 9 vai trò, mọi lệnh đọc trả cùng mã trạng thái, mã lỗi, dữ liệu, phân trang như bản web.

Dữ liệu trả về đổi sang JSON như bản web: UUID và ngày giờ thành chuỗi ISO 8601 (giờ UTC kết thúc bằng `Z`), số thập phân (Decimal) thành chuỗi số để không mất độ chính xác.

## 5. Ví dụ với client dòng lệnh

```
wms[chưa đăng nhập]> LOGIN admin
Mật khẩu:
wms[admin]> ERP_PUSH_PO @docs/demo/socket/po-demo-001.json
  → gửi ERP_PUSH_PO + file po-demo-001.json (288 B)
  ← nhận 201 OK (1.0 KB, 33 ms)
wms[admin]> LOGOUT
wms[chưa đăng nhập]> LOGIN nv_nhan
wms[nv_nhan]> PO_LIST {"status": "PENDING"}
wms[nv_nhan]> GRN_CREATE {"body": {"po_id": "…"}}
```

File mẫu của kịch bản demo nằm ở `docs/demo/socket/` (`po-demo-001.json`, `so-demo-001.json`).

## 6. Bảng lệnh

Lệnh của tầng socket: `PING` (kiểm tra kết nối), `HELP` (danh sách lệnh), `LOGOUT`. Dưới đây là 90 lệnh nghiệp vụ; cột "Quyền" là mã quyền mà lệnh yêu cầu, "kiểm trong nghiệp vụ" nghĩa là quyền được kiểm bên trong hàm nghiệp vụ (theo vai trò, tầng duyệt, người được giao). Dữ liệu nguồn dùng chung 5 lệnh `MD_*` cho 11 danh mục, chọn danh mục bằng `data.resource`: `warehouses`, `zones`, `locations`, `item-categories`, `skus`, `sku-barcodes`, `suppliers`, `customers`, `reason-codes`, `box-types`, `vehicles`.

### Xác thực

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `LOGIN` | Đăng nhập; phiên gắn với kết nối | `body` | – |
| `ME` | Thông tin người dùng và quyền | – | kiểm trong nghiệp vụ |
| `REFRESH_TOKEN` | Gia hạn phiên đăng nhập | – | kiểm trong nghiệp vụ |
| `CHANGE_PASSWORD` | Đổi mật khẩu | `body` | kiểm trong nghiệp vụ |
| `AUDIT_LIST` | Nhật ký kiểm toán: đăng nhập sai, khóa tài khoản, thao tác nghiệp vụ | `action_code` (một hoặc nhiều mã cách nhau dấu phẩy), `username`, `page`, `page_size` | `AD-1` |

### Nhập kho

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `PO_LIST` | Danh sách đơn mua (PO) | `status`, `supplier_id`, `sort`, `page`, `page_size` | NH-1 |
| `PO_GET` | Chi tiết PO | `po_id` | NH-1 |
| `ASN_LIST` | Danh sách thông báo giao hàng (ASN) | `status`, `po_id`, `sort`, `page`, `page_size` | NH-1 |
| `GRN_CREATE` | Mở phiếu nhận hàng (GRN) từ PO | `body` | NH-1 |
| `GRN_LIST` | Danh sách phiếu nhận hàng | `status`, `po_id`, `page`, `page_size` | NH-1 |
| `GRN_GET` | Chi tiết GRN (đếm mù ẩn số chứng từ) | `grn_id` | NH-1 |
| `GRN_ADD_LINE` | Ghi số đếm một dòng hàng | `grn_id`, `body` | NH-2 |
| `GRN_SUBMIT` | Chốt đếm, xác định tầng phê duyệt | `grn_id`, `body` | NH-1 |
| `GRN_RECOUNT` | Đếm lại (người khác người đếm trước) | `grn_id`, `body` | NH-5 |
| `GRN_COMPLETE` | Hoàn tất nhập tồn, tạo pallet | `grn_id`, `body` | NH-1 |
| `PUTAWAY_SUGGEST` | Gợi ý vị trí cất pallet | `body` | CAT-1 |
| `PUTAWAY_CONFIRM` | Xác nhận cất pallet | `pallet_id`, `body` | CAT-1 |

### Xuất kho

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `SO_LIST` | Danh sách đơn xuất | `status`?, `page`?, `page_size`? | QL-2.1, DG-1 |
| `SO_GET` | Chi tiết đơn xuất | `order_id` | QL-2.1, DG-1 |
| `SO_ALLOCATE` | Cấp phát tồn (FEFO/FIFO) | `order_id`, `body` | SO-1 |
| `PICK_CREATE` | Tạo phiên soạn hàng, giao người soạn | `body` | SO-1 |
| `PICK_GET` | Chi tiết phiên soạn | `pick_session_id` | SO-1 |
| `PICK_CONFIRM_LINE` | Xác nhận soạn một dòng | `pick_session_id`, `pick_line_id`, `body` | SO-1 |
| `PICK_EXCEPTION` | Báo ngoại lệ khi soạn | `pick_session_id`, `pick_line_id`, `body` | SO-1 |
| `PACKAGE_CREATE` | Tạo kiện đóng gói | `order_id`, `body` | DG-1 |
| `GI_CREATE` | Lập phiếu xuất (GI), xin vận đơn TMS | `body` | DG-1 |
| `GI_CONFIRM` | Xác nhận xuất kho có chữ ký tài xế | `gi_id`, `body` | DG-1 |
| `ORDER_CHANGE_DECIDE` | Chốt yêu cầu đổi/hủy đơn | `request_id`, `body` | QL-5.3 |

### Kiểm kê

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `CC_CREATE` | Tạo phiếu kiểm kê, khóa vị trí | `body` | TK-1.1 |
| `CC_LIST` | Danh sách phiếu kiểm kê | `status`, `page`, `page_size` | KK-1 |
| `CC_GET` | Chi tiết phiếu (đếm mù) | `count_sheet_id` | KK-1 |
| `CC_COUNT_LINE` | Ghi số đếm một dòng | `count_sheet_id`, `line_id`, `body` | KK-1 |
| `CC_RECOUNT_LINE` | Đếm lại một dòng | `count_sheet_id`, `line_id`, `body` | KK-1 |
| `CC_CLOSE` | Đóng phiếu, ghi điều chỉnh tồn | `count_sheet_id` | TK-1.1 |

### Phê duyệt

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `APPROVAL_LIST` | Hàng chờ phê duyệt | `status`?, `tier`?, `object_type`?, `expired`?, `page`?, `page_size`? | kiểm trong nghiệp vụ |
| `APPROVAL_GET` | Hồ sơ phê duyệt, bảng đối chiếu | `approval_id`, `lock`? | kiểm trong nghiệp vụ |
| `APPROVAL_UNLOCK` | Nhả khóa xem hồ sơ | `approval_id` | kiểm trong nghiệp vụ |
| `APPROVAL_APPROVE` | Duyệt | `approval_id`, `body` | kiểm trong nghiệp vụ |
| `APPROVAL_REJECT` | Từ chối | `approval_id`, `body` | kiểm trong nghiệp vụ |
| `APPROVAL_REQUEST_INFO` | Yêu cầu bổ sung, đếm lại | `approval_id`, `body` | kiểm trong nghiệp vụ |
| `APPROVAL_ESCALATE` | Chuyển lên tầng trên | `approval_id`, `body` | kiểm trong nghiệp vụ |
| `APPROVAL_ESCALATE_EXPIRED` | Chuyển tầng hồ sơ quá hạn | – | kiểm trong nghiệp vụ |
| `STOCK_ADJ_PROPOSE` | Đề xuất điều chỉnh tồn | `body` | kiểm trong nghiệp vụ |

### Nhiệm vụ

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `TASK_LIST` | Danh sách nhiệm vụ (của tôi hoặc toàn kho) | `scope`?, `status`? | kiểm trong nghiệp vụ |
| `TASK_GET` | Chi tiết nhiệm vụ | `task_id` | kiểm trong nghiệp vụ |
| `TASK_CREATE` | Tạo nhiệm vụ | `body` | kiểm trong nghiệp vụ |
| `TASK_AUTO_ASSIGN` | Tự động giao hàng đợi | `body` | kiểm trong nghiệp vụ |
| `TASK_ASSIGN` | Giao nhiệm vụ | `task_id`, `body` | kiểm trong nghiệp vụ |
| `TASK_REASSIGN` | Giao lại nhiệm vụ | `task_id`, `body` | kiểm trong nghiệp vụ |
| `TASK_PRIORITY` | Đổi mức ưu tiên | `task_id`, `body` | kiểm trong nghiệp vụ |
| `TASK_ACCEPT` | Nhận việc | `task_id`, `body` | kiểm trong nghiệp vụ |
| `TASK_REJECT` | Từ chối việc | `task_id`, `body` | kiểm trong nghiệp vụ |
| `TASK_COMPLETE` | Hoàn thành việc | `task_id`, `body` | kiểm trong nghiệp vụ |
| `TASK_CANCEL` | Hủy nhiệm vụ | `task_id`, `body` | kiểm trong nghiệp vụ |

### Tồn kho

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `INV_BALANCES` | Số dư tồn theo SKU, vị trí, lô | `sku_id`?, `location_id`?, `lot_id`? | QL-1.1 |
| `INV_TRANSACTIONS` | Lịch sử biến động tồn | `sku_id`?, `limit`? | kiểm trong nghiệp vụ |
| `LOT_LIST` | Danh sách lô, hạn dùng | `sku_id`? | QL-1.1 |
| `PALLET_LIST` | Danh sách pallet | `status` | kiểm trong nghiệp vụ |
| `PALLET_GET` | Chi tiết pallet | `pallet_id` | kiểm trong nghiệp vụ |
| `LOCATION_STOCK` | Tồn tại một vị trí | `location_id` | kiểm trong nghiệp vụ |

### Tổng quan

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `DASH_TASKS` | Chỉ số nhiệm vụ | `warehouse_id`? | QL-8.1 |
| `DASH_INVENTORY` | Chỉ số tồn kho, cảnh báo | `warehouse_id`?, `near_expiry_days`? | QL-8.1 |
| `DASH_ORDERS` | Chỉ số đơn nhập, xuất hôm nay | `warehouse_id`? | QL-8.1 |

### Tích hợp ERP/TMS

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `ERP_PUSH_PO` | ERP gửi đơn mua (file JSON) | file JSON (hoặc `body`) | AD-1 |
| `ERP_PUSH_ASN` | ERP gửi ASN (file JSON) | file JSON (hoặc `body`) | AD-1 |
| `ERP_PUSH_SO` | ERP gửi đơn xuất (file JSON) | file JSON (hoặc `body`) | AD-1 |
| `ERP_CHANGE_SO` | ERP gửi yêu cầu đổi/hủy đơn (file JSON) | file JSON (hoặc `body`) | AD-1 |
| `SYNC_LOG_LIST` | Nhật ký đồng bộ | – | AD-1, QL-2.1 |
| `SYNC_LOG_PROCESS` | Chạy hàng đợi gửi ERP | – | AD-1, QL-2.1 |
| `SYNC_LOG_RETRY` | Gửi lại một dòng | `sync_id` | AD-1, QL-2.1 |
| `SYNC_LOG_RESOLVE` | Đánh dấu đã xử lý tay | `sync_id` | AD-1, QL-2.1 |
| `MOCK_FAILURES_SET` | Cài lỗi giả lập ERP/TMS (biến thể demo) | `body` | AD-1 |

### Dữ liệu nguồn

| Lệnh | Chức năng | Dữ liệu (`data`) | Quyền |
|---|---|---|---|
| `MD_LIST` | Danh sách một danh mục (data.resource) | `resource` | kiểm trong nghiệp vụ |
| `MD_GET` | Chi tiết một bản ghi danh mục | `resource`, `item_id` | kiểm trong nghiệp vụ |
| `MD_CREATE` | Thêm bản ghi danh mục | `resource`, `body` | AD-1 |
| `MD_UPDATE` | Sửa bản ghi danh mục | `resource`, `item_id`, `body` | AD-1 |
| `MD_DEACTIVATE` | Ngừng dùng bản ghi danh mục | `resource`, `item_id` | AD-1 |
| `WAREHOUSE_CONFIG_GET` | Tham số vận hành | `warehouse_id` | kiểm trong nghiệp vụ |
| `WAREHOUSE_CONFIG_SET` | Sửa tham số vận hành | `warehouse_id`, `body` | AD-1 |
| `USER_LIST` | Danh sách người dùng | – | AD-1, TK-1.1 |
| `USER_GET` | Chi tiết người dùng | `user_id` | AD-1 |
| `USER_CREATE` | Tạo người dùng | `body` | AD-1 |
| `USER_UPDATE` | Sửa người dùng | `user_id`, `body` | AD-1 |
| `USER_DEACTIVATE` | Khóa người dùng | `user_id` | AD-1 |
| `USER_RESET_PASSWORD` | Đặt lại mật khẩu | `user_id`, `body` | AD-1 |
| `ROLE_LIST` | Danh sách vai trò | – | AD-1 |
| `ROLE_GET` | Chi tiết vai trò | `item_id` | AD-1 |
| `ROLE_CREATE` | Tạo vai trò (chưa hỗ trợ) | – | AD-1 |
| `ROLE_UPDATE` | Sửa vai trò (chưa hỗ trợ) | `item_id` | AD-1 |
| `ROLE_DEACTIVATE` | Ngừng vai trò (chưa hỗ trợ) | `item_id` | AD-1 |
