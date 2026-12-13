// 4. aşama: 3D taslak editörü (Three.js) → kil render → anahtar kare → render-to-real
import * as THREE from "three";
import { OrbitControls } from "three/addons/OrbitControls.js";
import { TransformControls } from "three/addons/TransformControls.js";
import { FABRIKA, ADLAR, TEMEL, GRUPLAR, BOYUTLU, POZ_ADLARI, DEVRIK_ADLARI, pozUygula, devrikUygula } from "./kil.js";
import { sohbetKur, sohbetCiz } from "./taslak_sohbet.js";

const G = window; // uygulama.js'teki global yardımcılar: $, h, api, postJSON, bildir, teklifAl, isBekle, karakterSecici, karakterleriGetir, dolar
const FPS = 24;
let kuruldu = false;

const S = {
  mod: "A", u: 0, oynuyor: false, sure: 5, oran: "9:16", cekim: true,
  nesneler: [], secili: null,
  kamera: { A: null, B: null },
  taslak: null, kareler: [], kare: null,
  sohbet: [], ozet: "", aksiyon: "",
};
let sahne, renderer, edKam, cekKam, orbit, tc, kutu, isik;

// ---------- Nesne fabrikası: arayuz/kil.js ----------
const durumAl = (o) => ({ p: o.position.toArray(), q: o.quaternion.toArray(), s: o.scale.toArray() });
function durumUygula(o, d) { o.position.fromArray(d.p); o.quaternion.fromArray(d.q); o.scale.fromArray(d.s); }

function nesneEkle(tur, veri = null) {
  if (!FABRIKA[tur]) { bildir(`Bilinmeyen nesne türü: ${tur}`, true); return null; }
  const boyut = BOYUTLU[tur] && Array.isArray(veri?.boyut) ? veri.boyut : null;
  const o = FABRIKA[tur](boyut);
  o.userData = { tur, ad: veri?.ad || yeniAd(ADLAR[tur]), A: null, B: null, yuru: !!veri?.yuru,
    boyut, poz: tur === "insan" ? veri?.poz || null : null, referans: veri?.referans || null, devrik: tur === "insan" ? null : veri?.devrik || null };
  if (veri?.A) { durumUygula(o, veri.A); o.userData.A = veri.A; o.userData.B = veri.B || null; }
  else {
    bosYereKoy(o);
    o.userData.A = durumAl(o);
  }
  sahne.add(o); S.nesneler.push(o);
  if (!veri) sec(o);
  zamanUygula(S.mod === "A" ? 0 : 1);
  return o;
}
function yeniAd(taban) {
  for (let i = 1; ; i++) if (!S.nesneler.some((n) => n.userData.ad === `${taban} ${i}`)) return `${taban} ${i}`;
}
function yeniden(o) {
  // boyut değişince geometriyi yeniden kur (userData korunur)
  const d = { ...o.userData }, secili = S.secili === o, i = S.nesneler.indexOf(o);
  sil(o);
  const y = nesneEkle(d.tur, d);
  S.nesneler.splice(S.nesneler.indexOf(y), 1); S.nesneler.splice(i, 0, y);
  if (secili) sec(y);
  return y;
}
function bosYereKoy(o) {
  // görünümün merkezine, mevcut nesnelerle çakışmayan ilk boş yere
  const merkez = orbit ? orbit.target.clone() : new THREE.Vector3();
  const kutuYeni = new THREE.Box3();
  const digerleri = S.nesneler.map((n) => new THREE.Box3().setFromObject(n));
  for (let i = 0; i < 40; i++) {
    const aci = i * 2.4, r = i === 0 ? 0 : 0.6 + i * 0.35;
    o.position.set(merkez.x + Math.cos(aci) * r, 0, merkez.z + Math.sin(aci) * r);
    o.updateMatrixWorld(true);
    kutuYeni.setFromObject(o);
    if (!digerleri.some((b) => b.intersectsBox(kutuYeni))) return;
  }
}
function sec(o) {
  S.secili = o;
  if (o) tc.attach(o); else tc.detach();
  seciliCiz();
}
function sil(o) {
  if (!o) return;
  if (tc.object === o) tc.detach();
  sahne.remove(o);
  S.nesneler = S.nesneler.filter((n) => n !== o);
  if (S.secili === o) { S.secili = null; tc.detach(); }
  seciliCiz();
}
function kopyala(o) {
  if (!o) return;
  const d = { ...structuredClone(o.userData), ad: o.userData.ad + " kopya" };
  d.A.p[0] += 0.8; if (d.B) d.B.p[0] += 0.8;
  sec(nesneEkle(o.userData.tur, d));
}

// ---------- Zaman / animasyon ----------
const v1 = new THREE.Vector3(), v2 = new THREE.Vector3(), q1 = new THREE.Quaternion(), q2 = new THREE.Quaternion();
function zamanUygula(u) {
  S.u = u;
  for (const o of S.nesneler) {
    const A = o.userData.A, B = o.userData.B || A;
    if (o === tc.object && tc.dragging) continue;
    o.position.copy(v1.fromArray(A.p).lerp(v2.fromArray(B.p), u));
    o.quaternion.copy(q1.fromArray(A.q).slerp(q2.fromArray(B.q), u));
    o.scale.copy(v1.fromArray(A.s).lerp(v2.fromArray(B.s), u));
    if (o.userData.devrik) devrikUygula(o, o.userData.devrik);
    if (o.userData.tur === "insan") {
      const hareketli = !!(o.userData.yuru && o.userData.B);
      const faz = u * S.sure * 2 * Math.PI * 0.9;
      pozUygula(o, o.userData.poz || "ayakta", faz, hareketli);
      if (hareketli && !String(o.userData.poz).startsWith("oturuyor")) o.position.y += Math.abs(Math.cos(faz)) * 0.035;
    }
  }
  kameraUygula(u);
  $("#ts-u") && ($("#ts-u").value = u);
}
function varsayilanKamera() {
  return { p: edKam.position.toArray(), t: orbit.target.toArray(), fov: cekKam.fov };
}
function kameraUygula(u) {
  const A = S.kamera.A || varsayilanKamera(), B = S.kamera.B || A;
  cekKam.position.copy(v1.fromArray(A.p).lerp(v2.fromArray(B.p), u));
  const hedef = new THREE.Vector3().fromArray(A.t).lerp(new THREE.Vector3().fromArray(B.t), u);
  cekKam.fov = A.fov + (B.fov - A.fov) * u;
  cekKam.lookAt(hedef);
  cekKam.updateProjectionMatrix();
}
function modSec(m) {
  S.mod = m; S.oynuyor = false;
  zamanUygula(m === "A" ? 0 : 1);
  zamanCiz(); seciliCiz();
}

