// Basit mod: terim yok, her ayar görerek seçilir. Pro ile aynı arka uç (/api/basit/* → /api/teklif).
import * as THREE from "three";
import { FABRIKA, pozUygula } from "./kil.js";

let FZ = null;
const B = { sec: null, tur: "resim", secim: {}, gorev: null };
const VARSAYILAN = { kalite: "dengeli", oran: "9:16", sure: 5, ses: true, adet: 1, kamera: "yok", stil: null, cekim: null, isik: null };

// ---------------- Mod anahtarı ----------------
const anahtar = h("div", { class: "mod-anahtar", id: "mod-anahtar", role: "tablist" },
  h("button", { "data-mod": "basit", onclick: () => modAyarla("basit") }, "Basit"),
  h("button", { "data-mod": "pro", onclick: () => modAyarla("pro") }, "Pro"));
document.querySelector("header").prepend(anahtar);

function modAyarla(m, sessiz) {
  if (m === "studyo" && window.studyoAc) return window.studyoAc();
  document.body.classList.remove("studyo");
  try { localStorage.setItem("fabrika_mod", m); } catch { /* yok */ }
  document.body.classList.toggle("basit", m === "basit");
  anahtar.querySelectorAll("button").forEach((b) => b.classList.toggle("aktif", b.dataset.mod === m));
  if (m === "basit") {
    $$(".sekme").forEach((s) => s.classList.toggle("gizli", s.id !== "basit"));
    $$("nav button").forEach((b) => b.classList.remove("aktif"));
    // açık bir görev varsa ona dön (yazılanlar kaybolmasın)
    const hedef = (location.hash.match(/^#basit\/([\w-]+)/) || [])[1] || B.sonGorev;
    if (hedef && GOREVLER.find((g) => g.id === hedef)) gorevAc(GOREVLER.find((g) => g.id === hedef), true); else anaEkran(true);
  } else {
    $("#basit").classList.add("gizli");
    B.sonGorev = B.gorev;
    const h0 = (location.hash || "#uret").slice(1);
    sekmeAc(h0.startsWith("basit") || h0.startsWith("studyo") || !document.getElementById(h0) ? "uret" : h0);
  }
  kameraDongusu();
  if (typeof rozetCiz === "function" && window.basitIsBasladi) rozetCiz();
}
window.modAyarla = modAyarla;

// ---------------- Görevler (Pro'daki her sekme bir karta karşılık gelir) ----------------
const GOREVLER = [
  { id: "resim", simge: "🎨", ad: "Resim yap", alt: "Aklındakini anlat, resmi olsun", ac: () => uretAc("resim") },
  { id: "video", simge: "🎬", ad: "Video yap", alt: "Yazıdan ya da bir resimden video", ac: () => uretAc("video") },
  { id: "degistir", simge: "🪄", ad: "Resmimi değiştir", alt: "Bir yerini değiştir, sil, ekle", pro: "galeri" },
  { id: "donustur", simge: "🔮", ad: "Videomu dönüştür", alt: "Videonu başka stile ya da kişiye çevir", pro: "donustur" },
  { id: "kisi", simge: "🧑", ad: "Kişilerim", alt: "Kendini ya da bir karakteri kaydet", pro: "karakterler" },
  { id: "sahne", simge: "🧱", ad: "Sahneyi kendim kurayım", alt: "Konuşarak 3D sahne kur, sonra video", pro: "taslak" },
  { id: "urun", simge: "🛍️", ad: "Ürün videosu", alt: "Biri ürününü anlatsın", pro: "ugc" },
  { id: "kapak", simge: "📺", ad: "Kapak / fikir", alt: "YouTube kapağı, çok fikir birden", pro: "fikir" },
  { id: "hikaye", simge: "🎞️", ad: "Hikâyemi film yap", alt: "Uzun bir hikâyeyi sahne sahne filme çevir", pro: "uret" },
  { id: "album", simge: "🖼️", ad: "Albümüm", alt: "Yaptığın her şey", pro: "galeri" },
];

// ---------------- Gezinme: her ekran adreste (#basit, #basit/video) → tarayıcının Geri tuşu çalışır ----------------
function adresYaz(hash, sessiz) {
  if (location.hash === hash) return;
  if (sessiz) history.replaceState(null, "", hash); else history.pushState(null, "", hash);
}
window.addEventListener("popstate", () => {
  if (!document.body.classList.contains("basit")) return;
  const id = (location.hash.match(/^#basit\/([\w-]+)/) || [])[1];
  const g = id && GOREVLER.find((x) => x.id === id);
  if (g) gorevAc(g, true); else anaEkran(true);
});
// Açılmış görev ekranları bellekte durur: ana ekrana / Pro'ya gidip dönünce yazdıkların, yüklediklerin, sonuçların yerinde.
const EKRANLAR = new Map();
function ekraniSakla() {
  if (!B.gorev || !EKRANLAR.has(B.gorev)) return;
  const kok = $("#basit");
  EKRANLAR.get(B.gorev).dugumler = [...kok.childNodes];
  if (B.gorev === "resim" || B.gorev === "video") EKRANLAR.get(B.gorev).durum = durumAl();
}
function anaEkran(sessiz) {
  clearTimeout(FZ); ekraniSakla(); B.gorev = null; B.sonGorev = null;
  adresYaz("#basit", sessiz === true);
  $("#basit").replaceChildren(
    h("h1", { class: "b-baslik" }, "Bugün ne yapalım?"),
    h("div", { class: "b-gorevler" }, ...GOREVLER.map((g) => h("button", { class: "b-gorev", "data-gorev": g.id, onclick: () => gorevAc(g) },
      h("span", { class: "b-gorev-simge" }, g.simge), h("b", {}, g.ad), h("small", {}, g.alt)))));
  kameraDongusu();
}
function gorevAc(g, sessiz) {
  clearTimeout(FZ);
  if (B.gorev !== g.id) ekraniSakla();
  adresYaz("#basit/" + g.id, sessiz === true);
  const sakli = EKRANLAR.get(g.id);
  if (sakli && sakli.dugumler && B.gorev !== g.id) {   // daha önce açılmıştı: aynen geri getir
    B.gorev = g.id; B.sonGorev = g.id;
    if (sakli.durum) durumKur(sakli.durum);
    $("#basit").replaceChildren(...sakli.dugumler);
    kameraDongusu(); if (g.id === "resim" || g.id === "video") degisti();
    window.BASIT_DONUS?.[g.id]?.();   // görev kendi ortak parçalarını (ör. 3D tuval) geri alsın
    window.scrollTo({ top: sakli.kaydirma || 0 });
    return;
  }
  if (B.gorev === g.id && $("#basit").childNodes.length) return;
  EKRANLAR.set(g.id, {});
  B.sonGorev = g.id;
  if (g.ac) return g.ac();
  const kayitli = (window.BASIT_GOREV || {})[g.id];   // rehberli akış başka dosyada: arayuz/basit_<görev>.js
  if (kayitli) { B.gorev = g.id; return kayitli($("#basit"), g); }
  // Bu görevin rehberli hâli henüz yok: aynı özellik Pro ekranında açılır
  document.body.classList.remove("basit");
  anahtar.querySelectorAll("button").forEach((b) => b.classList.toggle("aktif", b.dataset.mod === "pro"));
  sekmeAc(g.pro);
  bildir("Bu iş şimdilik Pro ekranında açıldı. Sol üstten Basit'e dönebilirsin.");
}

// ---------------- Mini 3D önizleme (kamera hareketi ve çekim boyutu) ----------------
let R = null;
function sahneKur() {
  if (R) return R;
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setSize(240, 150); renderer.setPixelRatio(1);
  const scene = new THREE.Scene(); scene.background = new THREE.Color(0xdfe3ea);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f99, 1.6));
  const gunes = new THREE.DirectionalLight(0xffffff, 1.4); gunes.position.set(4, 8, 6); scene.add(gunes);
  const zemin = new THREE.Mesh(new THREE.PlaneGeometry(60, 60), new THREE.MeshStandardMaterial({ color: 0xc9ced8, roughness: 1 }));
  zemin.rotation.x = -Math.PI / 2; scene.add(zemin);
  const kisi = FABRIKA.insan(); scene.add(kisi);
  const masa = FABRIKA.masa(); masa.position.set(1.6, 0, -1.2); scene.add(masa);
  const agac = FABRIKA.agac(); agac.position.set(-2.4, 0, -2.5); scene.add(agac);
  const kutu = FABRIKA.kutu([0.6, 0.6, 0.6]); kutu.position.set(-1.3, 0, 0.8); scene.add(kutu);
  const agac2 = FABRIKA.agac(); agac2.position.set(3.2, 0, -4); scene.add(agac2);
  const camera = new THREE.PerspectiveCamera(45, 240 / 150, 0.05, 100);
  R = { renderer, scene, camera, kisi };
  return R;
}
const yumusak = (t) => t * t * (3 - 2 * t);
const KAMERA_YOLU = {   // t: 0..1 → kamera konumu, bakış noktası, görüş açısı, kişi hareketi
  yok: () => ({ p: [0, 1.5, 5], b: [0, 1.1, 0] }),
  sabit: () => ({ p: [0, 1.5, 5], b: [0, 1.1, 0] }),
  "dolly-in": (t) => ({ p: [0, 1.5, 6.5 - 4.2 * yumusak(t)], b: [0, 1.3, 0] }),
  "dolly-out": (t) => ({ p: [0, 1.5 + t, 2.3 + 5.5 * yumusak(t)], b: [0, 1.2, 0] }),
  orbit: (t) => { const a = Math.PI * yumusak(t); return { p: [Math.sin(a) * 4.2, 1.6, Math.cos(a) * 4.2], b: [0, 1.1, 0] }; },
  "bullet-time": (t) => { const a = Math.PI * 2 * yumusak(t); return { p: [Math.sin(a) * 3.2, 1.3, Math.cos(a) * 3.2], b: [0, 1.1, 0], donuk: true, poz: "kosuyor" }; },
  "crane-up": (t) => ({ p: [0, 1 + 6 * yumusak(t), 5 - 1.5 * t], b: [0, 0.9, 0] }),
  "crash-zoom": (t) => ({ p: [0, 1.5, 5], b: [0, 1.55, 0], fov: t < 0.35 ? 45 - 37 * yumusak(t / 0.35) : 8 }),
  handheld: (t) => ({ p: [Math.sin(t * 31) * 0.06 + Math.sin(t * 13) * 0.05, 1.5 + Math.sin(t * 23) * 0.05, 4.5], b: [Math.sin(t * 17) * 0.05, 1.1, 0] }),
  tracking: (t) => { const x = -3 + 6 * t; return { p: [x, 1.4, 4], b: [x, 1.1, 0], kisiX: x, poz: "yuruyor" }; },
  fpv: (t) => { const s = yumusak(t); return { p: [3 - 5 * s, 6 - 5 * s, 9 - 10 * s], b: [0 - 2 * s, 1, 0 - 3 * s] }; },
  "tilt-up": (t) => ({ p: [0, 0.4, 3.2], b: [0, 0.1 + 1.6 * yumusak(t), 0] }),
};
const CEKIM_KAMERA = {
  detay: { p: [0.25, 1.62, 0.55], b: [0, 1.62, 0], fov: 30 }, yuz: { p: [0, 1.6, 1.1], b: [0, 1.58, 0] },
  bel: { p: [0, 1.4, 2.1], b: [0, 1.25, 0] }, boy: { p: [0, 1.1, 4], b: [0, 0.9, 0] }, genis: { p: [0, 3.2, 10], b: [0, 0.6, -1] },
  ust: { p: [0.01, 7, 0.4], b: [0, 0, 0] }, alt: { p: [0, 0.25, 2.2], b: [0, 1.5, 0] }, omuz: { p: [0.55, 1.65, -0.7], b: [1.6, 0.9, -1.2] },
};
function kareCiz(tuval, yol, t) {
  const { renderer, scene, camera, kisi } = sahneKur();
  const k = yol(t);
  camera.position.set(...k.p); camera.fov = k.fov || 45; camera.updateProjectionMatrix(); camera.lookAt(...k.b);
  kisi.position.x = k.kisiX || 0;
  kisi.rotation.y = k.kisiX !== undefined ? Math.PI / 2 : 0;
  pozUygula(kisi, k.poz === "yuruyor" ? "ayakta" : k.poz || "ayakta", k.donuk ? 1.2 : t * 18, !!k.poz);
  renderer.render(scene, camera);
  const c = tuval.getContext("2d"); c.drawImage(renderer.domElement, 0, 0, tuval.width, tuval.height);
}
let DONGU = null;
function kameraDongusu() {
  cancelAnimationFrame(DONGU);
  const tuvaller = [...document.querySelectorAll("#basit canvas[data-kamera]")];
  if (!tuvaller.length || $("#basit").classList.contains("gizli")) return;
  const bas = performance.now();
  const adim = () => {
    const t = ((performance.now() - bas) / 3200) % 1.25;   // 3.2 sn hareket + kısa bekleme
    for (const c of tuvaller) if (c.isConnected) kareCiz(c, KAMERA_YOLU[c.dataset.kamera] || KAMERA_YOLU.yok, Math.min(1, t));
    DONGU = requestAnimationFrame(adim);
  };
  adim();
}

// ---------------- Ortak parçalar ----------------
function sesliYaz(alan) {
  const T = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!T) return null;
  return h("button", { class: "kucuk b-mikrofon", type: "button", title: "Konuşarak yaz", onclick: (ev) => {
    const r = new T(); r.lang = "tr-TR"; r.interimResults = false;
    ev.target.textContent = "🎙 Dinliyorum…";
    r.onresult = (e) => { alan.value = (alan.value ? alan.value + " " : "") + e.results[0][0].transcript; alan.dispatchEvent(new Event("input")); };
    r.onend = () => { ev.target.textContent = "🎤 Konuş"; };
    r.start();
  } }, "🎤 Konuş");
}
function soru(no, baslik, ipucu, ...icerik) {
  return h("section", { class: "b-soru" }, h("h3", {}, h("span", { class: "b-no" }, no), baslik),
    ipucu ? h("p", { class: "ipucu" }, ipucu) : null, ...icerik);
}
function kartlar(ad, liste, cizKart, { bos = null } = {}) {
  const kutu = h("div", { class: "b-kartlar", "data-secim": ad });
  const ciz = () => kutu.replaceChildren(...(bos ? [bos] : []).concat(liste).map((x) => {
    const el = h("button", { type: "button", class: "b-kart" + ((B.secim[ad] ?? null) === x.id ? " secili" : ""), "data-id": x.id ?? "",
      onclick: () => { B.secim[ad] = x.id; isaretle(); degisti(); } }, ...cizKart(x));
    el.deger = x.id;
    return el;
  }));
  const isaretle = () => kutu.querySelectorAll(".b-kart").forEach((k) => k.classList.toggle("secili", (B.secim[ad] ?? null) === k.deger));
  ciz(); kutu.ciz = ciz;
  return kutu;
}
const ORNEK = {
  resim: ["Yağmurlu bir İstanbul sokağında kırmızı şemsiyeli bir kadın", "Ahşap masada buharı tüten bir fincan kahve ve kruvasan",
    "Uzayda süzülen, içinde bahçe olan cam bir küre", "Ormanda kamp ateşinin başında oturan iki arkadaş",
    "Beyaz zeminde şık bir parfüm şişesi, yanında çiçekler", "Karlı dağların önünde uçan bir sıcak hava balonu"],
  video: ["Bir kedi pencere kenarında esneyip uyanıyor", "Deniz kenarında koşan bir köpek, dalgalar kıyıya vuruyor",
    "Kahve fincanına süt dökülüyor, yavaş çekim", "Bir genç sınavı geçtiğini öğrenip sevinçle zıplıyor",
    "Gece şehrin üstünden uçarak geçen kamera, ışıklar parlıyor", "Bir çocuk doğum günü pastasının mumlarını üflüyor"],
};
const KAMERA_AD = { yok: "Kamera dursun", sabit: "Tripod, hiç kıpırdamasın", "dolly-in": "Yavaşça yaklaş", "dolly-out": "Yavaşça uzaklaş",
  orbit: "Etrafında yarım tur", "bullet-time": "Zaman dursun, etrafında dön", "crane-up": "Yukarı yüksel", "crash-zoom": "Hızla yüze zoom",
  handheld: "Elde çekim (hafif titrek)", tracking: "Yanından takip et", fpv: "Drone gibi dalış", "tilt-up": "Aşağıdan yukarı bak" };
const ISIK_RENK = { gunduz: "linear-gradient(#8ec5ff,#e8f3ff)", altin: "linear-gradient(#ff9a5a,#ffd27a)", bulut: "linear-gradient(#aab3bf,#dde2e8)",
  gece: "linear-gradient(#0b1430,#2b3c6e)", studyo: "radial-gradient(circle at 50% 35%,#ffffff,#c9ccd2)", mum: "radial-gradient(circle at 50% 70%,#ffb45a,#3a2410)",
  neon: "linear-gradient(135deg,#ff3fb4,#3f7bff)" };
const STIL_SIMGE = { gercek: "📷", sinema: "🎞️", animasyon: "🧸", anime: "🌸", cizgi: "✏️", kil: "🟠", oyuncak: "🧩", suluboya: "🖌️",
  yagliboya: "🖼️", karakalem: "✍️", roman: "💥", piksel: "👾", urun: "💡", neon: "🌃", eski: "📼", duz: "🔷" };
const ornekGorsel = (tur, id) => `/arayuz/ornek/${tur}_${id}.jpg`;
function gorselVeyaYedek(src, yedek) {
  if (/_null\.jpg$/.test(src)) return h("div", { class: "b-gorsel" }, h("span", {}, "🤷"));
  const kutu = h("div", { class: "b-gorsel", style: yedek.stil || "" }, h("span", {}, yedek.simge || ""));
  const img = h("img", { src, alt: "", loading: "lazy" });
  img.onerror = () => img.remove();
  kutu.prepend(img);
  return kutu;
}

// ---------------- Resim / Video yap ----------------
let KISI = null, REF = null, BASLANGIC = null, NE = null, FIYAT = null, DUZ = [], SON_ANLATIM = null;
const durumAl = () => ({ tur: B.tur, secim: { ...B.secim }, KISI, REF, BASLANGIC, NE, FIYAT, DUZ, SON_ANLATIM, kaydirma: window.scrollY });
function durumKur(d) { ({ KISI, REF, BASLANGIC, NE, FIYAT, DUZ, SON_ANLATIM } = d); B.tur = d.tur; B.secim = { ...d.secim }; }
async function uretAc(tur) {
  B.tur = tur; B.gorev = tur; DUZ = []; SON_ANLATIM = null;
  if (!B.sec) B.sec = await api("/api/basit/secenekler");
  B.secim = { ...VARSAYILAN, kalite: tur === "resim" && B.sec.codex.hazir ? "ucretsiz" : "dengeli", oran: B.secim.oran || "9:16" };
  await karakterleriGetir();
  NE = h("textarea", { id: "b-ne", rows: 3, placeholder: tur === "resim" ? "ör. Sahilde gün batımında bisiklet süren bir kız" : "ör. Bir kedi pencere kenarında esneyip uyanıyor", oninput: degisti });
  KISI = karakterSecici({ coklu: true }); REF = dosyaAlani({ coklu: true, degisince: degisti });
  BASLANGIC = dosyaAlani({ degisince: degisti });
  const S = B.sec, video = tur === "video";
  FIYAT = h("div", { id: "b-kalite" }, h("div", { class: "ipucu" }, "Fiyatlar hesaplanıyor…"));
  const bolumler = [
    soru(1, video ? "Videoda ne olsun?" : "Ne görmek istiyorsun?", "Düz cümleyle anlat: kim, nerede, ne yapıyor. Aşağıdaki örneklere tıklayabilirsin.",
      NE, h("div", { class: "b-cipler" }, ...ORNEK[tur].map((o) => h("button", { type: "button", class: "b-cip", onclick: () => metniKoy(NE, o, ORNEK[tur]) }, o)),
        h("button", { type: "button", class: "b-cip b-zar", onclick: (ev) => fikirVer(ev, tur) }, "🎲 Bana fikir ver"),
        h("button", { type: "button", class: "b-cip b-tarif-ac", onclick: () => window.basitTarifPenceresi?.(tur, { ad: video ? "Video" : "Fotoğraf", fn: () => gorevAcId(tur) }) }, "📚 Hazır tarifler")),
      h("div", { class: "is-alt" }, sesliYaz(NE)), h("div", { id: "b-hikaye-oneri" })),
    video ? soru(2, "Nereden başlasın?", "Bir resmin varsa video o resimden başlar; yoksa sadece yazından üretilir.",
      h("div", { class: "b-ikili" }, h("div", {}, h("b", {}, "📝 Sadece yazıdan"), h("small", {}, "Hiçbir şey yükleme")),
        h("div", {}, h("b", {}, "🖼 Bu resimden başlasın"), BASLANGIC))) : null,
    soru(video ? 3 : 2, "İçinde belli biri ya da bir ürün olsun mu?", "İstersen kayıtlı kişilerinden seç ya da ürün/fotoğraf yükle. Yazıda @Ad diye de anabilirsin. Boş bırakabilirsin.",
      h("div", { class: "b-ikili" }, h("div", {}, h("b", {}, "🧑 Kişilerim"), KISI), h("div", {}, h("b", {}, "📦 Ürün / fotoğraf"), REF))),
    soru(video ? 4 : 3, "Nasıl görünsün?", "Bir tarz seç. Seçmezsen yapay zekâ kendisi karar verir.",
      kartlar("stil", S.stiller, (x) => [gorselVeyaYedek(ornekGorsel("stil", x.id), { simge: STIL_SIMGE[x.id] }), h("b", {}, x.ad)],
        { bos: { id: null, ad: "Fark etmez" } })),
    soru(video ? 5 : 4, "Ne kadar yakından?", "Kameranın konuya uzaklığı.",
      kartlar("cekim", S.cekimler, (x) => [x.id ? h("canvas", { width: 240, height: 150, "data-cekim": x.id }) : h("div", { class: "b-gorsel" }, h("span", {}, "🤷")), h("b", {}, x.ad)],
        { bos: { id: null, ad: "Fark etmez" } })),
    video ? soru(6, "Kamera ne yapsın?", "Kartların içindeki küçük sahne, kameranın videoda ne yapacağını gösteriyor.",
      kartlar("kamera", S.kamera, (x) => [h("canvas", { width: 240, height: 150, "data-kamera": x.id }), h("b", {}, KAMERA_AD[x.id] || x.etiket || x.id)])) : null,
    soru(video ? 7 : 5, "Işık ve hava", "Günün saati ya da ışığın havası.",
      kartlar("isik", S.isiklar, (x) => [gorselVeyaYedek(ornekGorsel("isik", x.id), { stil: `background:${ISIK_RENK[x.id]}` }), h("b", {}, x.ad)],
        { bos: { id: null, ad: "Fark etmez" } })),
    soru(video ? 8 : 6, "Nerede paylaşacaksın?", "Şekli buna göre ayarlarız.",
      kartlar("oran", S.oranlar, (x) => [h("div", { class: "b-cerceve-kutu" }, h("div", { class: "b-cerceve", style: `aspect-ratio:${x.g}/${x.y}` })),
        h("b", {}, x.ad), h("small", {}, x.aciklama)])),
    video ? soru(9, "Ne kadar uzun?", null, sureSecici()) : soru(7, "Kaç tane?", "Birden çok seçenek görmek istersen.",
      kartlar("adet", [1, 2, 4].map((n) => ({ id: n, ad: `${n}` })), (x) => [h("div", { class: "b-adet" }, "🖼".repeat(x.id)), h("b", {}, x.id === 1 ? "1 resim" : `${x.id} farklı resim`)])),
    video ? soru(10, "Ses olsun mu?", null, kartlar("ses", [{ id: true, ad: "🔊 Sesli", alt: "Ortam sesi, konuşma, müzik" }, { id: false, ad: "🔇 Sessiz", alt: "Daha ucuz olabilir" }],
      (x) => [h("b", {}, x.ad), h("small", {}, x.alt)])) : null,
    soru(video ? 11 : 8, "Kalite", "Önce hızlı taslakla dene, beğenirsen daha iyisini yap.", FIYAT),
    h("div", { class: "b-yap b-yap-yapisik" },
      h("button", { class: "ana-buton b-yap-dugme", id: "b-yap", onclick: yap }, video ? "🎬 Videoyu yap" : "✨ Resmi yap"),
      h("button", { class: "kucuk", onclick: prodaAc, title: "Aynı ayarlarla Pro ekranını aç: bütün teknik ayarlar orada" }, "⚙ Tüm ayarlar (Pro'da aç)"),
      h("div", { id: "b-ozet", class: "ipucu" })),
    h("div", { id: "b-sonuc" }),
  ];
  $("#basit").replaceChildren(
    h("div", { class: "b-ust" }, h("button", { class: "kucuk", onclick: anaEkran }, "← Ana ekran"), h("h2", {}, video ? "🎬 Video yap" : "🎨 Resim yap")),
    ...bolumler.filter(Boolean));
  for (const c of document.querySelectorAll("#basit canvas[data-cekim]")) kareCiz(c, () => CEKIM_KAMERA[c.dataset.cekim], 0);
  // yenilemeden önce yazılmış olanı geri getir
  try {
    const t = JSON.parse(localStorage.getItem("fabrika_taslak_" + tur) || "null");
    if (t && t.ne && !NE.value) { NE.value = t.ne; for (const [k, v] of Object.entries(t.secim || {})) if (k in VARSAYILAN && k !== "kalite") secimiIsaretle(k, v); }
  } catch { /* yok */ }
  kameraDongusu(); degisti();
}
function secimiIsaretle(ad, deger) {
  B.secim[ad] = deger;
  $$(`#basit [data-secim="${ad}"] .b-kart`).forEach((k) => k.classList.toggle("secili", (deger ?? null) === k.deger));
}
// Örneğe tıklamak yazdığını silmesin: yerine koyar ama "Geri al" ile kendi yazdığın döner
function metniKoy(alan, yeni, ornekler = []) {
  const onceki = alan.value;
  alan.value = yeni; alan.dispatchEvent(new Event("input"));
  if (onceki.trim() && onceki !== yeni && !ornekler.includes(onceki))
    bildir(h("span", {}, "Yazdığının yerine örnek kondu. ", h("button", { class: "kucuk", onclick: () => { alan.value = onceki; alan.dispatchEvent(new Event("input")); } }, "↺ Geri al")));
}
async function fikirVer(ev, tur) {
  const d = ev.currentTarget, eski = d.textContent;
  d.disabled = true; d.textContent = "🎲 Düşünüyorum…";
  try {
    const r = await postJSON("/api/basit/fikir", { tur, yazilan: ORNEK[tur].includes(NE.value) ? "" : NE.value });
    metniKoy(NE, r.fikir, ORNEK[tur]);
  } catch (e) { bildir(e.message, true); }
  d.disabled = false; d.textContent = eski;
}
window.basitMetniKoy = metniKoy;
function sureSecici() {
  const g = h("input", { type: "range", min: 3, max: 15, step: 1, value: B.secim.sure, id: "b-sure" });
  const yazi = h("div", { class: "b-sure-yazi" });
  const cubuk = h("div", { class: "b-zaman" });
  const ciz = () => {
    const s = Number(g.value); B.secim.sure = s;
    yazi.textContent = `${s} saniye · yaklaşık ${Math.max(1, Math.round(s / 2.5))} kısa cümlelik konuşma`;
    cubuk.replaceChildren(...Array.from({ length: s }, (_, n) => h("span", {}, String(n + 1))));
  };
  g.oninput = () => { ciz(); degisti(); };
  ciz();
  return h("div", {}, cubuk, g, yazi);
}
function govde() {
  return { tur: B.tur, ne: NE.value, kalite: B.secim.kalite, stil: B.secim.stil, cekim: B.secim.cekim, isik: B.secim.isik,
    kamera: B.secim.kamera, oran: B.secim.oran, sure: B.secim.sure, ses: B.secim.ses, adet: B.secim.adet,
    baslangic: B.tur === "video" ? BASLANGIC.deger() : null, karakterler: KISI.deger(),
    referanslar: (REF.deger() || []).map((yol) => ({ yol, rol: "nesne" })), duzeltmeler: DUZ };
}
// Video'ya birden çok olaylı bir hikâye yazıldıysa: tek klip tek an gösterir → Hikâyemi film yap'ı öner
function hikayeMi(metin) {
  const cumle = metin.split(/[.!?]+\s|\n/).filter((c) => c.trim().split(/\s+/).length >= 3).length;
  const bag = (metin.toLocaleLowerCase("tr").match(/\b(sonra|ardından|ondan sonra|daha sonra|en sonunda|derken)\b/g) || []).length;
  return metin.length > 140 && (cumle >= 3 || bag >= 2);
}
function hikayeOnerisi() {
  const yer = $("#b-hikaye-oneri"); if (!yer) return;
  if (B.tur !== "video" || !hikayeMi(NE.value)) return yer.replaceChildren();
  if (yer.childNodes.length) return;
  yer.replaceChildren(h("div", { class: "b-hikaye-oneri" },
    h("span", {}, "🎞️ Bu bir hikâye gibi. Tek video 5–10 saniyelik tek bir an gösterir; bu kadar olay sığmaz ve model bazılarını atlar."),
    h("button", { class: "kucuk", onclick: async () => {
      const metin = NE.value;
      gorevAcId("hikaye");
      for (let n = 0; n < 50 && !$("#hk-metin"); n++) await new Promise((r) => setTimeout(r, 100));
      const alan = $("#hk-metin"); if (alan) { alan.value = metin; alan.dispatchEvent(new Event("input")); }
      bildir("Hikâyen buraya taşındı. Kişileri seçip “Sahnelere böl”e bas.");
    } }, "Sahne sahne film yap →")));
}
function degisti() {
  if ((B.gorev !== "resim" && B.gorev !== "video") || !$("#b-ozet")) return;
  hikayeOnerisi();
  try { localStorage.setItem("fabrika_taslak_" + B.tur, JSON.stringify({ ne: NE.value, secim: B.secim })); } catch { /* yok */ }
  clearTimeout(FZ); FZ = setTimeout(fiyatlariGetir, 400);
  const g = govde();
  const parca = [g.stil && B.sec.stiller.find((x) => x.id === g.stil)?.ad, g.cekim && B.sec.cekimler.find((x) => x.id === g.cekim)?.ad,
    g.tur === "video" && g.kamera !== "yok" && KAMERA_AD[g.kamera], g.isik && B.sec.isiklar.find((x) => x.id === g.isik)?.ad,
    B.sec.oranlar.find((x) => x.id === g.oran)?.ad, g.tur === "video" ? `${g.sure} sn` : `${g.adet} resim`].filter(Boolean);
  $("#b-ozet").replaceChildren("Seçtiklerin: " + parca.join(" · "),
    ...DUZ.map((d, n) => h("span", { class: "b-cip b-duz" }, "✏️ " + d, h("button", { type: "button", title: "Bu değişikliği kaldır",
      onclick: () => { DUZ.splice(n, 1); degisti(); } }, "×"))));
}
async function fiyatlariGetir() {
  if (B.gorev !== "resim" && B.gorev !== "video") return;   // ekran değişti: eski fiyat isteği iptal
  const gorev = B.gorev;
  let f = {};
  try { f = await postJSON("/api/basit/fiyatlar", govde()); } catch { /* fiyat yoksa kartlar fiyatsız */ }
  if (B.gorev !== gorev) return;
  const liste = B.sec.kaliteler[B.tur].filter((k) => k.id !== "ucretsiz" || B.sec.codex.hazir);
  const kutu = kartlar("kalite", liste, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.aciklama),
    h("span", { class: "b-fiyat" }, f[x.id] ? (f[x.id].tutar === 0 ? "Ücretsiz" : f[x.id].tutar == null ? "fiyat değişken" : `≈ ${dolar(f[x.id].tutar)}`) : "…"),
    h("small", { class: "b-model" }, f[x.id]?.model || "")]);
  FIYAT.replaceChildren(kutu);
}
// Ham model hatasını herkesin anlayacağı Türkçeye çevir; ayrıntı katlanır kutuda kalır
const HATA_KALIP = [
  [/limit|rate.?limit|usage|too many|429/i, "Abonelik ya da servis sınırı doldu. Biraz sonra tekrar dene."],
  [/safety|policy|moderat|flagged|nsfw|content.?filter|sensitive|blocked/i, "Yapay zekâ bu isteği güvenlik kuralları yüzünden reddetti. İsteği biraz değiştirip tekrar dene."],
  [/time.?out|zaman aşımı|timed out/i, "Model çok uzun süre cevap vermedi. Tekrar dene."],
  [/balance|credit|insufficient|exhausted|payment|402/i, "fal hesabındaki bakiye yetmedi."],
  [/resolution|dimension|too (small|large)|aspect|unsupported (image|format)|decode/i, "Yüklediğin dosya bu model için uygun değil (boyutu ya da biçimi). Başka bir resim dene."],
  [/404|not found|connect|bağlan|network|unreachable|5\d\d/i, "Servise ulaşılamadı. İnternet bağlantını kontrol edip tekrar dene."],
];
function hataOzet(i) {
  const ham = String(i.hata || "");
  const m = HATA_KALIP.find(([r]) => r.test(ham));
  return (m ? m[1] : "Bir sorun çıktı.") + (i.tutar ? "" : " Bunun için ücret sayılmadı.");
}
function hataKutusu(i, tekrar) {
  return h("div", { class: "hata-metin b-hata" }, h("b", {}, "😕 Olmadı. "), hataOzet(i),
    tekrar ? h("div", { class: "is-alt" }, h("button", { class: "kucuk", onclick: tekrar }, "🔁 Tekrar dene")) : null,
    i.hata ? h("details", {}, h("summary", { class: "ipucu" }, "Teknik ayrıntı"), h("div", { class: "prompt-kutu" }, i.hata)) : null);
}
window.hataKutusu = hataKutusu; window.hataOzet = hataOzet;
function yap(ev) {
  const dugme = ev.target, eski = dugme.textContent;
  dugme.textContent = "✨ İsteğin hazırlanıyor…";
  if (!NE.value.trim()) {   // sunucuya gitmeden: kutuyu göster
    NE.focus(); NE.classList.add("b-eksik"); NE.scrollIntoView({ behavior: "smooth", block: "center" });
    setTimeout(() => NE.classList.remove("b-eksik"), 1800);
    return bildir("Önce ne istediğini yaz (ya da bir örneğe tıkla).", true);
  }
  // sonuç kutusunu şimdi yakala: kullanıcı başka ekrana geçse de sonuç bu ekrana yazılır
  const kutu = $("#b-sonuc"), tur = B.tur;
  teklifAl(dugme, async () => { try { const t = await postJSON("/api/basit/teklif", govde()); SON_ANLATIM = t.anlatim; if (t.uyari && t.fiyat && t.fiyat.tutar === 0) bildir(t.uyari, true); return t; } finally { dugme.textContent = eski; } }, async (r) => {
    const anlatim = SON_ANLATIM;
    kutu.replaceChildren(h("div", { class: "bekliyor b-bekle" }, tur === "video" ? "🎬 Video hazırlanıyor… (birkaç dakika sürebilir. Bu ekrandan çıkabilirsin; hazır olunca haber veririm.)" : "✨ Resim hazırlanıyor…"));
    kutu.scrollIntoView({ behavior: "smooth", block: "center" });
    const i = await isBekle(r.is_id);
    if (i.durum === "hata") { kutu.replaceChildren(hataKutusu(i, () => yap({ target: dugme }))); return; }
    sonucGoster(i, kutu, tur, anlatim);
  });
}
function sonucGoster(i, kutu = $("#b-sonuc"), tur = B.tur, anlatim = SON_ANLATIM) {
  const medya = (i.dosyalar || []).filter((d) => d.yol);
  kutu.replaceChildren(h("div", { class: "b-sonuc" },
    h("h3", {}, "Hazır! 🎉"),
    anlatim ? h("details", { class: "b-anlatim" }, h("summary", { class: "ipucu" }, "Yapay zekâya şöyle anlattım"), h("div", { class: "prompt-kutu" }, anlatim)) : null,
    h("div", { class: "b-sonuc-izgara" }, ...medya.map((d) => h("div", { class: "b-sonuc-oge" },
      (d.tip || "").startsWith("video") ? h("video", { src: d.yol, controls: true, autoplay: true, loop: true, muted: true }) : h("img", { src: d.yol }),
      h("div", { class: "is-alt" },
        h("a", { class: "kucuk dugme", href: d.yol, download: "" }, "⬇ İndir"),
        (d.tip || "").startsWith("image") ? h("button", { class: "kucuk", onclick: () => videoyaCevir(d.yol) }, "🎬 Bunu videoya çevir") : null)))),
    h("p", { class: "b-alt-baslik" }, "Tam istediğin gibi olmadı mı? Neyi değiştirelim:"),
    h("div", { class: "b-cipler" }, ...DUZELTME_DUGMELERI.filter(([e]) => tur === "video" || !e.includes("yavaş")).map(([etiket, f]) => h("button", { type: "button", class: "b-cip", onclick: (ev) => { f(); degisti(); yap(ev); } }, etiket))),
    duzeltKutusu(),
    h("div", { class: "is-alt" },
      h("button", { class: "kucuk", onclick: (ev) => yap(ev) }, "🔁 Aynısından bir daha"),
      h("button", { class: "kucuk", onclick: () => { $("#b-ne").focus(); window.scrollTo({ top: 0, behavior: "smooth" }); } }, "✏️ Biraz değiştir"),
      h("button", { class: "kucuk", onclick: () => gorevAcId("album") }, "🖼 Albümümde gör"))));
}
const YAKINLIK = ["detay", "yuz", "bel", "boy", "genis"];
const yakinlik = (yon) => () => {
  const n = YAKINLIK.indexOf(B.secim.cekim ?? "bel");
  B.secim.cekim = YAKINLIK[Math.max(0, Math.min(YAKINLIK.length - 1, (n < 0 ? 2 : n) + yon))];
  document.querySelectorAll("[data-secim=cekim] .b-kart").forEach((k) => k.classList.toggle("secili", k.deger === B.secim.cekim));
};
const ekle = (metin) => () => { if (!DUZ.includes(metin)) DUZ.push(metin); };
const DUZELTME_DUGMELERI = [
  ["🔍 Daha yakından", yakinlik(-1)], ["🔭 Daha uzaktan", yakinlik(1)], ["☀️ Daha aydınlık", ekle("daha aydınlık olsun")],
  ["🌙 Daha karanlık", ekle("daha karanlık ve loş olsun")], ["🎨 Renkler daha canlı", ekle("renkler daha canlı olsun")],
  ["🧹 Daha sade", ekle("daha sade, daha az eşya olsun")], ["😊 Daha neşeli", ekle("daha neşeli ve enerjik bir hava olsun")],
  ["🐢 Daha yavaş", ekle("hareketler daha yavaş ve sakin olsun")],
];
function duzeltKutusu() {
  const g = h("input", { placeholder: "ya da kendin yaz: ör. kedi siyah olsun, arkada deniz görünsün" });
  const ornekler = ["arkada deniz görünsün", "kişi gülümsesin", "yazı olmasın", "daha az kalabalık olsun"];
  return h("div", { class: "b-duzelt" }, g,
    h("button", { class: "kucuk", onclick: (ev) => { if (!g.value.trim()) return bildir("Ne değişsin, yaz ya da bir örneğe tıkla", true); DUZ.push(g.value.trim()); degisti(); yap(ev); } }, "✏️ Bunu değiştirip yap"),
    h("div", { class: "b-cipler" }, ...ornekler.map((o) => h("button", { type: "button", class: "b-cip", onclick: () => { g.value = o; } }, o))));
}
// Başka ekrandan yeni (boş) bir Resim/Video ekranı aç — eski ekran bellekte kalır
async function yeniUret(tur) {
  ekraniSakla(); EKRANLAR.set(tur, {}); B.gorev = null; B.sonGorev = tur;
  adresYaz("#basit/" + tur);
  await uretAc(tur);
}
// Bir ekrandan diğer göreve özel ayarla geç (ör. albümdeki resmi Değiştir'de aç)
function git(id, fn) {
  ekraniSakla(); EKRANLAR.set(id, {}); B.gorev = id; B.sonGorev = id;
  adresYaz("#basit/" + id);
  return fn($("#basit"));
}
function gorevAcId(id) { const g = GOREVLER.find((x) => x.id === id); if (g) gorevAc(g); }
async function videoyaCevir(yol) {
  const ne = NE.value;
  await yeniUret("video");
  NE.value = ne; BASLANGIC.ayarla(yol); degisti();
  bildir("Resim videonun ilk karesi oldu. Kamera hareketini seçip videoyu yap.");
}
async function prodaAc() {
  let p;
  try { p = await postJSON("/api/basit/plan", govde()); } catch (e) { return bildir(e.message, true); }
  modAyarla("pro");
  if (p.codex) { sekmeAc("fikir"); bildir("Ücretsiz (ChatGPT) resim Pro'da Fikir sekmesinde: görsel modeli olarak GPT Image seç."); return; }
  sekmeAc("uret");
  await modSec(p.mod);
  ON_DOLDUR = { ...p.girdi }; ON_EK = { karakterler: p.karakterler, referanslar: p.referanslar, kamera: p.kamera };
  await modelSec(p.endpoint);
  bildir("Aynı ayarlar Pro'da açıldı: bütün teknik ayarlar burada.");
}

