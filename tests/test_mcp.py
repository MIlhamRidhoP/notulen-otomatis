"""Tes penghubung MCP. Server Notulen diganti TestClient, transkripsi diganti tiruan."""
import json
import subprocess
import threading
import zipfile

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from test_web import data_sementara, klien, transkripsi_tiruan, wav  # noqa: F401
from web import db, ekstensi, mcp_lokal, worker


@pytest.fixture(autouse=True)
def tersambung(klien, monkeypatch):  # noqa: F811
    def minta(jalur, data=None, kepala=None, batas=0):
        isi = data.read() if hasattr(data, "read") else data
        j = klien.post(jalur, content=isi, headers=kepala) if data else klien.get(jalur)
        if j.status_code >= 400:
            raise ToolError(j.json()["detail"])
        return j.json()
    monkeypatch.setattr(mcp_lokal, "minta", minta)
    monkeypatch.setattr(mcp_lokal, "TUNGGU_DETIK", 0)
    monkeypatch.setattr(mcp_lokal.time, "sleep", lambda _: None)


def test_file_dikirim_lalu_diambil(tmp_path, wav, transkripsi_tiruan):  # noqa: F811
    berkas = tmp_path / "rapat senin.wav"
    berkas.write_bytes(wav)
    jawab = mcp_lokal.transkripsikan(f'"{berkas}"', bahasa="auto", model="small")
    assert "Rekaman 1 belum selesai" in jawab and "Jangan kirim ulang" in jawab
    worker.kerjakan(db.ambil_antrean())
    jawab = mcp_lokal.ambil_transkrip(1)
    assert "rapat senin.wav" in jawab and "bahasa en" in jawab and "[00:01] Selamat pagi." in jawab
    assert mcp_lokal.daftar_rekaman().startswith("1 | selesai | small | en |")


def test_link_dan_pesan_gagal():
    assert "belum selesai" in mcp_lokal.transkripsikan("https://youtu.be/a")
    assert db.ambil(1)["bahasa"] == "id"
    with pytest.raises(ToolError, match="YouTube dan TikTok"):
        mcp_lokal.transkripsikan("https://jahat.id/a.mp3")
    db.tandai_gagal(1, "Alasannya ini")
    with pytest.raises(ToolError, match="Alasannya ini"):
        mcp_lokal.ambil_transkrip(1)


@pytest.mark.parametrize("sumber, pesan", [
    ("rapat.mp3", "lokasi lengkap"), (r"\\jahat.id\bagi\a.mp3", "lokasi lengkap"),
    ("//jahat.id/bagi/a.mp3", "lokasi lengkap"), (r"C:\Users\saya\.env", "tidak didukung"),
    (r"C:\tidak\ada.mp3", "tidak ditemukan"),
])
def test_file_ditolak(sumber, pesan):
    with pytest.raises(ToolError, match=pesan):
        mcp_lokal.transkripsikan(sumber)
    assert db.daftar() == []


def test_transkrip_panjang_dibagi_utuh():
    baris = [f"[00:{i:02}] " + "kata " * 20 for i in range(900)]
    bagian = mcp_lokal._bagi(baris)
    assert len(bagian) > 1 and "\n".join(bagian) == "\n".join(baris)
    assert max(map(len, bagian)) <= mcp_lokal.HURUF_PER_BAGIAN + 200


def test_ekstensi_menjawab_lewat_stdio(tmp_path):
    """Program di dalam paketnya dijalankan sungguhan, persis seperti oleh Claude Desktop."""
    with zipfile.ZipFile(ekstensi.buat(tmp_path / "n.mcpb")) as z:
        z.extractall(tmp_path / "isi")
    jalan = json.loads((tmp_path / "isi/manifest.json").read_text("utf-8"))["server"]["mcp_config"]
    pesan = [
        {"id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "uji", "version": "1"}}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
    ]
    proses = subprocess.Popen(
        [jalan["command"], *(a.replace("${__dirname}", str(tmp_path / "isi")) for a in jalan["args"])],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=tmp_path, text=True, encoding="utf-8")
    batas = threading.Timer(30, proses.kill)
    batas.start()
    try:
        for p in pesan:
            proses.stdin.write(json.dumps({"jsonrpc": "2.0", **p}) + "\n")
        proses.stdin.flush()
        jawab = [json.loads(proses.stdout.readline()) for _ in range(2)]
    finally:
        batas.cancel()
        proses.kill()
    assert jawab[0]["result"]["serverInfo"]["name"] == "notulen"
    nama = {t["name"] for t in jawab[1]["result"]["tools"]}
    assert nama == {t["name"] for t in ekstensi.MANIFES["tools"]}
