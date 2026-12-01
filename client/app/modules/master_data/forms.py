"""Khai báo form thêm, sửa danh mục cho màn hình Admin.

Mỗi danh mục ghi được có khóa chính và danh sách trường, khớp schema `...Create`, `...Update` ở
`server/app/modules/master_data/schemas.py`. `build_payload` chuyển dữ liệu form HTML thành JSON
gửi API:

- Tạo mới: bỏ trường trống để server dùng giá trị mặc định; thiếu trường bắt buộc thì báo lỗi.
- Sửa: không gửi trường chỉ nhập lúc tạo (mã định danh); trường tùy chọn để trống gửi `null` để xóa
  giá trị; trường bắt buộc hoặc có mặc định để trống thì giữ nguyên giá trị cũ.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

ZONE_TYPES = (
    ("STORAGE", "Lưu trữ"),
    ("RECEIVING_DOCK", "Khu nhận hàng"),
    ("PACKING", "Đóng gói"),
    ("DAMAGED", "Hàng hư"),
    ("QUARANTINE", "Cách ly"),
    ("STAGING", "Tập kết xuất"),
    ("COLD", "Kho lạnh"),
    ("HAZMAT", "Hàng nguy hiểm"),
)
STORAGE_REQUIREMENTS = (("NORMAL", "Thường"), ("COLD", "Lạnh"), ("HAZMAT", "Nguy hiểm"))
SHELF_LIFE_ACTIONS = (("WARN", "Cảnh báo"), ("BLOCK", "Chặn nhận"))
REASON_CATEGORIES = (
    ("DAMAGED", "Hàng hư"),
    ("DISCREPANCY", "Chênh lệch"),
    ("TASK_REJECT", "Từ chối nhiệm vụ"),
    ("ORDER_CANCEL", "Hủy đơn"),
    ("SCRAP", "Hủy hàng"),
    ("OVERRIDE", "Ghi đè"),
    ("PACKING_EXCEPTION", "Ngoại lệ đóng gói"),
)
ROLES = (
    ("nv-nhan", "Nhân viên nhận hàng"),
    ("nv-cat", "Nhân viên cất hàng"),
    ("nv-soan", "Nhân viên soạn hàng"),
    ("nv-dongoi", "Nhân viên đóng gói, xuất hàng"),
    ("nv-kiemke", "Nhân viên kiểm kê"),
    ("thukho", "Thủ kho / Trưởng ca"),
    ("quanly", "Quản lý kho"),
    ("bgd", "Ban giám đốc"),
    ("admin", "Quản trị hệ thống"),
)
USER_STATUSES = (("ACTIVE", "Đang hoạt động"), ("LOCKED", "Tạm khóa"), ("INACTIVE", "Ngừng dùng"))
TEMP_PASSWORD_MIN = 8


@dataclass(frozen=True)
class FormField:
    """Một ô nhập trên form danh mục."""

    name: str
    label: str
    kind: str = "text"  # text | textarea | decimal | int | select | bool | ref | password
    required: bool = False
    create_only: bool = False  # mã định danh: chỉ nhập khi tạo, không sửa
    update_only: bool = False  # chỉ hiện khi sửa (ví dụ trạng thái tài khoản)
    hint: str = ""
    default: str = ""
    options: tuple[tuple[str, str], ...] = ()
    ref: str | None = None  # danh mục nạp lựa chọn cho kind="ref"

    @property
    def nullable(self) -> bool:
        """Để trống khi sửa thì xóa giá trị (gửi null)."""
        return not self.required and not self.default and self.kind not in ("bool", "password")


@dataclass(frozen=True)
class ResourceForm:
    id_field: str
    fields: tuple[FormField, ...]
    can_deactivate: bool = True  # nhóm hàng, mã vạch, loại thùng không có cột is_active


FORMS: dict[str, ResourceForm] = {
    "warehouses": ResourceForm(
        "warehouse_id",
        (
            FormField("erp_warehouse_code", "Mã kho", required=True, create_only=True),
            FormField("warehouse_name", "Tên kho", required=True),
            FormField("branch_code", "Mã chi nhánh"),
            FormField("address", "Địa chỉ", kind="textarea"),
        ),
    ),
    "zones": ResourceForm(
        "zone_id",
        (
            FormField("zone_code", "Mã khu", required=True, create_only=True),
            FormField("zone_name", "Tên khu", required=True),
            FormField("zone_type", "Loại khu", kind="select", required=True, options=ZONE_TYPES),
        ),
    ),
    "locations": ResourceForm(
        "location_id",
        (
            FormField("location_code", "Mã vị trí", required=True, create_only=True),
            FormField("zone_id", "Khu", kind="ref", required=True, ref="zones"),
            FormField("barcode", "Mã vạch", required=True),
            FormField("aisle", "Dãy"),
            FormField("rack", "Kệ"),
            FormField("shelf_level", "Tầng"),
            FormField("bin", "Ô"),
            FormField("max_weight_kg", "Tải tối đa (kg)", kind="decimal"),
            FormField("max_volume_m3", "Thể tích tối đa (m³)", kind="decimal"),
            FormField("max_pallets", "Số pallet tối đa", kind="int"),
        ),
    ),
    "skus": ResourceForm(
        "sku_id",
        (
            FormField("sku_code", "Mã SKU", required=True, create_only=True),
            FormField("sku_name", "Tên SKU", required=True),
            FormField("category_id", "Nhóm hàng", kind="ref", ref="item-categories"),
            FormField("base_uom", "Đơn vị tính cơ sở", required=True),
            FormField("unit_cost", "Giá vốn (VND)", kind="decimal", default="0"),
            FormField("min_stock_level", "Tồn tối thiểu", kind="decimal", default="0"),
            FormField(
                "storage_requirement",
                "Bảo quản",
                kind="select",
                default="NORMAL",
                options=STORAGE_REQUIREMENTS,
            ),
            FormField("unit_weight_kg", "Khối lượng (kg)", kind="decimal"),
            FormField("unit_volume_m3", "Thể tích (m³)", kind="decimal"),
            FormField("is_lot_tracked", "Quản lý theo lô", kind="bool", default="on"),
            FormField("is_expiry_tracked", "Quản lý hạn dùng", kind="bool", default="on"),
            FormField("is_serial_tracked", "Quản lý số serial", kind="bool"),
        ),
    ),
    "sku-barcodes": ResourceForm(
        "barcode_id",
        (
            FormField("sku_id", "SKU", kind="ref", required=True, create_only=True, ref="skus"),
            FormField("barcode", "Mã vạch", required=True, create_only=True),
            FormField("uom_code", "Đơn vị tính", required=True),
            FormField("conversion_factor", "Hệ số quy đổi", kind="decimal", default="1"),
        ),
        can_deactivate=False,
    ),
    "item-categories": ResourceForm(
        "category_id",
        (
            FormField("category_code", "Mã nhóm", required=True, create_only=True),
            FormField("category_name", "Tên nhóm", required=True),
            FormField(
                "min_receiving_shelf_life_days",
                "HSD tối thiểu khi nhận (ngày)",
                kind="int",
                default="0",
            ),
            FormField(
                "shelf_life_violation_action",
                "Khi HSD không đạt",
                kind="select",
                default="WARN",
                options=SHELF_LIFE_ACTIONS,
            ),
        ),
        can_deactivate=False,
    ),
    "suppliers": ResourceForm(
        "supplier_id",
        (
            FormField("erp_supplier_code", "Mã NCC", required=True, create_only=True),
            FormField("supplier_name", "Tên NCC", required=True),
            FormField("contact_person", "Người liên hệ"),
            FormField("phone", "Điện thoại"),
            FormField("email", "Email"),
        ),
    ),
    "customers": ResourceForm(
        "customer_id",
        (
            FormField("erp_customer_code", "Mã KH", required=True, create_only=True),
            FormField("customer_name", "Tên khách hàng", required=True),
            FormField("shipping_address", "Địa chỉ giao hàng", kind="textarea"),
            FormField("phone", "Điện thoại"),
        ),
    ),
    "reason-codes": ResourceForm(
        "reason_code",
        (
            FormField("reason_code", "Mã lý do", required=True, create_only=True),
            FormField(
                "reason_category",
                "Nhóm lý do",
                kind="select",
                required=True,
                options=REASON_CATEGORIES,
            ),
            FormField("description", "Mô tả", required=True),
        ),
    ),
    "box-types": ResourceForm(
        "box_type_id",
        (
            FormField("box_code", "Mã thùng", required=True, create_only=True),
            FormField("box_name", "Tên thùng", required=True),
            FormField("length_cm", "Dài (cm)", kind="decimal", required=True),
            FormField("width_cm", "Rộng (cm)", kind="decimal", required=True),
            FormField("height_cm", "Cao (cm)", kind="decimal", required=True),
            FormField("tare_weight_kg", "Khối lượng vỏ (kg)", kind="decimal", default="0"),
            FormField("max_weight_kg", "Tải tối đa (kg)", kind="decimal"),
        ),
        can_deactivate=False,
    ),
    "users": ResourceForm(
        "user_id",
        (
            FormField(
                "username",
                "Tài khoản",
                required=True,
                create_only=True,
                hint="Chữ thường không dấu, số, dấu _ . -; tối thiểu 3 ký tự",
            ),
            FormField("full_name", "Họ tên", required=True),
            FormField("role_code", "Vai trò", kind="select", required=True, options=ROLES),
            FormField(
                "primary_warehouse_id", "Kho làm việc", kind="ref", required=True, ref="warehouses"
            ),
            FormField("email", "Email"),
            FormField("phone", "Điện thoại"),
            FormField(
                "temp_password",
                "Mật khẩu tạm",
                kind="password",
                required=True,
                create_only=True,
                hint=f"Tối thiểu {TEMP_PASSWORD_MIN} ký tự; người dùng đổi khi đăng nhập lần đầu",
            ),
            FormField(
                "status",
                "Trạng thái",
                kind="select",
                required=True,
                update_only=True,
                options=USER_STATUSES,
            ),
        ),
    ),
    "vehicles": ResourceForm(
        "vehicle_id",
        (
            FormField("license_plate", "Biển số", required=True, create_only=True),
            FormField("vehicle_type", "Loại xe"),
            FormField("driver_name", "Tài xế", required=True),
            FormField("driver_phone", "SĐT tài xế"),
            FormField("carrier_name", "Nhà vận tải"),
        ),
    ),
}

# danh mục tham chiếu → (trường mã, trường tên) để hiện lựa chọn «mã – tên»
REF_LABELS: dict[str, tuple[str, str]] = {
    "warehouses": ("erp_warehouse_code", "warehouse_name"),
    "zones": ("zone_code", "zone_name"),
    "item-categories": ("category_code", "category_name"),
    "skus": ("sku_code", "sku_name"),
}


# Nhãn cho cột chỉ đọc (không nằm trên form)
DISPLAY_LABELS: dict[tuple[str, str], dict[str, str]] = {
    ("locations", "status"): {
        "EMPTY": "Trống",
        "PARTIAL": "Còn chỗ",
        "FULL": "Đầy",
        "COUNTING_LOCKED": "Khóa kiểm kê",
        "MAINTENANCE_LOCKED": "Khóa bảo trì",
        "DAMAGED_HOLD": "Giữ hàng hư",
    },
    ("users", "primary_stage"): {
        "NHAN_HANG": "Nhận hàng",
        "CAT_HANG": "Cất hàng",
        "SOAN_HANG": "Soạn hàng",
        "DONG_GOI_XUAT": "Đóng gói, xuất",
        "KIEM_KE": "Kiểm kê",
        "QUAN_LY_CHUNG": "Quản lý chung",
    },
    ("users", "status"): {**dict(USER_STATUSES), "EXPIRED": "Hết hạn"},
}


def option_label(resource: str, field_name: str, value: Any) -> str | None:
    """Nhãn tiếng Việt của mã (ví dụ `STORAGE` → «Lưu trữ»), không có thì None."""
    display = DISPLAY_LABELS.get((resource, field_name))
    if display is not None:
        return display.get(str(value))
    form = FORMS.get(resource)
    if form is None:
        return None
    for f in form.fields:
        if f.name == field_name and f.options:
            return dict(f.options).get(str(value))
    return None


def input_value(value: Any) -> str:
    """Giá trị điền sẵn vào ô nhập: bỏ số 0 thừa của số thập phân (`12.5000` → `12.5`)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "on" if value else ""
    text = str(value)
    try:
        number = Decimal(text)
    except InvalidOperation:
        return text
    if "." not in text:
        return text
    normalized = format(number.normalize(), "f")
    return "0" if normalized in ("-0", "") else normalized


