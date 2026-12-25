# Menyiapkan WhisperX di folder ini. Aman dijalankan ulang.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Cek($pesan) {
    if ($LASTEXITCODE -ne 0) { Write-Host "GAGAL: $pesan" -ForegroundColor Red; exit 1 }
}
function MuatUlangPath {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
function CariPython {
    # WhisperX 3.8.6 butuh Python 3.10 sampai 3.13
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { return $null }
    $daftar = (& py -0) -join "`n"
    foreach ($v in "3.12", "3.11", "3.13", "3.10") {
        if ($daftar -match [regex]::Escape($v)) { return $v }
    }
    return $null
}

Write-Host "[1/4] Python" -ForegroundColor Cyan
$versi = CariPython
if (-not $versi) {
    winget install --id Python.Python.3.12 -e
    MuatUlangPath
    $versi = CariPython
    if (-not $versi) { Write-Host "Python belum terbaca. Tutup PowerShell, buka lagi, lalu ulangi." -ForegroundColor Red; exit 1 }
}
Write-Host "Memakai Python $versi"

Write-Host "[2/4] ffmpeg" -ForegroundColor Cyan
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    winget install --id Gyan.FFmpeg -e
    MuatUlangPath
    if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Write-Host "ffmpeg belum terbaca. Tutup PowerShell, buka lagi, lalu ulangi." -ForegroundColor Red; exit 1 }
}

# Deno dipakai yt-dlp untuk membaca YouTube. Tanpa ini, file lokal tetap bisa.
if (-not (Get-Command deno -ErrorAction SilentlyContinue)) {
    winget install --id DenoLand.Deno -e
    MuatUlangPath
}

Write-Host "[3/4] Virtual environment" -ForegroundColor Cyan
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    & py "-$versi" -m venv .venv
    Cek "membuat .venv"
}
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --upgrade pip
Cek "memperbarui pip"

Write-Host "[4/4] WhisperX (unduhannya besar, tunggu saja)" -ForegroundColor Cyan
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Write-Host "GPU NVIDIA ditemukan, memasang PyTorch versi CUDA"
    & $python -m pip install torch==2.8.0 torchaudio==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cu128
    Cek "memasang PyTorch CUDA"
}
& $python -m pip install whisperx==3.8.6
Cek "memasang WhisperX"
# Selalu diperbarui karena YouTube dan TikTok sering berubah
& $python -m pip install --upgrade "yt-dlp[default]"
Cek "memasang yt-dlp"
# Untuk halaman web (jalankan.ps1) dan tesnya
& $python -m pip install fastapi==0.168.4 uvicorn==0.58.0 pytest==9.2.0 httpx==0.29.0
Cek "memasang paket web"
# Untuk ekstensi Claude Desktop (web/mcp_lokal.py)
& $python -m pip install mcp==2.4.1
Cek "memasang paket MCP"

& $python -c "import torch; print('GPU dipakai:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'tidak ada, memakai CPU')"
Cek "memeriksa PyTorch"
Write-Host "Selesai. Lanjut ke tes.ps1" -ForegroundColor Green
