$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

if (-not (Test-Path "app.ico")) { throw "缺少 app.ico" }
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name TokenBurner --icon app.ico `
  --add-data "tokenburner;tokenburner" main.py

$exe = Join-Path $PSScriptRoot "dist\TokenBurner.exe"
if (-not (Test-Path $exe)) { throw "构建失败：找不到 dist\TokenBurner.exe" }
Write-Host ("构建完成: {0} ({1:N1} MB)" -f $exe, ((Get-Item $exe).Length / 1MB))
