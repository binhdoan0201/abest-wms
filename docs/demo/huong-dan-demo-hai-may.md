# Hướng dẫn chạy demo ABEST WMS trên hai máy

Hướng dẫn dựng hai máy để chạy luồng demo: **máy A** chạy socket server, **máy B** chạy client desktop. Hai máy có thể dùng chung một mạng hoặc ở hai mạng khác nhau. Bản phát hành dùng để demo là tag `v0.1.4-demo`: có chế độ trình diễn tự chạy (mục 4.1) và lệnh chuẩn bị máy chủ (mục 3). Lời dẫn và thứ tự trình bày trước giảng viên: [kich-ban-thuyet-trinh.md](kich-ban-thuyet-trinh.md).

| | Máy A: máy chủ | Máy B: máy client |
|---|---|---|
| Chạy gì | CSDL PostgreSQL (Docker), socket server, thêm một cửa sổ client cho khối văn phòng kho | Client desktop cho nhân viên kho |
| Cần cài | Git, Python 3.12, Docker Desktop | Git, Python 3.12 (không cần Docker hay CSDL) |
| Tài khoản dùng khi demo | `admin`, `thukho`, `quanly`, `bgd` | `nv_nhan`, `nv_nhan2`, `nv_cat`, `nv_soan`, `nv_dongoi`, `nv_kiemke` |

Server chấp nhận nhiều client cùng lúc. Vì vậy, trong lúc demo, console của máy A hiện hai kết nối (`Kết nối #1`, `#2`) và từng gói tin mà mỗi máy gửi tới. Nên chiếu console này lên màn hình lớn.

Mật khẩu của mọi tài khoản là `Demo@123456`.

---

## 1. Cài đặt (làm một lần)

### 1.1. Máy A (máy chủ)

Mở PowerShell trong thư mục muốn đặt mã nguồn:

```powershell
git clone https://github.com/binhdoan0201/abest-wms.git
cd abest-wms
git checkout v0.1.4-demo
copy .env.example .env
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt
```

Các lệnh ở mục 3 gọi thẳng `.\.venv\Scripts\python.exe`, nên không cần kích hoạt venv và không cần `make`.

Mở cổng 9000 cho Windows Firewall. Lệnh này cần PowerShell **chạy quyền Administrator**:

```powershell
New-NetFirewallRule -DisplayName "ABEST WMS socket 9000" -Direction Inbound -Protocol TCP -LocalPort 9000 -Action Allow
```

Lần đầu chạy server, Windows có thể hiện hộp thoại hỏi có cho `python.exe` truy cập mạng không: chọn **Allow** (cho phép). Nếu lỡ bấm *Cancel*, Windows tạo một luật **chặn** `python.exe`, và luật chặn được ưu tiên hơn luật mở cổng ở trên. Khi đó xóa luật chặn bằng PowerShell quyền Administrator:

```powershell
Get-NetFirewallRule -DisplayName "*python*" | Where-Object Action -eq Block | Remove-NetFirewallRule
```

### 1.2. Máy B (máy client)

Cài Python 3.12 từ python.org. Khi cài, giữ tùy chọn **tcl/tk and IDLE** (mặc định đã chọn) và chọn **Add python.exe to PATH**. Sau đó:

```powershell
git clone https://github.com/binhdoan0201/abest-wms.git
cd abest-wms
git checkout v0.1.4-demo
python -m tkinter
```

Lệnh cuối mở một cửa sổ nhỏ nghĩa là Tkinter đã sẵn sàng; đóng cửa sổ đó lại. Client desktop chỉ dùng thư viện có sẵn của Python, nên máy B **không cần** `pip install`.

Máy đã clone từ trước (đang ở bản cũ) thì chỉ cần lấy bản mới:

```powershell
git fetch --tags
git checkout v0.1.4-demo
```

---

## 2. Nối mạng hai máy: chọn một trong hai cách

Mục đích của bước này là để máy B kết nối được tới địa chỉ IP và cổng 9000 của máy A. Cách A dùng khi hai máy cùng mạng, cách B dùng khi hai máy ở hai mạng khác nhau.

### Cách A: cùng một mạng (dùng khi trình bày)

