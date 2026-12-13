// Basit mod: "🧱 Sahneyi kendim kurayım" — Pro'daki 3D Taslak + 💬 sahne asistanının rehberli hâli.
// Sahne durumu Pro ile ORTAK (window.__taslak): Basit'te kurulan sahne "⚙ Tüm ayarlar"la Pro'da aynen açılır.
// Canlı görünüm taslak.js'in kendi tuvali (tuvalTasi kancası), sohbet taslak_sohbet.js'in kendisi (__sahneSohbet).
// Ücretli adımlar Pro'nun uçlarıyla: /api/taslak/kare-teklif, /api/taslak/video-teklif (satın alma onayı her zaman).
import * as THREE from "three";
import { FABRIKA, ADLAR, GRUPLAR, POZ_ADLARI, pozUygula } from "./kil.js";

const K = window.basitKit;
const T = () => window.__taslakApi;
const S = () => window.__taslak;
const sel = () => K.B.secim;
const ORNEK = ["Kafe kur, iki kişi masada otursun", "Gece bir sokak, araba kameraya doğru gelsin", "Oturma odasında kanepede biri telefona baksın",
  "Sınıfta öğretmen tahtanın önünde dursun", "Parkta bir köpek ağacın yanında koşsun", "Masayı biraz sağa al, kamerayı yaklaştır"];
const AKSIYON_ORNEK = ["They talk and laugh, cafe ambience", "The car drives slowly toward the camera, night street sounds",
  "She looks at her phone and smiles", "The dog runs around the tree, birds chirping"];
const KAMERA_EN = { "dolly-in": "The camera slowly pushes in.", "dolly-out": "The camera slowly pulls back.", orbit: "The camera slowly orbits around the subject.",
  "crane-up": "The camera rises up like a crane shot.", "crash-zoom": "The camera does a fast zoom in.", tracking: "The camera tracks sideways.",
  fpv: "The camera dives in like a drone.", "tilt-up": "The camera tilts up from low to high." };
const KAMERALAR = ["dolly-in", "dolly-out", "orbit", "crane-up", "crash-zoom", "tracking", "fpv", "tilt-up"];
const KALITE = [
  { id: "hizli", simge: "⚡", ad: "Hızlı deneme", alt: "Daha düşük çözünürlük, en ucuzu" },
  { id: "dengeli", simge: "⚖️", ad: "Dengeli", alt: "Paylaşmaya yeter, önerilen" },
  { id: "eniyi", simge: "💎", ad: "En iyi", alt: "Ekstra detay, daha pahalı" },
];
const KARE_MODEL = { hizli: "fal-ai/nano-banana/edit", dengeli: "fal-ai/nano-banana-pro/edit", eniyi: "fal-ai/nano-banana-pro/edit" };
const R = { fiyat: null, kareler: [], kare: null, sonKil: null, bekliyor: false };

