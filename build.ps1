# 构建免安装的 Windows 可执行程序（PyInstaller onedir）。
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "未找到 .venv。请先运行：python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt"
}

& $python "tools\make_icon.py"
& $python -m PyInstaller --noconfirm --clean "LuminaWallpaper.spec"

Write-Host ""
Write-Host "构建完成：dist\LuminaWallpaper\LuminaWallpaper.exe" -ForegroundColor Green
Write-Host "将整个 dist\LuminaWallpaper 文件夹一起复制即可使用。"
