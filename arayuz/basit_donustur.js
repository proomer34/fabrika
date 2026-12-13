// Basit mod: "🔮 Videomu dönüştür" — Pro'daki Dönüştür sekmesinin (arayuz/donustur.js + donustur.py) rehberli hâli.
// Hiçbir ayar yalnız yazıyla seçilmez: ne olacağı önce/sonra döngüleriyle, stil örnek görselleriyle, kırpma canlı oynatıcıyla.
// Arka uç aynı: /api/donustur/* (teklif = Pro'nun teklifi, satın alma onayıyla). Kademeler: /api/basit/donustur/kademeler.
import * as THREE from "three";
import { FABRIKA, pozUygula } from "./kil.js";

const K = window.basitKit;
const EN_AZ = 4, EN_FAZLA = 30;
const D = { sec: null, video: null, bilgi: null, bas: 0, son: 0, hedef: { kare: null, katmanlar: [] }, kisiTespit: [], oneri: null, kademe: null };
const sel = () => K.B.secim;

const NE = [
  { id: "stil", ad: "Başka bir tarzda olsun", alt: "Çizgi film, suluboya, kil… Hareket aynı kalır.", klip: "/arayuz/ornek/donustur_stil.mp4", gecis: 0.8 },
  { id: "nesne", ad: "İçindeki bir şeyi değiştir", alt: "Arabayı karavan yap, kupayı değiştir. Gerisi aynı kalır.", klip: "/arayuz/ornek/donustur_nesne.mp4", gecis: 0.8 },
  { id: "kisi", ad: "Kişiyi ben / başka biri yapayım", alt: "Aynı hareketleri kayıtlı bir kişi yapsın.", kisi: true },
  { id: "oto", ad: "Sen anla", alt: "Ne istediğini yaz; ne yapılacağını o seçsin (ücretsiz öneri).", klip: "/arayuz/ornek/donustur_oto.mp4", gecis: 0.5 },
];
const MOD = { stil: "stil", nesne: "nesne", kisi: "hareket" };
const ORNEK = {
  stilEk: ["Renkler daha canlı olsun", "Gün batımı ışığı olsun", "Arka plan sade kalsın", "Yüzler değişmesin"],
  neyi: ["kırmızı araba", "masadaki kupa", "adamın tişörtü", "arkadaki tabela", "köpek"],
  yerine: ["yeşil bir karavan", "sarı bir okul otobüsü", "mavi bir seramik kupa", "logosuz beyaz bir tişört", "turuncu bir kedi"],
  kisiEk: ["Her şey aynı kalsın, sadece kişi değişsin", "Mekân sahil olsun", "Takım elbise giysin", "Gece olsun, sokak lambaları yansın"],
  oto: ["Videoyu kil animasyonuna çevir", "Arabayı yeşil karavan yap", "Kışa çevir, her yer karla kaplı olsun",
    "Gece yap, neon ışıklar yansın", "Videodaki kişi ben olayım, mekân sahil olsun"],
};
const KALITE = [
  { id: "hizli", simge: "⚡", ad: "Hızlı deneme", alt: "Düşük çözünürlük, en ucuzu. Önce bununla dene." },
  { id: "dengeli", simge: "⚖️", ad: "Dengeli", alt: "Paylaşmaya yeter, önerilen." },
  { id: "eniyi", simge: "💎", ad: "En iyi", alt: "En yüksek kalite, daha pahalı." },
];

// ---------- küçük parçalar ----------
const ciplerYap = (alan, liste) => h("div", { class: "b-cipler" }, ...liste.map((o) => h("button", { type: "button", class: "b-cip",
  onclick: () => { alan.value = o; alan.dispatchEvent(new Event("input")); } }, o)));
function yaziKutusu(id, placeholder, ornekler, satir = 2) {
  const t = h("textarea", { id, rows: satir, placeholder });
  return { t, kutu: h("div", {}, t, ciplerYap(t, ornekler), h("div", { class: "is-alt" }, K.sesliYaz(t))) };
}
function onceSonraKlip(x) {
  if (x.kisi) return h("div", { class: "b-gorsel bd-klip" }, h("canvas", { width: 320, height: 182, "data-bd-kisi": "1" }), h("span", { class: "bd-etiket" }, "Önce"));
  const v = h("video", { src: x.klip, autoplay: true, loop: true, playsinline: true, preload: "auto" });
  v.muted = true;
  const et = h("span", { class: "bd-etiket" }, "Önce");
  v.addEventListener("timeupdate", () => { const s = v.currentTime >= x.gecis; et.textContent = s ? "Sonra" : "Önce"; et.classList.toggle("sonra", s); });
  return h("div", { class: "b-gorsel bd-klip" }, v, et);
}

