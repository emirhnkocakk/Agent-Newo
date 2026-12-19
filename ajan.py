"""Newo (Oyun Haber Ajanı) — ana program.

Kullanım:
    python ajan.py calistir         Sürekli çalışır: saatlik tarama + zamanlı raporlar
    python ajan.py tek-tur          Bir tur çalışıp çıkar (GitHub Actions bunu saatte birkaç kez çağırır)
    python ajan.py tara             Şimdi bir kez tara (yeni haberleri Telegram'a gönderir)
    python ajan.py rapor            Şimdi rapor hazırla ve e-postayla gönder
    python ajan.py rapor --aylik    Aylık yayıncı listesini de ekleyerek rapor gönder
    python ajan.py test-kaynaklar   Kaynakları dener, ne bulduğunu yazar (hiçbir şey göndermez)
    python ajan.py test-yapay-zeka  Claude bağlantısını 2 örnek haberle dener
    python ajan.py test-telegram    Telegram'a deneme mesajı gönderir
    python ajan.py test-eposta      Deneme raporu e-postası gönderir
    python ajan.py test-etkilesim   Şimdi bir etkileşim (soru) gönderisi hazırlayıp Telegram'a yollar
    python ajan.py test-fragman     Popüler bir oyunun fragmanını deneme olarak Telegram'a yollar
    python ajan.py telegram-kimlik  Telegram sohbet kimliğinizi (CHAT_ID) bulur
"""
from __future__ import annotations

import socket
import sys
import tempfile
import time
import calendar
from datetime import datetime, timedelta
from pathlib import Path

import etkilesim
import fragman
import gorsel
import kaynaklar as kyn
import rapor as rpr
import steam
import telegram_bot as tg
import yapay_zeka as yz
import yayincilar
from ortak import (AYLAR, ayarlari_oku, db, eski_kayitlari_temizle, gizli, gun_no, iso, isodan, log,
                   meta_al, meta_yaz, simdi, tr_tarih)

# ====================================================================== tarama


def kaynaklari_tara(con, ayar) -> int:
    toplam_yeni = 0
    for k in ayar["kaynaklar"]:
        if k.get("aktif", True) is False:
            continue
        ad = k["ad"]
        try:
            haberler = kyn.kaynak_oku(k)
        except Exception as e:
            sayi = int(meta_al(con, f"hata:{ad}", "0")) + 1
            meta_yaz(con, f"hata:{ad}", str(sayi))
            log.warning("%s okunamadı (%d. kez üst üste): %s", ad, sayi, e)
            if sayi == 3:
                tg.sistem_uyarisi(f"{ad} kaynağı 3 taramadır okunamıyor: {e}")
            continue
        meta_yaz(con, f"hata:{ad}", "0")

        # İlk başarılı okumada sayfadaki mevcut haberler "görüldü" sayılır, Telegram'a yağmur gibi düşmez
        ilk_kez = meta_al(con, f"temel:{ad}") is None
        if ilk_kez and haberler:
            meta_yaz(con, f"temel:{ad}", iso(simdi()))
        durum = "temel" if ilk_kez else "bekliyor"
        an = iso(simdi())
        yeni = 0
        for h in haberler:
            imlec = con.execute(
                "INSERT OR IGNORE INTO haberler(url, kaynak, baslik_orj, aciklama_orj, yayin, bulunma, durum) "
                "VALUES(?,?,?,?,?,?,?)", (h["url"], ad, h["baslik"], h["aciklama"], h["yayin"], an, durum))
            yeni += imlec.rowcount
        con.commit()
        if ilk_kez:
            log.info("%s: ilk tarama — mevcut %d haber 'görüldü' olarak kaydedildi (gönderilmez)", ad, yeni)
        else:
            log.info("%s: %d haber bulundu, %d yeni", ad, len(haberler), yeni)
            toplam_yeni += yeni
    return toplam_yeni


def _yz_uyarisi(con, metin: str) -> None:
    """Yapay zekâ sorunlarını Telegram'a en fazla 6 saatte bir bildirir."""
    son_uyari = meta_al(con, "yz_uyari")
    if not son_uyari or simdi() - isodan(son_uyari) > timedelta(hours=6):
        meta_yaz(con, "yz_uyari", iso(simdi()))
        tg.sistem_uyarisi(metin)


