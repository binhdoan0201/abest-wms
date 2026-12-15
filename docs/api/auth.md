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
- **Lỗi:** AUTH_INVALID_CREDENTIALS 401, AUTH_ACCOUNT_LOCKED 403, VALIDATION_ERROR 422.
- **Khóa tài khoản khi sai mật khẩu:** mỗi lần sai mật khẩu tăng `users.failed_login_attempts`; đăng nhập
  đúng đưa về 0. Sai liên tiếp đủ `MAX_FAILED_LOGIN_ATTEMPTS` lần (cấu hình server, mặc định 5) thì tài
  khoản chuyển `LOCKED` ngay ở lần sai đó.
  - Sai nhưng chưa đủ ngưỡng: `401 AUTH_INVALID_CREDENTIALS`, thông điệp kèm "Còn N lần thử trước khi tài
    khoản bị khóa", `details.remaining_attempts = N`.
  - Lần sai làm khóa: `403 AUTH_ACCOUNT_LOCKED`, `details` gồm `status`, `failed_login_attempts`,
    `max_failed_login_attempts`.
  - Tài khoản đang `LOCKED`, `INACTIVE`, `EXPIRED` (kể cả gõ đúng mật khẩu): `403 AUTH_ACCOUNT_LOCKED`,
    `details.status`; không tăng đếm.
  - Tên tài khoản không tồn tại (hoặc không có mật khẩu cục bộ): phản hồi **giống hệt** sai mật khẩu với tài
    khoản có thật: `401` kèm "Còn N lần thử" giảm dần, đến ngưỡng thì `403 AUTH_ACCOUNT_LOCKED`. Server đếm
    các tên này trong bộ nhớ, nên không so phản hồi để đoán được tên nào có thật.
  - Admin mở khóa bằng `PATCH /api/v1/users/{user_id}` với `status = ACTIVE` (đếm về 0) hoặc đặt mật khẩu tạm
    (`POST /api/v1/users/{user_id}/reset-password`).
- **Nhật ký:** mọi lần đăng nhập thất bại ghi `audit_logs` dòng `LOGIN_FAILED` (IP, `new_values.username`,
  `new_values.reason`: `WRONG_PASSWORD`, `UNKNOWN_USER`, `NO_PASSWORD`, `ACCOUNT_LOCKED`, `ACCOUNT_INACTIVE`,
  `ACCOUNT_EXPIRED`; sai mật khẩu kèm `failed_login_attempts`). Lần sai làm khóa ghi thêm `ACCOUNT_LOCKED`.
  Các dòng này được commit riêng nên vẫn còn dù request trả lỗi; xem bằng mục 5.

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

### 5. GET /api/v1/auth/audit-logs
- **Mục đích:** Xem nhật ký kiểm toán (`audit_logs`), mới nhất trước: đăng nhập sai, khóa tài khoản, đăng
  nhập, thao tác nghiệp vụ.
- **Vai trò:** `admin` (`AD-1`); vai trò khác `403 FORBIDDEN`. Socket: lệnh `AUDIT_LIST`.
- **Query:** `action_code` (một mã hoặc nhiều mã cách nhau dấu phẩy, vd. `LOGIN_FAILED,ACCOUNT_LOCKED`),
  `username` (người thao tác, tài khoản bị tác động, hoặc tên đã gõ khi đăng nhập sai), `page`, `page_size`
  (1–200, mặc định 50).
- **Phản hồi 200:** mỗi dòng `audit_id`, `created_at`, `action_code`, `entity_name`, `entity_id`,
  `warehouse_id`, `actor_user_id`, `actor_username`, `target_username`, `ip_address`, `old_values`,
  `new_values`, `reauth_verified`; `meta.page`, `meta.page_size`, `meta.total`.
- **Lỗi:** AUTH_REQUIRED 401, FORBIDDEN 403, VALIDATION_ERROR 422 (`page`, `page_size`, `action_code` sai).
