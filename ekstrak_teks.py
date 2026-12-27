"""Perkaya kolom teks_meme di data.csv dengan OCR.

Simpan meme yang ada teksnya di data/meme_bertext/ dengan nama <id_doksli>__bebas.jpg,
lalu jalankan: python ekstrak_teks.py
"""
from PIL import Image

from doksli import data
from doksli.config import MEME_DIR
from doksli.gambar import ocr


def utama():
    doksli = data.muat_doksli()
    berkas = [p for p in sorted(MEME_DIR.glob("*__*")) if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
    if not berkas:
        print("Belum ada gambar di", MEME_DIR)
        return
    ocr.muat()
    if ocr.status != "siap":
        print("EasyOCR belum terpasang. Jalankan: pip install -r requirements-ocr.txt")
        return
    for path in berkas:
        did = path.stem.split("__")[0]
        if did not in doksli:
            print("Lewati, id tidak ada di data.csv:", path.name)
            continue
        with Image.open(path) as im:
            teks = ocr.baca(im).lower().replace(";", " ")
        lama = [x.strip() for x in doksli[did]["teks_meme"].split(";") if x.strip()]
        if teks and teks not in lama:
            doksli[did]["teks_meme"] = "; ".join([*lama, teks])
            print(f"{did}: {teks}")
    data.simpan_doksli(doksli.values())
    print("data.csv diperbarui. Jalankan ulang main.py untuk memuatnya.")


if __name__ == "__main__":
    utama()
