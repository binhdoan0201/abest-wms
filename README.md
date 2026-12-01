# ABEST WMS - Hệ thống Quản lý Kho Hàng

[![CI Pipeline](https://github.com/binhdoan0201/abest-wms/actions/workflows/ci.yml/badge.svg)](https://github.com/binhdoan0201/abest-wms/actions/workflows/ci.yml)

ABEST WMS (Warehouse Management System) là hệ thống quản lý kho được xây dựng trên kiến trúc Client–Server kết hợp MVC, đáp ứng các tiêu chuẩn nghiệp vụ kho bãi hiện đại (Inbound, Outbound, Tồn kho đa vị trí, Phân quyền RBAC, Quản lý công việc và Luồng phê duyệt đa cấp).

---

## Nhóm và phân công

| Thành viên | GitHub | Module phụ trách | Nhánh làm việc |
| :--- | :--- | :--- | :--- |
| **Đoàn Duy Bình (Leader)** | `@binhdoan0201` | `core`, `auth`, `inventory`, `integrations`, `master_data`, `dashboard` | `feature/core-auth`, `feature/inventory`, `feature/integrations-mock`, `feature/master-data`, `feature/dashboard` |
| **Mai Hữu Phước** | `@HuuPhuoc1235` | `inbound`, `cycle_count` | `feature/inbound`, `feature/cycle-count` |
| **Hồ Quốc Cường** | `@quoccuong1108` | `outbound` | `feature/outbound` |
| **Nguyễn Đức Hiếu** | `@hieunguyen201104` | `tasks`, `approvals` | `feature/tasks`, `feature/approvals` |

Chi tiết đầy đủ bảng phân công từng mã việc và ràng buộc phụ thuộc xem tại [docs/PHAN_CONG.md](docs/PHAN_CONG.md).

---

## Bắt đầu nhanh cho thành viên

Quy trình thiết lập môi trường và bắt đầu phát triển cho thành viên nhóm:

1. **Clone kho lưu trữ và chuyển nhánh develop:**
   ```bash
   git clone https://github.com/binhdoan0201/abest-wms.git
   cd abest-wms
   git checkout develop
   ```

2. **Sao chép cấu hình môi trường:**
   ```bash
   cp .env.example .env
   ```

3. **Cài đặt môi trường ảo và thư viện:**
   ```bash
   make install
   # Trên Windows: .\make.bat install
   ```

4. **Khởi động CSDL PostgreSQL và nạp dữ liệu mẫu:**
   ```bash
   docker compose up -d
   make db-reset
   # Trên Windows: .\make.bat db-reset
   ```

5. **Chuyển sang nhánh tính năng được phân công:**
   ```bash
   # Lấy nhánh từ remote và bắt đầu làm việc (ví dụ nhánh inbound):
   git checkout feature/inbound
   ```

6. **Đọc tài liệu hợp đồng API và kiểm tra chất lượng mã nguồn:**
   - Xem hợp đồng API của module tại thư mục `docs/api/`:
     - Phước: [docs/api/inbound.md](docs/api/inbound.md), [docs/api/cycle_count.md](docs/api/cycle_count.md)
     - Cường: [docs/api/outbound.md](docs/api/outbound.md)
     - Hiếu: [docs/api/tasks.md](docs/api/tasks.md), [docs/api/approvals.md](docs/api/approvals.md)
     - Bình: [docs/api/auth.md](docs/api/auth.md), [docs/api/inventory.md](docs/api/inventory.md), [docs/api/master_data.md](docs/api/master_data.md), [docs/api/dashboard.md](docs/api/dashboard.md), [docs/api/integrations.md](docs/api/integrations.md)
   - Kiểm tra mã nguồn trước khi mở PR:
     ```bash
     make ci
     # Trên Windows: .\make.bat ci
     ```

---

## 1. Yêu cầu hệ thống
- **Hệ điều hành:** Linux, macOS, hoặc Windows
- **Python:** Phiên bản 3.11 trở lên (khuyến nghị 3.12)
- **Docker & Docker Desktop:** Để chạy CSDL PostgreSQL 16
- **Git** và **GitHub CLI (`gh`)**

---

## 2. Hướng dẫn cài đặt

### Bước 1: Clone kho lưu trữ và chuyển nhánh
```bash
git clone https://github.com/binhdoan0201/abest-wms.git
cd abest-wms
git checkout develop
```

### Bước 2: Khởi tạo môi trường ảo và cài đặt thư viện
```bash
# Cách 1: Dùng Makefile
# Trên Linux/macOS:
make install
# Trên Windows (PowerShell / Command Prompt):
.\make.bat install

# Cách 2: Thủ công qua Python
python -m venv .venv

# Kích hoạt môi trường:
# Trên Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Trên Linux/macOS:
source .venv/bin/activate

# Cài đặt dependencies:
pip install --upgrade pip
pip install -r server/requirements.txt
pip install -r client/requirements.txt
```

### Bước 3: Cấu hình biến môi trường
```bash
# Trên Linux/macOS hoặc PowerShell:
cp .env.example .env
# Trên Windows Command Prompt (cmd.exe):
copy .env.example .env
# Chỉnh sửa .env nếu cần thay đổi thông tin kết nối CSDL
```

---

## 3. Khởi chạy CSDL và Hệ thống

### 3.1. Chạy CSDL PostgreSQL (Docker Compose)
```bash
docker compose up -d

# Nạp schema, patch và dữ liệu mẫu:
# Trên Linux/macOS:
make db-reset
# Trên Windows:
.\make.bat db-reset
# (hoặc: bash scripts/reset_db.sh)

# Nạp thêm dữ liệu cho buổi demo (sau reset; không dùng trong CI):
python -m scripts.load_demo
# -> tài khoản nv_nhan2 (đếm lại GRN phải khác người), tồn mẫu trên kệ dãy A02
#    (lô cận date, lô hết hạn, hàng không lô). Kịch bản: docs/demo/kich-ban-demo.md

# Chạy bài kiểm thử CSDL:
# Trên Linux/macOS:
make db-test
# Trên Windows:
.\make.bat db-test
# (hoặc: bash scripts/run_db_tests.sh)
```

### 3.2. Chạy Server Backend (FastAPI API)
```bash
# Bằng Makefile:
make run-server

# Hoặc bằng lệnh trực tiếp:
uvicorn server.app.main:app --host 0.0.0.0 --port 8000 --reload
```
- API Docs (Swagger UI): `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

### 3.3. Chạy Client Frontend (FastAPI + Jinja2 + HTMX)
```bash
# Bằng Makefile:
make run-client

# Hoặc bằng lệnh trực tiếp:
uvicorn client.app.main:app --host 0.0.0.0 --port 3000 --reload
```
- Truy cập giao diện: `http://localhost:3000`

---

## 4. Tài khoản người dùng Demo (Mục 5 Đặc tả)

Toàn bộ 9 tài khoản demo sử dụng mật khẩu mặc định: **`Demo@123456`**

| Username | Vai trò (`role_code`) | Họ và tên | Khâu làm việc (`primary_stage`) | Kênh truy cập |
| :--- | :--- | :--- | :--- | :--- |
| `nv_nhan` | `nv-nhan` | Trần Văn Nhận | `NHAN_HANG` | Mobile |
| `nv_cat` | `nv-cat` | Lê Văn Cất | `CAT_HANG` | Mobile |
| `nv_soan` | `nv-soan` | Phạm Văn Soạn | `SOAN_HANG` | Mobile |
| `nv_dongoi` | `nv-dongoi` | Hoàng Thị Gói | `DONG_GOI_XUAT` | Mobile |
| `nv_kiemke` | `nv-kiemke` | Võ Văn Kê | `KIEM_KE` | Mobile |
| `thukho` | `thukho` | Đỗ Thủ Kho | `QUAN_LY_CHUNG` | Mobile + Web |
| `quanly` | `quanly` | Nguyễn Văn Quản Lý | `QUAN_LY_CHUNG` | Mobile + Web |
| `bgd` | `bgd` | Phan Giám Đốc | `QUAN_LY_CHUNG` | Web |
| `admin` | `admin` | Quản Trị Viên Hệ Thống | `QUAN_LY_CHUNG` | Web |

---

## 5. Chạy kiểm thử và Tích hợp liên tục (CI)

### 5.1. Chạy CI tại môi trường cục bộ (Local CI)
Lệnh `make ci` (hoặc `.\make.bat ci` trên Windows) thực thi trọn vẹn chuỗi kiểm tra tiêu chuẩn trước khi tạo Pull Request:
```bash
# Chạy trọn gói kiểm tra CI cục bộ (Lint + Typecheck + DB Tests + Pytest)
make ci
```
Quy trình thực hiện tuần tự:
1. `make lint`: Kiểm tra định dạng chuẩn với Black và Ruff (`black --check .`, `ruff check .`).
2. `make typecheck`: Kiểm tra kiểu tĩnh với MyPy (`mypy server client scripts`).
3. `make db-test` (hoặc `.\make.bat db-test` trên Windows): Kiểm thử CSDL với script `scripts/run_db_tests.sh` (CSDL tạm, smoke test, idempotent patch lần 2, test seed).
4. `make test` (hoặc `bash scripts/test_local.sh`): Chạy toàn bộ Pytest (đơn vị, tích hợp, kiến trúc AST) trên CSDL riêng `abest_wms_test`, được reset từ schema + seed trước mỗi lần chạy. Không chạy `pytest` thẳng trên CSDL demo `abest_wms`: test tạo và xóa phiếu, nhiệm vụ, người dùng nên dữ liệu trên app đang mở sẽ lúc hiện lúc mất.

Bạn cũng có thể chạy riêng lẻ từng bước:
```bash
make lint       # Định dạng mã nguồn
make typecheck  # Kiểu tĩnh MyPy
make db-test    # Kiểm thử CSDL (Windows: .\make.bat db-test)
make test       # Kiểm thử Pytest trên CSDL abest_wms_test
```

### 5.2. Pipeline Tích hợp liên tục trên GitHub Actions
Pipeline CI được thiết lập tại [.github/workflows/ci.yml](.github/workflows/ci.yml) và tự động kích hoạt mỗi khi:
- Có Pull Request mở vào nhánh `develop` hoặc `main`.
- Có commit mới được đẩy (push) lên nhánh `develop` hoặc `main`.

**Các bước thực thi trên GitHub Actions:**
1. Khởi tạo service container **PostgreSQL 16**.
2. Kiểm tra định dạng (Black) và lint mã nguồn (Ruff).
3. Kiểm tra kiểu tĩnh (MyPy).
4. Khởi tạo, nạp schema và seed dữ liệu CSDL (`scripts/reset_db.sh`).
5. Chạy toàn bộ các bài kiểm thử CSDL (`scripts/run_db_tests.sh`).
6. Chạy bộ kiểm thử tự động toàn diện Pytest (unit, integration, AST layering, OpenAPI contract, table coverage).

**Cách xem kết quả CI trên GitHub:**
1. Truy cập tab **Actions** tại kho lưu trữ GitHub: `https://github.com/binhdoan0201/abest-wms/actions`.
2. Chọn workflow run tương ứng với nhánh hoặc Pull Request cần theo dõi.
3. Khi tất cả các bước hiển thị dấu tích xanh (green checkmark), Pull Request đủ điều kiện để được xem xét nghiệm thu và merge.

---

## 6. Quy ước và Tài liệu tham chiếu

Tất cả các thành viên tham gia phát triển dự án bắt buộc phải đọc và tuân thủ các tài liệu đặc tả:
- **Đặc tả dự án:** [docs/spec/dac-ta-du-an.md](docs/spec/dac-ta-du-an.md) (Kiến trúc, cấu trúc thư mục, quy cách đặt tên, phân quyền RBAC và kịch bản demo).
- **Chuẩn công nghệ và Hợp đồng API:** [docs/spec/chuan-api-cong-nghe.md](docs/spec/chuan-api-cong-nghe.md) (Quy ước endpoint, envelope, mã lỗi chung và danh mục API).
- **Quyết định kiến trúc (ADR):** [docs/adr/0001-cong-nghe.md](docs/adr/0001-cong-nghe.md).
- **Quy trình Git & Đóng góp:** [CONTRIBUTING.md](CONTRIBUTING.md).