// ---------- küçük kil önizlemeleri (bir kez çizilir, önbellekte) ----------
let MR = null;
const ONBELLEK = {};
function fotograf(nesneler, kam, W = 200, H = 125) {
  if (!MR) { MR = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true }); MR.setPixelRatio(1); }
  MR.setSize(W, H, false);
  const sc = new THREE.Scene(); sc.background = new THREE.Color(0xdfe3ea);
  sc.add(new THREE.HemisphereLight(0xffffff, 0x8a8f99, 1.6));
  const gunes = new THREE.DirectionalLight(0xffffff, 1.5); gunes.position.set(5, 10, 7); sc.add(gunes);
  const zemin = new THREE.Mesh(new THREE.PlaneGeometry(80, 80), new THREE.MeshStandardMaterial({ color: 0xc9ced8, roughness: 1 }));
  zemin.rotation.x = -Math.PI / 2; sc.add(zemin);
  nesneler.forEach((o) => sc.add(o));
  const c = new THREE.PerspectiveCamera(kam.fov || 40, W / H, 0.05, 200);
  c.position.set(...kam.p); c.lookAt(...kam.t);
  MR.render(sc, c);
  return MR.domElement.toDataURL("image/jpeg", 0.82);
}
function tekNesne(o) {
  o.updateMatrixWorld(true);
  const b = new THREE.Box3().setFromObject(o), m = b.getCenter(new THREE.Vector3()), s = b.getSize(new THREE.Vector3());
  const d = Math.max(s.x, s.y, s.z) * 1.35 + 0.3;
  return { p: [m.x + d * 0.75, m.y + d * 0.55, m.z + d * 1.1], t: m.toArray(), fov: 40 };
}
function nesneResmi(tur) {
  return ONBELLEK["n_" + tur] ||= (() => { const o = FABRIKA[tur](null); if (tur === "insan") pozUygula(o, "ayakta", 0, false); return fotograf([o], tekNesne(o), 160, 110); })();
}
function pozResmi(poz) {
  return ONBELLEK["p_" + poz] ||= (() => { const o = FABRIKA.insan(); o.rotation.y = 0.6; pozUygula(o, poz, 0.6, false);
    return fotograf([o], { p: [1.6, 1.3, 2.6], t: [0, 0.85, 0], fov: 40 }, 120, 120); })();
}
const qYon = (d) => new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), THREE.MathUtils.degToRad(d || 0));
async function sablonResmi(id) {
  if (ONBELLEK["s_" + id]) return ONBELLEK["s_" + id];
  const r = await postJSON("/api/taslak/islemler", { sahne: { nesneler: [] }, islemler: [{ islem: "sablon", ad: id }] });
  const nesneler = [];
  let kam = { p: [0, 4, 9], t: [0, 0.8, 0], fov: 40 };
  for (const x of r.islemler) {
    if (x.islem === "ekle" && FABRIKA[x.tur]) {
      const o = FABRIKA[x.tur](x.boyut || null);
      o.position.fromArray(x.p); o.quaternion.copy(qYon(x.yon)); if (x.s) o.scale.fromArray(x.s);
      if (x.tur === "insan") pozUygula(o, x.poz || "ayakta", 0, false);
      nesneler.push(o);
    } else if (x.islem === "kamera" && x.A) kam = { p: x.A.p, t: x.A.t, fov: x.A.fov };
  }
  return (ONBELLEK["s_" + id] = fotograf(nesneler, kam));
}

