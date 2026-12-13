// Basit mod görevleri: 🪄 Resmimi değiştir · 🧑 Kişilerim · 🖼️ Albümüm
// Pro karşılıkları: duzenle.js (alan düzenleme, önce/sonra), Karakterler sekmesi, Galeri. Arka uç aynı (kopya yok).
const K = window.basitKit;
const B = K.B;
window.BASIT_GOREV = window.BASIT_GOREV || {};
const kok = () => $("#basit");
const etkin = (id) => B.gorev === id && !kok().classList.contains("gizli");

// ---------------- Ortak küçük parçalar ----------------
// basitKit.kartlar + kendi değişim mantığımız (basit.js'deki degisti() yalnız resim/video için çalışır)
function secKartlar(ad, liste, cizKart, onSec, secenek) {
  const kutu = K.kartlar(ad, liste, cizKart, secenek);
  kutu.addEventListener("click", (e) => { if (e.target.closest(".b-kart")) onSec(B.secim[ad]); });
  return kutu;
}
function ornekCipler(alan, liste) {
  return h("div", { class: "b-cipler" }, ...liste.map((o) => h("button", { type: "button", class: "b-cip", onclick: () => {
    alan.value = o; alan.dispatchEvent(new Event("input")); } }, o)));
}
const ornek = (ad) => `/arayuz/ornek/${ad}.jpg`;
const resimMi = (d) => d.yol && !d.metin && ((d.tip || "").startsWith("image") || /\.(png|jpe?g|webp)$/i.test(d.yol));
const videoMu = (d) => d.yol && ((d.tip || "").startsWith("video") || /\.(mp4|mov|webm)$/i.test(d.yol));
// Önce/sonra örnek kartı: "sonra" resmi bir perde gibi kendiliğinden açılıp kapanır
function onceSonraOrnek(once, sonra, yedek) {
  const kutu = h("div", { class: "b-gorsel ba-os" }, h("span", {}, yedek || ""));
  const a = h("img", { src: once, alt: "", loading: "lazy" }), b = h("img", { src: sonra, alt: "", loading: "lazy", class: "ba-os-sonra" });
  a.onerror = () => a.remove(); b.onerror = () => b.remove();
  kutu.append(a, b, h("span", { class: "ba-os-etiket sol" }, "Önce"), h("span", { class: "ba-os-etiket sag" }, "Sonra"));
  return kutu;
}
// Sürüklenebilir önce/sonra kaydırıcısı (sonuç ekranı)
function kaydirici(once, sonra) {
  const ust = h("img", { src: sonra, class: "kd-ust", draggable: false });
  const cizgi = h("div", { class: "kd-cizgi" }, h("span", { class: "ba-kd-tutamac" }, "⇆"));
  const kutu = h("div", { class: "ba-kaydirici kaydirici" }, h("img", { src: once, draggable: false }), ust, cizgi,
    h("span", { class: "kd-etiket sol" }, "Önce"), h("span", { class: "kd-etiket sag" }, "Sonra"));
  const ayarla = (o) => { ust.style.clipPath = `inset(0 0 0 ${o * 100}%)`; cizgi.style.left = `${o * 100}%`; };
  const tasi = (e) => { const r = kutu.getBoundingClientRect(); ayarla(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width))); };
  kutu.onpointerdown = (e) => { kutu.setPointerCapture(e.pointerId); tasi(e); kutu.onpointermove = tasi; };
  kutu.onpointerup = () => { kutu.onpointermove = null; };
  ayarla(0.5);
  return kutu;
}
// Albümdeki resimlerden seçim ızgarası (+ bilgisayardan yükle)
async function resimSecici(onSec, { yukle = true, secili = null } = {}) {
  const izgara = h("div", { class: "ba-kucuk-izgara" }, h("span", { class: "ipucu" }, "Albüm yükleniyor…"));
  const kutu = h("div", {}, izgara);
  if (yukle) {
    const dosya = dosyaAlani({ degisince: (v) => { if (v) onSec({ yol: v }); } });
    kutu.append(h("div", { class: "ba-yukle" }, h("b", {}, "📷 Bilgisayarımdan / telefonumdan yükle"), dosya));
  }
  let isler = [];
  try { isler = await api("/api/isler?tur=gorsel&limit=40&durum=tamamlandi"); } catch { /* boş */ }
  const ogeler = isler.flatMap((i) => i.dosyalar.map((d, n) => ({ ...d, is_id: i.id, index: n })).filter(resimMi)).slice(0, 40);
  izgara.replaceChildren(...(ogeler.length ? ogeler.map((o) => h("button", { type: "button", class: "ba-kucuk" + (o.yol === secili ? " secili" : ""),
    title: "Bu resmi seç", onclick: (e) => { izgara.querySelectorAll(".ba-kucuk").forEach((x) => x.classList.toggle("secili", x === e.currentTarget)); onSec(o); } },
  h("img", { src: o.yol, loading: "lazy", alt: "" })))
    : [h("span", { class: "ipucu" }, "Albümünde henüz resim yok — aşağıdan yükleyebilirsin.")]));
  return kutu;
}
function soruAlani(metin) { return [...$$("#basit .b-soru")].find((s) => s.querySelector("h3").textContent.includes(metin)); }
// Başka akışa geçiş: Resim/Video yap ekranını hazır seçimlerle aç
async function videoyaCevir(yol) {
  await K.uretAc("video");
  const s = soruAlani("Nereden başlasın");
  if (s) s.querySelector(".dosya-alan").ayarla(yol);
  bildir("Resim videonun ilk karesi oldu. Kameranın ne yapacağını seçip videoyu yap.");
}
async function kisiyleUret(tur, kid) {
  await K.uretAc(tur);
  const s = soruAlani("İçinde belli biri");
  if (s) s.querySelector(".secim-cipler").ayarla([kid]);
  $("#b-ne").dispatchEvent(new Event("input"));
  bildir("Kişin seçildi. Şimdi ne olsun, onu yaz.");
}
const fiyatYaz = (t) => (t === 0 ? "Ücretsiz" : t == null ? "fiyat değişken" : `≈ ${dolar(t)}`);
let YS = null;   // /api/yaratici/secenekler (görsel modelleri + fiyat)
async function modeller() { if (!YS) YS = await api("/api/yaratici/secenekler"); return YS; }
let BS = null;
async function basitSecenek() { if (!BS) BS = await api("/api/basit/secenekler"); return BS; }