// ---------- Görüntü ----------
const oranSayi = () => ({ "9:16": 9 / 16, "16:9": 16 / 9, "1:1": 1 })[S.oran];
function ciz() {
  const W = kutu.clientWidth, H = kutu.clientHeight;
  renderer.setSize(W, H, false);
  if (S.cekim) {
    const o = oranSayi();
    let w = W, hh = W / o;
    if (hh > H) { hh = H; w = H * o; }
    const x = (W - w) / 2, y = (H - hh) / 2;
    renderer.setScissorTest(true);
    renderer.setViewport(0, 0, W, H); renderer.setScissor(0, 0, W, H);
    renderer.setClearColor(0x2a2d33); renderer.clear();
    renderer.setViewport(x, y, w, hh); renderer.setScissor(x, y, w, hh);
    GORUS = { x, y, w, h: hh };
    renderer.setClearColor(0xcfd3d8);
    cekKam.aspect = o; cekKam.updateProjectionMatrix();
    yardimcilar(false);
    renderer.render(sahne, cekKam);
    yardimcilar(true);
    renderer.setScissorTest(false);
  } else {
    renderer.setViewport(0, 0, W, H);
    edKam.aspect = W / H; edKam.updateProjectionMatrix();
    GORUS = { x: 0, y: 0, w: W, h: H };
    renderer.setClearColor(0xcfd3d8);
    renderer.render(sahne, edKam);
  }
  if (S.nesneler.some((o) => o.userData.referans)) rozetler(); else if ($("#ts-rozetler")?.childElementCount) $("#ts-rozetler").replaceChildren();
  $("#ts-bilgi").textContent = `${S.cekim ? "Çekim kamerası" : "Editör görünümü"} · mod ${S.mod} · ${S.nesneler.length} nesne`;
}
let izgara, tcYardimci;
function yardimcilar(gorunur) { izgara.visible = gorunur; tcYardimci.visible = gorunur && !!tc.object; }

let sonZaman = 0;
function dongu(t) {
  requestAnimationFrame(dongu);
  if (!kutu || !kutu.isConnected || kutu.closest(".gizli")) return;   // Pro sekmesi ya da Basit "sahne" görünümü
  if (S.oynuyor) {
    const dt = (t - sonZaman) / 1000;
    let u = S.u + dt / S.sure;
    if (u >= 1) { u = 1; S.oynuyor = false; zamanCiz(); }
    zamanUygula(u);
  }
  sonZaman = t;
  ciz();
}

