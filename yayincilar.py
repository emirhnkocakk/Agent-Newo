"""Streams Charts (streamscharts.com) — Türk yayıncıların aylık sıralaması."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from kaynaklar import getir
from ortak import tr_sayi


def _sayi(metin: str) -> float | None:
    """'640,801' / '1.2M' / '45.3K' gibi değerleri sayıya çevirir."""
    m = re.search(r"([\d.,]+)\s*([KkMm]?)", metin or "")
    if not m:
        return None
    ham, carpan = m.group(1), m.group(2).upper()
    if carpan:
        # "1.2M", "45,3K" ve "1,234.5K" biçimlerinin hepsi doğru okunsun
        ham = ham.replace(",", "") if "." in ham else ham.replace(",", ".")
        deger = float(ham)
        return deger * (1_000 if carpan == "K" else 1_000_000)
    rakam = re.sub(r"[^\d]", "", ham)
    return float(rakam) if rakam else None


def siralama_oku(url: str, adet: int = 10, html: str | None = None) -> dict:
    """Döndürür: {"donem": "son 30 gün", "kanallar": [{sira, ad, url, izlenme_saati, ort_izleyici, zirve}]}"""
    if html is None:
        html = getir(url).text
    soup = BeautifulSoup(html, "lxml")

    donem = None
    m = re.search(r"last\s+(\d+)\s+days", soup.get_text(" "), re.I)
    if m:
        donem = f"son {m.group(1)} gün"

    kanallar: list[dict] = []
    for tablo in soup.find_all("table"):
        basliklar = [th.get_text(" ", strip=True).lower() for th in tablo.find_all("th")]

        def sutun(*anahtar):
            for i, b in enumerate(basliklar):
                if any(a in b for a in anahtar):
                    return i
            return None

        i_saat = sutun("hours watched", "watch time")
        i_ort = sutun("avg", "average")
        i_zirve = sutun("peak")
        for satir in tablo.find_all("tr"):
            hucre = satir.find_all("td")
            a = satir.find("a", href=re.compile(r"/channels/[^/?#]+"))
            if not hucre or not a:
                continue
            ad = a.get_text(" ", strip=True) or re.search(r"/channels/([^/?#]+)", a["href"]).group(1)
            metin = [h.get_text(" ", strip=True) for h in hucre]
            # başlık ile hücre sayısı farklıysa (sıra sütunu th'siz olabilir) sağdan hizala
            kayma = len(metin) - len(basliklar) if len(metin) > len(basliklar) else 0

            def al(i):
                if i is None or i + kayma >= len(metin):
                    return None
                return _sayi(metin[i + kayma])

            kanallar.append({"ad": ad, "url": "https://streamscharts.com" + a["href"].split("?")[0]
                             if a["href"].startswith("/") else a["href"],
                             "izlenme_saati": al(i_saat), "ort_izleyici": al(i_ort), "zirve": al(i_zirve)})
        if kanallar:
            break

    if not kanallar:  # tablo yoksa: sayfadaki kanal linklerini sırasıyla al
        gorulen = set()
        for a in soup.find_all("a", href=re.compile(r"^(https://streamscharts\.com)?/channels/[^/?#]+/?$")):
            ad = a.get_text(" ", strip=True)
            if ad and ad.lower() not in gorulen:
                gorulen.add(ad.lower())
                kanallar.append({"ad": ad, "url": a["href"], "izlenme_saati": None,
                                 "ort_izleyici": None, "zirve": None})

    if not kanallar:
        raise ValueError("Streams Charts sıralaması bulunamadı (sayfa yapısı değişmiş olabilir)")
    kanallar = kanallar[:adet]
    for i, k in enumerate(kanallar, 1):
        k["sira"] = i
    return {"donem": donem or "son 30 gün", "kanallar": kanallar}


def tweet_taslagi(sonuc: dict, ay_adi: str) -> str:
    satirlar = [f"📺 {ay_adi} ayının en çok izlenen Türk yayıncıları ({sonuc['donem']}):", ""]
    for k in sonuc["kanallar"]:
        ek = f" – {tr_sayi(k['izlenme_saati'])} saat" if k.get("izlenme_saati") else ""
        aday = f"{k['sira']}. {k['ad']}{ek}"
        if len("\n".join(satirlar + [aday, "", "#Twitch #Kick #Yayıncı"])) > 270:
            break
        satirlar.append(aday)
    satirlar += ["", "#Twitch #Kick #Yayıncı"]
    return "\n".join(satirlar)
