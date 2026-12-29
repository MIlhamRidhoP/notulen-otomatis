/* Layar hasil: transkrip yang ikut suara, pemutar bergelombang, dan versi per model dan bahasa. */
import { $, elemen, gambarGelombang, jam, kirimJson, panggil } from "./umum.js";
import { kunci } from "./utama.js";

const MODEL = [["small", "small"], ["medium", "medium"], ["large-v2", "large-v2"]];
const BAHASA = [["id", "Indonesia"], ["en", "Inggris"], ["auto", "Otomatis"]];
const namaBahasa = new Intl.DisplayNames(["id"], { type: "language" });
const audio = $("audio");
let kini = null;      // rekaman yang tampil, lengkap dengan segmen
let tertunda = null;  // id yang sedang dimuat
let kata = [];        // [{ el, mulai, selesai, segmen }]
let aktif = -1, ikut = true, tujuan = null;
let aksi;

const galat = (teks) => { $("pesan-hasil").textContent = teks; };
const durasi = () => (Number.isFinite(audio.duration) ? audio.duration : 0);

/* ---------- Transkrip ---------- */

function kabarHasil(segmen) {
  if (!segmen.length) return "Tidak ada ucapan yang terdeteksi di bagian ini.";
  if (segmen.some((s) => s.kata?.length)) return "";
  return "Waktu per kata tidak tersedia untuk rekaman ini. Sorotan dan lompatan mengikuti kalimat.";
}

function gambarTranskrip() {
  kata = [];
  $("transkrip").replaceChildren(...kini.segmen.map((s, i) => {
    const p = elemen("p");
    // Hasil versi lama tidak punya waktu per kata, jadi satu kalimat dianggap satu kata
    const isi = s.kata?.length ? s.kata : [[s.teks, s.mulai, s.selesai]];
    isi.forEach(([teks, mulai, selesai], n) => {
      const el = elemen("span", { textContent: teks });
      el.dataset.w = kata.length;
      kata.push({ el, teks, mulai: mulai - kini.mulai, selesai: selesai - kini.mulai, segmen: i });
      p.append(n ? " " : "", el);
    });
    const b = elemen("button", { type: "button", textContent: jam(s.mulai) });
    b.setAttribute("aria-label", `Putar dari ${jam(s.mulai)}`);
    b.addEventListener("click", () => lompat(s.mulai - kini.mulai, true));
    return elemen("li", {}, b, p);
  }));
}

function lompat(detik, mainkan) {
  ikut = true;
  $("ikuti").hidden = true;
  audio.currentTime = Math.max(0, detik + 0.01);
  if (mainkan) audio.play().catch(() => galat("Audio tidak bisa diputar."));
  segarkanPosisi();
}

/** Kata terakhir yang sudah mulai diucapkan pada detik t. */
function cariKata(t) {
  let a = 0, b = kata.length - 1, h = -1;
  while (a <= b) {
    const m = (a + b) >> 1;
    if (kata[m].mulai <= t) { h = m; a = m + 1; } else b = m - 1;
  }
  return h;
}

function keKata(halus = true) {
  const el = kata[aktif]?.el;
  if (!el) return;
  const kotak = el.getBoundingClientRect();
  if (kotak.top > innerHeight * 0.2 && kotak.bottom < innerHeight * 0.68) return;
  const pelan = halus && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  scrollTo({ top: scrollY + kotak.top - innerHeight * 0.35, behavior: pelan ? "smooth" : "instant" });
}

function segarkanPosisi() {
  if (!kini || $("pemutar").hidden) return;
  const t = audio.currentTime;
  $("kini").textContent = jam(t + kini.mulai);
  $("posisi").value = t;
  $("posisi").setAttribute("aria-valuetext", jam(t + kini.mulai));
  gambarGelombang($("kanvas"), kini.gelombang, durasi() ? t / durasi() : 0, ["#1a3fae", "#9aa3b0"]);
  const i = cariKata(t);
  if (i === aktif) return;
  kata[aktif]?.el.classList.remove("kini");
  aktif = i;
  const k = kata[i];
  if (!k) return;
  k.el.style.setProperty("--lama", `${audio.paused ? 0 : Math.max(0.08, (k.selesai - t) / audio.playbackRate)}s`);
  k.el.classList.add("kini");
  if (ikut && !audio.paused) keKata();
}

function putaran() {
  segarkanPosisi();
  if (!audio.paused) requestAnimationFrame(putaran);
}

function putarJeda() {
  if (audio.paused) audio.play().catch(() => galat("Audio tidak bisa diputar."));
  else audio.pause();
}

/* ---------- Pencarian ---------- */

