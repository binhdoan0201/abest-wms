"""Web Controller cho phân hệ Xuất kho (Outbound)."""

import html
from typing import Any

from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from client.app.core.api_client import ApiClient, ClientApiError
from client.app.core.auth_guard import build_user_menu, get_current_user
from client.app.core.formatting import format_qty, vi_label
from client.app.core.session import get_session_token

router = APIRouter(tags=["Outbound Views"])


def get_templates(request: Request) -> Jinja2Templates:
    templates: Jinja2Templates = request.app.state.templates
    return templates


def _v(v: int | None) -> dict[str, int]:
    return {"version_no": v} if v is not None else {}


def _extract_perms(user: dict[str, Any]) -> set[str]:
    perms: set[str] = set()
    for p in user.get("permissions", []):
        if isinstance(p, dict):
            c = p.get("permission_code") or p.get("code") or ""
            if c:
                perms.add(c)
        elif isinstance(p, str):
            perms.add(p)
    return perms


def _extract_api_error(exc: object) -> dict[str, str]:
    code = getattr(exc, "code", None) or getattr(exc, "error_code", None) or "API_ERROR"
    message = getattr(exc, "message", None) or str(exc)
    return {"code": str(code), "message": str(message)}


def _is_forbidden_error(exc: object) -> bool:
    status = getattr(exc, "http_status", None)
    if status is None:
        status = getattr(exc, "status_code", None)
    return status == 403


def _record_api_error(errors_out: list[dict[str, str]] | None, exc: object) -> None:
    if errors_out is None or _is_forbidden_error(exc):
        return
    err = _extract_api_error(exc)
    if not any(
        e.get("code") == err["code"] and e.get("message") == err["message"] for e in errors_out
    ):
        errors_out.append(err)


def _load_active_reason_codes(api: ApiClient) -> list[dict[str, Any]]:
    try:
        items = api.get("/reason-codes", params={"is_active": "true", "page_size": 100}).get(
            "data", []
        )
        if isinstance(items, list) and items:
            return items
    except ClientApiError:
        # Tra cứu phụ danh mục lý do: giữ danh sách mặc định khi lỗi API để không chặn thao tác
        pass
    return [
        {"reason_code": "DISCREPANCY_SHORT", "description": "Giao thiếu số lượng"},
        {"reason_code": "DAMAGED_TRANSIT", "description": "Hàng hư hỏng"},
        {"reason_code": "EXPIRED_LOT", "description": "Hàng cận/hết hạn"},
    ]


def _format_pick_session_option(row: dict[str, Any]) -> dict[str, str]:
    sid = str(row.get("pick_session_id") or row.get("session_id") or row.get("id") or "").strip()
    code = str(
        row.get("pick_session_code")
        or row.get("session_code")
        or row.get("pick_number")
        or row.get("order_number")
        or "–"
    ).strip()
    status = str(row.get("status") or row.get("session_status") or "").strip()
    label = f"{code} ({status})" if status else code
    return {"id": sid, "label": label}


def _pick_session_label_from_detail(detail: dict[str, Any] | None, fallback_id: str) -> str:
    if isinstance(detail, dict):
        lines = detail.get("lines") or []
        if isinstance(lines, list):
            for line in lines:
                if isinstance(line, dict):
                    erp_no = str(line.get("erp_order_number") or "").strip()
                    if erp_no:
                        return f"Soạn đơn {erp_no}"
        for key in ("erp_order_number", "pick_session_code", "session_code"):
            val = str(detail.get(key) or "").strip()
            if val:
                return f"Soạn đơn {val}" if key == "erp_order_number" else val
    return "Phiên soạn"


def _format_expiry_date(raw_val: Any) -> str:
    if not raw_val:
        return ""
    s = str(raw_val).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        yyyy, mm, dd = s[:4], s[5:7], s[8:10]
        return f"{dd}/{mm}/{yyyy}"
    return s


def _load_lot_and_location_maps(api: ApiClient) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    lot_map: dict[str, dict[str, str]] = {}
    loc_map: dict[str, str] = {}
    page_size = 100
    max_pages = 50
    for endpoint, target in (("/lots", "lot"), ("/locations", "loc")):
        for page in range(1, max_pages + 1):
            try:
                raw = api.get(endpoint, params={"page": page, "page_size": page_size}).get(
                    "data", []
                )
            except ClientApiError:
                # Chỉ dùng tra mã lô/vị trí phụ: dừng khi lỗi API
                break
            rows = raw.get("items", []) if isinstance(raw, dict) else raw
            if not isinstance(rows, list) or not rows:
                break
            for row in rows:
                if not isinstance(row, dict):
                    continue
                if target == "lot":
                    lid = str(row.get("lot_id") or row.get("id") or "").strip()
                    if not lid:
                        continue
                    code = str(row.get("lot_code") or row.get("lot_number") or "").strip()
                    exp_raw = (
                        row.get("expiry_date")
                        or row.get("exp_date")
                        or row.get("expiration_date")
                        or ""
                    )
                    lot_map[lid] = {"code": code, "expiry": _format_expiry_date(exp_raw)}
                else:
                    loc_id = str(row.get("location_id") or row.get("id") or "").strip()
                    loc_code = str(row.get("location_code") or row.get("code") or "").strip()
                    if loc_id and loc_code:
                        loc_map[loc_id] = loc_code
            if len(rows) < page_size:
                break
    return lot_map, loc_map


