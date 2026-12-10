# Client desktop ABEST WMS (Tkinter, TCP socket)

Client desktop là ứng dụng cửa sổ chạy trên máy người dùng. Nó mở **một kết nối TCP** tới socket server (`python -m server.socket_app`) rồi gửi gói tin lệnh và nhận gói kết quả theo giao thức trong [giao-thuc-socket.md](giao-thuc-socket.md). Client không dùng HTTP và không gọi API web.

## 1. Chạy

```bash
# Máy chủ (đã chạy CSDL): in ra IP và cổng đang phục vụ
python -m server.socket_app

# Máy client: mở cửa sổ, nhập IP máy chủ và cổng (mặc định 9000)
python -m desktop
python -m desktop --host 192.168.1.15 --port 9000   # điền sẵn địa chỉ
make run-desktop                                    # tương đương python -m desktop
```

Client chỉ cần Python 3.12 có sẵn Tkinter (bản cài Python trên Windows đã có). Client không cần CSDL. Lần kết nối và tên đăng nhập gần nhất được lưu ở `~/.abest_wms_desktop.json`. Client không lưu mật khẩu.

## 2. Luồng sử dụng

1. **Kết nối:** nhập IP và cổng của server rồi bấm *Kết nối*. Client mở socket TCP; thanh trạng thái hiện `server ip:cổng` và cổng của client.
2. **Đăng nhập:** gửi gói `LOGIN`. Server gắn phiên đăng nhập vào chính kết nối này. Bấm tên một tài khoản demo để điền sẵn.
3. **Làm việc:** menu hiện theo quyền của vai trò, cùng luật với bản web. Màn đầu tiên mở theo vai trò: thủ kho vào *Phê duyệt*, quản lý vào *Tổng quan*, admin vào *Dữ liệu nguồn*…
4. **Đăng xuất** gửi `LOGOUT` nhưng giữ kết nối, nên có thể đăng nhập vai trò khác ngay. **Ngắt kết nối** đóng socket.

Mọi gói tin đi và về đều hiện ở khung **Nhật ký gói tin** phía dưới. Mỗi dòng gồm giờ, lệnh, số byte gửi (có `+ file` khi gói kèm file), số byte nhận, kết quả và thời gian. Chọn một dòng để xem nguyên văn gói gửi và gói nhận dạng JSON. Mật khẩu và token đã được che. Kéo vạch ngăn để phóng to khung này khi trình bày.

## 3. Màn hình hiện có

| Menu | Màn | Lệnh socket dùng |
|---|---|---|
| Tổng quan | Thẻ số liệu, cảnh báo, lô sắp hết hạn, SKU dưới tồn tối thiểu; tự làm mới mỗi 60 giây | `DASH_TASKS`, `DASH_INVENTORY`, `DASH_ORDERS` |
| Tồn kho | Số dư theo SKU, vị trí, lô, hạn dùng, có lọc; lịch sử giao dịch (thủ kho, quản lý) | `INV_BALANCES`, `INV_TRANSACTIONS`, `MD_LIST`, `LOT_LIST` |
| Nhập kho | Phiếu nhận hàng, đơn mua, pallet | `GRN_LIST`, `PO_LIST`, `PALLET_LIST` |
| Xuất kho | Đơn xuất, nhiệm vụ soạn của tôi | `SO_LIST`, `TASK_LIST` |
| Nhiệm vụ | Của tôi, toàn kho | `TASK_LIST` |
| Kiểm kê | Phiếu kiểm kê | `CC_LIST` |
| Phê duyệt | Hồ sơ duyệt D1/D2 | `APPROVAL_LIST` |
| Dữ liệu nguồn | SKU, vị trí, nhà cung cấp, khách hàng, người dùng | `MD_LIST`, `USER_LIST` |
| Tích hợp ERP | ERP gửi chứng từ bằng **gói tin kèm file JSON**, giả lập lỗi hệ thống ngoài, hàng đợi đồng bộ | `ERP_PUSH_PO/ASN/SO`, `MOCK_FAILURES_SET`, `SYNC_LOG_LIST`, `SYNC_LOG_PROCESS` |

Các màn danh sách hiện mới chỉ **xem**. Thao tác nghiệp vụ (đếm, duyệt, soạn, đóng gói, kiểm kê…) do người phụ trách phân hệ gắn thêm theo mục 5. Mọi lệnh cần cho các thao tác đó đã có sẵn trên server; bảng lệnh ở `giao-thuc-socket.md`.

## 4. Mô đun