def bekleyenleri_isle(con, ayar) -> int:
    yz_ayar = ayar.get("yapay_zeka", {})
    model = yz_ayar.get("model", "claude-haiku-5-5")
    boyut = int(yz_ayar.get("grup_boyutu", 8))
    uslup = ayar.get("tweet_uslubu", "")

    # Uzun süre işlenemeyen haberler (ör. API anahtarı yokken ya da kredi bitmişken birikenler)
    # sonradan topluca Telegram'a eski haber yağmuru olarak düşmesin
    eskime = iso(simdi() - timedelta(hours=float(yz_ayar.get("en_eski_haber_saat", 24))))
    eskiyen = con.execute("UPDATE haberler SET durum='eskidi' WHERE durum='bekliyor' AND bulunma<?",
                          (eskime,)).rowcount
    con.commit()
    if eskiyen:
        log.info("%d haber çok bekledi, işlenmeden 'eskidi' olarak işaretlendi", eskiyen)

    bekleyen = con.execute(
        "SELECT * FROM haberler WHERE durum='bekliyor' AND deneme<3 ORDER BY id LIMIT 200").fetchall()
    if not bekleyen:
        return 0
    if not gizli("ANTHROPIC_API_KEY"):
        # Anahtar yokken makaleleri boşuna indirmeyelim; haberler 24 saat bekler, sonra eskir
        _yz_uyarisi(con, "ANTHROPIC_API_KEY tanımlı değil, haberler işlenemiyor.")
        return 0
    log.info("%d yeni haber işlenecek", len(bekleyen))
    gonderilen = 0

    for i in range(0, len(bekleyen), boyut):
        grup = bekleyen[i:i + boyut]
        girdi = []
        for r in grup:
            metin = kyn.makale_metni(r["url"]) or r["aciklama_orj"] or ""
            girdi.append({"id": r["id"], "kaynak": r["kaynak"], "baslik": r["baslik_orj"], "metin": metin})

        son = con.execute(
            "SELECT id, baslik FROM haberler WHERE durum='islendi' AND bulunma>=? ORDER BY id DESC LIMIT 150",
            (iso(simdi() - timedelta(hours=48)),)).fetchall()
        try:
            sonuclar = yz.grup_isle(girdi, [dict(s) for s in son], model, uslup)
        except yz.YanitCozulemedi as e:
            # Yanıt bozuk geldi: bu grubun deneme hakkı azalır, sonraki gruba geçilir
            log.error("Yapay zekâ yanıtı çözülemedi: %s", e)
            con.executemany("UPDATE haberler SET deneme=deneme+1 WHERE id=?", [(r["id"],) for r in grup])
            con.commit()
            continue
        except yz.YapayZekaHatasi as e:
            # Bağlantı/kredi/anahtar sorunu haberin kendisinden kaynaklanmaz: deneme hakkı yakılmaz,
            # haber bir sonraki turda tekrar denenir (24 saati geçerse 'eskidi' olur).
            log.error("Yapay zekâ hatası: %s", e)
            _yz_uyarisi(con, f"Claude API'ye ulaşılamadı, haberler işlenemiyor: {e}\n"
                             "(API kredisi bitmiş ya da anahtar hatalı olabilir.)")
            break

        for r in grup:
            s = sonuclar.get(r["id"])
            if not s:
                con.execute("UPDATE haberler SET deneme=deneme+1 WHERE id=?", (r["id"],))
                continue
            if not s.get("oyun_haberi"):
                con.execute("UPDATE haberler SET durum='elendi' WHERE id=?", (r["id"],))
                continue
            tekrar = s.get("tekrar_id")
            if tekrar is not None:
                try:
                    tekrar = int(tekrar)
                except (TypeError, ValueError):
                    tekrar = None
            if tekrar is not None and tekrar != r["id"]:
                # Sadece gerçekten gönderilmiş/gönderilecek bir habere bağlanır. Aynı gruptaki hedef
                # elendiyse ya da henüz işlenmediyse bu haber kaybolmasın diye normal haber sayılır.
                hedef = con.execute("SELECT durum FROM haberler WHERE id=?", (tekrar,)).fetchone()
                if hedef and hedef["durum"] == "islendi":
                    con.execute("UPDATE haberler SET durum='tekrar', tekrar_id=?, baslik=? WHERE id=?",
                                (tekrar, s.get("baslik"), r["id"]))
                    continue
            con.execute("UPDATE haberler SET durum='islendi', baslik=?, ozet=?, tweet=?, oyun=?, fragman=? WHERE id=?",
                        (s.get("baslik") or r["baslik_orj"], s.get("ozet", ""), s.get("tweet", ""),
                         s.get("oyun", ""), int(bool(s.get("fragman"))), r["id"]))
        con.commit()
        gonderilen += telegrama_gonder(con, ayar)
    return gonderilen


