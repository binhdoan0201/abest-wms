<#
Chuẩn bị máy A (máy chủ) cho buổi demo ABEST WMS, rồi bật socket server.

    powershell -ExecutionPolicy Bypass -File scripts\chuan_bi_demo.ps1
    powershell -ExecutionPolicy Bypass -File scripts\chuan_bi_demo.ps1 -TrinhDien
    powershell -ExecutionPolicy Bypass -File scripts\chuan_bi_demo.ps1 -GiuDuLieu
    powershell -ExecutionPolicy Bypass -File scripts\chuan_bi_demo.ps1 -Gui

Các bước: bật CSDL (Docker) -> đặt lại CSDL demo và nạp dữ liệu demo -> bật socket server ở
cửa sổ này (in IP, cổng, nhật ký gói tin). Nhật ký server được ghi thêm vào
logs\server-<ngày giờ>.log, mỗi lần chạy một file. -TrinhDien mở thêm cửa sổ trình diễn
(python -m desktop.trinh_dien) cho máy A; -MotMay để một máy làm mọi vai trò.
-GiuDuLieu bỏ qua bước đặt lại dữ liệu. -Gui mở thêm màn hình theo dõi server 3 tab nhật ký
(kết nối & yêu cầu, sự cố & CSDL, hoạt động người dùng).
#>
param(
    [switch]$TrinhDien,
    [switch]$MotMay,
    [switch]$GiuDuLieu,
    [switch]$Gui,
    [int]$Port = 9000
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "[LỖI] Chưa có .venv. Chạy: python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r server/requirements.txt" -ForegroundColor Red
    exit 1
}

Write-Host "== 1. Bật CSDL PostgreSQL (Docker) ==" -ForegroundColor Cyan
docker compose up -d
if ($LASTEXITCODE -ne 0) {
    Write-Host "[LỖI] Docker chưa chạy: mở Docker Desktop rồi chạy lại." -ForegroundColor Red
    exit 1
}
for ($i = 0; $i -lt 30; $i++) {
    $health = docker inspect -f "{{.State.Health.Status}}" abest-wms-postgres 2>$null
    if ($health -eq "healthy") { break }
    Start-Sleep -Seconds 1
}

if (-not $GiuDuLieu) {
    Write-Host "== 2. Đặt lại CSDL demo và nạp dữ liệu demo ==" -ForegroundColor Cyan
    $bash = "C:\Program Files\Git\bin\bash.exe"
    $git = Get-Command git -ErrorAction SilentlyContinue
    if ($git) {
        $candidate = Join-Path (Split-Path -Parent (Split-Path -Parent $git.Source)) "bin\bash.exe"
        if (Test-Path $candidate) { $bash = $candidate }
    }
    if (-not (Test-Path $bash)) {
        Write-Host "[LỖI] Không thấy bash của Git for Windows ($bash)." -ForegroundColor Red
        exit 1
    }
    # reset_db.sh in nhiều dòng NOTICE của PostgreSQL ra stderr: bình thường, nên ẩn đi
    & $bash scripts/reset_db.sh 2>$null | Select-Object -Last 2
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[LỖI] Đặt lại CSDL không thành công: chạy tay bash scripts/reset_db.sh để xem lỗi." -ForegroundColor Red
        exit 1
    }
    $demo = & $python -m scripts.load_demo
    if ($LASTEXITCODE -ne 0) { $demo; exit 1 }
    $demo | Select-Object -First 9  # bỏ phần JSON biến thể FEFO in ở cuối
}

if ($TrinhDien) {
    $tdArgs = "-m desktop.trinh_dien --host 127.0.0.1 --port $Port"
    if (-not $MotMay) { $tdArgs += " --may A" }
    Write-Host "== Mở cửa sổ trình diễn sau 5 giây: python $tdArgs ==" -ForegroundColor Cyan
    # chạy nền: chờ server bên dưới mở cổng rồi mới mở cửa sổ trình diễn
    $cmd = "Start-Sleep -Seconds 5; & '$python' $tdArgs"
    Start-Process powershell -ArgumentList @("-NoProfile", "-Command", $cmd) -WorkingDirectory $root -WindowStyle Hidden
}

# Mỗi lần chạy một file nhật ký riêng theo ngày giờ, không ghi đè lần trước
$log = Join-Path $root ("logs\server-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".log")
Write-Host "== 3. Bật socket server (Ctrl+C để dừng) ==" -ForegroundColor Cyan
Write-Host "Nhật ký server ghi thêm vào: $log" -ForegroundColor Cyan
$serverArgs = @("-m", "server.socket_app", "--port", $Port, "--log-file", $log)
if ($Gui) { $serverArgs += "--gui" }
& $python @serverArgs
