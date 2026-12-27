"""Preprocessing teks bahasa Indonesia."""
import re
from functools import lru_cache

from Sastrawi.Stemmer.StemmerFactory import StemmerFactory
from Sastrawi.StopWordRemover.StopWordRemoverFactory import StopWordRemoverFactory

_stemmer = StemmerFactory().create_stemmer()
STOPWORDS = set(StopWordRemoverFactory().get_stop_words())
# Kata yang sering jadi inti meme tidak dibuang.
STOPWORDS -= {"kamu", "aku", "apa", "gimana", "kenapa", "serius", "jangan", "mau", "bisa", "pulang"}
# Tambahan versi web: tanpa ini, "bapak", "saling tunjuk", dan "minta" tidak menemukan apa pun.
KATA_INTI = {"bapak", "tunjuk", "menunjuk", "minta"}
STOPWORDS -= KATA_INTI

KAMUS_SLANG = {
    "gk": "gak", "ga": "gak", "nggak": "gak", "ngga": "gak", "engga": "gak", "enggak": "gak",
    "tdk": "tidak", "yg": "yang", "bgt": "banget", "gw": "gue", "gua": "gue", "sy": "saya",
    "aja": "saja", "gmn": "gimana", "knp": "kenapa", "kpn": "kapan", "dgn": "dengan",
    "udh": "sudah", "udah": "sudah", "blm": "belum", "lg": "lagi", "sm": "sama",
}


# Kelompok kata bermakna mirip untuk query expansion.
KELOMPOK_SINONIM = [
    ("sedih", "nangis", "galau", "kecewa"),
    ("santai", "santuy", "chill", "slow", "rebahan"),
    ("kaget", "shock", "terkejut"),
    ("ketawa", "tertawa", "ngakak"),
    ("bingung", "pusing"),
    ("capek", "lelah", "letih"),
    ("kopi", "ngopi"),
    ("cowok", "pria", "lelaki"),
    ("bapak", "ayah"),
    ("jahat", "licik"),
    ("marah", "kesal", "emosi"),
]


@lru_cache(maxsize=50_000)
def stem(kata):
    return _stemmer.stem(kata)


# Disimpan dalam bentuk stem, sama seperti term di index.
SINONIM = {}
# Stem kadang bukan kata utuh (nangis menjadi nang), jadi kata aslinya disimpan untuk ditampilkan.
LABEL = {stem(k): k for kelompok in KELOMPOK_SINONIM for k in reversed(kelompok)}
for _kelompok in KELOMPOK_SINONIM:
    _stem = list(dict.fromkeys(stem(k) for k in _kelompok))
    for _s in _stem:
        SINONIM[_s] = [k for k in _stem if k != _s]


def tahapan(teks):
    """Jalankan preprocessing dan kembalikan hasil tiap tahap."""
    kecil = str(teks).lower()
    token = re.sub(r"[^a-z0-9\s]", " ", kecil).split()
    normal = [KAMUS_SLANG.get(t, t) for t in token]
    # Kalau semua kata adalah stopword, jangan dikosongkan.
    tanpa_stop = [t for t in normal if t not in STOPWORDS] or normal
    return [
        ("Huruf kecil", kecil),
        ("Tokenisasi", token),
        ("Normalisasi slang", normal),
        ("Buang stopword", tanpa_stop),
        ("Stemming", [stem(t) for t in tanpa_stop]),
    ]


def preprocess(teks):
    return tahapan(teks)[-1][1]