1. Cho cả hai máy vào **cùng một Wi-Fi**. Ở trường hoặc nơi công cộng, nên phát **hotspot từ điện thoại** cho cả hai máy, vì Wi-Fi công cộng thường chặn các máy trong mạng kết nối thẳng với nhau (*AP isolation*), dù cùng tên Wi-Fi.
2. Trên máy A, xem địa chỉ IPv4 của card Wi-Fi:
   ```powershell
   ipconfig
   ```
   Lấy dòng `IPv4 Address` trong mục **Wireless LAN adapter Wi-Fi**, ví dụ `192.168.1.3`. Bỏ qua các card ảo (vEthernet, VMware, VirtualBox).
3. Địa chỉ server dùng là địa chỉ đó cộng cổng 9000, ví dụ `192.168.1.3:9000`.

### Cách B: hai mạng khác nhau (Tailscale)

Khi khác mạng, địa chỉ `192.168.x.x` của máy A chỉ dùng được trong mạng của nó; máy B ở mạng khác không gọi tới được. Tailscale tạo một mạng LAN ảo giữa hai máy: gói tin vẫn đi thẳng qua TCP socket từ client tới server, nên vẫn đúng yêu cầu không dùng HTTP.

1. Trên **cả hai máy**, tải và cài Tailscale từ `https://tailscale.com/download`.
2. Đăng nhập Tailscale trên cả hai máy bằng **cùng một tài khoản** (Google, Microsoft hoặc GitHub). Bản miễn phí là đủ.
3. Trên máy A, lấy địa chỉ Tailscale:
   ```powershell
   tailscale ip -4
   ```
   Kết quả có dạng `100.x.y.z`. Khi khởi động, server cũng in địa chỉ này trong danh sách "Địa chỉ kết nối".
4. Địa chỉ server dùng là `100.x.y.z:9000`.

Một số lưu ý với cách B:
- **Chậm hơn cùng mạng:** mỗi gói tin mất thêm vài chục đến vài trăm mili giây tùy đường truyền. Nếu hai mạng không nối thẳng được, Tailscale chuyển tiếp gói tin qua máy trung gian của họ; khi đó `tailscale status` ghi `relay`. Luồng vẫn chạy đúng, chỉ chậm hơn.
- **Không muốn tạo tài khoản:** có thể dùng ZeroTier hoặc Radmin VPN, cùng ý tưởng mạng LAN ảo; cách làm tương tự.

### Kiểm tra kết nối (cả hai cách)

Bật server trên máy A trước (mục 3), rồi chạy trên máy B, thay bằng địa chỉ đã lấy ở trên:

```powershell
Test-NetConnection 192.168.1.3 -Port 9000
```

Kết quả `TcpTestSucceeded : True` là máy B kết nối được. Nếu ra `False`, xem mục 5.

---

## 3. Trước mỗi lần chạy demo (máy A)

Đặt lại dữ liệu rồi bật server. Mỗi số chứng từ ERP (ví dụ `PO-DEMO-001`) chỉ gửi được một lần, nên muốn chạy lại từ đầu thì phải đặt lại dữ liệu.

