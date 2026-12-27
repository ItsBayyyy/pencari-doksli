"use strict";

const $ = (id) => document.getElementById(id);
const angka = (n, d = 2) => n.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
const NAMA_METODE = { bm25: "BM25", tfidf: "TF-IDF" };
const NAMA_TIPE = { semua: "Semua", doksli: "Doksli", stiker: "Stiker" };
const JUDUL = { cari: "Pencari Doksli", buat: "Buat stiker", koleksi: "Koleksi", tambah: "Tambah gambar", ubah: "Ubah gambar", terhapus: "Terhapus", evaluasi: "Evaluasi" };
// Skor gambar di bawah ini setara dengan kemiripan antar-gambar acak.
const SKOR_YAKIN = 0.35;

let doksli = [];
let metode = "bm25";
let tipe = "semua";
let sinonim = false;

/* ---------- Util ---------- */
// Teks selalu masuk sebagai text node, jadi isi stiker tidak pernah dibaca sebagai HTML.
function el(tag, atribut = {}, ...anak) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(atribut)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...anak.flat().filter((a) => a != null && a !== false));
  return e;
}

async function api(url, opsi) {
  let r;
  try {
    r = await fetch(url, opsi);
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new Error("Server tidak merespons. Pastikan main.py masih berjalan, lalu coba lagi.");
  }
  if (!r.ok) {
    const isi = await r.json().catch(() => ({}));
    const galat = new Error(typeof isi.detail === "string" ? isi.detail : "Permintaan gagal. Coba lagi.");
    galat.kode = r.status;
    throw galat;
  }
  return r;
}
const json = async (url, opsi) => (await api(url, opsi)).json();
const kirim = (data, signal) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data), signal });

const umumkan = (teks) => { $("pengumuman").textContent = teks; };
const cariDoksli = (id) => doksli.find((d) => d.id === id);
const ikonTutup = () => {
  const t = document.createElement("template");
  t.innerHTML = '<svg class="ikon" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  return t.content;
};

/* ---------- Format unduhan ---------- */
const FORMAT = {
  stiker: { alamat: "stiker", pilihan: { webp: "WebP", png: "PNG", jpeg: "JPEG" }, ket: "Pilih WebP untuk stiker WhatsApp." },
  doksli: { alamat: "gambar", pilihan: { asli: "Asli", webp: "WebP", png: "PNG", jpeg: "JPEG" }, ket: "Asli mengunduh file apa adanya." },
};
const format = {};
for (const [jenis, { pilihan }] of Object.entries(FORMAT)) {
  const simpanan = localStorage.getItem(`format-${jenis}`);
  format[jenis] = simpanan in pilihan ? simpanan : Object.keys(pilihan)[0];
}

function pilihanFormat(jenis, nama) {
  return el("fieldset", { class: "format" }, el("legend", {}, "Format unduhan"),
    el("div", { class: "segmen" }, Object.entries(FORMAT[jenis].pilihan).map(([nilai, teks]) => el("label", {}, el("input", {
      type: "radio", name: nama, value: nilai, checked: nilai === format[jenis],
      onchange: () => { format[jenis] = nilai; localStorage.setItem(`format-${jenis}`, nilai); },
    }), el("span", {}, teks)))),
    el("p", { class: "ket" }, FORMAT[jenis].ket));
}

// Alamatnya diisi saat diklik supaya selalu mengikuti format yang sedang dipilih.
const urlUnduh = (jenis, id) => `/${FORMAT[jenis].alamat}/${id}?unduh=1${format[jenis] === "asli" ? "" : `&format=${format[jenis]}`}`;
const tautanUnduh = (jenis, id, kelas, teks) => el("a", {
  class: kelas, href: urlUnduh(jenis, id), download: true, onclick: (e) => { e.currentTarget.href = urlUnduh(jenis, id); },
}, teks);

/* ---------- Kartu dan rincian ---------- */
// Nama berkas berubah saat gambar diganti, jadi URL-nya ikut berubah dan cache lama tidak terpakai.
const urlDoksli = (jenis, id) => `/${jenis}/${id}?v=${encodeURIComponent(cariDoksli(id).file)}`;
const urlGambar = (x) => (x.jenis === "stiker" ? `/stiker/${x.id}?v=${x.versi}` : urlDoksli("thumb", x.id));

function kartu(x, keterangan) {
  return el("li", {}, el("button", { type: "button", class: "kartu", onclick: () => bukaRincian(x) },
    el("div", { class: "gbr" }, el("img", { src: urlGambar(x), alt: "", loading: "lazy", width: 400, height: 400 })),
    el("strong", {}, x.judul),
    keterangan && el("small", {}, keterangan)));
}
const kisi = (daftar, ket) => el("ul", { class: "kisi" }, daftar.map((x) => kartu(x, ket?.(x))));

// Koleksi besar ditampilkan sebagian dulu supaya halaman tetap ringan.
function kisiBertahap(daftar, ket, langkah = 12) {
  const isi = kisi(daftar.slice(0, langkah), ket);
  let tampil = isi.children.length;
  if (tampil >= daftar.length) return isi;
  const tombol = el("button", { type: "button", class: "tombol lagi", onclick: () => {
    const baru = daftar.slice(tampil, tampil + langkah * 4).map((x) => kartu(x, ket?.(x)));
    tampil += baru.length;
    isi.append(...baru);
    baru[0].querySelector("button").focus({ preventScroll: true });
    if (tampil >= daftar.length) tombol.remove();
  } }, "Tampilkan lebih banyak");
  return el("div", {}, isi, tombol);
}
const kartuDoksli = (d) => ({ id: d.id, jenis: "doksli", doksli_id: d.id, judul: d.nama });

