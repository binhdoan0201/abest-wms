"""Filter Jinja2 định dạng số, ngày, nhãn tiếng Việt cho client web.

Phần định dạng nằm ở `common/formatting.py`, dùng chung với client desktop.
"""

from fastapi.templating import Jinja2Templates

from common.formatting import (
    VI_LABELS,
    VN_TZ,
    format_qty,
    format_qty_input,
    format_vn_date,
    format_vn_datetime,
    format_vnd,
    vi_label,
)

__all__ = [
    "VI_LABELS",
    "VN_TZ",
    "format_qty",
    "format_qty_input",
    "format_vn_date",
    "format_vn_datetime",
    "format_vnd",
    "register_filters",
    "vi_label",
]


def register_filters(templates: Jinja2Templates) -> None:
    templates.env.filters["qty"] = format_qty
    templates.env.filters["qty_input"] = format_qty_input
    templates.env.filters["vnd"] = format_vnd
    templates.env.filters["vn_datetime"] = format_vn_datetime
    templates.env.filters["vn_date"] = format_vn_date
    templates.env.filters["vi_label"] = vi_label