// =====================================================================
// 🪄 Resmimi değiştir
// =====================================================================
const EYLEM = [
  { id: "bolge", simge: "🖌️", ad: "Bir yerini değiştir", alt: "O yeri boya, ne olsun yaz", boya: "zorunlu", yazi: true },
  { id: "sil", simge: "🧽", ad: "Bir şey sil", alt: "Sileceğin şeyi boya", boya: "zorunlu", yazi: false },
  { id: "ekle", simge: "➕", ad: "Bir şey ekle", alt: "Ne ekleneceğini yaz, istersen yerini boya", boya: "istege", yazi: true },
  { id: "arkaplan", simge: "🏞️", ad: "Arka planı değiştir", alt: "Kişi ya da ürün aynı kalır", yazi: true },
  { id: "tarz", simge: "🎨", ad: "Tarzını değiştir", alt: "Suluboya, anime, 3D…", yazi: false },
  { id: "benzer", simge: "✨", ad: "Benzerlerini yap", alt: "Aynı fikirden yeni resimler", yazi: false },
  { id: "kisi", simge: "🧑", ad: "Kişiyi değiştir", alt: "Resimdeki kişi kayıtlı kişin olsun", boya: "istege", yazi: false },
];
const EYLEM_ORNEK = {
  bolge: ["Montunun rengi mavi olsun", "Saçı kısa ve sarı olsun", "Elindeki bardak kırmızı bir kupa olsun", "Gömleği şık bir takım elbise olsun"],
  sil: ["Arkadaki insanları sil", "Bisikleti sil", "Yerdeki çöpleri sil", "Üstündeki yazıyı ve logoyu sil"],
  ekle: ["Yanına oturan bir köpek ekle", "Başına şık bir şapka ekle", "Masaya bir fincan kahve ekle", "Gökyüzüne uçan kuşlar ekle"],
  arkaplan: ["Güneşli bir kumsal ve deniz", "Karlı dağlar", "Gece şehir ışıkları", "Sade beyaz stüdyo", "Çiçekli bir bahçe"],
  tarz: ["Renkler daha canlı olsun", "Daha sıcak, nostaljik bir hava olsun"],
  benzer: ["Farklı bir pozda olsun", "Gülümsesin", "Başka bir açıdan görünsün", "Akşam ışığında olsun"],
  kisi: ["Kıyafetleri aynı kalsın", "Gülümsüyor olsun"],
};
const EYLEM_SORU = {
  bolge: ["Ne olsun?", "Boyadığın yerin yerine ne gelsin? Düz cümleyle yaz."],
  sil: ["Ne silinsin? (isteğe bağlı)", "Boyadığın şeyin adını yazarsan daha iyi siler."],
  ekle: ["Ne eklensin?", "Ne ekleneceğini ve nereye geleceğini düz cümleyle yaz."],
  arkaplan: ["Arka plan ne olsun?", "Kişi ya da ürün olduğu gibi kalır; sadece arkası değişir."],
  tarz: ["Eklemek istediğin bir şey var mı? (isteğe bağlı)", null],
  benzer: ["Ne farklı olsun? (isteğe bağlı)", "Boş bırakırsan yapay zekâ kendisi farklı bir hâlini yapar."],
  kisi: ["Eklemek istediğin bir şey var mı? (isteğe bağlı)", null],
};
const KALITE = [
  { id: "codex", ad: "Ücretsiz", simge: "🆓", alt: "ChatGPT planından · ~1 dk" },
  { id: "nano-banana", ad: "Hızlı", simge: "⚡", alt: "Birkaç saniye · en ucuz" },
  { id: "nano-banana-2", ad: "Dengeli", simge: "🌟", alt: "İyi kalite, makul fiyat" },
  { id: "nano-banana-pro", ad: "En iyi", simge: "💎", alt: "Yüz ve ayrıntıyı en iyi korur" },
];
const DG = { kaynak: null, katmanlar: [], firca: 0.06, ne: null, kisiSec: null, ekSec: null, sonuclar: [], son: null };

async function degistirAc(k, g, on = {}) {
  B.gorev = "degistir";
  Object.assign(DG, { kaynak: on.kaynak || null, katmanlar: [], sonuclar: [], son: null });
  B.secim.dg_eylem = on.eylem || null; B.secim.dg_adet = 1; B.secim.dg_stil = null;
  const [ys] = await Promise.all([modeller(), basitSecenek(), karakterleriGetir()]);
  const kaliteler = KALITE.filter((x) => ys.gorsel_modelleri.some((m) => m.id === x.id));
  if (!B.secim.dg_kalite || !kaliteler.some((x) => x.id === B.secim.dg_kalite)) B.secim.dg_kalite = kaliteler[0].id;
  DG.ne = h("textarea", { id: "ba-dg-ne", rows: 2, placeholder: "ör. Montunun rengi mavi olsun" });
  DG.kisiSec = karakterSecici({ coklu: false });
  DG.ekSec = dosyaAlani({ coklu: false });
  k.replaceChildren(K.ust("🪄 Resmimi değiştir"),
    K.soru(1, "Hangi resmi değiştirelim?", "Albümünden bir resme dokun ya da yeni bir resim yükle.",
      h("div", { id: "ba-dg-kaynak" }), await resimSecici((o) => { DG.kaynak = o.yol; DG.katmanlar = []; kaynakCiz(); adimlariCiz(); }, { secili: DG.kaynak })),
    K.soru(2, "Ne yapmak istiyorsun?", "Her kartta küçük bir örnek var: önce → sonra.",
      secKartlar("dg_eylem", EYLEM, (x) => [onceSonraOrnek(ornek("degistir_once"), ornek("degistir_" + x.id), x.simge),
        h("b", {}, `${x.simge} ${x.ad}`), h("small", {}, x.alt)], () => { DG.katmanlar = []; adimlariCiz(); })),
    h("div", { id: "ba-dg-adimlar" }));
  kaynakCiz(); adimlariCiz();
}

function kaynakCiz() {
  const yer = $("#ba-dg-kaynak");
  if (!yer) return;
  yer.replaceChildren(DG.kaynak ? h("div", { class: "ba-secilen" }, h("img", { src: DG.kaynak, alt: "" }), h("span", {}, "✓ Bu resim seçildi")) : null);
}

function adimlariCiz() {
  const yer = $("#ba-dg-adimlar");
  if (!yer) return;
  const e = EYLEM.find((x) => x.id === B.secim.dg_eylem);
  if (!DG.kaynak || !e) {
    yer.replaceChildren(h("p", { class: "ipucu ba-bekle-not" }, !DG.kaynak ? "↑ Önce bir resim seç." : "↑ Şimdi ne yapmak istediğini seç."));
    return;
  }
  let no = 3;
  const bolumler = [];
  if (e.boya) {
    bolumler.push(K.soru(no++, e.id === "sil" ? "Silinecek şeyi boya" : e.id === "kisi" ? "Değişecek kişiyi boya" : e.id === "ekle" ? "Nereye eklensin? (isteğe bağlı)" : "Değişecek yeri boya",
      e.boya === "zorunlu" ? "Parmağınla ya da fareyle o yerin üstünü boya. Sadece boyadığın yer değişir, gerisi aynen kalır."
        : "İstersen yerini boya; boyamazsan yapay zekâ uygun yeri kendisi seçer.", boyamaAlani()));
  }
  if (e.id === "tarz") {
    bolumler.push(K.soru(no++, "Hangi tarzda olsun?", "Aynı sahnenin o tarzdaki hâli.",
      secKartlar("dg_stil", BS.stiller, (x) => [K.gorselVeyaYedek(K.ornekGorsel("stil", x.id), { simge: "🎨" }), h("b", {}, x.ad)], () => {})));
  }
  if (e.id === "kisi") {
    bolumler.push(K.soru(no++, "Kim olsun?", "Kayıtlı kişilerinden birine dokun.",
      KARAKTERLER.length ? DG.kisiSec : h("div", {}, h("p", { class: "ipucu" }, "Henüz kayıtlı kişin yok."),
        h("button", { class: "kucuk", onclick: () => K.git("kisi", (k) => kisiAc(k, {})) }, "🧑 Önce bir kişi kaydet"))));
  }
  const [baslik, ipucu] = EYLEM_SORU[e.id];
  bolumler.push(K.soru(no++, baslik, ipucu || "Örneklere dokunabilirsin.", DG.ne, ornekCipler(DG.ne, EYLEM_ORNEK[e.id]),
    h("div", { class: "is-alt" }, K.sesliYaz(DG.ne))));
  if (e.id === "ekle") {
    bolumler.push(K.soru(no++, "Eklenecek şeyin fotoğrafı var mı? (isteğe bağlı)", "Kendi ürününü ya da eşyanı eklemek istiyorsan fotoğrafını yükle.", DG.ekSec));
  }
  bolumler.push(K.soru(no++, "Kaç tane?", "Birden çok seçenek görmek istersen.",
    secKartlar("dg_adet", [1, 2, 4].map((n) => ({ id: n })), (x) => [h("div", { class: "b-adet" }, "🖼".repeat(x.id)), h("b", {}, x.id === 1 ? "1 resim" : `${x.id} farklı resim`)], fiyatlariCiz)));
  bolumler.push(K.soru(no++, "Kalite", "Önce ucuzla dene, beğenirsen daha iyisini yap.", h("div", { id: "ba-dg-kalite" })));
  bolumler.push(h("div", { class: "b-yap" },
    h("button", { class: "ana-buton b-yap-dugme", id: "ba-dg-yap", onclick: degistirYap }, "🪄 Değiştir"),
    h("button", { class: "kucuk", onclick: degistirProdaAc, title: "Aynı resim ve seçimlerle Pro'daki düzenleme ekranını açar" }, "⚙ Tüm ayarlar (Pro'da aç)"),
    h("div", { class: "ipucu" }, "Önce fiyatı gösteririz; onaylamadan hiçbir şey ödenmez.")));
  bolumler.push(h("div", { id: "ba-dg-sonuc" }));
  yer.replaceChildren(...bolumler);
  if (e.id === "kisi" && KARAKTERLER.length === 1) DG.kisiSec.ayarla(KARAKTERLER[0].id);
  fiyatlariCiz();
}

