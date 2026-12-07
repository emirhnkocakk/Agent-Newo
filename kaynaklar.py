"""Haber kaynaklarını okur: RSS beslemeleri ve haber listesi sayfaları."""
from __future__ import annotations

import calendar
import re
import time
from datetime import datetime, timedelta
from urllib.parse import urljoin, urlparse, urlunparse

import feedparser
import requests
from bs4 import BeautifulSoup

from ortak import log

TARAYICI = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

_oturum = requests.Session()
_oturum.headers.update({
    "User-Agent": TARAYICI,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
})

# Haber olmayan sayfaları ayıklamak için (kategori, etiket, yazar vb.)
HARIC = re.compile(
    r"/(tag|tags|etiket|kategori|category|categories|author|authors|yazar|yazarlar|page|sayfa|"
    r"search|arama|login|giris|register|kayit|hakkimizda|about|contact|iletisim|privacy|gizlilik|"
    r"terms|kosullar|cerez|cookie|newsletter|abonelik|subscribe|account|hesap|forum|video-?galeri)(/|$)",
    re.I,
)
EN_FAZLA_LINK = 40          # her kaynaktan tek taramada en fazla kaç link
RSS_MAX_YAS_GUN = 3         # RSS'te bundan eski haberler yok sayılır


def getir(url: str, zaman_asimi: int = 25) -> requests.Response:
    son_hata = None
    for deneme in range(2):
        try:
            r = _oturum.get(url, timeout=zaman_asimi)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            son_hata = e
            time.sleep(3)
    raise son_hata  # type: ignore[misc]


def url_normal(url: str) -> str:
    p = urlparse(url)
    yol = p.path.rstrip("/") or "/"
    return urlunparse((p.scheme.lower(), p.netloc.lower(), yol, "", "", ""))


def _temiz(metin: str | None) -> str:
    if not metin:
        return ""
    metin = BeautifulSoup(metin, "lxml").get_text(" ") if "<" in metin else metin
    return re.sub(r"\s+", " ", metin).strip()


# ---------------------------------------------------------------- RSS

def rss_oku(url: str, icerik: bytes | None = None) -> list[dict]:
    if icerik is None:
        icerik = getir(url).content
    besleme = feedparser.parse(icerik)
    if besleme.bozo and not besleme.entries:
        raise ValueError(f"RSS okunamadı: {besleme.bozo_exception}")
    sinir = datetime.now() - timedelta(days=RSS_MAX_YAS_GUN)
    haberler = []
    for g in besleme.entries:
        link = g.get("link")
        if not link:
            continue
        yayin = None
        zt = g.get("published_parsed") or g.get("updated_parsed")
        if zt:
            # feedparser saati UTC verir; bilgisayarın yerel saatine çevrilir (Türkiye: UTC+3)
            yayin = datetime.fromtimestamp(calendar.timegm(zt))
            if yayin < sinir:
                continue
        haberler.append({
            "url": url_normal(link),
            "baslik": _temiz(g.get("title")),
            "aciklama": _temiz(g.get("summary"))[:1500],
            "yayin": yayin.strftime("%Y-%m-%d %H:%M:%S") if yayin else None,
        })
    return haberler


def rss_bul(sayfa_url: str, html: str) -> str | None:
    """Sayfada <link rel="alternate" type="application/rss+xml"> arar."""
    soup = BeautifulSoup(html, "lxml")
    for etiket in soup.find_all("link", rel=lambda v: v and "alternate" in v):
        tur = (etiket.get("type") or "").lower()
        if "rss" in tur or "atom" in tur:
            href = etiket.get("href")
            if href:
                return urljoin(sayfa_url, href)
    return None


# ---------------------------------------------------------------- sayfa

def _slugdan_baslik(url: str) -> str:
    parca = [p for p in urlparse(url).path.split("/") if p]
    if not parca:
        return ""
    slug = max(parca, key=len)
    slug = re.sub(r"(-h\d+)?\.html?$", "", slug)
    return slug.replace("-", " ").replace("_", " ").strip().capitalize()


