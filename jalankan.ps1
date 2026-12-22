# Menyalakan web Notulen di http://127.0.0.1:8000. Ctrl+C untuk berhenti.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
# Deno dan ffmpeg yang baru dipasang belum terbaca oleh jendela lama
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")

$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { Write-Host "Jalankan setup.ps1 dulu." -ForegroundColor Red; exit 1 }
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "Port 8000 sudah dipakai. Mungkin web ini sudah menyala di jendela lain." -ForegroundColor Red; exit 1
}
& $python -m web
