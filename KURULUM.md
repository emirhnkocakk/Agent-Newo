# Newo — Oyun Haber Ajanı · Kurulum Rehberi (Windows)

**Newo**, bilgisayarınızda ya da GitHub'da çalışan, Türkçe oyun haberleri sayfası için editör asistanlığı yapan bir yapay zekâ ajanıdır. Simgesi `simge\` klasöründedir (`newo_avatar.png` dosyasını Telegram botunuzun profil fotoğrafı yapabilirsiniz: BotFather → `/setuserpic`).

Newo şunları yapar:

- **Her saat** 12 oyun haber kaynağını ve SteamCharts'ı tarar. (Listede 13. kaynak olarak GameGPU da var ama site otomatik okumayı engellediği için kapalıdır.)
- Her yeni oyun haberini **Türkçe başlık, özet ve X taslağı** ile **anında Telegram'a** gönderir. Haber Steam'deki bir oyunla ilgiliyse oyunun resmî görseli de mesaja eklenir; bulunamazsa haber görselsiz gelir. Yeni fragman haberlerine, oyunun Steam'e son 4 günde yüklenmiş resmî fragmanı video olarak eklenir (en fazla 2 dk 18 sn, 720p). Mesajdaki **"𝕏'te aç"** butonuna dokununca X, metin dolu açılır. Gönder'e siz basarsınız, ücret yoktur. Gönderinin sonunda kaynağın adı yazar, örneğin (📰 PC Gamer).
- Steam'de normal dışı bir hareket olduğunda (ani oyuncu patlaması, listeye yeni giren oyun) anında haber verir.
- **09:00, 12:00 ve 20:30'da** o dönemin haberlerini **Word raporu** olarak e-postanıza gönderir.
- **İki günde bir 21:00'de** Telegram'a bir **etkileşim gönderisi** yollar: SteamCharts'ta popüler bir oyunun büyük görseli ve altında takipçilere soru ("Bu akşam ne oynuyorsunuz?" gibi; soru tipleri her seferinde değişir). **✅ Paylaş** düğmesi kuruluysa (10. bölüm) tek tıkla X'te yayınlanır.
- **Pazar 20:30** raporuna **haftanın en çok oynanan 5 Steam oyununu** ekler.
- **Her ayın 30'unda** (Şubat'ta ayın son günü) 20:30 raporuna **Streams Charts'tan son 30 günün en çok izlenen 10 Türk yayıncısını** ekler. Bu liste ayrıca X taslağıyla birlikte Telegram'a da gelir.
  > ⏸️ Bu özellik şu an **kapalı**: Streams Charts, Cloudflare bot korumasıyla otomatik okumayı engelliyor. Site engeli kaldırırsa `ayarlar.yaml` içinde `aylik_yayinci_raporu` altındaki `aktif: false` satırını `true` yapmanız yeterli.

Kurulum yaklaşık 20–30 dakika sürer. Adımları sırayla yapın.

---

## 1. Python'u kurun (bir kez)

1. https://www.python.org/downloads/ adresinden Python'un güncel sürümünü indirin.
2. Kurulumun ilk ekranında **"Add python.exe to PATH"** kutusunu **mutlaka işaretleyin**, sonra *Install Now* deyin.

## 2. Ajanı kurun — iki yol var, birini seçin

### Yol A: EXE olarak (önerilen, tek program dosyası)

1. Bu klasörü kalıcı bir yere koyun ve **`EXE_OLUSTUR.bat`** dosyasına çift tıklayın. Bu işlem sadece bir kez yapılır ve 3-5 dakika sürer.
2. İşlem bitince **`OyunHaberAjani_EXE`** klasörü açılır. Bundan sonra sadece bu klasörü kullanacaksınız. İsterseniz istediğiniz yere taşıyabilirsiniz, diğer dosyaları silebilirsiniz.
3. **`OyunHaberAjani.exe`** dosyasına çift tıklayın. İlk açılışta `.env` dosyası Not Defteri'nde açılır. 3, 4 ve 5. adımlara göre doldurup kaydedin, sonra programı tekrar açın.
4. Program açıldığında bir menü gelir. Telegram kimliği (4. adım), testler (6. adım) ve otomatik başlatma (7. adım) bu menüden yapılır, .bat dosyalarına gerek kalmaz.
5. Klasörde ayrıca `OyunHaberAjani_arkaplan.exe` göreceksiniz. Bu, pencere açmadan arka planda çalışan sürüm. Menüden "Otomatik başlatmayı AÇ" seçince otomatik olarak kullanılır, elle açmanız gerekmez.

