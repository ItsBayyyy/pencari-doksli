"""Isi koleksi dengan template Imgflip dan stiker sintetis berbahasa Indonesia.

Gambar diunduh dari API resmi Imgflip (https://imgflip.com/api). Teksnya dari data_imgflip.txt,
yaitu data sintetis yang dibuat dengan bantuan AI. Matikan main.py dulu, lalu jalankan:
python isi_imgflip.py. Aman dijalankan ulang: yang sudah ada atau pernah dihapus dilewati.
"""
import io
import json
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import requests
from PIL import Image

from doksli import data
from doksli.config import DOKSLI_DIR, QRELS_PATH, ROOT, STIKER_DIR
from doksli.gambar import ke_webp, render_stiker

# Penilaian relevansi dibuat dari isi gambarnya, sebelum melihat hasil pencarian.
QRELS = {
    "ngopi santai": ["55311130"],
    "bingung gimana": ["87743020"],
    "kaget serius": ["155067746"],
    "ketawa jahat": ["97984"],
    "astronot luar angkasa": ["252600902"],
    "kucing marah": ["188390779"],
    "cowok selingkuh": ["112126428"],
    "pilih dua tombol": ["87743020"],
    "badut": ["195515965"],
    "saling tunjuk": ["206151308", "110133729"],
    "spongebob": ["102156234", "163573"],
    "nunggu lama": ["4087833"],
    "rapat kantor": ["1035805", "316466202"],
    "minum teh": ["16464531"],
    "kartu uno": ["217743513"],
    "jatuh sepeda": ["79132341"],
    # Kata di bawah ini sengaja berbeda dari kata di data, untuk menguji query expansion.
    "lelaki sedih sendirian": ["80707627"],
    "tertawa sambil minum": ["259237855"],
    "nenek terkejut": ["61556"],
    "emosi": ["188390779", "3218037"],
}


def baca_data():
    hasil, blok = [], None
    for baris in (ROOT / "data_imgflip.txt").read_text(encoding="utf-8").splitlines():
        tanda, isi = baris[:1], baris[2:].strip()
        if tanda == "@":
            tid, nama, tag, deskripsi = isi.split(" | ")
            blok = {"tid": tid, "id": f"imgflip_{tid}", "nama": nama, "tag": tag, "deskripsi": deskripsi, "stiker": []}
            hasil.append(blok)
        elif tanda == "=":
            blok["teks_meme"] = isi
        elif tanda == "-":
            blok["stiker"] += [t.strip() for t in isi.split(";")]
    return hasil


def unduh(url, tujuan):
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    Image.open(io.BytesIO(r.content)).verify()
    tujuan.write_bytes(r.content)


def isi_doksli(blok, pernah_dihapus):
    ada = data.muat_doksli()
    baru = [b for b in blok if b["id"] not in ada and b["id"] not in pernah_dihapus]
    perlu = [b for b in blok if b["id"] not in pernah_dihapus and not (DOKSLI_DIR / f"{b['id']}.jpg").exists()]
    if perlu:
        r = requests.get("https://api.imgflip.com/get_memes", timeout=30)
        r.raise_for_status()
        url = {m["id"]: m["url"] for m in r.json()["data"]["memes"]}
        tersedia = [b for b in perlu if b["tid"] in url]
        with ThreadPoolExecutor(4) as p:
            list(p.map(lambda b: unduh(url[b["tid"]], DOKSLI_DIR / f"{b['id']}.jpg"), tersedia))
        for b in perlu:
            if b["tid"] not in url:
                print("Tidak ada lagi di API Imgflip, dilewati:", b["nama"])
    for b in baru:
        file = f"{b['id']}.jpg"
        if (DOKSLI_DIR / file).exists():
            data.tambah_doksli({**b, "file": file})
    print("Doksli baru:", len(baru))


def isi_stiker(blok, pernah_dihapus):
    doksli = data.muat_doksli()
    baru = []
    for b in blok:
        for i, teks in enumerate(b["stiker"], start=1):
            sid = f"stiker_{b['tid']}_{i:02d}"
            if b["id"] in doksli and sid not in pernah_dihapus and not data.ambil_stiker(sid):
                acak = random.Random(sid)
                baru.append({"id": sid, "doksli_id": b["id"], "teks": teks, "file": f"{sid}.webp",
                             "blur": acak.choice([0, 0, 0, 1]), "kualitas": acak.choice([1, 1, 1, 2, 3]), "publik": 1,
                             "posisi": acak.choice(["bawah", "bawah", "bawah", "atas"]),
                             "dibuat": datetime.now().isoformat(timespec="seconds")})

    def buat(s):
        path = DOKSLI_DIR / doksli[s["doksli_id"]]["file"]
        img = render_stiker(path, s["teks"], s["posisi"], s["blur"], s["kualitas"])
        (STIKER_DIR / s["file"]).write_bytes(ke_webp(img))

    with ThreadPoolExecutor(4) as p:
        list(p.map(buat, baru))
    data.tambah_banyak_stiker(baru)
    print("Stiker baru:", len(baru))


def isi_qrels():
    qrels = json.loads(QRELS_PATH.read_text(encoding="utf-8-sig")) if QRELS_PATH.exists() else {}
    for q, ids in QRELS.items():
        qrels[q] = list(dict.fromkeys([*qrels.get(q, []), *(f"imgflip_{i}" for i in ids)]))
    QRELS_PATH.write_text(json.dumps(qrels, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Query uji:", len(qrels))


if __name__ == "__main__":
    data.siapkan_csv()
    data.siapkan_db()
    semua = baca_data()
    dihapus = {t["id"] for t in data.muat_terhapus()}
    isi_doksli(semua, dihapus)
    isi_stiker(semua, dihapus)
    isi_qrels()
