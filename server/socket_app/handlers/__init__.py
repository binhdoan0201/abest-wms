"""Hàm xử lý lệnh socket của từng phân hệ; mỗi hàm gọi thẳng tầng nghiệp vụ (service)."""

from server.socket_app.handlers import (
    approvals,
    auth,
    cycle_count,
    dashboard,
    inbound,
    integrations,
    inventory,
    master_data,
    outbound,
    tasks,
)
from server.socket_app.registry import Command

# Thứ tự trình bày: xác thực, rồi các phân hệ theo luồng hàng vào → ra → kiểm soát
MODULES = (
    auth,
    inbound,
    outbound,
    cycle_count,
    approvals,
    tasks,
    inventory,
    dashboard,
    integrations,
    master_data,
)

COMMANDS: list[Command] = [cmd for module in MODULES for cmd in module.reg.commands]
