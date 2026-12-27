"""Lokasi data dan pengaturan aplikasi."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"

# Struktur folder data sama dengan notebook, jadi folder PencariDoksli dari Drive
# bisa langsung disalin ke sini.
BASE_DIR = Path(os.environ.get("DOKSLI_DATA", ROOT / "data")).resolve()
DOKSLI_DIR = BASE_DIR / "doksli"        # gambar template tanpa teks
STIKER_DIR = BASE_DIR / "stiker"        # stiker buatan user
MEME_DIR = BASE_DIR / "meme_bertext"    # (opsional) meme yang ada teksnya, untuk OCR
TERHAPUS_DIR = BASE_DIR / "terhapus"    # cadangan gambar yang dihapus atau diganti
CSV_PATH = BASE_DIR / "data.csv"
QRELS_PATH = BASE_DIR / "qrels.json"
UNGGULAN_PATH = BASE_DIR / "unggulan.json"  # id yang tampil paling atas di beranda
DB_PATH = BASE_DIR / "stiker.db"

UKURAN = 512                            # ukuran stiker WhatsApp
MAKS_UPLOAD = 10 * 1024 * 1024
MAKS_TEKS = 120


def _baca_env():
    """Baca file .env sederhana (KUNCI=nilai) tanpa menimpa environment asli."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for baris in path.read_text(encoding="utf-8-sig").splitlines():
        kunci, pemisah, nilai = baris.partition("=")
        if pemisah and not kunci.strip().startswith("#"):
            os.environ.setdefault(kunci.strip(), nilai.strip().strip("\"'"))


_baca_env()
GIPHY_API_KEY = os.environ.get("GIPHY_API_KEY", "")
PAKAI_OCR = os.environ.get("PAKAI_OCR", "1") != "0"

for _folder in (DOKSLI_DIR, STIKER_DIR, MEME_DIR, TERHAPUS_DIR):
    _folder.mkdir(parents=True, exist_ok=True)
