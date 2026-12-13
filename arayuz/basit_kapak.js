// Basit mod — 📺 Kapak / fikir (Pro: Fikir + YouTube). Aynı uç noktalar: /api/beyin/*, /api/youtube/*.
import { K, secKartlar, simgeKutu, ornekliKutu, gorselSec, isiBekle, prodaGec, alanDoldur, fiyatYazi, dugmeSatiri, proDugme } from "./basit_c_ortak.js";

const F = { sec: null, fikirler: [], yt: null, kanal: [], idler: [] };
let KONU, KISI, FOTO;

const AMACLAR = [
  { id: "youtube", ad: "YouTube kapağı", alt: "Videonun küçük resmi; tıklatan kapak", kategori: "youtube_thumbnail", oran: "16:9",
    ornek: ["Ehliyet sınavını ilk denemede geçmenin 5 sırrı", "1000 TL ile bir hafta İstanbul'da yaşamak", "Evde 10 dakikada pizza: gerçekten oluyor mu?", "İlk kez dağ kampı: her şey ters gitti"] },
  { id: "instagram", ad: "Instagram gönderisi", alt: "Akışta durduran bir görsel", kategori: "social_media", oran: "1:1",
    ornek: ["Kafemizin yeni sonbahar menüsü: tarçınlı latte", "Pazartesi motivasyonu: küçük adımlar", "Kitap kulübümüzün bu ayki kitabı", "Hafta sonu kahvaltı keyfi"] },
  { id: "reklam", ad: "Reklam görseli", alt: "Ürününü öne çıkaran afiş", kategori: "product_shot", oran: "1:1",
    ornek: ["Yeni koşu ayakkabımız: hafif ve hızlı", "El yapımı doğal sabun, lavanta kokulu", "Kış indirimi: tüm montlarda %30", "Taşınabilir kahve makinesi, her yerde taze kahve"] },
  { id: "serbest", ad: "Serbest", alt: "Aklındaki herhangi bir görsel", kategori: "simple", oran: "9:16",
    ornek: ["Ay'da oturan astronot bir tilki", "Yağmurlu bir gecede neon ışıklı bir sokak", "Çocuk kitabı için sevimli bir ejderha", "Doğum günü davetiyesi için balonlar ve pasta"] },
];
const ORAN_AD = { "16:9": ["Yatay", "YouTube, bilgisayar"], "9:16": ["Telefon (dik)", "Reels, hikâye"], "1:1": ["Kare", "Instagram"],
  "4:3": ["Yatay klasik", "Sunum"], "3:4": ["Dik gönderi", "Pinterest, afiş"] };
const ROLLER = [
  { id: "nesne", ad: "Ürünüm / eşyam", alt: "Resimde aynısı görünsün", simge: "📦" },
  { id: "stil", ad: "Tarzını örnek al", alt: "Renk ve düzeni benzesin", simge: "🎨" },
  { id: "sahne", ad: "Arka plan / mekân", alt: "Bu yerde geçsin", simge: "🏞" },
];
const KALITE = [   // görsel modelleri (yaratici.py GORSEL_MODELLERI)
  { id: "codex", ad: "Ücretsiz", alt: "ChatGPT planından · resim başına ~1 dk", simge: "🆓" },
  { id: "nano-banana", ad: "Hızlı taslak", alt: "Ucuz deneme", simge: "⚡" },
  { id: "nano-banana-2", ad: "Dengeli", alt: "İyi kalite, makul fiyat", simge: "🌟" },
  { id: "nano-banana-pro", ad: "En iyi", alt: "Yazıları ve yüzleri en net", simge: "💎" },
];
const amac = () => AMACLAR.find((a) => a.id === K.B.secim.amac) || AMACLAR[0];

