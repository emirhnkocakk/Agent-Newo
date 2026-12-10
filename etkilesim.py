"""Etkileşim gönderisi: belli günlerde, belli saatte, bir oyun görseli + takipçilere soru.

Oyun, SteamCharts'ta şu an en çok oynanan / yükselen oyunlardan rastgele seçilir;
görsel, oyunun Steam mağaza sayfasındaki tanıtım görselidir.
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta

import steam
import telegram_bot as tg
import yapay_zeka as yz
from kaynaklar import getir
from ortak import isodan, iso, log, meta_al, meta_yaz, simdi

SON_OYUN_SAYISI = 10     # son bu kadar gönderide kullanılan oyun tekrar seçilmez
SON_SORU_SAYISI = 12     # Claude'a "bunlara benzeme" diye gösterilen eski sorular
# Steam'de "oyun" diye görünen ama aslında program olanları ayıklayan türler
# (Animasyon, Ses, Tasarım, Eğitim, Fotoğraf, Yazılım eğitimi, Araçlar, Video, Web, Oyun geliştirme)
YAZILIM_TURLERI = {"51", "52", "53", "54", "55", "56", "57", "58", "59", "60"}


def _liste_al(con, anahtar: str) -> list:
    try:
        return json.loads(meta_al(con, anahtar, "[]"))
    except ValueError:
        return []


def adaylar(con, ayar: dict) -> list[dict]:
    """En son SteamCharts kaydındaki en çok oynanan + yükselen oyunlar (yoksa şimdi okunur)."""
    son = con.execute("SELECT MAX(zaman) AS z FROM steam_anlik").fetchone()["z"]
    if son and simdi() - isodan(son) < timedelta(days=2):
        satirlar = con.execute(
            "SELECT appid, ad FROM steam_anlik WHERE zaman=? AND tablo IN ('top','trend')", (son,)).fetchall()
        liste = [dict(s) for s in satirlar]
    else:
        html = getir(ayar.get("steam", {}).get("url", "https://steamcharts.com/")).text
        t = steam.tablolari_coz(html)
        liste = [{"appid": s["appid"], "ad": s["ad"]} for s in t["top"] + t["trend"]]
    tekil = {s["appid"]: s for s in liste}
    return list(tekil.values())


def steam_bilgisi(appid: str) -> dict | None:
    """Steam mağazasından oyunun adı ve tanıtım görseli. Oyun değilse (yazılım, demo vb.) None."""
    r = getir(f"https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic,screenshots,genres&cc=tr")
    kayit = r.json().get(str(appid)) or {}
    veri = kayit.get("data") or {}
    if not kayit.get("success") or veri.get("type") != "game":
        return None
    if {str(t.get("id")) for t in veri.get("genres") or []} & YAZILIM_TURLERI:
        return None  # ör. Wallpaper Engine
    # X'te iyi görünsün diye 1920x1080 oyun içi görüntü (ilk birkaç tanesi, genelde en seçkinleri);
    # yoksa mağazanın küçük başlık görseli.
    ekran = [s["path_full"] for s in (veri.get("screenshots") or [])[:4] if s.get("path_full")]
    gorsel = random.choice(ekran) if ekran else veri.get("header_image")
    if not gorsel:
        return None
    return {"appid": str(appid), "ad": veri.get("name") or "", "gorsel": gorsel,
            "magaza": f"https://store.steampowered.com/app/{appid}/"}


def oyun_sec(con, ayar: dict) -> dict:
    kullanilan = set(_liste_al(con, "etkilesim:son_oyunlar"))
    haric = {str(a) for a in (ayar.get("etkilesim", {}) or {}).get("haric", [])}
    liste = [s for s in adaylar(con, ayar) if s["appid"] not in haric]
    taze = [s for s in liste if s["appid"] not in kullanilan] or liste
    random.shuffle(taze)
    for aday in taze[:8]:
        try:
            bilgi = steam_bilgisi(aday["appid"])
        except Exception as e:
            log.info("Steam bilgisi alınamadı (%s): %s", aday["ad"], e)
            continue
        if bilgi:
            bilgi["ad"] = bilgi["ad"] or aday["ad"]
            return bilgi
    raise RuntimeError("Etkileşim gönderisi için uygun oyun görseli bulunamadı")


def gonder(con, ayar: dict, kaydet: bool = True) -> dict:
    """Oyunu seçer, soruyu yazdırır, Telegram'a görselle gönderir."""
    e_ayar = ayar.get("etkilesim", {}) or {}
    oyun = oyun_sec(con, ayar)
    onceki = _liste_al(con, "etkilesim:son_sorular")
    tweet = yz.etkilesim_sorusu(oyun["ad"], onceki[-SON_SORU_SAYISI:], ayar["yapay_zeka"]["model"],
                                e_ayar.get("uslup", ""))
    tg.etkilesim_gonder(oyun, tweet)
    if kaydet:
        meta_yaz(con, "etkilesim:son_oyunlar",
                 json.dumps((_liste_al(con, "etkilesim:son_oyunlar") + [oyun["appid"]])[-SON_OYUN_SAYISI:]))
        meta_yaz(con, "etkilesim:son_sorular",
                 json.dumps((onceki + [tweet])[-SON_SORU_SAYISI:], ensure_ascii=False))
    log.info("Etkileşim gönderisi gönderildi: %s", oyun["ad"])
    return {"oyun": oyun, "tweet": tweet}