function fiyatlariCiz() {
  const yer = $("#ba-dg-kalite");
  if (!yer) return;
  const adet = B.secim.dg_adet || 1;
  const liste = KALITE.map((x) => ({ ...x, m: YS.gorsel_modelleri.find((m) => m.id === x.id) })).filter((x) => x.m);
  yer.replaceChildren(secKartlar("dg_kalite", liste, (x) => {
    const birim = x.id === "codex" ? 0 : x.m.fiyat ? x.m.fiyat.birim_fiyat : null;
    return [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt),
      h("span", { class: "b-fiyat" }, fiyatYaz(birim == null ? null : birim * adet)), h("small", { class: "b-model" }, x.m.ad.replace(/\s*\(.*\)$/, ""))];
  }, () => {}));
}

// ---- Boyama: her fırça darbesi bir seçim katmanı (darbenin dış çevresi) ----
function boyamaAlani() {
  const img = h("img", { src: DG.kaynak, draggable: false, alt: "" });
  const tuval = h("canvas", { class: "ba-tuval" });
  const sahne = h("div", { class: "ba-boya-kutu" }, img, tuval);
  let ciziyor = null;
  const ciz = () => {
    const c = tuval.getContext("2d"), W = tuval.width, H = tuval.height;
    c.clearRect(0, 0, W, H);
    c.fillStyle = "rgba(198,255,61,.45)"; c.strokeStyle = "#c6ff3d"; c.lineWidth = 2;
    for (const k of DG.katmanlar) {
      c.beginPath(); k.noktalar.forEach(([x, y], i) => (i ? c.lineTo(x * W, y * H) : c.moveTo(x * W, y * H))); c.closePath(); c.fill(); c.stroke();
    }
    if (ciziyor) {
      c.strokeStyle = "rgba(198,255,61,.7)"; c.lineCap = "round"; c.lineJoin = "round"; c.lineWidth = DG.firca * Math.min(W, H) * 2;
      c.beginPath(); ciziyor.forEach(([x, y], i) => (i ? c.lineTo(x * W, y * H) : c.moveTo(x * W, y * H)));
      if (ciziyor.length === 1) c.lineTo(ciziyor[0][0] * W + 0.1, ciziyor[0][1] * H);
      c.stroke();
    }
    bilgi.textContent = DG.katmanlar.length ? `✓ ${DG.katmanlar.length} yer boyandı — sadece yeşil yerler değişecek.` : "Henüz boyamadın.";
  };
  const boyut = () => { tuval.width = img.clientWidth; tuval.height = img.clientHeight; ciz(); };
  img.onload = boyut;
  new ResizeObserver(boyut).observe(img);
  const nokta = (e) => { const r = tuval.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))]; };
  tuval.onpointerdown = (e) => { tuval.setPointerCapture(e.pointerId); ciziyor = [nokta(e)]; ciz(); };
  tuval.onpointermove = (e) => { if (ciziyor) { ciziyor.push(nokta(e)); ciz(); } };
  tuval.onpointerup = () => {
    if (!ciziyor) return;
    const k = darbeKatmani(ciziyor, DG.firca, tuval.width / Math.max(1, tuval.height));
    ciziyor = null;
    if (k) DG.katmanlar.push(k);
    ciz();
  };
  const bilgi = h("span", { class: "ipucu", id: "ba-boya-bilgi" });
  const FIRCA = [{ id: 0.03, ad: "İnce" }, { id: 0.06, ad: "Orta" }, { id: 0.11, ad: "Kalın" }];
  const fircalar = h("div", { class: "ba-firca" }, h("span", { class: "ipucu" }, "Fırça:"), ...FIRCA.map((f) => h("button", {
    type: "button", class: "kucuk" + (DG.firca === f.id ? " aktif" : ""), onclick: (ev) => {
      DG.firca = f.id; fircalar.querySelectorAll("button").forEach((b) => b.classList.toggle("aktif", b === ev.currentTarget)); } },
  h("span", { class: "ba-nokta", style: `width:${Math.round(f.id * 160)}px;height:${Math.round(f.id * 160)}px` }), f.ad)));
  return h("div", {}, sahne, h("div", { class: "is-alt ba-boya-arac" }, fircalar,
    h("button", { type: "button", class: "kucuk", onclick: () => { DG.katmanlar.pop(); ciz(); } }, "↶ Son boyamayı geri al"),
    h("button", { type: "button", class: "kucuk", onclick: () => { DG.katmanlar = []; ciz(); } }, "🧹 Hepsini temizle"), bilgi));
}
// Fırça darbesini (yarıçaplı noktalar) dışbükey çokgene çevirir → duzenle.py "maske" katmanı
function darbeKatmani(noktalar, r, oran) {
  const bulut = [];
  const adim = Math.max(1, Math.ceil(noktalar.length / 120));
  noktalar.filter((_, i) => i % adim === 0 || i === noktalar.length - 1).forEach(([x, y]) => {
    for (let a = 0; a < 12; a++) {
      const t = (a / 12) * Math.PI * 2;
      bulut.push([Math.min(1, Math.max(0, x + Math.cos(t) * r / Math.max(1, oran))), Math.min(1, Math.max(0, y + Math.sin(t) * r * Math.min(1, oran)))]);
    }
  });
  const k = disbukey(bulut);
  if (k.length < 3) return null;
  const xs = k.map((p) => p[0]), ys = k.map((p) => p[1]);
  const x = Math.min(...xs), y = Math.min(...ys), w = Math.max(...xs) - x, hh = Math.max(...ys) - y;
  if (w < 0.01 || hh < 0.01) return null;
  return { tur: "maske", x, y, w, h: hh, noktalar: k.map(([a, b]) => [+a.toFixed(4), +b.toFixed(4)]) };
}
function disbukey(p) {
  const s = [...p].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cap = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const alt = [], ust = [];
  for (const q of s) { while (alt.length >= 2 && cap(alt[alt.length - 2], alt[alt.length - 1], q) <= 0) alt.pop(); alt.push(q); }
  for (const q of s.reverse()) { while (ust.length >= 2 && cap(ust[ust.length - 2], ust[ust.length - 1], q) <= 0) ust.pop(); ust.push(q); }
  return alt.slice(0, -1).concat(ust.slice(0, -1));
}

