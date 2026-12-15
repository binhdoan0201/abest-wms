# Hướng dẫn chạy demo ABEST WMS trên hai máy

Hướng dẫn dựng hai máy để chạy luồng demo: **máy A** chạy socket server, **máy B** chạy client desktop. Hai máy có thể dùng chung một mạng hoặc ở hai mạng khác nhau. Bản dùng để demo là nhánh `develop` mới nhất: có chế độ trình diễn tự chạy (mục 4.1) và lệnh chuẩn bị máy chủ (mục 3). Lời dẫn và thứ tự trình bày trước giảng viên: [kich-ban-thuyet-trinh.md](kich-ban-thuyet-trinh.md).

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
git checkout develop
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
git checkout develop
python -m tkinter
```

Lệnh cuối mở một cửa sổ nhỏ nghĩa là Tkinter đã sẵn sàng; đóng cửa sổ đó lại. Client desktop chỉ dùng thư viện có sẵn của Python, nên máy B **không cần** `pip install`.

Máy đã clone từ trước (đang ở bản cũ, kể cả tag `v0.1.4-demo`) thì chỉ cần lấy bản mới, trên **cả hai máy**:

```powershell
git fetch origin
git checkout develop
git pull origin develop
```

Kiểm tra máy đã đúng bản mới (52 bước, có Phần 7). Máy A dùng `.\.venv\Scripts\python.exe` thay cho `python`:

```powershell
python scripts\kiem_tra_ban_demo.py
```

Mọi dòng phải là `[ĐẠT]`. Bảng lệnh kiểm tra từng bước và ý nghĩa từng mục nằm ở mục 2.3 của [kich-ban-thuyet-trinh.md](kich-ban-thuyet-trinh.md). Máy A sau khi `git pull` phải chạy lại `chuan_bi_demo.ps1 -Gui` để nạp lại CSDL.

---

## 2. Nối mạng hai máy: chọn một trong hai cách

Mục đích của bước này: máy B kết nối được tới địa chỉ IP, cổng 9000 của máy A.

- **Cách A, hotspot điện thoại:** dùng khi hai máy ngồi cạnh nhau, như lúc trình bày trên lớp. Đơn giản và nhanh nhất.
- **Cách B, Tailscale:** dùng khi hai máy ở hai nơi, như lúc diễn tập từ nhà.

| | Cách A: hotspot | Cách B: Tailscale |
|---|---|---|
| Cần cài thêm | Không | Tailscale trên cả hai máy |
| Địa chỉ máy A | IP Wi-Fi, ví dụ `172.20.10.2` | IP Tailscale `100.x.y.z`, giữ nguyên qua các lần |
| Tốc độ | Nhanh | Chậm hơn, nhất là khi qua máy trung gian (`relay`) |
| Lệnh trình diễn trên máy B | `--host <IP Wi-Fi máy A> --cham 2` | `--host 100.x.y.z --cho 60 --cham 2` |

### Cách A: chung một mạng bằng hotspot điện thoại (dùng khi trình bày)

Không dùng Wi-Fi của trường hay quán: mạng công cộng thường chặn các máy trong cùng mạng kết nối thẳng với nhau (*AP isolation*), dù cùng tên Wi-Fi.

1. **Bật hotspot trên một điện thoại:**
   - **iPhone:** Cài đặt → Điểm truy cập cá nhân → bật *Cho phép người khác kết nối*. Nếu có mục *Tối đa hóa tương thích*, bật mục đó để máy cũ thấy được mạng.
   - **Android:** Cài đặt → Kết nối → Điểm truy cập di động → bật.

   Điện thoại để gần hai máy và cắm sạc.
2. **Cho cả hai máy vào Wi-Fi của hotspot đó.** Khi Windows hỏi có cho máy khác thấy máy này không, chọn gì cũng được: luật mở cổng 9000 ở mục 1.1 dùng `-Profile Any`, áp cho cả mạng Public.
3. **Lấy IP Wi-Fi của máy A:** bật server (mục 3) và đọc dòng **"Địa chỉ kết nối"** ứng với card Wi-Fi. Có thể xem bằng `ipconfig`, ở mục **Wireless LAN adapter Wi-Fi**, dòng `IPv4 Address`.
   - Hotspot iPhone thường cấp `172.20.10.x`; Android thường cấp `192.168.43.x` hoặc `10.x.x.x`.
   - Bỏ qua các card ảo: `172.24.x.x` (vEthernet của WSL/Docker), `192.168.106.x`, `192.168.198.x` (VMware, VirtualBox).
   - Mỗi lần đổi mạng, IP máy A đổi theo, nên đọc lại trên console.
4. **Trên máy B:**
   ```powershell
   Test-NetConnection <IP Wi-Fi máy A> -Port 9000
   ```
   ```powershell
   python -m desktop.trinh_dien --host <IP Wi-Fi máy A> --cham 2
   ```

### Cách B: hai mạng khác nhau (Tailscale)

Khi khác mạng, địa chỉ `192.168.x.x` của máy A chỉ dùng được trong mạng của nó. Tailscale tạo một mạng LAN ảo giữa hai máy, mỗi máy một IP dạng `100.x.y.z`. Gói tin vẫn đi thẳng qua TCP socket từ client tới server, nên vẫn đúng yêu cầu không dùng HTTP. Tailscale chỉ là đường mạng, không xử lý gói tin. Bản miễn phí là đủ.

**B1. Cài Tailscale (cả hai máy).** Mở PowerShell **Run as administrator**, mỗi lần dán **một** lệnh:

```powershell
Test-Path "C:\Program Files\Tailscale\tailscale.exe"
```

Ra `True` là đã cài. Ra `False` thì tải và chạy bộ cài chính thức:

```powershell
Invoke-WebRequest https://pkgs.tailscale.com/stable/tailscale-setup-latest.exe -OutFile "$env:TEMP\tailscale-setup.exe"
```

```powershell
Start-Process "$env:TEMP\tailscale-setup.exe"
```

Trong bộ cài: đồng ý điều khoản, bấm **Install**, bấm **Yes** khi Windows hỏi quyền. Lệnh tải không in gì khi thành công. Nếu tải bằng lệnh không được, mở link trên bằng trình duyệt.

**B2. Đợi dịch vụ chạy, rồi đăng nhập (cả hai máy).** Ngay sau khi cài, dịch vụ cần vài giây để khởi động:

```powershell
Restart-Service Tailscale
```

Đợi 10 giây rồi đăng nhập:

```powershell
& "C:\Program Files\Tailscale\tailscale.exe" up
```

Lệnh in ra hoặc tự mở link `https://login.tailscale.com/a/...`; đăng nhập bằng Google, Microsoft hoặc GitHub. Cách khác: bấm biểu tượng Tailscale ở khay hệ thống, chọn **Log in**.

