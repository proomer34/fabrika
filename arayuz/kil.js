// Kil nesne kütüphanesi (3D Taslak): her tür basit Three.js ilkelleriyle, gri kil malzemesiyle.
// Sözleşme (sahne_sohbet.py ile aynı): metre, y yukarı, zemin y=0, orijin = taban izdüşümünün merkezi,
// ön yüz +z'ye bakar (yön 0). Boyutlar sahne_sohbet.TURLER'deki varsayılanlarla eşleşir.
import * as THREE from "three";

export const KIL = 0xbdbdbd;
const malz = (renk = KIL) => new THREE.MeshStandardMaterial({ color: renk, roughness: 0.92, metalness: 0 });
const KOYU = 0xa7a7a7, ACIK = 0xd4d4d4;
export function parca(geo, x, y, z, ad, renk) {
  const m = new THREE.Mesh(geo, malz(renk));
  m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true;
  if (ad) m.name = ad;
  return m;
}
const kutuG = (g, y, d) => new THREE.BoxGeometry(g, y, d);
const sil = (r1, r2, y, n = 16) => new THREE.CylinderGeometry(r1, r2, y, n);
function eklem(uzunluk, kalinlik, ad) {
  // eklem noktası üstte; uzuv aşağı (-y) sarkar
  const g = new THREE.Group(); g.name = ad;
  g.add(parca(new THREE.CapsuleGeometry(kalinlik, Math.max(0.01, uzunluk - kalinlik * 2), 4, 10), 0, -uzunluk / 2, 0));
  return g;
}
const grup = (...c) => { const g = new THREE.Group(); c.forEach((x) => g.add(x)); return g; };

function insan() {
  const g = new THREE.Group();
  const v = new THREE.Group(); v.name = "beden"; g.add(v);
  v.add(parca(new THREE.CapsuleGeometry(0.17, 0.42, 6, 14), 0, 1.22, 0, "govde"));
  const bas = new THREE.Group(); bas.name = "bas"; bas.position.set(0, 1.5, 0); v.add(bas);
  bas.add(parca(sil(0.05, 0.05, 0.1, 10), 0, 0.04, 0));
  bas.add(parca(new THREE.SphereGeometry(0.12, 20, 16), 0, 0.16, 0, "kafa"));
  bas.add(parca(new THREE.ConeGeometry(0.025, 0.06, 8), 0, 0.16, 0.13).rotateX(Math.PI / 2)); // burun = yüz yönü
  for (const [ad, x] of [["sol", -0.1], ["sag", 0.1]]) {
    const b = eklem(0.45, 0.075, ad + "Bacak"); b.position.set(x, 0.9, 0); v.add(b);
    const d = eklem(0.43, 0.065, ad + "Diz"); d.position.set(0, -0.45, 0); b.add(d);
    d.add(parca(kutuG(0.09, 0.05, 0.2), 0, -0.415, 0.05));               // ayak (ön yönü gösterir)
  }
  for (const [ad, x, z] of [["sol", -0.25, 0.12], ["sag", 0.25, -0.12]]) {
    const k = eklem(0.32, 0.055, ad + "Kol"); k.position.set(x, 1.45, 0); k.rotation.z = z; v.add(k);
    const d = eklem(0.3, 0.05, ad + "Dirsek"); d.position.set(0, -0.32, 0); k.add(d);
    d.add(parca(new THREE.SphereGeometry(0.05, 10, 8), 0, -0.32, 0));
    if (ad === "sag") { const t = parca(kutuG(0.075, 0.15, 0.012), 0, -0.36, 0.05, "elTelefon"); t.rotation.x = 0.5; t.visible = false; d.add(t); }
  }
  return g;
}