// ---------- Kurulum ----------
function kur() {
  kutu = $("#ts-tuval-kutu");
  renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio));
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  kutu.prepend(renderer.domElement);
  sahne = new THREE.Scene();
  sahne.background = new THREE.Color(0xcfd3d8);
  sahne.add(new THREE.HemisphereLight(0xffffff, 0x8a8f99, 1.6));
  isik = new THREE.DirectionalLight(0xffffff, 2.2);
  isik.position.set(6, 12, 8); isik.castShadow = true;
  isik.shadow.mapSize.set(2048, 2048);
  Object.assign(isik.shadow.camera, { left: -20, right: 20, top: 20, bottom: -20, near: 1, far: 60 });
  sahne.add(isik);
  const zemin = new THREE.Mesh(new THREE.PlaneGeometry(80, 80), new THREE.MeshStandardMaterial({ color: 0xdedede, roughness: 1 }));
  zemin.rotation.x = -Math.PI / 2; zemin.receiveShadow = true; zemin.name = "zemin";
  sahne.add(zemin);
  izgara = new THREE.GridHelper(40, 40, 0x9aa0a8, 0xb8bcc2); izgara.position.y = 0.002; sahne.add(izgara);

  edKam = new THREE.PerspectiveCamera(45, 1, 0.05, 200); edKam.position.set(5, 4, 8);
  cekKam = new THREE.PerspectiveCamera(40, 9 / 16, 0.05, 200);
  orbit = new OrbitControls(edKam, renderer.domElement); orbit.target.set(0, 1, 0); orbit.update();
  tc = new TransformControls(edKam, renderer.domElement);
  tcYardimci = tc.getHelper(); sahne.add(tcYardimci);
  tc.addEventListener("dragging-changed", (e) => {
    orbit.enabled = !e.value;
    if (!e.value && S.secili) kaydetDonusum(S.secili);
  });
  tc.addEventListener("objectChange", () => { if (S.secili) kaydetDonusum(S.secili); });

  // tıklayarak seçim
  const ray = new THREE.Raycaster(), fare = new THREE.Vector2();
  let basla = null;
  renderer.domElement.addEventListener("pointerdown", (e) => { basla = [e.clientX, e.clientY]; });
  renderer.domElement.addEventListener("pointerup", (e) => {
    if (!basla || Math.hypot(e.clientX - basla[0], e.clientY - basla[1]) > 4 || tc.dragging) return;
    if (S.cekim) { bildir("Nesne seçmek için 'Editör görünümü'ne geç"); return; }
    const r = renderer.domElement.getBoundingClientRect();
    fare.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(fare, edKam);
    const hit = ray.intersectObjects(S.nesneler, true)[0];
    let o = hit?.object;
    while (o && !S.nesneler.includes(o)) o = o.parent;
    sec(o || null);
  });
  window.addEventListener("keydown", (e) => {
    if ($("#taslak").classList.contains("gizli") || ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
    if (e.key === "w") tc.setMode("translate");
    else if (e.key === "e") tc.setMode("rotate");
    else if (e.key === "r") tc.setMode("scale");
    else if (e.key === "Delete" || e.key === "Backspace") sil(S.secili);
    else if (e.key === " ") { e.preventDefault(); oynat(); }
    araclarCiz();
  });

  kutu.append(h("div", { class: "ts-rozetler", id: "ts-rozetler" }));
  araclarCiz(); zamanCiz(); seciliCiz(); panel1(); panel2(); panel3();
  ornekSahne();
  api("/api/sahne/turler").then((r) => { SABLONLAR = r.sablonlar; araclarCiz(); }).catch(() => {});
  sohbetKur({ S, sahneJson, sahneYukle, islemleriUygula, ekranGoruntusu, videoAkisi });
  requestAnimationFrame(dongu);
}
function kaydetDonusum(o) {
  if (S.mod === "A") {
    o.userData.A = durumAl(o);
  } else {
    o.userData.B = durumAl(o);
  }
  seciliCiz();
}
function ornekSahne() {
  const a = nesneEkle("insan"); a.userData.A = { p: [0, 0, 0], q: [0, 0, 0, 1], s: [1, 1, 1] };
  a.userData.B = { p: [0, 0, 2.5], q: [0, 0, 0, 1], s: [1, 1, 1] }; a.userData.yuru = true;
  const m = nesneEkle("masa"); m.userData.A = { p: [-1.6, 0, -1], q: [0, 0, 0, 1], s: [1, 1, 1] };
  const d = nesneEkle("duvar"); d.userData.A = { p: [0, 0, -2.6], q: [0, 0, 0, 1], s: [2, 1, 1] };
  S.kamera.A = { p: [0.4, 1.6, 6.5], t: [0, 1.2, 0], fov: 40 };
  S.kamera.B = { p: [0.2, 1.55, 5.2], t: [0, 1.3, 1.5], fov: 40 };
  sec(null); modSec("A");
}