| Mô đun | Vai trò |
|---|---|
| `desktop/__main__.py` | Điểm chạy `python -m desktop` |
| `desktop/app.py` | Cửa sổ chính: kết nối → đăng nhập → menu, màn hình, nhật ký gói tin, thanh trạng thái |
| `desktop/net.py` | `NetWorker`: gửi và nhận gói tin ở **luồng nền** nên cửa sổ không bị đơ khi chờ server; kết quả được đưa về luồng giao diện |
| `desktop/packet_log.py` | Khung nhật ký gói tin, che mật khẩu và token |
| `desktop/menu.py` | Menu và màn đầu tiên theo vai trò, cùng luật quyền với bản web |
| `desktop/widgets.py` | Bảng dữ liệu (`DataTable`, `Column`), thẻ số liệu, khung có tiêu đề |
| `desktop/theme.py` | Màu, phông chữ, kiểu ttk; bật DPI awareness trên Windows để chữ không bị mờ |
| `desktop/screens/base.py` | Lớp `Screen` cho mọi màn hình |
| `desktop/screens/*.py` | Các màn hình nghiệp vụ |
| `common/formatting.py` | Định dạng số, ngày giờ và nhãn tiếng Việt, dùng chung cho client web và client desktop |

## 5. Thêm thao tác cho phân hệ của bạn

Mỗi màn hình là một lớp con của `Screen`. Lớp con dựng giao diện trong `build()` và tải dữ liệu trong `refresh()`. `self.call(lệnh, dữ_liệu, on_ok=...)` gửi gói tin ở luồng nền; `on_ok(data, reply)` chạy lại trên luồng giao diện. Nếu không truyền `on_err`, lỗi từ server (mã lỗi và thông điệp tiếng Việt) tự hiện bằng hộp thoại.

Ví dụ: thêm nút *Gửi duyệt* cho phiếu nhận hàng đang chọn.

```python
# desktop/screens/inbound.py
from tkinter import ttk

from desktop.screens.lists import InboundScreen


class InboundActions(InboundScreen):
    def build(self) -> None:
        super().build()
        ttk.Button(self.actions, text="Gửi duyệt", command=self.submit).pack(side="right", padx=6)

    def submit(self) -> None:
        grn = self.tables[0].selected()          # dòng đang chọn ở tab "Phiếu nhận hàng"
        if grn is None:
            return
        self.call(
            "GRN_SUBMIT",
            {"grn_id": grn["grn_id"], "body": {"version_no": grn["version_no"]}},
            on_ok=lambda data, reply: self.refresh(),
        )
```

Sau đó trỏ menu tới lớp mới trong `SCREENS` của `desktop/app.py` (`"inbound": InboundActions`).

Quy ước:

- **Không gọi socket trực tiếp** từ giao diện. Luôn dùng `self.call` để cửa sổ không bị đơ.
- Tham số đường dẫn (`grn_id`, `sku_id`…) và query đặt thẳng trong `data`. Thân lệnh (body) đặt trong `data["body"]`. Gói kèm file dùng `self.call(..., file_path=...)`.
- Kiểm quyền hiển thị bằng `self.has_perm("NH-2")` hoặc `self.has_role("thukho")`. Server vẫn kiểm lại mọi lệnh.
- Hiển thị mã bằng `vi_label(mã, ngữ_cảnh)` và `format_qty`, `format_vn_datetime` trong `common/formatting.py`. Nhãn mới thêm vào `VI_LABELS` ở đó, dùng chung cho cả bản web.
- Màn có bảng tự co giãn để `scrollable = False` (mặc định). Màn nhiều khối nội dung xếp dọc đặt `scrollable = True`.
- Thêm vai trò hoặc màn mới thì chạy lại `server/tests/integration/test_desktop_client.py`. Test này mở mọi màn hình của mọi vai trò qua socket và báo lỗi nếu có lệnh bị server từ chối.

## 6. Kiểm thử

```bash
bash scripts/test_local.sh -k desktop
```

- `test_desktop_menu_matches_web_menu`, `test_desktop_home_screen_matches_web`: menu và màn đầu tiên của từng vai trò khớp với bản web.
- `test_networker_*`: lớp mạng chạy nền, giữ đúng thứ tự lệnh, báo mất kết nối và báo không kết nối được.
- `test_packet_log_masks_passwords_and_tokens`: nhật ký gói tin không lộ mật khẩu, token.
- `test_every_screen_opens_without_error_for_every_role`: mở cửa sổ Tk thật, đăng nhập lần lượt 9 vai trò, mở mọi màn hình và yêu cầu không có lỗi. Test này tự bỏ qua trên máy không có màn hình, ví dụ CI Linux.

## 7. Ảnh màn hình

| | |
|---|---|
| ![Đăng nhập](anh/desktop-dang-nhap.png) | ![Tổng quan của thủ kho](anh/desktop-tong-quan.png) |
| Đăng nhập trên kết nối đã mở (cổng client hiện ở thanh trạng thái) | Tổng quan của thủ kho; nhật ký gói tin phía dưới |
| ![Tồn kho và nội dung gói tin](anh/desktop-ton-kho-goi-tin.png) | ![ERP gửi file](anh/desktop-erp-gui-file.png) |
| Tồn kho; chọn một dòng nhật ký để xem gói gửi và gói nhận | Admin gửi `po-demo-001.json` bằng gói tin kèm file (lần gửi thứ hai nên server báo trùng số PO) |
