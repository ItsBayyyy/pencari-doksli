"""Dataset doksli (CSV) dan stiker (SQLite)."""
import csv
import io
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime

from .config import CSV_PATH, DB_PATH, QRELS_PATH, UNGGULAN_PATH

KOLOM = ["id", "nama", "file", "teks_meme", "tag", "deskripsi"]


def siapkan_csv():
    """Buat data.csv kosong kalau belum ada."""
    if not CSV_PATH.exists():
        simpan_doksli([])


def muat_doksli():
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        return {r["id"]: {k: (r.get(k) or "").strip() for k in KOLOM} for r in csv.DictReader(f) if r.get("id")}


def simpan_doksli(baris):
    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        penulis = csv.DictWriter(f, KOLOM)
        penulis.writeheader()
        penulis.writerows(baris)


def tambah_doksli(baris):
    """Tambahkan satu baris tanpa menulis ulang baris dan kolom lain di data.csv."""
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        isi = f.read()
    kolom = next(csv.reader(isi.splitlines()))
    with open(CSV_PATH, "a", encoding="utf-8", newline="") as f:
        if not isi.endswith("\n"):
            f.write("\r\n")
        csv.DictWriter(f, kolom, restval="", extrasaction="ignore").writerow(baris)


def ganti_doksli(did, baru):
    """Ubah satu baris data.csv, atau hapus kalau baru=None. Baris dan kolom lain tidak berubah.

    Mengembalikan isi baris sebelum diubah, termasuk kolom tambahan.
    """
    mentah = CSV_PATH.read_bytes()
    # BOM dipertahankan karena Excel memakainya untuk mengenali UTF-8.
    encoding = "utf-8-sig" if mentah.startswith(b"\xef\xbb\xbf") else "utf-8"
    kolom, *baris = csv.reader(io.StringIO(mentah.decode(encoding), newline=""))
    i_id = kolom.index("id")
    hasil, lama = [], {}
    for b in baris:
        if len(b) > i_id and b[i_id].strip() == did:
            lama = dict(zip(kolom, b))
            if baru is None:
                continue
            b += [""] * (len(kolom) - len(b))
            for nama, nilai in baru.items():
                b[kolom.index(nama)] = nilai
        hasil.append(b)
    sementara = CSV_PATH.with_suffix(".tmp")
    try:
        with open(sementara, "w", encoding=encoding, newline="") as f:
            csv.writer(f).writerows([kolom, *hasil])
        os.replace(sementara, CSV_PATH)
    finally:
        sementara.unlink(missing_ok=True)
    return lama


def muat_qrels():
    if not QRELS_PATH.exists():
        return {}
    return {q: set(ids) for q, ids in json.loads(QRELS_PATH.read_text(encoding="utf-8-sig")).items()}


def muat_unggulan():
    return json.loads(UNGGULAN_PATH.read_text(encoding="utf-8-sig")) if UNGGULAN_PATH.exists() else []


def _koneksi():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return closing(con)


def siapkan_db():
    with _koneksi() as con, con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS stiker (
                id TEXT PRIMARY KEY,
                doksli_id TEXT NOT NULL,
                teks TEXT NOT NULL,
                file TEXT NOT NULL,
                blur INTEGER,
                kualitas INTEGER,
                publik INTEGER,
                dibuat TEXT,
                posisi TEXT
            )""")
        # Database dari notebook dan versi lama belum punya kolom posisi.
        if "posisi" not in {k["name"] for k in con.execute("PRAGMA table_info(stiker)")}:
            con.execute("ALTER TABLE stiker ADD COLUMN posisi TEXT")
        con.execute("""
            CREATE TABLE IF NOT EXISTS terhapus (
                id TEXT PRIMARY KEY,
                jenis TEXT NOT NULL,
                berkas TEXT NOT NULL,
                isi TEXT NOT NULL,
                dihapus TEXT NOT NULL
            )""")


def muat_stiker_publik():
    with _koneksi() as con:
        return [dict(r) for r in con.execute("SELECT * FROM stiker WHERE publik = 1 ORDER BY dibuat DESC")]


_SQL_TAMBAH_STIKER = """
    INSERT INTO stiker (id, doksli_id, teks, file, blur, kualitas, publik, dibuat, posisi)
    VALUES (:id, :doksli_id, :teks, :file, :blur, :kualitas, :publik, :dibuat, :posisi)"""


def tambah_stiker(baris):
    with _koneksi() as con, con:
        con.execute(_SQL_TAMBAH_STIKER, baris)


def tambah_banyak_stiker(daftar):
    with _koneksi() as con, con:
        con.executemany(_SQL_TAMBAH_STIKER, daftar)


def ambil_stiker(sid):
    with _koneksi() as con:
        r = con.execute("SELECT * FROM stiker WHERE id = ?", (sid,)).fetchone()
        return dict(r) if r else None


def ubah_stiker(baris):
    with _koneksi() as con, con:
        con.execute("""
            UPDATE stiker SET doksli_id = :doksli_id, teks = :teks, blur = :blur, kualitas = :kualitas,
                              publik = :publik, posisi = :posisi
            WHERE id = :id""", baris)


# ---------- Terhapus ----------
def catat_terhapus(jenis, isi, berkas):
    """Catat yang dihapus. Untuk stiker, barisnya ikut dihapus dalam transaksi yang sama."""
    with _koneksi() as con, con:
        con.execute("INSERT OR REPLACE INTO terhapus VALUES (?, ?, ?, ?, ?)",
                    (isi["id"].strip(), jenis, berkas, json.dumps(isi), datetime.now().isoformat(timespec="seconds")))
        if jenis == "stiker":
            con.execute("DELETE FROM stiker WHERE id = ?", (isi["id"],))


def muat_terhapus():
    with _koneksi() as con:
        return [{**dict(r), "isi": json.loads(r["isi"])}
                for r in con.execute("SELECT * FROM terhapus ORDER BY dihapus DESC, rowid DESC")]


def ambil_terhapus(kunci):
    return next((t for t in muat_terhapus() if t["id"] == kunci), None)


def lepas_terhapus(kunci, stiker=None):
    """Buang catatan setelah dikembalikan. Baris stiker dipulihkan dalam transaksi yang sama."""
    with _koneksi() as con, con:
        if stiker:
            con.execute(_SQL_TAMBAH_STIKER, stiker)
        con.execute("DELETE FROM terhapus WHERE id = ?", (kunci,))
