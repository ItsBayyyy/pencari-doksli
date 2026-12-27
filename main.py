"""Pencari Doksli versi web. Jalankan: python main.py"""
import io
import os
import re
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Literal
from urllib.parse import quote

import uvicorn
from fastapi import Depends, FastAPI, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from doksli import data
from doksli.config import MAKS_TEKS, MAKS_UPLOAD, STATIC_DIR, STIKER_DIR, TERHAPUS_DIR
from doksli.evaluasi import evaluasi
from doksli.gambar import ke_webp, ocr, render_stiker
from doksli.giphy import cari_giphy
from doksli.mesin import Mesin

mesin = Mesin()


@asynccontextmanager
async def siklus(_):
    ocr.mulai()
    yield


app = FastAPI(title="Pencari Doksli", lifespan=siklus)


class Stiker(BaseModel):
    doksli_id: str
    teks: str = Field("", max_length=MAKS_TEKS)
    posisi: Literal["bawah", "atas"] = "bawah"
    blur: int = Field(0, ge=0, le=10)
    kualitas: int = Field(1, ge=1, le=4)
    publik: bool = True


def pastikan_doksli(did):
    if did not in mesin.doksli:
        raise HTTPException(404, "Doksli tidak ditemukan.")


def pastikan_stiker(sid):
    s = data.ambil_stiker(sid)
    if not s:
        raise HTTPException(404, "Stiker tidak ditemukan.")
    return s


def isian_stiker(s):
    pastikan_doksli(s.doksli_id)
    if not rapikan(s.teks):
        raise HTTPException(422, "Isi teks stiker dulu.")
    return {**s.model_dump(), "teks": rapikan(s.teks)}


def baca_unggahan(file):
    """Kembalikan (gambar RGB, format asal) atau tolak dengan pesan yang jelas."""
    isi = file.file.read(MAKS_UPLOAD + 1)
    if len(isi) > MAKS_UPLOAD:
        raise HTTPException(413, "Ukuran gambar lebih dari 10 MB. Pilih gambar yang lebih kecil.")
    try:
        img = Image.open(io.BytesIO(isi))
        if img.width * img.height > 40_000_000:
            raise HTTPException(413, "Resolusi gambar terlalu besar. Perkecil dulu gambarnya.")
        format_asal = img.format
        # Simpan ulang sebagai RGB: metadata (termasuk lokasi foto) terbuang, area transparan jadi putih.
        img = putihkan(ImageOps.exif_transpose(img))
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(400, "File ini tidak bisa dibaca sebagai gambar. Coba JPG, PNG, atau WebP.")
    return img, format_asal


def rapikan(teks):
    return " ".join(teks.split())


# ---------- API ----------
@app.get("/api/doksli")
def api_doksli():
    # "file" dipakai antarmuka sebagai penanda versi supaya gambar lama tidak diambil dari cache.
    return [{"id": d, **{k: r[k] for k in ("nama", "file", "tag", "deskripsi")},
             "teks_meme": [t.strip() for t in r["teks_meme"].split(";") if t.strip()]}
            for d, r in list(mesin.doksli.items())]


def isian_doksli(
    nama: str = Form(max_length=80),
    teks_meme: str = Form("", max_length=2000),
    tag: str = Form("", max_length=200),
    deskripsi: str = Form("", max_length=300),
):
    if not rapikan(nama):
        raise HTTPException(422, "Isi nama meme dulu.")
    teks = dict.fromkeys(t for t in map(rapikan, re.split(r"[;\n]", teks_meme)) if t)
    return {"nama": rapikan(nama), "teks_meme": "; ".join(teks), "tag": rapikan(tag), "deskripsi": rapikan(deskripsi)}


def tolak_kembar(img, kecuali=None):
    kembar = mesin.cari_kembar(img, kecuali)
    if kembar:
        raise HTTPException(409, f"Gambar ini hampir sama dengan {kembar} yang sudah ada di koleksi.")