// ---------- ana ekran ----------
let GIRIS = null;
async function ac(kok) {
  // sayfa doğrudan #basit/sahne ile açılınca 3D editör modülü henüz yüklenmemiş olabilir: hazır olmasını bekle
  for (let n = 0; n < 100 && !(window.__taslakApi && window.__taslak); n++) await new Promise((r) => setTimeout(r, 100));
  if (!window.__taslakApi) throw new Error("3D editör yüklenemedi; sayfayı yenile.");
  if (!K.B.sec) K.B.sec = await api("/api/basit/secenekler");
  await karakterleriGetir().catch(() => {});
  const st = S();
  K.B.secim = { sh_kamera: null, sh_oran: st?.oran || "9:16", sh_stil: "gercek", sh_isik: null, sh_kalite: "dengeli" };
  R.kareler = []; R.kare = null;
  GIRIS = h("textarea", { id: "bs-giris", rows: 3, placeholder: "Sahneni anlat: ör. kafe kur, iki kişi masada otursun" });
  GIRIS.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); gonder(); } });
  const tuval = h("div", { class: "bs-tuval", id: "bs-tuval" });
  const sablonKutu = h("div", { class: "b-kartlar bs-sablonlar", id: "bs-sablonlar" }, h("p", { class: "ipucu" }, "Mekânlar hazırlanıyor…"));
  const oran = K.kartlar("sh_oran", K.B.sec.oranlar.filter((x) => ["9:16", "16:9", "1:1"].includes(x.id)), (x) => [h("div", { class: "b-cerceve-kutu" },
    h("div", { class: "b-cerceve", style: `aspect-ratio:${x.g}/${x.y}` })), h("b", {}, x.ad), h("small", {}, x.aciklama)]);
  oran.addEventListener("click", () => { S().oran = sel().sh_oran; T().yenile(); fiyatGetir(); });
  const sure = h("input", { type: "range", min: 3, max: 10, step: 1, value: Math.round(st?.sure || 5), id: "bs-sure" });
  const sureYazi = h("div", { class: "b-sure-yazi", id: "bs-sure-yazi" });
  const sureCiz = () => { sureYazi.textContent = `${sure.value} saniye` + (Number(sure.value) > 6 ? " · 6 sn'den uzun olduğu için video biraz daha düşük çözünürlükte olur" : ""); };
  sure.oninput = () => { S().sure = Number(sure.value); sureCiz(); };
  sure.onchange = () => { T().yenile(); fiyatGetir(); };
  sureCiz();
  const kamera = K.kartlar("sh_kamera", KAMERALAR.map((id) => ({ id })), (x) => x.id
    ? [h("canvas", { width: 240, height: 150, "data-kamera": x.id }), h("b", {}, K.KAMERA_AD[x.id])]
    : [h("div", { class: "b-gorsel" }, h("span", {}, "💬")), h("b", {}, "Yazdığım gibi kalsın")], { bos: { id: null } });
  kamera.addEventListener("click", kameraUygula);
  const stil = K.kartlar("sh_stil", K.B.sec.stiller, (x) => [K.gorselVeyaYedek(K.ornekGorsel("stil", x.id), {}), h("b", {}, x.ad)]);
  const isik = K.kartlar("sh_isik", K.B.sec.isiklar, (x) => [K.gorselVeyaYedek(K.ornekGorsel("isik", x.id), {}), h("b", {}, x.ad)], { bos: { id: null, ad: "Fark etmez" } });
  const tarif = h("textarea", { id: "bs-tarif", rows: 2, placeholder: "Gerçek hâli nasıl bir yer? ör. sıcak ışıklı, ahşap masalı küçük bir kafe" }, st?.ozet || "");
  const aksiyon = h("textarea", { id: "bs-aksiyon", rows: 2, placeholder: "Videoda ne oluyor? ör. iki arkadaş konuşup gülüyor, kafe sesi" }, st?.aksiyon || st?.ozet || "");
  const cipler = (alan, liste) => h("div", { class: "b-cipler" }, ...liste.map((o) => h("button", { type: "button", class: "b-cip", onclick: () => { alan.value = o; } }, o)));

  kok.replaceChildren(
    K.ust("🧱 Sahneyi kendim kurayım"),
    h("p", { class: "ipucu" }, "Sahneni yazarak anlat; yandaki gri \"kil\" sahne anında kurulur. Sahne kurmak ücretsiz (aboneliğinden düşer). Beğenince gerçek videoya çeviririz."),
    h("div", { class: "bs-duzen" },
      K.soru(1, "Sahneni anlat", "Kim, nerede, ne yapıyor? Sonra düzeltmeler de yazabilirsin: \"masayı sağa al\", \"kamerayı yaklaştır\".",
        h("div", { class: "bs-mesajlar", id: "bs-mesajlar" }),
        GIRIS,
        h("div", { class: "b-cipler" }, ...ORNEK.map((o) => h("button", { type: "button", class: "b-cip", onclick: () => { GIRIS.value = o; GIRIS.focus(); } }, o))),
        h("div", { class: "is-alt" },
          h("button", { class: "ana-buton", id: "bs-gonder", onclick: gonder }, "Sahneyi kur"),
          K.sesliYaz(GIRIS),
          h("button", { class: "kucuk", id: "bs-geri", title: "Son değişikliği geri al", onclick: () => { window.__sahneSohbet?.geriAl(); mesajlarCiz(); kimlerCiz(); } }, "↺ Geri al"))),
      h("div", { class: "bs-gorunum" }, tuval,
        h("div", { class: "is-alt" },
          h("button", { class: "kucuk", id: "bs-oynat", onclick: () => T().oynat() }, "▶ Oynat"),
          h("span", { class: "ipucu", id: "bs-icerik" })))),
    K.soru(2, "Hazır mekânlar", "Birine dokun, sahne o mekânla başlasın. Sonra yazarak değiştirebilirsin (↺ ile geri alınır).", sablonKutu),
    K.soru(3, "Bir şey ekle", "Dokunduğun şey sahneye eklenir. Yerini yazarak söyle: \"kediyi masanın yanına koy\".",
      h("div", { class: "bs-nesneler", id: "bs-nesneler" })),
    K.soru(4, "Kimler var?", "Sahnedeki gri insanlara bir yüz ver: kayıtlı kişilerinden seç. Duruşlarını da buradan değiştirebilirsin.",
      h("div", { id: "bs-kimler" })),
    K.soru(5, "Kamera ne yapsın?", "Kartlardaki küçük sahne kameranın ne yapacağını gösteriyor. Seçince yukarıdaki sahnede de oynar.", kamera),
    K.soru(6, "Nerede paylaşacaksın, ne kadar uzun?", null, oran, h("div", { class: "bs-sure" }, sure, sureYazi)),
    K.soru(7, "Beğendim → gerçeğe çevir", "Önce bir fotoğrafını görürsün (ucuz), beğenince videoya çevrilir. Her adımda fiyatı onaylarsın.",
      h("h4", {}, "Nasıl görünsün?"), stil,
      h("h4", {}, "Işık ve hava"), isik,
      h("h4", {}, "Gerçek hâli nasıl bir yer?"), tarif, cipler(tarif, ["Sıcak ışıklı, ahşap masalı küçük bir kafe", "Yağmurlu, ıslak zeminli gece sokağı", "Ferah, beyaz duvarlı modern bir oda"]),
      h("h4", {}, "Videoda ne oluyor?"), aksiyon, cipler(aksiyon, AKSIYON_ORNEK),
      h("h4", {}, "Kalite"), h("div", { id: "bs-kalite" }),
      h("div", { class: "ilerleme gizli", id: "bs-ilerleme" }, h("div")),
      h("div", { class: "is-alt bs-adimlar" },
        h("button", { class: "ana-buton", id: "bs-foto", onclick: fotoYap }, "📸 Önce fotoğrafını göster"),
        h("button", { class: "kucuk", id: "bs-direkt", onclick: (ev) => videoYap(ev, true) }, "Fotoğrafsız direkt videoya çevir")),
      h("div", { id: "bs-adaylar" }),
      h("div", { id: "bs-video-adim" })),
    h("div", { class: "b-yap" },
      h("button", { class: "kucuk", onclick: prodaAc, title: "Aynı sahneyi Pro'daki 3D Taslak ekranında aç: nesneleri elle taşıma, A/B konumları, odak uzaklığı… hepsi orada" }, "⚙ Tüm ayarlar (Pro'da aç)")),
    h("div", { id: "bs-sonuc" }));
  T().tuvalTasi(tuval);
  S().oran = sel().sh_oran; S().sure = Number(sure.value); T().yenile();
  mesajlarCiz(); kimlerCiz(); nesnelerCiz(); kalitelerCiz(); fiyatGetir();
  K.kameraDongusu();
  sablonlariCiz();
}

