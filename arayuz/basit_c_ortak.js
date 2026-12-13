// Basit mod — ürün videosu / kapak / hazır tarifler için ortak küçük parçalar (basit.js'teki basitKit'in üstüne).
export const K = new Proxy({}, { get: (_, k) => window.basitKit[k] });   // basit.js yüklendikten sonra okunur

// Seçim kartları + seçim değişince haber (kit'in kartlar'ı değişikliği bildirmez; tık kabarcığından yakalarız)
export function secKartlar(ad, liste, cizKart, { bos = null, degisince = null } = {}) {
  const kutu = K.kartlar(ad, liste, cizKart, { bos });
  kutu.classList.add("b-kartlar-c");
  if (degisince) kutu.addEventListener("click", (e) => { if (e.target.closest(".b-kart")) degisince(K.B.secim[ad]); });
  return kutu;
}

// Yalnız simge/renk gösteren önizleme kutusu (dosya istemez → 404 olmaz)
export const simgeKutu = (simge, stil = "") => h("div", { class: "b-gorsel", style: stil }, h("span", {}, simge));

// Yazı kutusu + altında tıklanınca dolan örnek cümleler + 🎤
export function ornekliKutu({ id, ornekler = [], placeholder = "", satir = 2, tek = false, degisince = null }) {
  const alan = h(tek ? "input" : "textarea", { id, placeholder, ...(tek ? {} : { rows: satir }) });
  if (degisince) alan.addEventListener("input", degisince);
  const cipler = h("div", { class: "b-cipler" });
  const ciz = (liste) => cipler.replaceChildren(...liste.map((o) => h("button", { type: "button", class: "b-cip",
    onclick: () => (window.basitMetniKoy ? window.basitMetniKoy(alan, o, liste) : (alan.value = o, alan.dispatchEvent(new Event("input")))) }, o)));
  ciz(ornekler);
  const kutu = h("div", { class: "b-ornekli" }, alan, cipler, h("div", { class: "is-alt" }, K.sesliYaz(alan)));
  kutu.alan = alan; kutu.ornekleriDegistir = ciz;
  return kutu;
}

// Fotoğraf yükle ya da Albümümden seç
export function gorselSec({ coklu = false, kabul = "image/*", degisince = null } = {}) {
  const alan = dosyaAlani({ coklu, kabul, degisince });
  const liste = h("div", { class: "b-album gizli" });
  const video = kabul.startsWith("video");
  const ac = h("button", { type: "button", class: "kucuk", onclick: async () => {
    if (!liste.classList.contains("gizli")) return liste.classList.add("gizli");
    let isler = [];
    try { isler = await api(`/api/isler?limit=30&tur=${video ? "video" : "gorsel"}`); } catch (e) { return bildir(e.message, true); }
    const yollar = isler.flatMap((i) => (i.dosyalar || []).filter((d) => d.yol && (video ? (d.tip || "").startsWith("video") : (d.tip || "").startsWith("image")))
      .map((d) => d.yol)).slice(0, 24);
    liste.replaceChildren(...(yollar.length ? yollar.map((y) => h(video ? "video" : "img", { src: y, muted: true, title: "Bunu kullan",
      onclick: () => { alan.ayarla(coklu ? [...(alan.deger() || []), y] : y); liste.classList.add("gizli"); } }))
      : [h("span", { class: "ipucu" }, "Albümünde henüz " + (video ? "video" : "resim") + " yok.")]));
    liste.classList.remove("gizli");
  } }, "🖼 Albümümden seç");
  const kutu = h("div", { class: "b-gorsel-sec" }, alan, h("div", { class: "is-alt" }, ac), liste);
  kutu.deger = () => alan.deger(); kutu.ayarla = (v) => alan.ayarla(v);
  return kutu;
}

// Sonuç: resimler/videolar + indir
export function sonucCiz(kutu, dosyalar, ekDugmeler = () => []) {
  const medya = (dosyalar || []).filter((d) => d.yol && !d.metin);
  kutu.replaceChildren(h("div", { class: "b-sonuc" }, h("h3", {}, "Hazır! 🎉"),
    h("div", { class: "b-sonuc-izgara" }, ...medya.map((d) => h("div", { class: "b-sonuc-oge" },
      (d.tip || "").startsWith("video") || /\.(mp4|webm|mov)$/i.test(d.yol) ? h("video", { src: d.yol, controls: true, autoplay: true, loop: true, muted: true })
        : (d.tip || "").startsWith("audio") ? h("audio", { src: d.yol, controls: true }) : h("img", { src: d.yol }),
      h("div", { class: "is-alt" }, h("a", { class: "kucuk dugme", href: d.yol, download: "" }, "⬇ İndir"), ...ekDugmeler(d)))))));
  kutu.scrollIntoView({ behavior: "smooth", block: "center" });
}

// Bir iş bitene kadar bekle, bekleme yazısı göster
export async function isiBekle(kutu, iid, yazi) {
  kutu.replaceChildren(h("div", { class: "bekliyor b-bekle" }, yazi));
  kutu.scrollIntoView({ behavior: "smooth", block: "center" });
  const i = await isBekle(iid);
  if (i.durum === "hata") { kutu.replaceChildren(hataKutusu(i)); return null; }
  return i;
}

// Pro'da aç: sekme açılıp form çizilene kadar bekle
export async function prodaGec(sekme, secici) {
  K.modAyarla("pro");
  sekmeAc(sekme);
  for (let n = 0; n < 100 && !$(secici); n++) await new Promise((r) => setTimeout(r, 100));
  // sekmenin kendi hazırlığı formu yeniden çizebilir: bitmesini bekle, sonra doldur
  if (window["sekme_" + sekme]) { try { await window["sekme_" + sekme](); } catch { /* sekme kendi hatasını gösterir */ } }
  return $(secici);
}
export function alanDoldur(secici, deger) {
  const el = $(secici);
  if (!el || deger === undefined || deger === null) return;
  if (el.type === "checkbox") el.checked = !!deger; else el.value = deger;
  el.dispatchEvent(new Event("input", { bubbles: true })); el.dispatchEvent(new Event("change", { bubbles: true }));
}

// Kalite/fiyat kartı içeriği
export const fiyatYazi = (t) => (t === 0 ? "Ücretsiz" : t === null || t === undefined ? "fiyat değişken" : `≈ ${dolar(t)}`);

// Konuşma süresi (sunucudaki elevenlabs.sure_tahmini ile aynı: ~14 karakter/sn)
export const konusmaSuresi = (metin) => Math.max(2, Math.round((metin || "").trim().length / 14 * 10) / 10);

export const dugmeSatiri = (...c) => h("div", { class: "b-yap" }, ...c);
export const proDugme = (fn) => h("button", { class: "kucuk", type: "button", onclick: fn,
  title: "Aynı ayarlarla Pro ekranını aç: bütün teknik ayarlar orada" }, "⚙ Tüm ayarlar (Pro'da aç)");