@app.exception_handler(PermissionError)
def berkas_terkunci(*_):
    return JSONResponse({"detail": "Berkas data sedang dipakai program lain, misalnya data.csv terbuka di Excel. Tutup dulu, lalu coba lagi."}, 503)


@app.get("/api/unggulan")
def api_unggulan():
    """Doksli dan stiker yang tampil lebih dulu di beranda; yang sudah dihapus dilewati."""
    return [{"id": i, **mesin.docs[i]} for i in data.muat_unggulan() if i in mesin.docs]


@app.post("/api/doksli", status_code=201)
def api_tambah_doksli(file: UploadFile, isian: dict = Depends(isian_doksli), tetap: bool = Form(False)):
    img, format_asal = baca_unggahan(file)
    if not tetap:
        tolak_kembar(img)
    return {"id": mesin.tambah_doksli(img, format_asal, isian)}


@app.put("/api/doksli/{did}")
def api_ubah_doksli(did: str, file: UploadFile | None = None, isian: dict = Depends(isian_doksli), tetap: bool = Form(False)):
    pastikan_doksli(did)
    img, format_asal = baca_unggahan(file) if file else (None, None)
    if img and not tetap:
        tolak_kembar(img, kecuali=did)
    mesin.ubah_doksli(did, isian, img, format_asal)
    return {"id": did}


@app.delete("/api/doksli/{did}", status_code=204)
def api_hapus_doksli(did: str):
    pastikan_doksli(did)
    mesin.hapus_doksli(did)


@app.get("/api/cari")
def api_cari(q: str, metode: Literal["bm25", "tfidf"] = "bm25", sinonim: bool = False):
    try:
        return mesin.cari(q[:200], metode, k=24, sinonim=sinonim)
    except (ValueError, RecursionError) as e:
        raise HTTPException(422, str(e) if isinstance(e, ValueError) else "Query Boolean terlalu rumit.")


@app.get("/api/giphy")
def api_giphy(q: str):
    return cari_giphy(q)


@app.post("/api/cari-gambar")
def api_cari_gambar(file: UploadFile):
    img, _ = baca_unggahan(file)
    status = ocr.status
    teks, hasil = mesin.cari_dari_gambar(img)
    return {"teks_ocr": teks, "ocr": status, "hasil": hasil}


@app.post("/api/preview")
def api_preview(s: Stiker):
    pastikan_doksli(s.doksli_id)
    img = render_stiker(mesin.path_doksli(s.doksli_id), s.teks, s.posisi, s.blur, s.kualitas)
    return Response(ke_webp(img), media_type="image/webp")


@app.get("/api/stiker")
def api_stiker():
    return [{"id": s["id"], "jenis": "stiker", "judul": s["teks"], "doksli_id": s["doksli_id"],
             "versi": mesin.docs[s["id"]]["versi"]}
            for s in data.muat_stiker_publik() if s["id"] in mesin.docs]


@app.post("/api/stiker", status_code=201)
def api_simpan_stiker(s: Stiker):
    return {"id": mesin.simpan_stiker(**isian_stiker(s))}


@app.get("/api/stiker/{sid}")
def api_ambil_stiker(sid: str):
    s = pastikan_stiker(sid)
    return {**{k: s[k] for k in ("id", "doksli_id", "teks", "blur", "kualitas")},
            "posisi": s["posisi"] or "bawah", "publik": bool(s["publik"])}


@app.put("/api/stiker/{sid}")
def api_ubah_stiker(sid: str, s: Stiker):
    pastikan_stiker(sid)
    mesin.ubah_stiker(sid, **isian_stiker(s))
    return {"id": sid}


@app.delete("/api/stiker/{sid}", status_code=204)
def api_hapus_stiker(sid: str):
    if sid not in mesin.hash_stiker:
        raise HTTPException(404, "Stiker tidak ditemukan di koleksi.")
    mesin.hapus_stiker(sid)


