"""Sổ đăng ký lệnh socket: tên lệnh → hàm xử lý, quyền cần có, mã trạng thái khi thành công."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from server.socket_app.context import Ctx

Handler = Callable[[Ctx], Any]


@dataclass(frozen=True)
class Command:
    """Một lệnh của giao thức.

    - ``perms``: cần ít nhất một mã quyền (admin bị chặn khỏi quyền nghiệp vụ kho).
    - ``public``: không cần đăng nhập (chỉ ``LOGIN``).
    - ``file_body``: nội dung file JSON kèm gói tin được dùng làm thân lệnh.
    - ``status``: mã trạng thái khi thành công (201 khi tạo mới).
    """

    name: str
    group: str
    summary: str
    handler: Handler
    perms: tuple[str, ...] = ()
    public: bool = False
    file_body: bool = False
    status: int = 200


class Registry:
    def __init__(self, group: str) -> None:
        self.group = group
        self.commands: list[Command] = []

    def command(
        self,
        name: str,
        summary: str,
        *,
        perms: tuple[str, ...] = (),
        public: bool = False,
        file_body: bool = False,
        status: int = 200,
    ) -> Callable[[Handler], Handler]:
        def register(handler: Handler) -> Handler:
            self.commands.append(
                Command(
                    name=name,
                    group=self.group,
                    summary=summary,
                    handler=handler,
                    perms=perms,
                    public=public,
                    file_body=file_body,
                    status=status,
                )
            )
            return handler

        return register