function bukaRincian(x) {
  const d = cariDoksli(x.doksli_id);
  const stiker = x.jenis === "stiker";
  const dlg = $("rincian");
  const tutup = () => dlg.close();
  dlg.replaceChildren(el("div", { class: "rincian" },
    el("img", { src: stiker ? urlGambar(x) : urlDoksli("gambar", x.id), alt: stiker ? `Stiker ${x.judul}` : d.deskripsi || d.nama }),
    el("div", { class: "rincian-isi" },
      el("div", { class: "rincian-atas" },
        el("div", {}, el("h2", { id: "rincian-judul" }, x.judul),
          el("p", { class: "catatan" }, stiker ? `Stiker dari ${d.nama}` : d.deskripsi)),
        el("button", { type: "button", class: "tombol-ikon", "aria-label": "Tutup", onclick: tutup }, ikonTutup())),
      !stiker && d.teks_meme.length > 0 && el("div", {}, el("h3", {}, "Teks yang biasa dipakai"),
        el("ul", {}, d.teks_meme.map((t) => el("li", {}, el("button", {
          type: "button", class: "tautan", title: "Buat stiker dengan teks ini",
          onclick: () => { tutup(); pergi(`/buat?${new URLSearchParams({ doksli: d.id, teks: t })}`); },
        }, t))))),
      !stiker && d.tag && el("div", {}, el("h3", {}, "Tag"), el("p", { class: "catatan" }, d.tag)),
      pilihanFormat(x.jenis, "format-rincian"),
      el("div", { class: "aksi" },
        tautanUnduh(x.jenis, x.id, "tombol utama", stiker ? "Unduh stiker" : "Unduh gambar"),
        stiker
          ? el("button", { type: "button", class: "tombol", onclick: () => bukaRincian(kartuDoksli(d)) }, "Lihat gambar asli")
          : el("button", { type: "button", class: "tombol", onclick: () => { tutup(); pergi(`/buat?doksli=${d.id}`); } }, "Buat stiker")),
      el("div", { class: "kelola" },
        el("button", { type: "button", class: "tautan", onclick: () => { tutup(); pergi(stiker ? `/buat?stiker=${x.id}` : `/ubah?id=${d.id}`); } }, "Ubah"),
        el("button", { type: "button", class: "tautan", onclick: () => konfirmasiHapus(x) }, "Hapus")))));
  if (!dlg.open) dlg.showModal();
}
async function konfirmasiHapus(x) {
  const stiker = x.jenis === "stiker";
  const galat = el("p", { class: "galat", role: "alert" });
  const dampak = el("p", { class: "catatan" }, `${stiker ? "Stiker" : "Gambar"} ini hilang dari pencarian dan koleksi. Kamu bisa mengembalikannya dari halaman Terhapus.`);
  const batal = el("button", { type: "button", class: "tombol", onclick: () => bukaRincian(x) }, "Batal");
  const hapus = el("button", { type: "button", class: "tombol bahaya" }, stiker ? "Hapus stiker" : "Hapus gambar");
  hapus.addEventListener("click", async () => {
    hapus.disabled = true;
    galat.textContent = "";
    try {
      await api(`/api/${x.jenis}/${x.id}`, { method: "DELETE" });
      if (!stiker) doksli = await json("/api/doksli");
      rute();
      umumkan(`${x.judul} dihapus`);
    } catch (e) {
      galat.textContent = e.message;
      hapus.disabled = false;
    }
  });
  $("rincian").replaceChildren(el("div", { class: "konfirmasi" },
    el("h2", { id: "rincian-judul" }, stiker ? `Hapus stiker “${x.judul}”?` : `Hapus ${x.judul}?`), dampak, galat, el("div", { class: "aksi" }, hapus, batal)));
  batal.focus();
  if (stiker) return;
  const n = (await json("/api/stiker").catch(() => [])).filter((s) => s.doksli_id === x.id).length;
  if (n) dampak.append(` ${n} stiker yang dibuat dari gambar ini ikut hilang dari koleksi.`);
}
$("rincian").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });

/* ---------- Pencarian teks ---------- */
let batalCari;
function mulaiCari() {
  batalCari?.abort();
  batalCari = new AbortController();
  return batalCari.signal;
}

function tampilkanGalat(wadah, e, ulang) {
  if (e.name === "AbortError") return;
  wadah.replaceChildren(el("div", { class: "kosong", role: "alert" }, el("h2", {}, "Belum berhasil"), el("p", {}, e.message),
    ulang && el("button", { type: "button", class: "tombol", onclick: ulang }, "Coba lagi")));
}

const koleksiKosong = () => el("div", { class: "kosong" }, el("h2", {}, "Koleksi masih kosong"),
  el("p", {}, "Tambahkan gambar meme pertama supaya bisa dicari dan dijadikan stiker."),
  el("button", { type: "button", class: "tombol", onclick: () => pergi("/tambah") }, "Tambah gambar"));

// Gambar unggulan (data/unggulan.json) tampil lebih dulu, disusul doksli lainnya.
async function susunanBeranda(signal) {
  const unggulan = await json("/api/unggulan", { signal }).catch(() => []);
  const id = new Set(unggulan.map((x) => x.id));
  return [...unggulan, ...doksli.filter((d) => !id.has(d.id)).map(kartuDoksli)];
}
const ketBeranda = (x) => x.jenis === "stiker" && `Stiker dari ${cariDoksli(x.doksli_id).nama}`;

