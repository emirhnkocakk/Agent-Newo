"""SteamCharts takibi: normal dışı oyuncu artışları ve haftalık en çok oynananlar."""
from __future__ import annotations

import re
import sqlite3
from datetime import timedelta

from bs4 import BeautifulSoup

from kaynaklar import getir
from ortak import iso, log, simdi, tr_sayi


def _sayi(metin: str) -> int | None:
    rakam = re.sub(r"[^\d]", "", metin or "")
    return int(rakam) if rakam else None


def _yuzde(metin: str) -> float | None:
    m = re.search(r"([+-]?\d[\d,]*\.?\d*)\s*%", metin or "")
    return float(m.group(1).replace(",", "")) if m else None


def tablolari_coz(html: str) -> dict[str, list[dict]]:
    """SteamCharts ana sayfasındaki tabloları başlıklarına bakarak tanır."""
    soup = BeautifulSoup(html, "lxml")
    sonuc: dict[str, list[dict]] = {"top": [], "trend": [], "rekor": []}
    for tablo in soup.find_all("table"):
        basliklar = [th.get_text(" ", strip=True).lower() for th in tablo.find_all("th")]
        ust = " | ".join(basliklar)
        if "24" in ust and "change" in ust:
            tur = "trend"
        elif "hours played" in ust or ("current players" in ust and "peak" in ust):
            tur = "top"
        elif "peak" in ust and "time" in ust:
            tur = "rekor"
        else:
            continue
        sutun = {b: i for i, b in enumerate(basliklar)}

        def bul(*anahtarlar):
            for b, i in sutun.items():
                if all(a in b for a in anahtarlar):
                    return i
            return None

        i_oyuncu = bul("current")
        i_zirve = bul("peak")
        i_degisim = bul("change")
        for satir in tablo.find_all("tr"):
            hucreler = satir.find_all("td")
            if not hucreler:
                continue
            a = satir.find("a", href=re.compile(r"/app/\d+"))
            if not a:
                continue
            appid = re.search(r"/app/(\d+)", a["href"]).group(1)
            metinler = [h.get_text(" ", strip=True) for h in hucreler]
            kayit = {
                "appid": appid,
                "ad": a.get_text(" ", strip=True),
                "oyuncu": _sayi(metinler[i_oyuncu]) if i_oyuncu is not None and i_oyuncu < len(metinler) else None,
                "zirve": _sayi(metinler[i_zirve]) if i_zirve is not None and i_zirve < len(metinler) else None,
                "degisim": _yuzde(metinler[i_degisim]) if i_degisim is not None and i_degisim < len(metinler) else None,
            }
            sonuc[tur].append(kayit)
    return sonuc


def _tweet(ad: str, metin: str) -> str:
    etiket = "#" + re.sub(r"[^0-9A-Za-zÇĞİÖŞÜçğıöşü]", "", ad)[:30]
    return f"{metin} {etiket} #Steam".strip()