// "Kişiyi değiştir" kartı: aynı yürüyüş, sağdan sola geçen çizgiyle gri kil kişi → renkli başka kişi (Three.js, ücretsiz)
let KR = null, KDONGU = null;
function kisiSahne() {
  if (KR) return KR;
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setSize(320, 182); renderer.setPixelRatio(1);
  const scene = new THREE.Scene(); scene.background = new THREE.Color(0xdfe3ea);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f99, 1.6));
  const gunes = new THREE.DirectionalLight(0xffffff, 1.4); gunes.position.set(4, 8, 6); scene.add(gunes);
  const zemin = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.MeshStandardMaterial({ color: 0xc9ced8, roughness: 1 }));
  zemin.rotation.x = -Math.PI / 2; scene.add(zemin);
  const agac = FABRIKA.agac(); agac.position.set(-2.2, 0, -2.5); scene.add(agac);
  const kil = FABRIKA.insan(), renkli = FABRIKA.insan();
  const RENK = { kafa: 0xe0ac80, govde: 0x2f6fe4, bacak: 0x27314a, kol: 0x2f6fe4, el: 0xe0ac80 };
  renkli.traverse((m) => {
    if (!m.isMesh) return;
    let ad = m.name, p = m.parent;
    while (!ad && p) { ad = p.name; p = p.parent; }
    const r = /kafa/.test(ad) ? RENK.kafa : /govde/.test(ad) ? RENK.govde : /Bacak|Diz/.test(ad) ? RENK.bacak : /Dirsek/.test(ad) ? RENK.el : /Kol/.test(ad) ? RENK.kol : RENK.kafa;
    m.material = m.material.clone(); m.material.color.setHex(r);
  });
  const sac = new THREE.Mesh(new THREE.SphereGeometry(0.13, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2), new THREE.MeshStandardMaterial({ color: 0x3b2414, roughness: 0.9 }));
  sac.position.set(0, 0.18, -0.01); renkli.getObjectByName("bas").add(sac);
  scene.add(kil, renkli);
  const camera = new THREE.PerspectiveCamera(40, 320 / 182, 0.05, 100); camera.position.set(0.6, 1.4, 4.2); camera.lookAt(0, 1, 0);
  KR = { renderer, scene, camera, kil, renkli };
  return KR;
}
function kisiDongusu() {
  cancelAnimationFrame(KDONGU);
  const tuvaller = [...document.querySelectorAll("#basit canvas[data-bd-kisi]")];
  if (!tuvaller.length) return;
  const { renderer, scene, camera, kil, renkli } = kisiSahne();
  const bas = performance.now();
  const adim = () => {
    if (!tuvaller.some((c) => c.isConnected) || $("#basit").classList.contains("gizli")) return;
    const s = (performance.now() - bas) / 1000, t = s % 2;
    for (const o of [kil, renkli]) { o.rotation.y = 0.5; pozUygula(o, "ayakta", s * 7, true); }
    const W = 320, H = 182, x = Math.round(W * Math.min(1, Math.max(0, (t - 0.5) / 0.6)));
    renderer.setScissorTest(true);
    kil.visible = true; renkli.visible = false; renderer.setScissor(x, 0, W - x, H); renderer.render(scene, camera);
    kil.visible = false; renkli.visible = true; renderer.setScissor(0, 0, x, H); renderer.render(scene, camera);
    renderer.setScissorTest(false);
    for (const c of tuvaller) {
      if (!c.isConnected) continue;
      const g = c.getContext("2d"); g.drawImage(renderer.domElement, 0, 0, c.width, c.height);
      g.fillStyle = "#fff"; g.fillRect(x * c.width / W - 1, 0, 2, c.height);
      const et = c.parentElement.querySelector(".bd-etiket");
      if (et) { et.textContent = t >= 0.8 ? "Sonra" : "Önce"; et.classList.toggle("sonra", t >= 0.8); }
    }
    KDONGU = requestAnimationFrame(adim);
  };
  adim();
}

// ---------- ana akış ----------
async function ac(kok) {
  D.sec = D.sec || await api("/api/donustur/secenekler");
  await karakterleriGetir().catch(() => {});
  K.B.secim = { dn_kaynak: "yukle", dn_ne: null, dn_stil: null, dn_kalite: "dengeli", dn_ses: true, dn_kisi: null };
  Object.assign(D, { video: null, bilgi: null, bas: 0, son: 0, hedef: { kare: null, katmanlar: [] }, kisiTespit: [], oneri: null, kademe: null, nesneler: null, nesneKare: null, secNesne: null });
  const neKartlari = K.kartlar("dn_ne", NE, (x) => [onceSonraKlip(x), h("b", {}, x.ad), h("small", {}, x.alt)]);
  neKartlari.classList.add("bd-ne");
  neKartlari.addEventListener("click", () => { D.oneri = null; neAyarCiz(); degisti(); });
  const kaynakKart = K.kartlar("dn_kaynak", [
    { id: "yukle", simge: "📱", ad: "Videomu yükle", alt: "Bilgisayardan ya da telefondan" },
    { id: "album", simge: "🖼", ad: "Albümümden", alt: "Daha önce yaptıkların" },
    { id: "link", simge: "🔗", ad: "Link yapıştır", alt: "YouTube, Instagram, TikTok…" },
    { id: "hareket", simge: "🕺", ad: "Kayıtlı hareketlerim", alt: "Sakladığın klipler" },
  ], (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt)]);
  kaynakKart.classList.add("bd-kaynaklar");
  kaynakKart.addEventListener("click", kaynakAlanCiz);
  const ses = K.kartlar("dn_ses", [{ id: true, ad: "🔊 Orijinal ses kalsın", alt: "Konuşma, müzik aynen kalır" }, { id: false, ad: "🔇 Ses olmasın", alt: "Sessiz video" }],
    (x) => [h("b", {}, x.ad), h("small", {}, x.alt)]);
  kok.replaceChildren(
    K.ust("🔮 Videomu dönüştür"),
    h("p", { class: "ipucu bd-giris" }, "Videondaki hareket, kamera ve zamanlama aynen kalır; görünüşü değişir."),
    K.soru(1, "Hangi video?", "4 ile 30 saniye arası bir klip en iyisi. Uzunsa bir sonraki adımda kısaltırsın (ücretsiz).",
      kaynakKart, h("div", { id: "bd-kaynak-alan" })),
    K.soru(2, "Hangi kısmı?", "Çubuğun iki ucundaki tutamakları sürükle. Seçtiğin kısım dönüşür; süre ve fiyat anında değişir.",
      h("div", { id: "bd-kirp" }, h("p", { class: "ipucu" }, "Önce bir video seç."))),
    K.soru(3, "Ne olsun?", "Kartlardaki küçük videolar sonucun nasıl olacağını gösteriyor.", neKartlari, h("div", { id: "bd-ne-ayar" })),
    K.soru(4, "Ses", null, ses),
    K.soru(5, "Kalite", "Önce hızlı denemeyle bak; beğenirsen sonuçtan tek tıkla daha iyisini yap.", h("div", { id: "bd-kalite" }, h("p", { class: "ipucu" }, "Video ve ne olacağı seçilince fiyatlar burada."))),
    h("div", { class: "b-yap" },
      h("button", { class: "ana-buton b-yap-dugme", id: "bd-yap", onclick: yap }, "🔮 Dönüştür"),
      h("button", { class: "kucuk", onclick: prodaAc, title: "Aynı ayarlarla Pro'daki Dönüştür ekranını aç: model tablosu, fırça, hareket kaydetme… hepsi orada" }, "⚙ Tüm ayarlar (Pro'da aç)"),
      h("div", { id: "bd-ozet", class: "ipucu" })),
    h("div", { id: "bd-sonuc" }));
  kaynakAlanCiz(); neAyarCiz(); kisiDongusu(); degisti();
}