// ---------------- Çalışan işler: üstte rozet, bitince haber (Basit'te Galeri sekmesi görünmez) ----------------
const TAKIP = new Map();
const rozet = h("button", { class: "b-calisan gizli", id: "b-calisan", title: "Hazırlanan işler — Albümüm'de görünür",
  onclick: () => { modAyarla("basit"); gorevAcId("album"); } });
document.querySelector(".harcama")?.prepend(rozet);
let TAKIP_ZAMAN = null;
function rozetCiz() {
  rozet.textContent = `⏳ ${TAKIP.size} iş hazırlanıyor`;
  rozet.classList.toggle("gizli", !TAKIP.size || !document.body.classList.contains("basit"));
}
window.basitIsBasladi = (iid, baslik) => {
  if (!iid) return;
  TAKIP.set(iid, baslik || "İşin"); rozetCiz();
  if (!TAKIP_ZAMAN) TAKIP_ZAMAN = setInterval(takipTuru, 3000);
};
async function takipTuru() {
  for (const [iid, baslik] of [...TAKIP]) {
    let i; try { i = await api(`/api/isler/${iid}`); } catch { continue; }
    if (i.durum !== "tamamlandi" && i.durum !== "hata") continue;
    TAKIP.delete(iid);
    const kisa = String(i.baslik || baslik).replace(/^Basit · /, "").slice(0, 60);
    if (i.durum === "hata") bildir(`😕 Olmadı: ${kisa}. ${i.tutar ? "" : "Bunun için ücret sayılmadı."}`, true);
    else if (document.body.classList.contains("basit") && (i.dosyalar || []).some((d) => d.yol))
      bildir(h("span", {}, `🎉 Hazır: ${kisa} `, h("button", { class: "kucuk", onclick: () => gorevAcId("album") }, "Gör")));
  }
  rozetCiz();
  if (!TAKIP.size) { clearInterval(TAKIP_ZAMAN); TAKIP_ZAMAN = null; }
}

