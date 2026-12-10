param(
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$RunKeyPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$EntryName = "ZaloOAGateway_24x7"
$ProjectRoot = $PSScriptRoot
$VbsPath = Join-Path $ProjectRoot "run_gateway_silent.vbs"

if ($Uninstall) {
    Remove-ItemProperty -Path $RunKeyPath -Name $EntryName -ErrorAction SilentlyContinue
    $existing = Get-NetTCPConnection -LocalPort 8088 -State Listen -ErrorAction SilentlyContinue
    if ($existing) {
        foreach ($conn in $existing) {
            if ($conn.OwningProcess -gt 0) {
                Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
            }
        }
    }
    Write-Host "Đã gỡ tự khởi động và dừng dịch vụ $EntryName." -ForegroundColor Yellow
    exit 0
}

if (-not (Test-Path $VbsPath)) {
    throw "Không tìm thấy $VbsPath"
}

# Stop any existing process listening on port 8088 so the 24/7 silent service takes over cleanly
$existing = Get-NetTCPConnection -LocalPort 8088 -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    foreach ($conn in $existing) {
        if ($conn.OwningProcess -gt 0) {
            Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    }
    Start-Sleep -Milliseconds 600
}

# Register user-level autostart via wscript.exe //B //NoLogo (zero elevation, zero console flash)
$CommandValue = "wscript.exe //B //NoLogo `"$VbsPath`""
Set-ItemProperty -Path $RunKeyPath -Name $EntryName -Value $CommandValue

# Start immediately in background (zero console flash)
Start-Process -FilePath "wscript.exe" -ArgumentList "//B", "//NoLogo", "`"$VbsPath`"" -WorkingDirectory $ProjectRoot

Write-Host "Đã đăng ký tự khởi động 24/7 ($EntryName) và khởi chạy ngầm thành công." -ForegroundColor Green