// boyut [g, y, d] alan türler (genel ilkeler + bazı mobilyalar)
const B = (b, v) => (Array.isArray(b) && b.length === 3 ? b.map(Number) : v);
export const FABRIKA = {
  insan,
  kutu: (b) => { const [g, y, d] = B(b, [1, 1, 1]); return grup(parca(kutuG(g, y, d), 0, y / 2, 0)); },
  silindir: (b) => { const [g, y, d] = B(b, [1, 1, 1]); const m = parca(sil(0.5, 0.5, y, 32), 0, y / 2, 0); m.scale.set(g, 1, d); return grup(m); },
  kure: (b) => { const [g, y, d] = B(b, [1, 1, 1]); const m = parca(new THREE.SphereGeometry(0.5, 32, 24), 0, y / 2, 0); m.scale.set(g, y, d); return grup(m); },
  araba: () => {
    const g = new THREE.Group();
    g.add(parca(kutuG(1.8, 0.6, 4.2), 0, 0.6, 0));
    g.add(parca(kutuG(1.6, 0.55, 2.2), 0, 1.15, -0.2));
    for (const [x, z] of [[-0.85, 1.3], [0.85, 1.3], [-0.85, -1.3], [0.85, -1.3]]) {
      const t = parca(sil(0.36, 0.36, 0.26, 20), x, 0.36, z); t.rotation.z = Math.PI / 2; g.add(t);
    }
    for (const x of [-0.6, 0.6]) g.add(parca(kutuG(0.35, 0.12, 0.04), x, 0.72, 2.1, null, ACIK)); // farlar = ön
    return g;
  },
  duvar: (b) => { const [g, y, d] = B(b, [4, 2.6, 0.2]); return grup(parca(kutuG(g, y, d), 0, y / 2, 0)); },
  masa: (b) => {
    const [g, y, d] = B(b, [1.4, 0.78, 0.8]);
    const m = grup(parca(kutuG(g, 0.05, d), 0, y - 0.025, 0));
    for (const [sx, sz] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) m.add(parca(kutuG(0.06, y - 0.05, 0.06), sx * (g / 2 - 0.07), (y - 0.05) / 2, sz * (d / 2 - 0.07)));
    return m;
  },
  agac: () => grup(parca(sil(0.12, 0.16, 1.6, 12), 0, 0.8, 0), parca(new THREE.ConeGeometry(0.9, 2.2, 16), 0, 2.6, 0)),
  sandalye: () => {
    const m = grup(parca(kutuG(0.45, 0.05, 0.45), 0, 0.45, 0), parca(kutuG(0.45, 0.42, 0.04), 0, 0.69, -0.205));
    for (const [x, z] of [[-0.2, -0.2], [0.2, -0.2], [-0.2, 0.2], [0.2, 0.2]]) m.add(parca(kutuG(0.04, 0.43, 0.04), x, 0.215, z));
    return m;
  },
  kanepe: () => grup(
    parca(kutuG(2.0, 0.3, 0.85), 0, 0.15, 0),
    parca(kutuG(1.64, 0.14, 0.65), 0, 0.37, 0.1, null, ACIK),
    parca(kutuG(2.0, 0.55, 0.2), 0, 0.575, -0.325),
    parca(kutuG(0.18, 0.32, 0.85), -0.91, 0.46, 0), parca(kutuG(0.18, 0.32, 0.85), 0.91, 0.46, 0)),
  kapi: () => grup(
    parca(kutuG(0.08, 2.1, 0.12), -0.46, 1.05, 0), parca(kutuG(0.08, 2.1, 0.12), 0.46, 1.05, 0),
    parca(kutuG(1.0, 0.08, 0.12), 0, 2.06, 0),
    parca(kutuG(0.84, 2.02, 0.05), 0, 1.01, 0, null, ACIK),
    parca(new THREE.SphereGeometry(0.035, 10, 8), 0.32, 1.0, 0.05)),
  pencere: () => {
    const m = new THREE.Group();
    for (const [w, h, x, y] of [[1.2, 0.08, 0, 0.94], [1.2, 0.08, 0, 2.06], [0.08, 1.2, -0.56, 1.5], [0.08, 1.2, 0.56, 1.5], [0.04, 1.1, 0, 1.5], [1.1, 0.04, 0, 1.5]])
      m.add(parca(kutuG(w, h, 0.12), x, y, 0));
    m.add(parca(kutuG(1.04, 1.04, 0.02), 0, 1.5, 0, null, ACIK));
    m.add(parca(kutuG(1.3, 0.05, 0.22), 0, 0.9, 0.05));               // denizlik
    return m;
  },
  yol: (b) => {
    const [g, y, d] = B(b, [6, 0.02, 20]);
    const m = grup(parca(kutuG(g, y, d), 0, y / 2, 0, null, KOYU));
    for (let z = -d / 2 + 1.5; z < d / 2 - 1; z += 4) m.add(parca(kutuG(0.15, 0.005, 2), 0, y + 0.0025, z + 1, null, 0xeeeeee));
    return m;
  },
  kaldirim: (b) => { const [g, y, d] = B(b, [3, 0.12, 20]); return grup(parca(kutuG(g, y, d), 0, y / 2, 0, null, ACIK)); },
  bina: (b) => {
    const [g, y, d] = B(b, [8, 10, 8]);
    const m = grup(parca(kutuG(g, y, d), 0, y / 2, 0));
    const sut = Math.max(1, Math.floor(g / 2)), kat = Math.max(1, Math.floor((y - 1) / 3));
    for (let i = 0; i < sut; i++) for (let k = 0; k < kat; k++) {
      const x = -g / 2 + (i + 0.5) * (g / sut), yy = 3 + k * 3;
      if (yy + 0.7 > y) continue;
      m.add(parca(kutuG(Math.min(1.1, g / sut - 0.4), 1.4, 0.08), x, yy, d / 2 + 0.03, null, KOYU));
    }
    m.add(parca(kutuG(1.4, 2.3, 0.08), 0, 1.15, d / 2 + 0.03, null, KOYU));
    return m;
  },
  lamba: () => grup(parca(sil(0.18, 0.2, 0.2, 12), 0, 0.1, 0), parca(sil(0.06, 0.07, 4.1, 12), 0, 2.15, 0),
    parca(kutuG(0.06, 0.06, 0.85), 0, 4.15, 0.4), parca(kutuG(0.25, 0.1, 0.4), 0, 4.08, 0.85, null, ACIK)),
  kopek: () => {
    const m = new THREE.Group();
    const govde = parca(new THREE.CapsuleGeometry(0.13, 0.4, 6, 12), 0, 0.4, 0); govde.rotation.x = Math.PI / 2; m.add(govde);
    for (const [x, z] of [[-0.08, 0.2], [0.08, 0.2], [-0.08, -0.2], [0.08, -0.2]]) m.add(parca(sil(0.035, 0.035, 0.32, 8), x, 0.16, z));
    m.add(parca(new THREE.SphereGeometry(0.11, 14, 12), 0, 0.52, 0.34));
    m.add(parca(kutuG(0.08, 0.07, 0.12), 0, 0.49, 0.45));
    for (const x of [-0.07, 0.07]) m.add(parca(kutuG(0.04, 0.1, 0.06), x, 0.62, 0.32));
    const kuyruk = parca(sil(0.02, 0.025, 0.22, 6), 0, 0.5, -0.33); kuyruk.rotation.x = -0.8; m.add(kuyruk);
    return m;
  },
  kedi: () => {
    const m = new THREE.Group();
    const govde = parca(new THREE.CapsuleGeometry(0.07, 0.2, 6, 10), 0, 0.17, 0); govde.rotation.x = Math.PI / 2; m.add(govde);
    for (const [x, z] of [[-0.04, 0.1], [0.04, 0.1], [-0.04, -0.1], [0.04, -0.1]]) m.add(parca(sil(0.018, 0.018, 0.12, 6), x, 0.06, z));
    m.add(parca(new THREE.SphereGeometry(0.065, 12, 10), 0, 0.25, 0.17));
    for (const x of [-0.035, 0.035]) m.add(parca(new THREE.ConeGeometry(0.02, 0.05, 6), x, 0.31, 0.17));
    const kuyruk = parca(sil(0.012, 0.015, 0.22, 6), 0, 0.27, -0.19); kuyruk.rotation.x = -0.35; m.add(kuyruk);
    return m;
  },
  tezgah: (b) => {
    const [g, y, d] = B(b, [2.0, 0.95, 0.6]);
    return grup(parca(kutuG(g - 0.04, y - 0.04, d - 0.06), 0, (y - 0.04) / 2, -0.03), parca(kutuG(g, 0.04, d), 0, y - 0.02, 0, null, ACIK));
  },
  yatak: () => grup(parca(kutuG(1.6, 0.3, 2.1), 0, 0.2, 0), parca(kutuG(1.56, 0.2, 2.0), 0, 0.45, 0.03, null, ACIK),
    parca(kutuG(1.6, 1.0, 0.08), 0, 0.5, -1.01), parca(kutuG(0.6, 0.12, 0.35), -0.4, 0.6, -0.75), parca(kutuG(0.6, 0.12, 0.35), 0.4, 0.6, -0.75)),
  bisiklet: () => {
    const m = new THREE.Group();
    for (const z of [0.52, -0.52]) { const t = parca(new THREE.TorusGeometry(0.33, 0.03, 8, 28), 0, 0.36, z); t.rotation.y = Math.PI / 2; m.add(t); }
    const cubuk = (y1, z1, y2, z2) => {
      const l = Math.hypot(y2 - y1, z2 - z1), c = parca(sil(0.02, 0.02, l, 8), 0, (y1 + y2) / 2, (z1 + z2) / 2);
      c.rotation.x = Math.atan2(z2 - z1, y2 - y1); return c;
    };
    m.add(cubuk(0.36, -0.52, 0.85, -0.15), cubuk(0.36, -0.52, 0.4, 0.05), cubuk(0.4, 0.05, 0.85, -0.15), cubuk(0.85, -0.15, 0.85, 0.4),
      cubuk(0.4, 0.05, 0.85, 0.4), cubuk(0.36, 0.52, 0.98, 0.42));
    m.add(parca(kutuG(0.12, 0.04, 0.24), 0, 0.88, -0.18));
    const gidon = parca(sil(0.018, 0.018, 0.5, 8), 0, 0.99, 0.42); gidon.rotation.z = Math.PI / 2; m.add(gidon);
    return m;
  },
  merdiven: () => {
    const m = new THREE.Group(); const n = 9, h = 0.2, dz = 2.4 / n;
    for (let i = 0; i < n; i++) m.add(parca(kutuG(1.0, h * (i + 1), dz), 0, (h * (i + 1)) / 2, 1.2 - dz * (i + 0.5)));
    return m;
  },
  telefon: () => grup(parca(kutuG(0.075, 0.01, 0.15), 0, 0.005, 0, null, KOYU)),
  fincan: () => { const t = parca(new THREE.TorusGeometry(0.025, 0.007, 6, 12), 0.055, 0.05, 0); return grup(parca(sil(0.045, 0.038, 0.1, 16), 0, 0.05, 0), t); },
  laptop: () => { const ekran = parca(kutuG(0.34, 0.22, 0.012), 0, 0.12, -0.15); ekran.rotation.x = -0.2; return grup(parca(kutuG(0.34, 0.02, 0.24), 0, 0.01, 0), ekran); },
  kitap: () => grup(parca(kutuG(0.16, 0.03, 0.24), 0, 0.015, 0, null, ACIK)),
  sise: () => grup(parca(sil(0.04, 0.04, 0.2, 14), 0, 0.1, 0), parca(sil(0.015, 0.035, 0.1, 12), 0, 0.25, 0)),
};
export const ADLAR = {
  insan: "İnsan", kutu: "Kutu", silindir: "Silindir", kure: "Küre", araba: "Araba", duvar: "Duvar", masa: "Masa", agac: "Ağaç",
  sandalye: "Sandalye", kanepe: "Kanepe", kapi: "Kapı", pencere: "Pencere", yol: "Yol", kaldirim: "Kaldırım", bina: "Bina",
  lamba: "Sokak lambası", kopek: "Köpek", kedi: "Kedi", tezgah: "Tezgah", yatak: "Yatak", bisiklet: "Bisiklet", merdiven: "Merdiven",
  telefon: "Telefon", fincan: "Fincan", laptop: "Laptop", kitap: "Kitap", sise: "Şişe",
};
export const TEMEL = ["insan", "kutu", "silindir", "kure", "araba", "duvar", "masa", "agac"];   // hızlı düğmeler
export const GRUPLAR = {
  "Mobilya": ["sandalye", "kanepe", "masa", "tezgah", "yatak"],
  "Yapı / mekân": ["duvar", "kapi", "pencere", "merdiven", "bina", "yol", "kaldirim", "lamba"],
  "Canlı / araç": ["insan", "kopek", "kedi", "araba", "bisiklet", "agac"],
  "Küçük eşya": ["telefon", "fincan", "laptop", "kitap", "sise"],
  "Genel (boyut ayarlı)": ["kutu", "silindir", "kure"],
};
export const BOYUTLU = { kutu: [1, 1, 1], silindir: [1, 1, 1], kure: [1, 1, 1], duvar: [4, 2.6, 0.2], masa: [1.4, 0.78, 0.8],
  tezgah: [2.0, 0.95, 0.6], yol: [6, 0.02, 20], kaldirim: [3, 0.12, 20], bina: [8, 10, 8] };

