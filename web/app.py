"""Server web. Hanya menerima input dan menampilkan hasil; transkripsi ada di worker."""
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import aturan, db

STATIS = Path(__file__).parent / "statis"


@asynccontextmanager
async def daur_hidup(_):
    db.siapkan()
    yield


app = FastAPI(title="Notulen Otomatis", lifespan=daur_hidup, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/statis", StaticFiles(directory=STATIS), name="statis")


@app.middleware("http")
async def tolak_situs_lain(request: Request, lanjut):
    """Halaman web lain di browser yang sama tidak boleh mengirim perintah ke server ini."""
    asal = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and asal and asal != f"http://{request.headers.get('host')}":
        return JSONResponse({"detail": "Permintaan dari situs lain ditolak."}, 403)
    return await lanjut(request)


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.exception_handler(aturan.InputSalah)
async def input_salah(_, e):
    return JSONResponse({"detail": str(e)}, 400)


def cari(id: int) -> dict:
    rekaman = db.ambil(id)
    if rekaman is None:
        raise HTTPException(404, "Rekaman tidak ditemukan.")
    return rekaman


@app.get("/")
@app.get("/rekaman/{id}")
def halaman(id: int = 0):
    return FileResponse(STATIS / "index.html")


@app.post("/api/unggah", status_code=201)
async def unggah(request: Request, nama: str, model: str, mulai: str = "", detik: int = 0,
                 bahasa: str = "id"):
    """Isi permintaan adalah berkasnya langsung, jadi ukurannya bisa dihentikan di tengah jalan."""
    ekstensi = aturan.periksa_ekstensi(nama)
    aturan.periksa_model(model)
    aturan.periksa_bahasa(bahasa)
    awal = aturan.baca_waktu(mulai)
    aturan.periksa_detik(detik)
    # Nama dari pengguna hanya jadi judul. Nama berkas di disk selalu acak.
    berkas = db.FOLDER_AUDIO / f"{uuid.uuid4().hex}{ekstensi}"
    ukuran = 0
    try:
        with berkas.open("wb") as f:
            async for potongan in request.stream():
                ukuran += len(potongan)
                if ukuran > aturan.BATAS_BYTE:
                    raise aturan.InputSalah("File lebih besar dari 1 GB.")
                f.write(potongan)
        if ukuran == 0:
            raise aturan.InputSalah("File kosong.")
        return {"id": db.tambah(nama[:200], model, awal, detik, sumber=berkas.name, bahasa=bahasa)}
    except BaseException:  # termasuk upload yang dibatalkan
        berkas.unlink(missing_ok=True)
        raise


class IsiLink(BaseModel):
    link: str
    model: str
    mulai: str = ""
    detik: int = 0
    bahasa: str = "id"


@app.post("/api/link", status_code=201)
def tambah_link(isi: IsiLink):
    link = aturan.periksa_link(isi.link)
    aturan.periksa_model(isi.model)
    return {"id": db.tambah(link[:200], isi.model, aturan.baca_waktu(isi.mulai),
                            aturan.periksa_detik(isi.detik), link=link,
                            bahasa=aturan.periksa_bahasa(isi.bahasa))}


@app.get("/api/rekaman")
def daftar():
    return db.daftar()


@app.get("/api/rekaman/{id}")
def rincian(id: int):
    return cari(id)


class IsiUlang(BaseModel):
    model: str
    bahasa: str | None = None  # kosong berarti sama dengan rekaman asalnya


@app.post("/api/rekaman/{id}/ulang", status_code=201)
def proses_ulang(id: int, isi: IsiUlang):
    """Baris baru dengan sumber yang sama, supaya hasil dua model atau bahasa bisa dibandingkan."""
    r = cari(id)
    aturan.periksa_model(isi.model)
    return {"id": db.tambah(r["judul"], isi.model, r["mulai"], r["detik"], link=r["link"], sumber=r["sumber"],
                            bahasa=aturan.periksa_bahasa(isi.bahasa or r["bahasa"]))}


@app.delete("/api/rekaman/{id}", status_code=204)
def hapus(id: int):
    cari(id)
    berkas = db.hapus(id)
    if berkas is None:
        raise HTTPException(409, "Rekaman sedang diproses. Tunggu sampai selesai.")
    for nama in berkas:
        (db.FOLDER_AUDIO / nama).unlink(missing_ok=True)


@app.get("/api/rekaman/{id}/audio")
def audio(id: int):
    r = cari(id)
    if not r["potongan"]:
        raise HTTPException(404, "Audio belum tersedia.")
    return FileResponse(db.FOLDER_AUDIO / r["potongan"], media_type="audio/wav")


@app.get("/api/rekaman/{id}/srt")
def srt(id: int):
    r = cari(id)
    if r["status"] != "selesai":
        raise HTTPException(409, "Transkrip belum selesai.")
    nama = quote(f"{Path(r['judul']).stem}-{r['model']}-{r['bahasa']}.srt", safe="")
    return Response(aturan.buat_srt(r["segmen"]), media_type="application/x-subrip; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{nama}"})
