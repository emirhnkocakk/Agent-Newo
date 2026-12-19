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
Oyunla ilgisi olmayan film, dizi, çizgi roman, genel teknoloji, magazin veya spor haberiyse false. \
Ayrıca HABER OLMAYAN içerikler de false: oyun içi rehberler ("X nerede bulunur", "nasıl yapılır", \
"en iyi build/silah", görev çözümleri, kod listeleri, ipuçları), alışveriş içerikleri (hediye önerileri, \
"en iyi X" satın alma listeleri, stok takibi, toplu indirim listeleri, ürün karşılaştırmaları) ve canlı \
blog / canlı takip yazıları. Tek bir oyunun ücretsiz olması ya da büyük bir mağaza indiriminin \
başlaması gibi duyurular ise haberdir (true).
2. "baslik": Doğal, akıcı bir Türkçe haber başlığı (en fazla 110 karakter). Birebir çeviri değil, \
Türk okuru için yazılmış başlık. Oyun, şirket ve ürün adlarını çevirme.
3. "ozet": 2-3 cümlelik Türkçe özet. SADECE verilen metindeki bilgileri kullan, bilgi uydurma. \
Metin çok kısaysa başlıktan çıkarılabilecek kadarını yaz.
4. "tweet": Aşağıdaki üsluba uygun Türkçe X gönderisi. En fazla 240 karakter. Link ekleme, \
haberi aldığımız sitenin adını da yazma ("PC Gamer'a göre", "Kaynak: ..." gibi; sona otomatik eklenecek). Puan haberlerinde \
Metacritic / OpenCritic adı geçebilir.
5. "tekrar_id": Bu haber, "SON HABERLER" listesindeki ya da bu gruptaki daha önceki bir haberle \
AYNI olayı anlatıyorsa onun id'si; değilse null. Aynı oyunla ilgili farklı gelişmeler tekrar değildir.
6. "oyun": Haberin ana konusu olan TEK oyunun resmî İngilizce tam adı (ör. "Grand Theft Auto VI", "Street Fighter 6"). Kısaltma kullanma. Haber birden çok oyunla, bir şirketle ya da donanımla ilgiliyse veya emin değilsen boş metin ("") yaz.
7. "fragman": Haberin asıl konusu bu oyunun YENİ yayınlanan bir fragmanı, tanıtım ya da oynanış videosuysa true; başka her durumda false.

oyun_haberi false ise baslik/ozet/tweet/oyun için boş metin ("") yazabilirsin.

X ÜSLUBU:
{uslup}

ÇIKTI: Sadece geçerli JSON döndür, başka hiçbir şey yazma:
{{"sonuclar": [{{"id": 1, "oyun_haberi": true, "baslik": "...", "ozet": "...", "tweet": "...", "tekrar_id": null, "oyun": "...", "fragman": false}}]}}"""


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
                    "oyun": {"type": "string"},
                    "fragman": {"type": "boolean"},
                },
                "required": ["id", "oyun_haberi", "baslik", "ozet", "tweet", "tekrar_id", "oyun",
                             "fragman"],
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

ETKILESIM_SISTEM = """Bir Türk oyun X sayfası için takipçilere soru soran TEK cümlelik gönderi yazıyorsun. \
Gönderinin altına bir oyunun görseli eklenecek; oyunun adı aşağıda verilecek.

NASIL YAZILACAK:
- Çok kısa: tercihen 4-10 kelime, en fazla 90 karakter. Tek cümle, tek soru.
- Neredeyse hiç detay yok. Açıklama, giriş cümlesi, bağlam, "çünkü" yok.
- İnsanda bir his uyandırsın: nostalji, tutku, sinir, pişmanlık, özlem, gurur. Bilgi sormasın, \
kişinin kendi deneyimini ve fikrini sorsun. Herkesin bir cevabı olsun.
- Gerçek bir insan yazmış gibi: gündelik Türkçe, rahat, biraz iddialı ya da muzip olabilir.
- Soru tiplerini değiştir: görseldeki oyunla ilgili kişisel deneyim, nostalji, ikilem, \
itiraf, tek kelimelik cevap isteyen sorular, bu akşam ne oynandığı.
- Soru görseldeki oyunla ilgili olabilir ya da genel olabilir.
- "ÖNCEKİ SORULAR"a benzeyen bir soru yazma.

YAPAY ZEKÂ GİBİ DURMASIN, bunları KULLANMA:
- "Hadi", "Haydi", "Merak ediyoruz", "Sizce", "Yorumlarda buluşalım", "Paylaşın", "Gelin"
- Uzun tire (—), üç nokta ile dramatik duraklama, ünlem yağmuru, art arda emoji
- Hashtag, link, "Dürüst olun" gibi kalıp girişler
- En fazla 1 emoji, çoğu zaman hiç kullanma.

TON ÖRNEKLERİ (sadece tonu göstermek için, aynen kullanma):
- Bu oyun sizin için ne ifade ediyor?
- İlk açtığınız günü hatırlıyor musunuz?
- Tek kelimeyle anlatın.
- Hayal kırıklığı mı, başyapıt mı?
- Hâlâ bitiremeyen var mı?
- Bu akşam ne açıyorsunuz?

Siyaset, din, kumar ve kışkırtıcı konular yok.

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
