"""Batas, pemeriksaan input, dan format SRT. Tidak menyentuh berkas atau jaringan."""
import re
from urllib.parse import urlsplit

MODEL = ("small", "medium", "large-v2")
BAHASA = ("id", "en", "auto")
BATAS_BYTE = 1024**3  # 1 GB
BATAS_DETIK = 3 * 3600  # 3 jam
EKSTENSI = {
    ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wma",
    ".mp4", ".mkv", ".mov", ".webm", ".avi", ".3gp",
}
HOST_SAH = re.compile(r"(([a-z0-9-]+\.)*(youtube|tiktok)\.com|youtu\.be)")


class InputSalah(ValueError):
    """Pesannya aman ditampilkan ke pengguna."""


def periksa_link(link: str) -> str:
    link = link.strip()
    try:
        bagian = urlsplit(link)
        host = bagian.hostname or ""
    except ValueError:
        raise InputSalah("Link tidak terbaca.")
    if bagian.scheme not in ("http", "https") or not HOST_SAH.fullmatch(host):
        raise InputSalah("Hanya link YouTube dan TikTok yang diterima.")
    return link


def periksa_model(model: str) -> str:
    if model not in MODEL:
        raise InputSalah("Model tidak dikenal.")
    return model


def periksa_bahasa(bahasa: str) -> str:
    if bahasa not in BAHASA:
        raise InputSalah("Bahasa tidak dikenal.")
    return bahasa


def periksa_ekstensi(nama: str) -> str:
    cocok = re.search(r"\.[a-z0-9]+$", nama.lower())
    if not cocok or cocok.group() not in EKSTENSI:
        raise InputSalah("Jenis file tidak didukung. Pakai audio atau video, misalnya MP3, M4A, WAV, atau MP4.")
    return cocok.group()


def baca_waktu(teks: str) -> int:
    """'90', '1:30', atau '0:01:30' menjadi 90 detik. Kosong berarti 0."""
    teks = teks.strip()
    if not teks:
        return 0
    if not re.fullmatch(r"[0-9]{1,5}(:[0-5]?[0-9]){0,2}", teks):
        raise InputSalah("Waktu mulai ditulis seperti 5:00 atau 1:05:00.")
    detik = 0
    for angka in teks.split(":"):
        detik = detik * 60 + int(angka)
    return detik


def periksa_detik(detik: int) -> int:
    """Panjang bagian yang diproses. 0 berarti sampai habis."""
    if not 0 <= detik <= BATAS_DETIK:
        raise InputSalah("Panjang bagian tidak sah.")
    return detik


def waktu_srt(detik: float) -> str:
    ms = round(detik * 1000)
    jam, ms = divmod(ms, 3_600_000)
    menit, ms = divmod(ms, 60_000)
    dtk, ms = divmod(ms, 1000)
    return f"{jam:02}:{menit:02}:{dtk:02},{ms:03}"


def buat_srt(segmen: list[dict]) -> str:
    return "\n".join(
        f"{i}\n{waktu_srt(s['mulai'])} --> {waktu_srt(s['selesai'])}\n{s['teks']}\n"
        for i, s in enumerate(segmen, 1)
    )