// ---------- Arayüz ----------
const kucukBtn = (yazi, fn, ozel = {}) => h("button", { class: "kucuk" + (ozel.aktif ? " aktif" : ""), onclick: fn, title: ozel.title || "" }, yazi);
function araclarCiz() {
  const mod = tc?.mode || "translate";
  $("#ts-araclar").replaceChildren(
    ...TEMEL.map((t) => kucukBtn("+ " + ADLAR[t], () => nesneEkle(t))),
    h("select", { id: "ts-diger", class: "kucuk-secim", title: "Kil kütüphanesinden nesne ekle",
      onchange: (e) => { if (e.target.value) nesneEkle(e.target.value); e.target.value = ""; } },
      h("option", { value: "" }, "+ Diğer nesneler…"),
      ...Object.entries(GRUPLAR).map(([g, l]) => h("optgroup", { label: g }, ...l.map((t) => h("option", { value: t }, ADLAR[t]))))),
    h("select", { id: "ts-sablon", class: "kucuk-secim", title: "Hazır mekân şablonu (sahneyi değiştirir; sohbetten ↺ ile geri alınabilir)",
      onchange: (e) => { const v = e.target.value; e.target.value = ""; if (v) G.__sahneSohbet?.sablon(v); } },
      h("option", { value: "" }, "▦ Şablon…"), ...SABLONLAR.map((s) => h("option", { value: s.id }, `${s.baslik} (${s.nesne})`))),
    h("span", { class: "ayrac" }),
    kucukBtn("Taşı (W)", () => { tc.setMode("translate"); araclarCiz(); }, { aktif: mod === "translate" }),
    kucukBtn("Döndür (E)", () => { tc.setMode("rotate"); araclarCiz(); }, { aktif: mod === "rotate" }),
    kucukBtn("Ölçekle (R)", () => { tc.setMode("scale"); araclarCiz(); }, { aktif: mod === "scale" }),
    kucukBtn("Kopyala", () => kopyala(S.secili)),
    kucukBtn("Sil", () => sil(S.secili)),
  );
}
function zamanCiz() {
  const u = h("input", { type: "range", min: 0, max: 1, step: 0.001, value: S.u, id: "ts-u",
    oninput: (e) => { S.oynuyor = false; zamanUygula(Number(e.target.value)); } });
  const sure = h("input", { type: "number", min: 1, max: 15, step: 0.5, value: S.sure, style: "width:64px",
    onchange: (e) => { S.sure = Math.max(1, Math.min(15, Number(e.target.value) || 5)); panel1(); } });
  const oran = h("select", { onchange: (e) => { S.oran = e.target.value; panel1(); } },
    ...["9:16", "16:9", "1:1"].map((o) => h("option", { value: o, selected: o === S.oran || undefined }, o)));
  const fov = h("input", { type: "number", min: 12, max: 90, value: Math.round(odakUzakligi()), style: "width:64px", title: "Odak uzaklığı (mm, 35mm eşdeğeri)",
    onchange: (e) => kameraOdak(Number(e.target.value)) });
  $("#ts-zaman").replaceChildren(
    h("span", { class: "mod-ab" },
      h("button", { class: S.mod === "A" ? "aktif" : "", onclick: () => modSec("A"), title: "Başlangıç hâli" }, "A başlangıç"),
      h("button", { class: S.mod === "B" ? "aktif" : "", onclick: () => modSec("B"), title: "Bitiş hâli" }, "B bitiş")),
    kucukBtn(S.oynuyor ? "⏸" : "▶ Oynat", oynat),
    u,
    h("span", { class: "ayrac" }),
    kucukBtn(`📷 Kamerayı buraya ayarla (${S.mod})`, kamerayiAyarla, { title: "Editör görünümünü çekim kamerasının " + S.mod + " konumu yap" }),
    kucukBtn(S.cekim ? "Editör görünümü" : "Çekim kamerası", () => { S.cekim = !S.cekim; zamanCiz(); }, { aktif: S.cekim }),
    h("label", { class: "ipucu", style: "margin:0" }, "mm ", fov),
    h("label", { class: "ipucu", style: "margin:0" }, "Süre ", sure, " sn"),
    h("label", { class: "ipucu", style: "margin:0" }, "Oran ", oran),
  );
}
function odakUzakligi() {
  const k = S.kamera[S.mod] || S.kamera.A;
  const fov = k ? k.fov : 40;
  return 12 / Math.tan(THREE.MathUtils.degToRad(fov) / 2); // dikey 24mm sensör yarısı
}
function kameraOdak(mm) {
  const fov = THREE.MathUtils.radToDeg(2 * Math.atan(12 / Math.max(10, mm)));
  for (const m of ["A", "B"]) if (S.kamera[m]) S.kamera[m].fov = fov;
  if (!S.kamera.A) S.kamera.A = { ...varsayilanKamera(), fov };
  zamanUygula(S.u);
}
function kamerayiAyarla() {
  const fov = (S.kamera[S.mod] || S.kamera.A)?.fov || 40;
  S.kamera[S.mod] = { p: edKam.position.toArray(), t: orbit.target.toArray(), fov };
  if (!S.kamera.A) S.kamera.A = S.kamera[S.mod];
  S.cekim = true; zamanUygula(S.mod === "A" ? 0 : 1); zamanCiz();
  bildir(`Kamera ${S.mod} konumu ayarlandı`);
}
function oynat() {
  if (S.oynuyor) { S.oynuyor = false; }
  else { if (S.u >= 1) zamanUygula(0); S.oynuyor = true; S.cekim = true; }
  zamanCiz();
}
let SABLONLAR = [];
function seciliCiz() {
  const o = S.secili;
  rozetler();
  if (!o) { $("#ts-secili").textContent = "Nesne seçili değil — tıklayarak seç."; return; }
  const ad = h("input", { value: o.userData.ad, style: "width:160px;display:inline-block", onchange: (e) => { o.userData.ad = e.target.value; } });
  const kutuYuru = h("input", { type: "checkbox" }); kutuYuru.checked = o.userData.yuru;
  kutuYuru.onchange = () => { o.userData.yuru = kutuYuru.checked; zamanUygula(S.u); };
  $("#ts-secili").replaceChildren(
    "Seçili: ", ad, " ",
    o.userData.B ? "· A→B hareketli " : "· sabit (hareket için B modunda taşı) ",
    o.userData.B ? kucukBtn("Hareketi kaldır", () => { o.userData.B = null; zamanUygula(S.u); seciliCiz(); }) : null,
    o.userData.tur === "insan" ? h("label", { style: "display:inline;margin-left:8px" }, kutuYuru, "yürüsün") : null,
    o.userData.tur === "insan" ? h("label", { class: "ts-satir-ici" }, "Poz ",
      h("select", { id: "ts-poz", onchange: (e) => { o.userData.poz = e.target.value === "ayakta" ? null : e.target.value; zamanUygula(S.u); } },
        ...Object.entries(POZ_ADLARI).map(([k, v]) => h("option", { value: k, selected: (o.userData.poz || "ayakta") === k || undefined }, v)))) : null,
    o.userData.tur !== "insan" ? h("label", { class: "ts-satir-ici" }, "Duruş ",
      h("select", { id: "ts-devrik", onchange: (e) => { o.userData.devrik = e.target.value || null; zamanUygula(S.u); } },
        ...Object.entries(DEVRIK_ADLARI).map(([k, v]) => h("option", { value: k, selected: (o.userData.devrik || "") === k || undefined }, v)))) : null,
    BOYUTLU[o.userData.tur] ? h("span", { class: "ts-satir-ici", title: "Boyut (m): genişlik × yükseklik × derinlik" }, "Boyut ",
      ...[0, 1, 2].map((k) => h("input", { type: "number", step: 0.05, min: 0.02, max: 60, class: "ts-boyut",
        value: (o.userData.boyut || BOYUTLU[o.userData.tur])[k],
        onchange: (e) => { const b = [...(o.userData.boyut || BOYUTLU[o.userData.tur])]; b[k] = Math.max(0.02, Math.min(60, Number(e.target.value) || b[k])); o.userData.boyut = b; yeniden(o); } }))) : null,
    referansAlaniCiz(o),
  );
}
// ---------- Nesneye referans (kişi / görsel) ----------
function referansAlaniCiz(o) {
  const r = o.userData.referans;
  const kutu = h("div", { class: "ts-ref", id: "ts-ref" });
  const ata = (ref) => { o.userData.referans = ref; seciliCiz(); };
  const kisi = h("select", { id: "ts-ref-kisi", onchange: (e) => {
    const k = KARAKTERLER.find((x) => x.id === e.target.value);
    if (k) ata({ karakter: k.id, ad: k.ad, gorsel: k.gorseller[0] || null, rol: "kimlik" });
  } }, h("option", { value: "" }, "Kişi seç…"), ...KARAKTERLER.map((k) => h("option", { value: k.id, selected: r?.karakter === k.id || undefined }, "@" + etiketAdi(k.ad))));
  const rol = h("select", { id: "ts-ref-rol" }, ...[["nesne", "Nesne / ürün"], ["kimlik", "Kimlik (kişi)"], ["stil", "Stil"], ["sahne", "Sahne"]]
    .map(([v, a]) => h("option", { value: v, selected: (r?.rol || "nesne") === v || undefined }, a)));
  rol.onchange = () => { if (r && !r.karakter) ata({ ...r, rol: rol.value }); };
  const dosya = dosyaAlani({ degisince: (y) => { if (y) ata({ gorsel: y, rol: rol.value }); } });
  kutu.append(h("b", {}, "Referans "),
    r ? h("span", { class: "ts-ref-cip" }, r.gorsel ? h("img", { src: r.gorsel }) : null,
      r.karakter ? "@" + etiketAdi(r.ad || "") : `görsel · ${r.rol}`,
      h("button", { class: "kucuk", title: "Referansı kaldır", onclick: () => ata(null) }, "×")) : h("span", { class: "ipucu" }, "yok — "),
    kisi, h("span", { class: "ipucu" }, " ya da görsel: "), rol, dosya,
    h("span", { class: "ipucu ts-ref-not" }, "Anahtar karede bu kil nesne seçilen kişiye / görsele dönüşür."));
  if (!KARAKTERLER.length) karakterleriGetir().then(() => { if (S.secili === o && KARAKTERLER.length) seciliCiz(); }).catch(() => {});
  return kutu;
}
// editörde referanslı nesnelerin üstünde küçük rozet (HTML katmanı)
const _v = new THREE.Vector3();
let GORUS = { x: 0, y: 0, w: 1, h: 1 };
function rozetler() {
  const kat = $("#ts-rozetler"); if (!kat || !sahne) return;
  const kam = S.cekim ? cekKam : edKam;
  const H = kutu.clientHeight;
  const ogeler = [];
  for (const o of S.nesneler) {
    const r = o.userData.referans; if (!r) continue;
    const b = new THREE.Box3().setFromObject(o);
    _v.set((b.min.x + b.max.x) / 2, b.max.y + 0.12, (b.min.z + b.max.z) / 2).project(kam);
    if (_v.z > 1 || Math.abs(_v.x) > 1.1 || Math.abs(_v.y) > 1.1) continue;
    const x = GORUS.x + ((_v.x + 1) / 2) * GORUS.w, y = H - (GORUS.y + ((_v.y + 1) / 2) * GORUS.h);
    ogeler.push(h("div", { class: "ts-rozet" + (o === S.secili ? " secili" : ""), style: `left:${x.toFixed(0)}px;top:${y.toFixed(0)}px`, title: o.userData.ad },
      r.gorsel ? h("img", { src: r.gorsel }) : null, r.karakter ? "@" + etiketAdi(r.ad || "") : "🖼 " + r.rol));
  }
  kat.replaceChildren(...ogeler);
}