def zamani_geldi_mi(con, ayar: dict, an: datetime) -> datetime | None:
    """Gönderi zamanı geldiyse planlanan zamanı döndürür, gelmediyse None.

    Her `kac_gunde_bir` günde bir, `saat`te; Newo o saatte çalışmadıysa en fazla
    `gecikmis_rapor_sinir_saat` kadar sonra gönderilir, daha geç kalırsa ertesi akşama kalır.
    """
    e = ayar.get("etkilesim", {}) or {}
    if not e.get("aktif", False):
        return None
    s, d = map(int, str(e.get("saat", "21:00")).split(":"))
    gecikme = timedelta(hours=float(ayar.get("gecikmis_rapor_sinir_saat", 3)))
    kac_gun = max(1, int(e.get("kac_gunde_bir", 2)))
    son = meta_al(con, "etkilesim:son")
    son_gun = isodan(son).date() if son else None
    for gun_farki in (0, 1):  # gece yarısını geçen gecikmeler için dünün saati de kontrol edilir
        gun = (an - timedelta(days=gun_farki)).date()
        zaman = datetime(gun.year, gun.month, gun.day, s, d)
        if not (zaman <= an <= zaman + gecikme):
            continue
        if son_gun and (gun - son_gun).days < kac_gun:
            continue
        tekrar = meta_al(con, "etkilesim:sonraki")
        if tekrar and an < isodan(tekrar):
            continue
        return zaman
    return None


def zamanliysa_gonder(con, ayar: dict, an: datetime) -> None:
    zaman = zamani_geldi_mi(con, ayar, an)
    if zaman is None:
        return
    try:
        gonder(con, ayar)
        meta_yaz(con, "etkilesim:son", iso(zaman))
        con.execute("DELETE FROM meta WHERE anahtar='etkilesim:sonraki'")
        con.commit()
    except Exception as e:
        log.error("Etkileşim gönderisi gönderilemedi: %s", e)
        onceki_deneme = meta_al(con, "etkilesim:sonraki")
        if not onceki_deneme or isodan(onceki_deneme) < zaman:  # bu akşamın ilk hatası
            tg.sistem_uyarisi(f"Etkileşim gönderisi hazırlanamadı, 15 dakikada bir tekrar denenecek: {e}")
        meta_yaz(con, "etkilesim:sonraki", iso(simdi() + timedelta(minutes=15)))
