// Basit mod — 🛍️ Ürün videosu (Pro: UGC). Aynı uç noktalar: /api/ugc/* + ilk kare için /api/basit/teklif.
import { K, secKartlar, simgeKutu, ornekliKutu, gorselSec, sonucCiz, isiBekle, prodaGec, alanDoldur, fiyatYazi,
  konusmaSuresi, dugmeSatiri, proDugme } from "./basit_c_ortak.js";

const U = { sec: null, basit: null, sesler: null, adaylar: [], kare: null, fiyat: null, sesFiltre: "hepsi", sesSayi: 12 };
let FOTO, AD, ACIK, KONU, SENARYO, KARE_KENDI;

const KISI_AI = [
  { id: "ai:genc-kadin", ad: "Genç bir kadın", simge: "👩", en: "A friendly young woman in her twenties" },
  { id: "ai:genc-erkek", ad: "Genç bir erkek", simge: "👨", en: "A friendly young man in his twenties" },
  { id: "ai:orta-kadin", ad: "Orta yaşlı kadın", simge: "👩‍🦱", en: "A warm woman in her forties" },
  { id: "ai:orta-erkek", ad: "Orta yaşlı erkek", simge: "🧔", en: "A relaxed man in his forties with a short beard" },
  { id: "ai:yasli", ad: "Tatlı bir teyze", simge: "👵", en: "A cheerful grandmother in her sixties" },
  { id: "ai:", ad: "Yapay zekâ seçsin", simge: "🎲", en: "A natural-looking, relatable person" },
];
const FORMAT = {   // her biçim: örnek konuşma + ilk karedeki hareket (ugc.py SABLONLAR ile aynı fikir)
  inceleme: { simge: "⭐", soz: "“Bunu bir haftadır kullanıyorum, dürüst olayım…”", kare: "holding the product up next to their face toward the camera, mid-sentence, natural smile" },
  kutu: { simge: "📦", soz: "“Sonunda geldi! Hemen açıyorum… Vay!”", kare: "opening a package and revealing the product, excited surprised expression" },
  tavsiye: { simge: "🤝", soz: "“Bak sana bir şey söyleyeceğim…”", kare: "talking casually to the camera like a friend, holding the product at chest height" },
  ogretici: { simge: "👐", soz: "“Size nasıl kullanılır göstereyim, çok basit.”", kare: "demonstrating how to use the product with their hands, product clearly visible" },
  tepki: { simge: "😲", soz: "“Durun, bu gerçek mi?!”", kare: "with a surprised delighted expression, one hand on cheek, holding the product" },
};
const DILLER = [
  { id: "tr", ad: "Türkçe", simge: "🇹🇷", soz: "“Merhaba, bunu mutlaka denemelisiniz!”" },
  { id: "en", ad: "İngilizce", simge: "🇬🇧", soz: "“Hi, you have to try this!”" },
  { id: "ro", ad: "Romence", simge: "🇷🇴", soz: "“Salut, trebuie să încercați asta!”" },
];
const SURELER = [
  { id: 8, ad: "Kısa", alt: "~8 sn · 2 cümle · en çok izlenen", simge: "▁" },
  { id: 15, ad: "Orta", alt: "~15 sn · 4 cümle", simge: "▃" },
  { id: 25, ad: "Uzun", alt: "~25 sn · 6 cümle", simge: "▆" },
];
const ORTAMLAR = [
  { id: "salon", ad: "Evde, salonda", en: "a cozy, bright apartment living room" },
  { id: "mutfak", ad: "Mutfakta", en: "a clean modern home kitchen with morning window light" },
  { id: "banyo", ad: "Banyo aynasında", en: "a bright bathroom in front of the mirror" },
  { id: "araba", ad: "Arabada", en: "the driver's seat of a parked car in daylight" },
  { id: "sokak", ad: "Sokakta yürürken", en: "a sunny city sidewalk with cafes" },
  { id: "ofis", ad: "İş yerinde", en: "a bright modern office desk with a laptop" },
];
const KARE_KALITE_AD = { ucretsiz: "🆓 Ücretsiz", hizli: "⚡ Hızlı taslak", dengeli: "🌟 Dengeli", eniyi: "💎 En iyi" };
const CANLI = {
  avatar: [{ id: "kling-avatar", ad: "Ekonomik", alt: "Dudaklar sese uyar, sade hareket", simge: "⚡" },
           { id: "fabric", ad: "Dengeli", alt: "Daha doğal yüz ifadesi", simge: "🌟" },
           { id: "omnihuman", ad: "En canlı", alt: "Elleri, başı, bedeni de konuşur gibi", simge: "💎" }],
  veo: [{ id: "veo-lite", ad: "Ekonomik", alt: "Ses + görüntü birlikte", simge: "⚡" },
        { id: "veo-fast", ad: "Daha kaliteli", alt: "Daha net görüntü ve ses", simge: "🌟" }],
};