// ---------- 1. kaynak ----------
function kaynakAlanCiz() {
  const alan = $("#bd-kaynak-alan");
  const k = sel().dn_kaynak;
  if (k === "yukle") alan.replaceChildren(dosyaAlani({ kabul: "video/*", degisince: (v) => { if (v) kaynakSec(v); } }));
  else if (k === "link") {
    const url = h("input", { id: "bd-link", placeholder: "Linki buraya yapıştır: https://…" });
    alan.replaceChildren(h("div", { class: "ses-satir" }, url, h("button", { class: "kucuk", id: "bd-link-indir", onclick: async (ev) => {
      if (!url.value.trim()) return bildir("Önce linki yapıştır", true);
      ev.target.disabled = true; ev.target.textContent = "İndiriliyor…";
      try { const b = await postJSON("/api/donustur/link", { url: url.value.trim() }); await kaynakSec(b.video, b); }
      catch (e) { bildir(e.message, true); }
      ev.target.disabled = false; ev.target.textContent = "Videoyu getir (ücretsiz)";
    } }, "Videoyu getir (ücretsiz)")), h("p", { class: "ipucu" }, "Yalnızca kullanma hakkın olan videoları kullan."));
  } else {
    alan.replaceChildren(h("p", { class: "ipucu" }, "Yükleniyor…"));
    const getir = k === "album"
      ? api("/api/isler?tur=video&limit=40").then((isler) => isler.flatMap((i) => i.dosyalar.filter((d) => d.yol && /^video|\.(mp4|mov|webm)$/i.test(d.tip || d.yol))
        .map((d) => ({ video: d.yol, ad: (i.baslik || "").slice(0, 30) }))))
      : api("/api/donustur/hareketler").then((l) => l.map((x) => ({ video: x.video, ad: `${x.ad} · ${x.sure} sn` })));
    getir.then((l) => alan.replaceChildren(l.length ? h("div", { class: "dn-izgara" }, ...l.slice(0, 40).map((x) => h("div", {
      class: "dn-galeri-oge" + (D.video === x.video ? " secili" : ""), onclick: (ev) => { $$("#bd-kaynak-alan .dn-galeri-oge").forEach((o) => o.classList.remove("secili")); ev.currentTarget.classList.add("secili"); kaynakSec(x.video); } },
      h("video", { src: x.video + "#t=0.5", preload: "metadata", muted: true, playsinline: true }), h("small", {}, x.ad))))
      : h("p", { class: "ipucu" }, k === "album" ? "Albümünde henüz video yok." : "Henüz kayıtlı hareket yok (Pro'da kaynak klibin altından kaydedilir).")))
      .catch((e) => alan.replaceChildren(h("div", { class: "hata-metin" }, e.message)));
  }
}
async function kaynakSec(yol, bilgi = null) {
  try {
    D.bilgi = bilgi || await postJSON("/api/donustur/bilgi", { video: yol });
    D.video = yol; D.bas = 0; D.son = Math.min(D.bilgi.sure, EN_FAZLA);
    D.hedef = { kare: null, katmanlar: [] }; D.kisiTespit = []; D.oneri = null; D.nesneler = null; D.nesneKare = null; D.secNesne = null;
    kirpCiz(); neAyarCiz(); degisti();
  } catch (e) { bildir(e.message, true); }
}

// ---------- 2. iki tutamaklı kırpma ----------
function kirpCiz() {
  const b = D.bilgi, max = b.sure;
  const vid = h("video", { id: "bd-video", src: D.video, autoplay: true, playsinline: true, preload: "auto" });
  vid.muted = true;
  vid.addEventListener("timeupdate", () => {
    if (vid.currentTime > D.son || vid.currentTime < D.bas - 0.3) { vid.currentTime = D.bas; vid.play().catch(() => {}); }
    oynayan.style.left = `${(vid.currentTime / max) * 100}%`;
  });
  vid.addEventListener("ended", () => { vid.currentTime = D.bas; vid.play().catch(() => {}); });
  const aralik = h("div", { class: "bd-aralik" }), oynayan = h("div", { class: "bd-oynayan" });
  const t1 = h("div", { class: "bd-tutamak", id: "bd-tut-bas", title: "Başlangıç" }), t2 = h("div", { class: "bd-tutamak", id: "bd-tut-son", title: "Bitiş" });
  const ray = h("div", { class: "bd-ray", style: b.kapak ? `background-image:url(${b.kapak})` : "" }, aralik, oynayan, t1, t2);
  const yazi = h("div", { class: "b-sure-yazi", id: "bd-kirp-yazi" });
  const konum = () => {
    const p = (x) => `${(x / max) * 100}%`;
    aralik.style.left = p(D.bas); aralik.style.width = `${((D.son - D.bas) / max) * 100}%`;
    t1.style.left = p(D.bas); t2.style.left = p(D.son);
    kirpYaz();
  };
  const surukle = (uc, tut) => {
    tut.onpointerdown = (e) => {
      e.preventDefault(); tut.setPointerCapture(e.pointerId);
      tut.onpointermove = (ev) => {
        const r = ray.getBoundingClientRect();
        const x = Math.round(Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width)) * max * 10) / 10;
        if (uc === "bas") { D.bas = Math.max(0, Math.min(x, D.son - 1)); if (D.son - D.bas > EN_FAZLA) D.son = D.bas + EN_FAZLA; vid.currentTime = D.bas; }
        else { D.son = Math.min(max, Math.max(x, D.bas + 1)); if (D.son - D.bas > EN_FAZLA) D.bas = D.son - EN_FAZLA; vid.currentTime = Math.max(D.bas, D.son - 1); }
        konum();
      };
      tut.onpointerup = () => {
        tut.onpointermove = null;
        if (D.hedef.kare) { D.hedef = { kare: null, katmanlar: [] }; if (sel().dn_ne === "nesne") neAyarCiz(); }
        degisti();
      };
    };
  };
  surukle("bas", t1); surukle("son", t2);
  $("#bd-kirp").replaceChildren(vid, ray, yazi, ...(b.uyarilar || []).map((u) => h("div", { class: "uyari" }, "⚠ " + u)));
  konum();
}
function kirpYaz() {
  const y = $("#bd-kirp-yazi"); if (!y) return;
  const s = Math.round((D.son - D.bas) * 10) / 10;
  const ok = s >= EN_AZ && s <= EN_FAZLA;
  const k = D.kademe && D.kademe[sel().dn_kalite];
  y.className = "b-sure-yazi " + (ok ? "" : "uyari");
  y.textContent = `${D.bas.toFixed(1)} → ${D.son.toFixed(1)} sn · ${s} saniye seçili` +
    (!ok ? ` — en az ${EN_AZ}, en fazla ${EN_FAZLA} saniye olmalı` : k ? ` · fiyat ≈ ${dolar(k.tutar)} (${KALITE.find((x) => x.id === sel().dn_kalite).ad})` : "");
}

