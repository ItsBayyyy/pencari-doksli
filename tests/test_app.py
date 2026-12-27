"""Memastikan versi web memberi hasil yang sama dengan notebook. Jalankan: python tests/test_app.py"""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
_tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(DOKSLI_DATA=_tmp.name, PAKAI_OCR="0", GIPHY_API_KEY="")

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

import contoh  # noqa: E402

contoh.siapkan()  # sebelum main diimpor, karena mesin langsung memuat data

from doksli.gambar import render_stiker  # noqa: E402
from main import app, mesin  # noqa: E402

c = TestClient(app)


def cari(q, metode="bm25"):
    r = c.get("/api/cari", params={"q": q, "metode": metode}).json()
    return {**r, "hasil": r["doksli"] + r["stiker"]}


class TestNotebook(unittest.TestCase):
    def test_0_sama_dengan_notebook(self):
        from unittest import mock

        from doksli import teks
        # Versi web tidak membuang beberapa kata inti; di sini dibuang lagi supaya setara notebook.
        with mock.patch.object(teks, "STOPWORDS", teks.STOPWORDS | teks.KATA_INTI):
            mesin.muat()
            self._sama_dengan_notebook()
        mesin.muat()

    def _sama_dengan_notebook(self):
        s = mesin.statistik()
        self.assertEqual((s["dokumen"], s["term"], s["rata_panjang"]), (8, 62, 20.9))
        self.assertEqual([(x["judul"], x["skor"]) for x in cari("mas hardin")["hasil"]], [("Mas Hardin", 7.1162)])
        self.assertEqual([(x["judul"], x["skor"]) for x in cari("santai dulu")["hasil"]],
                         [("Santuy", 2.0824), ("Bapak-bapak ngopi", 2.0579)])

    def test_1_kata_inti(self):
        self.assertEqual(cari("bapak")["hasil"][0]["id"], "doksli_002")

    def test_1_typo(self):
        for q in ("gaes", "terkejut"):
            self.assertFalse(cari(q)["dikoreksi"], q)
        r = cari("mas hardn")
        self.assertTrue(r["dikoreksi"])
        self.assertEqual(r["tokens_dipakai"], ["mas", "hardin"])

    def test_1_evaluasi_sama(self):
        r = c.get("/api/evaluasi").json()
        for m in ("bm25", "tfidf"):
            self.assertEqual({x: r["ringkas"][m][x] for x in ("p", "r", "ap")}, {"p": 0.25, "r": 1.0, "ap": 1.0})

    def test_query_kosong(self):
        for q in ("", "!!!", "zzzzqqq"):
            self.assertEqual(cari(q)["hasil"], [])

    def test_gambar_burik_dikenali(self):
        for did in mesin.doksli:
            buf = io.BytesIO()
            render_stiker(mesin.path_doksli(did), "otw gaes", blur=3, kualitas=3).save(buf, "PNG")
            r = c.post("/api/cari-gambar", files={"file": ("a.png", buf.getvalue())}).json()
            self.assertEqual(r["hasil"][0]["id"], did)

    def test_upload_rusak(self):
        self.assertEqual(c.post("/api/cari-gambar", files={"file": ("a.png", b"bukan gambar")}).status_code, 400)

    def test_stiker(self):
        dasar = {"doksli_id": "doksli_003", "blur": 2, "kualitas": 2}
        publik = c.post("/api/stiker", json={**dasar, "teks": "zebra terbang"}).json()["id"]
        privat = c.post("/api/stiker", json={**dasar, "teks": "rahasia negara", "publik": False}).json()["id"]
        self.assertEqual(cari("zebra terbang", "tfidf")["stiker"][0]["id"], publik)
        self.assertNotIn(privat, [x["id"] for x in cari("rahasia negara")["hasil"]])
        self.assertEqual([x["id"] for x in c.get("/api/stiker").json()], [publik])
        isi = c.get(f"/stiker/{privat}?unduh=1").content
        self.assertLessEqual(len(isi), 100 * 1024)
        self.assertEqual(Image.open(io.BytesIO(isi)).size, (512, 512))

    def test_stiker_diubah(self):
        dasar = {"doksli_id": "doksli_004", "teks": "tapir", "posisi": "atas", "blur": 3, "kualitas": 2}
        sid = c.post("/api/stiker", json=dasar).json()["id"]
        url = f"/api/stiker/{sid}"
        self.assertEqual(c.get(url).json(), {"id": sid, **dasar, "publik": True})
        lama, versi = c.get(f"/stiker/{sid}").content, cari("tapir")["stiker"][0]["versi"]

        baru = {**dasar, "teks": "okapi  lari", "doksli_id": "doksli_006"}
        self.assertEqual(c.put(url, json=baru).status_code, 200)
        self.assertNotEqual(c.get(f"/stiker/{sid}").content, lama)
        self.assertNotIn(sid, [x["id"] for x in cari("tapir")["hasil"]])
        x = cari("okapi")["stiker"][0]
        self.assertEqual((x["id"], x["judul"], x["doksli_id"]), (sid, "okapi lari", "doksli_006"))
        self.assertNotEqual(x["versi"], versi)

        for publik, jumlah in ((False, 0), (True, 1)):
            c.put(url, json={**baru, "publik": publik})
            self.assertEqual(len(cari("okapi")["stiker"]), jumlah)
        self.assertEqual(c.put(url, json={**baru, "teks": " "}).status_code, 422)
        self.assertEqual(c.put("/api/stiker/x", json=baru).status_code, 404)
        c.delete(url)
        self.assertEqual(c.get(url).status_code, 404)

    def test_database_notebook(self):
        import sqlite3
        from unittest import mock

        from doksli import data
        path = Path(_tmp.name) / "lama.db"
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE stiker (id TEXT PRIMARY KEY, doksli_id TEXT, teks TEXT, file TEXT, blur INTEGER, "
                    "kualitas INTEGER, publik INTEGER, dibuat TEXT)")
        con.execute("INSERT INTO stiker VALUES ('s1', 'doksli_001', 'halo', 's1.webp', 0, 1, 1, '')")
        con.commit()
        con.close()
        with mock.patch.object(data, "DB_PATH", path):
            data.siapkan_db()
            data.siapkan_db()
            self.assertEqual((data.ambil_stiker("s1")["teks"], data.ambil_stiker("s1")["posisi"]), ("halo", None))

    def test_stiker_dihapus(self):
        from doksli.config import TERHAPUS_DIR
        dasar = {"doksli_id": "doksli_004", "teks": "walrus"}
        a, b = (c.post("/api/stiker", json=dasar).json()["id"] for _ in range(2))
        privat = c.post("/api/stiker", json={**dasar, "publik": False}).json()["id"]
        self.assertEqual(c.delete(f"/api/stiker/{a}").status_code, 204)
        for sid in (a, privat, "doksli_004"):
            self.assertEqual(c.delete(f"/api/stiker/{sid}").status_code, 404)
        self.assertEqual(c.get(f"/stiker/{a}").status_code, 404)
        self.assertEqual(len(list(TERHAPUS_DIR.glob(f"{a}*"))), 1)
        mesin.muat()
        self.assertEqual([x["id"] for x in cari("walrus")["stiker"]], [b])
        c.delete(f"/api/stiker/{b}")

    def test_metrik(self):
        from doksli.evaluasi import nilai
        # Contoh dari worksheet pertemuan 5: P@5 = 0,60, R@5 = 0,75, F1 = 0,67.
        x = nilai(["D1", "D2", "D3", "D5", "D4", "D8", "D7", "D6"], {"D1", "D3", "D4", "D7"}, 5)
        self.assertEqual([round(x[m], 2) for m in ("p", "r", "f1", "ap", "rr")], [0.6, 0.75, 0.67, 0.71, 1.0])
        self.assertEqual(nilai(["D2", "D3", "D1"], {"D1"}, 5)["rr"], 1 / 3)
        self.assertEqual(nilai([], {"D1"}, 5)["f1"], 0)

    def test_1_boolean(self):
        def ids(q, **p):
            r = c.get("/api/cari", params={"q": q, **p})
            self.assertEqual(r.status_code, 200, q)
            return {x["id"][-1] for x in r.json()["doksli"]}
        self.assertEqual(ids("santai"), {"2", "8"})
        self.assertEqual(ids("santai AND kopi"), {"2"})
        self.assertEqual(ids("santai NOT kopi"), {"8"})
        self.assertEqual(ids("santai AND NOT kopi"), {"8"})
        self.assertEqual(ids("kucing OR nangis"), {"3", "4"})
        self.assertEqual(ids("kucing OR santai AND kopi"), {"3", "2"})
        self.assertEqual(ids("(kucing OR santai) AND kopi"), {"2"})
        self.assertEqual(ids("mas hardn AND kenapa"), {"1"})
        self.assertEqual(ids("NOT santai"), {"1", "3", "4", "5", "6", "7"})
        self.assertEqual(ids("kucing AND kopi"), set())
        self.assertEqual(ids("kucing and kopi"), {"3", "2"})  # huruf kecil bukan operator
        for q in ("santai AND", "OR kopi", "(santai OR kopi", "santai NOT kopi)", "santai AND !!!", "NOT", "(" * 190 + "a AND b"):
            r = c.get("/api/cari", params={"q": q})
            self.assertEqual(r.status_code, 422, q)
        # Doksli yang tidak lolos Boolean tidak boleh masuk lagi lewat stikernya.
        sid = c.post("/api/stiker", json={"doksli_id": "doksli_002", "teks": "santai dulu"}).json()["id"]
        self.assertEqual(ids("santai NOT kopi"), {"8"})
        c.delete(f"/api/stiker/{sid}")

    def test_1_sinonim(self):
        for metode in ("bm25", "tfidf"):
            self.assertEqual(cari("terkejut", metode)["hasil"], [])
            r = c.get("/api/cari", params={"q": "terkejut", "metode": metode, "sinonim": True}).json()
            self.assertEqual([x["id"] for x in r["doksli"]], ["doksli_006"])
            asli = {x["id"]: x["skor"] for x in cari("sedih", metode)["doksli"]}
            luas = c.get("/api/cari", params={"q": "sedih", "metode": metode, "sinonim": True}).json()["doksli"]
            self.assertEqual([x["id"] for x in luas], ["doksli_004", "doksli_001"])
            self.assertEqual(set(asli), {"doksli_004"})
        r = c.get("/api/cari", params={"q": "sedih NOT nangis", "sinonim": True}).json()
        self.assertEqual([x["id"] for x in r["doksli"]], ["doksli_001"])
        self.assertEqual(r["boolean"], "(sedih OR nangis OR galau) AND NOT nangis")
        self.assertEqual(r["ekspansi"], {"sedih": ["nangis", "galau"]})

    def test_hibrida(self):
        def buat(did, teks):
            return c.post("/api/stiker", json={"doksli_id": did, "teks": teks}).json()["id"]
        for metode in ("bm25", "tfidf"):
            self.assertEqual(cari("trenggiling", metode)["hasil"], [])
        a, b, lain = buat("doksli_005", "trenggiling"), buat("doksli_005", "trenggiling jalan jauh sekali"), buat("doksli_006", "badak")
        for metode in ("bm25", "tfidf"):
            r = cari("trenggiling", metode)
            skor = {x["id"]: x["skor"] for x in r["stiker"]}
            self.assertEqual(set(skor), {a, b})
            # Kata ini hanya ada di stiker, tetapi doksli asalnya ikut ditemukan lewat stiker terbaik.
            self.assertEqual([x["id"] for x in r["doksli"]], ["doksli_005"])
            self.assertAlmostEqual(r["doksli"][0]["skor"], 0.5 * max(skor.values()), places=3)
            x = next(x for x in cari("mikir trenggiling", metode)["doksli"] if x["id"] == "doksli_005")
            self.assertGreater(x["skor_teks"], 0)
            self.assertAlmostEqual(x["skor"], x["skor_teks"] + x["tambahan_stiker"], places=3)
            self.assertEqual(mesin.cari("trenggiling", metode, bobot_stiker=0)["doksli"], [])
        for sid in (a, b, lain):
            c.delete(f"/api/stiker/{sid}")

    def test_unggulan(self):
        from doksli.config import UNGGULAN_PATH
        self.assertEqual(c.get("/api/unggulan").json(), [])
        sid = c.post("/api/stiker", json={"doksli_id": "doksli_002", "teks": "unggul"}).json()["id"]
        UNGGULAN_PATH.write_text(f'["{sid}", "doksli_002", "sudah_tidak_ada"]', encoding="utf-8")
        self.assertEqual([(x["id"], x["jenis"]) for x in c.get("/api/unggulan").json()], [(sid, "stiker"), ("doksli_002", "doksli")])
        c.delete(f"/api/stiker/{sid}")
        self.assertEqual([x["id"] for x in c.get("/api/unggulan").json()], ["doksli_002"])
        UNGGULAN_PATH.unlink()

    def test_format_unduhan(self):
        sid = c.post("/api/stiker", json={"doksli_id": "doksli_001", "teks": "x", "publik": False}).json()["id"]
        for f in ("webp", "png", "jpeg"):
            r = c.get(f"/stiker/{sid}?unduh=1&format={f}")
            self.assertEqual(r.headers["content-type"], f"image/{f}")
            self.assertIn(f"{sid}.{f}", r.headers["content-disposition"])
            with Image.open(io.BytesIO(r.content)) as im:
                self.assertEqual((im.format, im.size), (f.upper(), (512, 512)))
        self.assertEqual(c.get(f"/stiker/{sid}?format=exe").status_code, 422)

    def test_format_unduhan_gambar_asli(self):
        asli = mesin.path_doksli("doksli_002").read_bytes()
        for f in ("", "&format=png"):  # berkasnya sudah PNG, jadi dikirim tanpa diubah
            r = c.get(f"/gambar/doksli_002?unduh=1{f}")
            self.assertEqual((r.content, r.headers["content-type"]), (asli, "image/png"))
            self.assertIn("Bapak-bapak%20ngopi.png", r.headers["content-disposition"])
        for f in ("webp", "jpeg"):
            r = c.get(f"/gambar/doksli_002?unduh=1&format={f}")
            self.assertIn(f"Bapak-bapak%20ngopi.{f}", r.headers["content-disposition"])
            with Image.open(io.BytesIO(r.content)) as im:
                self.assertEqual((im.format, im.size), (f.upper(), (600, 600)))
        self.assertNotIn("content-disposition", c.get("/gambar/doksli_002").headers)

    def test_transparan(self):
        from main import kirim_gambar
        path = Path(_tmp.name) / "bening.png"
        Image.new("RGBA", (20, 20), (255, 0, 0, 0)).save(path)
        for f, harapan in (("jpeg", (255, 255, 255)), ("webp", 0)):
            with Image.open(io.BytesIO(kirim_gambar(path, "é/a", f).body)) as im:
                piksel = im.getpixel((5, 5))
                self.assertEqual(piksel if f == "jpeg" else piksel[3], harapan)

    def test_stiker_ditolak(self):
        for ubah, kode in (({"teks": "  "}, 422), ({"teks": "a" * 121}, 422), ({"teks": "a", "kualitas": 9}, 422),
                           ({"teks": "a", "doksli_id": "x"}, 404)):
            self.assertEqual(c.post("/api/stiker", json={"doksli_id": "doksli_001", **ubah}).status_code, kode)

    def test_z_tambah_doksli(self):
        def kirim(warna, fmt="PNG", **isi):
            img = Image.effect_noise((300, 200), 90).convert("RGB") if warna is None else Image.new("RGBA", (300, 200), warna)
            buf = io.BytesIO()
            img.save(buf, fmt)
            gbr = buf.getvalue()
            return gbr, c.post("/api/doksli", files={"file": ("../../x.png", gbr)}, data=isi)

        # Kolom tambahan dan akhir berkas tanpa baris baru harus tetap utuh.
        from doksli.config import CSV_PATH
        asli = CSV_PATH.read_text(encoding="utf-8")
        baris = asli.splitlines()
        CSV_PATH.write_text("\n".join([baris[0] + ",catatan"] + [b + ",x" for b in baris[1:]]), encoding="utf-8")

        gbr, r = kirim(None, nama="  Jerapah  kaget ", teks_meme="jerapah woi\njerapah woi; loh, kok", tag="jerapah")
        self.assertEqual((r.status_code, r.json()), (201, {"id": "doksli_009"}))
        self.assertEqual(cari("jerapah")["hasil"][0]["judul"], "Jerapah kaget")
        self.assertEqual(c.get("/thumb/doksli_009").status_code, 200)
        isi = CSV_PATH.read_text(encoding="utf-8").splitlines()
        self.assertEqual(isi[1], baris[1] + ",x")
        self.assertEqual(isi[-1], 'doksli_009,Jerapah kaget,doksli_009.png,"jerapah woi; loh, kok",jerapah,,')
        mesin.muat()
        self.assertEqual(mesin.doksli["doksli_009"]["teks_meme"], "jerapah woi; loh, kok")

        kembar = {"files": {"file": ("a.png", gbr)}}
        self.assertEqual(c.post("/api/doksli", **kembar, data={"nama": "Lain"}).status_code, 409)
        self.assertEqual(c.post("/api/doksli", **kembar, data={"nama": "Lain", "tetap": "true"}).json()["id"], "doksli_010")
        self.assertEqual(c.post("/api/doksli", **kembar, data={"nama": "  "}).status_code, 422)
        rusak = c.post("/api/doksli", files={"file": ("a.png", b"x")}, data={"nama": "Rusak"})
        self.assertEqual(rusak.status_code, 400)
        self.assertEqual(len(mesin.doksli), 10)

    def test_z_ubah_dan_hapus(self):
        from doksli.config import CSV_PATH, DOKSLI_DIR, TERHAPUS_DIR
        did = "doksli_007"
        lain = [b for b in CSV_PATH.read_bytes().splitlines() if not b.startswith(did.encode())]
        sid = c.post("/api/stiker", json={"doksli_id": did, "teks": "kelelawar"}).json()["id"]

        r = c.put(f"/api/doksli/{did}", data={"nama": "Penjahat ngakak", "teks_meme": "awas ya", "tag": "", "deskripsi": ""})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(cari("licik")["hasil"], [])  # tag lama hilang dari index
        self.assertEqual({x["id"] for x in cari("penjahat")["hasil"]}, {did, sid})
        self.assertEqual([b for b in CSV_PATH.read_bytes().splitlines() if not b.startswith(did.encode())], lain)

        def png(img):
            buf = io.BytesIO()
            img.save(buf, "PNG")
            return {"file": ("a.png", buf.getvalue())}
        lama = mesin.path_doksli(did)
        isi = {"nama": "Penjahat ngakak"}
        mirip = png(Image.open(mesin.path_doksli("doksli_001")))
        self.assertEqual(c.put(f"/api/doksli/{did}", data=isi, files=mirip).status_code, 409)
        self.assertEqual(c.put(f"/api/doksli/{did}", data=isi, files=png(Image.effect_noise((90, 90), 80))).status_code, 200)
        self.assertFalse(lama.exists())
        with Image.open(mesin.path_doksli(did)) as im:
            self.assertEqual(im.size, (90, 90))
        self.assertEqual(c.put(f"/api/doksli/{did}", data={"nama": " "}).status_code, 422)
        self.assertEqual(c.put("/api/doksli/x", data=isi).status_code, 404)

        nomor = mesin._id_baru()
        self.assertEqual(c.delete(f"/api/doksli/{did}").status_code, 204)
        self.assertEqual(c.delete(f"/api/doksli/{did}").status_code, 404)
        for ulang in (False, True):
            if ulang:
                mesin.muat()
            self.assertEqual(cari("penjahat kelelawar")["hasil"], [])
            self.assertNotIn(sid, [x["id"] for x in c.get("/api/stiker").json()])
        self.assertEqual(CSV_PATH.read_bytes().splitlines(), lain)
        self.assertFalse(list(DOKSLI_DIR.glob(f"{did}*")))
        self.assertEqual(len(list(TERHAPUS_DIR.glob(f"{did}*"))), 2)

        # Kembalikan: stiker harus menunggu gambar asalnya, lalu semuanya kembali seperti semula.
        def kembalikan(kunci):
            return c.post(f"/api/terhapus/{kunci}/kembalikan")
        self.assertEqual(kembalikan(did).status_code, 204)
        self.assertEqual({x["id"] for x in cari("penjahat")["hasil"]}, {did, sid})
        c.delete(f"/api/stiker/{sid}")
        c.delete(f"/api/doksli/{did}")
        self.assertEqual({(t["id"], t["asal"]) for t in c.get("/api/terhapus").json()} & {(did, None), (sid, "Penjahat ngakak")},
                         {(did, None), (sid, "Penjahat ngakak")})
        self.assertEqual(c.get(f"/terhapus/{sid}").status_code, 200)
        r = kembalikan(sid)
        self.assertEqual(r.status_code, 409)
        self.assertIn("Penjahat ngakak", r.json()["detail"])
        self.assertEqual([kembalikan(x).status_code for x in (did, sid, sid)], [204, 204, 404])
        for ulang in (False, True):
            if ulang:
                mesin.muat()
            self.assertEqual({x["id"] for x in cari("penjahat kelelawar")["hasil"]}, {did, sid})
        with Image.open(mesin.path_doksli(did)) as im:
            self.assertEqual(im.size, (90, 90))
        self.assertEqual(sorted(b for b in CSV_PATH.read_bytes().splitlines() if not b.startswith(did.encode())), sorted(lain))
        c.delete(f"/api/doksli/{did}")

        # Id terakhir yang dihapus tidak dipakai ulang; koleksi kosong tidak membuat galat.
        for d in list(mesin.doksli):
            c.delete(f"/api/doksli/{d}")
        self.assertEqual(mesin._id_baru(), nomor)
        self.assertEqual((cari("mas hardin")["hasil"], c.get("/api/evaluasi").status_code), ([], 200))

    def test_berkas_tidak_bocor(self):
        self.assertEqual(c.get("/stiker/..%5Cdata").status_code, 404)


if __name__ == "__main__":
    unittest.main()
