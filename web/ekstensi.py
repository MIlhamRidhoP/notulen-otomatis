"""Membuat hasil/notulen.mcpb, ekstensi Claude Desktop untuk laptop ini.

    .venv\\Scripts\\python.exe -m web.ekstensi

Ekstensinya hanya penunjuk ke folder ini. Kode diperbarui di sini langsung terpakai,
tetapi kalau foldernya dipindah, ekstensinya perlu dibuat dan dipasang lagi.
"""
import json
import sys
import zipfile
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent

PEMBUKA = f"""import sys
sys.path.insert(0, {str(AKAR)!r})
from web.mcp_lokal import main
main()
"""

MANIFES = {
    "manifest_version": "0.3",
    "name": "notulen",
    "display_name": "Notulen",
    "version": "1.0.0",
    "description": "Transkripsi audio, video, dan link YouTube/TikTok dengan Whisper di laptop ini.",
    "author": {"name": "Notulen Otomatis"},
    "server": {
        "type": "python",
        "entry_point": "server.py",
        "mcp_config": {
            "command": str(Path(sys.executable)),
            "args": ["${__dirname}/server.py"],
            "env": {"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
        },
    },
    "tools": [
        {"name": "daftar_rekaman", "description": "Rekaman yang sudah diproses"},
        {"name": "transkripsikan", "description": "Transkripsikan link atau file"},
        {"name": "ambil_transkrip", "description": "Baca transkrip"},
    ],
    "compatibility": {"platforms": ["win32"]},
}


def buat(tujuan: Path) -> Path:
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(tujuan, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(MANIFES, ensure_ascii=False, indent=2))
        z.writestr("server.py", PEMBUKA)
    return tujuan


if __name__ == "__main__":
    print(buat(AKAR / "hasil" / "notulen.mcpb"))
