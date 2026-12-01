"""Web Controller cho phân hệ Xác thực (Auth)."""

from typing import Any

from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from client.app.core.api_client import ApiClient, ClientApiError
from client.app.core.auth_guard import (
    CHANGE_PASSWORD_PATH,
    build_user_menu,
    get_current_user,
    get_optional_user,
    home_path,
)
from client.app.core.session import clear_session_cookie, get_session_token, set_session_cookie

router = APIRouter(tags=["Auth Views"])


def get_templates(request: Request) -> Jinja2Templates:
    templates: Jinja2Templates = request.app.state.templates
    return templates


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> Response:
    """Hiển thị trang đăng nhập. Nếu đã đăng nhập thì chuyển hướng vào hệ thống."""
    user = get_optional_user(request)
    if user:
        return RedirectResponse(url=home_path(user), status_code=303)

    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="auth/login.html",
        context={"request": request, "user": None, "menu": []},
    )


@router.post("/login", response_class=HTMLResponse)
def login_action(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
) -> Response:
    """Xử lý xác thực đăng nhập từ Form người dùng gửi lên."""
    templates = get_templates(request)
    api = ApiClient()

    try:
        response_data = api.post(
            "/auth/login",
            json_data={"username": username, "password": password},
        )
        token_data = response_data.get("data", {})
        token = token_data.get("access_token")

        if not token:
            return templates.TemplateResponse(
                request=request,
                name="auth/login.html",
                context={
                    "request": request,
                    "login_error": "Máy chủ không cấp phát token xác thực.",
                    "username": username,
                },
                status_code=400,
            )

        # Chuyển hướng tới trang đầu theo vai trò
        login_user = token_data.get("user") or {}
        target = (
            CHANGE_PASSWORD_PATH
            if login_user.get("must_change_password")
            else home_path(login_user)
        )
        redirect_resp = RedirectResponse(url=target, status_code=303)
        set_session_cookie(redirect_resp, token)
        return redirect_resp

    except ClientApiError as exc:
        return templates.TemplateResponse(
            request=request,
            name="auth/login.html",
            context={
                "request": request,
                "login_error": exc.message,
                "login_error_code": exc.code,
                "username": username,
            },
            status_code=exc.http_status if exc.http_status < 500 else 400,
        )


@router.post("/logout")
@router.get("/logout")
def logout_action(request: Request) -> Response:
    """Đăng xuất tài khoản và xóa cookie phiên."""
    redirect_resp = RedirectResponse(url="/login", status_code=303)
    clear_session_cookie(redirect_resp)
    return redirect_resp


NEW_PASSWORD_MIN = 8


def _change_password_page(
    request: Request, user: dict[str, Any], errors: list[str], status_code: int = 200
) -> Response:
    forced = bool(user.get("must_change_password"))
    return get_templates(request).TemplateResponse(
        request=request,
        name="auth/change_password.html",
        context={
            "request": request,
            "user": user,
            "menu": [] if forced else build_user_menu(user),
            "forced": forced,
            "form_errors": errors,
            "min_length": NEW_PASSWORD_MIN,
        },
        status_code=status_code,
    )


@router.get(CHANGE_PASSWORD_PATH, response_class=HTMLResponse)
def change_password_page(
    request: Request, user: dict[str, Any] = Depends(get_current_user)
) -> Response:
    """Trang đổi mật khẩu; bắt buộc khi tài khoản đang dùng mật khẩu tạm."""
    return _change_password_page(request, user, [])


@router.post(CHANGE_PASSWORD_PATH, response_class=HTMLResponse)
def change_password_action(
    request: Request,
    old_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Đổi mật khẩu qua API rồi về trang đầu theo vai trò."""
    errors: list[str] = []
    if len(new_password) < NEW_PASSWORD_MIN:
        errors.append(f"Mật khẩu mới cần tối thiểu {NEW_PASSWORD_MIN} ký tự.")
    if new_password != confirm_password:
        errors.append("Hai lần nhập mật khẩu mới không khớp.")
    if not errors:
        try:
            ApiClient(token=get_session_token(request)).post(
                "/auth/change-password",
                json_data={"old_password": old_password, "new_password": new_password},
            )
            return RedirectResponse(url=home_path(user), status_code=303)
        except ClientApiError as exc:
            errors.append(f"{exc.message} ({exc.code})")
    return _change_password_page(request, user, errors, status_code=400)