// ---------- 3. ne olsun: seçime göre alt sorular ----------
let EK = null, NEYI = null, YERINE = null, ISTEK = null, URUN = null;
function neAyarCiz() {
  const kutu = $("#bd-ne-ayar"); if (!kutu) return;
  const ne = sel().dn_ne;
  EK = NEYI = YERINE = ISTEK = URUN = null;
  if (!ne) return kutu.replaceChildren();
  if (ne === "stil") {
    const kart = (s, kullanici) => {
      const gorsel = kullanici && s.gorseller && s.gorseller[0] ? h("div", { class: "b-gorsel" }, h("img", { src: s.gorseller[0], alt: "" }))
        : K.gorselVeyaYedek(`/arayuz/ornek/donustur_${s.id}.jpg`, { simge: s.simge, stil: s.renk ? `background:${s.renk}` : "" });
      return [gorsel, h("b", {}, s.ad), h("small", {}, kullanici ? "Senin tarzın" : s.aciklama || "")];
    };
    const liste = [...D.sec.kullanici_stilleri.map((s) => ({ ...s, _k: true })), ...D.sec.stiller];
    const stiller = K.kartlar("dn_stil", liste, (s) => kart(s, s._k));
    stiller.classList.add("bd-stiller");
    stiller.addEventListener("click", degisti);
    const ek = yaziKutusu("bd-stil-ek", "İstersen ekle: ör. renkler daha canlı olsun (boş bırakabilirsin)", ORNEK.stilEk);
    EK = ek.t; EK.oninput = degisti;
    kutu.replaceChildren(
      h("h4", {}, "Hangi tarz?"), h("p", { class: "ipucu" }, "Resimler aynı videonun o tarzda nasıl görüneceğini gösteriyor."), stiller,
      kendiStilim(), h("h4", {}, "Eklemek istediğin bir şey var mı?"), ek.kutu);
  } else if (ne === "nesne") {
    const neyi = yaziKutusu("bd-neyi", "Neyi değiştirelim? ör. kırmızı araba", ORNEK.neyi, 1);
    const yerine = yaziKutusu("bd-yerine", "Yerine ne gelsin? ör. yeşil bir karavan", ORNEK.yerine, 1);
    NEYI = neyi.t; YERINE = yerine.t; NEYI.oninput = YERINE.oninput = degisti;
    URUN = dosyaAlani({ degisince: degisti });
    kutu.replaceChildren(
      h("h4", {}, "Neyi değiştirelim?"),
      h("p", { class: "ipucu" }, "Videodaki şeyleri senin için buluyoruz: değişecek olana dokun. Bulamadıysa etrafına parmağınla ya da fareyle çerçeve çiz."),
      h("div", { id: "bd-hedef" }, D.video ? h("p", { class: "ipucu" }, "İlk kare hazırlanıyor…") : h("p", { class: "ipucu" }, "Önce bir video seç.")),
      neyi.kutu,
      h("h4", {}, "Yerine ne gelsin?"), yerine.kutu,
      h("details", { class: "ref-kutu" }, h("summary", { class: "ipucu" }, "📦 Elinde fotoğrafı var mı? (ürün, eşya — isteğe bağlı)"), URUN));
    if (D.video) hedefKaresi();
  } else if (ne === "kisi") {
    const kisiler = KARAKTERLER.length ? K.kartlar("dn_kisi", KARAKTERLER.map((k) => ({ id: k.id, ad: k.ad, g: k.gorseller[0] })),
      (x) => [x.g ? h("div", { class: "b-gorsel" }, h("img", { src: x.g, alt: "" })) : h("div", { class: "b-gorsel" }, h("span", {}, "🧑")), h("b", {}, x.ad)])
      : h("p", { class: "ipucu" }, "Henüz kayıtlı kişin yok. Ana ekrandaki \"🧑 Kişilerim\"den kendini ya da bir karakteri ekle, sonra buraya dön.");
    if (kisiler.addEventListener) { kisiler.classList.add("bd-kisiler"); kisiler.addEventListener("click", degisti); }
    const ek = yaziKutusu("bd-kisi-ek", "İstersen ekle: ör. mekân sahil olsun (boş bırakabilirsin)", ORNEK.kisiEk);
    EK = ek.t; EK.oninput = degisti;
    kutu.replaceChildren(h("h4", {}, "Videodaki kişi kim olsun?"),
      h("p", { class: "ipucu" }, "Tam boy, net bir fotoğrafı olan kişi en iyi sonucu verir."), kisiler,
      h("h4", {}, "Eklemek istediğin bir şey var mı?"), ek.kutu);
  } else {
    const istek = yaziKutusu("bd-istek", "Ne olsun? Düz cümleyle yaz: ör. videoyu kil animasyonuna çevir", ORNEK.oto, 3);
    ISTEK = istek.t; ISTEK.oninput = () => { D.oneri = null; oneriCiz(); degisti(); };
    kutu.replaceChildren(h("h4", {}, "Ne istiyorsun?"), istek.kutu,
      h("button", { class: "kucuk", id: "bd-oner", onclick: oner }, "✨ Ne yapacağını göster (ücretsiz)"),
      h("div", { id: "bd-oneri" }));
    oneriCiz();
  }
}
function kendiStilim() {
  const ad = h("input", { id: "bd-stil-ad", placeholder: "Tarzının adı (ör. Benim kapak tarzım)" });
  const gorseller = dosyaAlani({ coklu: true });
  return h("details", { class: "ref-kutu", id: "bd-kendi-stil" }, h("summary", { class: "ipucu" }, "🖌 Kendi tarzımı ekle (o tarzda 3–5 resim yükle · ücretsiz)"),
    h("label", {}, "Ad", ad), h("label", {}, "Bu tarzdaki 3–5 resim", gorseller),
    h("button", { class: "kucuk", onclick: async (ev) => {
      const g = gorseller.deger() || [];
      if (!ad.value.trim()) return bildir("Tarzına bir ad ver", true);
      if (g.length < 3 || g.length > 5) return bildir("3–5 resim yükle", true);
      ev.target.disabled = true; ev.target.textContent = "Resimlere bakıyor… (ücretsiz)";
      try {
        const s = await postJSON("/api/donustur/stiller", { ad: ad.value.trim(), gorseller: g });
        const st = await api("/api/donustur/stiller"); D.sec.stiller = st.hazir; D.sec.kullanici_stilleri = st.kullanici;
        sel().dn_stil = s.id; neAyarCiz(); degisti(); bildir(`"${s.ad}" tarzı kaydedildi`);
      } catch (e) { bildir(e.message, true); ev.target.disabled = false; ev.target.textContent = "Tarzı kaydet"; }
    } }, "Tarzı kaydet"));
}

