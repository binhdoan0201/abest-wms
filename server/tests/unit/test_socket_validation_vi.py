"""Lỗi kiểm tra dữ liệu (422) trả về từng trường bằng tiếng Việt."""

from decimal import Decimal

import pytest
from pydantic import BaseModel, Field, ValidationError

from server.socket_app.dispatcher import _validation_error


class _Line(BaseModel):
    uom_code: str
    qty_ordered: Decimal = Field(gt=0)


class _Po(BaseModel):
    warehouse_code: str
    lines: list[_Line]


def _errors(payload: dict[str, object]) -> list[str]:
    with pytest.raises(ValidationError) as caught:
        _Po.model_validate(payload)
    status, body = _validation_error(caught.value)
    assert status == 422 and body["error"]["code"] == "VALIDATION_ERROR"
    return list(body["error"]["details"]["errors"])


def test_each_field_error_is_in_vietnamese() -> None:
    errors = _errors({"lines": [{"uom_code": "SET", "qty_ordered": -5}, {}]})
    assert errors == [
        "warehouse_code: thiếu trường bắt buộc",
        "lines.0.qty_ordered: phải lớn hơn 0",
        "lines.1.uom_code: thiếu trường bắt buộc",
        "lines.1.qty_ordered: thiếu trường bắt buộc",
    ]


def test_wrong_type_is_translated_too() -> None:
    errors = _errors({"warehouse_code": "WH01", "lines": "khong phai danh sach"})
    assert errors == ["lines: phải là danh sách"]
