"""Web Controller cho phân hệ Dữ liệu nguồn (Master Data) – màn hình Admin (A-11).

Mỗi danh mục một tab, có tìm kiếm và phân trang. Admin (AD-1) thêm, sửa và ngừng dùng bản ghi
ngay trên trang (form khai báo ở `forms.py`). Tab «Người dùng» chỉ xem vì API người dùng chưa có
thêm, sửa. Không có xóa hẳn: ngừng dùng giữ lại bản ghi cho chứng từ cũ đang tham chiếu.
"""

from typing import Any
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from client.app.core.api_client import ApiClient, ClientApiError
from client.app.core.auth_guard import build_user_menu, get_current_user, has_permission
from client.app.core.formatting import format_qty
from client.app.core.session import get_session_token
from client.app.modules.master_data.forms import (
    FORMS,
    REF_LABELS,
    TEMP_PASSWORD_MIN,
    build_payload,
    default_values,
    option_label,
    values_from_item,
)

router = APIRouter(prefix="/master-data", tags=["Master Data Views"])

PAGE_SIZE = 20
# tài nguyên API → (tên tab, [(trường, tiêu đề cột)])
RESOURCES: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "warehouses": (
        "Kho",
        [("erp_warehouse_code", "Mã kho"), ("warehouse_name", "Tên kho"), ("address", "Địa chỉ")],
    ),
    "zones": ("Khu", [("zone_code", "Mã khu"), ("zone_name", "Tên khu"), ("zone_type", "Loại")]),
    "locations": (
        "Vị trí",
        [("location_code", "Mã vị trí"), ("barcode", "Mã vạch"), ("status", "Trạng thái")],
    ),
    "skus": (
        "SKU",
        [
            ("sku_code", "Mã SKU"),
            ("sku_name", "Tên"),
            ("base_uom", "ĐVT"),
            ("min_stock_level", "Tồn tối thiểu"),
            ("storage_requirement", "Bảo quản"),
        ],
    ),
    "sku-barcodes": (
        "Mã vạch",
        [("barcode", "Mã vạch"), ("uom_code", "ĐVT"), ("conversion_factor", "Quy đổi")],
    ),
    "item-categories": (
        "Nhóm hàng",
        [
            ("category_code", "Mã nhóm"),
            ("category_name", "Tên"),
            ("min_receiving_shelf_life_days", "HSD tối thiểu khi nhận (ngày)"),
        ],
    ),
    "suppliers": (
        "Nhà cung cấp",
        [("erp_supplier_code", "Mã NCC"), ("supplier_name", "Tên"), ("phone", "Điện thoại")],
    ),
    "customers": (
        "Khách hàng",
        [("erp_customer_code", "Mã KH"), ("customer_name", "Tên"), ("phone", "Điện thoại")],
    ),
    "reason-codes": (
        "Mã lý do",
        [("reason_code", "Mã"), ("reason_category", "Nhóm"), ("description", "Mô tả")],
    ),
    "box-types": (
        "Loại thùng",
        [("box_code", "Mã"), ("box_name", "Tên"), ("max_weight_kg", "Tải tối đa (kg)")],
    ),
    "vehicles": (
        "Xe, tài xế",
        [
            ("license_plate", "Biển số"),
            ("vehicle_type", "Loại xe"),
            ("driver_name", "Tài xế"),
            ("carrier_name", "Nhà vận tải"),
        ],
    ),
    "users": (
        "Người dùng",
        [
            ("username", "Tài khoản"),
            ("full_name", "Họ tên"),
            ("role_code", "Vai trò"),
            ("primary_stage", "Khâu"),
            ("status", "Trạng thái"),
        ],
    ),
}


def get_templates(request: Request) -> Jinja2Templates:
    templates: Jinja2Templates = request.app.state.templates
    return templates


# Cột số: API trả chuỗi thập phân (`"60.000"`), hiện kiểu Việt (`60`) để không đọc thành 60 nghìn
NUMERIC_COLUMNS = {"min_stock_level", "conversion_factor", "max_weight_kg"}