// nesne: ilk kare + çerçeve çizme (Pro'daki rehber kare mantığı; dikdörtgen)
async function hedefKaresi() {
  try {
    const k = await postJSON("/api/donustur/kare", { video: D.video, zaman: D.bas });
    D.hedef.kare = k.kare; hedefCiz(); nesneleriBul(k.kare);
  } catch (e) { const el = $("#bd-hedef"); if (el) el.replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
}
// Karedeki değiştirilebilir şeyleri bul (abonelik görme, ücretsiz) → dokununca seçilir, öneriler çıkar
async function nesneleriBul(kare) {
  if (D.nesneKare === kare) return;
  D.nesneKare = kare; D.nesneler = null; D.nesneDurum = "⏳ Videodaki değiştirilebilir şeylere bakıyorum… (ücretsiz)"; hedefCiz();
  try {
    const r = await postJSON("/api/donustur/nesneler", { kare });
    if (D.nesneKare !== kare) return;
    D.nesneler = r.nesneler || []; D.nesneDurum = r.uyari || "";
  } catch (e) { D.nesneler = []; D.nesneDurum = "Nesneler bulunamadı; kendin çerçevele."; }
  hedefCiz();
}
function nesneSec(n) {
  D.hedef.katmanlar = [{ tur: "dikdortgen", ...n.kutu }];
  if (NEYI) NEYI.value = n.ad;
  D.secNesne = n; hedefCiz(); degisti();
}
function hedefCiz() {
  const yer = $("#bd-hedef"); if (!yer || !D.hedef.kare) return;
  const img = h("img", { src: D.hedef.kare, draggable: false, alt: "" });
  const tuval = h("canvas", { class: "dz-tuval" });
  const kisiKutulari = D.kisiTespit.map((k) => h("div", { class: "kisi-kutu", title: k.konum_tr,
    style: `left:${k.kutu.x * 100}%;top:${k.kutu.y * 100}%;width:${k.kutu.w * 100}%;height:${k.kutu.h * 100}%`,
    onclick: () => { D.hedef.katmanlar.push({ tur: "dikdortgen", ...k.kutu }); if (NEYI && !NEYI.value) NEYI.value = k.konum_tr; D.kisiTespit = []; hedefCiz(); degisti(); } },
  h("span", {}, String(k.no + 1))));
  const nesneKutulari = (D.nesneler || []).map((x, i) => h("div", { class: "kisi-kutu nesne-kutu" + (D.secNesne === x ? " secili" : ""), title: x.ad,
    style: `left:${x.kutu.x * 100}%;top:${x.kutu.y * 100}%;width:${x.kutu.w * 100}%;height:${x.kutu.h * 100}%`,
    onclick: () => nesneSec(x) }, h("span", {}, x.ad)));
  const sahne = h("div", { class: "dn-hedef-kutu kare-kutu bd-hedef-kutu" }, img, tuval, ...nesneKutulari, ...kisiKutulari);
  const n = D.hedef.katmanlar.length;
  const bulunan = D.nesneler === null ? h("div", { class: "ipucu" }, D.nesneDurum || "")
    : h("div", { class: "bd-nesneler" },
      D.nesneler.length ? h("span", { class: "ipucu" }, "Videoda bulduklarım — değiştirmek istediğine dokun:") : h("span", { class: "ipucu" }, D.nesneDurum || ""),
      ...D.nesneler.map((x) => h("button", { type: "button", class: "b-cip" + (D.secNesne === x ? " secili" : ""), onclick: () => nesneSec(x) }, x.ad)),
      D.secNesne && D.secNesne.oneriler.length ? h("div", { class: "bd-oneriler" }, h("span", { class: "ipucu" }, `“${D.secNesne.ad}” yerine ne olsun? Örnek:`),
        ...D.secNesne.oneriler.map((o) => h("button", { type: "button", class: "b-cip", onclick: () => { if (YERINE) { YERINE.value = o; degisti(); } } }, o))) : null);
  yer.replaceChildren(sahne, bulunan, h("div", { class: "is-alt" },
    h("span", { class: "ipucu", id: "bd-hedef-yazi" }, n ? `✓ ${n} yer işaretli` : "Henüz işaret yok"),
    h("button", { class: "kucuk", onclick: async () => {
      try { const r = await postJSON("/api/donustur/kisiler", { kare: D.hedef.kare }); D.kisiTespit = r.kisiler || [];
        bildir(r.uyari || (D.kisiTespit.length ? "Kişiler bulundu: değişecek olana dokun" : "Kişi bulunamadı")); hedefCiz(); }
      catch (e) { bildir(e.message, true); }
    } }, "👤 Kişileri kendin bul"),
    n ? h("button", { class: "kucuk", onclick: () => { D.hedef.katmanlar = []; D.secNesne = null; hedefCiz(); degisti(); } }, "Temizle") : null));
  let ciz = null;
  const boya = () => {
    const c = tuval.getContext("2d"), W = tuval.width, H = tuval.height;
    c.clearRect(0, 0, W, H); c.lineWidth = 3;
    c.strokeStyle = "#ff2020";
    for (const k of D.hedef.katmanlar) { c.strokeRect(k.x * W, k.y * H, k.w * W, k.h * H); }
    if (ciz) { const [a, b] = ciz.bas, [x, y] = ciz.son; c.setLineDash([6, 4]); c.strokeStyle = "#c6ff3d"; c.strokeRect(Math.min(a, x) * W, Math.min(b, y) * H, Math.abs(x - a) * W, Math.abs(y - b) * H); c.setLineDash([]); }
  };
  const boyut = () => { tuval.width = img.clientWidth; tuval.height = img.clientHeight; boya(); };
  img.onload = boyut; if (img.complete) setTimeout(boyut, 0);
  const nokta = (e) => { const r = tuval.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))]; };
  tuval.onpointerdown = (e) => { tuval.setPointerCapture(e.pointerId); ciz = { bas: nokta(e), son: nokta(e) }; };
  tuval.onpointermove = (e) => { if (!ciz) return; ciz.son = nokta(e); boya(); };
  tuval.onpointerup = () => {
    const c = ciz; ciz = null; if (!c) return;
    const x = Math.min(c.bas[0], c.son[0]), y = Math.min(c.bas[1], c.son[1]), w = Math.abs(c.son[0] - c.bas[0]), hh = Math.abs(c.son[1] - c.bas[1]);
    if (w < 0.01 || hh < 0.01) return boya();
    D.hedef.katmanlar.push({ tur: "dikdortgen", x, y, w, h: hh });
    hedefCiz(); degisti();
  };
}