Cửa sổ PowerShell mở trước khi cài chưa nhận lệnh `tailscale`, nên tài liệu luôn gọi bằng đường dẫn đầy đủ. Kiểm tra:

```powershell
& "C:\Program Files\Tailscale\tailscale.exe" status
```

Danh sách có chính máy đó, kèm IP `100.x.y.z`, là đã vào mạng.

**B3. Máy A lấy IP Tailscale:**

```powershell
& "C:\Program Files\Tailscale\tailscale.exe" ip -4
```

Kết quả có dạng `100.x.y.z`. IP này giữ nguyên qua các lần bật máy, kể cả khi đăng nhập lại. Server cũng in IP này trong "Địa chỉ kết nối" nếu bật sau khi Tailscale đã chạy. Server bật trước vẫn nhận kết nối qua Tailscale, vì server lắng nghe `0.0.0.0`.

**B4. Hai máy dùng hai tài khoản khác nhau: máy A chia sẻ máy cho máy B.** Hai máy cùng một tài khoản thì bỏ qua bước này.

1. Trên máy A, mở `https://login.tailscale.com/admin/machines`.
2. Ở dòng của máy A, bấm **⋯** → **Share…** → **Copy share link**.
   - **Cẩn thận:** mục **Remove…** nằm ngay cạnh Share. Bấm nhầm Remove thì máy A bị đăng xuất (`tailscale status` ra `Logged out`). Khi đó đăng nhập lại như B2, rồi chia sẻ lại: link cũ mất hiệu lực.
