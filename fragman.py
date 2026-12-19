"""Yeni fragman haberleri için oyunun Steam'deki resmî fragmanını X'e uygun bir mp4 yapar."""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin

from gorsel import steam_kimlikleri
from kaynaklar import getir
from ortak import log, simdi

EN_UZUN_SANIYE = 138                 # X ücretsiz hesaplarda 140 saniyeye kadar kabul eder
HEDEF_BAYT = 18_000_000
EN_BUYUK_BAYT = 19_900_000           # Paylaş düğmesi Telegram'dan en fazla 20 MB indirebilir
CALISMA_BASINA = 3                   # tek turda en fazla kaç fragman hazırlanır (süre uzamasın)

_hazirlanan = 0


def _ffmpeg() -> str | None:
    yol = shutil.which("ffmpeg")
    if yol:
        return yol
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def steam_fragmanlari(appid: str) -> list[dict]:
    """Oyunun Steam sayfasındaki fragmanlar: [{ad, tarih, adres}], en yeni önce."""
    r = getir(f"https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic,movies&cc=us")
    veri = (r.json().get(str(appid)) or {}).get("data") or {}
    sonuc = []
    for m in veri.get("movies") or []:
        adres = m.get("hls_h264") or ""
        zaman = re.search(r"/(\d{10})/[^/]+$", adres)   # dosya adından önceki sayı: Steam'e yüklendiği an
        if zaman:
            sonuc.append({"ad": m.get("name") or "", "adres": adres,
                          "tarih": datetime.fromtimestamp(int(zaman.group(1)))})
    return sorted(sonuc, key=lambda f: f["tarih"], reverse=True)


def _liste_oku(adres: str) -> tuple[str, list[str]]:
    return adres, [s.strip() for s in getir(adres).text.splitlines() if s.strip()]


def _parcalari_indir(adres: str, hedef: Path) -> float:
    """HLS listesindeki parçaları süre sınırına kadar tek dosyada birleştirir, saniyeyi döndürür."""
    adres, satirlar = _liste_oku(adres)
    sure = parca = 0.0
    adresler = []
    for s in satirlar:
        if s.startswith("#EXT-X-MAP:"):
            adresler.append(urljoin(adres, re.search(r'URI="([^"]+)"', s).group(1)))
        elif s.startswith("#EXTINF:"):
            parca = float(s[8:].split(",")[0])
        elif not s.startswith("#"):
            adresler.append(urljoin(adres, s))
            sure += parca
            if sure >= EN_UZUN_SANIYE:
                break
    with ThreadPoolExecutor(4) as havuz, open(hedef, "wb") as f:
        for yanit in havuz.map(getir, adresler):  # sıra korunur
            f.write(yanit.content)
    return sure


def _akislar(adres: str) -> tuple[str, str | None]:
    """Ana listeden 720p'ye en yakın görüntüyü ve (varsa) sesi seçer."""
    adres, satirlar = _liste_oku(adres)
    ses, goruntuler = None, []
    for i, s in enumerate(satirlar):
        if s.startswith("#EXT-X-MEDIA:") and "TYPE=AUDIO" in s and ses is None:
            u = re.search(r'URI="([^"]+)"', s)
            ses = urljoin(adres, u.group(1)) if u else None
        elif s.startswith("#EXT-X-STREAM-INF:"):
            b = re.search(r"RESOLUTION=\d+x(\d+)", s)
            goruntuler.append((abs(int(b.group(1)) - 720) if b else 9999, urljoin(adres, satirlar[i + 1])))
    if not goruntuler:
        raise ValueError("fragmanın video listesi okunamadı")
    return min(goruntuler)[1], ses


def videoya_cevir(adres: str, klasor: Path) -> Path:
    """Steam fragmanını indirip 20 MB'tan küçük, X'in kabul ettiği bir mp4 yapar."""
    ffmpeg = _ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg bulunamadı")
    goruntu, ses = _akislar(adres)
    sure = min(_parcalari_indir(goruntu, klasor / "g.mp4"), EN_UZUN_SANIYE)
    if sure < 1:
        raise ValueError("fragman boş")
    girdi = ["-i", str(klasor / "g.mp4")]
    if ses:
        _parcalari_indir(ses, klasor / "s.mp4")
        girdi += ["-i", str(klasor / "s.mp4"), "-map", "0:v:0", "-map", "1:a:0"]
    cikti = klasor / "fragman.mp4"
    kbps = min(2500, HEDEF_BAYT * 8 / 1000 / sure - 128)
    for oran in (1.0, 0.75):
        v = int(kbps * oran)
        subprocess.run(
            [ffmpeg, "-y", "-v", "error", *girdi, "-t", str(EN_UZUN_SANIYE),
             "-vf", "scale=-2:min(720\\,ih),format=yuv420p", "-fpsmax", "30",
             "-c:v", "libx264", "-preset", "fast", "-b:v", f"{v}k", "-maxrate", f"{int(v * 1.5)}k",
             "-bufsize", f"{v * 2}k", "-c:a", "aac", "-b:a", "128k", "-ac", "2", "-ar", "44100",
             "-movflags", "+faststart", str(cikti)],
            check=True, capture_output=True, timeout=300)
        if cikti.stat().st_size <= EN_BUYUK_BAYT:
            return cikti
    raise ValueError("fragman 20 MB'ın altına indirilemedi")


def haber_fragmani(oyun: str | None, ayar: dict) -> Path | None:
    """Fragman haberi için hazır mp4; uygun ve YENİ bir fragman yoksa None (haber görselle gider).

    Dosyayı kullanan, işi bitince bulunduğu klasörü siler (bkz. temizle).
    """
    global _hazirlanan
    f_ayar = ayar.get("fragman", {}) or {}
    if not oyun or not f_ayar.get("aktif", True) or _hazirlanan >= CALISMA_BASINA:
        return None
    sinir = simdi() - timedelta(days=float(f_ayar.get("en_fazla_gun", 4)))
    klasor = None
    try:
        # Eski fragman yeni haberin altına konmasın diye sadece son günlerde yüklenenlere bakılır
        yeni = [f for k in steam_kimlikleri(oyun) for f in steam_fragmanlari(k) if f["tarih"] >= sinir]
        if not yeni:
            return None
        _hazirlanan += 1
        klasor = Path(tempfile.mkdtemp(prefix="newo_"))
        video = videoya_cevir(yeni[0]["adres"], klasor)
        log.info("Fragman hazır: %s (%s)", oyun, yeni[0]["ad"])
        return video
    except Exception as e:
        hata = getattr(e, "stderr", None)
        log.warning("Fragman hazırlanamadı (%s): %s", oyun, hata.decode(errors="replace")[-300:] if hata else e)
        if klasor:
            shutil.rmtree(klasor, ignore_errors=True)
        return None


def temizle(video: Path | None) -> None:
    if video:
        shutil.rmtree(video.parent, ignore_errors=True)
