param(
    [string]$BindHost = "127.0.0.1",
    [int]$Port = 8088,
    [switch]$Reload
)

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
Set-Location -Path $ProjectRoot

$EnvLocal = Join-Path $ProjectRoot ".env.local"
if (-not (Test-Path $EnvLocal)) {
    Write-Warning "Chưa tìm thấy tệp .env.local tại $ProjectRoot. Vui lòng sao chép từ .env.example và cấu hình."
}

$LocalVenvPython = Join-Path $env:LOCALAPPDATA "ZaloOAGateway\.venv\Scripts\python.exe"
$ProjectVenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (Test-Path $LocalVenvPython) {
    $PythonExe = $LocalVenvPython
} elseif (Test-Path $ProjectVenvPython) {
    $PythonExe = $ProjectVenvPython
} else {
    Write-Host "Khởi tạo môi trường ảo Python ngoài OneDrive tại $env:LOCALAPPDATA\ZaloOAGateway\.venv ..." -ForegroundColor Yellow
    $LocalVenvDir = Join-Path $env:LOCALAPPDATA "ZaloOAGateway\.venv"
    New-Item -ItemType Directory -Force -Path (Split-Path $LocalVenvDir) | Out-Null
    python -m venv $LocalVenvDir
    & $LocalVenvPython -m pip install -r (Join-Path $ProjectRoot "requirements.txt") -q
    $PythonExe = $LocalVenvPython
}

$ArgsList = @("-m", "uvicorn", "app.main:app", "--host", $BindHost, "--port", "$Port")
if ($Reload) {
    $ArgsList += "--reload"
}

Write-Host "Khởi động Zalo OA Gateway tại http://${BindHost}:${Port} (Root: $ProjectRoot)" -ForegroundColor Cyan
& $PythonExe @ArgsList