// ---------- Manken pozları ----------
export const POZ_ADLARI = { ayakta: "Ayakta", oturuyor: "Oturuyor", el_salliyor: "El sallıyor", kosuyor: "Koşuyor", telefon: "Telefona bakıyor",
  oturuyor_telefon: "Oturup telefona bakıyor", telefonla_konusuyor: "Telefonla konuşuyor", comelmis: "Çömelmiş / saklanıyor",
  isaret_ediyor: "İşaret ediyor", eller_havada: "Eller havada", itiyor: "İtiyor / devirmeye uğraşıyor" };
export const DEVRIK_ADLARI = { "": "Dik", on: "Öne devrik", arka: "Arkaya devrik", sol: "Sola devrik", sag: "Sağa devrik" };
const P2 = Math.PI / 2;
const POZLAR = {
  ayakta: {},
  oturuyor: { beden: -0.45, solBacak: [-P2, 0], sagBacak: [-P2, 0], solDiz: [P2, 0], sagDiz: [P2, 0], solKol: [-0.3, 0.12], sagKol: [-0.3, -0.12], solDirsek: [-0.9, 0], sagDirsek: [-0.9, 0] },
  el_salliyor: { sagKol: [0, 2.5], sagDirsek: [0, 0.35] },
  kosuyor: { solBacak: [0.55, 0], solDiz: [1.0, 0], sagBacak: [-0.7, 0], sagDiz: [0.35, 0], solKol: [-0.6, 0.15], solDirsek: [-1.3, 0], sagKol: [0.6, -0.15], sagDirsek: [-1.3, 0], beden: -0.03 },
  telefon: { sagKol: [-0.45, -0.1], sagDirsek: [-1.35, 0], solKol: [-0.3, 0.2], solDirsek: [-1.1, 0], bas: [0.35, 0] },
};
POZLAR.comelmis = { beden: -0.5, solBacak: [-2.0, 0.1], sagBacak: [-2.0, -0.1], solDiz: [2.35, 0], sagDiz: [2.35, 0],
  solKol: [-0.7, 0.15], sagKol: [-0.7, -0.15], solDirsek: [-1.2, 0], sagDirsek: [-1.2, 0], bas: [0.1, 0] };