**Cách nhanh: một lệnh.** Mở Docker Desktop trước, rồi chạy trong thư mục `abest-wms`:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\chuan_bi_demo.ps1
```

Lệnh này bật CSDL, đặt lại dữ liệu, nạp dữ liệu demo rồi bật socket server ngay trong cửa sổ đó. Có thể thêm các tùy chọn sau:

- `-TrinhDien`: mở thêm cửa sổ trình diễn tự chạy cho máy A (mục 4.1).
- `-TrinhDien -MotMay`: một máy làm mọi vai trò.
- `-GiuDuLieu`: bỏ qua bước đặt lại dữ liệu.

`-ExecutionPolicy Bypass` chỉ áp dụng cho lần chạy này, không đổi cài đặt của máy.

**Cách làm tay**, từng lệnh (cùng kết quả):

```powershell
docker compose up -d
& "C:\Program Files\Git\bin\bash.exe" scripts/reset_db.sh
.\.venv\Scripts\python.exe -m scripts.load_demo
.\.venv\Scripts\python.exe -m server.socket_app
```

- `reset_db.sh` xóa và tạo lại CSDL, nạp cấu trúc bảng và dữ liệu gốc. Lệnh gọi `bash` của Git for Windows theo đường dẫn đầy đủ, để không nhầm sang `bash` của WSL. PowerShell hiện nhiều dòng `NOTICE: ... does not exist, skipping` màu đỏ: đó là thông báo bình thường của PostgreSQL. Dòng cuối `[THÀNH CÔNG] Đã reset và seed dữ liệu` là xong.
- `load_demo` tạo thêm hai tài khoản `nv_nhan2`, `nv_kiemke2` (đếm lại phải do người khác làm) và tồn mẫu trên kệ dãy A02.
- Server in IP, cổng, rồi chờ client. Giữ nguyên cửa sổ này trong suốt buổi demo.

Mở client trên cả hai máy (thay bằng địa chỉ server đã lấy ở mục 2):

| Máy | Lệnh |
|---|---|
| A (cửa sổ PowerShell thứ hai, trong thư mục `abest-wms`) | `.\.venv\Scripts\python.exe -m desktop --host 127.0.0.1 --port 9000` |
| B | `python -m desktop --host 192.168.1.3 --port 9000` (cách B: `--host 100.x.y.z`) |

Trên cửa sổ client: bấm **Kết nối**, rồi bấm tên tài khoản để điền sẵn và đăng nhập. Muốn đổi người thì bấm **Đăng xuất** rồi đăng nhập tài khoản khác. Khung **Nhật ký gói tin** ở dưới cửa sổ ghi mọi gói gửi và nhận; chọn một dòng để xem nguyên văn gói tin.

---

## 4. Luồng demo (khoảng 20 phút)

Thứ tự trình bày theo yêu cầu của giảng viên: **phân hệ → chức năng → mô đun → thao tác luồng chính**.

- **Phần 0** giới thiệu 10 phân hệ, khớp bảng 8.6 (mục 8.5) của báo cáo.
- **Phần 1–4** là thao tác luồng chính.

### 4.1. Trình diễn tự chạy

Chế độ trình diễn mở cửa sổ client desktop thật cùng một **bảng điều khiển** bên phải. Bảng liệt kê Phần 0 và bốn phần bên dưới. Mỗi bước, chương trình tự đăng nhập đúng tài khoản, bấm đúng nút và điền hộp thoại như người dùng, chậm vừa đủ để người xem theo kịp. Mọi thao tác vẫn đi qua socket server thật, nên console máy A ghi từng gói tin.

| Cách chạy | Máy A | Máy B |
|---|---|---|
| **Máy A chỉ chạy server, máy B làm mọi vai trò** (khuyên dùng khi thuyết trình) | `scripts\chuan_bi_demo.ps1` rồi để yên cho xem console | `python -m desktop.trinh_dien --host 192.168.1.3` (cách B: `--host 100.x.y.z`) |
| Mỗi máy một nhóm vai trò (cần hai người bấm) | `scripts\chuan_bi_demo.ps1 -TrinhDien` (trình diễn `--may A`) | `python -m desktop.trinh_dien --host 192.168.1.3 --may B` |
| Chỉ có một máy | `scripts\chuan_bi_demo.ps1 -TrinhDien -MotMay` | Không dùng |

Cách điều khiển bảng:

- **Bước tiếp ▶** (hoặc phím F8) chạy bước đang tô vàng. Bước đã xong được đánh dấu ✓.
- **Tự chạy:** tự sang bước sau. Cả 38 bước chạy hết trong khoảng 4 phút; muốn chậm hơn thì thêm `--cham 2`.
- **Hai máy:** mỗi máy chỉ làm bước của mình. Đến bước của máy kia, bảng hiện "Máy B làm…" (hoặc "Máy A làm…"); khi máy kia làm xong thì bấm Bước tiếp.
- **Khi có lỗi** (ví dụ mạng chậm, quên đặt lại dữ liệu): bảng hiện lỗi màu đỏ và dừng tự chạy. Bấm **Bước tiếp** để chạy lại bước đó, hoặc **Bỏ qua bước** để đi tiếp.
- **Sau bước cuối:** cửa sổ client vẫn dùng được để thao tác tay, trả lời câu hỏi của giảng viên.

Kịch bản trình diễn trùng với các bảng ở mục 4.2. Test `server/tests/integration/test_desktop_trinh_dien.py` chạy trọn kịch bản trên cửa sổ thật.

### 4.2. Các bước (làm tay hoặc theo dõi khi trình diễn)

#### Phần 0: Phân hệ → chức năng → mô đun (5 phút)

Phần này chỉ mở màn hình để xem, không ghi dữ liệu. Mỗi bước mở màn hình của một phân hệ trên client, và bảng trình diễn ghi ba dòng:

- **Chức năng** của phân hệ.
- **Mô đun:** mã MOD, tệp xử lý ở server (`server/socket_app/handlers/…`) và màn hình ở client (`desktop/screens/…`).
- **Lệnh socket:** lấy trực tiếp từ server qua lệnh `HELP`.

| # | Máy | Tài khoản | Thao tác | Thấy gì | Lệnh socket |
|---|---|---|---|---|---|
| 1 | A | (chưa đăng nhập) | Gửi `HELP` | Server trả 93 lệnh, nhóm theo phân hệ: Xác thực 5, Nhập kho 12, Xuất kho 11, Kiểm kê 6, Phê duyệt 9, Nhiệm vụ 11, Tồn kho 6, Tổng quan 3, Tích hợp ERP/TMS 9, Dữ liệu nguồn 18 | `HELP` |
| 2–9 | A | `thukho` | Lần lượt Xác thực, Nhập kho, Xuất kho, Kiểm kê, Phê duyệt, Nhiệm vụ, Tồn kho, Tổng quan | Màn hình của phân hệ; chức năng, mô đun, lệnh socket trên bảng | `LOGIN`, các lệnh danh sách (`GRN_LIST`, `SO_LIST`…) |
| 10–11 | A | `admin` | Tích hợp ERP/TMS, Dữ liệu nguồn | Như trên | `MD_LIST`, `SYNC_LOG_LIST`… |

Khi làm tay, mở từng màn trên menu, rồi trình bày theo bảng 8.6 (mục 8.5) của báo cáo.

Cột "Lệnh socket" là dòng hiện trên console của máy A khi bấm nút. Hai tệp chứng từ mẫu nằm sẵn trong thư mục `docs/demo/socket/`: hộp thoại *Chọn file JSON…* mở thẳng vào đó.

#### Phần 1: Ban giám đốc mở đầu (1 phút)

| # | Máy | Tài khoản | Màn → thao tác | Thấy gì | Lệnh socket |
|---|---|---|---|---|---|
| 1 | A | `bgd` | Đăng nhập, vào thẳng **Tổng quan** | Cảnh báo 1 lô đã hết hạn còn trong kho, 1 lô cận hạn, 6 SKU dưới mức tồn tối thiểu | `LOGIN`, `DASH_*` |

#### Phần 2: Nhập kho có lệch (5 phút)

| # | Máy | Tài khoản | Màn → thao tác | Thấy gì | Lệnh socket |
|---|---|---|---|---|---|
| 1 | A | `admin` | **Tích hợp ERP** → *Chọn file JSON…* → `po-demo-001.json` → *Gửi file sang server* | Đơn mua `PO-DEMO-001`: 10 bộ `SKU-GEN-008`. Console ghi gói tin kèm tệp | `ERP_PUSH_PO` + file |
| 2 | B | `nv_nhan` | **Nhập kho** → *Mở GRN từ PO* → chọn `PO-DEMO-001` | Phiếu nhận mới, **không hiện số lượng đặt** (đếm mù) | `GRN_CREATE` |
| 3 | B | `nv_nhan` | *Ghi số đếm* → `SKU-GEN-008`, tốt **8**, hư **1**, lý do *DAMAGED_TRANSIT* → *Chốt đếm* | Lệch 1 bộ, phiếu chuyển *Chờ thủ kho* (duyệt) | `GRN_ADD_LINE`, `GRN_SUBMIT` |
| 4 | A | `thukho` | **Phê duyệt** → chọn hồ sơ của phiếu → *Yêu cầu đếm lại* | Hồ sơ mở lại để đếm lại | `APPROVAL_GET`, `APPROVAL_REQUEST_INFO` |
| 5 | B | `nv_nhan` | **Nhập kho** → chọn phiếu → *Đếm lại* → tốt 10, hư 0 | **Bị chặn**: "người đếm lại phải khác người đếm gần nhất" | `GRN_RECOUNT` → 409 |
| 6 | B | `nv_nhan2` | Như bước 5 → *Ghi kết quả đếm lại* | Khớp đủ 10, phiếu **tự duyệt** | `GRN_RECOUNT` |
| 7 | B | `nv_nhan` | Chọn phiếu → *Hoàn tất nhập tồn* | Phiếu đóng, tạo pallet chờ cất | `GRN_COMPLETE` |
| 8 | B | `nv_cat` | **Nhập kho**, tab *Cất hàng* → chọn pallet → chọn vị trí gợi ý → *Cất vào vị trí đã chọn* → *Xác nhận cất* | "Đã cất" pallet vào vị trí | `PUTAWAY_SUGGEST`, `PUTAWAY_CONFIRM` |

#### Phần 3: Xuất kho (5 phút)

| # | Máy | Tài khoản | Màn → thao tác | Thấy gì | Lệnh socket |
|---|---|---|---|---|---|
| 1 | A | `admin` | **Tích hợp ERP** → gửi `so-demo-001.json` | Đơn xuất `SO-DEMO-001`: 10 bộ `SKU-GEN-008` | `ERP_PUSH_SO` + file |
| 2 | A | `thukho` | **Xuất kho** → chọn `SO-DEMO-001` → *Cấp phát tồn* (FEFO) → *Giao soạn hàng* cho `nv_soan` | Hàng được giữ cho đơn, đơn chuyển *Đang soạn* | `SO_ALLOCATE`, `PICK_CREATE` |
| 3 | B | `nv_soan` | **Xuất kho**, tab *Soạn hàng của tôi* → chọn phiên → *Xác nhận soạn dòng* | Đơn *Đã soạn* | `PICK_GET`, `PICK_CONFIRM_LINE` |
| 4 | B | `nv_dongoi` | **Xuất kho** → chọn đơn → *Đóng gói* → *Lập phiếu xuất* | Có phiếu xuất (GI) và mã vận đơn TMS | `PACKAGE_CREATE`, `GI_CREATE` |
| 5 | B | `nv_dongoi` | *Xác nhận xuất* → nhập tên tài xế (chữ ký) | "Đã xuất kho", tồn bị trừ | `GI_CONFIRM` |
| 6 | A | `quanly` | **Tích hợp ERP** → *Chạy hàng đợi* | Phiếu nhận (GRN) và phiếu xuất (GI) gửi sang ERP thành công | `SYNC_LOG_PROCESS` |
| 7 | A | `bgd` | **Tổng quan** → *Làm mới* | Số đơn đã xuất, phiếu đã nhận hôm nay tăng | `DASH_*` |

#### Phần 4: Kiểm kê (3 phút)

| # | Máy | Tài khoản | Màn → thao tác | Thấy gì | Lệnh socket |
|---|---|---|---|---|---|
| 1 | A | `thukho` | **Kiểm kê** → *Tạo phiếu kiểm kê* → chọn vị trí `LOC-A02-04` | Phiếu mới, vị trí bị khóa trong lúc kiểm | `CC_CREATE` |
| 2 | B | `nv_kiemke` | **Kiểm kê** → chọn phiếu → *Ghi số đếm* → **37** | Không thấy số sổ sách (40); lệch 3 nên tạo hồ sơ duyệt | `CC_GET`, `CC_COUNT_LINE` |
| 3 | A | `thukho` | **Phê duyệt** → chọn hồ sơ kiểm kê → *Duyệt* | Hồ sơ đã duyệt | `APPROVAL_APPROVE` |
| 4 | A | `thukho` | **Kiểm kê** → chọn phiếu → *Đóng phiếu* | Tồn `LOC-A02-04` điều chỉnh 40 → 37, vị trí mở khóa | `CC_CLOSE` |

#### Phần 5: Trường hợp xấu, hệ thống ghi nhật ký (3 phút)

Ngoài luồng chính: người dùng gõ sai mật khẩu đến khi bị khóa, gõ đúng khi đã khóa, kẻ lạ thử một tên không có. Server từ chối từng lần và **ghi mỗi lần vào nhật ký** (bảng `audit_logs`); admin xem lại rồi mở khóa. Ngưỡng khóa là `MAX_FAILED_LOGIN_ATTEMPTS` trong `.env` của server (mặc định 5).

| # | Máy | Tài khoản | Màn → thao tác | Thấy gì | Lệnh socket |
|---|---|---|---|---|---|
| 1 | B | (màn đăng nhập) | Gõ `nv_kiemke`, mật khẩu sai → *Đăng nhập* | "Tài khoản hoặc mật khẩu không chính xác. Còn 4 lần thử trước khi tài khoản bị khóa" | `LOGIN` → 401 |
| 2 | B | (màn đăng nhập) | Gõ sai tiếp | Lần thứ 5: "Sai mật khẩu 5 lần liên tiếp: tài khoản đã bị khóa…" | `LOGIN` → 401 ×3, 403 |
| 3 | B | (màn đăng nhập) | Gõ đúng `Demo@123456` | Vẫn bị chặn: "Tài khoản đã bị khóa. Liên hệ quản trị viên để mở khóa" | `LOGIN` → 403 |
| 4 | B | (màn đăng nhập) | Gõ tên không có `khach_la` | Thông báo chung, không lộ tài khoản có hay không | `LOGIN` → 401 |
| 5 | A | `admin` | **Dữ liệu nguồn**, tab *Nhật ký hệ thống* → lọc *Lỗi đăng nhập & khóa tài khoản* | Mỗi lần thất bại một dòng: giờ, tài khoản, IP, "lần sai thứ 1/5…5/5"; dòng *Khóa tài khoản* tô đỏ, người thao tác *Hệ thống*; một dòng `khach_la` | `AUDIT_LIST` |
| 6 | A | `admin` | Tab *Người dùng* → chọn `nv_kiemke` (đỏ, *Đã khóa*, sai mật khẩu 5) → *Mở khóa tài khoản* | *Đang hoạt động*, sai mật khẩu về 0; nhật ký thêm dòng *Sửa người dùng / mở khóa* | `USER_UPDATE` |
| 7 | B | `nv_kiemke` | Đăng nhập bằng mật khẩu đúng | Vào được hệ thống | `LOGIN` |

Các lần đăng nhập thất bại được ghi bằng một giao dịch riêng nên vẫn còn dù gói trả lỗi; console máy A cũng ghi từng gói `LOGIN` kèm mã 401/403. Bước 1 báo tài khoản đã khóa: lần diễn tập trước khóa mà chưa mở, làm bước 6 trước rồi chạy lại.

Luồng này trùng với test `server/tests/e2e/test_demo_flow_socket.py` và `server/tests/integration/test_desktop_main_flow.py`: hai test xanh thì luồng chạy được. Trước buổi trình bày, phần nhập kho và kiểm kê còn được chạy thử lại qua socket ngày 12/12/2026.

---

## 5. Xử lý sự cố

| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| `Test-NetConnection` ra `False` | Server chưa chạy; chưa mở cổng 9000; có luật chặn `python.exe` | Xem console máy A; chạy lại lệnh mở cổng và lệnh xóa luật chặn ở mục 1.1 |
| Cùng Wi-Fi mà vẫn `False` | Wi-Fi chặn các máy kết nối thẳng với nhau | Chuyển cả hai máy sang hotspot điện thoại, hoặc dùng cách B |
| Nhập nhầm địa chỉ | Lấy địa chỉ của card ảo (vEthernet, VMware) | Lấy đúng IPv4 của card Wi-Fi (`ipconfig`) hoặc địa chỉ `100.x` của Tailscale |
| Server báo lỗi CSDL khi khởi động | Docker chưa chạy | Mở Docker Desktop, chạy `docker compose up -d` rồi bật lại server |
| Gửi `po-demo-001.json` bị báo "Số PO PO-DEMO-001 đã tồn tại" | Đã gửi ở lần chạy trước | Đặt lại dữ liệu (mục 3). Lần gửi lỗi còn ghi một nhật ký đồng bộ thất bại, làm Tổng quan hiện cảnh báo đỏ suốt buổi |
| `python -m desktop` báo thiếu `tkinter` | Lúc cài Python bỏ chọn tcl/tk | Cài lại Python từ python.org, giữ tùy chọn tcl/tk |
| Bảng trình diễn báo "Chờ quá 30 giây" | Mạng chậm (cách B) hoặc server dừng | Xem console máy A; thêm `--cho 60` khi chạy trình diễn |
| Thao tác chậm vài giây | Cách B đang chuyển tiếp qua máy trung gian (`relay`) | Chấp nhận khi diễn tập; khi trình bày dùng cách A |