def _cell(row: dict[str, Any], field: str, resource: str = "") -> str:
    value = row.get(field)
    if value is None or value == "":
        return "–"
    if field in NUMERIC_COLUMNS:
        return format_qty(value)
    return option_label(resource, field, value) or str(value)


def _label_lc(label: str) -> str:
    """Tên danh mục giữa câu: «Nhà cung cấp» → «nhà cung cấp», giữ nguyên chữ viết tắt «SKU»."""
    return label if label.isupper() else label[0].lower() + label[1:]


FLASH = {
    "created": "Đã thêm {label} {code}.",
    "updated": "Đã cập nhật {label} {code}.",
    "deactivated": "Đã ngừng dùng {label} {code}.",
    "password_reset": "Đã đặt lại mật khẩu cho {code}; người dùng phải đổi khi đăng nhập.",
}
REF_PAGE_SIZE = 100
REF_MAX_PAGES = 10


def _base_context(request: Request, user: dict[str, Any]) -> dict[str, Any]:
    return {
        "request": request,
        "user": user,
        "menu": build_user_menu(user),
        "active_menu": "master_data",
    }


def _forbidden(request: Request, user: dict[str, Any], msg: str, code: str) -> Response:
    return get_templates(request).TemplateResponse(
        request=request,
        name="_base/403.html",
        context={**_base_context(request, user), "error_msg": msg, "error_code": code},
        status_code=403,
    )


def _guard(request: Request, user: dict[str, Any]) -> Response | None:
    """Trang và mọi thao tác ghi chỉ dành cho AD-1."""
    if has_permission(user, "AD-1"):
        return None
    return _forbidden(
        request,
        user,
        "Màn hình Dữ liệu nguồn chỉ dành cho Quản trị hệ thống (AD-1)",
        "FORBIDDEN",
    )


def _load_ref_choices(api: ApiClient, resource: str) -> dict[str, list[tuple[str, str]]]:
    """Ô tham chiếu (khu, nhóm hàng, SKU) → [(id, «mã – tên»)], chỉ bản ghi đang dùng."""
    choices: dict[str, list[tuple[str, str]]] = {}
    for f in FORMS[resource].fields:
        if not f.ref:
            continue
        code_field, name_field = REF_LABELS[f.ref]
        id_field = FORMS[f.ref].id_field
        options: list[tuple[str, str]] = []
        for page in range(1, REF_MAX_PAGES + 1):
            try:
                res = api.get(f"/{f.ref}", params={"page": page, "page_size": REF_PAGE_SIZE})
            except ClientApiError:
                break
            for r in res.get("data") or []:
                if r.get("is_active", True):
                    label = f"{r.get(code_field) or ''} – {r.get(name_field) or ''}"
                    options.append((str(r.get(id_field) or ""), label))
            total = int((res.get("meta") or {}).get("total") or 0)
            if page * REF_PAGE_SIZE >= total:
                break
        choices[f.name] = options
    return choices


