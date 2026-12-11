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
| Nhập kho | Phiếu nhận hàng (GRN), cất hàng, đơn mua | `GRN_*`, `PO_LIST`, `PO_GET`, `PALLET_LIST`, `PUTAWAY_SUGGEST`, `PUTAWAY_CONFIRM` |
| Xuất kho | Đơn xuất, soạn hàng của tôi | `SO_LIST`, `SO_GET`, `SO_ALLOCATE`, `PICK_*`, `PACKAGE_CREATE`, `GI_CREATE`, `GI_CONFIRM`, `TASK_LIST` |
| Nhiệm vụ | Của tôi, toàn kho | `TASK_LIST` |
| Kiểm kê | Phiếu kiểm kê, đếm mù | `CC_LIST`, `CC_GET`, `CC_CREATE`, `CC_COUNT_LINE`, `CC_RECOUNT_LINE`, `CC_CLOSE` |
| Phê duyệt | Hồ sơ lệch D1/D2/D3, khóa xem 15 phút | `APPROVAL_LIST`, `APPROVAL_GET`, `APPROVAL_APPROVE`, `APPROVAL_REQUEST_INFO`, `APPROVAL_ESCALATE`, `APPROVAL_REJECT`, `APPROVAL_UNLOCK` |
| Dữ liệu nguồn | SKU, vị trí, nhà cung cấp, khách hàng, người dùng | `MD_LIST`, `USER_LIST` |
| Tích hợp ERP | ERP gửi chứng từ bằng **gói tin kèm file JSON**, giả lập lỗi hệ thống ngoài, hàng đợi đồng bộ | `ERP_PUSH_PO/ASN/SO`, `MOCK_FAILURES_SET`, `SYNC_LOG_LIST`, `SYNC_LOG_PROCESS` |

### Thao tác luồng chính

Bốn phân hệ Nhập kho, Phê duyệt, Xuất kho, Kiểm kê dùng chung một bố cục: **danh sách chứng từ** bên trái (lọc theo trạng thái), **chi tiết** bên phải (thông tin, nút thao tác, các dòng). Nút chỉ hiện với vai trò có quyền thực hiện, và chỉ bật khi chứng từ đang ở bước cho phép. Bấm nút mở hộp thoại nhập liệu; hộp thoại kiểm tra dữ liệu trước khi gửi. Lỗi server (ví dụ sai mã vạch, hết khóa duyệt) hiện ngay trong hộp thoại để sửa và gửi lại.