function talimatKur(e, ne) {
  const kisi = KARAKTERLER.find((x) => x.id === DG.kisiSec.deger());
  const stil = BS.stiller.find((x) => x.id === B.secim.dg_stil);
  const ek = ne ? ` ${ne}` : "";
  switch (e.id) {
    case "bolge": return ne;
    case "sil": return `Remove ${ne ? `this: "${ne}"` : "the selected object"} completely and fill the area naturally, as if it was never there.`;
    case "ekle": return `Add this naturally into the scene${DG.katmanlar.length ? " inside the selected area" : ""}, matching light, scale and perspective: ${ne}`;
    case "arkaplan": return `Replace only the background with: ${ne}. Keep the main person or product, pose, clothing and the light on them exactly the same.`;
    case "tarz": return `Restyle the whole image as: ${stil ? stil.ek : "a different art style"}. Keep the same composition, people and objects.${ek}`;
    case "benzer": return `Create a fresh variation of this image: same subject, same style and mood, but a different pose, angle or composition.${ek}`;
    case "kisi": return `Replace the person${DG.katmanlar.length ? " in the selected area" : ""} with @${etiketAdi(kisi.ad)} (identity reference), keeping the same pose, clothing and scene.${ek}`;
    default: return ne;
  }
}
function degistirGovde() {
  const e = EYLEM.find((x) => x.id === B.secim.dg_eylem);
  const ne = DG.ne.value.trim();
  if (!DG.kaynak) throw new Error("Önce bir resim seç.");
  if (e.boya === "zorunlu" && !DG.katmanlar.length) throw new Error(e.id === "sil" ? "Silinecek şeyin üstünü boya." : "Değişecek yerin üstünü boya.");
  if (e.yazi && !ne) throw new Error("Ne olsun, kısaca yaz (ya da bir örneğe dokun).");
  if (e.id === "tarz" && !B.secim.dg_stil) throw new Error("Bir tarz seç.");
  if (e.id === "kisi" && !DG.kisiSec.deger()) throw new Error("Kayıtlı kişilerinden birini seç.");
  const ekYol = e.id === "ekle" ? DG.ekSec.deger() : null;
  return { kaynak: DG.kaynak, talimat: talimatKur(e, ne), bolge: DG.katmanlar.length ? { katmanlar: DG.katmanlar } : null,
    model: B.secim.dg_kalite, adet: B.secim.dg_adet || 1, rehber: true,
    karakterler: e.id === "kisi" ? [DG.kisiSec.deger()] : [], referanslar: ekYol ? [{ yol: ekYol, rol: "nesne" }] : [] };
}
function degistirYap(ev) {
  let g;
  try { g = degistirGovde(); } catch (e) { return bildir(e.message, true); }
  DG.son = g;
  teklifAl(ev.currentTarget || ev.target, () => postJSON("/api/duzenle/teklif", g), async (r) => {
    const yer = $("#ba-dg-sonuc");
    yer.replaceChildren(h("div", { class: "bekliyor b-bekle" }, "🪄 Değiştiriliyor… (bu ekrandan çıkabilirsin; sonuç Albümüm'de de görünür)"));
    yer.scrollIntoView({ behavior: "smooth", block: "center" });
    const i = await isBekle(r.is_id);
    if (!yer.isConnected) return;
    if (i.durum === "hata") return yer.replaceChildren(hataKutusu(i));
    DG.sonuclar = i.dosyalar.filter(resimMi);
    sonucCiz(g.kaynak, DG.sonuclar[0] && DG.sonuclar[0].yol);
  });
}
function sonucCiz(once, secili) {
  const yer = $("#ba-dg-sonuc");
  if (!yer || !secili) return;
  yer.replaceChildren(h("div", { class: "b-sonuc" },
    h("h3", {}, "Hazır! 🎉 Çizgiyi sürükleyip önce/sonra karşılaştır"),
    ...DG.sonuclar.filter((d) => d.uyari).map((d) => h("div", { class: "not" }, "⚠ " + d.uyari)),
    kaydirici(once, secili),
    DG.sonuclar.length > 1 ? h("div", { class: "ba-kucuk-izgara ba-sonuc-sec" }, ...DG.sonuclar.map((d) => h("button", {
      type: "button", class: "ba-kucuk" + (d.yol === secili ? " secili" : ""), onclick: () => sonucCiz(once, d.yol) }, h("img", { src: d.yol, alt: "" })))) : null,
    h("div", { class: "is-alt ba-sonuc-dugme" },
      h("a", { class: "kucuk dugme", href: secili, download: "" }, "⬇ İndir"),
      h("button", { class: "kucuk", onclick: () => { degistirAc(kok(), null, { kaynak: secili }); window.scrollTo({ top: 0 }); } }, "🪄 Bunu da değiştir"),
      h("button", { class: "kucuk", onclick: () => videoyaCevir(secili) }, "🎬 Videoya çevir"),
      h("button", { class: "kucuk", onclick: (ev) => degistirYap(ev) }, "🔁 Bir daha dene"),
      h("button", { class: "kucuk", onclick: () => K.gorevAc("album") }, "🖼️ Albümüme git"))));
}
async function degistirProdaAc() {
  let g;
  try { g = degistirGovde(); } catch { g = { kaynak: DG.kaynak, talimat: DG.ne.value, bolge: DG.katmanlar.length ? { katmanlar: DG.katmanlar } : null, model: B.secim.dg_kalite }; }
  if (!g.kaynak) return bildir("Önce bir resim seç.", true);
  K.modAyarla("pro"); sekmeAc("galeri");
  duzenleAc(g.kaynak);
  for (let n = 0; n < 50 && !$("#dz-talimat"); n++) await new Promise((r) => setTimeout(r, 100));
  if (g.bolge && window.duzenleKatmanAyarla) window.duzenleKatmanAyarla(g.bolge.katmanlar);
  for (let n = 0; n < 50 && !$("#dz-talimat"); n++) await new Promise((r) => setTimeout(r, 100));
  if ($("#dz-talimat")) $("#dz-talimat").value = g.talimat || "";
  if ($("#dz-model") && g.model) $("#dz-model").value = g.model;
  bildir("Aynı resim ve seçimler Pro'daki düzenleme ekranında açıldı.");
}
window.BASIT_GOREV.degistir = (k, g) => degistirAc(k, g).catch((e) => bildir(e.message, true));
window.basitDegistir = (yol) => K.git("degistir", (k) => degistirAc(k, null, { kaynak: yol }));

// =====================================================================
// 🧑 Kişilerim
// =====================================================================
const KS = { dosyalar: [], ad: null, tanim: null, albumSecim: null, son: null };
const FOTO_IPUCU = [
  { id: "iyi", iyi: true, ad: "Böyle olsun", alt: "Yüz net, tek kişi, ışık önden" },
  { id: "bulanik", ad: "Bulanık olmasın", alt: "Titrek, odak dışı fotoğraf" },
  { id: "kalabalik", ad: "Kalabalık olmasın", alt: "Fotoğrafta sadece o kişi olsun" },
  { id: "karanlik", ad: "Karanlık olmasın", alt: "Arkadan ışık yüzü karartır" },
  { id: "uzak", ad: "Uzaktan olmasın", alt: "Gözlük, şapka yüzü saklar" },
];
const TANIM_ORNEK = ["30 yaşında, kısa siyah saçlı, sakallı, güler yüzlü bir adam", "Uzun kızıl saçlı, çilli, gözlüklü genç bir kadın",
  "Beyaz saçlı, sıcak gülümsemeli, önlüklü yaşlı bir fırıncı teyze", "Sporcu görünümlü, kısa sarı saçlı bir genç"];
const AD_ORNEK = ["Ben", "Annem", "Ayşe", "Fırıncı teyze"];

async function kisiAc(k, g) {
  B.gorev = "kisi";
  B.secim.ks_yol = null; B.secim.ks_adet = B.secim.ks_adet || 2; B.secim.ks_kalite = B.secim.ks_kalite || "nano-banana";
  KS.dosyalar = [];
  await Promise.all([karakterleriGetir(), modeller()]);
  KS.ad = h("input", { id: "ba-ks-ad", placeholder: "ör. Ayşe", maxlength: 40 });
  KS.tanim = h("textarea", { id: "ba-ks-tanim", rows: 2, placeholder: "ör. 30 yaşında, kısa siyah saçlı, güler yüzlü bir adam" });
  k.replaceChildren(K.ust("🧑 Kişilerim"),
    h("div", { id: "ba-ks-liste" }),
    h("div", { id: "ba-ks-adaylar" }),
    K.soru("+", "Yeni kişi: kimi kaydedelim?", "Kaydettiğin kişiyi sonra her resimde ve videoda aynı yüzle kullanırsın.",
      secKartlar("ks_yol", [
        { id: "foto", ad: "📷 Kendi fotoğraflarım", alt: "Kendinin ya da bir tanıdığının fotoğrafı", g: "kisi_iyi" },
        { id: "ai", ad: "✨ Yapay zekâ benim için yaratsın", alt: "Tarif et, birkaç yüz seçeneği gelsin", g: "kisi_ai" },
        { id: "album", ad: "🖼️ Albümümdeki bir resimden", alt: "Daha önce yaptığın bir resimdeki kişi", g: null },
      ], (x) => [x.g ? K.gorselVeyaYedek(ornek(x.g), { simge: "🧑" }) : h("div", { class: "b-gorsel" }, h("span", {}, "🖼️")), h("b", {}, x.ad), h("small", {}, x.alt)],
      () => yeniKisiCiz())),
    h("div", { id: "ba-ks-yeni" }),
    h("div", { class: "b-yap" }, h("button", { class: "kucuk", onclick: () => { K.modAyarla("pro"); sekmeAc("karakterler"); } }, "⚙ Tüm ayarlar (Pro'da aç)")));
  kisileriCiz(); adaylariCiz();
}

