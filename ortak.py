"""Ortak yardımcılar: ayarlar, günlük (log), veritabanı, tarih biçimleri."""
from __future__ import annotations

import logging
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

import yaml
from dotenv import load_dotenv

# .exe olarak çalışırken ayar/veri dosyaları .exe'nin yanındaki klasörde durur
if getattr(sys, "frozen", False):
    KLASOR = Path(sys.executable).resolve().parent
else:
    KLASOR = Path(__file__).resolve().parent
VERI = KLASOR / "veri"
RAPORLAR = KLASOR / "raporlar"
GUNLUK = KLASOR / "gunluk"
for _k in (VERI, RAPORLAR, GUNLUK):
    _k.mkdir(exist_ok=True)

load_dotenv(KLASOR / ".env")

# Windows konsolunda Türkçe karakterler bozulmasın
for _akis in (sys.stdout, sys.stderr):
    try:
        _akis.reconfigure(encoding="utf-8")
    except Exception:
        pass


def ayarlari_oku() -> dict:
    with open(KLASOR / "ayarlar.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def gizli(ad: str, varsayilan: str = "") -> str:
    return (os.getenv(ad) or varsayilan).strip()


def _gunluk_kur() -> logging.Logger:
    log = logging.getLogger("ajan")
    if log.handlers:
        return log
    log.setLevel(logging.INFO)
    bicim = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    dosya = RotatingFileHandler(GUNLUK / "ajan.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    dosya.setFormatter(bicim)
    log.addHandler(dosya)
    if sys.stdout is not None:
        konsol = logging.StreamHandler(sys.stdout)
        konsol.setFormatter(bicim)
        log.addHandler(konsol)
    return log


log = _gunluk_kur()

# ---------------------------------------------------------------- veritabanı

SEMA = """
CREATE TABLE IF NOT EXISTS haberler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT UNIQUE NOT NULL,
    kaynak TEXT NOT NULL,
    baslik_orj TEXT,
    aciklama_orj TEXT,
    yayin TEXT,
    bulunma TEXT NOT NULL,
    durum TEXT NOT NULL,          -- temel | bekliyor | islendi | elendi | tekrar
    baslik TEXT,
    ozet TEXT,
    tweet TEXT,
    tekrar_id INTEGER,
    telegram INTEGER DEFAULT 0,
    raporlandi INTEGER DEFAULT 0,
    deneme INTEGER DEFAULT 0,
    oyun TEXT,                    -- haberin konusu olan oyun (görsel bulmak için)
    fragman INTEGER DEFAULT 0     -- 1: yeni fragman haberi (video eklenir)
);
CREATE INDEX IF NOT EXISTS ix_haber_durum ON haberler(durum);
CREATE INDEX IF NOT EXISTS ix_haber_kaynak ON haberler(kaynak);

CREATE TABLE IF NOT EXISTS steam_anlik (
    zaman TEXT NOT NULL,
    tablo TEXT NOT NULL,          -- top | trend | rekor
    appid TEXT NOT NULL,
    ad TEXT NOT NULL,
    oyuncu INTEGER,
    degisim REAL,
    zirve INTEGER
);
CREATE INDEX IF NOT EXISTS ix_steam_zaman ON steam_anlik(zaman);

CREATE TABLE IF NOT EXISTS steam_uyari (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    zaman TEXT NOT NULL,
    appid TEXT NOT NULL,
    ad TEXT NOT NULL,
    tur TEXT NOT NULL,
    mesaj TEXT NOT NULL,
    tweet TEXT,
    raporlandi INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS meta (anahtar TEXT PRIMARY KEY, deger TEXT);
"""


def db() -> sqlite3.Connection:
    baglanti = sqlite3.connect(VERI / "ajan.db", timeout=30)
    baglanti.row_factory = sqlite3.Row
    baglanti.executescript(SEMA)
    # Eski hafıza dosyalarında sonradan eklenen sütun yoktur
    sutunlar = {s["name"] for s in baglanti.execute("PRAGMA table_info(haberler)")}
    for ad, tur in (("oyun", "TEXT"), ("fragman", "INTEGER DEFAULT 0")):
        if ad not in sutunlar:
            baglanti.execute(f"ALTER TABLE haberler ADD COLUMN {ad} {tur}")
            baglanti.commit()
    return baglanti


def meta_al(con: sqlite3.Connection, anahtar: str, varsayilan: str | None = None) -> str | None:
    r = con.execute("SELECT deger FROM meta WHERE anahtar=?", (anahtar,)).fetchone()
    return r["deger"] if r else varsayilan


def meta_yaz(con: sqlite3.Connection, anahtar: str, deger: str) -> None:
    con.execute("INSERT INTO meta(anahtar, deger) VALUES(?,?) "
                "ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger", (anahtar, deger))
    con.commit()


# ---------------------------------------------------------------- tarih / sayı

AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz",
         "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
GUNLER = ["pazartesi", "sali", "carsamba", "persembe", "cuma", "cumartesi", "pazar"]
GUN_ADLARI = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def simdi() -> datetime:
    return datetime.now().replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def isodan(s: str) -> datetime:
    return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")


def tr_tarih(dt: datetime, saatli: bool = True) -> str:
    metin = f"{dt.day} {AYLAR[dt.month - 1]} {dt.year}"
    return f"{metin}, {dt:%H:%M}" if saatli else metin


def tr_sayi(n: float | int | None) -> str:
    if n is None:
        return "-"
    return f"{int(round(n)):,}".replace(",", ".")


def gun_no(ad: str) -> int:
    ad = (ad or "").strip().lower()
    for eski, yeni in (("ı", "i"), ("ş", "s"), ("ç", "c"), ("ğ", "g"), ("ö", "o"), ("ü", "u")):
        ad = ad.replace(eski, yeni)
    return GUNLER.index(ad)


def eski_kayitlari_temizle(con: sqlite3.Connection, gun: int = 30) -> None:
    sinir = iso(simdi() - timedelta(days=gun))
    # Haber satırları silinmez (aynı link sayfada uzun süre kalırsa tekrar "yeni" sanılmasın),
    # sadece yer kaplayan metinleri boşaltılır.
    con.execute("UPDATE haberler SET aciklama_orj=NULL WHERE bulunma < ?", (sinir,))
    con.execute("DELETE FROM steam_anlik WHERE zaman < ?", (sinir,))
    con.execute("DELETE FROM steam_uyari WHERE zaman < ?", (sinir,))
    con.commit()