def telegrama_gonder(con, ayar) -> int:
    sayi = 0
    for r in con.execute("SELECT * FROM haberler WHERE durum='islendi' AND telegram=0 ORDER BY id").fetchall():
        video = fragman.haber_fragmani(r["oyun"], ayar) if r["fragman"] else None
        try:
            tg.haber_gonder(dict(r), gorsel.haber_gorseli(r["oyun"]), video)
        except Exception as e:
            log.error("Telegram'a gönderilemedi (%s): %s", r["url"], e)
            break
        finally:
            fragman.temizle(video)
        con.execute("UPDATE haberler SET telegram=1 WHERE id=?", (r["id"],))
        con.commit()
        sayi += 1
    return sayi


def steam_kontrol(con, ayar) -> None:
    s_ayar = ayar.get("steam", {})
    if not s_ayar.get("aktif", True):
        return
    try:
        uyarilar = steam.kontrol_et(con, s_ayar)
    except Exception as e:
        sayi = int(meta_al(con, "hata:steam", "0")) + 1
        meta_yaz(con, "hata:steam", str(sayi))
        log.warning("SteamCharts okunamadı: %s", e)
        if sayi == 3:
            tg.sistem_uyarisi(f"SteamCharts 3 taramadır okunamıyor: {e}")
        return
    meta_yaz(con, "hata:steam", "0")
    for u in uyarilar:
        try:
            tg.steam_uyari_gonder(u)
        except Exception as e:
            log.error("Steam uyarısı Telegram'a gönderilemedi: %s", e)


def tara(con, ayar) -> None:
    log.info("=== Tarama başladı ===")
    yeni = kaynaklari_tara(con, ayar)
    gonderilen = bekleyenleri_isle(con, ayar)
    gonderilen += telegrama_gonder(con, ayar)  # önceki taramadan kalan gönderilmemişler
    steam_kontrol(con, ayar)
    eski_kayitlari_temizle(con)
    meta_yaz(con, "son_tarama", iso(simdi()))
    log.info("=== Tarama bitti: %d yeni link, %d haber Telegram'a gönderildi ===", yeni, gonderilen)


# ====================================================================== rapor