async function ac(kok) {
  if (!U.sec) U.sec = await api("/api/ugc/secenekler");
  if (!U.basit) U.basit = await api("/api/basit/secenekler");
  await karakterleriGetir();
  // basit.js'in kendi anahtarlarını (ses, sure…) bozmadan üstüne ekle: onun gecikmeli fiyat isteği geçerli kalsın
  K.B.secim = { ...K.B.secim, kisi: KARAKTERLER[0]?.id || "ai:", format: "inceleme", dil: "tr", hedef: 15, ortam: "salon",
    kareKalite: U.basit.codex.hazir ? "ucretsiz" : "hizli", sesSec: U.sec.elevenlabs ? null : "veo", canli: null, sesFiltre: "hepsi" };
  U.adaylar = []; U.kare = null; U.fiyat = null;
  FOTO = gorselSec({ degisince: fiyatTazele });
  AD = ornekliKutu({ id: "bu-ad", tek: true, placeholder: "ör. Lumi C vitamini serumu",
    ornekler: ["Lumi C vitamini serumu", "Taşınabilir kahve makinesi", "Bambu diş fırçası", "Koşu ayakkabısı"] });
  ACIK = ornekliKutu({ id: "bu-acik", placeholder: "ör. 3 günde cildi aydınlatıyor, yapış yapış değil",
    ornekler: ["3 günde cildi aydınlatıyor, yapış yapış değil", "30 saniyede köpüklü kahve yapıyor, çantaya sığıyor",
      "Plastik yok, dişleri nazikçe temizliyor", "Hafif, ayağı yormuyor, gün boyu rahat"] });
  KONU = ornekliKutu({ id: "bu-konu", placeholder: "ör. sabah işe yetişen çalışan kadınlar; 'pahalı ürünlere gerek yok' açısı",
    ornekler: ["Sabah işe yetişen çalışan kadınlar; 'pahalı ürünlere gerek yok' açısı", "Öğrenciler; bütçe dostu olduğunu vurgula",
      "Yeni anneler; zaman kazandırdığını anlat", "Sporcular; dayanıklılığını öne çıkar"] });
  SENARYO = h("textarea", { id: "bu-senaryo", rows: 5, placeholder: "Videoda söylenecek cümleler. Yukarıdaki düğmelerle yazdırabilir ya da kendin yazabilirsin.",
    oninput: () => { sureCiz(); fiyatTazele(); } });
  KARE_KENDI = gorselSec({ degisince: (v) => { if (v) { U.kare = v; U.adaylar = [v]; adaylariCiz(); } } });
  const kisiKartlari = secKartlar("kisi", [...KARAKTERLER.map((k) => ({ id: k.id, ad: k.ad, foto: k.gorseller[0] })), ...KISI_AI],
    (x) => [x.foto ? K.gorselVeyaYedek(x.foto, { simge: "🧑" }) : simgeKutu(x.simge), h("b", {}, x.ad),
      h("small", {}, x.foto ? "Kayıtlı kişin" : x.id === "ai:" ? "Ürüne uygun birini o seçer" : "Yapay zekâ yaratır")]);
  kok.replaceChildren(
    K.ust("🛍️ Ürün videosu"),
    h("p", { class: "ipucu b-giris" }, "Biri ürününü telefonla çekmiş gibi anlatan kısa bir video. Adım adım soralım; her şeyi sonradan değiştirebilirsin."),
    K.soru(1, "Ürünün ne?", "Fotoğrafını yükle, adını ve ne işe yaradığını yaz. Örneklere tıklayabilirsin.",
      h("div", { class: "b-ikili" },
        h("div", {}, h("b", {}, "📷 Ürünün fotoğrafı"), h("small", {}, "Videoda kişi bunu elinde tutar. İsteğe bağlı."), FOTO),
        h("div", {}, h("b", {}, "🏷 Adı"), AD, h("b", {}, "✨ Ne işe yarıyor?"), ACIK))),
    K.soru(2, "Kim anlatsın?", "Kayıtlı kişilerinden birini seç ya da yapay zekâ biri yaratsın. Kendini eklemek için ana ekrandaki 🧑 Kişilerim.", kisiKartlari),
    K.soru(3, "Nasıl bir video?", "Kartlardaki cümle, videonun nasıl başlayacağına bir örnek.",
      secKartlar("format", U.sec.sablonlar, (x) => [K.gorselVeyaYedek(K.ornekGorsel("urun", x.id), { simge: FORMAT[x.id]?.simge || "🎬" }),
        h("b", {}, x.ad), h("small", { class: "b-ornek-soz" }, FORMAT[x.id]?.soz || x.aciklama)])),
    K.soru(4, "Kime anlatıyor, neyi öne çıkarsın?", "İsteğe bağlı. Kimin izleyeceğini ve hangi yönünün vurgulanacağını yaz.", KONU),
    K.soru(5, "Hangi dilde konuşsun?", null,
      secKartlar("dil", DILLER, (x) => [simgeKutu(x.simge), h("b", {}, x.ad), h("small", { class: "b-ornek-soz" }, x.soz)])),
    K.soru(6, "Ne desin?", "Önce uzunluğu seç, sonra yazdır. Metni istediğin gibi düzeltebilirsin.",
      secKartlar("hedef", SURELER, (x) => [h("div", { class: "b-sure-cubuk" }, h("span", { style: `width:${Math.round(x.id / 25 * 100)}%` })),
        h("b", {}, x.ad), h("small", {}, x.alt)]),
      h("div", { class: "is-alt b-senaryo-dugmeler" },
        h("button", { type: "button", class: "ana-buton", id: "bu-yaz", onclick: yapayZekaYazsin }, "✍️ Yapay zekâ yazsın (ücretsiz)"),
        h("button", { type: "button", class: "kucuk", id: "bu-kalip", onclick: kaliptan }, "📋 Hazır kalıpla doldur")),
      h("div", { id: "bu-senaryo-durum" }),
      SENARYO, h("div", { id: "bu-sure", class: "b-sure-yazi" })),
    K.soru(7, "Nasıl konuşsun?", "Bir ses seç. ▶ ile önce dinleyebilirsin.", h("div", { id: "bu-sesler" }, h("div", { class: "ipucu" }, "Sesler yükleniyor…"))),
    K.soru(8, "Nerede çekilmiş gibi?", null,
      secKartlar("ortam", ORTAMLAR, (x) => [K.gorselVeyaYedek(K.ornekGorsel("ortam", x.id), { simge: "🏠" }), h("b", {}, x.ad)])),
    K.soru(9, "Önce ilk kareyi görelim", "Videonun ilk fotoğrafını yapalım (2 seçenek). Beğendiğini seç; video ondan konuşur. Beğenmezsen yeniden yap.",
      h("div", { id: "bu-kare-kalite" }, h("div", { class: "ipucu" }, "Fiyatlar hesaplanıyor…")),
      dugmeSatiri(h("button", { class: "ana-buton", id: "bu-kare-yap", onclick: kareYap }, "📸 İlk kareyi yap")),
      h("details", { class: "b-kendi" }, h("summary", { class: "ipucu" }, "…ya da kendi fotoğrafımı kullanayım (kişi ürünle birlikte görünmeli)"), KARE_KENDI),
      h("div", { id: "bu-adaylar" })),
    K.soru(10, "Ne kadar canlı olsun?", "Daha canlı olan daha pahalı. Fiyat, konuşmanın uzunluğuna göre.",
      h("div", { id: "bu-canli" }, h("div", { class: "ipucu" }, "Önce konuşmayı yazdır, fiyatlar burada çıkar."))),
    dugmeSatiri(h("button", { class: "ana-buton b-yap-dugme", id: "bu-video-yap", onclick: videoYap }, "🎬 Videoyu yap"), proDugme(prodaAc)),
    h("div", { id: "bu-sonuc" }),
  );
  sureCiz(); seslerCiz(); kareFiyatlari(); fiyatTazele();
}