// otomatik: abonelik modeli ne yapılacağını söyler (ücretsiz)
async function oner(ev) {
  if (!D.video) return bildir("Önce bir video seç", true);
  if (!ISTEK || !ISTEK.value.trim()) return bildir("Ne istediğini yaz ya da bir örneğe dokun", true);
  const b = ev?.target || $("#bd-oner"); b.disabled = true; b.textContent = "Düşünüyor… (ücretsiz)";
  try {
    D.oneri = await postJSON("/api/donustur/oneri", { video: D.video, bas: D.bas, son: D.son, istek: ISTEK.value, karakterler: [], referanslar: [] });
    oneriCiz(); degisti();
  } catch (e) { bildir(e.message, true); }
  b.disabled = false; b.textContent = "✨ Ne yapacağını göster (ücretsiz)";
}
function oneriCiz() {
  const k = $("#bd-oneri"); if (!k) return;
  const o = D.oneri;
  if (!o) return k.replaceChildren();
  const ne = { stil: "Videoyu başka bir tarza çevireceğim", nesne: "Videodaki bir şeyi değiştireceğim", hareket: "Hareketleri koruyup kişiyi / dünyayı değiştireceğim" }[o.mod];
  k.replaceChildren(h("div", { class: "dn-oneri-kart bd-oneri-kart" },
    h("b", {}, "💡 " + (ne || "Anladım")), o.gerekce ? h("p", { class: "ipucu" }, o.gerekce) : null,
    h("details", {}, h("summary", { class: "ipucu" }, "Yapay zekâya gidecek tarif"), h("div", { class: "prompt-kutu" }, o.prompt)),
    h("small", { class: "ipucu" }, "Beğenmezsen cümleni değiştirip tekrar dene. Bu adım ücretsiz.")));
}

