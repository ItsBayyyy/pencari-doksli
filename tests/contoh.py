"""Delapan data contoh dari notebook, hanya untuk pengujian."""
import json
import random

from PIL import Image, ImageDraw

from doksli.config import DOKSLI_DIR, QRELS_PATH
from doksli.data import KOLOM, simpan_doksli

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


def siapkan():
    baris = []
    for i, (did, nama, teks, tag, deskripsi) in enumerate(DATA_CONTOH):
        buat_placeholder(DOKSLI_DIR / f"{did}.png", i)
        baris.append(dict(zip(KOLOM, (did, nama, f"{did}.png", teks, tag, deskripsi))))
    simpan_doksli(baris)
    QRELS_PATH.write_text(json.dumps(QRELS_CONTOH), encoding="utf-8")
