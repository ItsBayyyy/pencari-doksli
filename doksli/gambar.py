"""Pembuatan stiker, perceptual hash, dan OCR."""
import importlib.util
import io
import logging
import os
import threading

import imagehash
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .config import PAKAI_OCR, UKURAN

log = logging.getLogger("uvicorn.error")

FONT_KANDIDAT = [
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",  # Impact lebih sering salah dibaca OCR
    "/System/Library/Fonts/Supplemental/Impact.ttf",
]
FONT = next((p for p in FONT_KANDIDAT if os.path.exists(p)), None)


def ambil_font(ukuran):
    return ImageFont.truetype(FONT, ukuran) if FONT else ImageFont.load_default(size=ukuran)


# ---------- Stiker ----------
def terapkan_efek(img, blur=0, kualitas=1):
    img = img.convert("RGB")
    if kualitas > 1:
        faktor = {2: 3, 3: 6, 4: 10}[kualitas]
        w, h = img.size
        img = img.resize((max(1, w // faktor), max(1, h // faktor)), Image.BILINEAR).resize((w, h), Image.NEAREST)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=max(5, 40 - kualitas * 10))
        img = Image.open(buf).convert("RGB")
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur * 0.8))
    return img


def bungkus_teks(draw, teks, font, lebar_maks):
    baris, sekarang = [], ""
    for kata in teks.split():
        coba = f"{sekarang} {kata}".strip()
        if draw.textlength(coba, font=font) <= lebar_maks or not sekarang:
            sekarang = coba
        else:
            baris.append(sekarang)
            sekarang = kata
    if sekarang:
        baris.append(sekarang)
    return baris


def tulis_teks(img, teks, posisi="bawah"):
    # Kata yang sangat panjang dipecah supaya tidak keluar dari gambar.
    teks = " ".join(k[i:i + 30] for k in teks.upper().split() for i in range(0, len(k), 30))
    if not teks:
        return img
    draw = ImageDraw.Draw(img)
    lebar_maks = UKURAN - 40
    for ukuran in range(72, 19, -4):
        font = ambil_font(ukuran)
        baris = bungkus_teks(draw, teks, font, lebar_maks)
        if len(baris) <= 3 and all(draw.textlength(b, font=font) <= lebar_maks for b in baris):
            break
    tinggi_baris = int(ukuran * 1.15)
    y = 16 if posisi == "atas" else UKURAN - 16 - tinggi_baris * len(baris)
    for b in baris:
        x = (UKURAN - draw.textlength(b, font=font)) / 2
        draw.text((x, y), b, font=font, fill="white", stroke_width=max(2, ukuran // 12), stroke_fill="black")
        y += tinggi_baris
    return img


def render_stiker(path, teks, posisi="bawah", blur=0, kualitas=1):
    with Image.open(path) as im:
        img = ImageOps.fit(im.convert("RGB"), (UKURAN, UKURAN), Image.LANCZOS)
    return tulis_teks(terapkan_efek(img, blur, kualitas), teks, posisi)


def ke_webp(img, maks=100 * 1024):
    """Simpan sebagai WebP; kualitas diturunkan sampai muat batas stiker WhatsApp."""
    for q in (90, 80, 70, 60, 50, 40):
        buf = io.BytesIO()
        img.save(buf, "WEBP", quality=q)
        if buf.tell() <= maks:
            break
    return buf.getvalue()


# ---------- Perceptual hash ----------
def hash_gambar(img):
    return imagehash.phash(ImageOps.fit(img.convert("RGB"), (UKURAN, UKURAN)))


def hash_file(path):
    with Image.open(path) as im:
        return hash_gambar(im)


# ---------- OCR ----------
class PembacaTeks:
    """EasyOCR opsional. Model dimuat di latar belakang supaya server langsung bisa dipakai."""

    def __init__(self):
        self._reader = None
        self._kunci = threading.Lock()
        self.status = "nonaktif"  # nonaktif | memuat | siap

    def mulai(self):
        if PAKAI_OCR and importlib.util.find_spec("easyocr"):
            self.status = "memuat"
            threading.Thread(target=self.muat, daemon=True).start()

    def muat(self):
        try:
            import certifi
            import easyocr
            # Unduhan model memakai urllib, yang di sebagian Windows tidak punya sertifikat lengkap.
            os.environ.setdefault("SSL_CERT_FILE", certifi.where())
            self._reader = easyocr.Reader(["id", "en"], gpu=False, verbose=False)
            self.status = "siap"
        except Exception:
            log.exception("OCR gagal dimuat")
            self.status = "nonaktif"

    def baca(self, img):
        if self._reader is None:
            return ""
        img = img.convert("RGB")
        img.thumbnail((1280, 1280))
        try:
            with self._kunci:
                return " ".join(self._reader.readtext(np.array(img), detail=0)).strip()
        except Exception:
            log.exception("OCR gagal membaca gambar")
            return ""


ocr = PembacaTeks()