3. Gửi link cho người dùng máy B. Người dùng máy B mở link bằng trình duyệt **đang đăng nhập đúng tài khoản Tailscale của máy B**, rồi bấm **Accept**.
4. Trên máy B, `tailscale status` phải có thêm dòng của máy A với IP `100.x.y.z`.

Chia sẻ là một chiều: máy B kết nối được tới máy A, đúng chiều demo cần. Cách khác là mời tài khoản B vào mạng của A (trang quản trị → **Users** → **Invite users**), nhưng khi đó B thấy mọi máy của A.

**B5. Trên máy B:**

```powershell
Test-NetConnection 100.x.y.z -Port 9000
```

```powershell
python -m desktop.trinh_dien --host 100.x.y.z --cho 60 --cham 2
```

`--cho 60` cho mỗi bước chờ server tới 60 giây, vì qua Tailscale chậm hơn; tham số này không làm demo chậm đi.

**Lưu ý với cách B:**
- **Chậm hơn cùng mạng:** mỗi gói tin mất thêm vài chục đến vài trăm mili giây. Nếu hai mạng không nối thẳng được, Tailscale chuyển tiếp qua máy trung gian, và `tailscale status` ghi `relay`. Luồng vẫn chạy đúng.
- **Wi-Fi trường chặn Tailscale:** cho máy đó dùng 4G hoặc hotspot.
- **Không muốn tạo tài khoản:** có thể dùng ZeroTier hoặc Radmin VPN, cùng ý tưởng mạng LAN ảo.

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
powershell -ExecutionPolicy Bypass -File scripts\chuan_bi_demo.ps1 -Gui
```

Lệnh này bật CSDL, đặt lại dữ liệu, nạp dữ liệu demo rồi bật socket server ngay trong cửa sổ đó.

**Nhật ký server được lưu ra file.** Mọi dòng trên console (kết nối, từng gói tin) được ghi thêm vào `logs\server-<ngày giờ>.log`, ví dụ `logs\server-20261214-142109.log`. Mỗi lần chạy một file riêng, không ghi đè lần trước, nên xem lại được sau buổi demo. Mỗi dòng trong file có cả ngày lẫn giờ, mã hóa UTF-8. Thư mục `logs` không đưa lên git.

Có thể thêm các tùy chọn sau:

- `-TrinhDien`: mở thêm cửa sổ trình diễn tự chạy cho máy A (mục 4.1).
- `-TrinhDien -MotMay`: một máy làm mọi vai trò.
- `-GiuDuLieu`: bỏ qua bước đặt lại dữ liệu.
- `-Gui`: mở thêm màn hình theo dõi server với 3 tab nhật ký: **Kết nối & yêu cầu** (access log), **Sự cố & CSDL** (error log), **Hoạt động người dùng** (audit log). Console và file log vẫn ghi như thường.

`-ExecutionPolicy Bypass` chỉ áp dụng cho lần chạy này, không đổi cài đặt của máy.

**Cách làm tay**, từng lệnh (cùng kết quả):

```powershell
docker compose up -d
& "C:\Program Files\Git\bin\bash.exe" scripts/reset_db.sh
.\.venv\Scripts\python.exe -m scripts.load_demo
.\.venv\Scripts\python.exe -m server.socket_app --gui --log-file logs\server.log
```

- `reset_db.sh` xóa và tạo lại CSDL, nạp cấu trúc bảng và dữ liệu gốc. Lệnh gọi `bash` của Git for Windows theo đường dẫn đầy đủ, để không nhầm sang `bash` của WSL. PowerShell hiện nhiều dòng `NOTICE: ... does not exist, skipping` màu đỏ: đó là thông báo bình thường của PostgreSQL. Dòng cuối `[THÀNH CÔNG] Đã reset và seed dữ liệu` là xong.
- `load_demo` tạo thêm hai tài khoản `nv_nhan2`, `nv_kiemke2` (đếm lại phải do người khác làm) và tồn mẫu trên kệ dãy A02.
- Server in IP, cổng, rồi chờ client. Giữ nguyên cửa sổ này trong suốt buổi demo. `--log-file` ghi thêm nhật ký vào file đó (ghi nối nếu file đã có); bỏ tham số này thì nhật ký chỉ hiện trên màn hình.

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
- **Phần 5** là trường hợp xấu của người dùng: sai mật khẩu đến khi khóa, tên lạ, admin xem nhật ký, mở khóa và xem Tổng quan.
- **Phần 6** là sự cố giao thức, mạng và CSDL: gói sai quyền/lệnh lạ/thiếu tham số, gói rác, client đứt mạng rồi kết nối lại, tắt rồi bật CSDL.
- **Phần 7** là ngoại lệ client-server và tệp ERP: gửi lệnh sau khi đăng xuất, kết nối tới địa chỉ không có server, hai máy cùng sửa một nhiệm vụ, hai máy cùng xử lý một hồ sơ duyệt, gửi lại tệp PO trùng, gửi tệp PO sai dữ liệu.

### 4.1. Trình diễn tự chạy

Chế độ trình diễn mở cửa sổ client desktop thật cùng một **bảng điều khiển** bên phải. Bảng liệt kê Phần 0 đến Phần 7. Mỗi bước, chương trình tự đăng nhập đúng tài khoản, bấm đúng nút và điền hộp thoại như người dùng, chậm vừa đủ để người xem theo kịp. Mọi thao tác vẫn đi qua socket server thật, nên console máy A ghi từng gói tin.

| Cách chạy | Máy A | Máy B |
|---|---|---|
| **Máy A chỉ chạy server, máy B làm mọi vai trò** (khuyên dùng khi thuyết trình) | `scripts\chuan_bi_demo.ps1 -Gui` rồi để yên cho xem màn hình theo dõi | `python -m desktop.trinh_dien --host <IP máy A> --cham 2` (cách B thêm `--cho 60`) |
| Mỗi máy một nhóm vai trò (cần hai người bấm) | `scripts\chuan_bi_demo.ps1 -Gui -TrinhDien` (trình diễn `--may A`) | `python -m desktop.trinh_dien --host <IP máy A> --may B --cham 2` |
| Chỉ có một máy | `scripts\chuan_bi_demo.ps1 -Gui -TrinhDien -MotMay` | Không dùng |

Cách điều khiển bảng:

- **Bước tiếp ▶** (hoặc phím F8) chạy bước đang tô vàng. Bước đã xong được đánh dấu ✓.
- **Tự chạy:** tự sang bước sau, nghỉ 1,5 giây giữa hai bước. Cả 52 bước chạy hết trong khoảng 7 phút ở tốc độ mặc định.
- **Tốc độ (`--cham`):** hệ số nhân mọi khoảng nghỉ, mặc định `1`. Ở mức `1`: gõ 0,035 giây mỗi ký tự, nút lõm 0,35 giây trước khi bấm, nghỉ 0,3–1 giây giữa các thao tác trong một bước. **Khi thuyết trình dùng `--cham 2`** (chậm gấp đôi, cả luồng tự chạy khoảng 11 phút, ước tính), để người xem kịp thấy chữ được gõ và nút được bấm.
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
| 4 | B | (màn đăng nhập) | Gõ tên không có `khach_la` | Giống hệt sai mật khẩu ("Còn 4 lần thử"), không lộ tài khoản có hay không | `LOGIN` → 401 |
| 5 | A | `admin` | **Dữ liệu nguồn**, tab *Nhật ký hệ thống* → lọc *Lỗi đăng nhập & khóa tài khoản* | Mỗi lần thất bại một dòng: giờ, tài khoản, IP, "lần sai thứ 1/5…5/5"; dòng *Khóa tài khoản* tô đỏ, người thao tác *Hệ thống*; một dòng `khach_la` | `AUDIT_LIST` |
| 6 | A | `admin` | Tab *Người dùng* → chọn `nv_kiemke` (đỏ, *Đã khóa*, sai mật khẩu 5) → *Mở khóa tài khoản* | *Đang hoạt động*, sai mật khẩu về 0; nhật ký thêm dòng *Sửa người dùng / mở khóa* | `USER_UPDATE` |
| 7 | A | `admin` | **Tổng quan** → *Làm mới* | Cùng số liệu như ban giám đốc; admin chỉ xem, các màn nghiệp vụ khác vẫn bị chặn | `DASH_TASKS`, `DASH_INVENTORY`, `DASH_ORDERS` |
| 8 | B | `nv_kiemke` | Đăng nhập bằng mật khẩu đúng | Vào được hệ thống | `LOGIN` |

Các lần đăng nhập thất bại được ghi bằng một giao dịch riêng nên vẫn còn dù gói trả lỗi; console máy A cũng ghi từng gói `LOGIN` kèm mã 401/403. Bước 1 báo tài khoản đã khóa: lần diễn tập trước khóa mà chưa mở, làm bước 6 trước rồi chạy lại.

#### Phần 6: Sự cố giao thức, mạng và CSDL (4 phút)

Cố tình gây sự cố thật để thấy server không sập, client nhận thông báo rõ ràng và mọi sự cố được ghi lại. Trên máy A, mở tab **Sự cố & CSDL** của màn hình theo dõi (`-Gui`) để chỉ cho người xem.

| # | Máy | Tài khoản | Thao tác | Thấy gì | Server ghi |
|---|---|---|---|---|---|
| 1 | A | `thukho` | Gửi 3 gói sai: `AUDIT_LIST` (chỉ admin), `XOA_TOAN_BO_KHO` (không có), `GRN_GET` thiếu `grn_id` | 403 `FORBIDDEN`, 404 `UNKNOWN_COMMAND`, 422 `VALIDATION_ERROR`; kết nối vẫn mở | 3 dòng màu cam ở tab *Kết nối & yêu cầu* |
| 2 | B | (chương trình lạ) | Mở kết nối mới tới cổng 9000, gửi 19 byte không phải JSON | `PROTOCOL_ERROR`, server đóng riêng kết nối đó; client đang dùng vẫn `PING` được | *Gói tin sai khuôn dạng* ở tab *Sự cố & CSDL* |
| 3 | B | | Cắt kết nối của client kiểu rút dây mạng (gửi RST) | Client báo *Mất kết nối*, về màn **Kết nối**, không văng | *Client ngắt kết nối đột ngột* (`ConnectionResetError`) |
| 4 | B | `nv_soan` | Bấm **Kết nối**, đăng nhập | Kết nối mới (cổng client mới), làm việc tiếp | Kết nối mới ở danh sách *Ai đang kết nối* |
| 5 | A | `thukho` | Máy A: `docker stop abest-wms-postgres`; client: **Tổng quan** → *Làm mới* | 503 `DB_UNAVAILABLE`, chữ đỏ "Máy chủ CSDL không phản hồi… dữ liệu không thay đổi"; server vẫn trả lời | Lỗi CSDL (`OperationalError`) kèm "chuyện gì xảy ra / nên làm gì" |
| 6 | A | `thukho` | Máy A: `docker start abest-wms-postgres`; client: *Làm mới* | Chạy bình thường, không cần khởi động lại server hay client | Hết lỗi; yêu cầu mới trả 200 |

- **Tắt/bật CSDL khi máy B chạy mọi bước:** máy B không điều khiển được Docker của máy A. Đến bước 5 và 6, bảng trình diễn hiện lệnh cần gõ; người trình bày gõ lệnh đó vào PowerShell máy A rồi bấm **Bước tiếp**. Chạy trình diễn trên máy A (`-TrinhDien`, một máy) thì bảng tự chạy lệnh.
- **Dữ liệu không mất:** CSDL nằm trong volume Docker `pgdata`; dừng rồi bật container chỉ làm gián đoạn vài giây.
- **Lỡ dừng giữa chừng mà CSDL còn tắt:** chạy `docker start abest-wms-postgres` trên máy A.

#### Phần 7: Ngoại lệ client-server và tệp ERP (4 phút)

Những ngoại lệ chỉ có ở ứng dụng client-server. Ở bước 4 và 5, "máy khác" là một kết nối socket thứ hai bảng trình diễn tự mở, đăng nhập cùng tài khoản (dữ liệu demo mỗi vai trò chỉ có một tài khoản).

| # | Máy | Tài khoản | Thao tác | Thấy gì | Server ghi |
|---|---|---|---|---|---|
| 1 | B | (đăng xuất) | Đăng xuất, rồi gửi `TASK_LIST`, `INV_BALANCES` trên kết nối cũ | 401 `AUTH_REQUIRED`: phiên gắn với kết nối đã hết, kết nối TCP vẫn mở | 2 dòng `[chưa đăng nhập]` → 401 |
| 2 | B | | **Ngắt kết nối**, gõ `127.0.0.1` và một cổng không có server, bấm **Kết nối** | "Không kết nối được …: máy đích từ chối kết nối, server chưa chạy hoặc sai cổng"; vẫn ở màn **Kết nối** | (không có gì: gói không tới server) |
| 3 | B | `nv_soan` | Gõ lại địa chỉ đúng (lấy từ lần kết nối thành công gần nhất), **Kết nối**, đăng nhập | Kết nối lại bình thường | Kết nối mới |
| 4 | A | `thukho` | Tạo nhiệm vụ thử; máy khác đổi ưu tiên thành Khẩn trước; máy này đổi thành Cao với phiên bản cũ | 409 `VERSION_CONFLICT`; tải lại (`TASK_GET`) rồi đổi thì được; nhiệm vụ thử bị hủy | `TASK_PRIORITY` → 409, rồi 200 |
| 5 | A | `quanly` | Thủ kho (máy khác) đề xuất giảm 1 đơn vị tồn; quanly mở hồ sơ ở màn **Phê duyệt**; máy khác từ chối trước; máy này bấm **Duyệt** | Hộp thoại báo 409 `VERSION_CONFLICT`; *Làm mới* thì hồ sơ rời hàng chờ; tồn không đổi | `APPROVAL_REJECT` 200 (máy khác), `APPROVAL_APPROVE` 409 |
| 6 | A | `admin` | **Tích hợp ERP**: gửi lại `po-demo-001.json` | `INBOUND_PO_DUPLICATE: Số PO PO-DEMO-001 đã tồn tại` | `ERP_PUSH_PO` + file → 422 |
| 7 | A | `admin` | **Tích hợp ERP**: gửi `docs/demo/socket/po-loi-du-lieu.json` | 422 `VALIDATION_ERROR` kèm 4 dòng: thiếu `warehouse_code`, `qty_ordered` phải lớn hơn 0, dòng 2 thiếu đơn vị tính và số lượng | `ERP_PUSH_PO` + file → 422 |

- **Dữ liệu demo sau phần 7:** một nhiệm vụ thử ở trạng thái đã hủy và một đề xuất điều chỉnh tồn bị từ chối; tồn kho không đổi.
- **Bước 5 báo không tạo được đề xuất:** thủ kho đang có một đề xuất chờ duyệt cho mọi dòng tồn (mỗi vị trí, SKU, lô chỉ được một đề xuất chờ). Xử lý hồ sơ đó ở màn **Phê duyệt** rồi chạy lại bước.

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
| `tailscale : The term 'tailscale' is not recognized` | Cửa sổ PowerShell mở trước khi cài Tailscale | Gọi bằng đường dẫn đầy đủ `& "C:\Program Files\Tailscale\tailscale.exe" …`, hoặc mở cửa sổ mới |
| `failed to connect to local tailscaled … 503 … no backend` | Dịch vụ Tailscale vừa cài, chưa khởi động xong | `Restart-Service Tailscale`, đợi 10 giây; vẫn lỗi thì khởi động lại máy |
| `tailscale status` ra `Logged out` | Chưa đăng nhập, hoặc máy bị **Remove** trên trang Machines | Đăng nhập lại (cách B, bước B2); nếu đã chia sẻ cho máy B thì chia sẻ lại |
| Máy B không thấy máy A trong `tailscale status` | Chưa Accept link chia sẻ, hoặc Accept bằng tài khoản khác | Mở lại link bằng đúng tài khoản Tailscale của máy B |
| Dấu nhắc PowerShell đổi thành `>>` | Lệnh dán bị thiếu hoặc bị ngắt dòng | Bấm Ctrl+C, dán lại đúng một lệnh |
| `cd : Cannot find path …` hoặc `No module named desktop` | Không đứng ở thư mục gốc của code | `cd` vào thư mục chứa `desktop`, `netproto`, `server`; kiểm tra bằng `Test-Path desktop\trinh_dien.py` |