> EXE kendi bilgisayarınızda üretildiği için Windows genellikle "bilinmeyen yayıncı" uyarısı vermez. Verirse **Ek bilgi → Yine de çalıştır** deyin. Nadiren Windows Defender bu tür programları yanlışlıkla şüpheli bulabilir. Böyle bir durumda `OyunHaberAjani_EXE` klasörünü Defender'da "dışlamalar" listesine ekleyebilirsiniz.

### Yol B: .bat dosyalarıyla


1. Bu klasörü kalıcı bir yere koyun, örneğin `Belgeler\OyunHaberAjani`.
2. **`1_kurulum.bat`** dosyasına çift tıklayın. Gerekli paketler kurulur, sonra `.env` dosyası Not Defteri'nde açılır.
3. `.env` dosyasını aşağıdaki 3, 4 ve 5. adımlara göre doldurup **kaydedin**.

## 3. Claude API anahtarı (haberleri Türkçeleştiren "beyin")

1. https://platform.claude.com adresinde hesap açın.
2. **Billing** bölümünden kredi yükleyin. Bu ajan ayda yaklaşık 1–3 dolar harcar, küçük bir yükleme aylarca yeter.
3. **API Keys → Create Key** ile bir anahtar oluşturun ve kopyalayın.
4. `.env` dosyasında `ANTHROPIC_API_KEY=` satırının sonuna yapıştırın.

## 4. Telegram botu

1. Telegram'da **@BotFather**'ı açın ve `/newbot` yazın.
2. Bota bir ad verin (ör. *Newo*), sonra sonu `bot` ile biten bir kullanıcı adı verin (ör. `newo_haber_bot`).
3. BotFather size bir **token** verir (`123456789:AA...` gibi). Bunu `.env` dosyasında `TELEGRAM_BOT_TOKEN=` satırına yapıştırıp kaydedin.
4. BotFather'ın verdiği linkten **kendi botunuzu açın ve `/start` yazın.**
5. **`2_telegram_kimlik_bul.bat`** dosyasına çift tıklayın. Ekranda çıkan `TELEGRAM_CHAT_ID=...` satırındaki sayıyı `.env` dosyasına yapıştırın.

## 5. Gmail uygulama şifresi (raporları göndermek için)

Ajan, normal Gmail şifrenizi değil, sadece bu iş için üretilen 16 haneli bir **uygulama şifresi** kullanır.

1. Google hesabınızda **2 Adımlı Doğrulama** açık olmalı: Google Hesabı → Güvenlik.
2. https://myaccount.google.com/apppasswords adresine gidin.
3. Bir ad yazın (ör. *Newo*) ve **Oluştur**'a basın.
4. Çıkan 16 haneli şifreyi `.env` dosyasında `GMAIL_UYGULAMA_SIFRESI=` satırına yazın. Boşluklar sorun olmaz.
5. `GMAIL_ADRESI=` satırına Gmail adresinizi yazın. Rapor başka bir adrese gidecekse onu `RAPOR_ALICI=` satırına yazın.

## 6. Test edin

**`3_test.bat`** dosyasına çift tıklayın. Dört şey denenir:

| Test | Başarılıysa |
|---|---|
| Kaynaklar | Her kaynağın yanında ✅ ve birkaç başlık görünür |
| Claude | 2 örnek haberin Türkçe başlığı, özeti ve tweet'i yazılır |
| Telegram | Telefonunuza bir deneme mesajı gelir |
| E-posta | Gelen kutunuza boş bir örnek rapor gelir |

⚠️ veya ❌ görürseniz **penceredeki yazının tamamını kopyalayıp Claude'a gönderin**, birlikte düzeltelim. Özellikle IGN Türkiye, Metacritic ve OpenCritic sayfalarının yapısını ilk testte kontrol etmemiz gerekiyor. IGN Türkiye seyrek haber yayımlar. Son 3 günde haber yoksa ⚠️ görmeniz normaldir.

## 7. Çalıştırın

