"""ABEST WMS - Repositories cho Phân hệ Dữ liệu nguồn (Master Data).

Truy vấn chung cho 10 bảng danh mục (lọc, tìm kiếm, sắp xếp, phân trang) và bảng
`warehouse_configs`. Chỉ truy cập bảng của module `master_data`.
"""

import uuid
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select, text
from sqlalchemy.orm import InstrumentedAttribute, Session

from server.app.core.database import Base
from server.app.modules.master_data.models import (
    ItemCategory,
    Location,
    Sku,
    SkuBarcode,
    Warehouse,
    WarehouseConfig,
    Zone,
)

# Cột người dùng trả ra API: không bao giờ có `password_hash`
USER_COLUMNS = """
    u.user_id, u.username, u.full_name, u.email, u.phone,
    r.role_code, r.role_name, u.primary_stage::text AS primary_stage,
    u.primary_warehouse_id, u.status::text AS status, u.is_seasonal,
    u.valid_until, u.is_safety_checked, u.last_login_at, u.must_change_password,
    u.failed_login_attempts
"""
# Cột được phép ghi qua `update_user` (tên cột cố định, không lấy từ dữ liệu người dùng)
USER_WRITABLE_COLUMNS = (
    "full_name",
    "email",
    "phone",
    "primary_role_id",
    "primary_stage",
    "primary_warehouse_id",
    "status",
    "failed_login_attempts",
)


