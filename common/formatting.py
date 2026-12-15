"""Định dạng số cho giao diện theo kiểu Việt Nam.

API trả số lượng dạng chuỗi thập phân 3 chữ số (`"180.000"`). Hiện nguyên chuỗi đó, người Việt đọc
thành 180 nghìn, nên mọi số lượng, số tiền trên trang đi qua các filter ở đây:

- `qty`: `180.000` → `180`, `1234.5` → `1.234,5`
- `qty_input`: giá trị điền sẵn vào ô nhập, vẫn gửi lại được cho API: `8.000` → `8`, `2.500` → `2.5`
- `vnd`: `450000.00` → `450.000 ₫`
- `vn_datetime`: `2026-11-28T05:40:26Z` → `28/11/2026 12:40` (giờ Việt Nam)
- `vn_date`: `2026-12-01` → `01/12/2026` (hạn dùng, ngày giao)
- `vi_label`: mã trạng thái, loại hồ sơ, cấp duyệt → nhãn tiếng Việt

Dùng chung cho client web (filter Jinja2) và client desktop (Tkinter). Thêm nhãn mới ở đây.
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any


def _to_decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _vi_number(number: Decimal, max_decimals: int) -> str:
    text = f"{number:,.{max_decimals}f}"
    if max_decimals:
        text = text.rstrip("0").rstrip(".")
    # Đổi kiểu Anh (1,234.5) sang kiểu Việt (1.234,5)
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def format_qty(value: Any) -> str:
    """Số lượng: bỏ phần thập phân thừa, phân cách nghìn bằng dấu chấm."""
    number = _to_decimal(value)
    if number is None:
        return "" if value is None else str(value)
    return _vi_number(number, 3)


def format_qty_input(value: Any) -> str:
    """Giá trị cho ô nhập: bỏ số 0 thừa, giữ dấu chấm thập phân để API đọc được."""
    number = _to_decimal(value)
    if number is None:
        return "" if value is None else str(value)
    text = f"{number:.3f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def format_vnd(value: Any) -> str:
    """Số tiền VND làm tròn đồng: `450.000 ₫`."""
    number = _to_decimal(value)
    if number is None:
        return "" if value is None else str(value)
    return f"{_vi_number(number, 0)} ₫"


VN_TZ = timezone(timedelta(hours=7))


def format_vn_datetime(value: Any) -> str:
    """Thời điểm ISO (thường là UTC) → `dd/mm/yyyy HH:mm` giờ Việt Nam."""
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        moment = value
    else:
        try:
            moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return str(value)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(VN_TZ).strftime("%d/%m/%Y %H:%M")


def format_vn_date(value: Any) -> str:
    """Ngày ISO (`2026-12-01`, có thể kèm giờ) → `01/12/2026`; giá trị lạ trả nguyên."""
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    raw = str(value)
    try:
        return date.fromisoformat(raw[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return raw


VI_LABELS: dict[str, str] = {
    # Loại hồ sơ duyệt
    "GRN_DISCREPANCY": "Chênh lệch nhận hàng",
    "CYCLE_COUNT_DIFF": "Chênh lệch kiểm kê",
    "STOCK_ADJUSTMENT": "Điều chỉnh tồn",
    "STOCK_SCRAP": "Hủy hàng hỏng",
    "OVERTIME_REQUEST": "Đề xuất tăng ca",
    # Cấp duyệt
    "D1_THUKHO": "D1 · Thủ kho",
    "D2_QUANLY": "D2 · Quản lý",
    "D3_BGD": "D3 · Ban giám đốc",
    "AUTO_TOLERANCE_Z": "Tự duyệt (trong dung sai)",
    # Trạng thái hồ sơ
    "PENDING_D1": "Chờ thủ kho",
    "PENDING_D2": "Chờ quản lý",
    "PENDING_D3": "Chờ BGĐ",
    "NEED_INFO": "Chờ đếm lại / bổ sung",
    "APPROVED": "Đã duyệt",
    "REJECTED": "Từ chối",
    "EXPIRED": "Quá hạn",
    "SUPERSEDED": "Đã thay bằng lần đếm lại",
    # Trạng thái thực thi
    "WAITING_EXECUTION": "Chờ thực thi",
    "EXECUTED": "Đã thực thi",
    "EXECUTION_FAILED": "Thực thi lỗi",
    "NOT_APPLICABLE": "Không áp dụng",
    "PENDING": "Chờ",
    "PICKED": "Đã soạn",
    "DELIVERED": "Đã giao",
    "SHIPPED": "Đã xuất kho",
    "PACKED": "Đã đóng gói",
    "PACKING": "Đang đóng gói",
    "READY_TO_SHIP": "Sẵn sàng giao",
    "WAITING_WAYBILL": "Chờ vận đơn",
    "PICKING": "Đang soạn",
    "ALLOCATED": "Đã giữ hàng",
    "ON_HOLD": "Tạm dừng chờ hàng",
    "NEW": "Mới tạo",
    "CANCELLED": "Đã hủy",
    "COMPLETED": "Hoàn tất",
    "IN_PROGRESS": "Đang thực hiện",
    "ASSIGNED": "Đã phân công",
    "OPEN": "Đang mở",
    "DRAFT": "Nháp",
    # Thao tác trong lịch sử
    "SUBMITTED": "Gửi duyệt",
    "APPROVE": "Phê duyệt",
    "REJECT": "Từ chối",
    "ESCALATE_NEXT_TIER": "Chuyển cấp trên",
    "REQUEST_RECOUNT": "Yêu cầu đếm lại",
    "RETURN_FOR_INFO": "Yêu cầu bổ sung",
    "RESUBMIT_INFO": "Gửi bổ sung",
    "SUPERSEDED_BY_RECOUNT": "Thay bằng lần đếm lại",
    "AUTO_ESCALATE_SLA": "Tự chuyển cấp (quá SLA)",
    "AUTO_APPROVED_Z": "Tự duyệt (trong dung sai)",
    # Trạng thái GRN & PO
    "COUNTING": "Đang kiểm đếm",
    "DISCREPANCY": "Có chênh lệch",
    "RECOUNTING": "Đang đếm lại",
    "CLOSED": "Đã đóng",
    "SYNCED_ERP": "Đã đồng bộ ERP",
    "RECEIVING": "Đang nhận hàng",
    "PARTIAL_RECEIVED": "Nhận một phần",
    "FULLY_RECEIVED": "Đã nhận đủ",
    # Nhãn theo ngữ cảnh (context:code)
    "PO:PENDING": "Chờ nhận hàng",
    "PICK:IN_PROGRESS": "Đang soạn",
    "PICK:PENDING": "Chờ soạn",
    "PO:CLOSED": "Đã đóng",
    "GRN:CLOSED": "Đã hoàn tất",
    "CC:CLOSED": "Đã đóng",
    "CC:OPEN": "Đang mở",
    "CC:PENDING": "Chờ đếm",
    # Loại nhiệm vụ kho (ngữ cảnh TASK)
    "TASK:PUTAWAY": "Cất hàng",
    "TASK:RECEIVING": "Nhận hàng",
    "TASK:PICKING": "Soạn hàng",
    "TASK:PACKING": "Đóng gói",
    "TASK:SHIPPING": "Xuất kho",
    "TASK:CYCLE_COUNT": "Kiểm kê",
    # Khâu, chứng từ & độ ưu tiên nhiệm vụ
    "NHAN_HANG": "Khâu nhận hàng",
    "CAT_HANG": "Khâu cất hàng",
    "SOAN_HANG": "Khâu soạn hàng",
    "DONG_GOI_XUAT": "Khâu đóng gói - xuất",
    "KIEM_KE": "Khâu kiểm kê",
    "PALLET": "Pallet hàng",
    "GRN": "Phiếu nhập kho",
    "PICK_WAVE": "Phiên soạn hàng",
    "OUTBOUND_ORDER": "Đơn xuất kho",
    "CYCLE_COUNT_SESSION": "Phiếu kiểm kê",
    # Loại chứng từ của nhiệm vụ (ngữ cảnh DOC, `ref_doc_type`)
    "DOC:CYCLE_COUNT": "Phiếu kiểm kê",
    "DOC:PICK_SESSION": "Phiên soạn hàng",
    "DOC:SO": "Đơn xuất kho",
    "DOC:GI": "Phiếu xuất kho",
    "DOC:STOCK_ADJ": "Phiếu điều chỉnh tồn",
    "URGENT": "Khẩn cấp",
    "HIGH": "Cao",
    "NORMAL": "Thường",
    "UNASSIGNED": "Chưa giao",
    # Trạng thái kiểm kê (Cycle Count)
    "PENDING_APPROVAL": "Chờ phê duyệt",
    "RECOUNT_REQUIRED": "Yêu cầu đếm lại",
    "ADJUSTED": "Đã điều chỉnh tồn",
    "GRN_VARIANCE": "Chênh lệch nhận hàng",
    "STAGED": "Chờ cất hàng",
    "PUTAWAY_IN_PROGRESS": "Đang cất dở",
    "QUARANTINE_HOLD": "Tạm giữ cách ly",
    "DAMAGED_HOLD": "Tạm giữ hàng hỏng",
    "STORED": "Đã lưu kho",
    "CC:COUNTING": "Đang kiểm kê",
    "CC:PENDING_APPROVAL": "Chờ phê duyệt",
    "CC:COMPLETED": "Đã duyệt, chờ đóng phiếu",
    "CC:NEED_INFO": "Yêu cầu đếm lại",
    "CC:AUTO_APPROVED_Z": "Tự duyệt (trong dung sai)",
    "CC:APPROVED": "Đã duyệt lệch",
    "CC:ADJUSTED": "Đã điều chỉnh tồn",
    "CC:REJECTED": "Từ chối lệch",
    # Trạng thái vị trí kệ
    "LOC:EMPTY": "Trống",
    "LOC:PARTIAL": "Còn chỗ",
    "LOC:FULL": "Đầy",
    "LOC:LOCKED": "Đang khóa",
    # Trạng thái tài khoản
    "USER:ACTIVE": "Đang hoạt động",
    "USER:LOCKED": "Đã khóa",
    "USER:INACTIVE": "Ngừng dùng",
    "USER:EXPIRED": "Hết hạn",
    # Nhật ký kiểm toán (ngữ cảnh AUDIT, `action_code`)
    "AUDIT:LOGIN": "Đăng nhập",
    "AUDIT:LOGIN_FAILED,ACCOUNT_LOCKED": "Lỗi đăng nhập & khóa tài khoản",  # bộ lọc gộp
    "AUDIT:LOGIN_FAILED": "Đăng nhập thất bại",
    "AUDIT:ACCOUNT_LOCKED": "Khóa tài khoản (sai mật khẩu)",
    "AUDIT:TOKEN_REFRESH": "Gia hạn phiên",
    "AUDIT:CHANGE_PASSWORD": "Đổi mật khẩu",
    "AUDIT:USER_CREATE": "Tạo người dùng",
    "AUDIT:USER_UPDATE": "Sửa người dùng / mở khóa",
    "AUDIT:USER_DEACTIVATE": "Ngừng dùng tài khoản",
    "AUDIT:USER_RESET_PASSWORD": "Đặt lại mật khẩu",
    # Lý do đăng nhập thất bại (ngữ cảnh LOGIN, `new_values.reason`)
    "LOGIN:WRONG_PASSWORD": "Sai mật khẩu",
    "LOGIN:UNKNOWN_USER": "Tài khoản không tồn tại",
    "LOGIN:NO_PASSWORD": "Tài khoản không đăng nhập bằng mật khẩu",
    "LOGIN:ACCOUNT_LOCKED": "Tài khoản đang bị khóa",
    "LOGIN:ACCOUNT_INACTIVE": "Tài khoản ngừng dùng",
    "LOGIN:ACCOUNT_EXPIRED": "Tài khoản hết hạn",
    "LOGIN:TOO_MANY_FAILED_LOGINS": "Sai mật khẩu quá số lần cho phép",
}


def vi_label(value: Any, context: str | None = None) -> str:
    """Nhãn tiếng Việt cho mã; ưu tiên context:code rồi mới tra mã chung."""
    if value is None:
        return ""
    code = str(value)
    if context:
        scoped = VI_LABELS.get(f"{context}:{code}")
        if scoped is not None:
            return scoped
    return VI_LABELS.get(code, code)


# Loại giao dịch tồn kho (lịch sử biến động)
TX_LABELS: dict[str, str] = {
    "RECEIVE": "Nhập kho",
    "PUTAWAY": "Cất hàng",
    "ALLOCATE": "Giữ hàng",
    "DEALLOCATE": "Nhả giữ",
    "PICK": "Soạn",
    "PICK_TO_STAGING": "Soạn ra khu tập kết",
    "SHIP_GI": "Xuất kho",
    "RETURN_TO_SHELF": "Trả về kệ",
    "INTERNAL_MOVE": "Chuyển nội bộ",
    "LOCK_COUNT": "Khóa kiểm kê",
    "CYCLE_COUNT": "Điều chỉnh kiểm kê",
    "ADJUSTMENT": "Điều chỉnh",
    "SCRAP": "Hủy hàng",
    "RETURN_IN": "Nhận trả về",
}
