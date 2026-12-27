"""Evaluasi: Precision@k, Recall@k, dan MAP untuk TF-IDF dan BM25."""
from .data import muat_qrels

METODE = ("bm25", "tfidf")


def average_precision(urutan, relevan):
    benar, total = 0, 0.0
    for i, d in enumerate(urutan, start=1):
        if d in relevan:
            benar += 1
            total += benar / i
    return total / len(relevan)


def evaluasi(mesin, k=5):
    detail = []
    for q, relevan in muat_qrels().items():
        relevan = relevan & mesin.doksli.keys()
        if not relevan:
            continue
        baris = {"query": q, "relevan": sorted(relevan), "p_maks": min(len(relevan), k) / k}
        for m in METODE:
            # Tanpa stiker, supaya hasilnya tidak berubah-ubah mengikuti stiker buatan pengguna.
            urutan = [x["id"] for x in mesin.cari(q, m, k=50, bobot_stiker=0)["doksli"]]
            benar = len(set(urutan[:k]) & relevan)
            baris[m] = {"p": benar / k, "r": benar / len(relevan),
                        "ap": average_precision(urutan, relevan), "top": urutan[:k]}
        detail.append(baris)

    n = len(detail)
    ringkas = {m: {x: round(sum(d[m][x] for d in detail) / n, 4) for x in ("p", "r", "ap")} for m in METODE} if n else {}
    p_maks = round(sum(d["p_maks"] for d in detail) / n, 4) if n else 0
    return {"k": k, "jumlah_query": n, "p_maks": p_maks, "ringkas": ringkas, "detail": detail}