// ---------- 1. sohbet ----------
function mesajlarCiz() {
  const kutu = $("#bs-mesajlar"); if (!kutu) return;
  const liste = S().sohbet || [];
  kutu.replaceChildren(...(liste.length ? [] : [h("p", { class: "ipucu" }, "Henüz bir şey yazmadın. Aşağıya sahneni anlat ya da bir örneğe dokun.")]),
    ...liste.slice(-8).map((m) => h("div", { class: "ts-mesaj " + (m.rol === "user" ? "kullanici" : "asistan") + (m.geri ? " geri-alindi" : "") + (m.hata ? " hata" : "") },
      m.metin, m.geri ? h("small", {}, " · geri alındı") : null)),
    R.bekliyor ? h("div", { class: "ts-mesaj kullanici" }, R.bekleyen) : null,
    R.bekliyor ? h("div", { class: "ts-mesaj asistan bekliyor" }, h("span", { class: "ts-nokta" }), " sahneyi kuruyor…") : null);
  kutu.scrollTop = kutu.scrollHeight;
  icerikYaz();
}
async function gonder() {
  const m = GIRIS.value.trim();
  if (!m || R.bekliyor) return;
  if (!window.__sahneSohbet) return bildir("Sahne asistanı hazırlanıyor, bir saniye sonra tekrar dene", true);
  GIRIS.value = ""; R.bekliyor = true; R.bekleyen = m; $("#bs-gonder").disabled = true;
  mesajlarCiz();
  try { await window.__sahneSohbet.gonder(m); }
  finally {
    R.bekliyor = false; const b = $("#bs-gonder"); if (b) b.disabled = false;
    const st = S();
    if ($("#bs-tarif") && !$("#bs-tarif").value.trim() && st.ozet) $("#bs-tarif").value = st.ozet;
    if ($("#bs-aksiyon") && !$("#bs-aksiyon").value.trim() && (st.aksiyon || st.ozet)) $("#bs-aksiyon").value = st.aksiyon || st.ozet;
    mesajlarCiz(); kimlerCiz();
  }
}
function icerikYaz() {
  const el = $("#bs-icerik"); if (!el) return;
  const say = {};
  for (const o of S().nesneler) say[o.userData.tur] = (say[o.userData.tur] || 0) + 1;
  el.textContent = Object.keys(say).length ? "Sahnede: " + Object.entries(say).map(([t, n]) => `${n} ${(ADLAR[t] || t).toLocaleLowerCase("tr")}`).join(", ") : "Sahne boş";
}