async function ac(kok) {
  if (!F.sec) F.sec = await api("/api/yaratici/secenekler");
  await karakterleriGetir();
  const kaliteler = KALITE.filter((k) => F.sec.gorsel_modelleri.some((m) => m.id === k.id));
  K.B.secim = { ...K.B.secim, amac: "youtube", oran: "16:9", rol: "nesne", yazi: "var", sayi: 4, adet: 1, kanal: "hayir",
    kalite: kaliteler.find((k) => k.id === "codex") ? "codex" : "nano-banana-2" };
  F.fikirler = []; F.yt = null; F.kanal = [];
  KONU = ornekliKutu({ id: "bk-konu", satir: 3, placeholder: "ör. 'Ehliyet sınavını ilk denemede geçmenin 5 sırrı' videosu için kapak; şaşkın bir öğrenci elinde ehliyetle",
    ornekler: amac().ornek });
  KISI = karakterSecici({ coklu: true });
  FOTO = gorselSec({ coklu: true });
  kok.replaceChildren(
    K.ust("📺 Kapak / fikir"),
    h("p", { class: "ipucu b-giris" }, "Sen konuyu söyle; yapay zekâ birbirinden farklı fikirler yazsın (ücretsiz). Beğendiklerini seç, onları çizelim."),
    K.soru(1, "Ne için?", "Seçtiğine göre şekli ve örnekleri ayarlarız.",
      secKartlar("amac", AMACLAR, (x) => [K.gorselVeyaYedek(K.ornekGorsel("amac", x.id), { simge: "🖼" }), h("b", {}, x.ad), h("small", {}, x.alt)],
        { degisince: amacDegisti })),
    K.soru(2, "Konusu ne?", "Düz cümleyle anlat: ne hakkında, kim var, ne hissettirsin. Örneklere tıklayabilirsin.",
      KONU, h("div", { id: "bk-yt" })),
    K.soru(3, "Resimde kim ya da ne olsun?", "İsteğe bağlı. Kayıtlı kişilerini seç, ürün ya da örnek fotoğraf ekle. Konuda @Ad diye de yazabilirsin.",
      h("div", { class: "b-ikili" },
        h("div", {}, h("b", {}, "🧑 Kişilerim"), KISI),
        h("div", {}, h("b", {}, "📎 Fotoğraf ekle"), FOTO, h("small", {}, "Bu fotoğraflar ne?"),
          secKartlar("rol", ROLLER, (x) => [h("b", {}, `${x.simge} ${x.ad}`), h("small", {}, x.alt)])))),
    K.soru(4, "Resimde yazı olsun mu?", null,
      secKartlar("yazi", [{ id: "var", ad: "Yazılı", alt: "Kısa, büyük bir başlık" }, { id: "yok", ad: "Yazısız", alt: "Sadece görsel" }],
        (x) => [h("div", { class: "b-yazi-onizleme" }, h("span", { class: "b-yazi-kisi" }, "🙂"), x.id === "var" ? h("span", { class: "b-yazi-baslik" }, "BAŞLIK") : null),
          h("b", {}, x.ad), h("small", {}, x.alt)])),
    K.soru(5, "Şekli", "Nerede kullanacağına göre.", h("div", { id: "bk-oran" })),
    K.soru(6, "Kaç farklı fikir?", "Fikirleri yazmak ücretsiz. Sonra yalnız beğendiklerini çizeriz.",
      secKartlar("sayi", [3, 5, 8].map((n) => ({ id: n })), (x) => [h("div", { class: "b-adet" }, "💡".repeat(Math.min(x.id, 5)) + (x.id > 5 ? "+" : "")), h("b", {}, `${x.id} fikir`)]),
      h("p", { class: "ipucu" }, "Her fikirden kaç resim?"),
      secKartlar("adet", [1, 2, 4].map((n) => ({ id: n })), (x) => [h("div", { class: "b-adet" }, "🖼".repeat(x.id)), h("b", {}, x.id === 1 ? "1 resim" : `${x.id} resim`)],
        { degisince: altYaz }),
      dugmeSatiri(h("button", { class: "ana-buton b-yap-dugme", id: "bk-fikir", onclick: fikirYaz }, "💡 Fikirleri yaz (ücretsiz)"))),
    K.soru(7, "Fikirler", "Beğendiklerini işaretle; istersen ✏️ ile düzelt.", h("div", { id: "bk-fikirler" }, h("p", { class: "ipucu" }, "Fikirler burada çıkacak."))),
    K.soru(8, "Hangilerini çizelim?", "Kaliteyi seç; fiyat, seçtiğin fikir ve resim sayısına göre.",
      secKartlar("kalite", kaliteler, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt),
        h("span", { class: "b-fiyat", "data-kalite-fiyat": x.id }, "…")], { degisince: altYaz }),
      h("div", { id: "bk-alt", class: "b-sure-yazi" })),
    dugmeSatiri(h("button", { class: "ana-buton b-yap-dugme", id: "bk-ciz", onclick: ciz }, "🎨 Seçtiklerimi çiz"), proDugme(prodaAc)),
    h("div", { id: "bk-sonuc" }),
  );
  amacDegisti(); fikirleriCiz();
}