function kisileriCiz() {
  const yer = $("#ba-ks-liste");
  if (!yer) return;
  if (!KARAKTERLER.length) return yer.replaceChildren(h("p", { class: "ipucu ba-bekle-not" }, "Henüz kayıtlı kişin yok. Aşağıdan ilk kişini kaydet."));
  yer.replaceChildren(h("h3", { class: "ba-alt-baslik" }, `Kayıtlı kişilerin (${KARAKTERLER.length})`),
    h("div", { class: "ba-kisiler" }, ...KARAKTERLER.map(kisiKarti)));
}
function kisiKarti(k) {
  const dosya = h("input", { type: "file", accept: "image/*", multiple: true, class: "gizli" });
  dosya.onchange = async () => {
    const fd = new FormData(); for (const f of dosya.files) fd.append("dosyalar", f);
    try { await api(`/api/karakterler/${k.id}/gorsel`, { method: "POST", body: fd }); bildir("Fotoğraf eklendi"); await karakterleriGetir(); kisileriCiz(); }
    catch (e) { bildir(e.message, true); }
  };
  return h("div", { class: "ba-kisi", "data-kisi": k.id },
    h("div", { class: "ba-kisi-foto" }, k.gorseller[0] ? h("img", { src: k.gorseller[0], alt: "" }) : h("span", {}, "🧑")),
    k.gorseller.length > 1 ? h("div", { class: "ba-kisi-diger" }, ...k.gorseller.slice(1, 6).map((g) => h("img", { src: g, alt: "" }))) : null,
    h("b", { class: "ba-kisi-ad" }, k.ad),
    h("small", { class: "ipucu" }, `${k.gorseller.length} fotoğraf`),
    h("div", { class: "ba-kisi-dugme" },
      h("button", { class: "ana-buton", onclick: () => kisiyleUret("resim", k.id) }, "🎨 Bununla resim yap"),
      h("button", { class: "ana-buton", onclick: () => kisiyleUret("video", k.id) }, "🎬 Bununla video yap")),
    h("div", { class: "is-alt" },
      h("button", { class: "kucuk ba-kit-ac", title: "Filmde hep aynı kalsın: görünüş, imza kıyafet, ses, karakter sayfası",
        onclick: (ev) => window.kitPanelAc?.(k, ev.currentTarget, () => { if (etkin("kisi")) kisileriCiz(); }) }, "🪪 Kimlik kartı" + (k.kit?.sayfa ? " ✓" : "")),
      h("button", { class: "kucuk", title: "Aynı kişinin önden, yandan, çaprazdan görünümleri", onclick: (ev) => aciCogalt(k, ev.currentTarget) }, "🔄 Farklı açılardan çoğalt"),
      dosya, h("button", { class: "kucuk", onclick: () => dosya.click() }, "➕ Fotoğraf ekle"),
      h("button", { class: "kucuk tehlike", onclick: async () => {
        if (!confirmSil(k.ad)) return;
        try { await api(`/api/karakterler/${k.id}`, { method: "DELETE" }); bildir(`${k.ad} silindi`); await karakterleriGetir(); kisileriCiz(); }
        catch (e) { bildir(e.message, true); }
      } }, "🗑 Sil")));
}
// 🔄 Farklı açılardan çoğalt: önce model + görünüm seçilir (fiyatlarıyla), sonra onay
async function aciCogalt(k, buton) {
  if (!k.gorseller.length) return bildir("Önce bir fotoğraf ekle.", true);
  const yer = buton.closest(".ba-kisiler") || buton.closest(".ba-aci-oneri") || buton.parentElement;   // tam genişlikte, listenin altında
  const eski = document.querySelector(".ba-aci-panel"); if (eski) { eski.remove(); if (eski.dataset.kisi === k.id) return; }
  B.secim.aci_gorunum ??= "sayfa";   // model: ilk hazır olan (ücretsiz varsa o)
  const fiyatYeri = h("div", {}, h("p", { class: "ipucu" }, "Fiyatlar hesaplanıyor…"));
  const panel = h("div", { class: "ba-aci-panel", "data-kisi": k.id },
    h("b", {}, `🔄 ${k.ad}: farklı açılar`),
    h("div", { class: "ipucu" }, "Nasıl olsun?"),
    secKartlar("aci_gorunum", [{ id: "sayfa", ad: "Tek sayfada 3 görünüm", alt: "Önden · çapraz · yan, yan yana" },
      { id: "ayri", ad: "3 ayrı resim", alt: "Her açı ayrı — videoda yüz daha tutarlı" }],
    (x) => [h("b", {}, x.ad), h("small", {}, x.alt)], () => fiyatCiz()),
    h("div", { class: "ipucu" }, "Hangi model çizsin?"), fiyatYeri,
    h("div", { class: "is-alt" },
      h("button", { class: "ana-buton", id: "ba-aci-basla", onclick: (ev) => aciBaslat(k, ev.currentTarget) }, "🔄 Çoğalt"),
      h("button", { class: "kucuk", onclick: () => panel.remove() }, "Vazgeç")));
  async function fiyatCiz() {
    let liste = [];
    try { liste = await postJSON(`/api/karakterler/${k.id}/aci-fiyatlar`, { gorunum: B.secim.aci_gorunum }); } catch (e) { return fiyatYeri.replaceChildren(h("p", { class: "ipucu" }, e.message)); }
    liste = liste.filter((x) => x.hazir);
    if (!liste.some((x) => x.id === B.secim.aci_model)) B.secim.aci_model = liste[0]?.id;
    fiyatYeri.replaceChildren(secKartlar("aci_model", liste, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt),
      h("span", { class: "b-fiyat" }, x.tutar === 0 ? "Ücretsiz" : x.tutar != null ? `≈ ${dolar(x.tutar)}` : "…"), h("small", { class: "b-model" }, x.model || "")], () => {}));
  }
  yer.after(panel); fiyatCiz();
  panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}
