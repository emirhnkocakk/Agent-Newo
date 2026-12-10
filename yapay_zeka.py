"""Claude ile: oyun haberi mi? Türkçe başlık + özet + X taslağı, ve tekrar eden haber tespiti."""
from __future__ import annotations

import json
import re

from ortak import gizli, log

SISTEM = """Senin adın Newo. Bilgisayarda yerel olarak çalışan, antenli ve dört ayaklı minik bir \
yapay zekâ ajanısın. Adın sorulursa ya da kendini tanıtman gerekirse "Newo" de. \
Görevin: bir Türk oyun haberleri sayfasının editör asistanlığı. Sana farklı sitelerden \
(çoğu İngilizce) yeni haberler gelecek. Her haber için şunları yap:

1. "oyun_haberi": Haber video oyunları, oyun sektörü (stüdyolar, yayıncılar, işten çıkarmalar, satışlar), \
oyun platformları/konsolları, oyun donanımı (ekran kartı, işlemci, oyun aksesuarı), e-spor, oyun \
indirimleri, oyun incelemeleri/puanları veya oyunlardan uyarlanan dizi/filmlerle ilgiliyse true. \
Oyunla ilgisi olmayan film, dizi, çizgi roman, genel teknoloji, magazin veya spor haberiyse false.
2. "baslik": Doğal, akıcı bir Türkçe haber başlığı (en fazla 110 karakter). Birebir çeviri değil, \
Türk okuru için yazılmış başlık. Oyun, şirket ve ürün adlarını çevirme.
3. "ozet": 2-3 cümlelik Türkçe özet. SADECE verilen metindeki bilgileri kullan, bilgi uydurma. \
Metin çok kısaysa başlıktan çıkarılabilecek kadarını yaz.
4. "tweet": Aşağıdaki üsluba uygun Türkçe X gönderisi. En fazla 240 karakter. Link EKLEME \
(link otomatik eklenecek).
5. "tekrar_id": Bu haber, "SON HABERLER" listesindeki ya da bu gruptaki daha önceki bir haberle \
AYNI olayı anlatıyorsa onun id'si; değilse null. Aynı oyunla ilgili farklı gelişmeler tekrar değildir.

oyun_haberi false ise baslik/ozet/tweet için boş metin ("") yazabilirsin.

X ÜSLUBU:
{uslup}

ÇIKTI: Sadece geçerli JSON döndür, başka hiçbir şey yazma:
{{"sonuclar": [{{"id": 1, "oyun_haberi": true, "baslik": "...", "ozet": "...", "tweet": "...", "tekrar_id": null}}]}}"""


