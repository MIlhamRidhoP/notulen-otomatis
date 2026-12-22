import { LABEL, keterangan, kirimJson, panggil } from "./umum.js";

const $ = (id) => document.getElementById(id);
const asal = () => document.querySelector("input[name=asal]:checked").value;

document.querySelectorAll("input[name=asal]").forEach((r) =>
  r.addEventListener("change", () => {
    $("bagian-file").hidden = asal() !== "file";
    $("bagian-link").hidden = asal() !== "link";
    $("pesan").textContent = "";
  })
);

// XMLHttpRequest dipakai karena fetch tidak memberi kabar kemajuan upload
function unggah(file, opsi) {
  return new Promise((beres, gagal) => {
    const x = new XMLHttpRequest();
    x.open("POST", "/api/unggah?" + new URLSearchParams({ nama: file.name, ...opsi }));
    x.upload.onprogress = (e) => {
      if (e.lengthComputable) $("kemajuan").value = (e.loaded / e.total) * 100;
    };
    x.onload = () => {
      if (x.status === 201) return beres();
      let detail;
      try { detail = JSON.parse(x.responseText).detail; } catch { /* bukan JSON */ }
      gagal(new Error(typeof detail === "string" ? detail : "Upload ditolak."));
    };
    x.onerror = () => gagal(new Error("Upload terputus. Cek apakah jalankan.ps1 masih menyala dan file tidak lebih dari 1 GB."));
    x.send(file);
  });
}

$("formulir").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("pesan").textContent = "";
  const opsi = { model: $("model").value, mulai: $("mulai").value, detik: Number($("detik").value) };
  const file = $("file").files[0];
  $("kirim").disabled = true;
  try {
    if (asal() === "file") {
      if (!file) throw new Error("Pilih file dulu.");
      $("kemajuan").value = 0;
      $("kemajuan").hidden = false;
      await unggah(file, opsi);
      $("file").value = "";
    } else {
      if (!$("link").value.trim()) throw new Error("Tempel link dulu.");
      await kirimJson("/api/link", { link: $("link").value, ...opsi });
      $("link").value = "";
    }
    await segarkan();
  } catch (err) {
    $("pesan").textContent = err.message;
  } finally {
    $("kirim").disabled = false;
    $("kemajuan").hidden = true;
  }
});

function baris(r) {
  const li = document.createElement("li");
  const a = document.createElement("a");
  a.href = `/rekaman/${r.id}`;
  a.textContent = r.judul;
  const status = document.createElement("span");
  status.className = `status ${r.status}`;
  status.textContent = LABEL[r.status];
  const info = document.createElement("p");
  info.className = "redup";
  info.textContent = keterangan(r);
  li.append(a, status, info);
  if (r.pesan) {
    const pesan = document.createElement("p");
    pesan.className = "galat";
    pesan.textContent = r.pesan;
    li.append(pesan);
  }
  return li;
}

let terakhir = "";
async function segarkan() {
  const data = await panggil("/api/rekaman");
  // Gambar ulang hanya kalau berubah, supaya fokus keyboard tidak hilang
  const kini = JSON.stringify(data);
  if (kini === terakhir) return;
  terakhir = kini;
  $("kosong").hidden = data.length > 0;
  $("daftar").replaceChildren(...data.map(baris));
}

async function putar() {
  try { await segarkan(); } catch { /* dicoba lagi 2 detik kemudian */ }
  setTimeout(putar, 2000);
}
putar();
