"""ABEST WMS - 11 danh mục Dữ liệu nguồn và schema tạo, sửa của từng danh mục.

Dùng chung cho bản web (``routers.py``) và socket server (lệnh ``MD_*``).
"""

from pydantic import BaseModel

from server.app.modules.master_data.schemas import (
    BoxTypeCreate,
    BoxTypeUpdate,
    CustomerCreate,
    CustomerUpdate,
    ItemCategoryCreate,
    ItemCategoryUpdate,
    LocationCreate,
    LocationUpdate,
    ReasonCodeCreate,
    ReasonCodeUpdate,
    SkuBarcodeCreate,
    SkuBarcodeUpdate,
    SkuCreate,
    SkuUpdate,
    SupplierCreate,
    SupplierUpdate,
    VehicleCreate,
    VehicleUpdate,
    WarehouseCreate,
    WarehouseUpdate,
    ZoneCreate,
    ZoneUpdate,
)

MASTER_DATA_RESOURCES: dict[str, tuple[type[BaseModel], type[BaseModel]]] = {
    "warehouses": (WarehouseCreate, WarehouseUpdate),
    "zones": (ZoneCreate, ZoneUpdate),
    "locations": (LocationCreate, LocationUpdate),
    "item-categories": (ItemCategoryCreate, ItemCategoryUpdate),
    "skus": (SkuCreate, SkuUpdate),
    "sku-barcodes": (SkuBarcodeCreate, SkuBarcodeUpdate),
    "suppliers": (SupplierCreate, SupplierUpdate),
    "customers": (CustomerCreate, CustomerUpdate),
    "reason-codes": (ReasonCodeCreate, ReasonCodeUpdate),
    "box-types": (BoxTypeCreate, BoxTypeUpdate),
    "vehicles": (VehicleCreate, VehicleUpdate),
}