// ---------- 2. şablonlar ----------
async function sablonlariCiz() {
  let liste = T().sablonlar();
  if (!liste.length) { try { liste = (await api("/api/sahne/turler")).sablonlar; } catch { liste = []; } }
  const kutu = $("#bs-sablonlar"); if (!kutu) return;
  kutu.replaceChildren(...liste.map((s) => {
    const g = h("div", { class: "b-gorsel" }, h("span", {}, "🧱"));
    sablonResmi(s.id).then((u) => g.replaceChildren(h("img", { src: u, alt: "" }))).catch(() => {});
    return h("button", { type: "button", class: "b-kart", "data-sablon": s.id, onclick: async () => {
      await window.__sahneSohbet?.sablon(s.id); mesajlarCiz(); kimlerCiz(); T().oynat();
    } }, g, h("b", {}, s.baslik), h("small", {}, `${s.nesne} parça`));
  }));
}

// ---------- 3. nesne ekle ----------
function nesnelerCiz() {
  const kutu = $("#bs-nesneler"); if (!kutu) return;
  const turler = [...new Set(Object.values(GRUPLAR).flat())];
  kutu.replaceChildren(...turler.map((t) => h("button", { type: "button", class: "b-kart bs-nesne", "data-tur": t, title: ADLAR[t] + " ekle", onclick: () => {
    const ad = T().ekle(t); bildir(`${ad} eklendi — yerini yazarak söyleyebilirsin`); icerikYaz(); kimlerCiz();
  } }, h("div", { class: "b-gorsel" }, h("img", { src: nesneResmi(t), alt: "" })), h("b", {}, ADLAR[t]))));
}