| Bước | Vai trò | Màn → nút | Lệnh socket |
|---|---|---|---|
| ERP gửi đơn mua | admin, quản lý | Tích hợp ERP → *Gửi file sang server* (gói kèm file) | `ERP_PUSH_PO` |
| Mở phiếu nhận | nv_nhan | Nhập kho → *Mở GRN từ PO* | `GRN_CREATE` |
| Đếm mù từng mặt hàng | nv_nhan | *Ghi số đếm* (số tốt, số hư, lý do, lô, hạn dùng) | `PO_GET`, `GRN_ADD_LINE` |
| Chốt đếm | nv_nhan | *Chốt đếm* → không lệch thì duyệt ngay, lệch thì tạo hồ sơ duyệt | `GRN_SUBMIT` |
| Duyệt lệch | thukho (D1), quanly (D2), bgd (D3) | Phê duyệt → *Duyệt* / *Yêu cầu đếm lại* / *Chuyển lên Quản lý* / *Từ chối*; lệch từ 10 triệu phải nhập lại mật khẩu | `APPROVAL_*` |
| Đếm lại | nv_nhan khác người đếm trước | Nhập kho → *Đếm lại* | `GRN_RECOUNT` |
| Nhập tồn | nv_nhan | *Hoàn tất nhập tồn* → tạo pallet chờ cất | `GRN_COMPLETE` |
| Cất hàng | nv_cat | Nhập kho → Cất hàng → chọn vị trí gợi ý → *Cất vào vị trí đã chọn* (máy quét điền mã vạch vị trí) | `PUTAWAY_SUGGEST`, `PUTAWAY_CONFIRM` |
| Cấp phát | thukho | Xuất kho → *Cấp phát tồn* (FEFO/FIFO); thiếu hàng thì đơn tạm dừng | `SO_ALLOCATE` |
| Giao soạn | thukho | *Giao soạn hàng* cho nhân viên soạn | `PICK_CREATE` |
| Soạn hàng | nv_soan | Xuất kho → Soạn hàng của tôi → *Xác nhận soạn dòng* / *Báo ngoại lệ* | `PICK_GET`, `PICK_CONFIRM_LINE`, `PICK_EXCEPTION` |
| Đóng gói, xuất | nv_dongoi | *Đóng gói* → *Lập phiếu xuất* (lấy vận đơn TMS) → *Xác nhận xuất* (tài xế ký nhận) | `PACKAGE_CREATE`, `GI_CREATE`, `GI_CONFIRM` |
| Kiểm kê | thukho | Kiểm kê → *Tạo phiếu kiểm kê* (chọn vị trí → vị trí bị khóa) | `CC_CREATE` |
| Đếm mù | nv_kiemke | *Ghi số đếm* (không thấy số sổ sách) / *Đếm lại* khi được yêu cầu | `CC_COUNT_LINE`, `CC_RECOUNT_LINE` |
| Đóng phiếu | thukho | *Đóng phiếu* → ghi điều chỉnh tồn đã duyệt, mở khóa vị trí | `CC_CLOSE` |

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
| `desktop/docpanel.py` | `DocPanel`: danh sách chứng từ + chi tiết + nút thao tác, dùng cho bốn phân hệ có luồng chính |
| `desktop/forms.py` | `ask(...)`: hộp thoại nhập liệu (số lượng, ngày, chọn một, chọn nhiều, mật khẩu), kiểm tra trước khi gửi, hiện lỗi server trong hộp thoại; `confirm(...)` |
| `desktop/screens/base.py` | Lớp `Screen` cho mọi màn hình: `call`, `can` (kiểm loại quyền X/G/V), `lookup` (danh mục SKU, vị trí… tải một lần mỗi phiên), `flash` (thông báo ngắn) |
| `desktop/screens/inbound.py`, `approvals.py`, `outbound.py`, `cycle_count.py` | Các màn có thao tác luồng chính |
| `desktop/screens/lists.py`, `dashboard.py`, `inventory.py`, `erp.py` | Nhiệm vụ, Dữ liệu nguồn, Tổng quan, Tồn kho, Tích hợp ERP |
| `common/formatting.py` | Định dạng số, ngày giờ và nhãn tiếng Việt, dùng chung cho client web và client desktop |

## 5. Thêm thao tác cho phân hệ của bạn

Mỗi màn hình là một lớp con của `Screen`. Lớp con dựng giao diện trong `build()` và tải dữ liệu trong `refresh()`. `self.call(lệnh, dữ_liệu, on_ok=...)` gửi gói tin ở luồng nền; `on_ok(data, reply)` chạy lại trên luồng giao diện. Nếu không truyền `on_err`, lỗi từ server (mã lỗi và thông điệp tiếng Việt) tự hiện bằng hộp thoại.

Ví dụ: nút *Chốt đếm* trong `desktop/screens/inbound.py` (rút gọn).

```python
from desktop.docpanel import DocPanel
from desktop.forms import Field, ask, confirm


class InboundScreen(Screen):
    def build(self) -> None:
        self.grn_panel = DocPanel(self.body, key="grn_id", list_columns=..., line_columns=...,
                                  on_select=self._open_grn, on_filter=self.refresh)
        # chỉ vai trò có quyền thực hiện (X) NH-1 mới thấy nút; nút bật/tắt theo trạng thái GRN
        self.btn_submit = self.grn_panel.add_action("Chốt đếm", self._submit) if self.can("NH-1", "X") else None

    def _submit(self) -> None:
        grn = self.grn
        if grn is None or not confirm(self, "Chốt đếm", f"Chốt {grn['grn_number']}?"):
            return
        self.call(
            "GRN_SUBMIT",
            {"grn_id": grn["grn_id"], "body": {"version_no": grn["version_no"]}},
            on_ok=lambda res, reply: self._reload_grn(grn["grn_id"], "Đã chốt đếm"),
        )
```

