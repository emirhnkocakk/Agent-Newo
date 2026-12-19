<div align="center">

<img src="simge/newo.png" alt="Newo" width="140">

# Newo

**Türkçe oyun haberleri için yapay zekâ destekli editör asistanı**

Haberi bulur, Türkçeleştirir, görselini ekler. Paylaşma kararı sende.

</div>

---

## Ne yapar?

- 📰 **Haber toplar:** IGN Türkiye, Atarita, Tourens, Webtekno, PC Gamer, GameSpot, GamesRadar, Dexerto, Metacritic ve OpenCritic'teki yeni haberleri tarar.
- 🇹🇷 **Türkçeleştirir:** Claude ile başlık, kısa özet ve X gönderisi taslağı yazar. Aynı haberin kopyalarını, rehber ve alışveriş yazılarını ayıklar.
- 🖼️ **Görsel ve fragman ekler:** Haberin konusu olan oyunun Steam'deki resmî görselini, yeni fragman haberlerinde de videosunu bulur.
- 📈 **Steam'i izler:** Oyuncu sayısı bir anda fırlayan ya da listeye yeni giren oyunları haber verir.
- 💬 **Soru hazırlar:** İki günde bir, takipçiler için görselli kısa bir soru yazar.
- 📄 **Rapor çıkarır:** Günün haberlerini 09:00, 12:00 ve 20:30'da Word dosyası olarak gönderir.

## Nasıl çalışır?

```mermaid
flowchart LR
    A[Haber siteleri<br>ve SteamCharts] --> B[Newo<br>GitHub Actions]
    B <--> C[Claude]
    B --> D[Telegram]
    D -- "✅ Paylaş" --> E[Cloudflare Worker]
    E --> F[Buffer] --> G[X]
```

Taslaklar Telegram'a gelir. **✅ Paylaş** düğmesine basılmadan X'te hiçbir şey yayınlanmaz.

## Kurulum

Adım adım anlatım: **[KURULUM.md](KURULUM.md)**

Gerekenler:

| Servis | Ne için | Zorunlu mu? |
|---|---|---|
| Claude API anahtarı | Çeviri, özet ve taslaklar | Evet |
| Telegram botu | Haberlerin geldiği yer | Evet |
| Gmail uygulama şifresi | Raporları e-postayla almak | Hayır |
| Cloudflare ve Buffer hesabı | Tek tıkla X'te paylaşmak | Hayır |

Kaynaklar, rapor saatleri ve yazı üslubu [`ayarlar.yaml`](ayarlar.yaml) dosyasından değiştirilir.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `ajan.py` | Ana program: tarama, zamanlama ve komutlar |
| `kaynaklar.py` | Haber sitelerini okur |
| `yapay_zeka.py` | Claude'a verilen talimatlar |
| `gorsel.py`, `fragman.py` | Steam görseli ve fragmanı |
| `etkilesim.py` | Takipçilere soru gönderisi |
| `steam.py` | Steam oyuncu sayıları |
| `telegram_bot.py` | Telegram mesajları |
| `rapor.py` | Word raporu ve e-posta |
| `paylas/worker.js` | ✅ Paylaş düğmesinin servisi |

## Gizlilik ve haklar

- Şifreler ve anahtarlar bu depoda **bulunmaz**. GitHub ve Cloudflare'in gizli kayıtlarında tutulur.
- Haber gönderilerinin sonunda kaynağın adı yer alır.
- Oyun adları, görselleri ve fragmanları kendi sahiplerine aittir. Bu proje adı geçen site ve şirketlerle bağlantılı değildir.
