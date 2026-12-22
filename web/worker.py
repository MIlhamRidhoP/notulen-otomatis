"""Proses terpisah yang mengerjakan antrean satu per satu.

Dipisah dari server supaya halaman tetap responsif saat GPU sibuk, dan server
tidak ikut mati kalau transkripsi kehabisan memori.
"""
import gc
import multiprocessing
import os
import signal
import subprocess
import sys
import threading
import time
import traceback
import uuid

from . import db
from .aturan import BATAS_BYTE, BATAS_DETIK, InputSalah

# Tanpa ini transformers mengunduh salinan kedua model penyelaras (1,2 GB) di latar
os.environ["DISABLE_SAFETENSORS_CONVERSION"] = "true"


def ukur_durasi(berkas) -> float:
    hasil = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(berkas)],
        capture_output=True, text=True,
    )
    try:
        return float(hasil.stdout.strip())
    except ValueError:
        raise InputSalah("File tidak terbaca sebagai audio atau video.")


def unduh(link: str) -> tuple[str, str]:
    """Hasil: (judul, nama berkas)."""
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError

    nama = f"unduhan-{uuid.uuid4().hex}"
    opsi = {
        "format": "ba/b",
        "outtmpl": str(db.FOLDER_AUDIO / f"{nama}.%(ext)s"),
        "noplaylist": True,
        "max_filesize": BATAS_BYTE,
        # Lapis kedua setelah periksa_link, kalau link mengalihkan ke situs lain
        "allowed_extractors": ["youtube", "tiktok", "vm.tiktok"],
        "quiet": True,
        "noprogress": True,
    }
    try:
        with YoutubeDL(opsi) as ydl:
            info = ydl.extract_info(link, download=False)
            if info.get("_type") == "playlist":
                raise InputSalah("Link berisi daftar video. Pakai link satu video.")
            if info.get("is_live"):
                raise InputSalah("Siaran langsung tidak bisa diproses.")
            if (info.get("duration") or 0) > BATAS_DETIK:
                raise InputSalah("Video lebih dari 3 jam.")
            info = ydl.extract_info(link, download=True)
    except DownloadError as e:
        print(e, file=sys.stderr)
        raise InputSalah("Audio gagal diambil. Cek link-nya, atau jalankan setup.ps1 lagi untuk memperbarui yt-dlp.")
    berkas = [b for b in db.FOLDER_AUDIO.glob(f"{nama}.*") if b.suffix != ".part"]
    if not berkas:
        raise InputSalah("Audio tidak terunduh, mungkin lebih besar dari 1 GB.")
    return info.get("title") or "Tanpa judul", berkas[0].name


def potong(sumber, mulai: int, detik: int) -> str:
    """Ambil bagian yang diproses sebagai WAV 16 kHz mono, format yang dipakai Whisper."""
    nama = f"potongan-{uuid.uuid4().hex}.wav"
    batas = ["-t", str(detik)] if detik else []
    hasil = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(mulai), *batas, "-i", str(sumber),
         "-vn", "-ar", "16000", "-ac", "1", str(db.FOLDER_AUDIO / nama)],
        capture_output=True, text=True, errors="replace",
    )
    if hasil.returncode != 0:
        print(hasil.stderr, file=sys.stderr)
        (db.FOLDER_AUDIO / nama).unlink(missing_ok=True)
        raise InputSalah("Audio gagal dibaca. Mungkin file rusak atau tidak punya suara.")
    return nama


def transkripsi(berkas, model: str) -> list[dict]:
    import torch
    import whisperx

    device, tipe = "cpu", "int8"
    if torch.cuda.is_available():
        # int8 menghemat VRAM. float16 butuh kartu sekitar 8 GB untuk model besar.
        vram_mb = torch.cuda.get_device_properties(0).total_memory // 1048576
        device, tipe = "cuda", "int8" if vram_mb < 7000 else "float16"

    def kosongkan():
        gc.collect()
        if device == "cuda":
            torch.cuda.empty_cache()

    audio = whisperx.load_audio(str(berkas))
    mesin = whisperx.load_model(model, device, compute_type=tipe, language="id")
    hasil = mesin.transcribe(audio, batch_size=4, language="id")
    del mesin  # bebaskan VRAM sebelum memuat model penyelaras waktu
    kosongkan()
    if not hasil["segments"]:
        return []

    penyelaras, meta = whisperx.load_align_model("id", device)
    hasil = whisperx.align(hasil["segments"], penyelaras, meta, audio, device)
    del penyelaras
    kosongkan()
    return [
        {"mulai": float(s["start"]), "selesai": float(s["end"]), "teks": s["text"].strip()}
        for s in hasil["segments"]
    ]


def kerjakan(kerja: dict):
    potongan = None
    try:
        sumber = kerja["sumber"]
        if not sumber:
            judul, sumber = unduh(kerja["link"])
            db.simpan_sumber(kerja["id"], judul, sumber)
        berkas = db.FOLDER_AUDIO / sumber
        durasi = ukur_durasi(berkas)
        if durasi > BATAS_DETIK:
            raise InputSalah("Rekaman lebih dari 3 jam.")
        if kerja["mulai"] >= durasi:
            raise InputSalah("Waktu mulai melewati akhir rekaman.")
        potongan = potong(berkas, kerja["mulai"], kerja["detik"])

        awal = time.monotonic()
        segmen = transkripsi(db.FOLDER_AUDIO / potongan, kerja["model"])
        lama = time.monotonic() - awal
        # Waktu disimpan menurut rekaman asli, bukan menurut potongannya
        for s in segmen:
            s["mulai"] += kerja["mulai"]
            s["selesai"] += kerja["mulai"]
        db.tandai_selesai(kerja["id"], segmen, potongan, lama)
    except Exception as e:
        if potongan:
            (db.FOLDER_AUDIO / potongan).unlink(missing_ok=True)
        if isinstance(e, InputSalah):
            pesan = str(e)
        elif "out of memory" in str(e).lower():
            pesan = "Memori GPU tidak cukup. Tutup aplikasi berat atau pakai model lebih kecil."
        else:
            pesan = "Terjadi kesalahan saat memproses. Rinciannya ada di jendela PowerShell."
        traceback.print_exc()
        db.tandai_gagal(kerja["id"], pesan)


def bersihkan_sisa():
    """Hapus berkas buatan worker yang tertinggal karena worker mati mendadak.
    Berkas upload tidak disentuh karena mungkin sedang dikirim."""
    dipakai = db.berkas_terpakai()
    for pola in ("potongan-*", "unduhan-*"):
        for berkas in db.FOLDER_AUDIO.glob(pola):
            if berkas.name not in dipakai:
                berkas.unlink(missing_ok=True)


def _mati_bersama_server():
    # Jangan diganti dengan membaca stdin: di Windows itu membuat pemuatan PyTorch macet
    multiprocessing.parent_process().join()
    os._exit(0)


def main():
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C diurus server
    threading.Thread(target=_mati_bersama_server, daemon=True).start()
    db.siapkan()
    db.gagalkan_yang_terputus()
    bersihkan_sisa()
    print("Worker siap.", flush=True)
    while True:
        kerja = db.ambil_antrean()
        if kerja:
            print(f"Memproses #{kerja['id']} dengan model {kerja['model']}", flush=True)
            kerjakan(kerja)
        else:
            time.sleep(1)