// ---------- Kil render ----------
const kareSayisi = () => Math.max(9, Math.floor((S.sure * FPS) / 8) * 8 + 1);
function boyut() {
  const kisa = 720;
  return S.oran === "9:16" ? [kisa, 1280] : S.oran === "16:9" ? [1280, kisa] : [kisa, kisa];
}
function sahneJson(ekranli = false) {
  const ekran = ekranli ? ekranKonumlari() : null;
  return { sure: S.sure, oran: S.oran, kamera: structuredClone(S.kamera),
    nesneler: S.nesneler.map((o, i) => {
      const d = o.userData;
      const n = { tur: d.tur, ad: d.ad, A: d.A, B: d.B, yuru: d.yuru };
      if (d.boyut) n.boyut = d.boyut;
      if (d.poz) n.poz = d.poz;
      if (d.devrik) n.devrik = d.devrik;
      if (d.referans) n.referans = d.referans;
      if (ekran) n.ekran = ekran[i];
      return structuredClone(n);
    }) };
}
function sahneYukle(j) {
  for (const o of [...S.nesneler]) sil(o);
  S.sure = j.sure || 5; S.oran = j.oran || "9:16"; S.kamera = structuredClone(j.kamera || { A: null, B: null });
  for (const n of j.nesneler || []) if (FABRIKA[n.tur]) nesneEkle(n.tur, n);
  sec(null); modSec("A"); panel1();
}
// ilk karede (u=0) her nesnenin çekim kamerasındaki yeri: anahtar kare prompt'unda "soldaki manken" eşlemesi için
function ekranKonumlari() {
  const eskiU = S.u; zamanUygula(0);
  const kam = cekKam.clone(); kam.aspect = oranSayi(); kam.updateProjectionMatrix(); kam.updateMatrixWorld(true);
  const sonuc = S.nesneler.map((o) => {
    const b = new THREE.Box3().setFromObject(o), c = b.getCenter(new THREE.Vector3());
    const uz = c.distanceTo(kam.position);
    const p = c.clone().project(kam);
    const gorunur = p.z < 1 && Math.abs(p.x) <= 1.05 && Math.abs(p.y) <= 1.05;
    return { x: +((p.x + 1) / 2).toFixed(3), y: +((1 - p.y) / 2).toFixed(3), uzaklik: +uz.toFixed(2), gorunur };
  });
  zamanUygula(eskiU);
  return sonuc;
}
// çekim kamerasından küçük görüntü (sohbette modele gider)
function ekranGoruntusu(uzun = 512) {
  const o = oranSayi(), W = Math.round(o >= 1 ? uzun : uzun * o), H = Math.round(o >= 1 ? uzun / o : uzun);
  const r2 = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  r2.setSize(W, H, false); r2.setPixelRatio(1); r2.shadowMap.enabled = true;
  const eskiU = S.u;
  try {
    zamanUygula(0); yardimcilar(false);
    const kam = cekKam.clone(); kam.aspect = W / H; kam.updateProjectionMatrix();
    r2.setClearColor(0xcfd3d8); r2.render(sahne, kam);
    return r2.domElement.toDataURL("image/jpeg", 0.85);
  } finally { yardimcilar(true); zamanUygula(eskiU); r2.dispose(); r2.forceContextLoss?.(); }
}
// ---------- Sohbet işlemleri (sunucuda doğrulanmış) ----------
const qYon = (d) => new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), THREE.MathUtils.degToRad(d)).toArray();
const bulAd = (ad) => S.nesneler.find((o) => o.userData.ad === ad) || S.nesneler.find((o) => o.userData.ad.toLocaleLowerCase("tr") === String(ad).toLocaleLowerCase("tr"));
function islemUygula(x) {
  const o = x.ad ? bulAd(x.ad) : null;
  switch (x.islem) {
    case "ekle": nesneEkle(x.tur, { ad: x.ad, boyut: x.boyut, poz: x.poz, devrik: x.devrik, A: { p: x.p, q: qYon(x.yon || 0), s: x.s || [1, 1, 1] }, B: null }); break;
    case "temizle": for (const n of [...S.nesneler]) sil(n); break;
    case "tasi": if (o) {
      const d = x.p.map((v, i) => v - o.userData.A.p[i]);
      o.userData.A = { ...o.userData.A, p: x.p };
      if (o.userData.B) o.userData.B = { ...o.userData.B, p: o.userData.B.p.map((v, i) => v + d[i]) };
    } break;
    case "dondur": if (o) { o.userData.A = { ...o.userData.A, q: qYon(x.yon), ...(x.p ? { p: x.p } : {}) }; if (o.userData.B) o.userData.B = { ...o.userData.B, q: qYon(x.yon) }; } break;
    case "olcekle": if (o) {
      o.userData.olcu = null;
      o.userData.A = { ...o.userData.A, s: x.s, ...(x.p ? { p: x.p } : {}) };
      if (o.userData.B) o.userData.B = { ...o.userData.B, s: x.s };
      if (BOYUTLU[o.userData.tur] && JSON.stringify(x.boyut || null) !== JSON.stringify(o.userData.boyut)) { o.userData.boyut = x.boyut; yeniden(o); }
    } break;
    case "sil": if (o) sil(o); break;
    case "poz": if (o) o.userData.poz = x.poz; break;
    case "devir": if (o) o.userData.devrik = x.devrik || null; break;
    case "hareket": if (o) {
      if (x.yonA !== undefined) o.userData.A = { ...o.userData.A, q: qYon(x.yonA) };
      o.userData.B = x.B ? { p: x.B.p, q: qYon(x.B.yon), s: o.userData.A.s } : null;
      o.userData.yuru = !!x.yuru;
    } break;
    case "kamera": S.kamera = { A: x.A, B: x.B || null }; break;
    case "sure": S.sure = x.sn; break;
    case "oran": S.oran = x.deger; break;
    case "referans": if (o) o.userData.referans = x.referans; break;
  }
}
function islemleriUygula(liste) {
  for (const x of liste) { try { islemUygula(x); } catch (e) { console.warn("işlem uygulanamadı", x, e); } }
  if (S.secili && !S.nesneler.includes(S.secili)) sec(null);
  modSec(S.mod); seciliCiz(); panel1();
}
async function kilRender(ev, ilerleme = null) {
  const N = kareSayisi(), [W, H] = boyut();
  const btn = ev.target; btn.disabled = true;
  const bar = $("#ts-ilerleme div") || document.createElement("div");
  const r2 = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  r2.setSize(W, H, false); r2.setPixelRatio(1);
  r2.shadowMap.enabled = true; r2.shadowMap.type = THREE.PCFSoftShadowMap;
  const kam = cekKam.clone(); kam.aspect = W / H;
  const fd = new FormData();
  fd.append("ad", $("#ts-ad")?.value || "Taslak");
  fd.append("fps", FPS);
  fd.append("sahne", JSON.stringify(sahneJson(true)));
  fd.append("sohbet", JSON.stringify(S.sohbet.map(({ rol, metin, sure_sn, model, notlar, islem_sayisi }) => ({ rol, metin, sure_sn, model, notlar, islem_sayisi }))));
  if (S.taslak && $("#ts-uzerine")?.checked) fd.append("tid", S.taslak.id);
  const eskiU = S.u, eskiOyn = S.oynuyor; S.oynuyor = false;
  try {
    yardimcilar(false);
    for (let i = 0; i < N; i++) {
      zamanUygula(i / (N - 1));
      kam.position.copy(cekKam.position); kam.quaternion.copy(cekKam.quaternion); kam.fov = cekKam.fov; kam.updateProjectionMatrix();
      r2.render(sahne, kam);
      const blob = await new Promise((res) => r2.domElement.toBlob(res, "image/jpeg", 0.92));
      fd.append("kareler", blob, `f_${String(i).padStart(4, "0")}.jpg`);
      bar.style.width = `${((i + 1) / N) * 80}%`;
      if (ilerleme) ilerleme((i + 1) / N);
      if (i % 8 === 0) await new Promise((r) => setTimeout(r, 0));
    }
    yardimcilar(true);
    btn.textContent = "Video kodlanıyor…";
    S.taslak = await api("/api/taslak/kaydet", { method: "POST", body: fd });
    bar.style.width = "100%";
    S.kareler = []; S.kare = null;
    bildir("Kil render hazır");
    panel1(); panel2(); panel3();
  } catch (e) { bildir(e.message, true); }
  finally {
    r2.dispose(); yardimcilar(true);
    zamanUygula(eskiU); S.oynuyor = eskiOyn;
    btn.disabled = false; btn.textContent = "Kil render oluştur (ücretsiz)";
  }
}

