"""ABEST WMS - Hạ tầng Ghi nhận Nhật ký Hoạt động (Audit Logging).

Quy định theo Mục 9.3 Chuẩn API:
Bắt buộc ghi audit_logs cho các hành động:
- Đăng nhập (LOGIN)
- Đổi mật khẩu (CHANGE_PASSWORD)
- Tạo, gửi, duyệt, từ chối chứng từ (CREATE_DOC, SUBMIT_DOC, APPROVE_DOC, REJECT_DOC)
- Biến động tồn (INVENTORY_MOVEMENT)
- Giao, nhận, hủy task (TASK_ASSIGN, TASK_ACCEPT, TASK_COMPLETE, TASK_CANCEL)
- Đổi hoặc hủy đơn từ ERP (ERP_ORDER_CHANGE)

Bảng audit_logs là bản ghi bất biến (chỉ cho phép INSERT, cấm UPDATE/DELETE bởi trigger CSDL).

Màn hình server (tab "Hoạt động người dùng") đăng ký nghe qua ``add_audit_listener``: mỗi dòng
nhật ký chỉ được báo ra SAU KHI giao dịch commit; giao dịch rollback thì dòng đó bị bỏ, đúng như
trong CSDL. Không có ai nghe thì không tốn thêm truy vấn nào.
"""

import json
import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.orm import Session

AuditListener = Callable[[dict[str, Any]], None]

_listeners: list[AuditListener] = []
_PENDING_KEY = "abest_pending_audit"
_log = logging.getLogger(__name__)


def add_audit_listener(listener: AuditListener) -> None:
    """Nhận mỗi dòng audit (dict) ngay sau khi giao dịch chứa nó commit thành công."""
    if listener not in _listeners:
        _listeners.append(listener)


def remove_audit_listener(listener: AuditListener) -> None:
    if listener in _listeners:
        _listeners.remove(listener)


@event.listens_for(Session, "after_commit")
def _publish_after_commit(session: Session) -> None:
    for entry in session.info.pop(_PENDING_KEY, None) or []:
        for listener in list(_listeners):
            try:
                listener(entry)
            except Exception:  # noqa: BLE001 - lỗi ở màn hình không được làm hỏng nghiệp vụ
                _log.exception("Audit listener lỗi")


@event.listens_for(Session, "after_rollback")
def _discard_after_rollback(session: Session) -> None:
    session.info.pop(_PENDING_KEY, None)


def _queue_for_listeners(db: Session, audit_id: int, params: dict[str, Any]) -> None:
    """Ghi tạm dòng audit (kèm tên người dùng, mã kho) để báo ra sau khi commit."""
    names = db.execute(
        text(
            """
            SELECT (SELECT username FROM users WHERE user_id = :actor) AS username,
                   (SELECT full_name FROM users WHERE user_id = :actor) AS full_name,
                   (SELECT erp_warehouse_code FROM warehouses WHERE warehouse_id = :wh) AS wh
            """
        ),
        {"actor": params["actor_user_id"], "wh": params["warehouse_id"]},
    ).one()
    entry = {
        "audit_id": audit_id,
        "at": datetime.now(timezone.utc),
        "action_code": params["action_code"],
        "entity_name": params["entity_name"],
        "entity_id": params["entity_id"],
        "username": names.username,
        "full_name": names.full_name,
        "warehouse": names.wh,
        "ip_address": params["ip_address"],
        "reauth_verified": params["reauth_verified"],
        "delegated": params["delegated_from_user_id"] is not None,
        "old_values": params["old_values_obj"],
        "new_values": params["new_values_obj"],
    }
    db.info.setdefault(_PENDING_KEY, []).append(entry)


def create_audit_log(
    db: Session,
    action_code: str,
    entity_name: str,
    actor_user_id: uuid.UUID | None = None,
    warehouse_id: uuid.UUID | None = None,
    entity_id: uuid.UUID | None = None,
    old_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
    delegated_from_user_id: uuid.UUID | None = None,
    reauth_verified: bool = False,
    ip_address: str | None = None,
    device_id: uuid.UUID | None = None,
) -> int:
    """Ghi một dòng nhật ký kiểm toán bất biến vào bảng audit_logs."""
    stmt = text(
        """
        INSERT INTO audit_logs (
            warehouse_id, actor_user_id, delegated_from_user_id,
            action_code, entity_name, entity_id,
            old_values, new_values, reauth_verified,
            ip_address, device_id, created_at
        ) VALUES (
            :warehouse_id, :actor_user_id, :delegated_from_user_id,
            :action_code, :entity_name, :entity_id,
            :old_values, :new_values, :reauth_verified,
            :ip_address, :device_id, NOW()
        ) RETURNING audit_id;
        """
    )

    params = {
        "warehouse_id": warehouse_id,
        "actor_user_id": actor_user_id,
        "delegated_from_user_id": delegated_from_user_id,
        "action_code": action_code,
        "entity_name": entity_name,
        "entity_id": entity_id,
        "old_values": json.dumps(old_values) if old_values is not None else None,
        "new_values": json.dumps(new_values) if new_values is not None else None,
        "reauth_verified": reauth_verified,
        "ip_address": ip_address,
        "device_id": device_id,
    }

    result = db.execute(stmt, params)
    audit_id: int = result.scalar_one()
    if _listeners:
        _queue_for_listeners(
            db,
            audit_id,
            {**params, "old_values_obj": old_values, "new_values_obj": new_values},
        )
    return audit_id
