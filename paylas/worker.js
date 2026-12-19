// Newo "✅ Paylaş" düğmesi — Cloudflare Worker
// Telegram'da düğmeye basılınca, o mesajdaki X taslağını (ve varsa görselini) Buffer ile X'te yayınlar.
//
// Bu dosyada şifre YOKTUR. Cloudflare'de "Secret" olarak eklenecekler:
//   TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, BUFFER_API_KEY
// Kurulumdan sonra bir kez  https://<worker-adresi>/kur  sayfasını açın.

const TASLAK = "X taslağı:";
const GORSEL_DUGMESI = "Görseli tam boy aç";

const islenen = new Set(); // aynı mesaja iki kez basılırsa ikinci kez paylaşılmasın
let kanalBellek = null;

const bekle = (sn) => new Promise((r) => setTimeout(r, sn * 1000));

async function telegram(env, metot, veri) {
  const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${metot}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(veri),
  });
  const s = await r.json();
  if (!s.ok) throw new Error(`Telegram: ${s.description}`);
  return s.result;
}

async function buffer(env, query, variables = {}) {
  const r = await fetch("https://api.buffer.com", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${env.BUFFER_API_KEY}` },
    body: JSON.stringify({ query, variables }),
  });
  let s = {};
  try { s = await r.json(); } catch { /* JSON olmayan hata sayfası */ }
  if (s.errors?.length) throw new Error(`Buffer: ${s.errors[0].message}`);
  if (!r.ok || !s.data) throw new Error(`Buffer: HTTP ${r.status}`);
  return s.data;
}

// Buffer'a bağlı X hesabını bulur
async function xKanali(env) {
  if (kanalBellek) return kanalBellek;
  const { account } = await buffer(env, "query { account { organizations { id } } }");
  for (const { id } of account.organizations) {
    const { channels } = await buffer(env,
      `query { channels(input: { organizationId: ${JSON.stringify(id)} }) { id service } }`);
    const x = channels.find((k) => k.service === "twitter");
    if (x) return (kanalBellek = { kanal: x.id, kurum: id });
  }
  throw new Error("Buffer hesabında bağlı bir X hesabı bulunamadı");
}

async function gorselYukle(env, adres, kurum) {
  const uzanti = (new URL(adres).pathname.match(/\.(jpe?g|png|webp|gif)$/i) || [".jpg"])[0];
  const r = await fetch("https://uploads.buffer.com/uploads/url", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${env.BUFFER_API_KEY}`,
      Prefer: "wait=20",
    },
    body: JSON.stringify({ url: adres, metadata: { name: `gorsel${uzanti}`, organizationId: kurum } }),
  });
  return yuklemeSonucu(env, r, kurum, "görsel");
}

async function yuklemeSonucu(env, r, kurum, tur) {
  let s = {};
  try { s = await r.json(); } catch { /* aşağıda hata verilir */ }
  if (!r.ok || !s.id) throw new Error(`${tur} yüklenemedi (${s.error || s.message || "HTTP " + r.status})`);
  for (let i = 0; s.status === "processing" && i < 3; i++) {
    await bekle(5);
    const { assets } = await buffer(env,
      `query { assets(input: { organizationId: ${JSON.stringify(kurum)}, ids: [${JSON.stringify(s.id)}] }) {
        edges { node { id status } } } }`);
    s.status = assets.edges[0]?.node.status ?? "failed";
  }
  if (s.status !== "ready") throw new Error(`${tur} hazırlanamadı`);
  return s.id;
}