function aciBaslat(k, buton) {
  teklifAl(buton, () => postJSON(`/api/karakterler/${k.id}/aci-teklif`, { model: B.secim.aci_model, gorunum: B.secim.aci_gorunum }), async (r) => {
    document.querySelector(".ba-aci-panel")?.remove();
    bildir("Farklı açılar hazırlanıyor; bitince kişine kendiliğinden eklenecek.");
    const i = await isBekle(r.is_id);
    if (i.durum === "hata") return bildir("😕 " + hataOzet(i), true);
    await karakterleriGetir();
    if (etkin("kisi")) kisileriCiz();
    bildir(`${k.ad}: farklı açılar eklendi ✓`);
  });
}
async function adaylariCiz() {
  const yer = $("#ba-ks-adaylar");
  if (!yer) return;
  let isler = [];
  try { isler = await api("/api/isler?limit=60"); } catch { /* yok */ }
  const adaylar = isler.filter((i) => i.ek && i.ek.karakter_taslak && !i.ek.secildi);
  const bekleyen = adaylar.filter((i) => i.durum === "kuyrukta" || i.durum === "isleniyor");
  const hazir = adaylar.filter((i) => i.durum === "tamamlandi");
  yer.replaceChildren(
    bekleyen.length ? h("div", { class: "bekliyor b-bekle" }, `⏳ ${bekleyen.map((i) => i.ek.karakter_taslak.ad).join(", ")} için yüz seçenekleri hazırlanıyor…`) : null,
    ...hazir.map((i) => h("section", { class: "b-soru ba-aday" },
      h("h3", {}, `✨ ${i.ek.karakter_taslak.ad} için seçenekler hazır`),
      h("p", { class: "ipucu" }, "Beğendiğin yüze dokun; kişin o yüzle kaydedilir."),
      h("div", { class: "ba-aday-izgara" }, ...i.dosyalar.filter(resimMi).map((d) => h("button", { type: "button", class: "ba-aday-kart",
        onclick: async () => {
          try {
            const k = await postJSON("/api/karakterler/istan", { is_id: i.id, index: i.dosyalar.indexOf(d), ad: i.ek.karakter_taslak.ad, tanim: i.ek.karakter_taslak.tanim });
            await kaydedildi(k);
          } catch (e) { bildir(e.message, true); }
        } }, h("img", { src: d.yol, alt: "" }), h("b", {}, "Bu olsun")))))));
  if (bekleyen.length) setTimeout(() => { if (etkin("kisi")) adaylariCiz(); }, 3000);
}
function yeniKisiCiz() {
  const yer = $("#ba-ks-yeni");
  if (!yer) return;
  const yol = B.secim.ks_yol;
  const adSoru = (no) => K.soru(no, "Adı ne olsun?", "Yazarken @ ile çağırabileceğin kısa bir ad.", KS.ad,
    h("div", { class: "b-cipler" }, ...AD_ORNEK.map((o) => h("button", { type: "button", class: "b-cip", onclick: () => { KS.ad.value = o; } }, o))));
  const tanimSoru = (no, zorunlu) => K.soru(no, zorunlu ? "Nasıl biri olsun?" : "Kısaca tarif et (isteğe bağlı)",
    zorunlu ? "Yaşı, saçı, yüzü, havası… Düz cümleyle anlat." : "Resimlerde daha tutarlı çıkması için yardımcı olur.",
    KS.tanim, ornekCipler(KS.tanim, TANIM_ORNEK), h("div", { class: "is-alt" }, K.sesliYaz(KS.tanim)));
  if (yol === "foto") {
    const girdi = h("input", { type: "file", accept: "image/*", multiple: true, id: "ba-ks-dosya", class: "gizli" });
    const onizleme = h("div", { class: "ba-kucuk-izgara" });
    const ciz = () => onizleme.replaceChildren(...KS.dosyalar.map((f, n) => h("div", { class: "ba-kucuk secili" },
      h("img", { src: URL.createObjectURL(f), alt: "" }),
      h("button", { type: "button", class: "ba-kaldir", title: "Çıkar", onclick: () => { KS.dosyalar.splice(n, 1); ciz(); } }, "×"))));
    girdi.onchange = () => { KS.dosyalar.push(...girdi.files); girdi.value = ""; ciz(); };
    ciz();
    yer.replaceChildren(
      K.soru(1, "İyi fotoğraf nasıl olur?", "1–4 net yüz fotoğrafı yeter. Farklı açılardan olursa daha iyi.",
        h("div", { class: "ba-ipucu-izgara" }, ...FOTO_IPUCU.map((x) => h("div", { class: "ba-ipucu-kart" + (x.iyi ? " iyi" : " kotu") },
          K.gorselVeyaYedek(ornek("kisi_" + x.id), { simge: x.iyi ? "🙂" : "🚫" }),
          h("b", {}, (x.iyi ? "✅ " : "❌ ") + x.ad), h("small", {}, x.alt))))),
      K.soru(2, "Fotoğraflarını seç", null, girdi,
        h("button", { type: "button", class: "ana-buton", onclick: () => girdi.click() }, "📷 Fotoğraf seç"), onizleme),
      adSoru(3), tanimSoru(4, false),
      h("div", { class: "b-yap" }, h("button", { class: "ana-buton b-yap-dugme", id: "ba-ks-kaydet", onclick: fotoKaydet }, "💾 Kişiyi kaydet"),
        h("span", { class: "ipucu" }, "Kaydetmek ücretsiz.")));
  } else if (yol === "ai") {
    const kaliteler = [{ id: "nano-banana", ad: "Hızlı", simge: "⚡", alt: "En ucuz" }, { id: "nano-banana-2", ad: "Dengeli", simge: "🌟", alt: "Daha gerçekçi" },
      { id: "nano-banana-pro", ad: "En iyi", simge: "💎", alt: "En gerçekçi yüz" }]
      .map((x) => ({ ...x, m: YS.gorsel_modelleri.find((m) => m.id === x.id) })).filter((x) => x.m);
    const kaliteKutu = h("div");
    const kaliteCiz = () => kaliteKutu.replaceChildren(secKartlar("ks_kalite", kaliteler, (x) => [h("span", { class: "b-gorev-simge" }, x.simge),
      h("b", {}, x.ad), h("small", {}, x.alt), h("span", { class: "b-fiyat" }, fiyatYaz(x.m.fiyat ? x.m.fiyat.birim_fiyat * (B.secim.ks_adet || 1) : null))], () => {}));
    kaliteCiz();
    yer.replaceChildren(
      tanimSoru(1, true), adSoru(2),
      K.soru(3, "Kaç seçenek görmek istersin?", "Gelen yüzlerden beğendiğini seçersin.",
        secKartlar("ks_adet", [1, 2, 4].map((n) => ({ id: n })), (x) => [h("div", { class: "b-adet" }, "🧑".repeat(x.id)), h("b", {}, x.id === 1 ? "1 yüz" : `${x.id} farklı yüz`)], kaliteCiz)),
      K.soru(4, "Kalite", null, kaliteKutu),
      h("div", { class: "b-yap" }, h("button", { class: "ana-buton b-yap-dugme", id: "ba-ks-ai", onclick: aiYap }, "✨ Yüz seçeneklerini yap"),
        h("span", { class: "ipucu" }, "Önce fiyatı gösteririz; onaylamadan hiçbir şey ödenmez.")));
  } else if (yol === "album") {
    yer.replaceChildren(
      K.soru(1, "Hangi resimdeki kişi?", "İçinde tek bir kişinin net göründüğü bir resme dokun.", h("div", { id: "ba-ks-album" })),
      adSoru(2),
      h("div", { class: "b-yap" }, h("button", { class: "ana-buton b-yap-dugme", id: "ba-ks-albumden", onclick: albumdenKaydet }, "💾 Kişiyi kaydet")));
    resimSecici((o) => { KS.albumSecim = o; }, { yukle: false }).then((s) => $("#ba-ks-album") && $("#ba-ks-album").replaceChildren(s));
  } else yer.replaceChildren();
  if (yol) yer.scrollIntoView({ behavior: "smooth", block: "start" });
}
async function fotoKaydet(ev) {
  const ad = KS.ad.value.trim();
  if (!KS.dosyalar.length) return bildir("Önce en az bir fotoğraf seç.", true);
  if (!ad) return bildir("Kişiye bir ad ver.", true);
  const fd = new FormData();
  fd.append("ad", ad); fd.append("tanim", KS.tanim.value.trim());
  for (const f of KS.dosyalar) fd.append("dosyalar", f);
  const dugme = ev.currentTarget;
  dugme.disabled = true;
  try { await kaydedildi(await api("/api/karakterler", { method: "POST", body: fd })); }
  catch (e) { bildir(e.message, true); }
  dugme.disabled = false;
}
async function albumdenKaydet() {
  const ad = KS.ad.value.trim();
  if (!KS.albumSecim) return bildir("Önce bir resme dokun.", true);
  if (!ad) return bildir("Kişiye bir ad ver.", true);
  try { await kaydedildi(await postJSON("/api/karakterler/istan", { is_id: KS.albumSecim.is_id, index: KS.albumSecim.index, ad })); }
  catch (e) { bildir(e.message, true); }
}
function aiYap(ev) {
  const ad = KS.ad.value.trim(), tanim = KS.tanim.value.trim();
  if (!tanim) return bildir("Nasıl biri olsun, kısaca yaz (ya da bir örneğe dokun).", true);
  if (!ad) return bildir("Kişiye bir ad ver.", true);
  const m = YS.gorsel_modelleri.find((x) => x.id === B.secim.ks_kalite);
  teklifAl(ev.currentTarget, () => postJSON("/api/karakterler/ai-teklif", { ad, tanim, adet: B.secim.ks_adet || 2, endpoint: m ? m.metin : "fal-ai/nano-banana" }),
    async () => { bildir("Yüz seçenekleri hazırlanıyor…"); await adaylariCiz(); $("#ba-ks-adaylar").scrollIntoView({ behavior: "smooth", block: "start" }); });
}
async function kaydedildi(k) {
  await karakterleriGetir();
  B.secim.ks_yol = null;
  kisileriCiz(); adaylariCiz();
  $$("#basit [data-secim=ks_yol] .b-kart").forEach((x) => x.classList.remove("secili"));
  const kayitli = KARAKTERLER.find((x) => x.id === k.id) || k;
  $("#ba-ks-yeni").replaceChildren(h("section", { class: "b-sonuc ba-kaydedildi" },
    h("h3", {}, `✓ ${kayitli.ad} kaydedildi`),
    h("div", { class: "ba-aci-oneri" },
      K.gorselVeyaYedek(ornek("kisi_aci"), { simge: "🔄" }),
      h("div", {}, h("b", {}, "Bu kişiyi farklı açılardan çoğaltalım mı?"),
        h("p", { class: "ipucu" }, "Aynı yüzün önden, çaprazdan ve yandan görünümleri üretilir; videolarda yüz daha tutarlı kalır."),
        h("div", { class: "is-alt" },
          h("button", { class: "ana-buton", id: "ba-ks-aci", onclick: (ev) => aciCogalt(kayitli, ev.currentTarget) }, "🔄 Farklı açılardan çoğalt"),
          h("button", { class: "kucuk", onclick: () => kisiyleUret("resim", kayitli.id) }, "🎨 Bununla resim yap"),
          h("button", { class: "kucuk", onclick: () => kisiyleUret("video", kayitli.id) }, "🎬 Bununla video yap"))))));
  KS.ad.value = ""; KS.tanim.value = ""; KS.dosyalar = []; KS.albumSecim = null;
  $("#ba-ks-yeni").scrollIntoView({ behavior: "smooth", block: "center" });
}
window.BASIT_GOREV.kisi = (k, g) => kisiAc(k, g).catch((e) => bildir(e.message, true));