POZLAR.isaret_ediyor = { sagKol: [-P2, -0.05], sagDirsek: [0, 0] };
POZLAR.eller_havada = { solKol: [0, -2.8], sagKol: [0, 2.8], solDirsek: [0, -0.2], sagDirsek: [0, 0.2] };
POZLAR.telefonla_konusuyor = { sagKol: [-1.25, 0.12], sagDirsek: [-2.3, 0], solKol: [-0.1, 0.12], bas: [0, 0] };
POZLAR.itiyor = { beden: -0.04, solKol: [-1.45, 0.12], sagKol: [-1.45, -0.12], solDirsek: [-0.25, 0], sagDirsek: [-0.25, 0], solBacak: [0.35, 0], sagBacak: [-0.4, 0], sagDiz: [0.2, 0] };
POZLAR.oturuyor_telefon = { ...POZLAR.oturuyor, sagKol: [-0.35, -0.1], sagDirsek: [-1.45, 0], solKol: [-0.3, 0.2], solDirsek: [-1.2, 0], bas: [0.4, 0] };
const EKLEMLER = ["solBacak", "sagBacak", "solDiz", "sagDiz", "solKol", "sagKol", "solDirsek", "sagDirsek", "bas"];
const VARS_Z = { solKol: 0.12, sagKol: -0.12 };
export function pozUygula(o, poz, faz, hareketli) {
  const P = POZLAR[poz] || POZLAR.ayakta;
  const al = (ad) => o.getObjectByName(ad);
  for (const e of EKLEMLER) {
    const j = al(e); if (!j) continue;
    const [x, z] = P[e] || [0, VARS_Z[e] || 0];
    j.rotation.set(x, 0, z);
  }
  const beden = al("beden"); if (beden) beden.position.y = P.beden || 0;
  const tel = al("elTelefon"); if (tel) tel.visible = poz === "telefon" || poz === "telefonla_konusuyor";
  if (poz === "el_salliyor") al("sagDirsek").rotation.z = 0.35 + Math.sin(faz * 3) * 0.45;
  if (hareketli && !poz.startsWith("oturuyor") && poz !== "comelmis") {
    const k = poz === "kosuyor" ? 0.8 : 0.45, a = Math.sin(faz * (poz === "kosuyor" ? 1.6 : 1)) * k;
    al("solBacak").rotation.x = a; al("sagBacak").rotation.x = -a;
    al("solDiz").rotation.x = Math.max(0, -a) * 1.2 + (poz === "kosuyor" ? 0.3 : 0);
    al("sagDiz").rotation.x = Math.max(0, a) * 1.2 + (poz === "kosuyor" ? 0.3 : 0);
    if (poz !== "telefon") { al("solKol").rotation.x = -a * 0.8; al("sagKol").rotation.x = a * 0.8; }
    if (poz !== "el_salliyor" && poz !== "telefon" && poz !== "kosuyor") { al("solDirsek").rotation.x = -0.15; al("sagDirsek").rotation.x = -0.15; }
  }
}

