"""Evaluasi: Precision@k, Recall@k, F1@k, MAP, dan MRR."""
from .data import muat_qrels

METODE = ("bm25", "tfidf")
METRIK = ("p", "r", "f1", "ap", "rr")


def average_precision(urutan, relevan):
    benar, total = 0, 0.0
    for i, d in enumerate(urutan, start=1):
        if d in relevan:
            benar += 1
            total += benar / i
    return total / len(relevan)


def reciprocal_rank(urutan, relevan):
    """1 / peringkat dokumen relevan pertama."""
    return next((1 / i for i, d in enumerate(urutan, start=1) if d in relevan), 0.0)


def nilai(urutan, relevan, k):
    benar = len(set(urutan[:k]) & relevan)
    p, r = benar / k, benar / len(relevan)
    return {"p": p, "r": r, "f1": 2 * p * r / (p + r) if benar else 0.0,
            "ap": average_precision(urutan, relevan), "rr": reciprocal_rank(urutan, relevan), "top": urutan[:k]}


def evaluasi(mesin, k=5):
    """Nilai BM25 dan TF-IDF, masing-masing tanpa dan dengan query expansion."""
    detail = []
    for q, relevan in muat_qrels().items():
        relevan = relevan & mesin.doksli.keys()
        if not relevan:
            continue
        hasil = {}
        for sinonim in (False, True):
            for m in METODE:
                # Tanpa stiker, supaya hasilnya tidak berubah-ubah mengikuti stiker buatan pengguna.
                urutan = [x["id"] for x in mesin.cari(q, m, k=50, bobot_stiker=0, sinonim=sinonim)["doksli"]]
                hasil[f"{m}+sinonim" if sinonim else m] = nilai(urutan, relevan, k)
        detail.append({"query": q, "relevan": sorted(relevan), "p_maks": min(len(relevan), k) / k, "hasil": hasil})

    n = len(detail)
    ringkas = {m: {x: round(sum(d["hasil"][m][x] for d in detail) / n, 4) for x in METRIK}
               for m in detail[0]["hasil"]} if n else {}
    p_maks = round(sum(d["p_maks"] for d in detail) / n, 4) if n else 0
    return {"k": k, "jumlah_query": n, "p_maks": p_maks, "ringkas": ringkas, "detail": detail}
