"""Membaca query Boolean: AND, OR, NOT (huruf kapital) dan tanda kurung.

Urutan pengerjaan: kurung, NOT, AND, lalu OR. Dua istilah tanpa operator dianggap AND.
Hasilnya pohon berisi tuple, misalnya ("AND", ("KATA", "santai"), ("NOT", ("KATA", "kopi"))).
"""
import re

OPERATOR = {"AND", "OR", "NOT"}


def urai(query):
    """Kembalikan pohon query, atau None kalau query tidak memakai operator."""
    token = re.findall(r"[()]|[^\s()]+", query)
    if not OPERATOR & set(token):
        return None
    pohon = _atau(token)
    if token:
        raise ValueError("Ada kurung tutup yang tidak punya pasangan.")
    return pohon


def _atau(token):
    kiri = _dan(token)
    while token and token[0] == "OR":
        token.pop(0)
        kiri = ("OR", kiri, _dan(token))
    return kiri


def _dan(token):
    kiri = _bukan(token)
    while token and token[0] not in ("OR", ")"):
        if token[0] == "AND":
            token.pop(0)
        kiri = ("AND", kiri, _bukan(token))
    return kiri


def _bukan(token):
    if not token or token[0] in ("AND", "OR", ")"):
        raise ValueError("Operator AND, OR, atau NOT harus diikuti kata. Contoh: santai NOT kopi.")
    if token[0] == "NOT":
        token.pop(0)
        return ("NOT", _bukan(token))
    if token[0] == "(":
        token.pop(0)
        isi = _atau(token)
        if not token:
            raise ValueError("Ada kurung buka yang belum ditutup.")
        token.pop(0)
        return isi
    kata = []
    while token and token[0] not in OPERATOR | {"(", ")"}:
        kata.append(token.pop(0))
    return ("KATA", " ".join(kata))
