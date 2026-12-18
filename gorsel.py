"""Haberin konusu olan oyunun Steam'deki resmî görselini bulur (yapay zekâ kullanmaz, ücretsiz)."""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import quote

from etkilesim import steam_bilgisi
from kaynaklar import getir
from ortak import log

ROMEN = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9",
         "x": "10", "xi": "11", "xii": "12", "xiii": "13", "xiv": "14", "xv": "15", "xvi": "16"}
EN_FAZLA_HATA = 3        # Steam üst üste bu kadar hata verirse bu çalışmada görsel aranmaz

_kimlikler: dict[str, list[str]] = {}
_hata = 0


def ad_normal(ad: str) -> str:
    """'KINGDOM HEARTS IV' ve 'Kingdom Hearts 4' aynı sayılsın diye adı sadeleştirir."""
    ad = re.sub(r"[™®©]", "", ad or "")
    ad = unicodedata.normalize("NFKD", ad).encode("ascii", "ignore").decode().lower()
    ad = re.sub(r"['’]", "", ad)
    return " ".join(ROMEN.get(k, k) for k in re.findall(r"[a-z0-9]+", ad))


def _steam_kimlikleri(oyun: str) -> list[str]:
    """Adı BİREBİR eşleşen Steam kayıtları. Benzer adlar alınmaz: yanlış oyunun görseli gitmesin."""
    hedef = ad_normal(oyun)
    if hedef not in _kimlikler:
        r = getir(f"https://store.steampowered.com/api/storesearch/?term={quote(oyun)}&cc=us&l=english")
        _kimlikler[hedef] = [str(k["id"]) for k in r.json().get("items", [])
                             if ad_normal(k.get("name", "")) == hedef][:2]
    return _kimlikler[hedef]


def haber_gorseli(oyun: str | None) -> str | None:
    """Görsel adresi; bulunamazsa None (haber o zaman görselsiz gönderilir)."""
    global _hata
    if not oyun or not ad_normal(oyun) or _hata >= EN_FAZLA_HATA:
        return None
    try:
        for kimlik in _steam_kimlikleri(oyun):
            bilgi = steam_bilgisi(kimlik)
            if bilgi:
                _hata = 0
                return bilgi["gorsel"]
        _hata = 0
    except Exception as e:
        _hata += 1
        log.info("Haber görseli alınamadı (%s): %s", oyun, e)
    return None
