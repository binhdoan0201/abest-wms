#!/usr/bin/env bash
# Chạy pytest trên CSDL riêng (mặc định abest_wms_test), không đụng CSDL demo abest_wms.
#
# Test tạo, xóa phiếu, nhiệm vụ, người dùng; chạy trên CSDL demo làm dữ liệu trên app đang mở
# lúc hiện lúc mất. Script này reset CSDL test từ schema + seed (giống CI) rồi chạy pytest với
# DATABASE_URL trỏ vào CSDL đó. Tham số thêm được chuyển cho pytest, ví dụ:
#   bash scripts/test_local.sh -q -k users
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f .env ]; then
  export $(grep -v '^#' .env | xargs)
fi
TEST_DB_NAME="${TEST_DB_NAME:-abest_wms_test}"
if [ "$TEST_DB_NAME" = "${DB_NAME:-abest_wms}" ]; then
  echo "[LỖI] TEST_DB_NAME trùng CSDL demo ($TEST_DB_NAME). Chọn tên khác." >&2
  exit 1
fi

DB_NAME="$TEST_DB_NAME" bash scripts/reset_db.sh >/dev/null

export DATABASE_URL="postgresql+psycopg://${DB_USER:-wms_admin}:${DB_PASSWORD:-wms_secret_pass}@${DB_HOST:-localhost}:${DB_PORT:-5432}/${TEST_DB_NAME}"
if [ -x .venv/Scripts/pytest.exe ]; then
  PYTEST=.venv/Scripts/pytest.exe
elif [ -x .venv/bin/pytest ]; then
  PYTEST=.venv/bin/pytest
else
  PYTEST=pytest
fi
echo "Chạy pytest trên CSDL $TEST_DB_NAME"
"$PYTEST" server/tests "$@"