async function panel1() {
  const N = kareSayisi(), [W, H] = boyut();
  const liste = await api("/api/taslak/liste").catch(() => []);
  $("#ts-1").replaceChildren(
    h("h3", {}, h("span", { class: "adim-no" }, "1"), "Kil render"),
    h("label", {}, "Taslak adı", h("input", { id: "ts-ad", value: S.taslak?.ad || "Taslak" })),
    h("p", { class: "ipucu" }, `${N} kare · ${(N / FPS).toFixed(2)} sn · ${W}×${H}`,
      N > 145 ? " · ⚠ 6 sn'den uzun: videoda 480p kullanılmalı" : ""),
    S.taslak ? h("label", {}, h("input", { type: "checkbox", id: "ts-uzerine" }), `"${S.taslak.ad}" üzerine yaz`) : null,
    h("button", { class: "ana-buton", onclick: kilRender }, "Kil render oluştur (ücretsiz)"),
    h("div", { class: "ilerleme", id: "ts-ilerleme" }, h("div")),
    S.taslak ? h("video", { src: S.taslak.video + "?v=" + Date.now(), controls: true, loop: true, muted: true, playsinline: true }) : null,
    liste.length ? h("details", { style: "margin-top:10px" }, h("summary", { class: "ipucu" }, `Kayıtlı taslaklar (${liste.length})`),
      ...liste.map((t) => h("div", { class: "taslak-liste-oge" }, `${t.ad} · ${t.sure} sn`,
        h("span", {},
          kucukBtn("Aç", async () => { const d = await api(`/api/taslak/${t.id}`); S.taslak = d; sahneYukle(d.sahne); S.sohbet = d.sohbet || []; sohbetCiz(); panel2(); panel3(); }),
          kucukBtn("Sil", async () => { await api(`/api/taslak/${t.id}`, { method: "DELETE" }); if (S.taslak?.id === t.id) S.taslak = null; panel1(); }))))) : null,
  );
}
// Sohbetten "🎬 Bu sahneden video üret": özet prompt'lar forma, kil render başlar
async function videoAkisi() {
  if (S.ozet) { const a = $("#ts-sahne"); if (a) a.value = S.ozet; }
  if (S.aksiyon || S.ozet) { const a = $("#ts-aksiyon"); if (a) a.value = S.aksiyon || S.ozet; }
  $("#ts-1").scrollIntoView({ behavior: "smooth", block: "start" });
  const btn = $("#ts-1 button.ana-buton");
  if (btn && !btn.disabled) await kilRender({ target: btn });
  $("#ts-2").scrollIntoView({ behavior: "smooth", block: "start" });
}
async function panel2() {
  await karakterleriGetir().catch(() => {});
  const kilit = !S.taslak;
  const ks = karakterSecici({ coklu: true });
  const model = h("select", { id: "ts-kare-model" },
    h("option", { value: "fal-ai/nano-banana-pro/edit" }, "Nano Banana Pro (önerilen)"),
    h("option", { value: "fal-ai/nano-banana/edit" }, "Nano Banana (ucuz)"),
    h("option", { value: "bytedance/seedream/v5.5/edit" }, "Seedream 5.5 (fotogerçekçi)"));
  const adet = h("select", { id: "ts-adet" }, ...[1, 2, 4].map((n) => h("option", { value: n, selected: n === 2 || undefined }, String(n))));
  $("#ts-2").className = "panel" + (kilit ? " kilitli" : "");
  $("#ts-2").replaceChildren(
    h("h3", {}, h("span", { class: "adim-no" }, "2"), "Anahtar kare (görünüm)"),
    h("p", { class: "ipucu" }, "İlk kil karesi gerçek bir fotoğrafa çevrilir; kompozisyon kilitli kalır. İstersen atla, video sadece kil render ile de üretilebilir."),
    h("label", {}, "Sahne tarifi (İngilizce en iyisi)", h("textarea", { id: "ts-sahne", rows: 3, placeholder: "a young woman walking toward the camera in a cozy coffee shop, morning light" }, S.ozet || "")),
    iyilestirCubugu(() => $("#ts-sahne"), () => ({ tur: "duzenle", hedef_endpoint: $("#ts-kare-model")?.value })),
    refOzeti(),
    h("label", {}, "Stil", h("input", { id: "ts-stil", value: "photorealistic, cinematic 35mm film, natural light" })),
    h("label", {}, "Karakterler (mankenlere soldan sağa)", ks),
    h("div", { class: "yan-yana" }, h("label", {}, "Aday", adet), h("label", {}, "Model", model)),
    h("button", { class: "ana-buton", onclick: (ev) => {
      teklifAl(ev.target, () => postJSON("/api/taslak/kare-teklif", { taslak_id: S.taslak.id, sahne_tarifi: $("#ts-sahne").value,
        stil: $("#ts-stil").value, karakterler: ks.deger(), adet: Number(adet.value), endpoint: model.value }), async (r) => {
        $("#ts-adaylar").replaceChildren(h("div", { class: "bekliyor" }, "⏳ Kareler üretiliyor…"));
        const i = await isBekle(r.is_id);
        if (i.durum === "hata") return $("#ts-adaylar").replaceChildren(h("div", { class: "hata-metin" }, i.hata));
        S.kareler = i.dosyalar.filter((d) => (d.tip || "").startsWith("image")).map((d) => d.yol); S.kare = S.kareler[0]; adaylar(); panel3();
      });
    } }, "Fiyatı gör ve kare üret"),
    h("div", { id: "ts-adaylar" }),
  );
  adaylar();
}
const RENDER_TO_REAL = "fal-ai/ltx-2.3-quality/render-to-real";
function refOzeti() {
  const ref = (S.taslak?.sahne?.nesneler || []).filter((n) => n.referans);
  if (!ref.length) return null;
  return h("p", { class: "ipucu ts-ref-ozet" }, `🔗 ${ref.length} nesneye referans atanmış (`,
    ref.map((n) => `${n.ad} → ${n.referans.karakter ? "@" + etiketAdi(n.referans.ad || "") : n.referans.rol}`).join(", "),
    "). Görseller kil kareden sonra numaralanıp modele gider.");
}
function adaylar() {
  if (!S.kareler.length) return;
  $("#ts-adaylar").replaceChildren(h("div", { class: "aday-izgara" }, ...S.kareler.map((y) => h("img", { src: y, class: y === S.kare ? "secili" : "",
    onclick: () => { S.kare = S.kare === y ? null : y; adaylar(); panel3(); } }))));
}
function panel3() {
  const kilit = !S.taslak;
  const N = S.taslak?.kare_sayisi || kareSayisi();
  const coz = h("select", { id: "ts-coz" }, ...["720p", "480p"].map((c) => h("option", { value: c, selected: (N > 145 ? c === "480p" : c === "720p") || undefined }, c)));
  const yog = h("select", { id: "ts-yog" }, h("option", { value: "strong-v2" }, "strong-v2 (önerilen)"), h("option", { value: "strong" }, "strong"), h("option", { value: "light" }, "light (kil görünüşüne yakın)"));
  const ses = h("input", { type: "checkbox", id: "ts-ses" }); ses.checked = true;
  const detay = h("input", { type: "checkbox", id: "ts-detay" });
  $("#ts-3").className = "panel" + (kilit ? " kilitli" : "");
  $("#ts-3").replaceChildren(
    h("h3", {}, h("span", { class: "adim-no" }, "3"), "Video (render-to-real)"),
    h("p", { class: "ipucu" }, S.kare ? "Seçili anahtar kare görünümü belirler, kil video hareketi." : "Anahtar kare seçilmedi: görünümü sadece prompt belirler."),
    S.kare ? h("img", { class: "onizleme-buyuk", src: S.kare }) : null,
    h("label", {}, "Aksiyon (ne hareket ediyor, nereye, kamera, sesler)", h("textarea", { id: "ts-aksiyon", rows: 3,
      placeholder: "A young woman walks slowly toward the camera holding a coffee cup, the camera dollies back slightly; soft cafe ambience, footsteps." }, S.aksiyon || S.ozet || "")),
    iyilestirCubugu(() => $("#ts-aksiyon"), () => ({ tur: "video", hedef_endpoint: RENDER_TO_REAL, sure: S.sure })),
    h("div", { class: "yan-yana" }, h("label", {}, "Çözünürlük", coz), h("label", {}, "Yoğunluk", yog)),
    h("label", {}, ses, "Ses üret"),
    h("label", {}, detay, "Detay iyileştirme (2× çözünürlük, ~4× fiyat)"),
    h("button", { class: "ana-buton", onclick: (ev) => teklifAl(ev.target, () => postJSON("/api/taslak/video-teklif", {
      taslak_id: S.taslak.id, kare: S.kare, aksiyon: $("#ts-aksiyon").value, cozunurluk: coz.value, yogunluk: yog.value,
      ses: ses.checked, detay: detay.checked })) }, "Fiyatı gör ve videoyu üret"),
  );
}

