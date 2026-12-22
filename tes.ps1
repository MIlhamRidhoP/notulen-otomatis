# Memotong contoh dari rekaman, lalu mentranskripsinya.
# -File menerima file audio/video, atau link YouTube dan TikTok.
# -Detik 0 berarti sampai habis.
param(
    [Parameter(Mandatory = $true)][string]$File,
    [string]$Mulai = "00:00:00",
    [int]$Detik = 180,
    [string]$Model = "small",
    [string]$Bahasa = "id"
)
$ErrorActionPreference = "Stop"
$link = $File -match "^https?://"
if ($link) {
    # Hanya YouTube dan TikTok, termasuk subdomainnya (www, m, vt)
    $alamat = $null
    $sah = [Uri]::TryCreate($File, [UriKind]::Absolute, [ref]$alamat) -and $alamat.Host -match "^(([a-z0-9-]+\.)*(youtube|tiktok)\.com|youtu\.be)$"
    if (-not $sah) { Write-Host "Link ditolak. Hanya YouTube dan TikTok." -ForegroundColor Red; exit 1 }
}
else { $File = (Resolve-Path -LiteralPath $File).Path }
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
# Cegah transformers mengunduh salinan kedua model penyelaras (1,2 GB)
$env:DISABLE_SAFETENSORS_CONVERSION = "true"

$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { Write-Host "Jalankan setup.ps1 dulu." -ForegroundColor Red; exit 1 }

New-Item -ItemType Directory -Force audio, "hasil\$Model" | Out-Null
if ($link) {
    Write-Host "Mengambil audio dari link" -ForegroundColor Cyan
    $File = & $python -m yt_dlp --no-playlist -f "ba/b" -o "audio/%(extractor)s-%(id)s.%(ext)s" --print "after_move:filepath" $File | Select-Object -Last 1
    if ($LASTEXITCODE -ne 0 -or -not $File) { Write-Host "GAGAL mengambil audio. Cek link-nya, atau jalankan setup.ps1 lagi untuk memperbarui yt-dlp." -ForegroundColor Red; exit 1 }
}
$durasi = @()
if ($Detik -gt 0) { $durasi = "-t", $Detik }
# Nama hasil mengikuti nama sumber supaya hasil rekaman lain tidak tertimpa
$nama = "potongan-" + ([IO.Path]::GetFileNameWithoutExtension($File) -replace "[^\w-]", "_")
ffmpeg -y -loglevel error -ss $Mulai @durasi -i $File -vn -ar 16000 -ac 1 "audio\$nama.wav"
if ($LASTEXITCODE -ne 0) { Write-Host "GAGAL memotong audio." -ForegroundColor Red; exit 1 }

# VRAM dalam MB, 0 kalau tidak ada GPU yang bisa dipakai
$vram = [int](& $python -c "import torch; print(torch.cuda.get_device_properties(0).total_memory // 1048576 if torch.cuda.is_available() else 0)")
if ($vram -eq 0) { $device = "cpu"; $tipe = "int8" }
elseif ($vram -lt 7000) { $device = "cuda"; $tipe = "int8" }
else { $device = "cuda"; $tipe = "float16" }

Write-Host "Model $Model, $device, $tipe. Pertama kali akan mengunduh model." -ForegroundColor Cyan
$waktu = [Diagnostics.Stopwatch]::StartNew()
& $python -m whisperx "audio\$nama.wav" --language $Bahasa --model $Model --device $device --compute_type $tipe --batch_size 4 --output_dir "hasil\$Model"
if ($LASTEXITCODE -ne 0) { Write-Host "GAGAL transkripsi." -ForegroundColor Red; exit 1 }

Write-Host ("Selesai dalam {0:N0} detik (termasuk unduhan model, kalau ada)." -f $waktu.Elapsed.TotalSeconds) -ForegroundColor Green
Write-Host "Hasil: $PSScriptRoot\hasil\$Model\$nama.txt"
