"""Dataset doksli (CSV), stiker (SQLite), dan data contoh."""
import csv
import io
import json
import os
import random
import sqlite3
from contextlib import closing
from datetime import datetime

from PIL import Image, ImageDraw

from .config import CSV_PATH, DB_PATH, DOKSLI_DIR, QRELS_PATH

KOLOM = ["id", "nama", "file", "teks_meme", "tag", "deskripsi"]

DATA_CONTOH = [
    ("doksli_001", "Mas Hardin", "mas hardin; hardin kamu kenapa; mas hardin jangan pergi", "sinetron, cowok, galau", "cowok sinetron menatap kosong"),
    ("doksli_002", "Bapak-bapak ngopi", "ngopi dulu biar gak salah paham; santai dulu gak sih", "bapak, kopi, santai", "bapak-bapak duduk sambil minum kopi"),
    ("doksli_003", "Kucing bingung", "hah gimana; aku bingung; maksudnya apa", "kucing, bingung, hewan", "kucing dengan wajah bingung"),
    ("doksli_004", "Anak nangis", "aku mau pulang; capek banget hari ini", "anak, sedih, nangis", "anak kecil menangis"),
    ("doksli_005", "Orang mikir keras", "mikir dulu bos; kok bisa gitu ya", "mikir, pusing", "orang bingung sedang mikir keras"),
    ("doksli_006", "Kaget pol", "hah serius; demi apa", "kaget, shock", "orang kaget dengan mata melotot"),
    ("doksli_007", "Ketawa jahat", "rencana berhasil; mampus kau", "ketawa, jahat, licik", "orang tertawa jahat"),
    ("doksli_008", "Santuy", "santuy aja bro; slow aja", "santai, chill", "orang rebahan santai"),
]

QRELS_CONTOH = {
    "mas hardin": ["doksli_001"],
    "hardin kenapa": ["doksli_001"],
    "mas hardn": ["doksli_001"],
    "ngopi santai": ["doksli_002", "doksli_008"],
    "kucing bingung": ["doksli_003"],
    "bingung gimana": ["doksli_003", "doksli_005"],
    "capek nangis": ["doksli_004"],
    "mikir keras": ["doksli_005"],
    "kaget serius": ["doksli_006"],
    "demi apa": ["doksli_006"],
    "ketawa jahat": ["doksli_007"],
    "santai bro": ["doksli_008", "doksli_002"],
}


def buat_placeholder(path, seed):
    """Gambar placeholder sederhana (wajah + bentuk acak) tanpa teks."""
    rng = random.Random(seed)
    warna = [(181, 212, 244), (250, 199, 117), (159, 225, 203), (206, 203, 246),
             (245, 196, 179), (192, 221, 151), (244, 192, 209), (211, 209, 199)]
    img = Image.new("RGB", (600, 600), warna[seed % len(warna)])
    d = ImageDraw.Draw(img)
    for _ in range(6):
        x, y = rng.randint(0, 540), rng.randint(0, 540)
        s = rng.randint(40, 160)
        d.rectangle([x, y, x + s, y + s], fill=tuple(rng.randint(60, 230) for _ in range(3)))
    d.ellipse([170, 120, 430, 380], fill=(245, 205, 170), outline=(60, 40, 30), width=4)
    d.ellipse([230, 200, 260, 230], fill=(30, 30, 30))
    d.ellipse([340, 200, 370, 230], fill=(30, 30, 30))
    mulut = seed % 4
    if mulut == 0:
        d.arc([250, 260, 350, 340], 20, 160, fill=(90, 30, 20), width=6)
    elif mulut == 1:
        d.arc([250, 290, 350, 370], 200, 340, fill=(90, 30, 20), width=6)
    elif mulut == 2:
        d.ellipse([280, 280, 320, 340], fill=(90, 30, 20))
    else:
        d.line([260, 310, 340, 310], fill=(90, 30, 20), width=6)
    d.rectangle([200, 400, 400, 600], fill=tuple(rng.randint(40, 200) for _ in range(3)))
    img.save(path)


def siapkan_contoh():
    """Buat data contoh hanya kalau data.csv belum ada."""
    if CSV_PATH.exists():
        return
    baris = []
    for i, (did, nama, teks, tag, deskripsi) in enumerate(DATA_CONTOH):
        file = f"{did}.png"
        if not (DOKSLI_DIR / file).exists():
            buat_placeholder(DOKSLI_DIR / file, i)
        baris.append(dict(zip(KOLOM, (did, nama, file, teks, tag, deskripsi))))
    simpan_doksli(baris)
    if not QRELS_PATH.exists():
        QRELS_PATH.write_text(json.dumps(QRELS_CONTOH, indent=2), encoding="utf-8")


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