def rapor_gonder(con, ayar, an: datetime | None = None, haftalik_dahil: bool = False,
                 aylik_dahil: bool = False, planlanan: datetime | None = None) -> None:
    an = an or simdi()
    # Gecikmeli gönderilen 09:00 raporu 11:30'da gitse bile "Sabah" raporu olarak adlandırılır
    donem = rpr.donem_adi((planlanan or an).hour)
    onceki = meta_al(con, "son_rapor")
    baslangic = isodan(onceki) if onceki else None

    satirlar = con.execute(
        "SELECT * FROM haberler WHERE durum='islendi' AND raporlandi=0 ORDER BY bulunma DESC, id DESC").fetchall()
    haberler = []
    for r in satirlar:
        h = dict(r)
        h["diger_kaynaklar"] = sorted({d["kaynak"] for d in con.execute(
            "SELECT kaynak FROM haberler WHERE tekrar_id=? AND kaynak!=?", (r["id"], r["kaynak"]))})
        haberler.append(h)
    uyarilar = [dict(u) for u in con.execute(
        "SELECT * FROM steam_uyari WHERE raporlandi=0 ORDER BY zaman").fetchall()]

    haftalik = None
    if haftalik_dahil:
        adet = int(ayar.get("haftalik_steam_raporu", {}).get("oyun_sayisi", 5))
        haftalik = steam.haftalik_enler(con, adet)

    aylik = None
    if aylik_dahil:
        a_ayar = ayar.get("aylik_yayinci_raporu", {})
        try:
            aylik = yayincilar.siralama_oku(a_ayar["url"], int(a_ayar.get("yayinci_sayisi", 10)))
            aylik["tweet"] = yayincilar.tweet_taslagi(aylik, AYLAR[an.month - 1])
            try:
                tg.mesaj_gonder("📺 <b>Aylık Türk yayıncı sıralaması hazır</b> (raporda da var)\n\n"
                                + tg.html.escape(aylik["tweet"], quote=False),
                                [[{"text": "𝕏'te paylaş", "url": tg.x_paylas_linki(aylik["tweet"])},
                                  {"text": "Streams Charts", "url": a_ayar["url"]}]])
            except Exception as e:
                log.error("Aylık liste Telegram'a gönderilemedi: %s", e)
        except Exception as e:
            log.error("Streams Charts okunamadı: %s", e)
            aylik = {"hata": str(e)}
            tg.sistem_uyarisi(f"Aylık yayıncı listesi için Streams Charts okunamadı: {e}")

    dosya = rpr.word_olustur(an, baslangic, haberler, uyarilar, haftalik, aylik, donem=donem)
    konu = f"🎮 Oyun Haberleri – {donem} Raporu – {tr_tarih(an, saatli=False)} ({len(haberler)} haber)"
    ust = "\n".join(f"• {h['baslik']}" for h in haberler[:15])
    govde = (f"{donem} raporu ektedir.\n\n{len(haberler)} haber, {len(uyarilar)} Steam hareketi."
             + ("\nBu raporda haftanın en çok oynanan oyunları da var." if haftalik_dahil else "")
             + ("\nBu raporda ayın en çok izlenen Türk yayıncıları da var." if aylik_dahil else "")
             + (f"\n\nÖne çıkanlar:\n{ust}" if ust else "")
             + ("\n…ve diğerleri (ekteki Word dosyasında)." if len(haberler) > 15 else ""))
    raporu_ilet(ayar, dosya, konu, govde)

    con.executemany("UPDATE haberler SET raporlandi=1 WHERE id=?", [(h["id"],) for h in haberler])
    con.executemany("UPDATE steam_uyari SET raporlandi=1 WHERE id=?", [(u["id"],) for u in uyarilar])
    con.commit()
    meta_yaz(con, "son_rapor", iso(an))
    log.info("Rapor gönderildi: %s (%d haber)", dosya.name, len(haberler))


def raporu_ilet(ayar, dosya, konu: str, govde: str) -> None:
    """Raporu ayardaki yolla gönderir: eposta | telegram | ikisi.

    "ikisi" seçiliyken biri başarısız olsa bile diğeri gittiyse rapor gönderilmiş sayılır.
    """
    yol = str(ayar.get("rapor_gonderimi", "eposta")).strip().lower()
    yollar = {"eposta": ["eposta"], "telegram": ["telegram"]}.get(yol, ["eposta", "telegram"])
    hatalar = []
    for y in yollar:
        try:
            if y == "eposta":
                rpr.eposta_gonder(dosya, konu, govde)
            else:
                tg.belge_gonder(dosya, konu)
        except Exception as e:
            log.error("Rapor %s ile gönderilemedi: %s", y, e)
            hatalar.append(f"{y}: {e}")
    if len(hatalar) == len(yollar):
        raise RuntimeError("; ".join(hatalar))
    if hatalar:
        tg.sistem_uyarisi("Rapor gönderildi ama bir yol başarısız oldu: " + "; ".join(hatalar))


def aylik_gun_mu(ayar, zaman: datetime) -> bool:
    a = ayar.get("aylik_yayinci_raporu", {}) or {}
    if not a.get("aktif", True):
        return False
    son_gun = calendar.monthrange(zaman.year, zaman.month)[1]
    hedef = min(int(a.get("gun", 30)), son_gun)  # Şubat'ta ayın son günü
    return zaman.day == hedef and f"{zaman:%H:%M}" == str(a.get("saat", "20:30")).zfill(5)