def kontrol_et(con: sqlite3.Connection, ayar: dict, html: str | None = None) -> list[dict]:
    """Anlık durumu kaydeder, uyarı gerektiren durumları döndürür (ve kaydeder)."""
    if html is None:
        html = getir(ayar.get("url", "https://steamcharts.com/")).text
    tablolar = tablolari_coz(html)
    if not tablolar["top"] and not tablolar["trend"]:
        raise ValueError("SteamCharts tabloları bulunamadı (sayfa yapısı değişmiş olabilir)")

    an = simdi()
    for tur, satirlar in tablolar.items():
        con.executemany(
            "INSERT INTO steam_anlik(zaman, tablo, appid, ad, oyuncu, degisim, zirve) VALUES(?,?,?,?,?,?,?)",
            [(iso(an), tur, s["appid"], s["ad"], s["oyuncu"], s["degisim"], s["zirve"]) for s in satirlar])
    con.commit()

    esik = float(ayar.get("artis_esigi_yuzde", 100))
    min_oyuncu = int(ayar.get("min_oyuncu", 2000))
    bekle = timedelta(hours=int(ayar.get("ayni_oyun_tekrar_uyari_saat", 72)))

    def yakin_zamanda_uyarildi(appid: str, tur: str) -> bool:
        r = con.execute("SELECT 1 FROM steam_uyari WHERE appid=? AND tur=? AND zaman>=?",
                        (appid, tur, iso(an - bekle))).fetchone()
        return r is not None

    # Geçmiş verimiz var mı? (ilk çalıştırmada "listeye yeni girdi" uyarısı verilmesin)
    gecmis_var = con.execute(
        "SELECT 1 FROM steam_anlik WHERE tablo='top' AND zaman<=? LIMIT 1",
        (iso(an - timedelta(hours=20)),)).fetchone() is not None

    uyarilar = []
    for s in tablolar["trend"]:
        if s["degisim"] is not None and s["degisim"] >= esik and (s["oyuncu"] or 0) >= min_oyuncu:
            if not yakin_zamanda_uyarildi(s["appid"], "artis"):
                mesaj = (f"{s['ad']} Steam'de patlama yaşıyor: son 24 saatte oyuncu sayısı "
                         f"%{tr_sayi(s['degisim'])} arttı, şu an {tr_sayi(s['oyuncu'])} kişi oynuyor.")
                uyarilar.append({"appid": s["appid"], "ad": s["ad"], "tur": "artis", "mesaj": mesaj,
                                 "tweet": _tweet(s["ad"], "🔥 " + mesaj)})

    if gecmis_var:
        for sira, s in enumerate(tablolar["top"], 1):
            onceki = con.execute(
                "SELECT 1 FROM steam_anlik WHERE tablo='top' AND appid=? AND zaman<? AND zaman>=? LIMIT 1",
                (s["appid"], iso(an), iso(an - timedelta(days=7)))).fetchone()
            if onceki is None and not yakin_zamanda_uyarildi(s["appid"], "yeni_giris"):
                mesaj = (f"{s['ad']}, Steam'de en çok oynanan oyunlar listesine {sira}. sıradan girdi: "
                         f"şu an {tr_sayi(s['oyuncu'])} eşzamanlı oyuncu.")
                uyarilar.append({"appid": s["appid"], "ad": s["ad"], "tur": "yeni_giris", "mesaj": mesaj,
                                 "tweet": _tweet(s["ad"], "📈 " + mesaj)})
        for s in tablolar["rekor"]:
            onceki = con.execute(
                "SELECT 1 FROM steam_anlik WHERE tablo='rekor' AND appid=? AND zaman<? LIMIT 1",
                (s["appid"], iso(an))).fetchone()
            if onceki is None and not yakin_zamanda_uyarildi(s["appid"], "rekor"):
                mesaj = (f"{s['ad']}, {tr_sayi(s['zirve'])} eşzamanlı oyuncuyla Steam tarihinin "
                         f"en yüksek zirveleri listesine girdi.")
                uyarilar.append({"appid": s["appid"], "ad": s["ad"], "tur": "rekor", "mesaj": mesaj,
                                 "tweet": _tweet(s["ad"], "🏆 " + mesaj)})

    for u in uyarilar:
        con.execute("INSERT INTO steam_uyari(zaman, appid, ad, tur, mesaj, tweet) VALUES(?,?,?,?,?,?)",
                    (iso(an), u["appid"], u["ad"], u["tur"], u["mesaj"], u["tweet"]))
    con.commit()
    log.info("SteamCharts: %d oyun izlendi, %d uyarı", len(tablolar["top"]) + len(tablolar["trend"]), len(uyarilar))
    return uyarilar


def haftalik_enler(con: sqlite3.Connection, adet: int = 5) -> tuple[list[dict], int]:
    """Son 7 günün saatlik ölçümlerinden en çok oynanan oyunlar.

    Sıralama haftalık ortalama eşzamanlı oyuncuya göredir; listede olmadığı saatler 0 sayılır,
    böylece sadece birkaç saat listeye giren oyun haksız öne çıkmaz.
    """
    baslangic = iso(simdi() - timedelta(days=7))
    olcum = con.execute("SELECT COUNT(DISTINCT zaman) FROM steam_anlik WHERE tablo='top' AND zaman>=?",
                        (baslangic,)).fetchone()[0]
    if not olcum:
        return [], 0
    satirlar = con.execute(
        """SELECT appid, MAX(ad) AS ad, SUM(oyuncu) * 1.0 / ? AS ortalama,
                  MAX(MAX(COALESCE(zirve, 0), oyuncu)) AS zirve
           FROM steam_anlik WHERE tablo='top' AND zaman>=? AND oyuncu IS NOT NULL
           GROUP BY appid ORDER BY SUM(oyuncu) DESC LIMIT ?""", (olcum, baslangic, adet)).fetchall()
    return [dict(r) for r in satirlar], olcum