def values_from_item(resource: str, item: Mapping[str, Any]) -> dict[str, str]:
    """Bản ghi API → giá trị form để sửa."""
    return {f.name: input_value(item.get(f.name)) for f in FORMS[resource].fields}


def default_values(resource: str) -> dict[str, str]:
    return {f.name: f.default for f in FORMS[resource].fields}


def build_payload(
    resource: str, form: Mapping[str, Any], mode: str
) -> tuple[dict[str, Any], dict[str, str], list[str]]:
    """Form HTML → (payload JSON, giá trị nhập để hiện lại, danh sách lỗi)."""
    payload: dict[str, Any] = {}
    values: dict[str, str] = {}
    errors: list[str] = []
    for f in FORMS[resource].fields:
        if (mode == "update" and f.create_only) or (mode == "create" and f.update_only):
            continue
        if f.kind == "bool":
            checked = str(form.get(f.name) or "") in ("on", "true", "1")
            values[f.name] = "on" if checked else ""
            payload[f.name] = checked
            continue
        raw = str(form.get(f.name) or "").strip()
        # không hiện lại mật khẩu đã gõ khi form báo lỗi
        values[f.name] = "" if f.kind == "password" else raw
        if not raw:
            if f.required and mode == "create":
                errors.append(f"Chưa nhập «{f.label}».")
            elif mode == "update" and f.nullable:
                payload[f.name] = None
            continue
        if f.kind == "decimal":
            try:
                Decimal(raw.replace(",", "."))
            except InvalidOperation:
                errors.append(f"«{f.label}» phải là số.")
                continue
            payload[f.name] = raw.replace(",", ".")
        elif f.kind == "int":
            try:
                payload[f.name] = int(raw)
            except ValueError:
                errors.append(f"«{f.label}» phải là số nguyên.")
        elif f.kind == "select" and f.options and raw not in dict(f.options):
            errors.append(f"«{f.label}» không hợp lệ.")
        elif f.kind == "password" and len(raw) < TEMP_PASSWORD_MIN:
            errors.append(f"«{f.label}» cần tối thiểu {TEMP_PASSWORD_MIN} ký tự.")
        else:
            payload[f.name] = raw
    return payload, values, errors