# Claude'un yanıtı bu şemaya uymak ZORUNDA (structured outputs): bozuk/yarım JSON gelmez.
SEMA = {
    "type": "object",
    "properties": {
        "sonuclar": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "oyun_haberi": {"type": "boolean"},
                    "baslik": {"type": "string"},
                    "ozet": {"type": "string"},
                    "tweet": {"type": "string"},
                    "tekrar_id": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
                },
                "required": ["id", "oyun_haberi", "baslik", "ozet", "tweet", "tekrar_id"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["sonuclar"],
    "additionalProperties": False,
}


class YapayZekaHatasi(Exception):
    """Bağlantı, kredi ya da anahtar sorunu: haberin kendisiyle ilgili değil."""


class YanitCozulemedi(YapayZekaHatasi):
    """Claude yanıt verdi ama JSON çözülemedi: bu haber grubuna özgü sorun."""


def _istemci():
    anahtar = gizli("ANTHROPIC_API_KEY")
    if not anahtar:
        raise YapayZekaHatasi(".env dosyasında ANTHROPIC_API_KEY boş")
    import anthropic
    return anthropic.Anthropic(api_key=anahtar, max_retries=3, timeout=120)


def json_coz(metin: str) -> list[dict]:
    metin = metin.strip()
    metin = re.sub(r"^```(?:json)?\s*|\s*```$", "", metin)
    bas, son = metin.find("{"), metin.rfind("}")
    if bas == -1 or son == -1:
        raise ValueError("Yanıtta JSON yok")
    veri = json.loads(metin[bas:son + 1])
    sonuclar = veri.get("sonuclar")
    if not isinstance(sonuclar, list):
        raise ValueError("JSON'da 'sonuclar' listesi yok")
    return sonuclar


def grup_isle(haberler: list[dict], son_haberler: list[dict], model: str, uslup: str) -> dict[int, dict]:
    """haberler: [{id, kaynak, baslik, metin}], son_haberler: [{id, baslik}] → {id: sonuç}"""
    istemci = _istemci()
    son = "\n".join(f"[{h['id']}] {h['baslik']}" for h in son_haberler) or "(yok)"
    yeni = "\n\n".join(
        f"### id={h['id']} | kaynak: {h['kaynak']}\nBaşlık: {h['baslik']}\nMetin: {h['metin'] or '(metin alınamadı)'}"
        for h in haberler)
    icerik = f"SON HABERLER (son 48 saat, tekrar kontrolü için):\n{son}\n\nYENİ HABERLER:\n\n{yeni}"

    son_hata: Exception | None = None
    for deneme in range(2):
        try:
            yanit = istemci.messages.create(
                model=model,
                # Haiku 5.5 yanıttan önce "düşünür" ve bu da max_tokens'tan yer; düşük efor +
                # geniş sınır ile 8 haberlik yanıt yarıda kesilmez.
                max_tokens=16000,
                output_config={"effort": "low",
                               "format": {"type": "json_schema", "schema": SEMA}},
                system=SISTEM.format(uslup=uslup.strip()),
                messages=[{"role": "user", "content": icerik}],
            )
            if yanit.stop_reason == "max_tokens":
                raise ValueError("Yanıt uzunluk sınırına takılıp yarıda kesildi")
            metin = "".join(b.text for b in yanit.content if getattr(b, "type", "") == "text")
            sonuclar = json_coz(metin)
            return {int(s["id"]): s for s in sonuclar if "id" in s}
        except (ValueError, json.JSONDecodeError, KeyError) as e:
            son_hata = e
            log.warning("Yapay zekâ yanıtı çözülemedi (deneme %d): %s", deneme + 1, e)
        except Exception as e:  # ağ / kredi / anahtar hataları
            raise YapayZekaHatasi(str(e)) from e
    raise YanitCozulemedi(f"Yanıt çözülemedi: {son_hata}")


# ---------------------------------------------------------------- etkileşim (soru) gönderisi

ETKILESIM_SISTEM = """Senin adın Newo. Bir Türk oyun haberleri X sayfası için takipçilerle etkileşim \
gönderisi yazıyorsun. Gönderinin altına bir oyunun görseli eklenecek; oyunun adı aşağıda verilecek.

Görevin: Takipçilerin yorum yazmak isteyeceği TEK bir soru içeren kısa bir Türkçe X gönderisi yaz.
- Soru tiplerini çeşitlendir. Örnek tipler: bu akşam / hafta sonu ne oynandığı; görseldeki oyunla \
ilgili deneyim veya puan; nostalji (ilk oyun, çocukluk oyunu); ikilem ("A mı B mi?"); en sevilen / \
en sinir bozucu şey; beklenen oyunlar; oyun alışkanlıkları (gece mi gündüz mü, tek mi arkadaşla mı).
- "ÖNCEKİ SORULAR" listesindeki sorulara benzeyen bir soru YAZMA, farklı bir tip seç.
- Soru görseldeki oyunla ilgili olabilir ya da genel olabilir; genelse görsel sadece süs olarak kalır.
- EĞLENCELİ yaz: esprili, biraz muzip, oyuncuların kendini bulacağı bir ton. Oyuncu kültüründen espriler, küçük abartılar, tatlı bir iğneleme ya da itiraf ettiren sorular kullanabilirsin ("Dürüst olun…", "Herkesin bir … anısı vardır", "Bunu yapan tek ben miyim?" gibi). Türk internet dilinde doğal dursun, zorlama ve cringe olmasın, kimseyle dalga geçme.
- Kısa olsun (en fazla 200 karakter). 1-2 emoji kullanabilirsin.
- En fazla 1 hashtag. Link ekleme. Siyaset, din, kumar, kışkırtıcı konular yok.

Ek üslup notları:
{uslup}"""

ETKILESIM_SEMA = {
    "type": "object",
    "properties": {"tweet": {"type": "string"}},
    "required": ["tweet"],
    "additionalProperties": False,
}


def etkilesim_sorusu(oyun: str, onceki: list[str], model: str, uslup: str) -> str:
    """Görseli eklenecek oyunun adını alır, X'e uygun tek soruluk gönderi metni döndürür."""
    istemci = _istemci()
    gecmis = "\n".join(f"- {s}" for s in onceki) or "(yok)"
    icerik = f"GÖRSELDEKİ OYUN: {oyun}\n\nÖNCEKİ SORULAR:\n{gecmis}"
    try:
        yanit = istemci.messages.create(
            model=model,
            max_tokens=4000,
            output_config={"effort": "low",
                           "format": {"type": "json_schema", "schema": ETKILESIM_SEMA}},
            system=ETKILESIM_SISTEM.format(uslup=uslup.strip()),
            messages=[{"role": "user", "content": icerik}],
        )
    except Exception as e:
        raise YapayZekaHatasi(str(e)) from e
    metin = "".join(b.text for b in yanit.content if getattr(b, "type", "") == "text")
    try:
        tweet = json.loads(metin)["tweet"].strip()
    except (ValueError, KeyError, TypeError) as e:
        raise YanitCozulemedi(f"Etkileşim yanıtı çözülemedi: {e}") from e
    if not tweet:
        raise YanitCozulemedi("Etkileşim yanıtı boş")
    return tweet
