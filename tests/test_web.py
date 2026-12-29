"""Tes tanpa GPU dan tanpa internet: transkripsi dan unduhan diganti tiruan."""
import copy
import multiprocessing
import sqlite3
import threading
import wave

import pytest
from fastapi.testclient import TestClient

from web import aturan, db, worker
from web.app import app

SEGMEN = [{"mulai": 1.5, "selesai": 3.25, "teks": "Selamat pagi.",
           "kata": [["Selamat", 1.5, 2.0], ["pagi.", 2.25, 3.25]]}]


@pytest.fixture(autouse=True)
def data_sementara(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BERKAS_DB", tmp_path / "db" / "uji.db")
    monkeypatch.setattr(db, "FOLDER_AUDIO", tmp_path / "audio")
    db.siapkan()


@pytest.fixture
def klien():
    with TestClient(app, base_url="http://127.0.0.1:8000") as k:
        yield k


@pytest.fixture
def wav(tmp_path):
    berkas = tmp_path / "contoh.wav"
    with wave.open(str(berkas), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000 * 10)  # 10 detik
    return berkas.read_bytes()


@pytest.fixture
def transkripsi_tiruan(monkeypatch):
    monkeypatch.setattr(worker, "transkripsi", lambda berkas, model, bahasa, lapor: (copy.deepcopy(SEGMEN), "en" if bahasa == "auto" else bahasa))


def unggah(klien, isi, nama="rapat.wav", **opsi):
    return klien.post("/api/unggah", params={"nama": nama, "model": "small", **opsi}, content=isi)


def berkas_audio():
    return list(db.FOLDER_AUDIO.iterdir())


# --- aturan ---

@pytest.mark.parametrize("link", [
    "https://www.youtube.com/watch?v=a", "https://youtu.be/a", "https://m.youtube.com/watch?v=a",
    "https://www.tiktok.com/@a/video/1", "https://vt.tiktok.com/a", "HTTPS://YouTube.com/watch?v=a",
])
def test_link_diterima(link):
    assert aturan.periksa_link(link) == link


@pytest.mark.parametrize("link", [
    "", "bukan link", "file:///C:/Windows/win.ini", "ftp://youtube.com/a", "http://127.0.0.1/a",
    "https://youtube.com.jahat.id/a", "https://jahat-youtube.com/a", "https://youtube.com@jahat.id/a",
    "https://jahat.id/?u=youtube.com", "https://jahat.id\\.youtube.com/a", "--exec=calc", "http://[::1/a",
])
def test_link_ditolak(link):
    with pytest.raises(aturan.InputSalah):
        aturan.periksa_link(link)


@pytest.mark.parametrize("teks, detik", [("", 0), ("90", 90), ("5:00", 300), ("1:05:07", 3907)])
def test_baca_waktu(teks, detik):
    assert aturan.baca_waktu(teks) == detik


@pytest.mark.parametrize("teks", ["abc", "-5", "1:99", "1:2:3:4", "5:"])
def test_waktu_salah(teks):
    with pytest.raises(aturan.InputSalah):
        aturan.baca_waktu(teks)


def test_srt():
    assert aturan.waktu_srt(3661.0496) == "01:01:01,050"
    assert aturan.waktu_srt(59.9999) == "00:01:00,000"
    assert aturan.buat_srt(SEGMEN) == "1\n00:00:01,500 --> 00:00:03,250\nSelamat pagi.\n"


# --- server ---

def test_unggah_masuk_antrean_dengan_nama_acak(klien, wav):
    jawab = unggah(klien, wav, nama="..\\..\\rahasia.wav", mulai="0:05", detik=180)
    assert jawab.status_code == 201
    r = klien.get(f"/api/rekaman/{jawab.json()['id']}").json()
    assert (r["status"], r["mulai"], r["detik"]) == ("antre", 5, 180)
    assert [b.name for b in berkas_audio()] == [r["sumber"]]
    assert "rahasia" not in r["sumber"]


@pytest.mark.parametrize("nama, opsi", [
    ("virus.exe", {}), ("tanpaekstensi", {}), ("a.mp3", {"model": "raksasa"}),
    ("a.mp3", {"mulai": "xx"}), ("a.mp3", {"detik": -1}), ("a.mp3", {"bahasa": "xx"}),
])
def test_unggah_ditolak(klien, nama, opsi):
    assert unggah(klien, b"isi", nama=nama, **opsi).status_code == 400
    assert berkas_audio() == [] and db.daftar() == []


def test_file_terlalu_besar_dibuang(klien, monkeypatch):
    monkeypatch.setattr(aturan, "BATAS_BYTE", 10)
    assert unggah(klien, b"x" * 11).status_code == 400
    assert berkas_audio() == [] and db.daftar() == []


def test_link_api(klien):
    isi = {"link": "https://youtu.be/a", "model": "small", "detik": 180}
    assert klien.post("/api/link", json=isi).status_code == 201
    assert klien.post("/api/link", json={**isi, "link": "https://jahat.id/a"}).status_code == 400
    assert klien.post("/api/link", json={**isi, "bahasa": "xx"}).status_code == 400


def test_situs_lain_ditolak(klien):
    isi = {"link": "https://youtu.be/a", "model": "small"}
    assert klien.post("/api/link", json=isi, headers={"Origin": "https://jahat.id"}).status_code == 403
    assert klien.get("/api/rekaman", headers={"Host": "jahat.id"}).status_code == 400
    assert klien.post("/api/link", json=isi, headers={"Origin": "http://127.0.0.1:8000"}).status_code == 201


def test_halaman_dan_404(klien):
    assert "Notulen" in klien.get("/").text
    assert klien.get("/rekaman/1").status_code == 200
    assert klien.get("/api/rekaman/99").status_code == 404


# --- worker ---

def test_alur_lengkap(klien, wav, transkripsi_tiruan):
    id = unggah(klien, wav, mulai="0:04", detik=3).json()["id"]
    assert klien.get(f"/api/rekaman/{id}/srt").status_code == 409
    worker.kerjakan(db.ambil_antrean())

    r = klien.get(f"/api/rekaman/{id}").json()
    assert r["status"] == "selesai" and r["pesan"] is None
    # Waktu digeser ke rekaman asli karena bagian dimulai dari detik ke-4
    assert r["segmen"] == [{"mulai": 5.5, "selesai": 7.25, "teks": "Selamat pagi.",
                            "kata": [["Selamat", 5.5, 6.0], ["pagi.", 6.25, 7.25]]}]
    assert len(r["gelombang"]) == 600 and set(r["gelombang"]) == {0}  # audio uji hening
    assert "00:00:05,500 --> 00:00:07,250" in klien.get(f"/api/rekaman/{id}/srt").text
    # Pemutar butuh permintaan sebagian (Range) supaya bisa lompat
    audio = klien.get(f"/api/rekaman/{id}/audio", headers={"Range": "bytes=100-199"})
    assert audio.status_code == 206 and len(audio.content) == 100
    assert abs(worker.ukur_durasi(db.FOLDER_AUDIO / r["potongan"]) - 3) < 0.1


@pytest.mark.parametrize("isi, opsi, pesan", [
    (b"ini bukan audio", {}, "tidak terbaca"),
    (None, {"mulai": "1:00"}, "melewati akhir"),
])
def test_gagal_memberi_alasan(klien, wav, transkripsi_tiruan, isi, opsi, pesan):
    id = unggah(klien, isi or wav, **opsi).json()["id"]
    worker.kerjakan(db.ambil_antrean())
    r = db.ambil(id)
    assert r["status"] == "gagal" and pesan in r["pesan"]


def test_durasi_dibatasi(klien, wav, transkripsi_tiruan, monkeypatch):
    monkeypatch.setattr(worker, "BATAS_DETIK", 5)
    id = unggah(klien, wav).json()["id"]
    worker.kerjakan(db.ambil_antrean())
    assert "3 jam" in db.ambil(id)["pesan"]


def test_memori_gpu_habis(klien, wav, monkeypatch):
    def habis(*_):
        raise RuntimeError("CUDA out of memory")
    monkeypatch.setattr(worker, "transkripsi", habis)
    id = unggah(klien, wav).json()["id"]
    worker.kerjakan(db.ambil_antrean())
    assert "Memori GPU" in db.ambil(id)["pesan"]
    assert len(berkas_audio()) == 1  # potongan dibuang, sumber tetap ada


def test_kata_tanpa_waktu():
    s = {"start": 1, "words": [{"word": "ada", "start": 1, "end": 1.5}, {"word": "25"}, {"word": "orang", "start": 2, "end": 3}]}
    assert worker.susun_kata(s) == [["ada", 1, 1.5], ["25", 1.5, 1.5], ["orang", 2, 3]]


def test_kemajuan_terlihat_di_daftar(klien, wav):
    id = unggah(klien, wav).json()["id"]
    db.catat_kemajuan(id, "dengar", 40)
    r = klien.get("/api/rekaman").json()[0]
    assert (r["tahap"], r["persen"]) == ("dengar", 40)


def test_database_lama_dilengkapi(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BERKAS_DB", tmp_path / "lama.db")
    kon = sqlite3.connect(db.BERKAS_DB)
    kon.execute(db.SKEMA)
    kon.execute("INSERT INTO rekaman (judul, model, mulai, detik) VALUES ('lama', 'small', 0, 0)")
    kon.commit()
    kon.close()
    db.siapkan()
    db.siapkan()  # aman diulang
    assert db.ambil(1)["judul"] == "lama" and db.ambil(1)["gelombang"] == []
    assert db.ambil(1)["bahasa"] == "id"  # dulu semua dikunci ke Indonesia


def test_antrean_urut_dan_terputus(klien, wav):
    satu, dua = unggah(klien, wav).json()["id"], unggah(klien, wav).json()["id"]
    assert db.ambil_antrean()["id"] == satu
    db.gagalkan_yang_terputus()
    assert db.ambil(satu)["status"] == "gagal"
    assert db.ambil_antrean()["id"] == dua
    assert db.ambil_antrean() is None


def test_worker_melepas_memori_setelah_menganggur(klien, wav, transkripsi_tiruan, monkeypatch):
    monkeypatch.setattr(worker, "DIAM_DETIK", 0)
    monkeypatch.setattr(worker, "_mati_bersama_server", lambda: None)
    monkeypatch.setattr(worker.signal, "signal", lambda *_: None)
    id = unggah(klien, wav).json()["id"]
    worker.main()  # harus kembali sendiri, bukan berputar selamanya
    assert db.ambil(id)["status"] == "selesai"


def test_sisa_worker_dibersihkan(klien, wav, transkripsi_tiruan):
    id = unggah(klien, wav).json()["id"]
    worker.kerjakan(db.ambil_antrean())
    for nama in ("potongan-sisa.wav", "unduhan-sisa.webm.part", "sedang-diupload.mp3"):
        (db.FOLDER_AUDIO / nama).write_bytes(b"x")
    worker.bersihkan_sisa()
    r = db.ambil(id)
    assert {b.name for b in berkas_audio()} == {r["sumber"], r["potongan"], "sedang-diupload.mp3"}


def test_ulang_dan_hapus(klien, wav, transkripsi_tiruan):
    satu = unggah(klien, wav).json()["id"]
    dua = klien.post(f"/api/rekaman/{satu}/ulang", json={"model": "medium"}).json()["id"]
    worker.kerjakan(db.ambil_antrean())
    assert klien.delete(f"/api/rekaman/{satu}").status_code == 204
    # Sumber masih dipakai rekaman kedua
    assert [b.name for b in berkas_audio()] == [db.ambil(dua)["sumber"]]

    kerja = db.ambil_antrean()
    assert klien.delete(f"/api/rekaman/{dua}").status_code == 409  # sedang diproses
    worker.kerjakan(kerja)
    assert klien.delete(f"/api/rekaman/{dua}").status_code == 204
    assert berkas_audio() == []


@pytest.mark.parametrize("bahasa, terdeteksi", [("id", None), ("en", None), ("auto", "en")])
def test_bahasa_sampai_ke_hasil(klien, wav, transkripsi_tiruan, bahasa, terdeteksi):
    id = unggah(klien, wav, bahasa=bahasa).json()["id"]
    worker.kerjakan(db.ambil_antrean())
    r = klien.get("/api/rekaman").json()[0]
    assert (r["status"], r["bahasa"], r["terdeteksi"]) == ("selesai", bahasa, terdeteksi)
    assert f"-small-{bahasa}.srt" in klien.get(f"/api/rekaman/{id}/srt").headers["content-disposition"]


def test_ulang_dengan_bahasa_lain(klien, wav):
    asal = unggah(klien, wav, bahasa="en").json()["id"]
    def ulang(**isi):
        return klien.post(f"/api/rekaman/{asal}/ulang", json={"model": "small", **isi})
    assert db.ambil(ulang(bahasa="auto").json()["id"])["bahasa"] == "auto"
    assert db.ambil(ulang().json()["id"])["bahasa"] == "en"  # tanpa pilihan, ikut asalnya
    assert ulang(bahasa="xx").status_code == 400


@pytest.fixture
def whisperx_tiruan(monkeypatch):
    """Mencatat bahasa yang diminta. Penyelaras hanya ada untuk id dan en, seperti bahasa langka di aslinya."""
    import types
    import whisperx
    catatan = []

    def muat(model, device, compute_type, language):
        catatan.append(language)
        def dengar(audio, batch_size, language, progress_callback):
            catatan.append(language)
            return {"segments": [{"text": " Halo.", "start": 1, "end": 2}], "language": language or catatan[0] or "xx"}
        return types.SimpleNamespace(transcribe=dengar)

    def penyelaras(kode, device):
        catatan.append(kode)
        if kode not in ("id", "en"):
            raise ValueError("No default align-model")
        return None, None

    monkeypatch.setattr(whisperx, "load_audio", lambda b: None)
    monkeypatch.setattr(whisperx, "load_model", muat)
    monkeypatch.setattr(whisperx, "load_align_model", penyelaras)
    monkeypatch.setattr(whisperx, "align", lambda seg, *a, **k: {"segments": [
        {**seg[0], "words": [{"word": "Halo.", "start": 1, "end": 2}]}]})
    return catatan


@pytest.mark.parametrize("bahasa", ["id", "en"])
def test_bahasa_pilihan_dipakai_di_semua_langkah(whisperx_tiruan, bahasa):
    segmen, terpakai = worker.transkripsi("x", "small", bahasa, lambda *_: None)
    assert whisperx_tiruan == [bahasa] * 3 and terpakai == bahasa
    assert segmen[0]["kata"] == [["Halo.", 1, 2]]


def test_bahasa_tanpa_penyelaras_tetap_jadi_teks(whisperx_tiruan):
    segmen, terpakai = worker.transkripsi("x", "small", "auto", lambda *_: None)
    assert whisperx_tiruan == [None, None, "xx"] and terpakai == "xx"
    assert segmen == [{"mulai": 1, "selesai": 2, "teks": "Halo.", "kata": []}]


@pytest.mark.parametrize("galat", [PermissionError("nltk"), LookupError("punkt_tab"), RuntimeError("CUDA out of memory")])
def test_pencocokan_gagal_tetap_jadi_teks(whisperx_tiruan, monkeypatch, galat):
    """Pernah terjadi: data NLTK tidak terbaca, dan transkrip yang sudah jadi ikut hilang."""
    import whisperx

    def gagal(*_, **__):
        raise galat
    monkeypatch.setattr(whisperx, "align", gagal)
    segmen, terpakai = worker.transkripsi("x", "small", "en", lambda *_: None)
    assert terpakai == "en"
    assert segmen == [{"mulai": 1, "selesai": 2, "teks": "Halo.", "kata": []}]


def _muat_whisperx():
    threading.Thread(target=worker._mati_bersama_server, daemon=True).start()
    import torch, whisperx  # noqa: E401, F401


def test_whisperx_termuat_di_proses_worker():
    """Pernah macet selamanya di Windows, dan tes dengan transkripsi tiruan tidak menangkapnya."""
    proses = multiprocessing.get_context("spawn").Process(target=_muat_whisperx, daemon=True)
    proses.start()
    proses.join(60)
    macet = proses.is_alive()
    proses.kill()
    assert not macet and proses.exitcode == 0