// Devrik nesne (ör. devrilmiş masa): taban merkezi etrafında 90° yatır, yarı kalınlığı kadar kaldır (zemine gömülmesin).
// o.quaternion/position zaten A/B'den uygulanmış olmalı; ölçü bir kez (dik hâlde) hesaplanır.
const _q = new THREE.Quaternion(), _e = new THREE.Vector3();
export function devrikUygula(o, devrik) {
  if (!devrik) return;
  if (!o.userData.olcu) {
    const q = o.quaternion.clone(), p = o.position.clone();
    o.quaternion.identity(); o.position.set(0, 0, 0); o.updateMatrixWorld(true);
    const b = new THREE.Box3().setFromObject(o); b.getSize(_e);
    o.userData.olcu = _e.toArray();
    o.quaternion.copy(q); o.position.copy(p);
  }
  const [g, , d] = o.userData.olcu;
  const eksen = devrik === "on" || devrik === "arka" ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 0, 1);
  const aci = { on: Math.PI / 2, arka: -Math.PI / 2, sol: Math.PI / 2, sag: -Math.PI / 2 }[devrik] || 0;
  o.quaternion.multiply(_q.setFromAxisAngle(eksen, aci));
  o.position.y += (devrik === "on" || devrik === "arka" ? d : g) / 2;
}
