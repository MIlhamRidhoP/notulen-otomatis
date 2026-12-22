import { LABEL, jam, keterangan, kirimJson, panggil } from "./umum.js";

const $ = (id) => document.getElementById(id);
const id = location.pathname.split("/").pop();
const audio = $("audio");

function tampilkanGalat(err) {
  $("pesan").textContent = err.message;
}

function tampilkanTranskrip(r) {
  $("pemutar").hidden = false;
  audio.src = `/api/rekaman/${id}/audio`;
  $("srt").href = `/api/rekaman/${id}/srt`;
  if (!r.segmen.length) {
    $("pesan").textContent = "Tidak ada ucapan yang terdeteksi di bagian ini.";
    return;
  }
  // Audio di pemutar mulai dari r.mulai, sedangkan waktu segmen menurut rekaman asli
  const tombol = r.segmen.map((s) => {
    const b = document.createElement("button");
    b.type = "button";
    const waktu = document.createElement("time");
    waktu.textContent = jam(s.mulai);
    const teks = document.createElement("span");
    teks.textContent = s.teks;
    b.append(waktu, teks);
    b.addEventListener("click", () => {
      audio.currentTime = s.mulai - r.mulai;
      audio.play().catch(tampilkanGalat);
    });
    return b;
  });
  $("transkrip").replaceChildren(
    ...tombol.map((b) => {
      const li = document.createElement("li");
      li.append(b);
      return li;
    })
  );
  audio.addEventListener("timeupdate", () => {
    const kini = audio.currentTime + r.mulai + 0.05;
    const aktif = r.segmen.findLastIndex((s) => s.mulai <= kini);
    tombol.forEach((b, i) => b.classList.toggle("aktif", i === aktif));
  });
}

async function muat() {
  try {
    const r = await panggil(`/api/rekaman/${id}`);
    $("judul").textContent = r.judul;
    document.title = `${r.judul} - Notulen Otomatis`;
    $("info").textContent = `${LABEL[r.status]}. ${keterangan(r)}`;
    $("pesan").textContent = r.pesan ?? "";
    $("tindakan").hidden = r.status === "proses";
    if (r.status === "selesai") tampilkanTranskrip(r);
    else if (r.status !== "gagal") setTimeout(muat, 2000);
  } catch (err) {
    if ($("judul").textContent === "Memuat...") $("judul").textContent = "Tidak bisa dibuka";
    tampilkanGalat(err);
  }
}

$("ulang").addEventListener("click", async () => {
  try {
    const baru = await kirimJson(`/api/rekaman/${id}/ulang`, { model: $("model").value });
    location.href = `/rekaman/${baru.id}`;
  } catch (err) {
    tampilkanGalat(err);
  }
});

$("hapus").addEventListener("click", async () => {
  if (!confirm("Hapus transkrip dan audio rekaman ini dari laptop? Tidak bisa dikembalikan.")) return;
  try {
    // Lepas audio dulu, Windows menolak menghapus berkas yang sedang dibuka
    audio.removeAttribute("src");
    audio.load();
    await panggil(`/api/rekaman/${id}`, { method: "DELETE" });
    location.href = "/";
  } catch (err) {
    tampilkanGalat(err);
  }
});

muat();
