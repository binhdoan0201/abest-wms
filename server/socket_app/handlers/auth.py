"""Lệnh socket phân hệ Xác thực: đăng nhập gắn phiên vào kết nối, thông tin, đổi mật khẩu,
nhật ký kiểm toán (admin xem đăng nhập sai, khóa tài khoản)."""

from typing import Any

from server.app.modules.auth.schemas import ChangePasswordRequest, LoginRequest
from server.app.modules.auth.services import AuthService, list_audit_logs
from server.socket_app.context import Ctx, Page
from server.socket_app.registry import Registry

reg = Registry("Xác thực")


@reg.command("LOGIN", "Đăng nhập; phiên gắn với kết nối", public=True)
def login(ctx: Ctx) -> Any:
    return AuthService.login(ctx.db, ctx.body(LoginRequest), client_ip=ctx.peer_ip).model_dump()


@reg.command("ME", "Thông tin người dùng và quyền")
def me(ctx: Ctx) -> Any:
    return AuthService.get_me(ctx.db, ctx.user).model_dump()


@reg.command("REFRESH_TOKEN", "Gia hạn phiên đăng nhập")
def refresh_token(ctx: Ctx) -> Any:
    return AuthService.refresh(ctx.db, ctx.user, client_ip=ctx.peer_ip).model_dump()


@reg.command("CHANGE_PASSWORD", "Đổi mật khẩu")
def change_password(ctx: Ctx) -> Any:
    req = ctx.body(ChangePasswordRequest)
    return AuthService.change_password(
        ctx.db, ctx.user.user_id, req, client_ip=ctx.peer_ip
    ).model_dump()


@reg.command("AUDIT_LIST", "Nhật ký kiểm toán (lọc action_code, username)", perms=("AD-1",))
def audit_list(ctx: Ctx) -> Any:
    items, total, page, page_size = list_audit_logs(ctx.db, ctx.params())
    return Page(items, total, page, page_size)