// ---------- 4. kimler var ----------
function kimlerCiz() {
  const kutu = $("#bs-kimler"); if (!kutu) return;
  icerikYaz();
  const j = T().sahneJson();
  const kisiler = S().nesneler.map((o, i) => ({ o, x: j.nesneler[i]?.ekran?.x ?? 0.5 })).filter((k) => k.o.userData.tur === "insan").sort((a, b) => a.x - b.x);
  if (!kisiler.length) return kutu.replaceChildren(h("p", { class: "ipucu" }, "Sahnede henüz kimse yok. Yazarak ekle (\"iki kişi masada otursun\") ya da 3. adımdan İnsan'a dokun."));
  const yer = (x) => (x < 0.36 ? "solda" : x > 0.64 ? "sağda" : "ortada");
  kutu.replaceChildren(...kisiler.map(({ o, x }, n) => {
    const u = o.userData, id = `sh_kisi_${n}`, pid = `sh_poz_${n}`;
    sel()[id] = u.referans?.karakter || null; sel()[pid] = u.poz || "ayakta";
    const yuz = K.kartlar(id, KARAKTERLER.map((k) => ({ id: k.id, ad: k.ad, g: k.gorseller[0] })),
      (k) => [k.id ? (k.g ? h("div", { class: "b-gorsel" }, h("img", { src: k.g, alt: "" })) : h("div", { class: "b-gorsel" }, h("span", {}, "🧑"))) : h("div", { class: "b-gorsel" }, h("span", {}, "🤖")),
        h("b", {}, k.id ? k.ad : "Yapay zekâ seçsin")], { bos: { id: null } });
    yuz.addEventListener("click", () => {
      const k = KARAKTERLER.find((x) => x.id === sel()[id]);
      u.referans = k ? { karakter: k.id, ad: k.ad, gorsel: k.gorseller[0] || null, rol: "kimlik" } : null;
    });
    const poz = K.kartlar(pid, Object.entries(POZ_ADLARI).map(([pz, ad]) => ({ id: pz, ad })),
      (p) => [h("div", { class: "b-gorsel bs-poz" }, h("img", { src: pozResmi(p.id), alt: "" })), h("b", {}, p.ad)]);
    poz.addEventListener("click", () => { u.poz = sel()[pid] === "ayakta" ? null : sel()[pid]; T().yenile(); });
    return h("div", { class: "bs-kisi", "data-kisi": u.ad },
      h("h4", {}, `${n + 1}. kişi (${yer(x)}) · ${u.ad}`),
      h("p", { class: "ipucu" }, "Kim olsun?"), yuz,
      KARAKTERLER.length ? null : h("p", { class: "ipucu" }, "Kayıtlı kişin yok: ana ekrandaki \"🧑 Kişilerim\"den ekleyebilirsin."),
      h("details", { class: "ref-kutu" }, h("summary", { class: "ipucu" }, "Duruşu"), poz));
  }));
}

// ---------- 5. kamera ----------
function kameraUygula() {
  const id = sel().sh_kamera;
  if (!id) return;
  const nesne = S().nesneler, kisiler = nesne.filter((o) => o.userData.tur === "insan");
  const odak = (kisiler.length ? kisiler : nesne).map((o) => o.userData.A.p);
  const c = odak.length ? [0, 2].map((k) => odak.reduce((a, p) => a + p[k], 0) / odak.length) : [0, 0];
  const yaricap = Math.max(0, ...nesne.map((o) => Math.hypot(o.userData.A.p[0] - c[0], o.userData.A.p[2] - c[1])));
  const k = Math.min(2.2, Math.max(1, yaricap / 2.5));
  const yol = K.KAMERA_YOLU[id];
  const donustur = (y) => ({ p: [c[0] + y.p[0] * k, y.p[1] * (1 + (k - 1) * 0.5), c[1] + y.p[2] * k], t: [c[0] + y.b[0] * k, y.b[1], c[1] + y.b[2] * k], fov: Math.min(60, y.fov || 40) });
  const A = donustur(yol(0)), B = donustur(yol(id === "orbit" ? 0.5 : 1));
  T().kamera(A, B); T().oynat();
}