async function tampilkanBeranda() {
  const signal = mulaiCari();
  $("hal-cari").classList.remove("ada-hasil");
  if (!doksli.length) return $("hasil").replaceChildren(koleksiKosong());
  const susunan = await susunanBeranda(signal);
  if (signal.aborted) return; // pengguna sudah mulai mencari
  $("hasil").replaceChildren(el("h2", { class: "tersembunyi" }, "Semua doksli"), kisi(susunan, ketBeranda));
}

function segmen(judul, nama, pilihan, terpilih, saatUbah) {
  return el("fieldset", { class: "segmen" }, el("legend", { class: "tersembunyi" }, judul),
    Object.entries(pilihan).map(([nilai, teks]) => el("label", {}, el("input", {
      type: "radio", name: nama, value: nilai, checked: nilai === terpilih,
      onchange: () => {
        const p = new URLSearchParams(location.search);
        p.set(nama, nilai);
        history.replaceState(null, "", `/?${p}`);
        saatUbah(nilai);
      },
    }), el("span", {}, teks))));
}

const ketDoksli = (x) => `Skor ${angka(x.skor)}${x.tambahan_stiker ? ` (teks ${angka(x.skor_teks)} + stiker ${angka(x.tambahan_stiker)})` : ""}`;
const ketStiker = (x) => `Dari ${cariDoksli(x.doksli_id).nama}, skor ${angka(x.skor)}`;

function daftarHasil(r) {
  const bagian = [["doksli", ketDoksli], ["stiker", ketStiker]].filter(([jenis]) => tipe === "semua" ? r[jenis].length : tipe === jenis);
  return bagian.map(([jenis, ket]) => el("section", { class: "hasil-jenis" },
    tipe === "semua" && el("h3", {}, NAMA_TIPE[jenis]),
    r[jenis].length < r.jumlah[jenis] && el("p", { class: "catatan teratas" }, `${r[jenis].length} teratas dari ${r.jumlah[jenis]}`),
    r[jenis].length ? kisi(r[jenis], ket) : el("p", { class: "catatan" }, `Tidak ada ${jenis} yang cocok dengan pencarian ini.`)));
}

function ubahSinonim(aktif, q) {
  sinonim = aktif;
  const p = new URLSearchParams(location.search);
  if (aktif) p.set("sinonim", "1");
  else p.delete("sinonim");
  history.replaceState(null, "", `/?${p}`);
  cariTeks(q, "#pakai-sinonim");
}

function catatanQuery(r) {
  const sinonimnya = Object.entries(r.ekspansi).map(([kata, daftar]) => `${kata} → ${daftar.join(", ")}`).join("; ");
  return [
    r.dikoreksi && el("p", { class: "catatan" }, "Dicari sebagai ", el("strong", {}, r.tokens_dipakai.join(" ")), ", kata terdekat yang ada di koleksi."),
    r.boolean && el("p", { class: "catatan" }, "Dibaca sebagai ", el("strong", {}, r.boolean)),
    r.sinonim && el("p", { class: "catatan" }, sinonimnya ? `Sinonim yang ikut dicari: ${sinonimnya}` : "Tidak ada sinonim untuk kata ini."),
  ];
}

async function cariTeks(q, fokus) {
  const signal = mulaiCari();
  const wadah = $("hasil");
  try {
    const r = await json(`/api/cari?${new URLSearchParams({ q, metode, sinonim })}`, { signal });
    $("hal-cari").classList.add("ada-hasil");
    const n = r.jumlah.doksli + r.jumlah.stiker;
    const gif = el("div");
    const daftar = el("div", {}, daftarHasil(r));
    const jumlah = { semua: n, ...r.jumlah };
    const pilihanTipe = Object.fromEntries(Object.entries(NAMA_TIPE).map(([k, nama]) => [k, `${nama} (${jumlah[k]})`]));
    wadah.replaceChildren(el("div", {},
      el("h2", { class: "judul-hasil" }, n ? `Hasil untuk “${q}”` : `Tidak ada hasil untuk “${q}”`),
      catatanQuery(r),
      n > 0 && el("div", { class: "bilah saring" },
        segmen("Tampilkan", "tipe", pilihanTipe, tipe, (nilai) => { tipe = nilai; daftar.replaceChildren(...daftarHasil(r)); }),
        el("div", { class: "saring-kanan" },
          el("label", { class: "centang" }, el("input", { type: "checkbox", id: "pakai-sinonim", checked: sinonim, onchange: (e) => ubahSinonim(e.target.checked, q) }), el("span", {}, "Sertakan sinonim")),
          segmen("Metode ranking", "metode", NAMA_METODE, metode, (nilai) => { metode = nilai; cariTeks(q, "[name=metode]:checked"); }))),
      n ? daftar
        : el("div", { class: "kosong" }, el("p", {}, "Coba satu kata yang paling diingat dari memenya, atau cari dengan gambar stikernya."),
          el("div", { class: "aksi" },
            !r.sinonim && Object.keys(r.ekspansi).length > 0 && el("button", { type: "button", class: "tombol utama", onclick: () => ubahSinonim(true, q) }, "Cari dengan sinonim"),
            el("button", { type: "button", class: "tombol", onclick: () => $("berkas").click() }, "Cari dengan gambar"))),
      gif,
      rincianQuery(r)));
    if (fokus) wadah.querySelector(fokus)?.focus();
    umumkan(n ? `${r.jumlah.doksli} doksli dan ${r.jumlah.stiker} stiker ditemukan` : "Tidak ada hasil");
    tampilkanGif(q, gif, signal);
  } catch (e) {
    $("hal-cari").classList.add("ada-hasil");
    tampilkanGalat(wadah, e, e.kode !== 422 && (() => cariTeks(q)));
  }
}