def zamani_gelen_raporlar(con, ayar, an: datetime) -> list[tuple[str, datetime, bool, bool]]:
    gecikme = timedelta(hours=float(ayar.get("gecikmis_rapor_sinir_saat", 3)))
    hafta = ayar.get("haftalik_steam_raporu", {}) or {}
    hafta_gun = gun_no(hafta.get("gun", "pazar"))
    hafta_saat = str(hafta.get("saat", "20:30"))
    ilk = meta_al(con, "ilk_baslangic")
    ilk_baslangic = isodan(ilk) if ilk else None
    sonuc = []
    for gun_farki in (1, 0):
        gun = (an - timedelta(days=gun_farki)).date()
        for saat in ayar.get("rapor_saatleri", []):
            s, d = map(int, str(saat).split(":"))
            zaman = datetime(gun.year, gun.month, gun.day, s, d)
            anahtar = f"rapor:{zaman:%Y-%m-%d %H:%M}"
            if ilk_baslangic and zaman < ilk_baslangic:
                continue  # Newo kurulmadan önceki rapor saatleri için boş rapor gönderilmesin
            tekrar_dene = meta_al(con, f"{anahtar}:sonraki")
            if tekrar_dene and an < isodan(tekrar_dene):
                continue  # başarısız rapor: bir sonraki deneme zamanı gelmedi
            if zaman <= an <= zaman + gecikme and not meta_al(con, anahtar):
                haftalik = zaman.weekday() == hafta_gun and f"{s:02d}:{d:02d}" == hafta_saat.zfill(5)
                sonuc.append((anahtar, zaman, haftalik, aylik_gun_mu(ayar, zaman)))
    return sonuc


# ====================================================================== döngü


def tek_kopya_kilidi():
    kilit = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        kilit.bind(("127.0.0.1", 47831))
    except OSError:
        print("Newo zaten çalışıyor (ikinci kopya açılmadı).")
        sys.exit(0)
    return kilit


def bir_tur(con, ayar, tolerans: timedelta = timedelta(0)) -> None:
    """Tek bir tur: zamanı geldiyse tara, zamanı gelen raporları gönder.

    tolerans: GitHub Actions gibi saatlik çalıştırmalarda tetikleme birkaç dakika erken/geç
    gelebildiği için, tarama aralığının bu kadar öncesinde de tarama yapılır.
    """
    if not meta_al(con, "ilk_baslangic"):
        # Daha önce çalışmış bir kurulumsa (tarama kaydı var) hiçbir rapor atlanmasın
        eski_kurulum = meta_al(con, "son_tarama") is not None
        meta_yaz(con, "ilk_baslangic", "2000-01-01 00:00:00" if eski_kurulum else iso(simdi()))
    an = simdi()
    aralik = timedelta(minutes=int(ayar.get("tarama_araligi_dakika", 60)))
    tolerans = min(tolerans, aralik / 2)
    son = meta_al(con, "son_tarama")
    if not son or an - isodan(son) >= aralik - tolerans:
        tara(con, ayar)

    for anahtar, zaman, haftalik, aylik in zamani_gelen_raporlar(con, ayar, simdi()):
        son = meta_al(con, "son_tarama")
        if not son or simdi() - isodan(son) > timedelta(minutes=20):
            tara(con, ayar)  # rapordan hemen önce taze tarama
        try:
            rapor_gonder(con, ayar, simdi(), haftalik, aylik, planlanan=zaman)
            meta_yaz(con, anahtar, iso(simdi()))
        except Exception as e:
            log.error("Rapor gönderilemedi (%s): %s", anahtar, e)
            # Gecikme sınırı dolana kadar 15 dakikada bir yeniden dener (internet kısa süre
            # gittiyse rapor kaybolmasın). Haberler bir sonraki rapora zaten aktarılır.
            if not meta_al(con, f"{anahtar}:sonraki"):
                tg.sistem_uyarisi(f"{zaman:%H:%M} raporu gönderilemedi, "
                                  f"15 dakikada bir tekrar denenecek: {e}")
            meta_yaz(con, f"{anahtar}:sonraki", iso(simdi() + timedelta(minutes=15)))

    etkilesim.zamanliysa_gonder(con, ayar, simdi())


