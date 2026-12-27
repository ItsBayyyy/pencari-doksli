"""Hasil tambahan dari GIPHY. Hanya URL yang dipakai, file GIF tidak disimpan."""
import logging

import requests

from .config import GIPHY_API_KEY

log = logging.getLogger("uvicorn.error")


def cari_giphy(query, limit=8):
    if not GIPHY_API_KEY:
        return {"status": "nonaktif", "hasil": []}
    try:
        r = requests.get(
            "https://api.giphy.com/v1/gifs/search",
            params={"api_key": GIPHY_API_KEY, "q": query[:50], "limit": limit, "rating": "pg-13", "lang": "id",
                    "fields": "id,url,title,images.fixed_height"},
            timeout=10,
        )
        r.raise_for_status()
        return {"status": "ok", "hasil": [
            {"gif": d["images"]["fixed_height"]["url"], "judul": d.get("title") or "GIF", "link": d.get("url", "")}
            for d in r.json().get("data", [])
        ]}
    except (requests.RequestException, ValueError, KeyError) as e:
        # Pesan exception memuat URL lengkap beserta API key, jadi hanya jenisnya yang dicatat.
        log.warning("GIPHY gagal: %s", type(e).__name__)
        return {"status": "gagal", "hasil": []}