class MasterDataRepository:
    """Repository truy vấn các bảng danh mục nguồn."""

    @staticmethod
    def list_items(
        db: Session,
        model: type[Base],
        conditions: list[ColumnElement[bool]],
        search_columns: list[InstrumentedAttribute[Any]],
        q: str | None,
        order_by: ColumnElement[Any],
        page: int,
        page_size: int,
    ) -> tuple[list[Any], int]:
        """Danh sách có lọc, tìm kiếm không phân biệt hoa thường, sắp xếp và phân trang."""
        where = list(conditions)
        if q:
            pattern = f"%{q}%"
            where.append(or_(*[col.ilike(pattern) for col in search_columns]))

        total = db.execute(select(func.count()).select_from(model).where(*where)).scalar_one()
        stmt = (
            select(model)
            .where(*where)
            .order_by(order_by)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(db.execute(stmt).scalars().all()), int(total)

    @staticmethod
    def get_by_pk(
        db: Session,
        model: type[Base],
        pk_column: InstrumentedAttribute[Any],
        pk_value: Any,
        conditions: list[ColumnElement[bool]] | None = None,
        for_update: bool = False,
    ) -> Any | None:
        """Lấy một bản ghi theo khóa chính, kèm điều kiện phạm vi (kho) nếu có."""
        stmt = select(model).where(pk_column == pk_value, *(conditions or []))
        if for_update:
            stmt = stmt.with_for_update()
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def add(db: Session, obj: Base) -> None:
        """Thêm bản ghi mới và flush để lấy khóa chính, bắt lỗi ràng buộc ngay tại chỗ."""
        db.add(obj)
        db.flush()

    @staticmethod
    def flush(db: Session) -> None:
        """Flush thay đổi để ràng buộc CSDL (duy nhất, CHECK) được kiểm ngay."""
        db.flush()

    @staticmethod
    def zone_exists(db: Session, zone_id: uuid.UUID, warehouse_id: uuid.UUID) -> bool:
        """Zone có tồn tại trong kho chỉ định hay không."""
        stmt = select(Zone.zone_id).where(
            Zone.zone_id == zone_id, Zone.warehouse_id == warehouse_id
        )
        return db.execute(stmt).first() is not None

    @staticmethod
    def category_exists(db: Session, category_id: uuid.UUID) -> bool:
        """Nhóm hàng có tồn tại hay không."""
        stmt = select(ItemCategory.category_id).where(ItemCategory.category_id == category_id)
        return db.execute(stmt).first() is not None

    @staticmethod
    def sku_exists(db: Session, sku_id: uuid.UUID) -> bool:
        """SKU có tồn tại hay không."""
        return db.execute(select(Sku.sku_id).where(Sku.sku_id == sku_id)).first() is not None

    @staticmethod
    def get_conversion_factors(db: Session, sku_id: uuid.UUID, uom_code: str) -> list[Any]:
        """Các hệ số quy đổi khác nhau của một đơn vị tính trên mã vạch của SKU."""
        stmt = (
            select(SkuBarcode.conversion_factor)
            .where(SkuBarcode.sku_id == sku_id, SkuBarcode.uom_code == uom_code)
            .distinct()
        )
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def count_active_locations_in_zone(db: Session, zone_id: uuid.UUID) -> int:
        """Đếm vị trí còn hoạt động trong một zone."""
        stmt = select(func.count()).where(Location.zone_id == zone_id, Location.is_active.is_(True))
        return int(db.execute(stmt).scalar_one())

    @staticmethod
    def get_warehouse(db: Session, warehouse_id: uuid.UUID) -> Warehouse | None:
        """Lấy kho theo khóa chính."""
        return db.get(Warehouse, warehouse_id)

    @staticmethod
    def get_config(
        db: Session, warehouse_id: uuid.UUID, for_update: bool = False
    ) -> WarehouseConfig | None:
        """Lấy dòng cấu hình của kho."""
        stmt = select(WarehouseConfig).where(WarehouseConfig.warehouse_id == warehouse_id)
        if for_update:
            stmt = stmt.with_for_update()
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def create_default_config(db: Session, warehouse_id: uuid.UUID) -> None:
        """Tạo dòng cấu hình mặc định bằng DEFAULT của CSDL (nguồn sự thật là schema.sql)."""
        db.execute(
            text(
                "INSERT INTO warehouse_configs (warehouse_id) VALUES (:w) "
                "ON CONFLICT (warehouse_id) DO NOTHING"
            ),
            {"w": warehouse_id},
        )

    @staticmethod
    def list_users(
        db: Session,
        warehouse_id: uuid.UUID | None,
        role_code: str | None,
        status: str | None,
        q: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """Danh sách người dùng kèm vai trò (bảng `users`, `roles` thuộc module này theo 4.2)."""
        where = ["1 = 1"]
        params: dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}
        if warehouse_id is not None:
            where.append("u.primary_warehouse_id = :wh")
            params["wh"] = warehouse_id
        if role_code is not None:
            where.append("r.role_code = :role")
            params["role"] = role_code
        if status is not None:
            where.append("u.status::text = :status")
            params["status"] = status
        if q:
            where.append("(u.username ILIKE :q OR u.full_name ILIKE :q)")
            params["q"] = f"%{q}%"
        where_sql = " AND ".join(where)
        base = f"FROM users u JOIN roles r ON r.role_id = u.primary_role_id WHERE {where_sql}"
        total = db.execute(text(f"SELECT COUNT(*) {base}"), params).scalar_one()
        rows = db.execute(
            text(
                f"""
                SELECT {USER_COLUMNS}
                {base}
                ORDER BY r.role_code, u.username
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        ).mappings()
        return [dict(r) for r in rows], int(total)

    @staticmethod
    def get_user(
        db: Session, user_id: uuid.UUID, for_update: bool = False
    ) -> dict[str, Any] | None:
        """Một người dùng kèm vai trò (không có `password_hash`)."""
        lock = " FOR UPDATE OF u" if for_update else ""
        row = (
            db.execute(
                text(
                    f"SELECT {USER_COLUMNS} FROM users u "
                    f"JOIN roles r ON r.role_id = u.primary_role_id WHERE u.user_id = :uid{lock}"
                ),
                {"uid": user_id},
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    @staticmethod
    def get_role_id(db: Session, role_code: str) -> uuid.UUID | None:
        value = db.execute(
            text("SELECT role_id FROM roles WHERE role_code = :code"), {"code": role_code}
        ).scalar_one_or_none()
        return value if value is None else uuid.UUID(str(value))

    @staticmethod
    def list_roles(db: Session) -> list[dict[str, Any]]:
        rows = db.execute(
            text(
                "SELECT role_id, role_code, role_name, actor_group, default_channel "
                "FROM roles ORDER BY role_code"
            )
        ).mappings()
        return [dict(r) for r in rows]

    @staticmethod
    def find_user_conflicts(
        db: Session, username: str | None, email: str | None, exclude_id: uuid.UUID | None
    ) -> list[str]:
        """Cột bị trùng (`username`, `email`) với người dùng khác."""
        conflicts: list[str] = []
        checks = (("username", username), ("email", email))
        for column, value in checks:
            if not value:
                continue
            hit = db.execute(
                text(
                    f"SELECT 1 FROM users WHERE lower({column}) = lower(:v) "
                    "AND (CAST(:ex AS uuid) IS NULL OR user_id <> CAST(:ex AS uuid)) LIMIT 1"
                ),
                {"v": value, "ex": str(exclude_id) if exclude_id else None},
            ).first()
            if hit:
                conflicts.append(column)
        return conflicts

    @staticmethod
    def insert_user(db: Session, values: dict[str, Any]) -> uuid.UUID:
        """Tạo tài khoản nội bộ (`LOCAL_SEASONAL`, có mật khẩu băm, buộc đổi lần đầu)."""
        user_id = db.execute(
            text(
                """
                INSERT INTO users (
                    username, full_name, email, phone, auth_provider, password_hash,
                    must_change_password, primary_warehouse_id, primary_role_id, primary_stage,
                    status
                )
                VALUES (
                    :username, :full_name, :email, :phone, 'LOCAL_SEASONAL', :password_hash,
                    TRUE, :primary_warehouse_id, :primary_role_id,
                    CAST(:primary_stage AS work_stage_type), 'ACTIVE'
                )
                RETURNING user_id
                """
            ),
            values,
        ).scalar_one()
        db.flush()
        return uuid.UUID(str(user_id))

    @staticmethod
    def update_user(db: Session, user_id: uuid.UUID, values: dict[str, Any]) -> None:
        """Ghi các cột trong `USER_WRITABLE_COLUMNS`; cột enum ép kiểu tường minh."""
        casts = {"primary_stage": "work_stage_type", "status": "user_status_type"}
        sets = []
        for column in values:
            if column not in USER_WRITABLE_COLUMNS:
                raise ValueError(f"Cột {column} không được ghi")
            cast = casts.get(column)
            sets.append(
                f"{column} = CAST(:{column} AS {cast})" if cast else f"{column} = :{column}"
            )
        if column_list := ", ".join(sets):
            db.execute(
                text(f"UPDATE users SET {column_list}, updated_at = now() WHERE user_id = :uid"),
                {**values, "uid": user_id},
            )
            db.flush()

    @staticmethod
    def set_user_password(db: Session, user_id: uuid.UUID, password_hash: str) -> None:
        """Đặt mật khẩu tạm: buộc đổi ở lần đăng nhập sau, xóa đếm sai mật khẩu."""
        db.execute(
            text(
                """
                UPDATE users
                SET password_hash = :h, auth_provider = 'LOCAL_SEASONAL',
                    must_change_password = TRUE, failed_login_attempts = 0, updated_at = now()
                WHERE user_id = :uid
                """
            ),
            {"h": password_hash, "uid": user_id},
        )
        db.flush()
