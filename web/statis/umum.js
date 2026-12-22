export const LABEL = { antre: "Antre", proses: "Diproses", selesai: "Selesai", gagal: "Gagal" };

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
  const d = Math.floor(detik);
  const j = Math.floor(d / 3600);
  const m = Math.floor((d % 3600) / 60);
  const s = String(d % 60).padStart(2, "0");
  return j ? `${j}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

export function keterangan(r) {
  const bagian = r.detik ? `${jam(r.mulai)} sampai ${jam(r.mulai + r.detik)}` : `${jam(r.mulai)} sampai habis`;
  const lama = r.lama_proses ? `, diproses ${Math.round(r.lama_proses)} detik` : "";
  return `Model ${r.model}, bagian ${bagian}${lama}`;
}