// ---------- 6. Senaryo ----------
const senaryoGovde = () => {
  const kisi = K.B.secim.kisi || "";
  return { sablon: K.B.secim.format, dil: K.B.secim.dil, urun_adi: AD.alan.value, urun_aciklama: ACIK.alan.value,
    sure_hedef: K.B.secim.hedef, ton: "samimi ve heyecanlı", konu: KONU.alan.value, urun_gorseli: FOTO.deger() || null,
    karakter_id: kisi.startsWith("ai:") ? null : kisi || null, referanslar: [] };
};
function sureCiz() {
  const m = SENARYO.value.trim(), s = konusmaSuresi(m);
  const cumle = (m.match(/[.!?…]+/g) || []).length || (m ? 1 : 0);
  $("#bu-sure").replaceChildren(m ? h("span", {}, `≈ ${s} saniye konuşma · ${cumle} cümle`,
    s > 8.5 ? h("small", { class: "ipucu" }, " · “Videonun kendi sesi” için uzun (en fazla 8 sn)") : null) : "");
}
async function kaliptan() {
  try { const r = await postJSON("/api/ugc/senaryo-sablon", senaryoGovde()); SENARYO.value = r.senaryo; SENARYO.dispatchEvent(new Event("input")); }
  catch (e) { bildir(e.message, true); }
}
function yapayZekaYazsin(ev) {
  teklifAl(ev.target, () => postJSON("/api/ugc/senaryo-teklif", senaryoGovde()), async (r) => {
    const i = await isiBekle($("#bu-senaryo-durum"), r.is_id, "✍️ Yazılıyor… (ürün fotoğrafına ve kişiye bakarak)");
    if (!i) return;
    const m = (i.dosyalar || []).find((d) => d.metin);
    SENARYO.value = (m ? m.metin : "").trim().replace(/^"|"$/g, "");
    $("#bu-senaryo-durum").replaceChildren(h("div", { class: "ipucu" }, "✓ Yazıldı. İstediğin yeri düzeltebilirsin."));
    SENARYO.dispatchEvent(new Event("input"));
  });
}

