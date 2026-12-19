"""Telegram botu üzerinden anlık haber bildirimleri (X'te paylaş butonlu)."""
from __future__ import annotations

import html
import json
import re
import time
from urllib.parse import quote

import requests

from ortak import gizli, log

API = "https://api.telegram.org/bot{token}/{metot}"


def _cagir(metot: str, **veri):
    token = gizli("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError(".env dosyasında TELEGRAM_BOT_TOKEN boş")
    for deneme in range(4):
        r = requests.post(API.format(token=token, metot=metot), json=veri, timeout=30)
        if r.status_code == 429:  # çok hızlı gönderim — Telegram'ın söylediği kadar bekle
            bekle = r.json().get("parameters", {}).get("retry_after", 5)
            time.sleep(int(bekle) + 1)
            continue
        sonuc = r.json()
        if not sonuc.get("ok"):
            raise RuntimeError(f"Telegram hatası: {sonuc.get('description')}")
        return sonuc["result"]
    raise RuntimeError("Telegram: çok fazla bekleme isteği")


def x_paylas_linki(metin: str) -> str:
    return "https://x.com/intent/post?text=" + quote(metin, safe="")


def tweet_kaynakli(tweet: str, kaynak: str) -> str:
    """Gönderinin sonuna kaynağı ekler: (📰 PC Gamer)"""
    # Ayarlardaki ad bölüm de içerebilir: "IGN Türkiye (PC)" -> "IGN Türkiye", "Webtekno Oyun" -> "Webtekno"
    ad = re.sub(r"\s*\([^)]*\)\s*$|\s+Oyun$", "", kaynak or "").strip()
    return f"{(tweet or '').strip()}\n\n(📰 {ad})" if ad else (tweet or "").strip()


_paylas_acik: bool | None = None


def paylas_satiri() -> list[list[dict]]:
    """Tek tıkla paylaşma düğmesi. Sadece Cloudflare servisi (paylas/worker.js) kuruluysa eklenir:
    servis kendini Telegram'a webhook olarak kaydeder, kurulu değilse düğme boşuna görünmez."""
    global _paylas_acik
    if _paylas_acik is None:
        try:
            _paylas_acik = bool(_cagir("getWebhookInfo").get("url"))
        except Exception as e:
            log.info("Paylaş düğmesi durumu okunamadı: %s", e)
            return []
    return [[{"text": "✅ Paylaş", "callback_data": "paylas"}]] if _paylas_acik else []


def mesaj_gonder(metin: str, butonlar: list[list[dict]] | None = None) -> None:
    veri = {
        "chat_id": gizli("TELEGRAM_CHAT_ID"),
        "text": metin[:4000],
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }
    if butonlar:
        veri["reply_markup"] = {"inline_keyboard": butonlar}
    _cagir("sendMessage", **veri)
    time.sleep(1.2)  # Telegram sınırı: aynı sohbete saniyede ~1 mesaj


def belge_gonder(dosya, aciklama: str = "") -> None:
    """Word raporu gibi bir dosyayı Telegram'a belge olarak gönderir (e-posta engelli ortamlar için)."""
    token = gizli("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError(".env dosyasında TELEGRAM_BOT_TOKEN boş")
    for deneme in range(4):
        with open(dosya, "rb") as f:
            r = requests.post(API.format(token=token, metot="sendDocument"),
                              data={"chat_id": gizli("TELEGRAM_CHAT_ID"), "caption": aciklama[:1000]},
                              files={"document": (dosya.name, f)}, timeout=120)
        if r.status_code == 429:
            time.sleep(int(r.json().get("parameters", {}).get("retry_after", 5)) + 1)
            continue
        sonuc = r.json()
        if not sonuc.get("ok"):
            raise RuntimeError(f"Telegram hatası: {sonuc.get('description')}")
        time.sleep(1.2)
        return
    raise RuntimeError("Telegram: çok fazla bekleme isteği")


def _video_gonder(dosya, aciklama: str, butonlar: list[list[dict]]) -> None:
    token = gizli("TELEGRAM_BOT_TOKEN")
    for deneme in range(4):
        with open(dosya, "rb") as f:
            r = requests.post(API.format(token=token, metot="sendVideo"),
                              data={"chat_id": gizli("TELEGRAM_CHAT_ID"), "caption": aciklama,
                                    "parse_mode": "HTML", "supports_streaming": "true",
                                    "reply_markup": json.dumps({"inline_keyboard": butonlar})},
                              files={"video": ("fragman.mp4", f, "video/mp4")}, timeout=180)
        if r.status_code == 429:
            time.sleep(int(r.json().get("parameters", {}).get("retry_after", 5)) + 1)
            continue
        sonuc = r.json()
        if not sonuc.get("ok"):
            raise RuntimeError(f"Telegram hatası: {sonuc.get('description')}")
        return
    raise RuntimeError("Telegram: çok fazla bekleme isteği")


def haber_gonder(h: dict, gorsel: str | None = None, video=None) -> str:
    """Haberi X taslağıyla gönderir: fragman varsa video, yoksa görsel, o da yoksa yazı olarak.

    Nasıl gönderildiğini döndürür: "video", "gorsel" ya da "yazi"."""
    def e(s): return html.escape(s or "", quote=False)
    tam = tweet_kaynakli(h["tweet"], h["kaynak"])  # X'e link gitmez, sadece kaynağın adı gider
    ozet = h["ozet"] or ""

    def metin(ozet_siniri: int) -> str:
        kisa = ozet if len(ozet) <= ozet_siniri else ozet[:max(0, ozet_siniri - 1)].rstrip() + "…"
        return (f"📰 <b>{e(h['baslik'])}</b>\n"
                f"<i>Kaynak: {e(h['kaynak'])}</i>\n\n"
                f"{e(kisa)}\n\n"
                f"✍️ <b>X taslağı:</b>\n{e(tam)}")

    butonlar = paylas_satiri() + [[{"text": "𝕏'te aç", "url": x_paylas_linki(tam)},
                                   {"text": "Habere git", "url": h["url"]}]]
    if gorsel or video:
        # Medya altı yazı en fazla 1024 karakter: yer kalmazsa özet kısalır, X taslağı kısalmaz
        kalan = 950 - len(h["baslik"] or "") - len(h["kaynak"] or "") - len(tam)
        if kalan >= 0 and video:
            try:
                _video_gonder(video, metin(kalan), butonlar)
                time.sleep(1.2)
                return "video"
            except RuntimeError as hata:
                log.warning("Fragman gönderilemedi, görselle denenecek: %s", hata)
        if kalan >= 0 and gorsel:
            try:
                _cagir("sendPhoto", chat_id=gizli("TELEGRAM_CHAT_ID"), photo=gorsel, caption=metin(kalan),
                       parse_mode="HTML",
                       reply_markup={"inline_keyboard": butonlar + [[{"text": "Görseli tam boy aç", "url": gorsel}]]})
                time.sleep(1.2)
                return "gorsel"
            except RuntimeError as hata:  # Telegram görseli kabul etmedi: haber görselsiz gitsin
                log.warning("Görsel gönderilemedi, haber görselsiz gönderiliyor: %s", hata)
    mesaj_gonder(metin(1500), butonlar)
    return "yazi"


def steam_uyari_gonder(u: dict) -> None:
    def e(s): return html.escape(s or "", quote=False)
    link = f"https://steamcharts.com/app/{u['appid']}"
    metin = f"🎮 <b>Steam hareketi</b>\n\n{e(u['mesaj'])}\n\n✍️ <b>X taslağı:</b>\n{e(u['tweet'])}"
    butonlar = paylas_satiri() + [[{"text": "𝕏'te aç", "url": x_paylas_linki(u["tweet"])},
                                   {"text": "SteamCharts", "url": link}]]
    mesaj_gonder(metin, butonlar)


def etkilesim_gonder(oyun: dict, tweet: str) -> None:
    """Oyun görselini, altında X taslağı olan bir fotoğraf mesajı olarak gönderir."""
    def e(s): return html.escape(s or "", quote=False)
    aciklama = (f"💬 <b>Etkileşim gönderisi</b> · {e(oyun['ad'])}\n\n"
                f"✍️ <b>X taslağı:</b>\n{e(tweet)}")
    butonlar = paylas_satiri() + [[{"text": "𝕏'te aç", "url": x_paylas_linki(tweet)},
                                   {"text": "Görseli tam boy aç", "url": oyun["gorsel"]}]]
    _cagir("sendPhoto", chat_id=gizli("TELEGRAM_CHAT_ID"), photo=oyun["gorsel"],
           caption=aciklama[:1024], parse_mode="HTML", reply_markup={"inline_keyboard": butonlar})
    time.sleep(1.2)


def sistem_uyarisi(metin: str) -> None:
    try:
        mesaj_gonder(f"⚠️ <b>Newo uyarısı</b>\n{html.escape(metin, quote=False)}")
    except Exception as e:
        log.error("Telegram'a sistem uyarısı da gönderilemedi: %s", e)


def sohbet_kimligi_bul() -> list[tuple[str, str]]:
    sonuc = _cagir("getUpdates")
    bulunan = {}
    for g in sonuc:
        mesaj = g.get("message") or g.get("channel_post") or {}
        sohbet = mesaj.get("chat")
        if sohbet:
            ad = sohbet.get("title") or " ".join(filter(None, [sohbet.get("first_name"), sohbet.get("last_name")]))
            bulunan[str(sohbet["id"])] = ad or sohbet.get("username", "")
    return list(bulunan.items())