G.sekme_taslak = () => {
  if (!kuruldu) { kuruldu = true; kur(); }
  else { tuvalTasi(null); panel1(); }
};
// Basit mod kancası: canlı 3D görünümü başka bir kutuya taşır (null → Pro'daki yerine geri). Sahne durumu (S) ortaktır.
function tuvalTasi(hedef) {
  if (!kuruldu) { kuruldu = true; kur(); }
  const yeni = hedef || $("#ts-tuval-kutu");
  if (kutu !== yeni) { yeni.prepend(renderer.domElement); yeni.append($("#ts-rozetler")); kutu = yeni; }
  if (hedef) { S.cekim = true; zamanCiz(); }
}
G.__taslak = S; // test/hata ayıklama
G.__taslakApi = {   // test/hata ayıklama
  sec: (ad) => { const o = bulAd(ad); sec(o || null); return !!o; },
  olcu: (tur) => { const o = FABRIKA[tur](null); o.updateMatrixWorld(true); const b = new THREE.Box3().setFromObject(o);
    return { boyut: b.getSize(new THREE.Vector3()).toArray(), merkez: b.getCenter(new THREE.Vector3()).toArray(), min: b.min.toArray() }; },
  sahneJson: () => sahneJson(true),
  yukle: (j) => sahneYukle(j),
  ekran: (n) => ekranGoruntusu(n),
  // Basit mod (arayuz/basit_sahne.js) kancaları
  tuvalTasi,
  ekle: (tur, veri) => { const o = nesneEkle(tur, veri); sec(null); return o?.userData.ad; },
  sil: (ad) => sil(bulAd(ad)),
  islemler: (liste) => islemleriUygula(liste),
  kamera: (A, B) => { S.kamera = { A, B: B || null }; zamanUygula(S.u); },
  yenile: () => { zamanUygula(S.u); zamanCiz(); seciliCiz(); panel1(); panel2(); panel3(); sohbetCiz(); },
  oynat: () => { zamanUygula(0); S.oynuyor = true; S.cekim = true; zamanCiz(); },
  kilRender: (ilerleme) => kilRender({ target: $("#ts-1 button.ana-buton") || document.createElement("button") }, ilerleme),
  sablonlar: () => SABLONLAR,
};