// ---------- 7. Ses ----------
async function seslerCiz() {
  const kutu = $("#bu-sesler");
  if (U.sec.elevenlabs && !U.sesler) {
    try { U.sesler = (await api("/api/ugc/sesler")).sesler || []; } catch { U.sesler = []; }
  }
  const sesler = U.sesler || [];
  if (!K.B.secim.sesSec) K.B.secim.sesSec = sesler[0]?.id || "veo";
  const f = K.B.secim.sesSecFiltre;
  const uygun = sesler.filter((v) => f === "hepsi" || (v.cinsiyet || "").toLowerCase() === f);
  const dil = K.B.secim.dil;
  uygun.sort((a, b) => ((b.dil || "").startsWith(dil) - (a.dil || "").startsWith(dil)));
  const gorunen = uygun.slice(0, U.sesSayi);
  const secili = sesler.find((v) => v.id === K.B.secim.sesSec);
  if (secili && !gorunen.includes(secili)) gorunen.unshift(secili);
  const VEO = { id: "veo", ad: "Videonun kendi sesi", veo: true };
  const kartlar = secKartlar("sesSec", [...gorunen, VEO], (x) => x.veo
    ? [simgeKutu("🎬"), h("b", {}, x.ad), h("small", {}, "Ses ve görüntü birlikte üretilir; sesi önceden dinlenemez. En fazla 8 sn konuşma.")]
    : [simgeKutu(x.cinsiyet === "female" ? "👩" : x.cinsiyet === "male" ? "👨" : "🗣", "font-size:30px"),
       h("b", {}, x.ad), h("small", {}, sesTarifi(x)),
       x.onizleme ? h("span", { class: "b-dinle", role: "button", tabindex: 0, title: "Bu sesi dinle",
         onclick: (e) => { e.stopPropagation(); dinle(x.onizleme, e.currentTarget); } }, "▶ Dinle") : h("small", { class: "ipucu" }, "örnek dinleti yok")],
    { degisince: () => fiyatTazele() });
  const filtre = sesler.length ? secKartlar("sesFiltre", [{ id: "hepsi", ad: "Hepsi" }, { id: "female", ad: "👩 Kadın" }, { id: "male", ad: "👨 Erkek" }],
    (x) => [h("b", {}, x.ad)], { degisince: () => { U.sesSayi = 12; seslerCiz(); } }) : null;
  filtre && filtre.classList.add("b-filtre");
  kutu.replaceChildren(
    sesler.length ? null : h("p", { class: "ipucu" }, "Ses kütüphanesi bağlı değil; video kendi sesiyle konuşur."),
    filtre, kartlar,
    uygun.length > U.sesSayi ? h("button", { type: "button", class: "kucuk", onclick: () => { U.sesSayi += 12; seslerCiz(); } }, `Daha fazla ses göster (${uygun.length - U.sesSayi})`) : null);
  fiyatTazele();
}
const CINSIYET = { female: "Kadın", male: "Erkek", neutral: "Nötr" };
function sesTarifi(v) {
  return [CINSIYET[v.cinsiyet] || "", v.aksan && v.aksan !== "standard" ? `${v.aksan} aksanı` : "", v.dil ? v.dil.toUpperCase() : ""].filter(Boolean).join(" · ") || "Ses";
}
let CALAN = null;
function dinle(url, el) {
  if (CALAN) { CALAN.pause(); CALAN.dugme.textContent = "▶ Dinle"; if (CALAN.src === url) { CALAN = null; return; } }
  CALAN = new Audio(url); CALAN.dugme = el; el.textContent = "⏸ Durdur";
  CALAN.onended = () => { el.textContent = "▶ Dinle"; CALAN = null; };
  CALAN.play().catch(() => bildir("Ses çalınamadı", true));
}

