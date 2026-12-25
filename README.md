# Notulen Otomatis

Mengubah rekaman kuliah, bimbingan, atau rapat menjadi transkrip berpenanda waktu. Ringkasan dan daftar tugas menyusul.

**Tahap sekarang:** web lokal sudah bisa dipakai, akurasi model sedang diuji.

## Pakai (PowerShell)

Pasang sekali. Aman diulang, misalnya saat YouTube atau TikTok gagal diunduh:

```powershell
powershell -ExecutionPolicy Bypass -File C:\repo\notulen\setup.ps1
```

Nyalakan web, lalu buka <http://127.0.0.1:8000>. Biarkan jendelanya terbuka, Ctrl+C untuk berhenti:

```powershell
powershell -ExecutionPolicy Bypass -File C:\repo\notulen\jalankan.ps1
```

Pemakaian pertama tiap model lebih lama karena mengunduh modelnya dulu (0,5 sampai 3 GB).

Bahasa rekaman bisa Indonesia, Inggris, atau otomatis. Pilihan yang salah membuat teksnya kacau atau berubah jadi terjemahan. Otomatis menebak dari 30 detik pertama, jadi pilih sendiri kalau awalnya musik atau hening. Bahasa lain yang terdeteksi otomatis bisa jadi hanya punya waktu per kalimat, bukan per kata.

`tes.ps1` melakukan transkripsi yang sama tanpa web. Hasilnya di `hasil\<model>\`.

## Pakai dari chat Claude Desktop

Buat ekstensinya, lalu pasang `hasil\notulen.mcpb` lewat Settings > Extensions di Claude Desktop:

```powershell
cd C:\repo\notulen; .\.venv\Scripts\python.exe -m web.ekstensi
```

Setelah itu chat bisa diminta mentranskripsikan link atau file di laptop ini. Sebutkan lokasi lengkap filenya, karena file yang dilampirkan ke chat tidak terbaca. Kalau server mati, ekstensi menyalakannya. Ekstensi tidak bisa menghapus rekaman.

## Cara kerja

```
browser -> server (web/app.py) -> SQLite (hasil/notulen.db) -> worker (web/worker.py) -> GPU
```

- **Server dan worker dipisah** supaya halaman tetap responsif saat GPU sibuk. Kalau worker mati, ia dinyalakan lagi dan rekaman yang sedang diproses ditandai gagal.
- **SQLite menjadi antrean**, jadi tidak perlu memasang layanan lain. Rekaman diproses satu per satu.
- **Server hanya mendengarkan di 127.0.0.1**, tidak bisa dibuka dari perangkat lain. Permintaan dari situs lain ditolak.
- **Memori dilepas saat menganggur.** Memproses memakai sekitar 4 GB RAM. Dua menit setelah antrean kosong, worker diganti yang baru dan ringan.
- Tampilan memakai HTML, CSS, dan JavaScript biasa di `web/statis/`, tanpa proses build.
- Batas: 1 GB dan 3 jam per rekaman (`web/aturan.py`).

## Tes

```powershell
C:\repo\notulen\.venv\Scripts\python.exe -m pytest C:\repo\notulen\tests
```

## Catatan

- `audio/` dan `hasil/` tidak masuk Git karena bisa berisi percakapan pribadi.
- Transkripsi berjalan di laptop. Internet hanya dipakai untuk mengunduh paket, model, dan audio dari link.
- Kalau dipakai dari Claude, audionya tetap di laptop, tetapi teks transkrip yang dibaca Claude terkirim ke Anthropic. Untuk rekaman rahasia, pakai halaman webnya saja.
- Pakai link untuk video sendiri atau yang memang boleh diunduh. Demo publik nanti hanya memakai fitur upload.

## Rencana

1. Web lokal dan uji akurasi (sekarang)
2. Ringkasan, daftar tugas, dan ekspor Word
3. Label pembicara (perlu token Hugging Face, simpan di `.env`)
