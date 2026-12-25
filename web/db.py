"""Penyimpanan SQLite. Server dan worker berbagi berkas ini, itulah antreannya."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
# Kedua folder ini diabaikan Git karena isinya pribadi
BERKAS_DB = AKAR / "hasil" / "notulen.db"
FOLDER_AUDIO = AKAR / "audio" / "web"

SKEMA = """
CREATE TABLE IF NOT EXISTS rekaman (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    judul TEXT NOT NULL,
    link TEXT,                      -- kosong kalau hasil upload
    sumber TEXT,                    -- nama berkas asli di FOLDER_AUDIO
    potongan TEXT,                  -- WAV bagian yang diproses, untuk pemutar
    model TEXT NOT NULL,
    mulai INTEGER NOT NULL,         -- detik awal bagian yang diproses
    detik INTEGER NOT NULL,         -- panjang bagian, 0 = sampai habis
    status TEXT NOT NULL DEFAULT 'antre',
    pesan TEXT,                     -- alasan gagal
    lama_proses REAL,
    segmen TEXT,                    -- JSON [{mulai, selesai, teks, kata: [[teks, mulai, selesai]]}]
    dibuat TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
)
"""

# Kolom yang ditambah belakangan. Database lama dilengkapi, isinya tetap.
KOLOM_BARU = {
    "gelombang": "TEXT",  # JSON tinggi gelombang suara 0-100, untuk pemutar
    "tahap": "TEXT",      # unduh, siapkan, dengar, atau cocokkan, selama status proses
    "persen": "INTEGER",
    "bahasa": "TEXT NOT NULL DEFAULT 'id'",  # id, en, atau auto. Hasil lama semuanya id.
    "terdeteksi": "TEXT",  # kode bahasa hasil tebakan, hanya untuk auto
}


@contextmanager
def buka():
    kon = sqlite3.connect(BERKAS_DB, timeout=15)
    kon.row_factory = sqlite3.Row
    try:
        with kon:  # commit kalau sukses, rollback kalau error
            yield kon
    finally:
        kon.close()


def siapkan():
    BERKAS_DB.parent.mkdir(parents=True, exist_ok=True)
    FOLDER_AUDIO.mkdir(parents=True, exist_ok=True)
    with buka() as kon:
        kon.execute(SKEMA)
        ada = {k["name"] for k in kon.execute("PRAGMA table_info(rekaman)")}
        for nama, tipe in KOLOM_BARU.items():
            if nama not in ada:
                kon.execute(f"ALTER TABLE rekaman ADD COLUMN {nama} {tipe}")


def tambah(judul, model, mulai, detik, link=None, sumber=None, bahasa="id") -> int:
    with buka() as kon:
        return kon.execute(
            "INSERT INTO rekaman (judul, model, mulai, detik, link, sumber, bahasa) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (judul, model, mulai, detik, link, sumber, bahasa),
        ).lastrowid


def daftar() -> list[dict]:
    with buka() as kon:
        baris = kon.execute(
            "SELECT id, judul, link, sumber, model, mulai, detik, status, pesan, lama_proses, tahap, persen, dibuat,"
            " bahasa, terdeteksi FROM rekaman ORDER BY id DESC"
        )
        return [dict(b) for b in baris]


def ambil(id: int) -> dict | None:
    with buka() as kon:
        b = kon.execute("SELECT * FROM rekaman WHERE id = ?", (id,)).fetchone()
    if b is None:
        return None
    return {**b, "segmen": json.loads(b["segmen"] or "[]"), "gelombang": json.loads(b["gelombang"] or "[]")}


def ambil_antrean() -> dict | None:
    """Ambil satu pekerjaan tertua dan tandai 'proses' dalam satu langkah."""
    with buka() as kon:
        b = kon.execute(
            "UPDATE rekaman SET status = 'proses' WHERE id ="
            " (SELECT id FROM rekaman WHERE status = 'antre' ORDER BY id LIMIT 1) RETURNING *"
        ).fetchall()
    return dict(b[0]) if b else None


def simpan_sumber(id, judul, sumber):
    with buka() as kon:
        kon.execute("UPDATE rekaman SET judul = ?, sumber = ? WHERE id = ?", (judul, sumber, id))


def catat_kemajuan(id, tahap, persen=None):
    with buka() as kon:
        kon.execute("UPDATE rekaman SET tahap = ?, persen = ? WHERE id = ?", (tahap, persen, id))


def tandai_selesai(id, segmen, potongan, lama_proses, gelombang, terdeteksi=None):
    with buka() as kon:
        kon.execute(
            "UPDATE rekaman SET status = 'selesai', segmen = ?, potongan = ?, lama_proses = ?, gelombang = ?,"
            " terdeteksi = ? WHERE id = ?",
            (json.dumps(segmen, ensure_ascii=False), potongan, lama_proses, json.dumps(gelombang), terdeteksi, id),
        )


def tanpa_gelombang() -> list[dict]:
    with buka() as kon:
        return [dict(b) for b in kon.execute(
            "SELECT id, potongan FROM rekaman WHERE status = 'selesai' AND gelombang IS NULL")]


def simpan_gelombang(id, gelombang):
    with buka() as kon:
        kon.execute("UPDATE rekaman SET gelombang = ? WHERE id = ?", (json.dumps(gelombang), id))


def tandai_gagal(id, pesan):
    with buka() as kon:
        kon.execute("UPDATE rekaman SET status = 'gagal', pesan = ? WHERE id = ?", (pesan, id))


def gagalkan_yang_terputus():
    """Dipanggil saat worker mulai: 'proses' yang tersisa berarti worker sebelumnya mati."""
    with buka() as kon:
        kon.execute(
            "UPDATE rekaman SET status = 'gagal', pesan = 'Terhenti di tengah jalan. Coba proses ulang.'"
            " WHERE status = 'proses'"
        )


def berkas_terpakai() -> set[str]:
    with buka() as kon:
        return {n for b in kon.execute("SELECT sumber, potongan FROM rekaman") for n in b if n}


def hapus(id) -> list[str] | None:
    """Hapus satu baris. Hasilnya nama berkas yang tidak dipakai baris lain.
    None berarti sedang diproses, jadi tidak dihapus."""
    with buka() as kon:
        b = kon.execute(
            "DELETE FROM rekaman WHERE id = ? AND status != 'proses' RETURNING sumber, potongan", (id,)
        ).fetchall()
        if not b:
            return None
        berkas = [b[0]["potongan"]]
        # Sumber dipakai bersama kalau rekaman diproses ulang dengan model lain
        if not kon.execute("SELECT 1 FROM rekaman WHERE sumber = ?", (b[0]["sumber"],)).fetchone():
            berkas.append(b[0]["sumber"])
    return [n for n in berkas if n]