// ---------- 9. İlk kare ----------
function kisiTarifi() {
  const kisi = K.B.secim.kisi || "ai:";
  if (!kisi.startsWith("ai:")) return { en: "The person from the identity reference photos", karakterler: [kisi] };
  return { en: (KISI_AI.find((x) => x.id === kisi) || KISI_AI.at(-1)).en, karakterler: [] };
}
function kareGovde(kalite) {
  const k = kisiTarifi(), urun = FOTO.deger(), ad = AD.alan.value.trim();
  const ortam = (ORTAMLAR.find((x) => x.id === K.B.secim.ortam) || ORTAMLAR[0]).en;
  const eylem = (FORMAT[K.B.secim.format] || FORMAT.inceleme).kare.replace("the product", urun ? "the product from the product reference image" : `the product${ad ? ` (${ad})` : ""}`);
  const ne = `Authentic UGC smartphone selfie video frame, vertical 9:16. ${k.en} is ${eylem}, in ${ortam}. `
    + "Looking into the phone camera, face clearly visible and well lit, mouth slightly open as if speaking. "
    + (k.karakterler.length ? "Keep the person's face and identity exactly as in the reference. " : "")
    + (urun ? "Keep the product's shape, colors and label exactly as in the reference. " : "")
    + "Natural window light, realistic phone camera look, no text, no watermark";
  return { tur: "resim", ne, kalite: kalite || K.B.secim.kareKalite, oran: "9:16", adet: 2, stil: null,
    karakterler: k.karakterler, referanslar: urun ? [{ yol: urun, rol: "nesne" }] : [] };
}
async function kareFiyatlari() {
  let f = {};
  try { f = await postJSON("/api/basit/fiyatlar", kareGovde("dengeli")); } catch { /* fiyatsız */ }
  const liste = U.basit.kaliteler.resim.filter((k) => k.id !== "ucretsiz" || U.basit.codex.hazir);
  $("#bu-kare-kalite").replaceChildren(secKartlar("kareKalite", liste, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad),
    h("small", {}, x.aciklama), h("span", { class: "b-fiyat" }, f[x.id] ? fiyatYazi(f[x.id].tutar) : "…")]));
}
function kareYap(ev) {
  teklifAl(ev.target, () => postJSON("/api/basit/teklif", kareGovde()), async (r) => {
    const i = await isiBekle($("#bu-adaylar"), r.is_id, "📸 İlk kare hazırlanıyor…");
    if (!i) return;
    U.adaylar = (i.dosyalar || []).filter((d) => (d.tip || "").startsWith("image")).map((d) => d.yol);
    U.kare = U.adaylar[0] || null; adaylariCiz();
  });
}
function adaylariCiz() {
  if (!U.adaylar.length) return;
  $("#bu-adaylar").replaceChildren(h("p", { class: "ipucu" }, "Videoda kullanılacak kareye tıkla:"),
    h("div", { class: "b-adaylar" }, ...U.adaylar.map((y) => h("button", { type: "button", class: "b-aday" + (y === U.kare ? " secili" : ""),
      onclick: () => { U.kare = y; adaylariCiz(); } }, h("img", { src: y }), y === U.kare ? h("span", {}, "✓ Bu") : null))));
}

