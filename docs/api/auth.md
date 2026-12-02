# Hợp đồng API Module: Xác thực & Phân quyền (Auth)

- **Chủ module:** Thành viên A
- **Nhánh phụ trách:** `feature/core-auth`
- **Mã module:** M0 (`core` + `auth`)

---

## Kiểm tra tài khoản ở mỗi request

Mọi endpoint cần token đọc lại trạng thái, vai trò, kho của người dùng từ CSDL, không tin claim trong token:

- Tài khoản không còn `ACTIVE` (khóa, ngừng dùng) → `401 AUTH_ACCOUNT_LOCKED` ngay với token đã cấp. Client
  nhận `401` thì xóa phiên và đưa về trang đăng nhập. Đăng nhập bằng mật khẩu khi tài khoản bị khóa vẫn trả `403`.
- Admin đổi vai trò, kho thì quyền và phạm vi kho đổi ngay ở request kế tiếp, không chờ token hết hạn.

## Danh mục Endpoint

### 1. POST /api/v1/auth/login
- **Mục đích:** Xác thực danh tính người dùng bằng tên tài khoản và mật khẩu, trả về JWT access token.
- **Vai trò:** Công khai (không yêu cầu token).
- **Request body:** `username` (chuỗi), `password` (chuỗi).
- **Phản hồi 200:** `access_token`, `token_type`, `user` (thông tin người dùng và vai trò).
- **Lỗi:** AUTH_INVALID_CREDENTIALS 401, ACCOUNT_LOCKED 403, VALIDATION_ERROR 422.

### 2. GET /api/v1/auth/me
- **Mục đích:** Lấy thông tin tài khoản đang đăng nhập, thông tin vai trò, kho công tác và danh sách mã quyền.
- **Vai trò:** Mọi vai trò đã đăng nhập hợp lệ.
- **Phản hồi 200:** `user_id`, `username`, `full_name`, `role_code`, `warehouse_id`, `permissions`.
- **Lỗi:** AUTH_REQUIRED 401, AUTH_INVALID_TOKEN 401.

### 3. POST /api/v1/auth/refresh
- **Mục đích:** Làm mới phiên (A-03): đổi token còn hạn lấy token mới 8 giờ. Vai trò, kho được đọc lại từ CSDL.
- **Vai trò:** Mọi vai trò đã đăng nhập (gửi token hiện tại ở header `Authorization`).
- **Phản hồi 200:** `access_token`, `token_type`, `expires_in_hours`.
- **Lỗi:** AUTH_REQUIRED 401, AUTH_INVALID_TOKEN 401, AUTH_TOKEN_EXPIRED 401 (hết hạn thì phải đăng nhập lại), AUTH_ACCOUNT_LOCKED 401 (tài khoản bị khóa sau khi đăng nhập).
- **Client web:** middleware tự gọi khi token còn dưới 1 giờ và ghi cookie mới, người dùng không phải đăng nhập lại giữa ca.

### 4. POST /api/v1/auth/change-password
- **Mục đích:** Đổi mật khẩu cá nhân (bắt buộc khi đăng nhập lần đầu nếu cờ `must_change_password` bật).
- **Vai trò:** Mọi vai trò đã đăng nhập.
- **Request body:** `old_password` (chuỗi), `new_password` (chuỗi).
- **Phản hồi 200:** Cập nhật mật khẩu thành công.
- **Lỗi:** AUTH_INVALID_CREDENTIALS 401, VALIDATION_ERROR 422.
