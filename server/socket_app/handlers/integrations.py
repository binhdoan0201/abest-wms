"""Lệnh socket phân hệ Tích hợp ERP/TMS.

ERP gửi chứng từ (PO, ASN, đơn xuất, yêu cầu đổi/hủy đơn) bằng gói tin kèm file JSON. Kết quả
nhận: 201 đã tạo, 202 chờ xử lý, 422 bị từ chối (trùng số chứng từ, lỗi nghiệp vụ, mã ERP không
có trong danh mục; mã cụ thể như ``INBOUND_PO_DUPLICATE`` nằm ở ``error.code``), 503 lỗi tạm thời
sẽ thử lại. Riêng yêu cầu đổi/hủy đơn trả 409 khi đơn đã có yêu cầu đang chờ. Dòng nhật ký đồng
bộ vẫn được lưu khi nhận lỗi (không rollback).
"""

from typing import Any

from server.app.core.responses import error_response
from server.app.modules.integrations.schemas import (
    ErpAsnPush,
    ErpOrderChangePush,
    ErpOutboundOrderPush,
    ErpPurchaseOrderPush,
    MockFailureConfig,
)
from server.app.modules.integrations.services import IngestResult, IntegrationService
from server.socket_app.context import Ctx, Out, Page
from server.socket_app.registry import Registry

reg = Registry("Tích hợp ERP/TMS")
ERP_PUSH = ("AD-1",)
LOGS = ("AD-1", "QL-2.1")


def _ingested(result: IngestResult) -> Out:
    if result.error is not None:
        content = error_response(
            code=result.error["code"],
            message=result.error["message"],
            details=result.error.get("details"),
        )
        return Out(status=result.http_status, error=content["error"])
    return Out(status=result.http_status, data={**result.log, **result.extra})


@reg.command("ERP_PUSH_PO", "ERP gửi đơn mua (file JSON)", perms=ERP_PUSH, file_body=True)
def erp_push_po(ctx: Ctx) -> Any:
    req = ctx.body(ErpPurchaseOrderPush)
    return _ingested(IntegrationService.ingest_from_erp(ctx.db, ctx.user, "PO", req))


@reg.command("ERP_PUSH_ASN", "ERP gửi ASN (file JSON)", perms=ERP_PUSH, file_body=True)
def erp_push_asn(ctx: Ctx) -> Any:
    req = ctx.body(ErpAsnPush)
    return _ingested(IntegrationService.ingest_from_erp(ctx.db, ctx.user, "ASN", req))


@reg.command("ERP_PUSH_SO", "ERP gửi đơn xuất (file JSON)", perms=ERP_PUSH, file_body=True)
def erp_push_so(ctx: Ctx) -> Any:
    req = ctx.body(ErpOutboundOrderPush)
    return _ingested(IntegrationService.ingest_from_erp(ctx.db, ctx.user, "SO", req))


@reg.command(
    "ERP_CHANGE_SO", "ERP gửi yêu cầu đổi/hủy đơn (file JSON)", perms=ERP_PUSH, file_body=True
)
def erp_change_so(ctx: Ctx) -> Any:
    order_id = ctx.text("order_id")
    req = ctx.body(ErpOrderChangePush)
    return _ingested(IntegrationService.receive_order_change(ctx.db, ctx.user, order_id, req))


@reg.command("SYNC_LOG_LIST", "Nhật ký đồng bộ", perms=LOGS)
def sync_log_list(ctx: Ctx) -> Any:
    items, total, page, page_size = IntegrationService.list_logs(ctx.db, ctx.user, ctx.params())
    return Page(items, total, page, page_size)


@reg.command("SYNC_LOG_PROCESS", "Chạy hàng đợi gửi ERP", perms=LOGS)
def sync_log_process(ctx: Ctx) -> Any:
    return IntegrationService.process_pending(ctx.db, ctx.user)


@reg.command("SYNC_LOG_RETRY", "Gửi lại một dòng", perms=LOGS)
def sync_log_retry(ctx: Ctx) -> Any:
    return IntegrationService.retry_log(ctx.db, ctx.user, ctx.text("sync_id"))


@reg.command("SYNC_LOG_RESOLVE", "Đánh dấu đã xử lý tay", perms=LOGS)
def sync_log_resolve(ctx: Ctx) -> Any:
    return IntegrationService.resolve_log(ctx.db, ctx.user, ctx.text("sync_id"))


@reg.command("MOCK_FAILURES_SET", "Cài lỗi giả lập ERP/TMS (biến thể demo)", perms=ERP_PUSH)
def mock_failures_set(ctx: Ctx) -> Any:
    return IntegrationService.configure_mock(ctx.user, ctx.body(MockFailureConfig))