// ---------- 7. gerçeğe çevir ----------
async function fiyatGetir() {
  try { R.fiyat = await postJSON("/api/basit/sahne/fiyatlar", { sure: S().sure || 5, adet: 2 }); } catch { R.fiyat = null; }
  kalitelerCiz();
}
function kalitelerCiz() {
  const kutu = $("#bs-kalite"); if (!kutu) return;
  const f = R.fiyat;
  kutu.replaceChildren(K.kartlar("sh_kalite", KALITE, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt),
    h("span", { class: "b-fiyat" }, f ? `📸 ≈ ${dolar(f.kare[x.id].tutar)} · 🎬 ≈ ${dolar(f.video[x.id].tutar)}` : "…"),
    h("small", { class: "b-model" }, f ? `video ${f.video[x.id].cozunurluk}${f.video[x.id].detay ? " + detay" : ""}` : "")]));
}
const stilMetni = () => {
  const st = K.B.sec.stiller.find((x) => x.id === sel().sh_stil), is = K.B.sec.isiklar.find((x) => x.id === sel().sh_isik);
  return [st?.ek || "photorealistic, cinematic 35mm film, natural light", is?.ek].filter(Boolean).join(", ");
};
async function kilHazir() {
  const st = S(), imza = JSON.stringify(T().sahneJson());
  if (st.taslak && R.sonKil === imza) return st.taslak;
  const bar = $("#bs-ilerleme"); bar.classList.remove("gizli");
  const once = st.taslak;
  await T().kilRender((o) => { bar.firstChild.style.width = `${o * 90}%`; });
  bar.firstChild.style.width = "100%"; setTimeout(() => bar.classList.add("gizli"), 600);
  if (!st.taslak || st.taslak === once) throw new Error("Kil görüntü hazırlanamadı, tekrar dene.");
  R.sonKil = imza; R.kareler = []; R.kare = null;
  return st.taslak;
}
function tarif() {
  const t = $("#bs-tarif").value.trim() || S().ozet || (S().sohbet.find((m) => m.rol === "user") || {}).metin || "";
  if (!t) throw new Error("\"Gerçek hâli nasıl bir yer?\" kutusuna bir cümle yaz (ya da bir örneğe dokun).");
  return t;
}
function fotoYap(ev) {
  if (!S().nesneler.length) return bildir("Sahne boş: önce sahneni anlat ya da hazır bir mekân seç", true);
  teklifAl(ev.target, async () => {
    const t = await kilHazir();
    return postJSON("/api/taslak/kare-teklif", { taslak_id: t.id, sahne_tarifi: tarif(), stil: stilMetni(), karakterler: [], adet: 2,
      endpoint: KARE_MODEL[sel().sh_kalite] });
  }, async (r) => {
    $("#bs-adaylar").replaceChildren(h("div", { class: "bekliyor b-bekle" }, "📸 Fotoğraflar hazırlanıyor…"));
    const i = await isBekle(r.is_id);
    if (i.durum === "hata") return $("#bs-adaylar").replaceChildren(hataKutusu(i));
    R.kareler = i.dosyalar.filter((d) => (d.tip || "").startsWith("image")).map((d) => d.yol); R.kare = R.kareler[0] || null;
    S().kareler = R.kareler; S().kare = R.kare;
    adaylarCiz();
  });
}
function adaylarCiz() {
  const kutu = $("#bs-adaylar"); if (!kutu) return;
  if (!R.kareler.length) return kutu.replaceChildren();
  kutu.replaceChildren(h("h4", {}, "Hangisi olsun? (videonun ilk karesi bu olur)"),
    h("div", { class: "b-kartlar bs-adaylar" }, ...R.kareler.map((y) => h("button", { type: "button", class: "b-kart" + (y === R.kare ? " secili" : ""),
      onclick: () => { R.kare = y; S().kare = y; adaylarCiz(); } }, h("div", { class: "b-gorsel" }, h("img", { src: y, alt: "" })), h("b", {}, y === R.kare ? "✓ Seçili" : "Bunu seç")))),
    h("div", { class: "is-alt" },
      h("button", { class: "ana-buton", id: "bs-video", onclick: (ev) => videoYap(ev, false) }, "🎬 Bunu videoya çevir"),
      h("button", { class: "kucuk", onclick: fotoYap }, "🔁 Başka fotoğraflar")));
}
function videoYap(ev, direkt) {
  if (!S().nesneler.length) return bildir("Sahne boş: önce sahneni anlat ya da hazır bir mekân seç", true);
  const f = R.fiyat?.video[sel().sh_kalite] || { cozunurluk: "720p", detay: false };
  teklifAl(ev.target, async () => {
    const t = await kilHazir();
    const ak = ($("#bs-aksiyon").value.trim() || S().aksiyon || tarif()) + (sel().sh_kamera ? " " + KAMERA_EN[sel().sh_kamera] : "");
    const coz = t.kare_sayisi > 145 ? "480p" : f.cozunurluk;
    return postJSON("/api/taslak/video-teklif", { taslak_id: t.id, kare: direkt ? null : R.kare, aksiyon: ak, cozunurluk: coz,
      yogunluk: "strong-v2", ses: true, detay: !!f.detay });
  }, async (r) => {
    $("#bs-sonuc").replaceChildren(h("div", { class: "bekliyor b-bekle" }, "🎬 Video hazırlanıyor… (birkaç dakika sürebilir; Albümüm'de de görünür)"));
    $("#bs-sonuc").scrollIntoView({ behavior: "smooth", block: "center" });
    const i = await isBekle(r.is_id);
    if (i.durum === "hata") return $("#bs-sonuc").replaceChildren(hataKutusu(i));
    const v = (i.dosyalar.find((d) => d.yol && /video|\.mp4$/i.test(d.tip || d.yol)) || {}).yol;
    $("#bs-sonuc").replaceChildren(h("div", { class: "b-sonuc" }, h("h3", {}, "Hazır! 🎉"),
      h("div", { class: "b-sonuc-izgara" }, h("div", { class: "b-sonuc-oge" }, h("video", { src: v, controls: true, autoplay: true, loop: true, muted: true, playsinline: true }),
        h("div", { class: "is-alt" }, h("a", { class: "kucuk dugme", href: v, download: "" }, "⬇ İndir")))),
      h("div", { class: "is-alt" }, h("button", { class: "kucuk", onclick: () => window.scrollTo({ top: 0, behavior: "smooth" }) }, "✏️ Sahneyi değiştir"),
        h("button", { class: "kucuk", onclick: (e) => videoYap(e, direkt) }, "🔁 Bir daha yap"))));
  });
}

