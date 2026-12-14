# ABEST WMS - Hệ thống Quản lý Kho Hàng

[![CI Pipeline](https://github.com/binhdoan0201/abest-wms/actions/workflows/ci.yml/badge.svg)](https://github.com/binhdoan0201/abest-wms/actions/workflows/ci.yml)

ABEST WMS (Warehouse Management System) là **ứng dụng client–server đứng riêng** quản lý kho vật tư, thiết bị: nhập kho, cất hàng, xuất kho, kiểm kê, tồn kho đa vị trí, phân quyền theo vai trò, điều phối công việc và phê duyệt chênh lệch nhiều cấp.

Server và client trao đổi **gói tin trực tiếp qua TCP socket**. Server mở socket trên IP và cổng của máy, in ra các địa chỉ đó, chấp nhận kết nối từ client. Mỗi gói nhận được (chuỗi JSON hoặc tệp) được xử lý rồi trả gói kết quả về đúng kết nối. Ứng dụng **không dùng HTTP, HTTPS, API web hay microservice**.

```
 Client desktop (Tkinter)  ─┐
 Client desktop (Tkinter)  ─┼── TCP socket ──►  Socket server ──► tầng nghiệp vụ ──► PostgreSQL 16
 Client dòng lệnh          ─┘   (gói tin)      (mỗi kết nối một luồng)
```

---

## Nhóm và phân công

| Thành viên | GitHub | Module phụ trách | Nhánh làm việc |
| :--- | :--- | :--- | :--- |
| **Đoàn Duy Bình (Leader)** | `@binhdoan0201` | `core`, `auth`, `inventory`, `integrations`, `master_data`, `dashboard`, socket server, client desktop | `feature/core-auth`, `feature/inventory`, `feature/integrations-mock`, `feature/master-data`, `feature/dashboard` |
| **Mai Hữu Phước** | `@HuuPhuoc1235` | `inbound`, `cycle_count` | `feature/inbound`, `feature/cycle-count` |
| **Hồ Quốc Cường** | `@quoccuong1108` | `outbound` | `feature/outbound` |
| **Nguyễn Đức Hiếu** | `@hieunguyen201104` | `tasks`, `approvals` | `feature/tasks`, `feature/approvals` |

Chi tiết bảng phân công từng mã việc và ràng buộc phụ thuộc: [docs/PHAN_CONG.md](docs/PHAN_CONG.md).

---

## 1. Yêu cầu hệ thống

- **Hệ điều hành:** Windows, Linux hoặc macOS.
- **Python:** 3.11 trở lên (khuyến nghị 3.12). Client desktop dùng Tkinter có sẵn trong bản Python cài từ python.org.
- **Docker Desktop:** chạy CSDL PostgreSQL 16 (chỉ cần trên máy chủ).
- **Git**; **GitHub CLI (`gh`)** nếu tham gia phát triển.

---

## 2. Cài đặt

```bash
git clone https://github.com/binhdoan0201/abest-wms.git
cd abest-wms
git checkout develop

cp .env.example .env          # Windows cmd.exe: copy .env.example .env

make install                  # Windows: .\make.bat install
```

Không có `make` thì cài thủ công:

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # Linux/macOS: source .venv/bin/activate
pip install --upgrade pip
pip install -r server/requirements.txt
pip install -r client/requirements.txt
```

---

## 3. Chạy ứng dụng

### 3.1. CSDL PostgreSQL (máy chủ)

```bash
docker compose up -d
make db-reset                 # Windows: .\make.bat db-reset   (hoặc: bash scripts/reset_db.sh)

# Dữ liệu thêm cho buổi demo (sau reset; không dùng trong CI):
python -m scripts.load_demo
# -> tài khoản nv_nhan2, nv_kiemke2 (đếm lại phải khác người), tồn mẫu trên kệ dãy A02
```

### 3.2. Socket server (máy chủ)

```bash
python -m server.socket_app                 # lắng nghe 0.0.0.0:9000
python -m server.socket_app --port 9100     # đổi cổng (hoặc SOCKET_PORT trong .env)
python -m server.socket_app --gui           # kèm màn hình theo dõi 3 tab nhật ký
# hoặc: make run-socket / make run-socket-gui
```

Khi khởi động, server kiểm tra CSDL rồi in socket đang lắng nghe, **mọi địa chỉ IPv4 của máy** (client trong mạng LAN dùng một trong các địa chỉ này), CSDL đang dùng và số lệnh hỗ trợ. Sau đó mỗi kết nối, mỗi gói tin được ghi một dòng:

```
ABEST WMS - Socket Server (TCP, không dùng HTTP)
  Socket lắng nghe : 0.0.0.0:9000
  Địa chỉ kết nối  : 192.168.1.3:9000 (client trong mạng LAN)
  Địa chỉ kết nối  : 127.0.0.1:9000 (chỉ máy này)
  Số lệnh hỗ trợ   : 92 (gửi HELP để xem)
[+] Kết nối #1 từ 192.168.1.20:62302 (đang mở: 1)
    #1 ← LOGIN         94 B [admin] → 200 OK, 762 B, 320 ms
    #1 ← ERP_PUSH_SO  348 B + file so-demo-001.json (254 B) [admin] → 201 OK, 1.3 KB, 54 ms
```

**Màn hình theo dõi** (`python -m server.socket_app --gui` hoặc `make run-socket-gui`): console vẫn in như trên, kèm một cửa sổ Tkinter có thanh trạng thái (địa chỉ cho client, CSDL, thời gian chạy), 4 ô số liệu, danh sách client đang kết nối và 3 tab nhật ký:

| Tab | Loại log | Nội dung |
|---|---|---|
| Kết nối & yêu cầu | access log | client kết nối/ngắt, từng lệnh với người dùng, kết quả, thời gian; bấm một dòng xem gói gửi/nhận (mật khẩu, token đã che) |
| Sự cố & CSDL | error log | lỗi 500, lỗi CSDL, lệnh chậm (>1 giây), gói sai khuôn dạng, client ngắt đột ngột; mỗi sự cố có "chuyện gì xảy ra", "nên làm gì" và traceback |
| Hoạt động người dùng | audit log | các thao tác đã ghi vào `audit_logs` và đã commit: ai, làm gì, trên đối tượng nào, dữ liệu cũ → mới |

Mỗi tab có ô tìm, nút lọc, nút "Dừng cuộn" để đọc khi log chạy nhanh; nút "Xuất log ra file" lưu cả 3 tab. Trên Linux cần gói `python3-tk`.

### 3.3. Client desktop (máy client)

```bash
python -m desktop                                  # nhập IP, cổng trên cửa sổ
python -m desktop --host 192.168.1.3 --port 9000   # điền sẵn IP, cổng
# hoặc: make run-desktop
```

Nhập IP và cổng của server, bấm **Kết nối**, rồi đăng nhập (bấm tên tài khoản demo để điền sẵn). Menu hiện theo quyền của vai trò. Khung **Nhật ký gói tin** phía dưới ghi mọi gói gửi và nhận; chọn một dòng để xem nguyên văn gói tin (mật khẩu, token đã được che).

Trình diễn luồng demo tự chạy trên client desktop (tự đăng nhập từng vai trò, bấm nút, điền hộp thoại): `python -m desktop.trinh_dien`; chuẩn bị máy chủ bằng một lệnh: `powershell -ExecutionPolicy Bypass -File scripts\chuan_bi_demo.ps1`. Xem [docs/demo/huong-dan-demo-hai-may.md](docs/demo/huong-dan-demo-hai-may.md#4-luồng-demo-khoảng-15-phút).

Client dòng lệnh để thử nhanh: `python -m scripts.socket_client --host 192.168.1.3 --port 9000` (hoặc `make run-socket-client`).

### 3.4. Hai máy trong mạng LAN

Trên máy chủ, mở cổng 9000 cho Windows Firewall (PowerShell chạy quyền Administrator):

```powershell
New-NetFirewallRule -DisplayName "ABEST WMS socket 9000" -Direction Inbound -Protocol TCP -LocalPort 9000 -Action Allow
```

Máy client chỉ cần mã nguồn và Python (không cần Docker hay CSDL): chạy `python -m desktop`, nhập địa chỉ LAN mà server in ra.

Hai máy ở hai mạng khác nhau, cài đặt từng bước và luồng demo theo từng máy: xem [docs/demo/huong-dan-demo-hai-may.md](docs/demo/huong-dan-demo-hai-may.md).

---

## 4. Tài khoản demo

Cả 9 tài khoản dùng mật khẩu **`Demo@123456`**.

| Username | Vai trò | Họ và tên | Màn đầu tiên | Menu trên client desktop |
| :--- | :--- | :--- | :--- | :--- |
| `nv_nhan` | `nv-nhan` | Trần Văn Nhận | Nhập kho | Tồn kho, Nhập kho, Nhiệm vụ |
| `nv_cat` | `nv-cat` | Lê Văn Cất | Nhập kho (tab Cất hàng) | Tồn kho, Nhập kho, Nhiệm vụ |
| `nv_soan` | `nv-soan` | Phạm Văn Soạn | Xuất kho (Soạn hàng của tôi) | Tồn kho, Xuất kho, Nhiệm vụ |
| `nv_dongoi` | `nv-dongoi` | Hoàng Thị Gói | Xuất kho | Tồn kho, Xuất kho, Nhiệm vụ |
| `nv_kiemke` | `nv-kiemke` | Võ Văn Kê | Kiểm kê | Nhiệm vụ, Kiểm kê |
| `thukho` | `thukho` | Đỗ Thủ Kho | Phê duyệt | Tổng quan, Tồn kho, Nhập kho, Xuất kho, Nhiệm vụ, Kiểm kê, Phê duyệt, Tích hợp ERP |
| `quanly` | `quanly` | Nguyễn Văn Quản Lý | Tổng quan | Như `thukho` |
| `bgd` | `bgd` | Phan Giám Đốc | Tổng quan | Tổng quan, Tồn kho, Phê duyệt |
| `admin` | `admin` | Quản Trị Viên Hệ Thống | Dữ liệu nguồn | Dữ liệu nguồn, Tích hợp ERP |

Luồng chính trên client desktop (ERP gửi đơn mua → nhận hàng đếm mù → duyệt lệch → nhập tồn → cất hàng → ERP gửi đơn xuất → cấp phát → soạn → đóng gói → xuất kho → kiểm kê): xem bảng các bước theo vai trò ở [docs/socket/client-desktop.md](docs/socket/client-desktop.md). Tệp chứng từ mẫu để gửi ở màn Tích hợp ERP: `docs/demo/socket/po-demo-001.json`, `so-demo-001.json`.

---

## 5. Tài liệu

| Tài liệu | Nội dung |
| :--- | :--- |
| [docs/socket/giao-thuc-socket.md](docs/socket/giao-thuc-socket.md) | Giao thức gói tin TCP (khuôn gói, gói chuỗi, gói tệp, gói kết quả), mã lỗi tầng socket, mô đun server, bảng 92 lệnh |
| [docs/socket/client-desktop.md](docs/socket/client-desktop.md) | Client desktop: màn hình, thao tác luồng chính, mô đun, kiểm thử, ảnh màn hình |
| [docs/demo/huong-dan-demo-hai-may.md](docs/demo/huong-dan-demo-hai-may.md) | Chạy demo trên hai máy (cùng mạng hoặc khác mạng qua Tailscale) và luồng demo theo từng máy, từng tài khoản |
| [docs/spec/dac-ta-du-an.md](docs/spec/dac-ta-du-an.md) | Đặc tả dự án: nghiệp vụ, phân quyền RBAC, kịch bản demo |
| `docs/api/<phân hệ>.md` | Đặc tả dữ liệu của từng lệnh nghiệp vụ (trường của `data.body`, mã lỗi nghiệp vụ) |
| [docs/adr/0001-cong-nghe.md](docs/adr/0001-cong-nghe.md) | Quyết định công nghệ |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Quy trình Git và đóng góp |

---

## 6. Kiểm thử và CI

```bash
make ci          # Lint + Typecheck + DB Tests + Pytest (Windows: .\make.bat ci)
```

1. `make lint`: Black và Ruff (`black --check .`, `ruff check .`).
2. `make typecheck`: MyPy (`mypy server client scripts netproto common desktop`).
3. `make db-test`: kiểm thử CSDL bằng `scripts/run_db_tests.sh` (CSDL tạm, smoke test, chạy patch lần 2, test seed).
4. `make test` (hoặc `bash scripts/test_local.sh`): toàn bộ Pytest trên CSDL riêng `abest_wms_test`, được dựng lại từ schema và seed trước mỗi lần chạy. Không chạy `pytest` thẳng trên CSDL demo `abest_wms`, vì test tạo rồi xóa phiếu, nhiệm vụ, người dùng.

Các test của phần client–server:

- `server/tests/unit/test_socket_protocol.py`: khuôn gói tin, gói tệp, gói bị chia nhỏ hoặc dính liền, gói sai khuôn dạng.
- `server/tests/integration/test_socket_server.py`: phiên gắn với kết nối, phân quyền, mã lỗi, nhiều client cùng lúc; socket server không nạp FastAPI.
- `server/tests/integration/test_socket_parity.py`: với 9 vai trò, mọi lệnh đọc trả cùng kết quả như tầng nghiệp vụ dùng chung.
- `server/tests/e2e/test_demo_flow_socket.py`: kịch bản demo đầu cuối chỉ qua socket, mỗi vai trò một client.
- `server/tests/integration/test_desktop_client.py`, `test_desktop_main_flow.py`: mở mọi màn hình của 9 vai trò, chạy trọn luồng chính trên cửa sổ Tkinter thật. Hai test này tự bỏ qua trên máy không có màn hình (CI Linux).

CI trên GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) chạy cùng chuỗi trên với PostgreSQL 16 cho mọi Pull Request và mọi lần đẩy lên `develop`, `main`. Pull Request chỉ được gộp khi CI xanh và có ít nhất một người khác duyệt.

---

## 7. Bắt đầu cho thành viên

1. Cài đặt theo mục 2, dựng CSDL theo mục 3.1.
2. Chuyển sang nhánh được phân công, ví dụ `git checkout feature/inbound`.
3. Đọc lệnh socket của phân hệ mình ở [docs/socket/giao-thuc-socket.md](docs/socket/giao-thuc-socket.md) mục 6 và dữ liệu của lệnh ở `docs/api/<phân hệ>.md`. Nghiệp vụ nằm ở `server/app/modules/<phân hệ>/`; lệnh socket ở `server/socket_app/handlers/<phân hệ>.py`; màn hình ở `desktop/screens/`.
4. Chạy `make ci` trước khi mở Pull Request vào `develop`.

---

## 8. Bản web dùng khi phát triển

Kho mã còn giữ bản web (server FastAPI ở `server/app/main.py`, giao diện HTMX ở `client/`) mà nhóm dùng trong giai đoạn đầu để phát triển và kiểm thử nghiệp vụ. Bản này **không phải ứng dụng trình bày**: ứng dụng nộp là socket server và client desktop ở mục 3. Socket server không nạp thành phần web nào; test `test_socket_server_does_not_load_fastapi` kiểm điều này.

```bash
make run-server   # uvicorn server.app.main:app --port 8000 (chỉ khi phát triển)
make run-client   # uvicorn client.app.main:app --port 3000 (chỉ khi phát triển)
```