def _render(
    request: Request,
    user: dict[str, Any],
    resource: str,
    form_state: dict[str, Any] | None = None,
    status_code: int = 200,
    error: dict[str, str] | None = None,
) -> Response:
    """Vẽ trang danh mục; có `form_state` thì mở form thêm hoặc sửa."""
    q = request.query_params.get("q", "").strip()
    try:
        page = max(1, int(request.query_params.get("page", "1")))
    except ValueError:
        page = 1
    label, columns = RESOURCES[resource]
    params: dict[str, Any] = {"page": page, "page_size": PAGE_SIZE}
    if q:
        params["q"] = q
    api = ApiClient(token=get_session_token(request))
    try:
        payload = api.get(f"/{resource}", params=params)
    except ClientApiError as exc:
        if exc.http_status == 403:
            return _forbidden(request, user, exc.message, exc.code)
        payload = {"data": [], "meta": {}, "api_error": {"code": exc.code, "message": exc.message}}
    rows = payload.get("data") or []
    total = int((payload.get("meta") or {}).get("total") or len(rows))
    has_active = any("is_active" in r for r in rows)
    form_def = FORMS.get(resource)
    table = [
        {
            "cells": [_cell(r, f, resource) for f, _ in columns],
            "active": r.get("is_active", True) if has_active else None,
            "id": str(r.get(form_def.id_field) or "") if form_def else "",
            "code": str(r.get(columns[0][0]) or ""),
        }
        for r in rows
    ]

    success_msg = None
    msg_key = request.query_params.get("msg", "")
    if msg_key in FLASH:
        code = request.query_params.get("code", "").strip()
        success_msg = " ".join(
            FLASH[msg_key].format(label=_label_lc(label), code=code).split()
        ).replace(" .", ".")

    form_ctx = None
    if form_def is not None and form_state is not None:
        form_ctx = {
            **form_state,
            "fields": form_def.fields,
            "refs": _load_ref_choices(api, resource),
        }
    return get_templates(request).TemplateResponse(
        request=request,
        name="master_data/index.html",
        context={
            **_base_context(request, user),
            "tabs": [(key, name) for key, (name, _) in RESOURCES.items()],
            "resource": resource,
            "label": label,
            "label_lc": _label_lc(label),
            "editable": form_def is not None,
            "can_deactivate": form_def is not None and form_def.can_deactivate,
            "form": form_ctx,
            "headers": [title for _, title in columns],
            "has_active": has_active,
            "table": table,
            "q": q,
            "page": page,
            "total": total,
            "has_prev": page > 1,
            "has_next": page * PAGE_SIZE < total,
            "api_error": payload.get("api_error"),
            "success_msg": success_msg,
            "error_msg": error["message"] if error else None,
            "error_code": error["code"] if error else None,
        },
        status_code=status_code,
    )