function rincianQuery(r) {
  const isi = [...r.tahapan];
  if (r.dikoreksi) isi.push(["Koreksi typo", r.tokens_dipakai]);
  if (r.boolean) isi.push(["Boolean", r.boolean], ["Cara kerjanya", "AND = irisan, OR = gabungan, NOT = selisih. Dokumen disaring dulu, lalu diurutkan dengan skor."]);
  if (r.sinonim) isi.push(["Bobot sinonim", `${angka(r.bobot_sinonim, 1)} × skor kata asli`]);
  isi.push(["Skor stiker", `skor teks stiker (${NAMA_METODE[metode]})`]);
  isi.push(["Skor doksli", `skor teks doksli + ${angka(r.bobot_stiker, 1)} × skor stiker terbaik dari doksli itu`]);
  return el("details", {}, el("summary", {}, "Cara sistem membaca pencarian ini"),
    el("dl", { class: "tahap" }, isi.flatMap(([nama, hasil]) => [el("dt", {}, nama), el("dd", {}, Array.isArray(hasil) ? hasil.join(", ") : hasil)])));
}

async function tampilkanGif(q, wadah, signal) {
  try {
    const r = await json(`/api/giphy?${new URLSearchParams({ q })}`, { signal });
    if (!r.hasil.length) return;
    wadah.replaceChildren(el("section", { class: "blok" },
      el("div", { class: "bilah" }, el("h2", {}, "GIF terkait"), el("small", { class: "catatan" }, "Powered by GIPHY")),
      el("div", { class: "gif" }, r.hasil.map((g) => el("a", { href: /^https:/.test(g.link) ? g.link : false, target: "_blank", rel: "noopener noreferrer" },
        el("img", { src: g.gif, alt: g.judul, loading: "lazy" }))))));
  } catch { /* GIF hanya pelengkap; hasil utama tetap tampil. */ }
}

/* ---------- Saran ---------- */
const q = $("q");
const saran = $("saran");
let aktif = -1;

function tutupSaran() {
  saran.hidden = true;
  aktif = -1;
  q.setAttribute("aria-expanded", "false");
  q.removeAttribute("aria-activedescendant");
}

function perbaruiSaran() {
  $("hapus-q").hidden = !q.value;
  const kata = q.value.trim().toLowerCase();
  const cocok = [];
  if (kata) {
    for (const d of doksli) {
      const kecil = d.nama.toLowerCase();
      for (const t of [d.nama, ...d.teks_meme.filter((x) => x.toLowerCase() !== kecil)]) {
        const posisi = ` ${t.toLowerCase()}`.indexOf(` ${kata}`);
        if (posisi >= 0 && t.toLowerCase() !== kata) cocok.push({ t, nama: d.nama, posisi });
      }
    }
  }
  tutupSaran();
  if (!cocok.length) return;
  cocok.sort((a, b) => a.posisi - b.posisi);
  saran.replaceChildren(...cocok.slice(0, 6).map((c, i) => el("li", {
    role: "option", id: `saran-${i}`, "aria-selected": "false", "data-teks": c.t,
    onmousedown: (e) => { e.preventDefault(); kirimCari(c.t); },
  }, el("span", {}, c.t), c.t !== c.nama && el("small", {}, c.nama))));
  saran.hidden = false;
  q.setAttribute("aria-expanded", "true");
}

function kirimCari(teks) {
  q.value = teks.trim();
  $("hapus-q").hidden = !q.value;
  tutupSaran();
  if (!q.value) return pergi("/");
  pergi(`/?${new URLSearchParams({ q: q.value, ...(metode !== "bm25" && { metode }), ...(tipe !== "semua" && { tipe }), ...(sinonim && { sinonim: 1 }) })}`, false);
}

q.addEventListener("input", perbaruiSaran);
q.addEventListener("blur", tutupSaran);
q.addEventListener("keydown", (e) => {
  if (e.isComposing) return;
  if (e.key === "Escape" && !saran.hidden) { e.preventDefault(); return tutupSaran(); }
  if (saran.hidden || !["ArrowDown", "ArrowUp"].includes(e.key)) return;
  e.preventDefault();
  const opsi = [...saran.children];
  // Posisi -1 berarti kembali ke teks yang diketik.
  aktif += e.key === "ArrowDown" ? 1 : -1;
  if (aktif >= opsi.length) aktif = -1;
  if (aktif < -1) aktif = opsi.length - 1;
  opsi.forEach((o, i) => o.setAttribute("aria-selected", i === aktif));
  if (aktif >= 0) q.setAttribute("aria-activedescendant", `saran-${aktif}`);
  else q.removeAttribute("aria-activedescendant");
});
$("form-cari").addEventListener("submit", (e) => {
  e.preventDefault();
  kirimCari(aktif >= 0 ? saran.children[aktif].dataset.teks : q.value);
});
$("contoh-boolean").addEventListener("click", (e) => kirimCari(e.target.textContent));
$("hapus-q").addEventListener("click", () => { kirimCari(""); q.focus(); });
document.addEventListener("keydown", (e) => {
  if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || $("rincian").open || $("hal-cari").hidden) return;
  if (e.target.matches("input[type=text]")) return;
  e.preventDefault();
  q.focus();
  q.select();
});