def _enrich_pick_session(
    session_data: Any,
    fallback_id: str = "",
    lot_map: dict[str, dict[str, str]] | None = None,
    loc_map: dict[str, str] | None = None,
) -> Any:
    if not isinstance(session_data, dict):
        return session_data
    sid = str(session_data.get("pick_session_id") or fallback_id or "").strip()
    label = _pick_session_label_from_detail(session_data, sid)
    enriched = dict(session_data)
    enriched["display_label"] = label
    if not str(enriched.get("pick_session_code") or "").strip():
        enriched["pick_session_code"] = label

    l_map = lot_map or {}
    c_map = loc_map or {}
    raw_lines = enriched.get("lines")
    if isinstance(raw_lines, list):
        new_lines = []
        for line in raw_lines:
            if not isinstance(line, dict):
                new_lines.append(line)
                continue
            item = dict(line)
            loc_code = str(item.get("source_location_code") or "").strip()
            if not loc_code:
                loc_id = str(item.get("source_location_id") or "").strip()
                loc_code = c_map.get(loc_id, "–" if loc_id else "")
            item["source_location_code"] = loc_code

            lot_id = str(item.get("actual_lot_id") or item.get("suggested_lot_id") or "").strip()
            lot_info = l_map.get(lot_id, {})
            lot_code = str(
                item.get("lot_code")
                or item.get("lot_number")
                or lot_info.get("code")
                or ("–" if lot_id else "")
            ).strip()
            exp_text = _format_expiry_date(
                item.get("expiry_date") or item.get("exp_date") or lot_info.get("expiry") or ""
            )
            item["lot_code"] = lot_code
            item["expiry_display"] = exp_text

            parts = []
            if loc_code:
                parts.append(loc_code)
            if lot_code:
                parts.append(f"Lô {lot_code}")
            if exp_text:
                parts.append(f"HSD {exp_text}")
            sku_name = str(item.get("sku_name") or "").strip()
            if sku_name:
                parts.append(sku_name)
            item["fefo_summary"] = " · ".join(parts)
            new_lines.append(item)
        enriched["lines"] = new_lines
    return enriched