def calistir() -> None:
    _kilit = tek_kopya_kilidi()  # noqa: F841 — program açık kaldıkça kilit tutulur
    log.info("Newo başladı")
    while True:
        try:
            ayar = ayarlari_oku()   # her turda okunur: ayar değişikliği için yeniden başlatmak gerekmez
            con = db()
            bir_tur(con, ayar)
            con.close()
        except Exception as e:
            log.exception("Beklenmeyen hata: %s", e)
        time.sleep(30)


def tek_tur() -> None:
    """Bir tur çalışıp çıkar (GitHub Actions gibi zamanlanmış ortamlar için)."""
    log.info("Newo tek tur başladı")
    con = db()
    try:
        # GitHub her 30 dakikada bir çağırır ama tetikleme gecikebilir. 25 dk tolerans sayesinde
        # 60 dakikalık aralıkta tarama ~saatte bir olur, gecikmeli turlar taramayı kaçırmaz.
        bir_tur(con, ayarlari_oku(), tolerans=timedelta(minutes=25))
    finally:
        con.close()
    log.info("Newo tek tur bitti")


# ====================================================================== testler


def test_kaynaklar(ayar) -> None:
    print("\nKaynaklar deneniyor (hiçbir şey kaydedilmez veya gönderilmez)...\n")
    for k in ayar["kaynaklar"]:
        if k.get("aktif", True) is False:
            continue
        try:
            haberler = kyn.kaynak_oku(k)
            isaret = "✅" if haberler else "⚠️ "
            print(f"{isaret} {k['ad']}: {len(haberler)} haber")
            for h in haberler[:3]:
                print(f"      - {h['baslik'][:90]}")
                print(f"        {h['url']}")
        except Exception as e:
            print(f"❌ {k['ad']}: HATA — {e}")
    if ayar.get("steam", {}).get("aktif", True):
        try:
            html = kyn.getir(ayar["steam"].get("url", "https://steamcharts.com/")).text
            t = steam.tablolari_coz(html)
            print(f"✅ SteamCharts: {len(t['top'])} en çok oynanan, {len(t['trend'])} yükselen, {len(t['rekor'])} rekor")
            for s in t["top"][:3]:
                print(f"      - {s['ad']}: {s['oyuncu']} oyuncu")
        except Exception as e:
            print(f"❌ SteamCharts: HATA — {e}")
    a = ayar.get("aylik_yayinci_raporu", {}) or {}
    if a.get("aktif", True):
        try:
            sonuc = yayincilar.siralama_oku(a["url"], int(a.get("yayinci_sayisi", 10)))
            print(f"✅ Streams Charts ({sonuc['donem']}): {len(sonuc['kanallar'])} yayıncı")
            for k in sonuc["kanallar"][:3]:
                print(f"      - {k['sira']}. {k['ad']}: {k['izlenme_saati']} saat izlenme")
        except Exception as e:
            print(f"❌ Streams Charts: HATA — {e}")
    print("\nSonucu Claude'a gönderirseniz ⚠️ / ❌ olanları düzeltebiliriz.")


def test_fragman(ayar) -> None:
    for aday in etkilesim.adaylar(db(), ayar):
        bilgi = etkilesim.steam_bilgisi(aday["appid"])
        liste = fragman.steam_fragmanlari(aday["appid"]) if bilgi else []
        if not liste:
            continue
        with tempfile.TemporaryDirectory() as k:
            video = fragman.videoya_cevir(liste[0]["adres"], Path(k))
            print(f"Fragman: {bilgi['ad']} — {liste[0]['ad']} ({video.stat().st_size / 1e6:.1f} MB)")
            gitti = tg.haber_gonder({"baslik": f"Fragman denemesi: {bilgi['ad']}", "kaynak": "Steam",
                                     "ozet": "Bu bir denemedir. Paylaş'a basarsanız gerçekten X'te yayınlanır.",
                                     "tweet": f"{bilgi['ad']} 🎮", "url": bilgi["magaza"]}, None, video)
        if gitti != "video":
            raise RuntimeError("Telegram videoyu kabul etmedi, mesaj videosuz gitti")
        print("Telegram'a gönderildi.")
        return
    print("Fragmanı olan oyun bulunamadı.")