@router.get("", response_class=HTMLResponse)
def master_data_page(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Danh mục: tab `?res=`, tìm `?q=`, trang `?page=`; mở form `?new=1` hoặc `?edit=<id>`."""
    denied = _guard(request, user)
    if denied:
        return denied
    resource = request.query_params.get("res", "warehouses")
    if resource not in RESOURCES:
        resource = "warehouses"
    form_state: dict[str, Any] | None = None
    if resource in FORMS:
        edit_id = request.query_params.get("edit", "").strip()
        if edit_id:
            form_state = {"mode": "update", "item_id": edit_id, "values": {}, "errors": []}
            api = ApiClient(token=get_session_token(request))
            try:
                item = api.get(f"/{resource}/{quote(edit_id, safe='')}").get("data") or {}
                form_state["values"] = values_from_item(resource, item)
                form_state["code"] = str(item.get(RESOURCES[resource][1][0][0]) or "")
            except ClientApiError as exc:
                return _render(request, user, resource, error=_error(exc))
        elif request.query_params.get("new"):
            form_state = {
                "mode": "create",
                "item_id": "",
                "values": default_values(resource),
                "errors": [],
            }
    return _render(request, user, resource, form_state)


def _error(exc: ClientApiError) -> dict[str, str]:
    return {"code": exc.code, "message": exc.message}


def _api_errors(exc: ClientApiError) -> list[str]:
    """Lỗi API → danh sách dòng hiện trên form (kèm chi tiết lỗi kiểm dữ liệu nếu có)."""
    errors = [f"{exc.message} ({exc.code})"]
    details = exc.details or {}
    errors.extend(str(item) for item in details.get("errors") or [])
    return errors


def _redirect(resource: str, msg: str, code: str) -> RedirectResponse:
    # lọc theo mã vừa ghi để bản ghi hiện ngay trên trang đầu
    query = urlencode({"res": resource, "q": code, "msg": msg, "code": code})
    return RedirectResponse(url=f"/master-data?{query}", status_code=303)


@router.post("/{resource}/create", response_class=HTMLResponse)
async def master_data_create(
    request: Request,
    resource: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Thêm bản ghi; lỗi thì mở lại form với dữ liệu đã nhập."""
    denied = _guard(request, user)
    if denied:
        return denied
    if resource not in FORMS:
        return RedirectResponse(url="/master-data", status_code=303)
    form = await request.form()
    payload, values, errors = build_payload(resource, form, "create")
    if not errors:
        try:
            ApiClient(token=get_session_token(request)).post(f"/{resource}", json_data=payload)
            return _redirect(resource, "created", values.get(RESOURCES[resource][1][0][0], ""))
        except ClientApiError as exc:
            errors = _api_errors(exc)
    state = {"mode": "create", "item_id": "", "values": values, "errors": errors}
    return _render(request, user, resource, state, status_code=400)


@router.post("/{resource}/{item_id}/update", response_class=HTMLResponse)
async def master_data_update(
    request: Request,
    resource: str,
    item_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Sửa bản ghi (mã định danh giữ nguyên)."""
    denied = _guard(request, user)
    if denied:
        return denied
    if resource not in FORMS:
        return RedirectResponse(url="/master-data", status_code=303)
    form = await request.form()
    payload, values, errors = build_payload(resource, form, "update")
    code = str(form.get("_code") or "")
    if not errors:
        try:
            ApiClient(token=get_session_token(request)).patch(
                f"/{resource}/{quote(item_id, safe='')}", json_data=payload
            )
            return _redirect(resource, "updated", code)
        except ClientApiError as exc:
            errors = _api_errors(exc)
    state = {"mode": "update", "item_id": item_id, "values": values, "errors": errors, "code": code}
    return _render(request, user, resource, state, status_code=400)


@router.post("/{resource}/{item_id}/deactivate", response_class=HTMLResponse)
async def master_data_deactivate(
    request: Request,
    resource: str,
    item_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Ngừng dùng bản ghi (không xóa hẳn)."""
    denied = _guard(request, user)
    if denied:
        return denied
    if resource not in FORMS or not FORMS[resource].can_deactivate:
        return RedirectResponse(url="/master-data", status_code=303)
    form = await request.form()
    code = str(form.get("_code") or "")
    try:
        ApiClient(token=get_session_token(request)).post(
            f"/{resource}/{quote(item_id, safe='')}/deactivate"
        )
    except ClientApiError as exc:
        return _render(request, user, resource, status_code=400, error=_error(exc))
    return _redirect(resource, "deactivated", code)


@router.post("/users/{item_id}/reset-password", response_class=HTMLResponse)
async def master_data_reset_password(
    request: Request,
    item_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Admin đặt mật khẩu tạm cho người dùng (buộc đổi ở lần đăng nhập sau)."""
    denied = _guard(request, user)
    if denied:
        return denied
    form = await request.form()
    code = str(form.get("_code") or "")
    temp_password = str(form.get("temp_password") or "")
    errors: list[str] = []
    if len(temp_password) < TEMP_PASSWORD_MIN:
        errors.append(f"Mật khẩu tạm cần tối thiểu {TEMP_PASSWORD_MIN} ký tự.")
    else:
        try:
            ApiClient(token=get_session_token(request)).post(
                f"/users/{quote(item_id, safe='')}/reset-password",
                json_data={"temp_password": temp_password},
            )
            return _redirect("users", "password_reset", code)
        except ClientApiError as exc:
            errors = _api_errors(exc)
    api = ApiClient(token=get_session_token(request))
    try:
        item = api.get(f"/users/{quote(item_id, safe='')}").get("data") or {}
    except ClientApiError as exc:
        return _render(request, user, "users", status_code=400, error=_error(exc))
    state = {
        "mode": "update",
        "item_id": item_id,
        "values": values_from_item("users", item),
        "errors": errors,
        "code": code,
    }
    return _render(request, user, "users", state, status_code=400)