def sayfa_linkleri(sayfa_url: str, html: str, desen: str | None = None,
                   secici: str | None = None) -> list[dict]:
    """secici: (isteğe bağlı) CSS seçici. Verilirse sadece bu bölümlerdeki linkler alınır,
    sitenin menüsü / alt kısmı gibi alakasız linkler karışmaz."""
    soup = BeautifulSoup(html, "lxml")
    for gereksiz in soup(["script", "style", "noscript"]):
        gereksiz.decompose()
    alan = urlparse(sayfa_url).netloc.lower().removeprefix("www.")
    regex = re.compile(desen, re.I) if desen else None

    if secici:
        bolumler = soup.select(secici)
        if not bolumler:
            raise ValueError(f"Sayfada '{secici}' bölümü bulunamadı (sayfa yapısı değişmiş olabilir)")
        linkler = [a for b in bolumler for a in b.find_all("a", href=True)]
    else:
        linkler = soup.find_all("a", href=True)

    adaylar: dict[str, dict] = {}
    for a in linkler:
        tam = urljoin(sayfa_url, a["href"].strip())
        p = urlparse(tam)
        if p.scheme not in ("http", "https"):
            continue
        if p.netloc.lower().removeprefix("www.") != alan:
            continue
        norm = url_normal(tam)
        if norm == url_normal(sayfa_url) or HARIC.search(p.path):
            continue
        metin = _temiz(a.get_text(" ")) or _temiz(a.get("title")) or _temiz(a.get("aria-label"))
        if regex is not None:
            if not regex.search(norm):
                continue
        else:
            # Desen yoksa: uzun başlık metni olan ve "haber yolu"na benzeyen linkler
            if len(metin) < 25 or p.path.count("/") < 1 or "-" not in p.path:
                continue
        eski = adaylar.get(norm)
        if eski is None or len(metin) > len(eski["baslik"]):
            adaylar[norm] = {"url": norm, "baslik": metin, "aciklama": "", "yayin": None}

    sonuc = list(adaylar.values())[:EN_FAZLA_LINK]
    for h in sonuc:
        if len(h["baslik"]) < 8:
            h["baslik"] = _slugdan_baslik(h["url"])
    return sonuc


# ---------------------------------------------------------------- tek giriş noktası

def kaynak_oku(kaynak: dict) -> list[dict]:
    tur = kaynak.get("tur", "otomatik")
    url = kaynak["url"]
    if tur == "rss":
        return rss_oku(url)

    yanit = getir(url)
    html = yanit.text
    if tur == "otomatik":
        besleme = rss_bul(url, html)
        if besleme:
            try:
                haberler = rss_oku(besleme)
                if haberler:
                    return haberler
            except Exception as e:  # RSS bozuksa sayfa okumaya düş
                log.info("%s: RSS bulundu ama okunamadı (%s), sayfa okunuyor", kaynak["ad"], e)

    haberler = sayfa_linkleri(url, html, kaynak.get("desen"), kaynak.get("secici"))
    if not haberler and kaynak.get("desen") and not kaynak.get("secici"):
        log.warning("%s: desene uyan link yok, genel yöntem deneniyor", kaynak["ad"])
        haberler = sayfa_linkleri(url, html, None)
    return haberler


def makale_metni(url: str, sinir: int = 3500) -> str:
    """Haber sayfasının ana metnini çıkarır (özet yazmak için)."""
    try:
        import trafilatura
        html = getir(url, zaman_asimi=20).text
        metin = trafilatura.extract(html, include_comments=False, include_tables=True,
                                    favor_recall=True) or ""
        if not metin:
            metin = _temiz(BeautifulSoup(html, "lxml").get_text(" "))
        return re.sub(r"\n{3,}", "\n\n", metin).strip()[:sinir]
    except Exception as e:
        log.info("Makale metni alınamadı (%s): %s", url, e)
        return ""
