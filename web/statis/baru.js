/* Layar rekaman baru: pilih sumber, geser bagian di atas gelombang, kirim. */
import { $, bacaJam, elemen, gambarGelombang, jam, kirimJson } from "./umum.js";

const BATAS_BYTE = 1024 ** 3;
const BATAS_GELOMBANG = 60 * 1024 ** 2; // lebih besar dari ini terlalu berat dibuka di browser

const CONTOH = "Selamat pagi semua. Laporan keuangan dikumpulkan hari Kamis, dan Budi yang menyusun bagian pertama. Rapat berikutnya Senin jam sembilan.";

let file = null, link = "", durasi = 0, puncak = [], urutan = 0;
const suara = new Audio();
const panjang = () => Number(document.querySelector("[name=detik]:checked").value);

function galat(teks) { $("pesan-baru").textContent = teks; }

function gambarPilihan() {
  $("pemilih").hidden = !durasi;
  if (!durasi) return;
  const mulai = Math.min(Number($("geser").value), durasi);
  const akhir = panjang() ? Math.min(durasi, mulai + panjang()) : durasi;
  $("jendela").style.left = `${(mulai / durasi) * 100}%`;
  $("jendela").style.right = `${100 - (akhir / durasi) * 100}%`;
  $("geser").setAttribute("aria-valuetext", `${jam(mulai)} sampai ${jam(akhir)}`);
  gambarGelombang($("kanvas-pilih"), puncak);
}

function aturMulai(detik) {
  const m = Math.max(0, Math.min(detik, Math.max(0, Math.floor(durasi) - 1)));
  $("geser").value = m;
  $("mulai").value = jam(m);
  gambarPilihan();
}

function berhentiDengar() {
  suara.pause();
  $("dengar").querySelector("span").textContent = "Dengarkan titik ini";
  $("dengar").querySelector("use").setAttribute("href", "#i-putar");
}

function tampilkanAtur(nama, info) {
  $("nama-sumber").textContent = nama;
  $("info-sumber").textContent = info;
  $("taruh").hidden = true;
  $("atur").hidden = false;
  $("mulai").value = "0:00";
  $("dengar").hidden = !file;
  gambarPilihan();
  $("kirim").focus();
}

function ulangi() {
  urutan++;
  berhentiDengar();
  if (suara.src) URL.revokeObjectURL(suara.src);
  suara.removeAttribute("src");
  file = null; link = ""; durasi = 0; puncak = [];
  $("file").value = $("link").value = "";
  $("taruh").hidden = false;
  $("atur").hidden = true;
  galat("");
}

async function pakaiFile(f) {
  ulangi();
  if (!f) return;
  if (f.size > BATAS_BYTE) return galat("File lebih besar dari 1 GB.");
  const giliran = urutan;
  file = f;
  const ukuran = `${(f.size / 1024 ** 2).toLocaleString("id", { maximumFractionDigits: 1 })} MB`;
  tampilkanAtur(f.name, ukuran);
  suara.src = URL.createObjectURL(f);
  suara.onerror = () => {
    if (giliran !== urutan) return;
    $("dengar").hidden = true;
    $("info-sumber").textContent = `${ukuran}. Browser tidak bisa memutar format ini, tetapi tetap bisa diproses.`;
  };
  suara.onloadedmetadata = () => {
    if (giliran !== urutan || !Number.isFinite(suara.duration)) return;
    durasi = suara.duration;
    $("geser").max = Math.floor(durasi);
    $("info-sumber").textContent = `${jam(durasi)}, ${ukuran}. Geser bidang kuning ke bagian yang ingin diproses.`;
    gambarPilihan();
  };
  if (f.size > BATAS_GELOMBANG) return;
  try {
    // 8 kHz cukup untuk menggambar dan hemat memori
    const audio = await new OfflineAudioContext(1, 1, 8000).decodeAudioData(await f.arrayBuffer());
    if (giliran !== urutan) return;
    const isi = audio.getChannelData(0), n = 600, lebar = Math.max(1, Math.floor(isi.length / n));
    const mentah = Array.from({ length: n }, (_, i) => {
      let p = 0;
      for (let k = i * lebar; k < (i + 1) * lebar && k < isi.length; k++) p = Math.max(p, Math.abs(isi[k]));
      return p;
    });
    const tinggi = Math.max(...mentah) || 1;
    puncak = mentah.map((p) => (p / tinggi) * 100);
    gambarPilihan();
  } catch { /* tanpa gelombang, pemilih tetap bisa dipakai */ }
}