/* ---------- Pencarian gambar ---------- */
let urlUnggahan;
async function cariGambar(file) {
  if (!file) return;
  if ($("rincian").open) $("rincian").close();
  if (location.pathname !== "/" || location.search) history.pushState(null, "", "/");
  tampilkanHalaman("cari");
  q.value = "";
  $("hapus-q").hidden = true;
  const signal = mulaiCari();
  const wadah = $("hasil");
  $("hal-cari").classList.add("ada-hasil");
  if (urlUnggahan) URL.revokeObjectURL(urlUnggahan);
  urlUnggahan = URL.createObjectURL(file);
  const status = el("p", {}, "Membandingkan dengan koleksi…");
  const judul = el("h2", {}, "Mencari gambar asli");
  const asal = el("div", { class: "asal" }, el("img", { src: urlUnggahan, alt: "Gambar yang diunggah" }), el("div", {}, judul, status));
  wadah.replaceChildren(asal);
  umumkan("Mencari gambar asli");
  try {
    if (!file.type.startsWith("image/")) throw new Error("File ini bukan gambar. Coba JPG, PNG, atau WebP.");
    const isi = new FormData();
    isi.append("file", file);
    const r = await json("/api/cari-gambar", { method: "POST", body: isi, signal });
    const yakin = r.hasil.length > 0 && r.hasil[0].skor >= SKOR_YAKIN;
    judul.textContent = yakin ? `Paling mirip dengan ${r.hasil[0].judul}` : "Tidak ada yang benar-benar mirip";
    status.textContent = r.teks_ocr ? `Teks yang terbaca: ${r.teks_ocr}`
      : r.ocr === "siap" ? "Tidak ada teks yang terbaca, jadi hanya gambarnya yang dibandingkan."
        : r.ocr === "memuat" ? "Pembaca teks masih disiapkan, jadi baru gambarnya yang dibandingkan."
          : "Pembaca teks tidak aktif, jadi hanya gambarnya yang dibandingkan.";
    if (!yakin) wadah.append(el("p", { class: "pengantar" }, "Ini yang paling mendekati di koleksi:"));
    wadah.append(kisi(r.hasil, (x) => `Skor ${angka(x.skor)} (gambar ${angka(x.visual)}, teks ${angka(x.teks)})`));
    umumkan(judul.textContent);
  } catch (e) {
    tampilkanGalat(wadah, e, () => $("berkas").click());
  }
}
for (const id of ["pilih-gambar", "pilih-gambar-2"]) $(id).addEventListener("click", () => $("berkas").click());
$("berkas").addEventListener("change", (e) => { cariGambar(e.target.files[0]); e.target.value = ""; });
// Di halaman Tambah gambar, gambar yang ditempel atau dilepas mengisi formulir.
const terimaGambar = (f) => ($("hal-tambah").hidden ? cariGambar(f) : pilihBaru(f));
document.addEventListener("paste", (e) => {
  const f = [...e.clipboardData.files].find((x) => x.type.startsWith("image/"));
  if (f) { e.preventDefault(); terimaGambar(f); }
});
const membawaFile = (e) => e.dataTransfer?.types.includes("Files");
document.addEventListener("dragover", (e) => { 
  if (!membawaFile(e)) return;
  e.preventDefault();
  $("teks-lepas").textContent = $("hal-tambah").hidden ? "Lepas gambar untuk mencari aslinya" : "Lepas gambar untuk menambahkannya";
  $("lepas").hidden = false;
});
document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) $("lepas").hidden = true; });
document.addEventListener("drop", (e) => {
  if (!membawaFile(e)) return;
  e.preventDefault();
  $("lepas").hidden = true;
  terimaGambar(e.dataTransfer.files[0]);
});

/* ---------- Buat stiker ---------- */
const formStiker = $("form-stiker");
let jeda, batalPreview, urlPreview;
let idStiker = null; // null berarti membuat stiker baru

function isiStiker() {
  const f = new FormData(formStiker);
  return { doksli_id: f.get("doksli"), teks: $("teks").value, posisi: f.get("posisi"), blur: +$("blur").value, kualitas: +f.get("kualitas"), publik: $("publik").checked };
}

async function perbaruiPreview() {
  batalPreview?.abort();
  batalPreview = new AbortController();
  try {
    const r = await api("/api/preview", kirim(isiStiker(), batalPreview.signal));
    const baru = URL.createObjectURL(await r.blob());
    $("img-preview").src = baru;
    if (urlPreview) URL.revokeObjectURL(urlPreview);
    urlPreview = baru;
    $("galat-preview").textContent = "";
  } catch (e) {
    if (e.name !== "AbortError") $("galat-preview").textContent = e.message;
  }
}

function galatTeks(pesan) {
  $("galat-teks").textContent = pesan;
  $("teks").setAttribute("aria-invalid", Boolean(pesan));
}