// =====================================================================
// 🖼️ Albümüm  (basit.js'deki kart id'si "albüm" — ü ile)
// =====================================================================
const AL = { filtre: "hepsi", q: "", secMod: false, secili: new Set(), isler: [], klasorler: [], fav: 0, zaman: null };

async function albumAc(k) {
  B.gorev = "albüm";
  AL.secMod = false; AL.secili.clear();
  const ara = h("input", { type: "search", id: "ba-al-ara", placeholder: "🔍 Ara: kedi, deniz, Ayşe…", value: AL.q });
  let z = null;
  ara.oninput = () => { clearTimeout(z); z = setTimeout(() => { AL.q = ara.value.trim(); albumYukle(); }, 300); };
  k.replaceChildren(K.ust("🖼️ Albümüm"),
    h("div", { class: "ba-al-ust" }, ara, h("button", { class: "kucuk ba-sec-dugme", id: "ba-al-sec", onclick: secModu }, "☑ Seç")),
    h("div", { class: "b-cipler", id: "ba-al-filtre" }),
    h("div", { id: "ba-al-cubuk" }),
    h("div", { class: "ba-al-izgara", id: "ba-al-izgara" }, h("p", { class: "ipucu" }, "Yükleniyor…")),
    h("div", { class: "b-yap" }, h("button", { class: "kucuk", onclick: () => { K.modAyarla("pro"); sekmeAc("galeri"); } }, "⚙ Tüm ayarlar (Pro'da aç)")));
  await albumYukle();
}
function sorgu() {
  const p = new URLSearchParams({ limit: 120 });
  if (AL.q) p.set("q", AL.q);
  if (AL.filtre === "resim") p.set("tur", "gorsel");
  else if (AL.filtre === "video") p.set("tur", "video");
  else if (AL.filtre === "fav") p.set("favori", "true");
  else if (AL.filtre.startsWith("k:")) p.set("klasor", AL.filtre.slice(2));
  return "/api/isler?" + p;
}
async function albumYukle() {
  try {
    const [isler, kl] = await Promise.all([api(sorgu()), api("/api/klasorler").catch(() => ({ klasorler: [], favori: 0 }))]);
    AL.isler = isler; AL.klasorler = kl.klasorler; AL.fav = kl.favori;
  } catch (e) { return bildir(e.message, true); }
  if (!etkin("albüm")) return;
  filtreCiz(); albumCiz();
  clearTimeout(AL.zaman);
  if (AL.isler.some((i) => i.durum === "kuyrukta" || i.durum === "isleniyor")) AL.zaman = setTimeout(() => { if (etkin("albüm") && !AL.secMod) albumYukle(); }, 3000);
}
function filtreCiz() {
  const cip = (id, yazi) => h("button", { type: "button", class: "b-cip" + (AL.filtre === id ? " secili" : ""), "data-filtre": id,
    onclick: () => { AL.filtre = id; AL.secili.clear(); albumYukle(); } }, yazi);
  $("#ba-al-filtre").replaceChildren(cip("hepsi", "Hepsi"), cip("resim", "🖼 Resimler"), cip("video", "🎬 Videolar"), cip("fav", `❤️ Sevdiklerim (${AL.fav})`),
    ...AL.klasorler.map((x) => cip("k:" + x.ad, `📁 ${x.ad} (${x.adet})`)));
}
function ogeler() {
  return AL.isler.flatMap((i) => {
    if (i.durum === "kuyrukta" || i.durum === "isleniyor") return [{ i, bekliyor: true }];
    if (i.durum === "hata") return [{ i, hata: true }];
    const ds = i.dosyalar.filter((d) => resimMi(d) || videoMu(d))
      .filter((d) => AL.filtre !== "resim" || resimMi(d)).filter((d) => AL.filtre !== "video" || videoMu(d));
    // toplu üretim: seçim modunda tek tek, yoksa üst üste deste
    if (ds.length > 1 && !AL.secMod) return [{ i, deste: ds }];
    return ds.map((d) => ({ i, d }));
  });
}
function albumCiz() {
  const liste = ogeler();
  const izgara = $("#ba-al-izgara");
  if (!liste.length) {
    izgara.replaceChildren(h("div", { class: "ba-bos" }, h("div", { class: "b-gorev-simge" }, "🖼️"),
      h("b", {}, AL.filtre === "hepsi" && !AL.q ? "Albümün henüz boş" : "Bu seçime uyan bir şey yok"),
      h("div", { class: "is-alt" }, h("button", { class: "ana-buton", onclick: () => K.uretAc("resim") }, "🎨 Resim yap"),
        h("button", { class: "ana-buton", onclick: () => K.uretAc("video") }, "🎬 Video yap"))));
  } else izgara.replaceChildren(...liste.map(ogeKarti));
  cubukCiz();
}
function ogeKarti(o) {
  const { i, d } = o;
  if (o.deste) return h("div", { class: "ba-oge ba-deste" },
    deste(o.deste.map((x) => x.yol), o.deste.map((x) => ogeKarti({ i, d: x })), (i.baslik || "").replace(/^Basit · /, "")),
    i.baslik ? h("small", { class: "ba-oge-baslik", title: i.baslik }, `▦ ${o.deste.length} · ` + i.baslik.replace(/^Basit · /, "")) : null);
  if (o.bekliyor) return h("div", { class: "ba-oge ba-oge-bekle" }, h("div", { class: "ba-oge-medya" }, h("span", {}, "⏳")), h("small", {}, "Hazırlanıyor… " + (i.baslik || "")));
  if (o.hata) return h("div", { class: "ba-oge ba-oge-hata" }, h("div", { class: "ba-oge-medya" }, h("span", {}, "😕")), h("small", {}, "Olmadı: " + (i.baslik || "")),
    h("div", { class: "ba-oge-dugme" }, dugme("🗑", "Sil", () => tekSil(i))));
  const video = videoMu(d), secili = AL.secili.has(d.yol);
  const medya = video ? h("video", { src: d.yol, muted: true, loop: true, playsinline: true, preload: "metadata" }) : h("img", { src: d.yol, loading: "lazy", alt: "" });
  if (video) { medya.onmouseenter = () => medya.play().catch(() => {}); medya.onmouseleave = () => medya.pause(); }
  const kart = h("div", { class: "ba-oge" + (secili ? " secili" : ""), "data-yol": d.yol },
    h("div", { class: "ba-oge-medya", onclick: () => (AL.secMod ? secimDegistir(d.yol) : tamEkran(d.yol)) }, medya,
      video ? h("span", { class: "ba-oge-rozet" }, "▶ video") : null,
      AL.secMod ? h("span", { class: "ba-sec-isaret" }, secili ? "✓" : "") : null,
      i.favori ? h("span", { class: "ba-oge-kalp" }, "❤️") : null),
    AL.secMod ? null : h("div", { class: "ba-oge-dugme" },
      dugme(i.favori ? "❤️" : "🤍", i.favori ? "Sevdim" : "Sevdim", () => favori(i), "sev"),
      h("a", { class: "ba-dugme", href: d.yol, download: "", title: "İndir" }, h("span", {}, "⬇"), h("small", {}, "İndir")),
      !video ? dugme("🪄", "Değiştir", () => K.git("degistir", (k) => degistirAc(k, null, { kaynak: d.yol })), "degistir") : null,
      !video ? dugme("🎬", "Videoya çevir", () => videoyaCevir(d.yol), "video") : null,
      tekrarlanabilir(i) ? dugme("🔁", "Bir daha yap", (ev) => birDaha(i, ev.currentTarget), "tekrar")
        : !video ? dugme("✨", "Benzerini yap", () => K.git("degistir", (k) => degistirAc(k, null, { kaynak: d.yol, eylem: "benzer" })), "benzer") : null,
      h("details", { class: "ba-daha" }, h("summary", { title: "Daha fazla" }, "⋯"),
        h("div", { class: "ba-daha-menu" },
          !video && tekrarlanabilir(i) ? h("button", { class: "kucuk", onclick: () => K.git("degistir", (k) => degistirAc(k, null, { kaynak: d.yol, eylem: "benzer" })) }, "✨ Benzerini yap") : null,
          h("button", { class: "kucuk", onclick: () => klasorSec([i.id]) }, "📁 Klasöre koy"),
          h("button", { class: "kucuk", onclick: () => detayGoster(i) }, "ℹ Nasıl yapıldı?"),
          h("button", { class: "kucuk tehlike", onclick: () => tekSil(i) }, "🗑 Sil")))),
    i.baslik ? h("small", { class: "ba-oge-baslik", title: i.baslik }, i.ek && i.ek.duzenle ? "🪄 Değiştirilmiş resim" : i.baslik.replace(/^Basit · /, "")) : null);
  return kart;
}
const dugme = (simge, yazi, fn, ad) => h("button", { type: "button", class: "ba-dugme", title: yazi, "data-dugme": ad || "", onclick: fn }, h("span", {}, simge), h("small", {}, yazi));
function tamEkran(yol) {
  GALERI_ISLER = AL.isler;   // Pro görüntüleyicisi (← → gezin, F sevdim, D indir, I detay, Esc)
  goruntuleyiciAc(yol);
}
async function favori(i) {
  try {
    await api(`/api/isler/${i.id}`, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify({ favori: !i.favori }) });
    bildir(i.favori ? "Sevdiklerinden çıkarıldı" : "❤️ Sevdiklerine eklendi");
    await albumYukle();
  } catch (e) { bildir(e.message, true); }
}
function tekSil(i) {
  if (!confirmSil(i.id)) return;
  api(`/api/isler/${i.id}`, { method: "DELETE" }).then(() => { bildir("Silindi"); ozetGuncelle(); albumYukle(); }).catch((e) => bildir(e.message, true));
}
function birDaha(i, buton) {
  teklifAl(buton, () => postJSON("/api/teklif", { endpoint: i.endpoint, girdi: i.girdi, baslik: i.baslik }),
    () => { bildir("Aynısından bir daha yapılıyor — birazdan albümde."); albumYukle(); });
}
// ---- Çoklu seçim ----
function secModu() {
  AL.secMod = !AL.secMod; AL.secili.clear();
  $("#ba-al-sec").textContent = AL.secMod ? "✕ Seçimi bitir" : "☑ Seç";
  $("#ba-al-sec").classList.toggle("aktif", AL.secMod);
  albumCiz();
}
function secimDegistir(yol) {
  AL.secili.has(yol) ? AL.secili.delete(yol) : AL.secili.add(yol);
  const k = [...$$("#ba-al-izgara .ba-oge")].find((x) => x.dataset.yol === yol);
  if (k) { k.classList.toggle("secili", AL.secili.has(yol)); k.querySelector(".ba-sec-isaret").textContent = AL.secili.has(yol) ? "✓" : ""; }
  cubukCiz();
}
const seciliIdler = () => [...new Set(AL.isler.filter((i) => i.dosyalar.some((d) => AL.secili.has(d.yol))).map((i) => i.id))];
function cubukCiz() {
  const yer = $("#ba-al-cubuk");
  if (!yer) return;
  if (!AL.secMod) return yer.replaceChildren();
  const n = AL.secili.size;
  const resimler = [...AL.secili].filter((y) => /\.(png|jpe?g|webp)$/i.test(y));
  yer.replaceChildren(h("div", { class: "ba-sec-cubuk" },
    h("b", {}, n ? `${n} seçili` : "Seçmek istediklerine dokun"),
    h("button", { class: "kucuk", onclick: () => { ogeler().forEach((o) => o.d && AL.secili.add(o.d.yol)); albumCiz(); } }, "Hepsini seç"),
    h("button", { class: "kucuk", disabled: !n || undefined, onclick: () => klasorSec(seciliIdler()) }, "📁 Klasöre koy"),
    h("button", { class: "kucuk", disabled: !n || undefined, onclick: hepsiniIndir }, "⬇ Hepsini indir"),
    h("button", { class: "kucuk", disabled: resimler.length < 2 || undefined, title: "2–6 resmi yan yana, birlikte yakınlaştırarak karşılaştır",
      onclick: () => karsilastirAc(resimler.slice(0, 6)) }, "⇆ Karşılaştır"),
    h("button", { class: "kucuk", disabled: !n || undefined, onclick: () => topluYap({ favori: true }, "❤️ Sevdiklerine eklendi") }, "❤️ Sevdim"),
    h("button", { class: "kucuk tehlike", disabled: !n || undefined, onclick: () => {
      const idler = seciliIdler();
      if (confirmSil(`${idler.length} iş`)) topluYap({ sil: true }, `${n} şey silindi`);
    } }, "🗑 Sil")));
}
async function topluYap(govde, mesaj) {
  try {
    await postJSON("/api/isler/toplu", { idler: seciliIdler(), ...govde });
    AL.secili.clear(); bildir(mesaj); ozetGuncelle(); await albumYukle();
  } catch (e) { bildir(e.message, true); }
}
async function hepsiniIndir() {
  try {
    const r = await fetch("/api/zip", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ yollar: [...AL.secili] }) });
    if (!r.ok) throw new Error((await r.json()).detail || "İndirme hazırlanamadı");
    const url = URL.createObjectURL(await r.blob());
    const a = h("a", { href: url, download: `albumum_${AL.secili.size}.zip` }); document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    bildir(`${AL.secili.size} dosya tek pakette indiriliyor`);
  } catch (e) { bildir(e.message, true); }
}
function klasorSec(idler) {
  const ad = h("input", { id: "ba-klasor-ad", placeholder: "Yeni klasör adı, ör. Tatil" });
  const tasi = async (deger) => {
    try {
      await postJSON("/api/isler/toplu", { idler, klasor: deger });
      $("#onay").classList.add("gizli");
      bildir(deger ? `📁 "${deger}" klasörüne kondu` : "Klasörden çıkarıldı");
      AL.secili.clear(); await albumYukle();
    } catch (e) { bildir(e.message, true); }
  };
  $("#onay-icerik").replaceChildren(
    AL.klasorler.length ? h("p", { class: "ipucu" }, "Bir klasöre dokun:") : null,
    h("div", { class: "b-cipler" }, ...AL.klasorler.map((k) => h("button", { class: "b-cip", onclick: () => tasi(k.ad) }, `📁 ${k.ad}`)),
      h("button", { class: "b-cip", onclick: () => tasi("") }, "Klasörden çıkar")),
    h("label", {}, "ya da yeni bir klasör aç", ad));
  $("#onay h2").textContent = `Klasöre koy (${idler.length})`;
  $("#onay-evet").disabled = false; $("#onay-evet").textContent = "Yeni klasöre koy";
  $("#onay-evet").onclick = () => { if (!ad.value.trim()) return bildir("Klasöre bir ad ver ya da yukarıdan birine dokun.", true); tasi(ad.value.trim()); };
  $("#onay").classList.remove("gizli");
}
window.BASIT_GOREV["albüm"] = (k, g) => albumAc(k, g).catch((e) => bildir(e.message, true));
window.BASIT_GOREV.album = window.BASIT_GOREV["albüm"];   // id ileride düzeltilirse de çalışsın

window.basitA = { degistirAc, kisiAc, albumAc, darbeKatmani };