let temuan = [], temuanKe = -1;

function cari() {
  document.querySelectorAll("#transkrip mark").forEach((m) => m.replaceWith(...m.childNodes));
  document.querySelectorAll("#transkrip [data-w]").forEach((e) => e.normalize());
  const q = $("cari").value.trim().toLowerCase();
  temuan = []; temuanKe = -1;
  if (q) {
    kini.segmen.forEach((_, i) => {
      // Dicari per kalimat supaya frasa beberapa kata juga ketemu
      const milik = kata.filter((k) => k.segmen === i);
      let teks = "";
      const awal = milik.map((k) => { const a = teks.length; teks += k.teks + " "; return a; });
      for (let p = teks.toLowerCase().indexOf(q); p >= 0; p = teks.toLowerCase().indexOf(q, p + q.length)) {
        const kena = milik.filter((k, n) => awal[n] < p + q.length && awal[n] + k.teks.length > p);
        if (kena.length) temuan.push(kena);
      }
    });
    new Set(temuan.flat()).forEach((k) => {
      const m = elemen("mark");
      m.append(...k.el.childNodes);
      k.el.append(m);
    });
  }
  $("temuan").textContent = q ? (temuan.length ? `${temuan.length} temuan` : "Tidak ada") : "";
}

function temuanBerikut(arah) {
  if (!temuan.length) return;
  temuanKe = (temuanKe + arah + temuan.length) % temuan.length;
  $("temuan").textContent = `${temuanKe + 1} dari ${temuan.length}`;
  lompat(temuan[temuanKe][0].mulai, false);
  keKata();
}

/* ---------- Salin ---------- */

function teksSalinan(denganWaktu) {
  if (denganWaktu) return kini.segmen.map((s) => `[${jam(s.mulai)}] ${s.teks}`).join("\n");
  // Tanpa waktu: kalimat disambung, paragraf baru setelah jeda bicara 2 detik
  return kini.segmen.reduce((teks, s, i, semua) => {
    if (!i) return s.teks;
    return teks + (s.mulai - semua[i - 1].selesai >= 2 ? "\n\n" : " ") + s.teks;
  }, "");
}

function menuSalin(terbuka) {
  $("menu-salin").hidden = !terbuka;
  $("salin").setAttribute("aria-expanded", String(terbuka));
}

let kabarSalin;
async function salin(denganWaktu) {
  menuSalin(false);
  $("salin").focus();
  try {
    await navigator.clipboard.writeText(teksSalinan(denganWaktu));
    galat("");
    $("salin").querySelector("span").textContent = "Tersalin";
    clearTimeout(kabarSalin);
    kabarSalin = setTimeout(() => { $("salin").querySelector("span").textContent = "Salin"; }, 2000);
  } catch {
    galat("Browser menolak akses papan klip. Blok teksnya lalu tekan Ctrl+C.");
  }
}

/* ---------- Kepala dan proses ---------- */

/** Satu tombol per model atau bahasa. Pilihan yang satunya lagi tetap sama. */
function gambarVersi(r, data, wadah, sifat, pilihan) {
  const saudara = data.filter((v) => kunci(v) === kunci(r));
  wadah.replaceChildren(...pilihan.map(([nilai, nama]) => {
    const minta = { model: r.model, bahasa: r.bahasa, [sifat]: nilai };
    const cocok = saudara.filter((v) => v.model === minta.model && v.bahasa === minta.bahasa);
    const ada = cocok.find((v) => v.id === r.id) ?? cocok.find((v) => v.status === "selesai") ?? cocok[0];
    const b = elemen("button", { type: "button", textContent: nama });
    b.setAttribute("aria-pressed", String(nilai === r[sifat]));
    if (ada) {
      b.addEventListener("click", () => aksi.buka(`/rekaman/${ada.id}`));
    } else {
      b.classList.add("belum");
      b.prepend(ikon("tambah"));
      b.title = `Proses bagian yang sama dengan ${sifat} ${nama}`;
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          const baru = await kirimJson(`/api/rekaman/${r.id}/ulang`, minta);
          await aksi.segarkan();
          aksi.buka(`/rekaman/${baru.id}`);
        } catch (e) { galat(e.message); b.disabled = false; }
      });
    }
    return b;
  }));
}

function ikon(nama) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const u = document.createElementNS("http://www.w3.org/2000/svg", "use");
  u.setAttribute("href", `#i-${nama}`);
  s.append(u);
  return s;
}

const TAHAP = [["unduh", "Mengambil audio dari link"], ["siapkan", "Menyiapkan model"], ["dengar", "Mendengarkan dan menulis"], ["cocokkan", "Mencocokkan tiap kata dengan waktunya"]];