// ---------- istek gövdesi (Pro'nun DonusturIstek'i) ----------
function govde() {
  const s = sel(), ne = s.dn_ne;
  const g = { mod: MOD[ne] || (D.oneri ? D.oneri.mod : "otomatik"), video: D.video, bas: D.bas, son: D.son, prompt: "",
    karakterler: [], referanslar: [], stil: null, hedef: null, kalite: "720p", ses_koru: s.dn_ses !== false, model: null };
  const ek = EK && EK.value.trim() ? " " + EK.value.trim() : "";
  if (ne === "stil") { g.stil = s.dn_stil; g.prompt = "Videoyu seçili stile çevir; hareket, kompozisyon ve zamanlama aynı kalsın." + ek; }
  else if (ne === "nesne") {
    const neyi = NEYI?.value.trim() || "", yerine = YERINE?.value.trim() || "";
    const urun = URUN?.deger();
    if (urun) g.referanslar = [{ yol: urun, rol: "nesne" }];
    const hedefi = D.hedef.katmanlar.length ? "Kırmızı çerçeveyle işaretlenen hedefi" : `Videodaki ${neyi || "hedefi"}`;
    g.prompt = `${hedefi} ${yerine || (urun ? "referanstaki ürün" : "…")} ile değiştir; kişiler, arka plan, ışık, kamera ve hareket aynı kalsın.`;
    if (D.hedef.katmanlar.length) g.hedef = { kare: D.hedef.kare, katmanlar: D.hedef.katmanlar, aciklama: neyi };
    else if (neyi) g.hedef = { kare: null, katmanlar: [], aciklama: neyi };
  } else if (ne === "kisi") {
    const k = KARAKTERLER.find((x) => x.id === s.dn_kisi);
    if (k) g.karakterler = [k.id];
    g.prompt = `${k ? "@" + etiketAdi(k.ad) : "@Kişi"} videodaki kişinin yerine geçsin; hareketi, kamerayı ve zamanlamayı birebir koru; diğer her şey aynı kalsın.` + ek;
  } else if (ne === "oto" && D.oneri) { g.prompt = D.oneri.prompt; }
  const k = D.kademe && D.kademe[s.dn_kalite];
  if (k) { g.kalite = k.kalite; g.model = k.model; }
  g.baslik = baslikYap(ne, g);
  return g;
}
function baslikYap(ne, g) {   // Albüm'de görünen kısa Türkçe ad (iç tarif değil)
  if (ne === "stil") { const st = [...(D.sec?.stiller || []), ...(D.sec?.kullanici_stilleri || [])].find((x) => x.id === g.stil); return (st ? st.ad : "Yeni") + " tarzı"; }
  if (ne === "nesne") return `${NEYI?.value.trim() || "Nesne"} → ${YERINE?.value.trim() || "ürünüm"}`;
  if (ne === "kisi") { const k = KARAKTERLER.find((x) => x.id === sel().dn_kisi); return `${k ? k.ad : "Kişi"} videoda`; }
  return (ISTEK?.value.trim() || "Videomu değiştir").slice(0, 50);
}
function eksik() {
  const s = sel();
  if (!D.video) return "Önce bir video seç (1. adım)";
  const sure = D.son - D.bas;
  if (sure < EN_AZ || sure > EN_FAZLA) return `Seçili kısım ${EN_AZ}–${EN_FAZLA} saniye olmalı (2. adım)`;
  if (!s.dn_ne) return "Ne olsun? Bir kart seç (3. adım)";
  if (s.dn_ne === "stil" && !s.dn_stil) return "Bir tarz seç";
  if (s.dn_ne === "nesne" && !(YERINE && YERINE.value.trim()) && !URUN?.deger()) return "Yerine ne geleceğini yaz";
  if (s.dn_ne === "nesne" && !D.hedef.katmanlar.length && !(NEYI && NEYI.value.trim())) return "Neyin değişeceğini çerçevele ya da yaz";
  if (s.dn_ne === "kisi" && !s.dn_kisi) return "Videodaki kişinin yerine geçecek kişiyi seç";
  if (s.dn_ne === "oto" && !D.oneri) return "\"✨ Ne yapacağını göster\"e bas";
  return null;
}

// ---------- 4. kalite kademeleri (fiyat canlı) ----------
let KZ = null, KSAYAC = 0;
function degisti() {
  if (K.B.gorev !== "donustur") return;
  const s = sel();
  const parca = [D.video && `${(D.son - D.bas).toFixed(1)} sn`, s.dn_ne && NE.find((x) => x.id === s.dn_ne).ad,
    s.dn_ne === "stil" && s.dn_stil && [...D.sec.stiller, ...D.sec.kullanici_stilleri].find((x) => x.id === s.dn_stil)?.ad,
    s.dn_ne === "kisi" && s.dn_kisi && KARAKTERLER.find((x) => x.id === s.dn_kisi)?.ad,
    s.dn_ses === false ? "sessiz" : "orijinal ses"].filter(Boolean);
  const e = eksik();
  $("#bd-ozet").textContent = (parca.length ? "Seçtiklerin: " + parca.join(" · ") : "") + (e ? `  ·  Sıradaki: ${e}` : "");
  clearTimeout(KZ); KZ = setTimeout(kademeGetir, 350);
}
async function kademeGetir() {
  const kutu = $("#bd-kalite"); if (!kutu) return;
  const s = sel();
  const sure = D.son - D.bas;
  if (!D.video || !s.dn_ne || sure < EN_AZ || sure > EN_FAZLA) { D.kademe = null; kirpYaz(); return kalitelerCiz(); }
  const no = ++KSAYAC;
  kutu.classList.add("yukleniyor");
  try {
    const g = govde();
    const r = await postJSON("/api/basit/donustur/kademeler", { ...g, model: null, mod: g.mod, tercih: D.oneri ? D.oneri.model : null });
    if (no !== KSAYAC) return;
    D.kademe = r;
  } catch (e) { if (no === KSAYAC) { D.kademe = null; kutu.replaceChildren(h("div", { class: "hata-metin" }, e.message)); kutu.classList.remove("yukleniyor"); return; } }
  kutu.classList.remove("yukleniyor");
  kalitelerCiz(); kirpYaz();
}
function kalitelerCiz() {
  const kutu = $("#bd-kalite"); if (!kutu) return;
  const f = D.kademe || {};
  // bu klipte olmayan ya da bir öncekiyle aynı olan kademe gösterilmez (aynı şeye iki kart olmasın)
  const liste = D.kademe ? KALITE.filter((x) => f[x.id]) : KALITE;
  if (D.kademe && liste.length && !liste.some((x) => x.id === sel().dn_kalite)) sel().dn_kalite = liste[0].id;
  const k = K.kartlar("dn_kalite", liste.length ? liste : KALITE, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt),
    h("span", { class: "b-fiyat" }, f[x.id] ? `≈ ${dolar(f[x.id].tutar)}` : D.kademe ? "bu klipte yok" : "—"),
    h("small", { class: "b-model" }, f[x.id] ? `${f[x.id].kalite} · ${f[x.id].ad}${f[x.id].parca > 1 ? ` · ${f[x.id].parca} parça` : ""}` : "")]);
  k.addEventListener("click", () => { kirpYaz(); });
  kutu.replaceChildren(k, D.kademe ? null : h("p", { class: "ipucu" }, "Video, kısım ve ne olacağı seçilince fiyatlar burada görünür."));
}