// Fragmanı Telegram'dan alıp Buffer'a yükler (adreste bot anahtarı olduğu için adres değil dosya gönderilir)
async function videoYukle(env, dosyaKimligi, kurum) {
  const { file_path } = await telegram(env, "getFile", { file_id: dosyaKimligi });
  const d = await fetch(`https://api.telegram.org/file/bot${env.TELEGRAM_BOT_TOKEN}/${file_path}`);
  if (!d.ok) throw new Error(`video Telegram'dan alınamadı (HTTP ${d.status})`);
  const veri = await d.arrayBuffer();
  const r = await fetch("https://uploads.buffer.com/uploads", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.BUFFER_API_KEY}`,
      "Tus-Resumable": "1.0.0",
      "Content-Type": "application/offset+octet-stream",
      "Upload-Length": String(veri.byteLength),
      "Upload-Metadata": `filename ${btoa("fragman.mp4")},organizationId ${btoa(kurum)}`,
    },
    body: veri,
  });
  return yuklemeSonucu(env, r, kurum, "video");
}

async function xtePaylas(env, metin, gorsel, video) {
  const { kanal, kurum } = await xKanali(env);
  const ek = video ? `video: { id: ${JSON.stringify(await videoYukle(env, video, kurum))} }`
    : gorsel ? `image: { id: ${JSON.stringify(await gorselYukle(env, gorsel, kurum))} }` : "";
  const metinJson = JSON.stringify(metin);
  const ekler = ek ? `assets: [{ ${ek} }]` : "";
  let sonuc;
  try {
    sonuc = (await buffer(env, `mutation { createPost(input: {
        text: ${metinJson}, channelId: ${JSON.stringify(kanal)},
        schedulingType: automatic, mode: shareNow, aiAssisted: true ${ekler}
      }) {
        ... on PostActionSuccess { post { id } }
        ... on MutationError { message }
      } }`)).createPost;
  } catch (e) {
    // İstek yolda koptuysa gönderi çıkmış olabilir
    if (!/^Buffer: (?!HTTP [25])/.test(e.message)) e.belirsiz = true;
    throw e;
  }
  if (!sonuc.post) throw new Error(`Buffer: ${sonuc.message}`);

  // Buffer kabul etti; X'in gerçekten yayınlayıp yayınlamadığına bakılır
  for (let i = 0; i < 3; i++) {
    await bekle(4);
    let post;
    try {
      ({ post } = await buffer(env,
        `query { post(input: { id: ${JSON.stringify(sonuc.post.id)} }) { status error { message } } }`));
    } catch { continue; }
    if (post.status === "sent") return "yayinda";
    if (post.status === "error") throw new Error(`X kabul etmedi: ${post.error?.message || "sebep belirtilmedi"}`);
  }
  return "sirada";
}

function taslakBul(mesaj) {
  const tam = mesaj.caption ?? mesaj.text ?? "";
  const yer = tam.lastIndexOf(TASLAK);
  return yer < 0 ? "" : tam.slice(yer + TASLAK.length).trim();
}

async function dugmeyeBasildi(env, basis) {
  const mesaj = basis.message;
  const sohbet = String(mesaj?.chat?.id ?? "");
  if (sohbet !== String(env.TELEGRAM_CHAT_ID).trim() || basis.data !== "paylas") return;

  const kimlik = mesaj.message_id;
  const cevap = (text) =>
    telegram(env, "answerCallbackQuery", { callback_query_id: basis.id, text }).catch(() => {});
  if (islenen.has(kimlik)) return cevap("Bu gönderi zaten paylaşıldı ya da paylaşılıyor.");
  islenen.add(kimlik);

  const satirlar = mesaj.reply_markup?.inline_keyboard ?? [];
  const dugmeYaz = (text, data) =>
    telegram(env, "editMessageReplyMarkup", {
      chat_id: sohbet, message_id: kimlik,
      reply_markup: {
        inline_keyboard: satirlar.map((s) =>
          s.map((d) => (d.callback_data === "paylas" ? { text, callback_data: data } : d))),
      },
    });
  const yanitla = (text) =>
    telegram(env, "sendMessage", { chat_id: sohbet, text, reply_to_message_id: kimlik }).catch(() => {});

  try {
    await dugmeYaz("⏳ Paylaşılıyor…", "bekle");
  } catch (e) {
    // "not modified": bu mesaj için paylaşım zaten başlamış
    if (/not modified/i.test(e.message)) return cevap("Zaten paylaşılıyor.");
  }
  await cevap("Paylaşılıyor…");

  try {
    const metin = taslakBul(mesaj);
    if (!metin) throw new Error("mesajda X taslağı bulunamadı");
    const gorsel = satirlar.flat().find((d) => d.text === GORSEL_DUGMESI)?.url;
    const durum = await xtePaylas(env, metin, gorsel, mesaj.video?.file_id);
    await dugmeYaz(durum === "yayinda" ? "✅ X'te paylaşıldı" : "🕓 Buffer'a iletildi", "bitti").catch(() => {});
  } catch (e) {
    if (e.belirsiz) {
      await dugmeYaz("❔ X'i kontrol edin", "bitti").catch(() => {});
      await yanitla(`❔ Bağlantı koptu, gönderi çıkmış olabilir. Tekrar paylaşmadan önce X sayfanıza bakın.\n${e.message}`);
    } else {
      islenen.delete(kimlik);
      await dugmeYaz("🔁 Tekrar paylaş", "paylas").catch(() => {});
      await yanitla(`❌ Paylaşılamadı: ${e.message}`);
    }
  }
}

// Telegram'dan geldiğini kanıtlayan gizli kod; bot anahtarından üretilir, ayrıca girilmesi gerekmez
async function gizliKod(env) {
  const ozet = await crypto.subtle.digest("SHA-256", new TextEncoder().encode("newo:" + env.TELEGRAM_BOT_TOKEN));
  return [...new Uint8Array(ozet)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function kur(env, adres) {
  const satir = [];
  for (const ad of ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "BUFFER_API_KEY"])
    if (!env[ad]) satir.push(`❌ ${ad} eklenmemiş`);
  if (!satir.length) {
    try {
      kanalBellek = null;
      await xKanali(env);
      satir.push("✅ Buffer bağlantısı ve X hesabı bulundu");
      // Düğme ancak Buffer çalışıyorsa açılır; Newo düğmeyi bu kayda bakarak ekler
      await telegram(env, "setWebhook", {
        url: adres, secret_token: await gizliKod(env), allowed_updates: ["callback_query"], max_connections: 1,
      });
      satir.push("✅ Telegram düğmesi bağlandı", "", "Kurulum tamam. Yeni haberlerde ✅ Paylaş düğmesi çıkacak.");
    } catch (e) {
      satir.push(`❌ ${e.message}`);
    }
  }
  return new Response(satir.join("\n"), { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}

export default {
  async fetch(istek, env) {
    const url = new URL(istek.url);
    if (istek.method === "GET" && url.pathname === "/kur") return kur(env, `${url.origin}/telegram`);
    if (istek.method === "POST" && url.pathname === "/telegram") {
      if (istek.headers.get("X-Telegram-Bot-Api-Secret-Token") !== (await gizliKod(env)))
        return new Response("yasak", { status: 403 });
      const guncelleme = await istek.json();
      try {
        if (guncelleme.callback_query) await dugmeyeBasildi(env, guncelleme.callback_query);
      } catch (e) {
        console.error(e.message);
      }
      return new Response("tamam"); // hata olsa da 200: Telegram aynı basışı tekrar yollamasın
    }
    return new Response("Newo paylaşım servisi");
  },
};