function gambarProses(r) {
  const jalan = r.status === "proses";
  $("kerja").hidden = !(jalan || r.status === "antre");
  if ($("kerja").hidden) return;
  const tahap = TAHAP.filter(([k]) => k !== "unduh" || r.link);
  const ke = Math.max(0, tahap.findIndex(([k]) => k === r.tahap));
  const judul = !jalan ? "Menunggu giliran" : r.persen ? `${tahap[ke][1]}, ${r.persen}%` : tahap[ke][1];
  if ($("kerja-judul").textContent !== judul) $("kerja-judul").textContent = judul;
  const lajur = document.querySelector(".lajur");
  // Belum ada persen: bilah bergerak bolak-balik supaya jelas prosesnya hidup
  lajur.classList.toggle("mencari", jalan && !r.persen);
  lajur.style.setProperty("--p", jalan ? (r.persen ?? 0) / 100 : 0);
  if (jalan && r.persen) lajur.setAttribute("aria-valuenow", r.persen);
  else lajur.removeAttribute("aria-valuenow");
  $("tahapan").replaceChildren(...tahap.map(([, teks], i) => {
    const li = elemen("li", { textContent: teks });
    li.classList.toggle("lewat", jalan && i < ke);
    if (jalan && i === ke) li.setAttribute("aria-current", "step");
    return li;
  }));
}

const alat = (tampil) => document.querySelectorAll(".alat").forEach((a) => { a.hidden = !tampil; });

export function tutupHasil() {
  audio.pause();
  if (audio.src) { audio.removeAttribute("src"); audio.load(); }
  kini = tertunda = null;
  $("pemutar").hidden = $("ikuti").hidden = $("yakin").hidden = true;
}

/** Dipanggil saat pindah rekaman dan setiap kali daftar berubah. */
export async function perbaruiHasil(id, data) {
  const r = data.find((v) => v.id === id);
  if (!r) {
    tutupHasil();
    $("transkrip").replaceChildren();
    $("kerja").hidden = true;
    alat(false);
    $("judul").textContent = "Rekaman tidak ditemukan";
    $("info").textContent = "Mungkin sudah dihapus.";
    return;
  }
  alat(true);
  document.title = `${r.judul} - Notulen`;
  $("judul").textContent = r.judul;
  const bagian = r.detik ? `${jam(r.mulai)} sampai ${jam(r.mulai + r.detik)}` : r.mulai ? `Mulai ${jam(r.mulai)}` : "Rekaman utuh";
  const terdengar = r.terdeteksi ? `, terdeteksi bahasa ${namaBahasa.of(r.terdeteksi)}` : "";
  $("info").textContent = bagian + terdengar + (r.lama_proses ? `, selesai dalam ${Math.round(r.lama_proses)} detik` : "");
  gambarVersi(r, data, $("versi"), "model", MODEL);
  gambarVersi(r, data, $("versi-bahasa"), "bahasa", BAHASA);
  gambarProses(r);
  const selesai = r.status === "selesai";
  $("kotak-cari").hidden = $("kotak-salin").hidden = $("srt").hidden = !selesai;
  $("hapus").disabled = r.status === "proses";
  if (kini?.id === id || (selesai && tertunda === id)) return;

  // Pindah versi: teruskan dari detik yang sama
  const lanjut = kini && kunci(kini) === kunci(r) ? { t: audio.currentTime, main: !audio.paused } : null;
  if (!selesai) {
    tutupHasil();
    $("transkrip").replaceChildren();
    galat(r.pesan ?? "");
    return;
  }
  tertunda = id;
  try {
    const lengkap = await panggil(`/api/rekaman/${id}`);
    if (tertunda !== id) return;
    kini = lengkap;
  } catch (e) {
    tertunda = null;
    return galat(e.message);
  }
  aktif = -1; ikut = true;
  $("yakin").hidden = $("ikuti").hidden = true;
  $("cari").value = "";
  galat(kabarHasil(kini.segmen));
  gambarTranskrip();
  cari();
  if (!lanjut) scrollTo(0, 0);
  $("srt").href = `/api/rekaman/${id}/srt`;
  $("pemutar").hidden = false;
  audio.src = `/api/rekaman/${id}/audio`;
  audio.playbackRate = Number($("laju").value);
  tujuan = lanjut;
}