function pakaiLink(teks) {
  const t = teks.trim();
  if (!t) return;
  let host = "";
  try { host = new URL(t).hostname; } catch { /* ditangani di bawah */ }
  if (!/^(([a-z0-9-]+\.)*(youtube|tiktok)\.com|youtu\.be)$/.test(host)) {
    return galat("Hanya link YouTube dan TikTok yang diterima.");
  }
  ulangi();
  link = t;
  tampilkanAtur(host.includes("tiktok") ? "Video TikTok" : "Video YouTube", t);
}

// XMLHttpRequest dipakai karena fetch tidak memberi kabar kemajuan upload
function unggah(f, opsi) {
  return new Promise((beres, gagal) => {
    const x = new XMLHttpRequest();
    x.open("POST", "/api/unggah?" + new URLSearchParams({ nama: f.name, ...opsi }));
    x.upload.onprogress = (e) => {
      if (e.lengthComputable) $("kirim").style.setProperty("--p", e.loaded / e.total);
    };
    x.onload = () => {
      let isi = {};
      try { isi = JSON.parse(x.responseText); } catch { /* bukan JSON */ }
      if (x.status === 201) beres(isi);
      else gagal(new Error(typeof isi.detail === "string" ? isi.detail : "Upload ditolak."));
    };
    x.onerror = () => gagal(new Error("Upload terputus. Cek apakah jalankan.ps1 masih menyala."));
    x.send(f);
  });
}

/** Contoh yang bekerja: gelombang besar dan teksnya berjalan bersama, sekali.
    Klik kata atau gelombang untuk mengulang dari sana. */