// ---------------- Başlangıç ----------------
let ilk = "basit";   // ilk açılış Basit; sonra en son seçilen mod
try { ilk = localStorage.getItem("fabrika_mod") || "basit"; } catch { /* yok */ }
if (location.hash.startsWith("#basit")) ilk = "basit";
// Açılış = Stüdyo (tek kapı). Adreste bir sekme/görev yazıyorsa (#uret, #basit/video…) o açılır.
if (!location.hash || location.hash === "#" || location.hash.startsWith("#studyo")) ilk = "studyo";
// Görev modülleri (basit_sahne.js, basit_hikaye.js…) bu dosyadan SONRA yüklenip kaydolur. #basit/<görev> adresiyle
// açılışta görev henüz kayıtlı olmazsa Pro'ya düşüyordu: yönlendirmeyi bütün modüller yüklendikten sonra yap.
let basladi = false;
const basla = () => { if (!basladi) { basladi = true; modAyarla(ilk, true); } };
document.addEventListener("DOMContentLoaded", basla);
window.addEventListener("load", basla);
if (document.readyState === "complete") basla();
window.basitTest = { uretAc, govde, anaEkran };
// Diğer görev dosyaları için ortak kit (window.BASIT_GOREV[id] = (kok, gorev) => {...} ile kaydol)
window.basitKit = { B, GOREVLER, soru, kartlar, sesliYaz, gorselVeyaYedek, kareCiz, KAMERA_YOLU, CEKIM_KAMERA, KAMERA_AD, ornekGorsel,
  kameraDongusu, anaEkran, modAyarla, uretAc: yeniUret, gorevAc: gorevAcId, git,
  ust: (baslik) => h("div", { class: "b-ust" }, h("button", { class: "kucuk", onclick: anaEkran }, "← Ana ekran"), h("h2", {}, baslik)) };
window.BASIT_GOREV = window.BASIT_GOREV || {};