- **Denemek için:** `4_baslat.bat`. Siyah bir pencere açılır, ajan siz pencereyi kapatana kadar çalışır, ne yaptığını ekrana yazar.
- **Kalıcı kullanım için:** `5_otomatik_baslatmayi_ac.bat`. Ajan her bilgisayar açılışında pencere olmadan arka planda başlar.
- Durdurmak için: `6_otomatik_baslatmayi_kapat.bat`.

> **İlk tarama hakkında:** Ajan ilk çalıştığında sitelerdeki mevcut haberleri "görüldü" olarak kaydeder ve **göndermez**. Aksi halde Telegram'a bir anda yüzlerce mesaj düşerdi. İlk haberler bir sonraki saatlik taramada, yeni bir haber çıktığında gelmeye başlar.

## 8. Bilgisayarın uykuya geçmemesi

Ajan sadece bilgisayar açıkken çalışır. Ayarlar → Sistem → **Güç** bölümünde "Uyku" süresini **Hiçbir zaman** yapın (ekranın kapanması sorun değil).
Bilgisayar bir rapor saatinde kapalıysa ve sonraki 3 saat içinde açılırsa, o rapor gecikmeli gönderilir. Rapor adı yine planlanan saate göre olur (09:00 raporu 11:30'da gitse de "Sabah" raporudur). E-posta gönderilemezse (ör. internet kısa süre gitti) Newo bu 3 saat içinde 15 dakikada bir tekrar dener. Daha geç açılırsa haberler bir sonraki rapora eklenir, hiçbiri kaybolmaz. Newo'yu ilk kurduğunuz gün, kurulumdan önceki rapor saatleri için boş rapor gönderilmez.

> Bilgisayarı açık bırakmak istemiyorsanız aşağıdaki **9. bölümle** Newo'yu ücretsiz olarak GitHub'da çalıştırabilirsiniz.

## 9. GitHub ile 7/24 çalıştırma (bilgisayar kapalıyken de)

Newo, GitHub'ın ücretsiz sunucularında **her 30 dakikada bir** kısa bir tur atar. Kaynakları yaklaşık saatte bir tarar, zamanı gelen raporu gönderir ve kapanır. Bilgisayarınızın açık olması gerekmez. Tek masraf Claude API'dir (ayda ~1–3 $).

**Bilmeniz gerekenler**
- Depo **herkese açık (Public)** olacak. Böylece GitHub dakika sınırı olmadan ücretsiz çalışır. Kodu herkes görebilir ama **şifreleriniz görünmez**: hepsi GitHub'ın şifreli "Secrets" bölümünde durur, `.env` dosyası asla yüklenmez.
- GitHub zamanlanmış görevleri yoğun saatlerde 5–30 dakika geciktirebilir, çok nadiren bir turu atlayabilir. Haber kaybolmaz, biraz geç gelir. Raporlar da birkaç dakika gecikebilir.
- Haber siteleri GitHub sunucularını ev bağlantınızdan farklı görür. Kurulumdan sonra bir kez kaynak testi yapın (aşağıda 5. adım).

**Kurulum (bir kez, ~20 dakika)**

1. **GitHub hesabı:** https://github.com adresinden ücretsiz hesap açın.
2. **Boş depo oluşturun:** Sağ üstte **+ → New repository**.
   - *Repository name:* `newo`
   - **Public** seçin.
   - README, .gitignore, license **eklemeyin** (depo boş kalmalı).
   - **Create repository** deyin ve sayfada görünen `https://github.com/kullaniciadi/newo.git` adresini kopyalayın.
3. **Newo'yu yükleyin:** Bu klasördeki **`GITHUB_YUKLE.bat`** dosyasına çift tıklayın, adresi yapıştırıp Enter'a basın. İlk seferde tarayıcıda GitHub girişi açılır, onaylayın. (`.env` ve EXE klasörü yüklenmez. Bat dosyası bunu ayrıca kontrol eder.)
4. **Şifreleri ekleyin:** GitHub'da depoyu açın → **Settings → Secrets and variables → Actions → New repository secret**. Aşağıdaki her biri için ayrı bir secret ekleyin. **Name** kutusuna adı aynen yazın, **Secret** kutusuna `.env` dosyanızdaki değeri yapıştırın:

   | Name | Değer |
   |---|---|
   | `ANTHROPIC_API_KEY` | Claude API anahtarı |
   | `TELEGRAM_BOT_TOKEN` | Bot token'ı |
   | `TELEGRAM_CHAT_ID` | Sohbet kimliği |
   | `GMAIL_ADRESI` | Gmail adresi |
   | `GMAIL_UYGULAMA_SIFRESI` | 16 haneli uygulama şifresi |
   | `RAPOR_ALICI` | (İsteğe bağlı) Raporun gideceği başka adres |

   Claude API anahtarını henüz almadıysanız onu sonra ekleyebilirsiniz. O zamana kadar Newo 6 saatte bir "anahtar tanımlı değil" uyarısı gönderir ve haber işlemez.
5. **Test edin** (Newo'yu GitHub'da elle bir kez çalıştırmak):
   1. Deponuzun sayfasında, üstteki sekmelerden (**Code · Issues · Pull requests · Actions** …) **Actions**'a tıklayın.
   2. Sarı/yeşil bir uyarı ve **"I understand my workflows, go ahead and enable them"** düğmesi görürseniz ona tıklayın. Görmezseniz bu adımı atlayın.
   3. Sol taraftaki listede **Newo**'ya tıklayın.
   4. Sağda, listenin üstünde gri **Run workflow ▾** düğmesine tıklayın. Küçük bir pencere açılır.
   5. **"Ne yapılsın?"** kutusundan bir komut seçin (önce `test-telegram`) ve penceredeki yeşil **Run workflow** düğmesine basın.
   6. Birkaç saniye içinde listede yeni bir satır belirir. 🟡 çalışıyor, ✅ bitti, ❌ hata demektir. 1–2 dakika sürer.
   7. Çıktıyı görmek için o satıra tıklayın → **newo** kutusuna tıklayın → **Newo** adımının yanındaki oka tıklayıp açın.

   Sırayla şunları deneyin:
   - `test-telegram`: Telefonunuza "Merhaba, ben Newo!" gelmeli.
   - `test-kaynaklar`: 7. adımdaki çıktıda her kaynağın yanında ✅ görmelisiniz. ❌ varsa o çıktıyı Claude'a gönderin.
   - `test-eposta`: Gelen kutunuza örnek rapor gelmeli.
   - `test-etkilesim`: Telegram'a görselli bir örnek soru gönderisi gelmeli (sayılmaz, asıl takvim bozulmaz).
   - `test-fragman`: Telegram'a popüler bir oyunun fragmanı video olarak gelmeli.

   Bu testler sadece kontrol içindir. Newo'nun 30 dakikada bir kendiliğinden çalışması için bir şey yapmanız gerekmez, o kendiliğinden başlar.
6. **Bilgisayardaki Newo'yu kapatın:** `OyunHaberAjani.exe` menüsünden **5. Otomatik başlatmayı KAPAT**. Yoksa iki Newo aynı haberleri iki kez gönderir.

Bundan sonra hiçbir şey yapmanız gerekmez. İlk turda sitelerdeki mevcut haberler "görüldü" olarak kaydedilir, yeni haberler sonraki turlarda gelmeye başlar.

**Sonradan**
- **Ayar değiştirmek:** `ayarlar.yaml` dosyasını düzenleyip `GITHUB_YUKLE.bat`'ı tekrar çalıştırın. Ya da GitHub'da dosyayı açıp ✏️ ile düzenleyin.
- **Ne yaptığını görmek:** Actions sekmesinde her turun kaydı durur.
- **Raporların gönderim yolu:** `ayarlar.yaml` içindeki `rapor_gonderimi` (`eposta`, `telegram` ya da `ikisi`). Varsayılan `ikisi`: rapor hem e-postayla hem Telegram'a Word dosyası olarak gelir, biri çalışmazsa diğeriyle yine ulaşır.
- **Newo'nun hafızası** (hangi haberleri gördüğü) depoda `newo-veri` adlı ayrı bir dalda saklanır. Bu dalı silmeyin. Silerseniz Newo sıfırdan başlar.
- **Durdurmak:** Actions → Newo → sağ üstte **⋯ → Disable workflow**.
- GitHub, 60 gün boyunca hiçbir hareket olmayan depolarda zamanlanmış görevleri kapatabilir. Newo her turda hafızasını kaydettiği için bu normalde olmaz. Olursa GitHub e-posta gönderir, Actions sekmesinden tekrar **Enable** demeniz yeter.

---

## 10. Tek tıkla X'te paylaşma (isteğe bağlı)

Kurunca Telegram'daki her haberin altında **✅ Paylaş** düğmesi çıkar. Basınca gönderi, metni ve varsa görseliyle X'te yayınlanır. Haber X'e Buffer üzerinden gider; düğmeyi Cloudflare'deki küçük bir servis dinler (`paylas\worker.js`).

1. **Buffer anahtarı:** buffer.com'da X hesabınızı bağlayın. **Settings → API** bölümünde anahtar oluşturun. İzinler: `posts:read`, `posts:write`, `account:read`, `assets:read`, `assets:write`.
2. **Cloudflare servisi:** dash.cloudflare.com'da ücretsiz hesap açın. **Workers** bölümünde `newo-paylas` adlı yeni bir Worker oluşturup yayınlayın. **Edit code** deyin, içindeki her şeyi silip `paylas\worker.js` dosyasının tamamını yapıştırın ve **Deploy** deyin.
3. **Gizli bilgiler:** Worker'ın **Settings → Variables and Secrets** bölümüne tür olarak **Secret** seçip üç kayıt ekleyin ve yayınlayın: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `BUFFER_API_KEY`.
4. **Bağlayın:** Tarayıcıda Worker adresinizin sonuna `/kur` ekleyip açın. Sayfada "Kurulum tamam" yazmalı.
5. `GITHUB_YUKLE.bat` ile Newo'yu güncelleyin. Düğme yeni gelen haberlerde çıkar.

`paylas\worker.js` dosyası değişirse yeni halini Cloudflare'de **Edit code** ekranına tekrar yapıştırıp **Deploy** deyin. `GITHUB_YUKLE.bat` bu dosyayı Cloudflare'e göndermez.

Düğme kurulunca `2_telegram_kimlik_bul.bat` çalışmaz (Telegram aynı anda ikisine izin vermez). Bot anahtarını değiştirirseniz Cloudflare'deki kaydı da güncelleyip `/kur` sayfasını yeniden açın.

---

## Ayarları değiştirmek

`ayarlar.yaml` dosyasını Not Defteri ile açın. Ajanı yeniden başlatmanız gerekmez, değişiklikler bir sonraki turda geçerli olur. Değiştirebilecekleriniz:

- Tarama sıklığı ve rapor saatleri
- Raporların gönderim yolu: e-posta, Telegram ya da ikisi (`rapor_gonderimi`)
- Aylık yayıncı listesinin günü ve kaç yayıncı olacağı (`aylik_yayinci_raporu`)
- Steam uyarı eşikleri (yüzde artış ve en az oyuncu sayısı)
- X taslaklarının üslubu (`tweet_uslubu`)
- Fragman videoları (`fragman`): açık/kapalı ve fragmanın en fazla kaç günlük olacağı
- Etkileşim gönderisi (`etkilesim`): açık/kapalı, kaç günde bir, saat, üslup ve seçilmesin istediğiniz oyunlar (`haric`)
- Kaynak eklemek ya da çıkarmak (`kaynaklar` listesi). Bir kaynağı geçici olarak kapatmak için altına `aktif: false` satırını ekleyin.
- Model: taslakları beğenmezseniz `claude-haiku-5-5` yerine `claude-sonnet-5-5` yazın. Daha kaliteli yazar ama yaklaşık 5–10 kat pahalıdır.

## Klasörler

| Klasör / dosya | İçerik |
|---|---|
| `raporlar\` | Gönderilen tüm Word raporlarının kopyası |
| `gunluk\ajan.log` | Ajanın yaptığı her şeyin kaydı (sorun olursa buraya bakın) |
| `veri\ajan.db` | Görülen haberlerin kaydı. Silerseniz ajan sıfırdan başlar |
| `.env` | Şifreleriniz. **Kimseyle paylaşmayın** |

## Sık karşılaşılan sorunlar

- **Telegram'a "Newo uyarısı" geldi, bir kaynak okunamıyor:** Site yapısını değiştirmiş ya da geçici olarak erişilemiyor olabilir. Günlük dosyasındaki ilgili satırı Claude'a gönderin.
- **"Claude API'ye ulaşılamadı":** Kredi bitmiş olabilir. platform.claude.com → Billing bölümüne bakın.
- **E-posta gitmiyor ("Username and Password not accepted"):** Uygulama şifresi hatalı ya da 2 Adımlı Doğrulama kapalı.