function amacDegisti() {
  const a = amac();
  K.B.secim.oran = a.oran;
  KONU.ornekleriDegistir(a.ornek);
  $("#bk-oran").replaceChildren(secKartlar("oran", F.sec.oranlar.map((o) => ({ id: o, ad: ORAN_AD[o]?.[0] || o, alt: ORAN_AD[o]?.[1] || "" })),
    (x) => { const [g, y] = x.id.split(":"); return [h("div", { class: "b-cerceve-kutu" }, h("div", { class: "b-cerceve", style: `aspect-ratio:${g}/${y}` })), h("b", {}, x.ad), h("small", {}, x.alt)]; }));
  ytCiz(); altYaz();
}

// ---------- YouTube: linkten konu çıkar ----------
function ytCiz() {
  const kutu = $("#bk-yt");
  if (amac().id !== "youtube") return kutu.replaceChildren();
  if (!F.yt) {
    const url = h("input", { id: "bk-yt-url", placeholder: "https://youtu.be/..." });
    kutu.replaceChildren(h("div", { class: "b-yt" }, h("b", {}, "🔗 Video zaten yüklü mü? Linkini yapıştır, ben izleyip konuyu çıkarayım"),
      h("div", { class: "ses-satir" }, url, h("button", { type: "button", class: "kucuk", id: "bk-yt-oku", onclick: ytOku }, "Videoyu oku (ücretsiz)")),
      h("div", { id: "bk-yt-durum" })));
    return;
  }
  const b = F.yt;
  kutu.replaceChildren(h("div", { class: "b-yt" },
    h("div", { class: "yt-bilgi" }, b.kapak ? h("img", { src: b.kapak }) : null,
      h("div", {}, h("b", {}, b.baslik), h("div", { class: "ipucu" }, `${b.kanal} · ${Math.round((b.sure || 0) / 60)} dk`))),
    b.uyari ? h("div", { class: "not" }, "⚠ " + b.uyari) : null,
    h("div", { class: "yt-kareler" }, ...(b.kareler || []).map((k) => h("img", { src: k }))),
    h("p", { class: "ipucu" }, "Kanalının tarzını örnek alayım mı?"),
    secKartlar("kanal", [{ id: "hayir", ad: "Yeni bir tarz", alt: "Kapaklar serbest olsun", simge: "✨" },
      { id: "evet", ad: "Kanalımın tarzında", alt: "Son kapaklarına benzesin (renk, düzen)", simge: "📚" }],
    (x) => [h("b", {}, `${x.simge} ${x.ad}`), h("small", {}, x.alt)], { degisince: kanalDegisti }),
    F.kanal.length ? h("div", { class: "yt-kareler", id: "bk-kanal" }, ...F.kanal.map((k) => h("img", { src: k.kapak, title: k.baslik }))) : null,
    dugmeSatiri(h("button", { type: "button", class: "ana-buton", id: "bk-yt-brief", onclick: ytBrief }, "📝 Videodan konuyu çıkar (ücretsiz)"),
      h("button", { type: "button", class: "kucuk", onclick: () => { F.yt = null; F.kanal = []; K.B.secim.kanal = "hayir"; ytCiz(); } }, "Başka video")),
    h("div", { id: "bk-yt-durum" })));
}
async function ytOku(ev) {
  const url = $("#bk-yt-url").value.trim();
  if (!url) return bildir("YouTube linkini yapıştır", true);
  ev.target.disabled = true;
  $("#bk-yt-durum").replaceChildren(h("div", { class: "bekliyor" }, "⏳ Video okunuyor (başlık, konuşmalar, kareler)…"));
  try { F.yt = await postJSON("/api/youtube/oku", { url }); ytCiz(); }
  catch (e) { $("#bk-yt-durum").replaceChildren(h("div", { class: "hata-metin" }, e.message)); ev.target.disabled = false; }
}
async function kanalDegisti(secim) {
  if (secim !== "evet") { F.kanal = []; return ytCiz(); }
  try { F.kanal = await postJSON("/api/youtube/kanal-kapaklari", { kanal_url: F.yt.kanal_url, adet: 6 }); }
  catch (e) { K.B.secim.kanal = "hayir"; F.kanal = []; bildir(e.message, true); }
  ytCiz();
}
function ytBrief(ev) {
  teklifAl(ev.target, () => postJSON("/api/youtube/brief-teklif", { id: F.yt.id, karakterler: KISI.deger(), notlar: KONU.alan.value }), async (r) => {
    const i = await isiBekle($("#bk-yt-durum"), r.is_id, "📝 Video inceleniyor…");
    if (!i) return;
    try {
      const br = await api(`/api/youtube/brief/${r.is_id}`);
      KONU.alan.value = `${br.brief}\n\nBölüm: ${br.ozet}\nAna vaat: ${br.vaat}` + (br.kisiler?.length ? `\nKişiler: ${br.kisiler.join(", ")}` : "");
      $("#bk-yt-durum").replaceChildren(h("div", { class: "ipucu" }, "✓ Konu yukarıdaki kutuya yazıldı; istersen düzelt."));
    } catch (e) { $("#bk-yt-durum").replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
  });
}

// ---------- Fikirler ----------
const govde = () => ({
  kategori: amac().kategori, oran: K.B.secim.oran, karakterler: KISI.deger(),
  referanslar: [...(FOTO.deger() || []).map((yol) => ({ yol, rol: K.B.secim.rol })), ...F.kanal.map((k) => ({ yol: k.kapak, rol: "stil" }))],
  yazisiz: K.B.secim.yazi === "yok", gorsel_modeli: K.B.secim.kalite,
});
function fikirYaz(ev) {
  const brief = KONU.alan.value.trim();
  if (!brief) { bildir("Önce konuyu yaz (ya da bir örneğe tıkla)", true); KONU.alan.focus(); return; }
  teklifAl(ev.target, () => postJSON("/api/beyin/fikir-teklif", { brief, fikir_sayisi: K.B.secim.sayi, ...govde() }), async (r) => {
    const i = await isiBekle($("#bk-fikirler"), r.is_id, "💡 Fikirler yazılıyor…");
    if (!i) return;
    try { F.fikirler = (await api(`/api/beyin/fikirler/${r.is_id}`)).fikirler.map((f, n) => ({ ...f, secili: n < 2 })); /* hepsi değil: ilk 2 fikir seçili (gereksiz harcama olmasın) */ }
    catch (e) { return $("#bk-fikirler").replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
    fikirleriCiz();
    $("#bk-fikirler").scrollIntoView({ behavior: "smooth", block: "start" });
  });
}
function fikirleriCiz() {
  const kutu = $("#bk-fikirler");
  if (!F.fikirler.length) { kutu.replaceChildren(h("p", { class: "ipucu" }, "Fikirler burada çıkacak. 6. adımdaki düğmeye bas.")); altYaz(); return; }
  kutu.replaceChildren(
    h("div", { class: "is-alt" },
      h("button", { type: "button", class: "kucuk", onclick: () => { F.fikirler.forEach((f) => (f.secili = true)); fikirleriCiz(); } }, "Hepsini seç"),
      h("button", { type: "button", class: "kucuk", onclick: () => { F.fikirler.forEach((f) => (f.secili = false)); fikirleriCiz(); } }, "Hiçbiri")),
    h("div", { class: "b-fikirler" }, ...F.fikirler.map((f, n) => {
      const metin = h("textarea", { rows: 4, oninput: (e) => { f.prompt = e.target.value; } }); metin.value = f.prompt;
      return h("div", { class: "b-fikir" + (f.secili ? " secili" : "") },
        h("button", { type: "button", class: "b-fikir-ust", onclick: () => { f.secili = !f.secili; fikirleriCiz(); } },
          h("span", { class: "b-fikir-isaret" }, f.secili ? "✓" : ""), h("b", {}, `${n + 1}. ${f.baslik}`)),
        h("details", {}, h("summary", { class: "ipucu" }, "✏️ Düzelt (ayrıntılı tarif)"), metin));
    })));
  altYaz();
}
function altYaz() {
  const n = F.fikirler.filter((f) => f.secili).length || 0, m = K.B.secim.adet;
  const hesap = n || K.B.secim.sayi;
  for (const el of $$("[data-kalite-fiyat]")) {
    const model = F.sec.gorsel_modelleri.find((x) => x.id === el.dataset.kaliteFiyat);
    const birim = model?.codex ? 0 : model?.fiyat && model.fiyat.birim === "images" ? model.fiyat.birim_fiyat : null;
    el.textContent = birim === null ? "fiyat değişken" : fiyatYazi(birim * hesap * m);
  }
  const alt = $("#bk-alt");
  if (alt) alt.textContent = F.fikirler.length ? `${n} fikir seçili × ${m} resim = ${n * m} resim` : `${K.B.secim.sayi} fikir × ${m} resim olursa`;
}
function ciz(ev) {
  const secili = F.fikirler.filter((f) => f.secili);
  if (!secili.length) { bildir(F.fikirler.length ? "En az bir fikri işaretle" : "Önce fikirleri yazdır (6. adım)", true); return; }
  teklifAl(ev.target, () => postJSON("/api/beyin/gorsel-teklif", { fikirler: secili, adet: K.B.secim.adet,
    baslik: "Basit · " + (KONU.alan.value.trim().slice(0, 40) || amac().ad), ...govde() }), (r) => { F.idler = r.is_idler || [r.is_id]; izle(); });
}
async function izle() {
  const idler = F.idler, kutu = $("#bk-sonuc");
  kutu.replaceChildren(h("div", { class: "bekliyor b-bekle" }, "🎨 Çiziliyor…"));
  kutu.scrollIntoView({ behavior: "smooth", block: "center" });
  for (;;) {
    if (idler !== F.idler || !kutu.isConnected) return;
    const isler = (await api("/api/isler?limit=60").catch(() => [])).filter((i) => idler.includes(i.id));
    const bitti = isler.length && isler.every((i) => ["tamamlandi", "hata"].includes(i.durum));
    const yt = amac().id === "youtube";
    kutu.replaceChildren(h("div", { class: "b-sonuc" }, h("h3", {}, bitti ? "Hazır! 🎉" : "🎨 Çiziliyor…"),
      ...isler.map((i) => h("div", {}, h("b", {}, (i.ek && i.ek.fikir) || i.baslik), i.hata ? hataKutusu(i) : null,
        h("div", { class: "b-sonuc-izgara" }, ...(i.dosyalar || []).filter((d) => d.yol).map((d) => h("div", { class: "b-sonuc-oge" }, h("img", { src: d.yol }),
          h("div", { class: "is-alt" }, h("a", { class: "kucuk dugme", href: d.yol, download: "" }, "⬇ İndir"),
            yt && window.ytOnizle ? h("button", { class: "kucuk", onclick: () => ytGoster(d.yol) }, "▶ YouTube'da nasıl görünür?") : null))))))));
    if (bitti) { ozetGuncelle(); return; }
    await new Promise((r) => setTimeout(r, 2000));
  }
}

// YouTube önizlemesi fikir.js'te (Pro): onun formu hiç çizilmediyse önce gizlice hazırla, başlık olarak konuyu ver
async function ytGoster(yol) {
  if (!$("#fk-brief") && window.sekme_fikir) await window.sekme_fikir();
  const b = $("#fk-brief");
  if (b && !b.value.trim()) b.value = (F.yt && F.yt.baslik) || KONU.alan.value.trim().split("\n")[0];
  window.ytOnizle(yol);
}

// ---------- Pro'da aç: Fikir sekmesi aynı değerlerle ----------
async function prodaAc() {
  const g = govde(), konu = KONU.alan.value, s = K.B.secim, foto = FOTO.deger() || [];
  if (!(await prodaGec("fikir", "#fk-brief"))) return bildir("Pro ekranı açılamadı", true);
  alanDoldur("#fk-brief", konu); alanDoldur("#fk-kategori", g.kategori); alanDoldur("#fk-oran", g.oran);
  alanDoldur("#fk-sayi", s.sayi); alanDoldur("#fk-adet", s.adet); alanDoldur("#fk-model", g.gorsel_modeli); alanDoldur("#fk-yazisiz", g.yazisiz);
  $("#fk-1 .secim-cipler")?.ayarla?.(g.karakterler);
  if (foto.length) { $("#fk-1 details:not(.yt-kutu) .dosya-alan")?.ayarla?.(foto); alanDoldur("#fk-rol", s.rol); }
  bildir("Aynı ayarlar Pro'daki Fikir ekranında açıldı: bütün teknik ayarlar burada.");
}

window.BASIT_GOREV = window.BASIT_GOREV || {};
window.BASIT_GOREV.kapak = (kok) => ac(kok).catch((e) => bildir(e.message, true));
