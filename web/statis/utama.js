/* Rute, daftar rekaman, dan pembaruan berkala. Isi layar ada di baru.js dan hasil.js. */
import { $, elemen, jam, panggil } from "./umum.js";
import { siapkanBaru } from "./baru.js";
import { perbaruiHasil, siapkanHasil, tutupHasil } from "./hasil.js";

let data = [];
const idKini = () => Number(location.pathname.match(/^\/rekaman\/(\d+)$/)?.[1]) || null;

/** Rekaman dengan sumber dan bagian yang sama hanya beda model atau bahasa, jadi tampil sebagai satu. */
export const kunci = (r) => (r.sumber ? `${r.sumber}|${r.mulai}|${r.detik}` : `id${r.id}`);

export function buka(alamat) {
  if (alamat !== location.pathname) history.pushState(null, "", alamat);
  tampilkanRute();
}

function tampilkanRute() {
  const id = idKini();
  document.body.classList.toggle("lihat-hasil", Boolean(id));
  $("baru").hidden = Boolean(id);
  $("hasil").hidden = !id;
  if (id) {
    perbaruiHasil(id, data).catch(console.error);
  } else {
    tutupHasil();
    document.title = "Notulen";
  }
  gambarDaftar();
}

const STATUS = {
  antre: () => "Menunggu giliran",
  proses: (r) => `Diproses${r.persen == null ? "" : ` ${r.persen}%`}`,
  gagal: () => "Gagal",
};

function gambarDaftar() {
  const grup = new Map();
  for (const r of data) grup.set(kunci(r), [...(grup.get(kunci(r)) ?? []), r]);
  const id = idKini();
  $("daftar-kosong").hidden = data.length > 0;
  document.querySelector(".baru").toggleAttribute("aria-current", !id);
  const fokus = document.activeElement?.closest?.("#daftar a")?.getAttribute("href");
  $("daftar").replaceChildren(...[...grup.values()].map((versi) => {
    const r = versi.find((v) => v.status === "proses") ?? versi.find((v) => v.status === "selesai") ?? versi[0];
    const bagian = r.detik ? `${jam(r.mulai)} sampai ${jam(r.mulai + r.detik)}` : r.mulai ? `mulai ${jam(r.mulai)}` : "utuh";
    const a = elemen("a", { href: `/rekaman/${r.id}` },
      elemen("b", { textContent: r.judul }),
      elemen("small", { textContent: STATUS[r.status]?.(r) ?? `${[...new Set(versi.map((v) => v.model))].reverse().join(", ")}, ${bagian}` }));
    a.dataset.rute = "";
    a.classList.toggle("gagal", r.status === "gagal");
    a.toggleAttribute("aria-current", versi.some((v) => v.id === id));
    if (r.status === "proses") {
      const i = elemen("i");
      i.style.setProperty("--p", `${r.persen ?? 0}%`);
      a.append(i);
    }
    return elemen("li", {}, a);
  }));
  if (fokus) $("daftar").querySelector(`a[href="${fokus}"]`)?.focus();
}

let terakhir = "";
export async function segarkan() {
  const baru = await panggil("/api/rekaman");
  const teks = JSON.stringify(baru);
  if (teks === terakhir) return;
  terakhir = teks;
  data = baru;
  gambarDaftar();
  if (idKini()) perbaruiHasil(idKini(), data).catch(console.error);
}

document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-rute]");
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
  e.preventDefault();
  buka(a.getAttribute("href"));
});
addEventListener("popstate", tampilkanRute);

siapkanBaru({ buka, segarkan });
siapkanHasil({ buka, segarkan });

async function putar() {
  try { await segarkan(); } catch { /* server mati sebentar, dicoba lagi */ }
  setTimeout(putar, data.some((r) => r.status === "proses" || r.status === "antre") ? 1000 : 3000);
}
await segarkan().catch((e) => { $("pesan-baru").textContent = e.message; });
tampilkanRute();
setTimeout(putar, 1000);