async function bukaStudio(p) {
  const sid = p.get("stiker");
  let lama = null;
  if (sid) {
    const alamat = location.href;
    try {
      lama = await json(`/api/stiker/${encodeURIComponent(sid)}`);
    } catch {
      history.replaceState(null, "", "/koleksi");
      return rute();
    }
    if (location.href !== alamat) return; // pengguna sudah pindah halaman
  }
  // Isian stiker baru yang belum disimpan tetap ada kalau pengguna kembali.
  if (lama || idStiker) formStiker.reset();
  idStiker = lama?.id ?? null;
  if (lama) {
    $("teks").value = lama.teks;
    $("blur").value = lama.blur;
    $("publik").checked = lama.publik;
    formStiker.elements.posisi.value = lama.posisi;
    formStiker.elements.kualitas.value = lama.kualitas;
  } else if (p.has("teks")) $("teks").value = p.get("teks");
  $("format-studio").replaceChildren(pilihanFormat("stiker", "format"));
  $("nilai-blur").textContent = $("blur").value;
  $("judul-buat").textContent = lama ? "Ubah stiker" : JUDUL.buat;
  if (lama) document.title = `Ubah stiker | ${JUDUL.cari}`;
  $("simpan").textContent = lama ? "Simpan perubahan" : "Simpan dan unduh";
  const id = lama?.doksli_id ?? p.get("doksli");
  formStiker.hidden = !doksli.length;
  $("studio-kosong").replaceChildren(...(doksli.length ? [] : [koleksiKosong()]));
  if (!doksli.length) return;
  const terpilih = (cariDoksli(id) ?? cariDoksli(new FormData(formStiker).get("doksli")) ?? doksli[0]).id;
  $("pilih-doksli").replaceChildren(...doksli.map((d) => el("label", { title: d.nama },
    el("input", { type: "radio", name: "doksli", value: d.id, checked: d.id === terpilih, "aria-label": d.nama }),
    el("img", { src: urlDoksli("thumb", d.id), alt: "", width: 72, height: 72, loading: "lazy" }))));
  const strip = $("pilih-doksli");
  const pilihan = strip.querySelector(":checked")?.parentElement;
  if (pilihan) strip.scrollLeft = pilihan.offsetLeft - strip.offsetLeft - strip.clientWidth / 2 + 36;
  $("status-stiker").replaceChildren();
  galatTeks("");
  perbaruiPreview();
}

formStiker.addEventListener("input", (e) => {
  $("nilai-blur").textContent = $("blur").value;
  if (e.target.id === "publik" || e.target.name === "format") return;
  if (e.target.id === "teks") galatTeks("");
  $("status-stiker").replaceChildren();
  clearTimeout(jeda);
  jeda = setTimeout(perbaruiPreview, 120);
});

formStiker.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!$("teks").value.trim()) {
    galatTeks("Isi teks stiker dulu.");
    return $("teks").focus();
  }
  const data = isiStiker();
  $("simpan").disabled = true;
  try {
    const ubah = idStiker;
    const { id } = await json(ubah ? `/api/stiker/${ubah}` : "/api/stiker", { ...kirim(data), method: ubah ? "PUT" : "POST" });
    const tautan = tautanUnduh("stiker", id, "tautan", ubah ? "Unduh stiker" : "Unduh lagi");
    $("status-stiker").replaceChildren(
      ubah ? (data.publik ? "Perubahan tersimpan. " : "Perubahan tersimpan. Stiker ini tidak tampil di koleksi, jadi unduh filenya. ")
        : data.publik ? "Stiker tersimpan dan sudah bisa dicari. " : "Stiker dibuat dan tidak masuk koleksi, jadi simpan file unduhannya. ", tautan);
    if (!ubah) tautan.click();
  } catch (err) {
    $("status-stiker").replaceChildren(el("span", { class: "galat" }, err.message));
  } finally {
    $("simpan").disabled = false;
  }
});

/* ---------- Koleksi ---------- */
async function bukaKoleksi() {
  const wadah = $("koleksi");
  try {
    const stiker = await json("/api/stiker");
    wadah.replaceChildren(
      el("section", {}, el("div", { class: "bilah" }, el("h2", {}, `Stiker (${stiker.length})`)),
        stiker.length ? kisiBertahap(stiker, (x) => `Dari ${cariDoksli(x.doksli_id).nama}`)
          : el("div", { class: "kosong" }, el("p", {}, "Belum ada stiker. Stiker yang kamu tampilkan di koleksi akan muncul di sini."),
            el("button", { type: "button", class: "tombol", onclick: () => pergi("/buat") }, "Buat stiker"))),
      el("section", { class: "blok" }, el("div", { class: "bilah" }, el("h2", {}, `Doksli (${doksli.length})`),
        el("button", { type: "button", class: "tombol", onclick: () => pergi("/tambah") }, "Tambah gambar")), kisiBertahap(doksli.map(kartuDoksli), (x) => cariDoksli(x.id).tag)));
  } catch (e) {
    tampilkanGalat(wadah, e, bukaKoleksi);
  }
}

/* ---------- Terhapus ---------- */
const formatWaktu = new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

async function bukaTerhapus() {
  const wadah = $("terhapus");
  try {
    const daftar = await json("/api/terhapus");
    wadah.replaceChildren(daftar.length
      ? el("ul", { class: "kisi terhapus" }, daftar.map((t) => el("li", {},
        el("div", { class: "gbr" }, el("img", { src: `/terhapus/${t.id}?v=${t.dihapus}`, alt: "", loading: "lazy", width: 400, height: 400 })),
        el("strong", {}, t.judul),
        el("small", {}, t.jenis === "stiker" ? `Stiker${t.asal ? ` dari ${t.asal}` : ""}` : "Gambar asli"),
        el("small", {}, `Dihapus ${formatWaktu.format(new Date(t.dihapus))}`),
        el("button", { type: "button", class: "tombol", "aria-label": `Kembalikan ${t.judul}`, onclick: (e) => kembalikan(t, e.currentTarget) }, "Kembalikan"))))
      : el("div", { class: "kosong" }, el("p", {}, "Tidak ada yang terhapus. Gambar dan stiker yang kamu hapus akan muncul di sini.")));
  } catch (e) {
    tampilkanGalat(wadah, e, bukaTerhapus);
  }
}