function prodaAc() {
  const st = S();
  if ($("#bs-tarif")?.value.trim()) st.ozet = $("#bs-tarif").value.trim();
  if ($("#bs-aksiyon")?.value.trim()) st.aksiyon = $("#bs-aksiyon").value.trim() + (sel().sh_kamera ? " " + KAMERA_EN[sel().sh_kamera] : "");
  K.modAyarla("pro");
  sekmeAc("taslak");
  T().yenile();
  bildir("Aynı sahne Pro'daki 3D Taslak'ta açıldı: nesneleri elle taşıma, A/B konumları ve bütün ayarlar burada.");
}

window.BASIT_GOREV.sahne = (kok) => {
  if (!T()) { bildir("3D sahne yükleniyor, birazdan tekrar dene", true); return; }
  ac(kok).catch((e) => bildir(e.message, true));
};
window.basitSahneTest = { R, kimlerCiz, kameraUygula, pozResmi, nesneResmi };
// Ekran bellekten geri gelince (ör. Pro'da açıp dönünce) 3D tuvali yeniden bu ekrana al
window.BASIT_DONUS = window.BASIT_DONUS || {};
window.BASIT_DONUS.sahne = () => { const t = document.getElementById("bs-tuval"); if (t && !t.querySelector("canvas")) T().tuvalTasi(t); };