// ---------- 10. Canlılık + fiyat ----------
let FZ = null;
function fiyatTazele() { clearTimeout(FZ); FZ = setTimeout(canliCiz, 350); }
async function canliCiz() {
  const kutu = $("#bu-canli"); if (!kutu) return;
  const metin = SENARYO.value.trim();
  try { U.fiyat = await postJSON("/api/basit/urun-fiyatlar", { senaryo: metin }); } catch { U.fiyat = null; }
  const yol = K.B.secim.sesSec === "veo" ? "veo" : "avatar";
  const liste = CANLI[yol];
  if (!liste.some((x) => x.id === K.B.secim.canli)) K.B.secim.canli = liste[0].id;
  const fy = U.fiyat ? U.fiyat[yol] : {};
  kutu.replaceChildren(
    metin ? null : h("p", { class: "ipucu" }, "Fiyatlar ~10 saniyelik konuşmaya göre; metni yazınca güncellenir."),
    yol === "veo" && U.fiyat && !U.fiyat.veo_sigar ? h("div", { class: "not" }, `⚠ Konuşma ≈ ${U.fiyat.sure} sn; videonun kendi sesi en fazla 8 sn konuşabilir. Metni kısalt ya da bir ses seç.`) : null,
    secKartlar("canli", liste, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt),
      h("span", { class: "b-fiyat" }, fy && fy[x.id] ? fiyatYazi(fy[x.id].tutar) : "…")]),
    yol === "avatar" && U.fiyat && metin ? h("p", { class: "ipucu" }, `+ seslendirme ≈ ${U.fiyat.kredi} ses kredisi (ses aboneliğinden)`) : null);
}

function videoYap(ev) {
  if (!U.kare) { bildir("Önce 9. adımda ilk kareyi yap ya da kendi fotoğrafını seç.", true); $("#bu-kare-yap").scrollIntoView({ behavior: "smooth", block: "center" }); return; }
  const senaryo = SENARYO.value.trim();
  if (!senaryo) { bildir("6. adımda ne diyeceğini yaz ya da yazdır.", true); SENARYO.focus(); return; }
  const veo = K.B.secim.sesSec === "veo";
  teklifAl(ev.target, () => postJSON("/api/ugc/video-teklif", { kare: U.kare, senaryo, dil: K.B.secim.dil, sablon: K.B.secim.format,
    ses_yolu: veo ? "model" : "elevenlabs", model: K.B.secim.canli, ses_id: veo ? null : K.B.secim.sesSec, ses_modeli: "eleven_multilingual_v2" }),
  async (r) => {
    const i = await isiBekle($("#bu-sonuc"), r.is_id, "🎬 Video hazırlanıyor… (birkaç dakika sürebilir; bu ekrandan çıkabilirsin, Albümüm'de de görünür)");
    if (i) sonucCiz($("#bu-sonuc"), i.dosyalar.filter((d) => (d.tip || "").startsWith("video") || /\.mp4$/.test(d.yol || "")));
  });
}

// ---------- Pro'da aç: aynı değerlerle UGC sekmesi ----------
async function prodaAc() {
  const s = K.B.secim, kisi = s.kisi || "";
  const ortam = (ORTAMLAR.find((x) => x.id === s.ortam) || ORTAMLAR[0]).en;
  const deger = { urun: FOTO.deger(), kare: U.kare, senaryo: SENARYO.value, ses: s.sesSec };
  if (!(await prodaGec("ugc", "#ugc-urun-adi"))) return bildir("Pro ekranı açılamadı", true);
  alanDoldur("#ugc-urun-adi", AD.alan.value); alanDoldur("#ugc-urun-acik", ACIK.alan.value); alanDoldur("#ugc-konu", KONU.alan.value);
  alanDoldur("#ugc-sablon", s.format); alanDoldur("#ugc-dil", s.dil); alanDoldur("#ugc-ortam", ortam); alanDoldur("#ugc-sure", s.hedef);
  alanDoldur("#ugc-senaryo", deger.senaryo);
  if (!kisi.startsWith("ai:")) $("#ugc-1 .secim-cipler")?.ayarla?.(kisi);
  if (deger.urun) $("#ugc-1 .dosya-alan")?.ayarla?.(deger.urun);
  if (deger.kare) $("#ugc-3 details .dosya-alan")?.ayarla?.(deger.kare);
  if (deger.ses === "veo") $$("#ugc-4 .secenek-kart")[1]?.click();
  else if (deger.ses) { for (let n = 0; n < 50 && !$("#ugc-ses"); n++) await new Promise((r) => setTimeout(r, 100)); alanDoldur("#ugc-ses", deger.ses); }
  bildir("Aynı bilgiler Pro'daki UGC ekranında açıldı: bütün teknik ayarlar burada.");
}

window.BASIT_GOREV = window.BASIT_GOREV || {};
window.BASIT_GOREV.urun = (kok) => ac(kok).catch((e) => bildir(e.message, true));