def test_yapay_zeka(ayar) -> None:
    for k in ayar["kaynaklar"]:
        if k.get("tur") == "rss":
            try:
                haberler = kyn.kaynak_oku(k)[:2]
            except Exception:
                continue
            if haberler:
                break
    else:
        print("Deneme için haber bulunamadı.")
        return
    girdi = [{"id": i + 1, "kaynak": k["ad"], "baslik": h["baslik"], "metin": kyn.makale_metni(h["url"])}
             for i, h in enumerate(haberler)]
    sonuc = yz.grup_isle(girdi, [], ayar["yapay_zeka"]["model"], ayar.get("tweet_uslubu", ""))
    for g in girdi:
        s = sonuc.get(g["id"], {})
        print(f"\nOrijinal : {g['baslik']}\nBaşlık   : {s.get('baslik')}\nÖzet     : {s.get('ozet')}\n"
              f"Tweet    : {s.get('tweet')}\nOyun mu? : {s.get('oyun_haberi')}\n"
              f"Oyun     : {s.get('oyun') or '-'}\nGörsel   : {gorsel.haber_gorseli(s.get('oyun')) or '(yok)'}")


# ====================================================================== Windows: menü ve otomatik başlatma

ARKAPLAN_EXE = "OyunHaberAjani_arkaplan.exe"


def _kisayol_yolu_ps() -> str:
    return "(Join-Path ([Environment]::GetFolderPath('Startup')) 'OyunHaberAjani.lnk')"


def otomatik_baslatma(ac: bool) -> None:
    import subprocess
    from ortak import KLASOR
    if ac:
        hedef = KLASOR / ARKAPLAN_EXE
        if not hedef.exists():
            print(f"{ARKAPLAN_EXE} bulunamadı. Bu özellik .exe sürümünde çalışır.")
            return
        ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_kisayol_yolu_ps()}); "
              f"$s.TargetPath=$env:AJAN_HEDEF; $s.WorkingDirectory=$env:AJAN_KLASOR; $s.Save()")
        ortam = dict(__import__("os").environ, AJAN_HEDEF=str(hedef), AJAN_KLASOR=str(KLASOR))
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, env=ortam)
        subprocess.Popen([str(hedef)], cwd=str(KLASOR))
        print("Ajan arka planda başlatıldı ve her açılışta otomatik başlayacak.")
    else:
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Remove-Item -ErrorAction SilentlyContinue {_kisayol_yolu_ps()}"])
        subprocess.run(["taskkill", "/F", "/IM", ARKAPLAN_EXE], capture_output=True)
        print("Otomatik başlatma kapatıldı, arka plandaki ajan durduruldu.")


def env_hazirla() -> bool:
    """.env yoksa örnekten oluşturup Not Defteri'nde açar. Oluşturduysa True döner."""
    import shutil
    import subprocess
    from ortak import KLASOR
    env = KLASOR / ".env"
    if env.exists():
        return False
    ornek = KLASOR / ".env.ornek"
    if ornek.exists():
        shutil.copy(ornek, env)
    else:
        env.write_text("ANTHROPIC_API_KEY=\nTELEGRAM_BOT_TOKEN=\nTELEGRAM_CHAT_ID=\n"
                       "GMAIL_ADRESI=\nGMAIL_UYGULAMA_SIFRESI=\nRAPOR_ALICI=\n", encoding="utf-8")
    print("İlk çalıştırma: .env dosyası oluşturuldu ve Not Defteri'nde açılıyor.")
    print("KURULUM.md'deki adımlara göre doldurup kaydedin, sonra bu programı yeniden açın.")
    try:
        subprocess.Popen(["notepad.exe", str(env)])
    except Exception:
        pass
    return True


MENU = [
    ("Ajanı bu pencerede çalıştır", "calistir"),
    ("Testleri çalıştır (kaynaklar, Claude, Telegram, e-posta)", "test-hepsi"),
    ("Telegram sohbet kimliğimi bul", "telegram-kimlik"),
    ("Otomatik başlatmayı AÇ (arka planda, her açılışta)", "otomatik-ac"),
    ("Otomatik başlatmayı KAPAT", "otomatik-kapat"),
    ("Şimdi rapor gönder", "rapor"),
    ("Çıkış", "cikis"),
]