def _load_pick_session_pickers(
    api: ApiClient,
    errors_out: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    users_raw: list[Any] = []
    local_errors: list[dict[str, str]] = []
    fallback_ok = False

    def _extract_users(payload: dict[str, Any]) -> list[Any]:
        data = payload.get("data")
        if isinstance(data, list):
            return list(data)
        if isinstance(data, dict):
            items = data.get("items")
            if isinstance(items, list):
                return list(items)
        return []

    try:
        users_raw = _extract_users(api.get("/users", params={"page_size": 100}))
    except ClientApiError as exc:
        if exc.http_status != 403:
            _record_api_error(local_errors, exc)

    if not users_raw:
        try:
            fallback_users = _extract_users(api.get("/users"))
            fallback_ok = True
            if fallback_users:
                users_raw = fallback_users
                local_errors.clear()
        except ClientApiError as exc2:
            if exc2.http_status != 403:
                _record_api_error(local_errors, exc2)

    pickers: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for row in users_raw:
        if not isinstance(row, dict):
            continue
        if row.get("is_active") is False or row.get("can_receive_tasks") is False:
            continue
        uid = str(row.get("user_id") or row.get("id") or row.get("sub") or "").strip()
        if not uid or uid in seen_ids:
            continue
        full_name = str(row.get("full_name") or row.get("name") or "").strip()
        username = str(row.get("username") or "").strip()
        role_code = (
            str(row.get("role_code") or row.get("role") or "").strip().lower().replace("_", "-")
        )
        if role_code and role_code != "nv-soan":
            continue
        label = full_name or username or "–"
        if username and full_name and username != full_name:
            label = f"{full_name} ({username})"
        seen_ids.add(uid)
        pickers.append({"id": uid, "label": label})

    if not pickers and not fallback_ok and local_errors:
        for err in local_errors:
            _record_api_error(
                errors_out,
                ClientApiError(
                    code=err["code"],
                    message=err["message"],
                    http_status=500,
                ),
            )

    return pickers


def _build_orders_table_context(
    request: Request,
    api: ApiClient,
    user: dict[str, Any],
    *,
    flash_msg: str | None = None,
    api_error: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        orders = api.get("/outbound-orders").get("data", [])
    except ClientApiError as exc:
        orders = []
        if not _is_forbidden_error(exc) and api_error is None:
            api_error = _extract_api_error(exc)
    picker_errors: list[dict[str, str]] = []
    pickers = _load_pick_session_pickers(api, errors_out=picker_errors)
    if api_error is None and picker_errors:
        api_error = picker_errors[0]
    return {
        "request": request,
        "perms": _extract_perms(user),
        "orders": orders,
        "pickers": pickers,
        "flash_msg": flash_msg,
        "api_error": api_error,
    }


def _load_pick_session_options(
    api: ApiClient,
    user: dict[str, Any],
    current_session_id: str = "",
    current_session: dict[str, Any] | None = None,
    errors_out: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    options: list[dict[str, str]] = []
    seen: set[str] = set()
    user_id = str(user.get("user_id") or user.get("id") or user.get("sub") or "").strip()
    params: dict[str, Any] = {"task_type": "PICKING", "page_size": 100}
    if user_id:
        params["assigned_to"] = user_id

    closed_statuses = {"COMPLETED", "DONE", "CANCELLED", "CLOSED"}

    try:
        raw = api.get("/tasks", params=params).get("data", [])
        if isinstance(raw, list):
            for row in raw:
                if not isinstance(row, dict):
                    continue
                task_type = str(row.get("task_type") or "").strip().upper()
                ref_doc_type = str(row.get("ref_doc_type") or "").strip().upper()
                status = str(row.get("status") or "").strip().upper()
                if task_type and task_type != "PICKING":
                    continue
                if ref_doc_type and ref_doc_type != "PICK_SESSION":
                    continue
                if status in closed_statuses:
                    continue
                sid = str(row.get("ref_doc_id") or "").strip()
                if not sid or sid in seen:
                    continue

                detail: dict[str, Any] | None = None
                if (
                    isinstance(current_session, dict)
                    and str(current_session.get("pick_session_id") or "").strip() == sid
                ):
                    detail = current_session
                else:
                    try:
                        d_raw = api.get(f"/pick-sessions/{sid}").get("data")
                        if isinstance(d_raw, dict):
                            detail = d_raw
                    except ClientApiError:
                        # Chỉ tra chi tiết từng phiên để lấy nhãn; bỏ qua nếu lỗi chi tiết một phiên
                        detail = None

                label = _pick_session_label_from_detail(detail, sid)
                seen.add(sid)
                options.append({"id": sid, "label": label})
    except ClientApiError as exc:
        _record_api_error(errors_out, exc)

    if current_session_id and current_session_id not in seen:
        label = _pick_session_label_from_detail(current_session, current_session_id)
        seen.add(current_session_id)
        options.insert(0, {"id": current_session_id, "label": label})

    return options


def _render_403(
    request: Request,
    user: dict[str, Any],
    menu: list[dict[str, Any]],
    msg: str = "Không có quyền truy cập màn hình này",
    code: str = "FORBIDDEN",
) -> Response:
    ctx = {"request": request, "user": user, "menu": menu, "error_msg": msg, "error_code": code}
    return get_templates(request).TemplateResponse(
        request=request, name="_base/403.html", context=ctx, status_code=403
    )


@router.get("/outbound", response_class=HTMLResponse)
def outbound_page(
    request: Request,
    status: str | None = None,
    session_id: str | None = None,
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    templates = get_templates(request)
    api = ApiClient(token=get_session_token(request))
    menu = build_user_menu(user)
    perms = _extract_perms(user)
    if "QL-2.1" not in perms and "SO-1" not in perms and "DG-1" not in perms:
        return _render_403(request, user, menu, "Không có quyền truy cập phân hệ Xuất kho")
    orders, pick_session = [], None
    orders_api_error: dict[str, Any] | None = None
    pick_api_error: dict[str, Any] | None = None
    selected_session_id = (session_id or "").strip()
    lot_map, loc_map = (
        _load_lot_and_location_maps(api) if ("SO-1" in perms and selected_session_id) else ({}, {})
    )
    if "QL-2.1" in perms:
        try:
            q = f"/outbound-orders?status={status}" if status else "/outbound-orders"
            orders = api.get(q).get("data", [])
        except ClientApiError as exc:
            if exc.http_status == 403:
                return _render_403(request, user, menu, exc.message, exc.code)
            if not _is_forbidden_error(exc):
                orders_api_error = _extract_api_error(exc)
    if selected_session_id and "SO-1" in perms:
        try:
            pick_session = _enrich_pick_session(
                api.get(f"/pick-sessions/{selected_session_id}").get("data"),
                selected_session_id,
                lot_map,
                loc_map,
            )
        except ClientApiError as exc:
            if not _is_forbidden_error(exc):
                pick_api_error = _extract_api_error(exc)
    pick_opt_errors: list[dict[str, str]] = []
    pick_sessions = (
        _load_pick_session_options(
            api, user, selected_session_id, pick_session, errors_out=pick_opt_errors
        )
        if "SO-1" in perms
        else []
    )
    picker_errors: list[dict[str, str]] = []
    pickers = _load_pick_session_pickers(api, errors_out=picker_errors)
    has_page_error = orders_api_error is not None or pick_api_error is not None
    if not has_page_error and pick_opt_errors:
        pick_api_error = pick_opt_errors[0]
        has_page_error = True
    # Picker gắn với bảng đơn (QL-2.1); gán khi chưa có lỗi khác
    if not has_page_error and picker_errors:
        orders_api_error = picker_errors[0]
        has_page_error = True
    # Bỏ _load_packing_lookups ở /outbound (lỗi hiện ở /outbound/packing)
    pack_api_error: dict[str, str] | None = None
    return templates.TemplateResponse(
        request=request,
        name="outbound/index.html",
        context={
            "request": request,
            "user": user,
            "menu": menu,
            "active_menu": "outbound",
            "role_code": user.get("role_code", ""),
            "perms": perms,
            "orders": orders,
            "pickers": pickers,
            "selected_status": status or "",
            "pick_session": pick_session,
            "pick_sessions": pick_sessions,
            "session_id": selected_session_id,
            "pick_action_url": "/outbound",
            "reason_codes": _load_active_reason_codes(api),
            "orders_api_error": orders_api_error,
            "pick_api_error": pick_api_error,
            "pack_api_error": pack_api_error,
        },
    )


@router.get("/outbound/picking", response_class=HTMLResponse)
def outbound_picking_page(
    request: Request,
    session_id: str | None = None,
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Màn hình chuyên biệt cho NV Soạn hàng (C-08)."""
    templates = get_templates(request)
    api = ApiClient(token=get_session_token(request))
    menu = build_user_menu(user)
    perms = _extract_perms(user)
    if "SO-1" not in perms:
        return _render_403(request, user, menu, "Chỉ nhân viên soạn hàng mới có quyền truy cập")
    pick_session, api_error = None, None
    selected_session_id = (session_id or "").strip()
    lot_map, loc_map = _load_lot_and_location_maps(api) if selected_session_id else ({}, {})
    if selected_session_id:
        try:
            pick_session = _enrich_pick_session(
                api.get(f"/pick-sessions/{selected_session_id}").get("data"),
                selected_session_id,
                lot_map,
                loc_map,
            )
        except ClientApiError as exc:
            api_error = {"code": exc.code, "message": exc.message}
    pick_opt_errors: list[dict[str, str]] = []
    pick_sessions = _load_pick_session_options(
        api, user, selected_session_id, pick_session, errors_out=pick_opt_errors
    )
    if api_error is None and pick_opt_errors:
        api_error = pick_opt_errors[0]
    return templates.TemplateResponse(
        request=request,
        name="outbound/picking.html",
        context={
            "request": request,
            "user": user,
            "menu": menu,
            "active_menu": "outbound",
            "perms": perms,
            "pick_session": pick_session,
            "pick_sessions": pick_sessions,
            "session_id": selected_session_id,
            "pick_action_url": "/outbound/picking",
            "api_error": api_error,
        },
    )


def _format_packing_order_option(order: dict[str, Any]) -> dict[str, str]:
    order_id = str(order.get("order_id") or order.get("outbound_order_id") or order.get("id") or "")
    order_no = str(
        order.get("erp_order_number") or order.get("order_number") or order.get("order_code") or "–"
    )
    customer = str(
        order.get("customer_name")
        or order.get("customer")
        or order.get("receiver_name")
        or order.get("ship_to_name")
        or ""
    ).strip()
    label = f"{order_no} – {customer}" if customer else order_no
    status = str(order.get("status") or order.get("order_status") or "")
    return {"id": order_id, "label": label, "status": status}


def _format_gi_option(gi: dict[str, Any]) -> dict[str, str]:
    gi_id = str(gi.get("gi_id") or gi.get("goods_issue_id") or gi.get("id") or "").strip()
    gi_no = str(
        gi.get("gi_number") or gi.get("gi_code") or gi.get("document_number") or "–"
    ).strip()
    status = str(gi.get("status") or gi.get("gi_status") or "").strip()
    waybill = str(gi.get("tms_waybill_code") or "").strip()
    parts = [gi_no]
    if status:
        parts.append(status)
    if waybill:
        parts.append(f"WB: {waybill}")
    label = " – ".join(parts) if len(parts) > 1 else gi_no
    return {"id": gi_id, "label": label, "gi_number": gi_no, "status": status}


def _load_gi_options(
    api: ApiClient,
    order_id: str = "",
    gi_info: dict[str, Any] | None = None,
    selected_gi_id: str = "",
    skip_order_lookup: bool = False,
    errors_out: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    options: list[dict[str, str]] = []
    seen: set[str] = set()

    if order_id and not skip_order_lookup:
        try:
            order_data = api.get(f"/outbound-orders/{order_id}").get("data", {})
            if isinstance(order_data, dict):
                pkgs = order_data.get("packages") or []
                if isinstance(pkgs, list):
                    for pkg in pkgs:
                        if not isinstance(pkg, dict):
                            continue
                        gid = str(pkg.get("gi_id") or "").strip()
                        if not gid or gid in seen:
                            continue
                        gi_no = str(pkg.get("gi_number") or "–").strip()
                        seen.add(gid)
                        options.append({"id": gid, "label": gi_no})
        except ClientApiError as exc:
            if not skip_order_lookup:
                _record_api_error(errors_out, exc)

    if isinstance(gi_info, dict):
        gid = str(gi_info.get("gi_id") or "").strip()
        if gid:
            gi_no = str(gi_info.get("gi_number") or "–").strip()
            if gid not in seen:
                seen.add(gid)
                options.insert(0, {"id": gid, "label": gi_no})

    sel_gid = selected_gi_id.strip()
    if sel_gid and sel_gid not in seen:
        seen.add(sel_gid)
        options.insert(0, {"id": sel_gid, "label": "Phiếu GI"})

    return options


def _load_packing_lookups(
    api: ApiClient,
    selected_order_id: str = "",
    gi_info: dict[str, Any] | None = None,
    selected_gi_id: str = "",
    skip_order_lookup: bool = False,
    errors_out: list[dict[str, str]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, str]], list[dict[str, str]]]:
    boxes: list[dict[str, Any]] = []
    vehs: list[dict[str, Any]] = []
    orders: list[dict[str, str]] = []
    try:
        raw_b = api.get("/box-types", params={"page_size": 100}).get("data", [])
        if isinstance(raw_b, list):
            boxes = raw_b
    except ClientApiError:
        # Tra cứu phụ danh mục loại thùng
        pass
    try:
        raw_v = api.get("/vehicles", params={"is_active": "true", "page_size": 100}).get("data", [])
        if isinstance(raw_v, list):
            vehs = raw_v
    except ClientApiError:
        # Tra cứu phụ danh mục phương tiện
        pass
    seen: set[str] = set()
    for st in ("PICKED", "PACKING", "WAITING_WAYBILL", "READY_TO_SHIP"):
        try:
            raw_o = api.get("/outbound-orders", params={"status": st, "page_size": 100}).get(
                "data", []
            )
            if isinstance(raw_o, list):
                for row in raw_o:
                    if isinstance(row, dict):
                        opt = _format_packing_order_option(row)
                        if opt["id"] and opt["id"] not in seen:
                            seen.add(opt["id"])
                            orders.append(opt)
        except ClientApiError as exc:
            _record_api_error(errors_out, exc)
    gi_options = _load_gi_options(
        api,
        order_id=selected_order_id,
        gi_info=gi_info,
        selected_gi_id=selected_gi_id,
        skip_order_lookup=skip_order_lookup,
        errors_out=errors_out,
    )
    return boxes, vehs, orders, gi_options


@router.get("/outbound/packing", response_class=HTMLResponse)
def outbound_packing_page(
    request: Request,
    order_id: str | None = None,
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Màn hình chuyên biệt cho NV Đóng gói & Xuất hàng GI (C-08)."""
    menu = build_user_menu(user)
    perms = _extract_perms(user)
    if "DG-1" not in perms:
        return _render_403(request, user, menu, "Chỉ nhân viên đóng gói mới có quyền truy cập")
    api = ApiClient(token=get_session_token(request))
    selected_oid = (order_id or "").strip()
    pack_errors: list[dict[str, str]] = []
    box_types, vehicles, packing_orders, gi_options = _load_packing_lookups(
        api, selected_order_id=selected_oid, errors_out=pack_errors
    )
    pack_api_error = pack_errors[0] if pack_errors else None
    return get_templates(request).TemplateResponse(
        request=request,
        name="outbound/packing.html",
        context={
            "request": request,
            "user": user,
            "menu": menu,
            "active_menu": "outbound",
            "perms": perms,
            "api_error": pack_api_error,
            "box_types": box_types,
            "vehicles": vehicles,
            "packing_orders": packing_orders,
            "gi_options": gi_options,
            "selected_order_id": selected_oid,
            "selected_gi_id": "",
            "gi_info": None,
        },
    )


@router.get("/outbound/pack-and-ship/gi-options", response_class=HTMLResponse)
def outbound_pack_gi_options_htmx(
    request: Request,
    order_id: str = "",
    gi_id: str = "",
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    api = ApiClient(token=get_session_token(request))
    selected_oid = order_id.strip()
    selected_gid = gi_id.strip()
    gi_errors: list[dict[str, str]] = []
    gi_options = _load_gi_options(
        api, order_id=selected_oid, selected_gi_id=selected_gid, errors_out=gi_errors
    )
    parts = ['<option value="">-- Chọn phiếu GI --</option>']
    for opt in gi_options:
        opt_id = str(opt.get("id") or "")
        opt_label = str(opt.get("label") or "")
        sel = " selected" if opt_id == selected_gid else ""
        safe_id = html.escape(opt_id, quote=True)
        safe_label = html.escape(opt_label, quote=False)
        parts.append(f'<option value="{safe_id}"{sel}>{safe_label}</option>')
    if gi_errors:
        err_text = html.escape(f"⚠ [{gi_errors[0]['code']}] {gi_errors[0]['message']}", quote=False)
        parts.append(f'<option value="" disabled>{err_text}</option>')
    return HTMLResponse(content="\n".join(parts))


@router.post("/outbound/orders/{order_id}/allocate", response_class=HTMLResponse)
def outbound_allocate_htmx(
    request: Request,
    order_id: str,
    strategy: str = Form(default="FEFO"),
    version_no: int | None = Form(default=None),
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    api = ApiClient(token=get_session_token(request))
    flash_msg, api_error = None, None
    warning_msg: str | None = None
    try:
        alloc_res = api.post(
            f"/outbound-orders/{order_id}/allocate",
            json_data={"strategy": strategy, **_v(version_no)},
        ).get("data", {})
        if not isinstance(alloc_res, dict):
            alloc_res = {}
        has_shortage = bool(alloc_res.get("has_shortage"))
        order_st = str(alloc_res.get("status") or "").strip().upper()
        allocs = alloc_res.get("allocations") or []
        lot_map, loc_map = _load_lot_and_location_maps(api)
        reserved_parts: list[str] = []
        if isinstance(allocs, list):
            for a in allocs:
                if not isinstance(a, dict):
                    continue
                qty_raw = a.get("qty_allocated")
                qty_a = (
                    format_qty(qty_raw)
                    if qty_raw is not None and str(qty_raw).strip() != ""
                    else ""
                )
                loc_id = str(a.get("location_id") or "").strip()
                lot_id = str(a.get("lot_id") or "").strip()
                loc_label = str(
                    a.get("location_code") or loc_map.get(loc_id) or ("–" if loc_id else "")
                ).strip()
                lot_label = str(
                    a.get("lot_code")
                    or lot_map.get(lot_id, {}).get("code")
                    or ("–" if lot_id else "")
                ).strip()
                piece = f"Giữ {qty_a}" if qty_a else "Đã giữ"
                if loc_label:
                    piece += f" tại {loc_label}"
                if lot_label:
                    piece += f", lô {lot_label}"
                reserved_parts.append(piece)
        if has_shortage or order_st == "ON_HOLD":
            detail_txt = f" ({'; '.join(reserved_parts)})" if reserved_parts else ""
            warning_msg = f"Cảnh báo thiếu tồn kho — đơn tạm dừng chờ hàng{detail_txt}."
        else:
            detail_txt = f": {'; '.join(reserved_parts)}" if reserved_parts else "!"
            flash_msg = f"Đã cấp phát tồn kho thành công{detail_txt}"
    except ClientApiError as exc:
        api_error = {"code": exc.code, "message": exc.message}
    ctx = _build_orders_table_context(
        request,
        api,
        user,
        flash_msg=flash_msg,
        api_error=api_error,
    )
    if warning_msg:
        ctx["warning_msg"] = warning_msg
    return get_templates(request).TemplateResponse(
        request=request, name="outbound/_orders_table.html", context=ctx
    )


@router.post("/outbound/pick-sessions/create", response_class=HTMLResponse)
def outbound_create_pick_htmx(
    request: Request,
    order_id: str = Form(...),
    pick_mode: str = Form(default="SINGLE_ORDER"),
    picker_user_id: str = Form(default=""),
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    api = ApiClient(token=get_session_token(request))
    if not picker_user_id.strip():
        ctx = _build_orders_table_context(
            request,
            api,
            user,
            api_error={
                "code": "PICKER_REQUIRED",
                "message": "Vui lòng chọn người soạn hàng trước khi tạo phiên soạn.",
            },
        )
        return get_templates(request).TemplateResponse(
            request=request, name="outbound/_orders_table.html", context=ctx
        )
    flash_msg, api_error = None, None
    payload: dict[str, Any] = {"order_ids": [order_id], "pick_mode": pick_mode}
    payload["picker_user_id"] = picker_user_id.strip()
    try:
        res = api.post("/pick-sessions", json_data=payload).get("data", {})
        created_sid = str(res.get("pick_session_id") or "").strip()
        created_detail: dict[str, Any] | None = None
        if created_sid:
            try:
                d_raw = api.get(f"/pick-sessions/{created_sid}").get("data")
                if isinstance(d_raw, dict):
                    created_detail = d_raw
            except ClientApiError:
                created_detail = None
        created_label = _pick_session_label_from_detail(created_detail, created_sid)
        flash_msg = f"Đã tạo phiên soạn {created_label}!"
    except ClientApiError as exc:
        api_error = {"code": exc.code, "message": exc.message}
    ctx = _build_orders_table_context(
        request,
        api,
        user,
        flash_msg=flash_msg,
        api_error=api_error,
    )
    return get_templates(request).TemplateResponse(
        request=request, name="outbound/_orders_table.html", context=ctx
    )


@router.post(
    "/outbound/pick-sessions/{pick_session_id}/lines/{pick_line_id}/confirm",
    response_class=HTMLResponse,
)
def outbound_confirm_pick_htmx(
    request: Request,
    pick_session_id: str,
    pick_line_id: str,
    qty_picked: str = Form(...),
    target_tote_barcode: str = Form(default=""),
    version_no: int | None = Form(default=None),
    pick_action_url: str = Form(default="/outbound"),
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    api = ApiClient(token=get_session_token(request))
    flash_msg, api_error, ps = None, None, None
    payload: dict[str, Any] = {"qty_picked": qty_picked, **_v(version_no)}
    if target_tote_barcode.strip():
        payload["target_tote_barcode"] = target_tote_barcode.strip()
    try:
        api.post(
            f"/pick-sessions/{pick_session_id}/lines/{pick_line_id}/confirm", json_data=payload
        )
        flash_msg = "Đã xác nhận soạn dòng hàng!"
    except ClientApiError as exc:
        api_error = {"code": exc.code, "message": exc.message}
    try:
        lot_map, loc_map = _load_lot_and_location_maps(api)
        ps = _enrich_pick_session(
            api.get(f"/pick-sessions/{pick_session_id}").get("data"),
            pick_session_id,
            lot_map,
            loc_map,
        )
    except ClientApiError as exc:
        if not _is_forbidden_error(exc) and api_error is None:
            api_error = _extract_api_error(exc)
    opt_errors: list[dict[str, str]] = []
    pick_sessions = _load_pick_session_options(
        api, user, pick_session_id, ps, errors_out=opt_errors
    )
    if api_error is None and opt_errors:
        api_error = opt_errors[0]
    ctx = {
        "request": request,
        "pick_session": ps,
        "pick_sessions": pick_sessions,
        "session_id": pick_session_id,
        "pick_action_url": pick_action_url,
        "reason_codes": _load_active_reason_codes(api),
        "flash_msg": flash_msg,
        "api_error": api_error,
    }
    return get_templates(request).TemplateResponse(
        request=request, name="outbound/_pick_panel.html", context=ctx
    )


@router.post(
    "/outbound/pick-sessions/{pick_session_id}/lines/{pick_line_id}/exception",
    response_class=HTMLResponse,
)
def outbound_exception_pick_htmx(
    request: Request,
    pick_session_id: str,
    pick_line_id: str,
    exception_type: str = Form(default="EXCEPTION_SHORT"),
    exception_reason: str = Form(...),
    qty_actual: str = Form(default="0"),
    version_no: int = Form(default=1),
    pick_action_url: str = Form(default="/outbound"),
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    api = ApiClient(token=get_session_token(request))
    flash_msg, api_error, ps = None, None, None
    payload: dict[str, Any] = {
        "exception_type": exception_type,
        "exception_reason": exception_reason.strip(),
        "qty_actual": qty_actual,
        "version_no": version_no,
    }
    try:
        api.post(
            f"/pick-sessions/{pick_session_id}/lines/{pick_line_id}/exception",
            json_data=payload,
        )
        flash_msg = "Đã ghi nhận ngoại lệ dòng soạn hàng!"
    except ClientApiError as exc:
        api_error = {"code": exc.code, "message": exc.message}
    try:
        lot_map, loc_map = _load_lot_and_location_maps(api)
        ps = _enrich_pick_session(
            api.get(f"/pick-sessions/{pick_session_id}").get("data"),
            pick_session_id,
            lot_map,
            loc_map,
        )
    except ClientApiError as exc:
        if not _is_forbidden_error(exc) and api_error is None:
            api_error = _extract_api_error(exc)
    opt_errors: list[dict[str, str]] = []
    pick_sessions = _load_pick_session_options(
        api, user, pick_session_id, ps, errors_out=opt_errors
    )
    if api_error is None and opt_errors:
        api_error = opt_errors[0]
    ctx = {
        "request": request,
        "pick_session": ps,
        "pick_sessions": pick_sessions,
        "session_id": pick_session_id,
        "pick_action_url": pick_action_url,
        "reason_codes": _load_active_reason_codes(api),
        "flash_msg": flash_msg,
        "api_error": api_error,
    }
    resp: Response = request.app.state.templates.TemplateResponse(
        request=request, name="outbound/_pick_panel.html", context=ctx
    )
    return resp


@router.post("/outbound/pack-and-ship", response_class=HTMLResponse)
def outbound_pack_ship_htmx(
    request: Request,
    action: str = Form(...),
    order_id: str = Form(default=""),
    gi_id: str = Form(default=""),
    box_type_id: str = Form(default=""),
    weight_kg: str = Form(default="1.0"),
    vehicle_id: str = Form(default=""),
    driver_signature_data: str = Form(default=""),
    version_no: int | None = Form(default=None),
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    api = ApiClient(token=get_session_token(request))
    flash_msg, api_error, gi_info = None, None, None
    skip_order_lookup = False
    selected_order_id = order_id.strip()
    selected_gi_id = gi_id.strip()
    try:
        if action == "package":
            payload = {"weight_kg": weight_kg, **_v(version_no)}
            if box_type_id.strip():
                payload["box_type_id"] = box_type_id.strip()
            res = api.post(f"/outbound-orders/{order_id.strip()}/packages", json_data=payload).get(
                "data", {}
            )
            lbl = res.get("package_barcode") or res.get("package_id") or ""
            flash_msg = "Đã tạo kiện đóng gói" + (f" {lbl}" if lbl else "")
        elif action == "create_gi":
            payload = {"order_id": order_id.strip(), **_v(version_no)}
            if vehicle_id.strip():
                payload["vehicle_id"] = vehicle_id.strip()
            res = api.post("/goods-issues", json_data=payload).get("data", {})
            wb_text = res.get("tms_waybill_code") or "chờ vận đơn"
            ord_status = res.get("order_status") or res.get("status") or ""
            created_gi_id = str(res.get("gi_id") or "").strip()
            created_gi_no = str(res.get("gi_number") or "").strip()
            gi_info = {
                "gi_id": created_gi_id,
                "gi_number": created_gi_no,
                "order_status": ord_status,
                "waybill_text": wb_text,
            }
            if created_gi_id:
                selected_gi_id = created_gi_id
            flash_msg = f"Đã lập phiếu GI {created_gi_no} — Vận đơn TMS: {wb_text}"
        elif action == "confirm_gi":
            signer = driver_signature_data.strip()
            if not signer:
                api_error = {
                    "code": "DRIVER_SIGNATURE_REQUIRED",
                    "message": "Vui lòng nhập họ tên tài xế để xác nhận ký giao hàng.",
                }
            else:
                res = api.post(
                    f"/goods-issues/{selected_gi_id}/confirm",
                    json_data={"driver_signature_data": signer, **_v(version_no)},
                ).get("data", {})
                if not isinstance(res, dict):
                    res = {}
                confirmed_gi_id = str(res.get("gi_id") or selected_gi_id).strip()
                confirmed_gi_no = str(res.get("gi_number") or "–").strip()
                final_status = str(res.get("order_status") or "SHIPPED").strip() or "SHIPPED"
                wb_text = str(res.get("tms_waybill_code") or "").strip() or "chờ vận đơn"
                if confirmed_gi_id:
                    selected_gi_id = confirmed_gi_id
                gi_info = {
                    "gi_id": confirmed_gi_id,
                    "gi_number": confirmed_gi_no,
                    "order_status": final_status,
                    "waybill_text": wb_text,
                }
                flash_msg = f"Đã xuất kho {confirmed_gi_no} — {vi_label(final_status)} — {wb_text}"
                skip_order_lookup = True
    except ClientApiError as exc:
        if exc.code == "OUTBOUND_WAYBILL_REQUIRED":
            api_error = {
                "code": exc.code,
                "message": (
                    "Chưa có mã vận đơn TMS cho phiếu xuất kho này. "
                    "Vui lòng cập nhật vận đơn trước khi xác nhận xuất hàng."
                ),
            }
        else:
            api_error = {"code": exc.code, "message": exc.message}
    if gi_info is None and selected_gi_id:
        gi_info = {
            "gi_id": selected_gi_id,
            "gi_number": "–",
            "order_status": "",
            "waybill_text": "chờ vận đơn",
        }
    lookup_errors: list[dict[str, str]] = []
    box_types, vehicles, packing_orders, gi_options = _load_packing_lookups(
        api,
        selected_order_id=selected_order_id,
        gi_info=gi_info,
        selected_gi_id=selected_gi_id,
        skip_order_lookup=skip_order_lookup,
        errors_out=lookup_errors,
    )
    if gi_info is not None and gi_info.get("gi_number") in ("", "–"):
        matched_label = next(
            (
                str(o.get("label") or "").strip()
                for o in gi_options
                if str(o.get("id") or "").strip() == selected_gi_id
            ),
            "",
        )
        if matched_label and matched_label not in ("Phiếu GI", "–"):
            gi_info["gi_number"] = matched_label
    if gi_info is not None and not str(gi_info.get("order_status") or "").strip():
        matched_order = next(
            (o for o in packing_orders if str(o.get("id") or "").strip() == selected_order_id),
            None,
        )
        fallback_status = str((matched_order or {}).get("status") or "").strip()
        if (
            not fallback_status
            and api_error is not None
            and api_error.get("code") == "OUTBOUND_WAYBILL_REQUIRED"
        ):
            fallback_status = "WAITING_WAYBILL"
        if fallback_status:
            gi_info["order_status"] = fallback_status
    if api_error is None and lookup_errors:
        api_error = lookup_errors[0]
    ctx = {
        "request": request,
        "flash_msg": flash_msg,
        "api_error": api_error,
        "box_types": box_types,
        "vehicles": vehicles,
        "packing_orders": packing_orders,
        "gi_options": gi_options,
        "selected_order_id": selected_order_id,
        "selected_gi_id": selected_gi_id,
        "gi_info": gi_info,
    }
    return get_templates(request).TemplateResponse(
        request=request, name="outbound/_pack_ship_panel.html", context=ctx
    )