Thao tác cần nhập liệu dùng `ask(self, tiêu_đề, [Field(...)], submit)`. Hàm `submit(values, done)` gửi lệnh với `on_ok` gọi `done()` (đóng hộp thoại) và `on_err=done.failed` (giữ hộp thoại, hiện lỗi server).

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
- `test_main_flow_through_desktop_ui` (`test_desktop_main_flow.py`): chạy trọn luồng chính trên cửa sổ Tk thật, gồm 7 vai trò và hơn 100 gói tin. Thứ tự: ERP gửi PO; nhận hàng đếm lệch; thủ kho duyệt; nhập tồn; cất hàng; kiểm kê đếm mù, duyệt lệch, đóng phiếu; ERP gửi SO; cấp phát; soạn; đóng gói; lập phiếu xuất; xác nhận xuất. Mỗi bước gọi đúng hàm của nút bấm, điền hộp thoại rồi gửi. Test này cũng tự bỏ qua trên máy không có màn hình.

## 7. Ảnh màn hình

| | |
|---|---|
| ![Đăng nhập](anh/desktop-dang-nhap.png) | ![Tổng quan của thủ kho](anh/desktop-tong-quan.png) |
| Đăng nhập trên kết nối đã mở (cổng client hiện ở thanh trạng thái) | Tổng quan của thủ kho; nhật ký gói tin phía dưới |
| ![Tồn kho và nội dung gói tin](anh/desktop-ton-kho-goi-tin.png) | ![ERP gửi file](anh/desktop-erp-gui-file.png) |
| Tồn kho; chọn một dòng nhật ký để xem gói gửi và gói nhận | Admin gửi `po-demo-001.json` bằng gói tin kèm file (lần gửi thứ hai nên server báo trùng số PO) |

### Luồng chính

| | |
|---|---|
| ![Ghi số đếm](anh/desktop-luong-01-nhap-kho-ghi-so-dem.png) | ![Hồ sơ lệch](anh/desktop-luong-03-phe-duyet-ho-so-lech.png) |
| nv_nhan ghi số đếm mù: 8 tốt, 1 hư, lý do hàng hư | Thủ kho xem hồ sơ lệch (đang giữ khóa xem), chọn Duyệt / Yêu cầu đếm lại / Chuyển lên Quản lý / Từ chối |
| ![Hoàn tất nhập tồn](anh/desktop-luong-05-nhap-kho-hoan-tat.png) | ![Cất hàng](anh/desktop-luong-07-cat-hang-quet-ma.png) |
| Sau khi đếm lại và được duyệt: nhập tồn, tạo pallet chờ cất | nv_cat chọn vị trí gợi ý, máy quét điền mã vạch vị trí |
| ![Giao soạn](anh/desktop-luong-09-xuat-kho-dang-soan.png) | ![Soạn hàng](anh/desktop-luong-11-soan-xac-nhan-dong.png) |
| Thủ kho đã cấp phát và giao phiên soạn | nv_soan xác nhận số lượng đã lấy tại vị trí |
| ![Xác nhận xuất](anh/desktop-luong-12-xac-nhan-xuat.png) | ![Tạo phiếu kiểm kê](anh/desktop-luong-14-kiem-ke-tao-phieu.png) |
| nv_dongoi đã lập phiếu xuất (vận đơn TMS), tài xế ký nhận | Thủ kho tạo phiếu kiểm kê, chọn vị trí cần khóa |
| ![Đếm mù](anh/desktop-luong-15-kiem-ke-dem-mu.png) | ![Đóng phiếu](anh/desktop-luong-17-kiem-ke-da-dong.png) |
| nv_kiemke đếm mù, không thấy số sổ sách | Phiếu đã đóng: lệch đã duyệt ghi vào tồn |