// ---------- yap → onay → sonuç ----------
function yap(ev) {
  const e = eksik();
  if (e) return bildir(e, true);
  if (!D.kademe || !D.kademe[sel().dn_kalite]) return bildir("Fiyatlar hesaplanıyor, birazdan tekrar dene", true);
  teklifAl(ev.target, () => postJSON("/api/donustur/teklif", govde()), (r) => izle(r.is_id));
}
async function izle(iid) {
  const kutu = $("#bd-sonuc");
  kutu.replaceChildren(h("div", { class: "bekliyor b-bekle", id: "bd-durum" }, "🔮 Video dönüşüyor… (birkaç dakika sürebilir; bu ekrandan çıkabilirsin, Albümüm'de de görünür)"));
  kutu.scrollIntoView({ behavior: "smooth", block: "center" });
  const i = await isBekle(iid, (x) => { const d = $("#bd-durum"); if (d && x.adim) d.textContent = `🔮 Dönüşüyor… adım ${x.adim.aktif}/${x.adim.toplam}`; });
  if (i.durum === "hata") return kutu.replaceChildren(hataKutusu(i));
  sonucCiz(i);
}
function sonucCiz(i) {
  const d = (i.ek || {}).donustur || {};
  const sonuc = (i.dosyalar.find((x) => x.yol && /video|\.mp4$/i.test(x.tip || x.yol)) || {}).yol;
  const kaynak = d.kaynak || D.video;
  const kV = h("video", { src: kaynak, playsinline: true, loop: true, autoplay: true, preload: "auto" });
  const sV = h("video", { src: sonuc, playsinline: true, loop: true, autoplay: true, preload: "auto" });
  kV.muted = true; sV.muted = true;
  sV.addEventListener("timeupdate", () => { if (Math.abs(kV.currentTime - sV.currentTime) > 0.15) kV.currentTime = sV.currentTime; });
  const sahne = h("div", { class: "bd-karsi" });
  let gorunum = "kaydir";
  const ciz = () => {
    if (gorunum === "yan") {
      sV.style.clipPath = "";
      sahne.className = "bd-karsi yan";
      sahne.replaceChildren(h("div", { class: "karsi-hucre" }, kV, h("span", { class: "kd-etiket sol" }, "Önce")),
        h("div", { class: "karsi-hucre" }, sV, h("span", { class: "kd-etiket sol" }, "Sonra")));
    } else {
      sahne.className = "bd-karsi";
      const cizgi = h("div", { class: "kd-cizgi" });
      const kutu = h("div", { class: "dn-kaydirici kaydirici", id: "bd-kaydirici" }, kV, sV, cizgi,
        h("span", { class: "kd-etiket sol" }, "Önce"), h("span", { class: "kd-etiket sag" }, "Sonra"));
      const ayarla = (o) => { sV.style.clipPath = `inset(0 0 0 ${o * 100}%)`; cizgi.style.left = `${o * 100}%`; };
      const tasi = (e) => { const r = kutu.getBoundingClientRect(); ayarla(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width))); };
      kutu.onpointerdown = (e) => { kutu.setPointerCapture(e.pointerId); tasi(e); kutu.onpointermove = tasi; };
      kutu.onpointerup = () => { kutu.onpointermove = null; };
      sahne.replaceChildren(kutu); ayarla(0.5);
    }
    $$("#bd-sonuc .bd-gorunum button").forEach((b) => b.classList.toggle("aktif", b.dataset.g === gorunum));
  };
  const sonra = (r) => izle(r.is_id);
  $("#bd-sonuc").replaceChildren(h("div", { class: "b-sonuc" },
    h("h3", {}, "Hazır! 🎉 ", h("small", { class: "ipucu" }, dolar(i.tutar))),
    h("div", { class: "is-alt bd-gorunum" },
      h("button", { class: "kucuk", "data-g": "kaydir", onclick: () => { gorunum = "kaydir"; ciz(); } }, "Önce / sonra kaydır"),
      h("button", { class: "kucuk", "data-g": "yan", onclick: () => { gorunum = "yan"; ciz(); } }, "Yan yana")),
    sahne,
    h("div", { class: "is-alt" },
      h("a", { class: "kucuk dugme", href: sonuc, download: "" }, "⬇ İndir"),
      d.istek ? h("button", { class: "kucuk", title: "Aynı ayarlarla en yüksek kalitede yeniden yap",
        onclick: (ev) => teklifAl(ev.target, () => postJSON("/api/donustur/teklif", { ...d.istek, kalite: "1080p" }), sonra) }, "⬆ Daha kaliteli yap") : null,
      h("button", { class: "kucuk", title: "Sonucu büyüt, netleştir",
        onclick: (ev) => teklifAl(ev.target, () => postJSON("/api/donustur/buyut", { is_id: i.id }), sonra) }, "🔍 Büyüt / netleştir"),
      h("button", { class: "kucuk", onclick: () => window.donusturKarsilastir(i) }, "⛶ Tam ekran karşılaştır"),
      h("button", { class: "kucuk", onclick: (ev) => yap(ev) }, "🔁 Bir daha yap"))));
  ciz();
}

async function prodaAc() {
  const g = govde();
  K.modAyarla("pro");
  try { await window.donusturDoldur(g); bildir("Aynı ayarlar Pro'daki Dönüştür ekranında açıldı: model tablosu ve bütün ayarlar burada."); }
  catch (e) { bildir(e.message, true); }
}

window.BASIT_GOREV.donustur = (kok) => ac(kok).catch((e) => bildir(e.message, true));
window.basitDonusturTest = { D, govde, kaynakSec };