function siapkanContoh() {
  const kanvas = $("kanvas-contoh");
  let t = 0;
  const kata = CONTOH.split(" ").map((teks) => {
    const el = elemen("span", { textContent: teks });
    el.dataset.w = "";
    const mulai = t, lama = 130 + teks.length * 38;
    t += lama + (/[.,]$/.test(teks) ? 260 : 0);
    el.style.setProperty("--lama", `${lama}ms`);
    return { el, mulai, lama };
  });
  $("contoh-teks").append(...kata.flatMap((k) => [k.el, " "]));
  // Tinggi batang mengikuti kata: naik di tengah kata, rendah di jeda
  const puncak = Array.from({ length: 360 }, (_, i) => {
    const w = (i / 360) * t;
    const k = kata.find((x) => w >= x.mulai && w < x.mulai + x.lama);
    if (!k) return 5;
    return 18 + 82 * Math.sin(((w - k.mulai) / k.lama) * Math.PI) * (0.55 + 0.45 * Math.abs(Math.sin(i * 1.7)));
  });
  let awal = 0, jalan = false;
  const gambar = (w) => {
    gambarGelombang(kanvas, puncak, w / t, ["#14171c", "#b39e00"]);
    let ke = -1;
    kata.forEach((k, i) => { if (k.mulai <= w) ke = i; });
    kata.forEach((k, i) => k.el.classList.toggle("kini", i === ke && w < t));
  };
  const langkah = (saat) => {
    if (!jalan) return;
    const w = Math.min(t, saat - awal);
    gambar(w);
    jalan = w < t && !$("baru").hidden && !$("taruh").hidden;
    if (jalan) requestAnimationFrame(langkah);
  };
  const mulaiDari = (w) => {
    awal = performance.now() - w;
    if (!jalan) { jalan = true; requestAnimationFrame(langkah); }
  };
  const diam = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const keTitik = (w) => (diam ? gambar(w) : mulaiDari(w));
  $("contoh-teks").addEventListener("click", (e) => {
    const k = kata.find((x) => x.el === e.target);
    if (k) keTitik(k.mulai);
  });
  kanvas.addEventListener("click", (e) => keTitik((e.offsetX / kanvas.clientWidth) * t));
  new ResizeObserver(() => { if (!jalan) gambar(diam ? kata[4].mulai : t); }).observe(kanvas);
  keTitik(diam ? kata[4].mulai : 0);
}
export function siapkanBaru({ buka, segarkan }) {
  siapkanContoh();
  $("file").addEventListener("change", (e) => pakaiFile(e.target.files[0]));
  $("link").addEventListener("paste", () => setTimeout(() => pakaiLink($("link").value)));
  $("link").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); pakaiLink(e.target.value); }
  });
  $("link").addEventListener("change", (e) => pakaiLink(e.target.value));
  $("ganti").addEventListener("click", ulangi);
  $("geser").addEventListener("input", (e) => { berhentiDengar(); aturMulai(Number(e.target.value)); });
  $("mulai").addEventListener("change", (e) => {
    const d = bacaJam(e.target.value);
    if (Number.isNaN(d)) return galat("Waktu mulai ditulis seperti 5:00 atau 1:05:00.");
    galat("");
    if (durasi) aturMulai(d);
  });
  document.querySelectorAll("[name=detik]").forEach((r) => r.addEventListener("change", gambarPilihan));
  new ResizeObserver(gambarPilihan).observe($("pemilih"));

  $("dengar").addEventListener("click", () => {
    if (!suara.paused) return berhentiDengar();
    suara.currentTime = bacaJam($("mulai").value) || 0;
    suara.play().then(() => {
      $("dengar").querySelector("span").textContent = "Berhenti";
      $("dengar").querySelector("use").setAttribute("href", "#i-jeda");
    }).catch(() => galat("Browser tidak bisa memutar file ini."));
  });
  suara.addEventListener("ended", berhentiDengar);

  // Taruh file di mana saja, juga saat sedang membaca hasil
  let dalam = 0;
  const berisiFile = (e) => e.dataTransfer?.types.includes("Files");
  addEventListener("dragenter", (e) => { if (berisiFile(e)) { dalam++; $("tirai").hidden = false; } });
  addEventListener("dragleave", (e) => { if (berisiFile(e) && --dalam <= 0) { dalam = 0; $("tirai").hidden = true; } });
  addEventListener("dragover", (e) => { if (berisiFile(e)) e.preventDefault(); });
  addEventListener("drop", (e) => {
    if (!berisiFile(e)) return;
    e.preventDefault();
    dalam = 0;
    $("tirai").hidden = true;
    buka("/");
    pakaiFile(e.dataTransfer.files[0]).catch((err) => galat(err.message));
  });

  $("formulir").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!file && !link) return;
    galat("");
    berhentiDengar();
    const opsi = {
      model: document.querySelector("[name=model]:checked").value,
      bahasa: document.querySelector("[name=bahasa]:checked").value,
      mulai: $("mulai").value,
      // Bagian yang melewati akhir rekaman sama saja dengan "sampai habis"
      detik: durasi && Number($("geser").value) + panjang() >= durasi ? 0 : panjang(),
    };
    const teks = $("kirim").querySelector("span");
    $("kirim").disabled = true;
    teks.textContent = file ? "Mengirim rekaman" : "Mengirim link";
    try {
      const { id } = file ? await unggah(file, opsi) : await kirimJson("/api/link", { link, ...opsi });
      ulangi();
      await segarkan();
      buka(`/rekaman/${id}`);
    } catch (err) {
      galat(err.message);
    } finally {
      $("kirim").disabled = false;
      $("kirim").style.removeProperty("--p");
      teks.textContent = "Buat transkrip";
    }
  });
}