def menu() -> str:
    print("\n==============================\n   NEWO · OYUN HABER AJANI\n==============================")
    for i, (ad, _) in enumerate(MENU, 1):
        print(f"  {i}. {ad}")
    secim = input("\nSeçiminiz (1-7): ").strip()
    try:
        return MENU[int(secim) - 1][1]
    except (ValueError, IndexError):
        return "menu"


def main() -> None:
    if getattr(sys, "frozen", False) and env_hazirla():
        input("\nKapatmak için Enter'a basın...")
        return
    if len(sys.argv) > 1:
        komut = sys.argv[1]
    elif getattr(sys, "frozen", False) and sys.stdin is not None and sys.stdin.isatty():
        while True:
            komut = menu()
            if komut == "cikis":
                return
            if komut == "menu":
                continue
            try:
                komutu_calistir(komut)
            except Exception as e:
                print(f"\nHATA: {e}")
            if komut == "calistir":
                return
            input("\nMenüye dönmek için Enter'a basın...")
    else:
        komut = "calistir"
    try:
        komutu_calistir(komut)
    except Exception as e:
        log.exception("Komut hatası (%s): %s", komut, e)
        print(f"\nHATA: {e}")
        sys.exit(1)


def komutu_calistir(komut: str) -> None:
    ayar = ayarlari_oku()
    if komut == "test-hepsi":
        for k in ("test-kaynaklar", "test-yapay-zeka", "test-telegram", "test-eposta"):
            print(f"\n===== {k} =====")
            try:
                komutu_calistir(k)
            except Exception as e:
                print(f"❌ HATA: {e}")
        print("\nBu penceredeki yazıyı kopyalayıp Claude'a gönderebilirsiniz.")
        return
    if komut == "otomatik-ac":
        otomatik_baslatma(True)
        return
    if komut == "otomatik-kapat":
        otomatik_baslatma(False)
        return
    if komut == "calistir":
        calistir()
    elif komut == "tek-tur":
        tek_tur()
    elif komut == "tara":
        tara(db(), ayar)
    elif komut == "rapor":
        an = simdi()
        hafta = ayar.get("haftalik_steam_raporu", {})
        a = ayar.get("aylik_yayinci_raporu", {}) or {}
        aylik = a.get("aktif", True) and an.day == min(int(a.get("gun", 30)),
                                                      calendar.monthrange(an.year, an.month)[1])
        if "--aylik" in sys.argv:
            aylik = True
        rapor_gonder(db(), ayar, an, haftalik_dahil=an.weekday() == gun_no(hafta.get("gun", "pazar")),
                     aylik_dahil=aylik)
        print("Rapor gönderildi.")
    elif komut == "test-kaynaklar":
        test_kaynaklar(ayar)
    elif komut == "test-yapay-zeka":
        test_yapay_zeka(ayar)
    elif komut == "test-fragman":
        test_fragman(ayar)
    elif komut == "test-etkilesim":
        sonuc = etkilesim.gonder(db(), ayar, kaydet=False)
        print(f"Etkileşim gönderisi Telegram'a yollandı.\nOyun : {sonuc['oyun']['ad']}\n"
              f"Metin: {sonuc['tweet']}")
    elif komut == "test-telegram":
        tg.mesaj_gonder("✅ Merhaba, ben <b>Newo</b>! Telegram bağlantım çalışıyor.",
                        [[{"text": "𝕏'te paylaş (deneme)", "url": tg.x_paylas_linki("Deneme gönderisi 🎮")}]])
        print("Telegram'a deneme mesajı gönderildi.")
    elif komut == "test-eposta":
        dosya = rpr.word_olustur(simdi(), None, [], [], None)
        rpr.eposta_gonder(dosya, "🎮 Newo – deneme e-postası",
                          "E-posta bağlantısı çalışıyor. Ekte boş bir örnek rapor var.")
        print("Deneme e-postası gönderildi.")
    elif komut == "telegram-kimlik":
        bulunan = tg.sohbet_kimligi_bul()
        if not bulunan:
            print("Hiç mesaj bulunamadı. Telegram'da botunuza /start yazıp tekrar deneyin.")
        for kimlik, ad in bulunan:
            print(f"TELEGRAM_CHAT_ID={kimlik}    ({ad})")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
