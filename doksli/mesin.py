"""Mesin pencari: menyatukan index teks, hash gambar, dan data stiker."""
import logging
import os
import re
import shutil
import threading
import uuid
from collections import defaultdict
from datetime import datetime

from rapidfuzz import fuzz, process

from . import data, gambar
from .config import DOKSLI_DIR, STIKER_DIR, TERHAPUS_DIR
from .boolean import urai
from .indeks import InvertedIndex
from .teks import LABEL, SINONIM, preprocess, tahapan

log = logging.getLogger("uvicorn.error")

JARAK_KEMBAR = 6  # jarak pHash (dari 64 bit) yang dianggap gambar yang sama
EKSTENSI = {"JPEG": ".jpg", "WEBP": ".webp"}  # format lain disimpan sebagai PNG

PANJANG_KOREKSI = 5
BOBOT_SINONIM = 0.5  # sinonim kalah dari kata yang benar-benar diketik
BOBOT_STIKER = 0.5  # stiker buatan pengguna hanya pendukung, jadi bobotnya setengah
BOBOT_FIELD = {"nama": 3, "teks_meme": 2, "tag": 1, "deskripsi": 1}


class Mesin:
    def __init__(self):
        self._kunci = threading.RLock()
        data.siapkan_csv()
        data.siapkan_db()
        self.muat()

    def muat(self):
        with self._kunci:
            self.index, self.docs = InvertedIndex(), {}
            self.hash_doksli, self.hash_stiker = {}, {}
            self.doksli = {}
            for did, row in data.muat_doksli().items():
                if (DOKSLI_DIR / row["file"]).is_file():
                    self._daftarkan_doksli(row)
                else:
                    log.warning("Gambar %s tidak ditemukan: %s", did, row["file"])
            for s in data.muat_stiker_publik():
                self._daftarkan_stiker(s)

    def path_doksli(self, did):
        return DOKSLI_DIR / self.doksli[did]["file"]

    def _daftarkan_doksli(self, row):
        did = row["id"]
        self.hash_doksli[did] = gambar.hash_file(DOKSLI_DIR / row["file"])
        self.doksli[did] = row
        self.docs[did] = {"jenis": "doksli", "doksli_id": did, "judul": row["nama"]}
        self.index.tambah(did, [t for f, bobot in BOBOT_FIELD.items() for t in preprocess(row[f]) * bobot])

    def _daftarkan_stiker(self, s):
        did, path = s["doksli_id"], STIKER_DIR / s["file"]
        if did not in self.doksli or not path.is_file():
            return
        self.hash_stiker[s["id"]] = (did, gambar.hash_file(path))
        self.docs[s["id"]] = {"jenis": "stiker", "doksli_id": did, "judul": s["teks"],
                              "versi": str(path.stat().st_mtime_ns)}
        self._indeks_stiker(s["id"])

    def _indeks_stiker(self, sid):
        doc = self.docs[sid]
        self.index.tambah(sid, preprocess(doc["judul"]) * 2 + preprocess(self.doksli[doc["doksli_id"]]["nama"]))

    # ---------- Pencarian teks ----------
    def _koreksi(self, tokens):
        """Ganti kata yang tidak dikenal dengan kata terdekat di index (skor fuzzy >= 75).

        Kata pendek dan kata di kamus sinonim dibiarkan: mengubah satu huruf saja bisa
        mengganti maknanya, misalnya gaes menjadi apes.
        """
        vocab = list(self.index.postings)
        hasil = []
        for t in tokens:
            cocok = None
            if vocab and t not in self.index.postings and t not in SINONIM and len(t) >= PANJANG_KOREKSI:
                cocok = process.extractOne(t, vocab, scorer=fuzz.ratio, score_cutoff=75)
            hasil.append(cocok[0] if cocok else t)
        return hasil

    def _sinonim(self, term):
        return [s for s in SINONIM.get(term, []) if s in self.index.postings]

    def _skor(self, tokens, metode, sinonim=False):
        """Skor teks semua dokumen (doksli dan stiker) dengan rumus dan index yang sama."""
        tambahan = {s: BOBOT_SINONIM for t in tokens for s in (self._sinonim(t) if sinonim else []) if s not in tokens}
        rumus = self.index.skor_bm25 if metode == "bm25" else self.index.skor_tfidf
        return rumus([*tokens, *tambahan], tambahan)

    def _periksa_boolean(self, simpul, sinonim, positif, negasi=False):
        """Hitung himpunan dokumen yang memenuhi query. Mengembalikan (himpunan, bentuk teksnya).

        AND = irisan, OR = gabungan, NOT = selisih. Term yang tidak dinegasikan dikumpulkan di
        `positif` untuk menghitung skor. Sinonim menjadi OR, kecuali di dalam NOT.
        """
        jenis = simpul[0]
        if jenis == "NOT":
            himpunan, teks = self._periksa_boolean(simpul[1], sinonim, positif, not negasi)
            return self.docs.keys() - himpunan, f"NOT {teks}"
        if jenis in ("AND", "OR"):
            (a, teks_a), (b, teks_b) = (self._periksa_boolean(s, sinonim, positif, negasi) for s in simpul[1:])
            return (a & b if jenis == "AND" else a | b), f"({teks_a} {jenis} {teks_b})"
        himpunan, bagian = set(self.docs), []
        tokens = self._koreksi(preprocess(simpul[1]))
        if not tokens:
            raise ValueError("Operator AND, OR, atau NOT harus diikuti kata. Contoh: santai NOT kopi.")
        for t in tokens:
            pilihan = [t, *(self._sinonim(t) if sinonim and not negasi else [])]
            himpunan &= set().union(*(self.index.postings.get(p, {}) for p in pilihan))
            label = [LABEL.get(p, p) for p in pilihan]
            bagian.append(f"({' OR '.join(label)})" if len(label) > 1 else label[0])
        if not negasi:
            positif += tokens
        return himpunan, bagian[0] if len(bagian) == 1 else f"({' AND '.join(bagian)})"

    def cari(self, query, metode="bm25", k=10, bobot_stiker=BOBOT_STIKER, sinonim=False):
        """Pencarian hibrida, dengan Boolean dan query expansion kalau diminta.

        Skor stiker = skor teksnya.
        Skor doksli = skor teksnya + bobot_stiker x skor stiker terbaik yang dibuat dari doksli itu.
        Pada query Boolean, operator menyaring dokumen lebih dulu, lalu skor mengurutkannya.
        """
        pohon = urai(query)
        with self._kunci:
            lolos, ekspresi = None, None
            if pohon:
                dipakai = []
                lolos, ekspresi = self._periksa_boolean(pohon, sinonim, dipakai)
                ekspresi = ekspresi[1:-1] if pohon[0] in ("AND", "OR") else ekspresi
                langkah, dikoreksi = [], False
            else:
                langkah = tahapan(query)
                dipakai = self._koreksi(langkah[-1][1])
                dikoreksi = dipakai != langkah[-1][1]
            skor = self._skor(dipakai, metode, sinonim)
            if lolos is not None:
                skor = {d: skor.get(d, 0) for d in lolos}
            terbaik = defaultdict(float)
            stiker, doksli = [], []
            for d, s in skor.items():
                doc = self.docs[d]
                if doc["jenis"] == "stiker":
                    terbaik[doc["doksli_id"]] = max(terbaik[doc["doksli_id"]], s)
                    stiker.append({"id": d, **doc, "skor": round(s, 4)})
            for d in self.doksli:
                teks, tambahan = skor.get(d, 0), bobot_stiker * terbaik.get(d, 0)
                if (teks + tambahan > 0) if lolos is None else (d in lolos):
                    doksli.append({"id": d, **self.docs[d], "skor": round(teks + tambahan, 4),
                                   "skor_teks": round(teks, 4), "tambahan_stiker": round(tambahan, 4)})
            ekspansi = {LABEL.get(t, t): [LABEL[x] for x in s] for t in dict.fromkeys(dipakai) if (s := self._sinonim(t))}
        for daftar in (doksli, stiker):
            daftar.sort(key=lambda x: (-x["skor"], x["id"]))
        return {"tahapan": langkah, "tokens_dipakai": dipakai, "dikoreksi": dikoreksi, "boolean": ekspresi,
                "sinonim": sinonim, "ekspansi": ekspansi, "bobot_sinonim": BOBOT_SINONIM, "bobot_stiker": bobot_stiker,
                "jumlah": {"doksli": len(doksli), "stiker": len(stiker)}, "doksli": doksli[:k], "stiker": stiker[:k]}

    # ---------- Pencarian gambar ----------
    def cari_dari_gambar(self, img, k=5):
        """Skor = 0,6 x kemiripan visual (pHash) + 0,4 x kecocokan teks (OCR)."""
        h = gambar.hash_gambar(img)
        teks_ocr = gambar.ocr.baca(img)
        with self._kunci:
            visual = defaultdict(float)
            for did, hd in [*self.hash_doksli.items(), *self.hash_stiker.values()]:
                # Gambar acak biasanya mirip ~0,5, jadi 0,5-1 diskala ulang ke 0-1.
                visual[did] = max(visual[did], (1 - (h - hd) / 64 - 0.5) / 0.5)
            teks = defaultdict(float)
            skor = self._skor(self._koreksi(preprocess(teks_ocr)), "bm25") if teks_ocr else {}
            for d, s in skor.items():
                did = self.docs[d]["doksli_id"]
                teks[did] = max(teks[did], s / max(skor.values()))
            hasil = [
                {"id": did, "jenis": "doksli", "doksli_id": did, "judul": row["nama"],
                 "visual": round(float(visual[did]), 3), "teks": round(teks[did], 3),
                 "skor": round(float(0.6 * visual[did] + 0.4 * teks[did]), 3)}
                for did, row in self.doksli.items()
            ]
        hasil.sort(key=lambda x: -x["skor"])
        return teks_ocr, hasil[:k]

    # ---------- Doksli ----------
    def cari_kembar(self, img, kecuali=None):
        """Nama doksli yang gambarnya hampir sama, atau None."""
        h = gambar.hash_gambar(img)
        with self._kunci:
            jarak, did = min(((h - hd, d) for d, hd in self.hash_doksli.items() if d != kecuali), default=(64, None))
            return self.doksli[did]["nama"] if jarak <= JARAK_KEMBAR else None

    def _id_baru(self):
        # Berkas dan cadangan ikut dihitung: id lama tidak boleh dipakai lagi karena
        # stiker dan qrels masih bisa merujuk ke sana.
        dipakai = [*data.muat_doksli(), *(p.name for f in (DOKSLI_DIR, TERHAPUS_DIR) for p in f.iterdir())]
        nomor = [int(m[1]) for x in dipakai if (m := re.match(r"doksli_(\d+)", x))]
        return f"doksli_{max(nomor, default=0) + 1:03d}"

    def tambah_doksli(self, img, format_asal, isian):
        with self._kunci:
            did = self._id_baru()
            path = DOKSLI_DIR / (did + EKSTENSI.get(format_asal, ".png"))
            row = {"id": did, "file": path.name, **isian}
            try:
                img.save(path, quality=95)
                data.tambah_doksli(row)
            except OSError:
                path.unlink(missing_ok=True)
                raise
            self._daftarkan_doksli(row)
        return did

    def ubah_doksli(self, did, isian, img=None, format_asal=None):
        with self._kunci:
            lama = self.doksli[did]
            baru = {**lama, **isian}
            if img:
                baru["file"] = f"{did}_{uuid.uuid4().hex[:6]}{EKSTENSI.get(format_asal, '.png')}"
            try:
                if img:
                    self._cadangkan(DOKSLI_DIR / lama["file"], did)
                    img.save(DOKSLI_DIR / baru["file"], quality=95)
                data.ganti_doksli(did, baru)
            except OSError:
                if img:
                    (DOKSLI_DIR / baru["file"]).unlink(missing_ok=True)
                raise
            self._daftarkan_doksli(baru)
            if img:
                if not any(r["file"] == lama["file"] for r in self.doksli.values()):
                    self._hapus_berkas(DOKSLI_DIR / lama["file"])
            # Nama doksli ikut terindeks di setiap stikernya.
            for sid in self._stiker_dari(did):
                self._indeks_stiker(sid)

    def hapus_doksli(self, did):
        with self._kunci:
            asal = self.path_doksli(did)
            cadangan = self._cadangkan(asal, did)
            try:
                isi = data.ganti_doksli(did, None)
            except OSError:
                cadangan.unlink(missing_ok=True)
                raise
            try:
                data.catat_terhapus("doksli", isi, cadangan.name)
            except Exception:
                data.tambah_doksli(isi)  # tanpa catatan, gambar tidak akan bisa dikembalikan
                raise
            if not any(r["file"] == self.doksli[did]["file"] for d, r in self.doksli.items() if d != did):
                self._hapus_berkas(asal)
            for sid in self._stiker_dari(did):
                self._lepas_stiker(sid)
            self.index.hapus(did)
            del self.docs[did], self.hash_doksli[did], self.doksli[did]

    # ---------- Terhapus ----------
    @staticmethod
    def _cadangkan(asal, kunci):
        tujuan = TERHAPUS_DIR / f"{kunci}_{uuid.uuid4().hex[:6]}{asal.suffix}"
        shutil.copy2(asal, tujuan)
        return tujuan

    @staticmethod
    def _hapus_berkas(path):
        """Dipanggil setelah data aman; berkas sisa yang terkunci tidak menggagalkan proses."""
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.warning("Berkas sisa tidak bisa dihapus: %s", path)

    def daftar_terhapus(self):
        semua = data.muat_terhapus()
        nama = {t["id"]: t["isi"]["nama"] for t in semua if t["jenis"] == "doksli"}
        nama |= {d: r["nama"] for d, r in list(self.doksli.items())}
        return [{"id": t["id"], "jenis": t["jenis"], "dihapus": t["dihapus"],
                 "judul": t["isi"]["nama" if t["jenis"] == "doksli" else "teks"],
                 "asal": nama.get(t["isi"].get("doksli_id"))} for t in semua]

    def kembalikan(self, kunci):
        """Kembalikan gambar atau stiker. ValueError berisi alasan kalau tidak bisa."""
        with self._kunci:
            t = data.ambil_terhapus(kunci)
            isi, cadangan = t["isi"], TERHAPUS_DIR / t["berkas"]
            if not cadangan.is_file():
                raise ValueError("Berkas gambarnya sudah tidak ada di data/terhapus.")
            if t["jenis"] == "stiker":
                self._kembalikan_stiker(isi, cadangan)
            else:
                self._kembalikan_doksli(kunci, isi, cadangan)
            self._hapus_berkas(cadangan)

    def _kembalikan_doksli(self, did, isi, cadangan):
        if did in data.muat_doksli():
            raise ValueError(f"Id {did} sudah dipakai gambar lain di data.csv.")
        tujuan = DOKSLI_DIR / isi["file"].strip()
        if tujuan.exists():
            tujuan = DOKSLI_DIR / cadangan.name
        isi = {**isi, "file": tujuan.name}
        try:
            shutil.copy2(cadangan, tujuan)
            data.tambah_doksli(isi)
        except OSError:
            tujuan.unlink(missing_ok=True)
            raise
        data.lepas_terhapus(did)
        self._daftarkan_doksli({k: (isi.get(k) or "").strip() for k in data.KOLOM})
        for s in data.muat_stiker_publik():
            if s["doksli_id"] == did:
                self._daftarkan_stiker(s)

    def _kembalikan_stiker(self, isi, cadangan):
        did = isi["doksli_id"]
        if did not in self.doksli:
            asal = data.ambil_terhapus(did)
            raise ValueError(f"Stiker ini dibuat dari {asal['isi']['nama']}. Kembalikan gambar itu dulu." if asal
                             else "Gambar asal stiker ini sudah tidak ada.")
        shutil.copy2(cadangan, STIKER_DIR / isi["file"])
        data.lepas_terhapus(isi["id"], stiker=isi)
        self._daftarkan_stiker(isi)

    def _stiker_dari(self, did):
        return [sid for sid, (d, _) in self.hash_stiker.items() if d == did]

    # ---------- Stiker ----------
    def simpan_stiker(self, doksli_id, teks, posisi, blur, kualitas, publik):
        img = gambar.render_stiker(self.path_doksli(doksli_id), teks, posisi, blur, kualitas)
        sid = "stiker_" + uuid.uuid4().hex[:12]
        baris = {"id": sid, "doksli_id": doksli_id, "teks": teks, "file": f"{sid}.webp", "blur": blur,
                 "kualitas": kualitas, "publik": int(publik), "posisi": posisi, "dibuat": datetime.now().isoformat(timespec="seconds")}
        (STIKER_DIR / baris["file"]).write_bytes(gambar.ke_webp(img))
        data.tambah_stiker(baris)
        if publik:
            with self._kunci:
                self._daftarkan_stiker(baris)
        return sid

    def ubah_stiker(self, sid, doksli_id, teks, posisi, blur, kualitas, publik):
        isi = gambar.ke_webp(gambar.render_stiker(self.path_doksli(doksli_id), teks, posisi, blur, kualitas))
        with self._kunci:
            baris = {**data.ambil_stiker(sid), "doksli_id": doksli_id, "teks": teks, "posisi": posisi,
                     "blur": blur, "kualitas": kualitas, "publik": int(publik)}
            path = STIKER_DIR / baris["file"]
            if path.is_file():
                self._cadangkan(path, sid)
            sementara = path.with_suffix(".tmp")
            sementara.write_bytes(isi)
            os.replace(sementara, path)
            data.ubah_stiker(baris)
            if publik:
                self._daftarkan_stiker(baris)
            elif sid in self.hash_stiker:
                self._lepas_stiker(sid)

    def hapus_stiker(self, sid):
        with self._kunci:
            isi = data.ambil_stiker(sid)
            path = STIKER_DIR / isi["file"]
            data.catat_terhapus("stiker", isi, self._cadangkan(path, sid).name)
            self._lepas_stiker(sid)
            self._hapus_berkas(path)

    def _lepas_stiker(self, sid):
        self.index.hapus(sid)
        del self.docs[sid], self.hash_stiker[sid]

    # ---------- Statistik ----------
    def statistik(self, maks_term=100, maks_dokumen=8):
        """Ringkasan index; term yang paling banyak muncul ditampilkan lebih dulu."""
        with self._kunci:
            return {
                "dokumen": self.index.N, "term": len(self.index.postings), "rata_panjang": round(self.index.avgdl, 1),
                "postings": [
                    {"term": t, "df": len(p), "posting": sorted(p.items(), key=lambda x: (-x[1], x[0]))[:maks_dokumen]}
                    for t, p in sorted(self.index.postings.items(), key=lambda x: (-len(x[1]), x[0]))[:maks_term]
                ],
            }
