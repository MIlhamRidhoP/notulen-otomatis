"""Menyalakan server dan worker sekaligus: python -m web"""
import multiprocessing
import threading
import time

import uvicorn

from . import db, worker

ALAMAT, PORT = "127.0.0.1", 8000  # hanya bisa dibuka dari laptop ini


def jaga_worker():
    """Nyalakan worker, dan nyalakan lagi kalau mati atau selesai menganggur."""
    while True:
        proses = multiprocessing.Process(target=worker.main, daemon=True)
        proses.start()
        proses.join()
        if proses.exitcode:
            print("Worker berhenti mendadak, dinyalakan lagi.", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    db.siapkan()
    threading.Thread(target=jaga_worker, daemon=True).start()
    print(f"Buka http://{ALAMAT}:{PORT}  (Ctrl+C untuk berhenti)", flush=True)
    uvicorn.run("web.app:app", host=ALAMAT, port=PORT, log_level="warning")
