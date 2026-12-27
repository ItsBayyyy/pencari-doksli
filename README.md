# Pencari Doksli

Search engine template meme: ketik teks yang ada di meme, dapatkan gambar aslinya tanpa teks. Versi web dari notebook `Pencari_Doksli.ipynb` (tugas Information Retrieval).

## Menjalankan

```powershell
.venv\Scripts\python main.py
```

Buka <http://localhost:8000>. Di komputer lain, pasang dulu dependensinya:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pip install -r requirements-ocr.txt
.venv\Scripts\python isi_imgflip.py
```

Baris `requirements-ocr.txt` opsional. Tanpa OCR, pencarian dari gambar tetap jalan dengan perceptual hash saja.

## Pencarian hibrida

Doksli dan stiker dicari sekaligus, dengan BM25 atau TF-IDF pada satu inverted index.

- Skor stiker = skor teks stiker.
- Skor doksli = skor teks doksli + 0,5 × skor stiker terbaik yang dibuat dari doksli itu.

Jadi teks yang hanya ada di stiker tetap bisa menemukan gambar aslinya. Bobot 0,5 (`BOBOT_STIKER` di `doksli/mesin.py`) membuat stiker hanya menjadi pendukung. Halaman Evaluasi menilai skor teks doksli saja, tanpa tambahan stiker.

## Boolean dan query expansion

- **Boolean:** `AND`, `OR`, `NOT` ditulis dengan huruf kapital, boleh memakai kurung, misalnya `spongebob NOT pelangi`. AND adalah irisan, OR gabungan, dan NOT selisih himpunan dokumen. Dokumen disaring dulu, lalu diurutkan dengan BM25 atau TF-IDF.
- **Query expansion:** centang "Sertakan sinonim" untuk ikut mencari kata bermakna mirip dari `KELOMPOK_SINONIM` di `doksli/teks.py`. Bobotnya 0,5 supaya kata yang diketik tetap diutamakan.

## Memakai data sendiri

Cara termudah: buka Koleksi, lalu pilih **Tambah gambar**. Untuk mengubah atau menghapus, klik gambarnya, lalu pilih **Ubah** atau **Hapus**. Semua langsung berlaku tanpa menjalankan ulang server.

Folder `data/` tidak ikut di repo karena berisi foto dan stiker pengguna.

Stiker di koleksi juga bisa diubah dan dihapus dengan cara yang sama. Yang terhapus bisa dikembalikan dari **Koleksi > Terhapus**.

Berkas yang dihapus dan versi lama dari yang diubah disimpan di `data/terhapus/`. Catatan untuk mengembalikannya ada di `data/stiker.db`, jadi jangan hapus salah satunya kalau masih ingin memulihkan.

Untuk menambah banyak sekaligus:

1. Simpan gambar ke `data/doksli/`.
2. Isi `data/data.csv`. Kolomnya sama dengan notebook: `id`, `nama`, `file`, `teks_meme` (dipisah `;`), `tag`, `deskripsi`.
3. Sesuaikan `data/qrels.json` (query uji dan id doksli yang relevan) untuk halaman Evaluasi.
4. Jalankan ulang `main.py`.

Punya meme yang ada teksnya? Simpan di `data/meme_bertext/` dengan nama `<id_doksli>__bebas.jpg`, lalu jalankan `python ekstrak_teks.py`.

Gambar yang tampil paling atas di beranda diatur di `data/unggulan.json`, berisi daftar id doksli atau stiker.

## Mengisi 1.000+ data

```powershell
.venv\Scripts\python isi_imgflip.py
```

Skrip ini menambah 83 template meme dan lebih dari 1.000 stiker. Gambarnya diunduh dari [API Imgflip](https://imgflip.com/api) dan hak ciptanya milik pemilik masing-masing, jadi tidak disertakan di repo. Nama, tag, dan teks stikernya di `data_imgflip.txt` adalah **data sintetis berbahasa Indonesia yang dibuat dengan bantuan AI**. Matikan server sebelum menjalankannya.

## GIPHY

Salin `.env.example` menjadi `.env`, lalu isi `GIPHY_API_KEY`. Tanpa key, bagian GIF tidak ditampilkan.

## Susunan kode

| Berkas | Isi |
|---|---|
| `main.py` | Server FastAPI dan API |
| `doksli/teks.py` | Preprocessing: slang, stopword, stemming Sastrawi |
| `doksli/indeks.py` | Inverted index, TF-IDF, BM25 |
| `doksli/boolean.py` | Membaca query AND, OR, NOT |
| `doksli/mesin.py` | Pencarian teks dan gambar, koreksi typo |
| `doksli/gambar.py` | Stiker, perceptual hash, OCR |
| `doksli/evaluasi.py` | Precision@k, Recall@k, F1@k, MAP, MRR |
| `doksli/data.py` | CSV dan SQLite |
| `static/` | Antarmuka |
| `tests/test_app.py` | Uji kesamaan hasil dengan notebook |
