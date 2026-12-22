export const $ = (id) => document.getElementById(id);

export async function panggil(alamat, opsi) {
  let jawab;
  try {
    jawab = await fetch(alamat, opsi);
  } catch {
    throw new Error("Server tidak menjawab. Pastikan jalankan.ps1 masih menyala.");
  }
  if (jawab.status === 204) return null;
  const isi = await jawab.json().catch(() => ({}));
  if (!jawab.ok) throw new Error(typeof isi.detail === "string" ? isi.detail : "Permintaan ditolak.");
  return isi;
}

export function kirimJson(alamat, isi) {
  return panggil(alamat, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(isi),
  });
}

export function jam(detik) {
  const d = Math.max(0, Math.floor(detik));
  const j = Math.floor(d / 3600);
  const m = Math.floor((d % 3600) / 60);
  const s = String(d % 60).padStart(2, "0");
  return j ? `${j}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

/** "5:00" menjadi 300. NaN kalau tidak terbaca; pemeriksaan resminya ada di server. */
export function bacaJam(teks) {
  if (!/^\d+(:\d{1,2}){0,2}$/.test(teks.trim())) return Number.NaN;
  return teks.trim().split(":").reduce((a, b) => a * 60 + Number(b), 0);
}

export function elemen(nama, isi = {}, ...anak) {
  const e = Object.assign(document.createElement(nama), isi);
  e.append(...anak);
  return e;
}

/** Batang gelombang suara. Bagian sebelum `lewat` (0-1) diberi warna kedua. */
export function gambarGelombang(kanvas, puncak, lewat = 0, warna = ["#14171c", "#14171c"]) {
  const skala = devicePixelRatio || 1;
  const w = kanvas.clientWidth, h = kanvas.clientHeight;
  if (!w || !h) return;
  if (kanvas.width !== Math.round(w * skala)) kanvas.width = Math.round(w * skala);
  if (kanvas.height !== Math.round(h * skala)) kanvas.height = Math.round(h * skala);
  const c = kanvas.getContext("2d");
  c.setTransform(skala, 0, 0, skala, 0, 0);
  c.clearRect(0, 0, w, h);
  if (!puncak.length) return;
  const batang = Math.max(1, Math.floor(w / 4));
  for (let i = 0; i < batang; i++) {
    const dari = Math.floor((i * puncak.length) / batang);
    const sampai = Math.max(dari + 1, Math.floor(((i + 1) * puncak.length) / batang));
    let p = 0;
    for (let k = dari; k < sampai; k++) p = Math.max(p, puncak[k] ?? 0);
    const t = Math.max(2, (p / 100) * (h - 8));
    c.fillStyle = i / batang < lewat ? warna[0] : warna[1];
    c.fillRect(i * 4, (h - t) / 2, 2.5, t);
  }
}