@app.get("/api/terhapus")
def api_terhapus():
    return mesin.daftar_terhapus()


def pastikan_terhapus(kunci):
    t = data.ambil_terhapus(kunci)
    if not t:
        raise HTTPException(404, "Tidak ditemukan di daftar terhapus. Mungkin sudah dikembalikan.")
    return t


@app.post("/api/terhapus/{kunci}/kembalikan", status_code=204)
def api_kembalikan(kunci: str):
    pastikan_terhapus(kunci)
    try:
        mesin.kembalikan(kunci)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.get("/api/evaluasi")
def api_evaluasi():
    return {**evaluasi(mesin), "indeks": mesin.statistik()}


# ---------- Gambar ----------
@lru_cache(maxsize=512)
def buat_thumbnail(path, _mtime):
    with Image.open(path) as im:
        return ke_webp(ImageOps.fit(im.convert("RGB"), (400, 400)))


Format = Literal["webp", "png", "jpeg"]


def putihkan(img):
    """Ubah ke RGB dengan area transparan menjadi putih, bukan hitam."""
    img = img.convert("RGBA")
    latar = Image.new("RGBA", img.size, "white")
    latar.alpha_composite(img)
    return latar.convert("RGB")


def kirim_gambar(path, nama=None, format=None):
    """Kirim gambar; dengan nama berarti diunduh. Berkas asli dipakai kalau formatnya sudah sesuai."""
    with Image.open(path) as im:
        if format is None or im.format == format.upper():
            return FileResponse(path, media_type=Image.MIME.get(im.format),
                                filename=f"{nama}.{format}" if nama and format else f"{nama}{path.suffix}" if nama else None)
        img = ImageOps.exif_transpose(im)
        img = putihkan(img) if format == "jpeg" else img.convert("RGBA" if img.has_transparency_data else "RGB")
    buf = io.BytesIO()
    img.save(buf, format, **{"jpeg": {"quality": 95, "subsampling": 0}, "webp": {"quality": 95}}.get(format, {}))
    kepala = {"Content-Disposition": f"attachment; filename*=utf-8''{quote(f'{nama}.{format}', safe='')}"} if nama else None
    return Response(buf.getvalue(), media_type=f"image/{format}", headers=kepala)


@app.get("/gambar/{did}")
def gambar_doksli(did: str, unduh: bool = False, format: Format | None = None):
    pastikan_doksli(did)
    return kirim_gambar(mesin.path_doksli(did), mesin.doksli[did]["nama"] if unduh else None, format)


@app.get("/thumb/{did}")
def thumbnail(did: str):
    pastikan_doksli(did)
    path = mesin.path_doksli(did)
    return Response(buat_thumbnail(path, path.stat().st_mtime), media_type="image/webp")


@app.get("/stiker/{sid}")
def gambar_stiker(sid: str, unduh: bool = False, format: Format = "webp"):
    path = STIKER_DIR / f"{sid}.webp"
    if not sid.replace("_", "").isalnum() or not path.is_file():
        raise HTTPException(404, "Stiker tidak ditemukan.")
    return kirim_gambar(path, sid if unduh else None, format)


@app.get("/terhapus/{kunci}")
def gambar_terhapus(kunci: str):
    path = TERHAPUS_DIR / pastikan_terhapus(kunci)["berkas"]
    if not path.is_file():
        raise HTTPException(404, "Berkas gambarnya sudah tidak ada.")
    return Response(buat_thumbnail(path, path.stat().st_mtime), media_type="image/webp")


# ---------- Halaman ----------
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
@app.get("/buat", include_in_schema=False)
@app.get("/koleksi", include_in_schema=False)
@app.get("/terhapus", include_in_schema=False)
@app.get("/ubah", include_in_schema=False)
@app.get("/tambah", include_in_schema=False)
@app.get("/evaluasi", include_in_schema=False)
def halaman():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8000)))