export function siapkanHasil(a) {
  aksi = a;
  audio.addEventListener("loadedmetadata", () => {
    audio.playbackRate = Number($("laju").value);
    $("posisi").max = audio.duration;
    $("total").textContent = jam(audio.duration + (kini?.mulai ?? 0));
    if (tujuan) {
      audio.currentTime = tujuan.t;
      if (tujuan.main) audio.play().catch(() => {});
      tujuan = null;
    }
    segarkanPosisi();
  });
  audio.addEventListener("seeked", segarkanPosisi);
  audio.addEventListener("play", putaran);
  for (const ev of ["play", "pause", "emptied"]) {
    audio.addEventListener(ev, () => {
      $("putar").querySelector("use").setAttribute("href", audio.paused ? "#i-putar" : "#i-jeda");
      $("putar").setAttribute("aria-label", audio.paused ? "Putar" : "Jeda");
    });
  }
  $("putar").addEventListener("click", putarJeda);
  $("laju").addEventListener("change", (e) => { audio.playbackRate = Number(e.target.value); });
  $("transkrip").addEventListener("click", (e) => {
    const el = e.target.closest("[data-w]");
    // Jangan lompat saat pengguna sedang memblok teks untuk disalin
    if (el && getSelection().isCollapsed) lompat(kata[el.dataset.w].mulai, true);
  });

  // Gelombang: geser untuk pindah, arahkan untuk mengintip kalimatnya
  $("posisi").addEventListener("input", (e) => lompat(Number(e.target.value), false));
  $("posisi").addEventListener("pointermove", (e) => {
    const kotak = e.currentTarget.getBoundingClientRect();
    const x = Math.min(1, Math.max(0, (e.clientX - kotak.left) / kotak.width));
    const k = kata[cariKata(x * durasi())];
    $("intip").hidden = !k;
    if (!k) return;
    const teks = kini.segmen[k.segmen].teks;
    $("intip").textContent = `${jam(x * durasi() + kini.mulai)}  ${teks.length > 90 ? teks.slice(0, 90) + "..." : teks}`;
    const lebar = $("intip").offsetWidth / 2;
    const kiri = Math.max(lebar, Math.min(kotak.width - lebar, x * kotak.width));
    $("intip").style.left = `${kiri}px`;
  });
  $("posisi").addEventListener("pointerleave", () => { $("intip").hidden = true; });
  new ResizeObserver(segarkanPosisi).observe($("kanvas"));

  // Berhenti mengikuti begitu pengguna menggulir sendiri
  for (const ev of ["wheel", "touchmove"]) {
    addEventListener(ev, () => {
      if (!kini || audio.paused) return;
      ikut = false;
      $("ikuti").hidden = false;
    }, { passive: true });
  }
  $("ikuti").addEventListener("click", () => { ikut = true; $("ikuti").hidden = true; keKata(); });

  $("cari").addEventListener("input", () => { if (kini) cari(); });
  $("cari").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); temuanBerikut(e.shiftKey ? -1 : 1); }
    if (e.key === "Escape") { e.target.value = ""; cari(); e.target.blur(); }
  });

  addEventListener("keydown", (e) => {
    if (!kini || e.ctrlKey || e.altKey || e.metaKey || e.target.closest("input:not([type=range]), select, textarea")) return;
    if (e.key === "/") { e.preventDefault(); $("cari").focus(); }
    else if (e.key === " " && !e.target.closest("button, a")) { e.preventDefault(); putarJeda(); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      lompat(audio.currentTime + (e.key === "ArrowLeft" ? -5 : 5), false);
    }
  });

  $("salin").addEventListener("click", () => {
    menuSalin($("menu-salin").hidden);
    if (!$("menu-salin").hidden) $("menu-salin").querySelector("button").focus();
  });
  $("menu-salin").addEventListener("click", (e) => {
    const b = e.target.closest("[data-salin]");
    if (b && kini) salin(b.dataset.salin === "waktu").catch((err) => galat(err.message));
  });
  addEventListener("click", (e) => { if (!e.target.closest("#kotak-salin")) menuSalin(false); });
  $("kotak-salin").addEventListener("keydown", (e) => {
    if (e.key === "Escape") { menuSalin(false); $("salin").focus(); }
  });

  $("hapus").addEventListener("click", () => { $("yakin").hidden = false; $("hapus-batal").focus(); });
  $("hapus-batal").addEventListener("click", () => { $("yakin").hidden = true; $("hapus").focus(); });
  $("hapus-ya").addEventListener("click", async () => {
    const id = Number(location.pathname.split("/").pop());
    try {
      tutupHasil(); // lepas audio dulu, Windows menolak menghapus berkas yang sedang dibuka
      await panggil(`/api/rekaman/${id}`, { method: "DELETE" });
      aksi.buka("/");
      await aksi.segarkan();
    } catch (e) { galat(e.message); }
  });
}