async function kembalikan(t, tombol) {
  const status = $("status-terhapus");
  tombol.disabled = true;
  try {
    await api(`/api/terhapus/${t.id}/kembalikan`, { method: "POST" });
    doksli = await json("/api/doksli");
    await bukaTerhapus();
    status.replaceChildren(`${t.judul} sudah kembali ke koleksi.`);
  } catch (e) {
    status.replaceChildren(el("span", { class: "galat" }, e.message));
    tombol.disabled = false;
  }
  scrollTo(0, 0);
}

/* ---------- Tambah gambar ---------- */
const formTambah = $("form-tambah");
let berkasBaru, urlBaru;
let idUbah = null; // null berarti menambah gambar baru

function bukaFormulir(id) {
  const d = cariDoksli(id);
  // Isian yang belum disimpan di halaman Tambah tetap ada kalau pengguna kembali.
  if (d || idUbah) {
    idUbah = d?.id ?? null;
    formTambah.reset();
    pilihBaru();
  }
  if (d) {
    $("nama").value = d.nama;
    $("teks-meme").value = d.teks_meme.join("\n");
    $("tag").value = d.tag;
    $("deskripsi").value = d.deskripsi;
  }
  $("judul-tambah").textContent = d ? JUDUL.ubah : JUDUL.tambah;
  $("simpan-baru").textContent = d ? "Simpan perubahan" : "Tambahkan ke koleksi";
  $("status-tambah").replaceChildren();
  $("galat-berkas").textContent = "";
  galatNama("");
}

function pilihBaru(file) {
  if (file && !file.type.startsWith("image/")) {
    $("galat-berkas").textContent = "File ini bukan gambar. Coba JPG, PNG, atau WebP.";
    return;
  }
  berkasBaru = file;
  if (urlBaru) URL.revokeObjectURL(urlBaru);
  urlBaru = file && URL.createObjectURL(file);
  const src = urlBaru || (idUbah && urlDoksli("gambar", idUbah));
  if (src) $("img-baru").src = src;
  else $("img-baru").removeAttribute("src");
  $("img-baru").hidden = !src;
  $("ganti-baru").hidden = !src;
  $("ajakan-baru").hidden = Boolean(src);
  $("galat-berkas").textContent = "";
  $("status-tambah").replaceChildren();
}

function galatNama(pesan) {
  $("galat-nama").textContent = pesan;
  $("nama").setAttribute("aria-invalid", Boolean(pesan));
}

async function simpanBaru(tetap) {
  const status = $("status-tambah");
  galatNama($("nama").value.trim() ? "" : "Isi nama meme dulu.");
  if (!berkasBaru && !idUbah) {
    $("galat-berkas").textContent = "Pilih gambar dulu.";
    return $("pilih-baru").focus();
  }
  if (!$("nama").value.trim()) return $("nama").focus();
  const isi = new FormData(formTambah);
  if (berkasBaru) isi.append("file", berkasBaru);
  isi.append("tetap", tetap);
  status.replaceChildren();
  $("simpan-baru").disabled = true;
  try {
    const ubah = idUbah;
    const { id } = await json(ubah ? `/api/doksli/${ubah}` : "/api/doksli", { method: ubah ? "PUT" : "POST", body: isi });
    doksli = await json("/api/doksli");
    if (!ubah) formTambah.reset();
    pilihBaru();
    status.replaceChildren(el("p", {}, ubah ? "Perubahan tersimpan." : `${cariDoksli(id).nama} sudah masuk koleksi dan bisa dicari.`),
      el("div", { class: "aksi" },
        el("button", { type: "button", class: "tombol", onclick: () => pergi(`/buat?doksli=${id}`) }, "Buat stiker"),
        el("button", { type: "button", class: "tombol", onclick: () => pergi("/koleksi") }, "Lihat koleksi")));
  } catch (e) {
    status.replaceChildren(el("p", { class: "galat" }, e.message));
    if (e.kode === 409) status.append(el("button", { type: "button", class: "tombol", onclick: () => simpanBaru(true) }, idUbah ? "Tetap simpan" : "Tetap tambahkan"));
  } finally {
    $("simpan-baru").disabled = false;
  }
}

for (const id of ["pilih-baru", "ganti-baru"]) $(id).addEventListener("click", () => $("berkas-baru").click());
$("berkas-baru").addEventListener("change", (e) => { if (e.target.files[0]) pilihBaru(e.target.files[0]); e.target.value = ""; });
$("nama").addEventListener("input", () => galatNama(""));
formTambah.addEventListener("submit", (e) => { e.preventDefault(); simpanBaru(false); });

/* ---------- Evaluasi ---------- */
function tabel(kelas, judul, kepala, baris) {
  return el("div", { class: "gulir" }, el("table", { class: kelas }, el("caption", { class: "tersembunyi" }, judul),
    el("thead", {}, el("tr", {}, kepala.map(([t, c]) => el("th", { scope: "col", class: c }, t)))),
    el("tbody", {}, baris.map((b) => el("tr", {}, b.map((s, i) => (i ? el("td", { class: kepala[i][1] }, s) : el("th", { scope: "row" }, s))))))));
}

async function bukaEvaluasi() {
  const wadah = $("evaluasi");
  try {
    const r = await json("/api/evaluasi");
    const m = Object.keys(NAMA_METODE);
    const nama = (id) => cariDoksli(id)?.nama ?? id;
    const x = r.indeks;
    const bagian = [];
    if (r.jumlah_query) {
      const [a, b] = m.map((k) => r.ringkas[k].ap);
      const banding = a === b ? "BM25 dan TF-IDF sama baiknya" : `${NAMA_METODE[a > b ? "bm25" : "tfidf"]} ${Math.abs(a - b) < 0.02 ? "sedikit " : ""}lebih baik`;
      const semuaSama = new Set(Object.values(r.ringkas).map((x) => x.ap)).size === 1;
      bagian.push(
        el("section", {}, el("h2", {}, `${banding} pada ${r.jumlah_query} query uji`),
          el("p", { class: "pengantar" }, `Precision@${r.k} tertinggi yang mungkin dicapai adalah ${angka(r.p_maks)}, karena tiap query uji hanya punya sedikit doksli yang relevan.${semuaSama ? " Nilai dengan sinonim sama karena query uji ini sudah memakai kata yang ada di data." : ""}`),
          tabel("ringkas", "Ringkasan evaluasi", [["Metode"], [`Precision@${r.k}`, "angka"], [`Recall@${r.k}`, "angka"], [`F1@${r.k}`, "angka"], ["MAP", "angka"], ["MRR", "angka"]],
            Object.entries(r.ringkas).map(([k, x]) => [NAMA_METODE[k.split("+")[0]] + (k.includes("+") ? " + sinonim" : ""),
              ...["p", "r", "f1", "ap", "rr"].map((metrik) => angka(x[metrik]))]))),
        el("section", { class: "blok" }, el("h2", {}, "Per query"),
          tabel("", "Evaluasi per query", [["Query"], ["Relevan"], ["Urutan BM25"], ["Urutan TF-IDF"], ["AP BM25", "angka"], ["AP TF-IDF", "angka"]],
            r.detail.map((d) => [d.query, d.relevan.map(nama).join(", "), ...m.map((k) => d.hasil[k].top.map(nama).join(", ") || "Tidak ada"), ...m.map((k) => angka(d.hasil[k].ap))]))));
    } else {
      bagian.push(el("p", { class: "pengantar" }, "Belum ada query uji yang cocok dengan koleksi. Isi data/qrels.json dengan query dan id doksli yang relevan."));
    }
    bagian.push(el("details", {}, el("summary", {}, "Isi inverted index"),
      el("p", { class: "pengantar" }, `${x.dokumen} dokumen, ${x.term} term unik, rata-rata ${angka(x.rata_panjang, 1)} token per dokumen.${x.term > x.postings.length ? ` Di bawah ini ${x.postings.length} term yang muncul di dokumen terbanyak.` : ""}`),
      el("div", { class: "indeks", tabindex: 0, role: "region", "aria-label": "Isi inverted index" },
        tabel("", "Inverted index", [["Term"], ["df", "angka"], ["Dokumen (frekuensi)"]],
          x.postings.map((p) => [p.term, String(p.df), p.posting.map(([d, tf]) => `${d} (${tf})`).join(", ") + (p.df > p.posting.length ? `, dan ${p.df - p.posting.length} lainnya` : "")])))));
    wadah.replaceChildren(...bagian);
  } catch (e) {
    tampilkanGalat(wadah, e, bukaEvaluasi);
  }
}

/* ---------- Navigasi ---------- */
function tampilkanHalaman(nama) {
  const bagian = nama === "ubah" ? "tambah" : nama; // keduanya memakai formulir yang sama
  for (const h of document.querySelectorAll("main > section")) h.hidden = h.id !== `hal-${bagian}`;
  for (const a of document.querySelectorAll("nav a")) {
    if (a.getAttribute("href") === ({ cari: "/", tambah: "/koleksi", terhapus: "/koleksi" }[bagian] ?? `/${nama}`)) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  document.title = nama === "cari" ? JUDUL.cari : `${JUDUL[nama]} | ${JUDUL.cari}`;
}

function rute() {
  const p = new URLSearchParams(location.search);
  const nama = location.pathname.slice(1) || "cari";
  if ($("rincian").open) $("rincian").close();
  tampilkanHalaman(nama);
  if (nama === "buat") return bukaStudio(p);
  if (nama === "koleksi") return bukaKoleksi();
  if (nama === "terhapus") {
    $("status-terhapus").replaceChildren();
    return bukaTerhapus();
  }
  if (nama === "evaluasi") return bukaEvaluasi();
  if (nama === "tambah") return bukaFormulir();
  if (nama === "ubah") {
    if (cariDoksli(p.get("id"))) return bukaFormulir(p.get("id"));
    history.replaceState(null, "", "/koleksi");
    return rute();
  }
  metode = p.get("metode") === "tfidf" ? "tfidf" : "bm25";
  sinonim = p.get("sinonim") === "1";
  tipe = p.get("tipe") in NAMA_TIPE ? p.get("tipe") : "semua";
  q.value = p.get("q") ?? "";
  $("hapus-q").hidden = !q.value;
  if (!q.value.trim()) return tampilkanBeranda();
  document.title = `${q.value} | ${JUDUL.cari}`;
  return cariTeks(q.value.trim());
}

function pergi(url, pindahFokus = true) {
  if (url !== location.pathname + location.search) history.pushState(null, "", url);
  rute();
  scrollTo(0, 0);
  if (pindahFokus) $("isi").focus({ preventScroll: true });
}

document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-rute]");
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
  e.preventDefault();
  pergi(a.getAttribute("href"));
});
addEventListener("popstate", rute);

async function mulai() {
  try {
    doksli = await json("/api/doksli");
    rute();
  } catch (e) {
    tampilkanHalaman("cari");
    tampilkanGalat($("hasil"), e, mulai);
  }
}
mulai();
