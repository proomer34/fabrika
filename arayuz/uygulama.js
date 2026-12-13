// Fabrika arayüzü
// replaceChildren/append: null/undefined/false öğeleri "null" yazısı olarak eklemesin
for (const ad of ["replaceChildren", "append", "prepend"]) {
  const asil = Element.prototype[ad];
  Element.prototype[ad] = function (...c) { return asil.apply(this, c.filter((x) => x !== null && x !== undefined && x !== false)); };
}
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const h = (etiket, ozellik = {}, ...cocuklar) => {
  const el = document.createElement(etiket);
  for (const [k, v] of Object.entries(ozellik)) {
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of cocuklar.flat()) if (c !== null && c !== undefined) el.append(c.nodeType ? c : document.createTextNode(c));
  return el;
};

async function api(yol, secenek = {}) {
  const r = await fetch(yol, secenek);
  let veri = null;
  try { veri = await r.json(); } catch {}
  if (!r.ok) throw new Error((veri && (veri.detail || veri.error)) || `Hata ${r.status}`);
  return veri;
}
const postJSON = (yol, govde) => api(yol, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(govde) });

function bildir(mesaj, hata = false) {
  const b = $("#bildirim");
  if (mesaj instanceof Node) b.replaceChildren(mesaj);
  else b.textContent = typeof mesaj === "string" ? mesaj : JSON.stringify(mesaj);
  b.className = "bildirim" + (hata ? " hata" : "");
  clearTimeout(bildir.t);
  bildir.t = setTimeout(() => b.classList.add("gizli"), mesaj instanceof Node ? 10000 : hata ? 7000 : 3500);
}
const dolar = (x) => (x === null || x === undefined ? "?" : "$" + Number(x).toFixed(x > 0 && x < 0.1 ? 3 : 2));
const ETIKET = {
  prompt: "Prompt (ne üretilsin?)", negative_prompt: "İstenmeyenler (negative prompt)", num_images: "Görsel sayısı",
  image_size: "Boyut", aspect_ratio: "En-boy oranı", resolution: "Çözünürlük", duration: "Süre (sn)",
  generate_audio: "Ses üret", image_url: "Görsel", image_urls: "Referans görseller", start_image_url: "Başlangıç görseli",
  end_image_url: "Bitiş görseli", video_url: "Video", video_urls: "Referans videolar", audio_url: "Ses", audio_urls: "Sesler",
  seed: "Seed (tekrar üretilebilirlik)", output_format: "Dosya biçimi", enable_safety_checker: "Güvenlik filtresi",
  middle_image_urls: "Ara görseller", multi_prompt: "Çoklu prompt (sahne sahne)", elements: "Öğeler (karakter/obje)",
  num_inference_steps: "Adım sayısı", guidance_scale: "Prompt'a bağlılık", hdr: "HDR", safety_tolerance: "Güvenlik toleransı",
};

// ---------- Sekmeler ----------
function sekmeAc(ad) {
  if (location.hash !== "#" + ad) history.replaceState(null, "", "#" + ad);
  $$("nav button").forEach((b) => b.classList.toggle("aktif", b.dataset.sekme === ad));
  $$(".sekme").forEach((s) => s.classList.toggle("gizli", s.id !== ad));
  if (ad === "galeri") galeriYukle();
  if (ad === "karakterler") karakterleriYukle();
  if (ad === "tarifler") tarifleriYukle();
  if (window["sekme_" + ad]) window["sekme_" + ad]();
}
$$("nav button").forEach((b) => b.addEventListener("click", () => sekmeAc(b.dataset.sekme)));

// ---------- Ortak durum ----------
let KARAKTERLER = [];
let KAMERA = [];
async function karakterleriGetir() { KARAKTERLER = await api("/api/karakterler"); return KARAKTERLER; }
async function ozetGuncelle() {
  try {
    const o = await api("/api/ozet");
    $("#ay-toplami").textContent = dolar(o.ay_toplami) + (o.limit ? ` / ${dolar(o.limit)}` : "");
    $("#ay-toplami").classList.toggle("asim-yakin", !!(o.limit && o.ay_toplami >= o.limit * 0.8));
    $("#ay-toplami").title = o.limit ? `Aylık limit ${dolar(o.limit)} · kalan ${dolar(Math.max(0, o.limit - o.ay_toplami))}` : "Aylık limit yok (⚙ Ayarlar)";
  } catch {}
}

// ---------- Dosya alanı ----------
function dosyaAlani({ coklu = false, kabul = "image/*", deger = null, degisince = null }) {
  const kutu = h("div", { class: "dosya-alan" });
  const onizleme = h("div", { class: "onizleme" });
  let degerler = deger ? (Array.isArray(deger) ? [...deger] : [deger]) : [];
  const ciz = () => {
    onizleme.replaceChildren(...degerler.map((y) => {
      const sil = h("button", { class: "kucuk", type: "button", onclick: () => { degerler = degerler.filter((x) => x !== y); ciz(); } }, "×");
      const medya = /\.(mp4|mov|webm)$/i.test(y) ? h("video", { src: y, muted: true }) : /\.(mp3|wav|m4a|ogg)$/i.test(y) ? h("span", {}, "🔊") : h("img", { src: y });
      return h("div", {}, medya, sil);
    }));
    if (degisince) degisince(coklu ? degerler : degerler[0] || null);
  };
  // Tarayıcının ham "Dosya Seç / Dosya seçilmedi" kutusu yerine tek tip düğme + sürükle-bırak
  const girdi = h("input", { type: "file", accept: kabul, multiple: coklu || undefined, class: "dosya-gizli" });
  const tur = kabul.startsWith("video") ? ["🎬", "Video"] : kabul.startsWith("audio") ? ["🔊", "Ses"] : ["📷", coklu ? "Resimler" : "Resim"];
  const yazi = h("span", {}, `${tur[0]} ${tur[1]} seç`);
  const dugme = h("label", { class: "dosya-dugme" }, girdi, yazi, h("small", { class: "ipucu" }, "ya da buraya sürükle"));
  const yukle = async (dosyalar) => {
    const liste = [...dosyalar]; if (!liste.length) return;
    yazi.textContent = "⏳ Yükleniyor…"; dugme.classList.add("yukleniyor");
    for (const f of coklu ? liste : liste.slice(0, 1)) {
      const fd = new FormData(); fd.append("dosya", f);
      try {
        const r = await api("/api/yukle", { method: "POST", body: fd });
        degerler = coklu ? [...degerler, r.yol] : [r.yol];
      } catch (e) { bildir(e.message, true); }
    }
    yazi.textContent = `${tur[0]} ${degerler.length ? (coklu ? "Bir tane daha ekle" : "Başkasını seç") : tur[1] + " seç"}`;
    dugme.classList.remove("yukleniyor"); girdi.value = ""; ciz();
  };
  girdi.addEventListener("change", () => yukle(girdi.files));
  kutu.addEventListener("dragover", (e) => { e.preventDefault(); kutu.classList.add("surukleniyor"); });
  kutu.addEventListener("dragleave", () => kutu.classList.remove("surukleniyor"));
  kutu.addEventListener("drop", (e) => { e.preventDefault(); kutu.classList.remove("surukleniyor"); yukle(e.dataTransfer.files); });
  kutu.append(dugme, onizleme);
  kutu.deger = () => (coklu ? degerler : degerler[0] || null);
  kutu.ayarla = (v) => { degerler = Array.isArray(v) ? v : [v]; ciz(); };
  const ilk = degisince; degisince = null; ciz(); degisince = ilk;
  return kutu;
}

function karakterSecici({ coklu = true }) {
  const kutu = h("div", { class: "secim-cipler" });
  let secili = [];
  const ciz = () => {
    if (!KARAKTERLER.length) { kutu.replaceChildren(h("span", { class: "ipucu" }, "Henüz karakter yok — Karakterler sekmesinden ekle.")); return; }
    kutu.replaceChildren(...KARAKTERLER.map((k) => h("span", {
      class: "cip" + (secili.includes(k.id) ? " secili" : ""),
      onclick: () => {
        secili = secili.includes(k.id) ? secili.filter((x) => x !== k.id) : coklu ? [...secili, k.id] : [k.id];
        ciz();
      },
    }, k.gorseller[0] ? h("img", { src: k.gorseller[0] }) : h("span", {}, "👤"), k.ad)));
  };
  ciz();
  kutu.deger = () => (coklu ? secili : secili[0] || null);
  kutu.ayarla = (v) => { secili = (Array.isArray(v) ? v : [v]).filter((x) => KARAKTERLER.some((k) => k.id === x)); ciz(); };
  kutu.ekle = (id) => { if (!secili.includes(id)) { secili = coklu ? [...secili, id] : [id]; ciz(); } };
  return kutu;
}

// ---------- @etiket: yazarken kişi öner, seçince çipi de işaretle ----------
const etiketAdi = (ad) => ad.trim().replace(/\s+/g, "_");
function etiketTamamla(alan, seciciFn) {
  if (alan.dataset.etiket) return;
  alan.dataset.etiket = "1";
  const liste = h("div", { class: "etiket-liste gizli" });
  alan.after(liste);
  let adaylar = [], aktif = 0;
  const kapat = () => { liste.classList.add("gizli"); adaylar = []; };
  const sec = (k) => {
    const once = alan.value.slice(0, alan.selectionStart).replace(/@[^\s@]*$/, "@" + etiketAdi(k.ad) + " ");
    alan.value = once + alan.value.slice(alan.selectionStart);
    alan.selectionStart = alan.selectionEnd = once.length;
    const secici = seciciFn && seciciFn();
    if (secici && secici.ekle) secici.ekle(k.id);
    kapat(); alan.focus();
    alan.dispatchEvent(new Event("input"));
  };
  const ciz = () => liste.replaceChildren(...adaylar.map((k, i) => h("div", { class: "etiket-oge" + (i === aktif ? " aktif" : ""),
    onmousedown: (e) => { e.preventDefault(); sec(k); } },
    k.gorseller[0] ? h("img", { src: k.gorseller[0] }) : h("span", {}, "👤"), "@" + etiketAdi(k.ad),
    h("span", { class: "ipucu" }, ` ${k.gorseller.length} foto`))));
  alan.addEventListener("input", async () => {
    const m = alan.value.slice(0, alan.selectionStart).match(/@([^\s@]*)$/);
    if (!m) return kapat();
    if (!KARAKTERLER.length) await karakterleriGetir();
    const q = m[1].toLocaleLowerCase("tr");
    adaylar = KARAKTERLER.filter((k) => etiketAdi(k.ad).toLocaleLowerCase("tr").startsWith(q)).slice(0, 6);
    aktif = 0;
    if (!adaylar.length) return kapat();
    liste.classList.remove("gizli"); ciz();
  });
  alan.addEventListener("keydown", (e) => {
    if (!adaylar.length) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); aktif = (aktif + (e.key === "ArrowDown" ? 1 : adaylar.length - 1)) % adaylar.length; ciz(); }
    else if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); sec(adaylar[aktif]); }
    else if (e.key === "Escape") kapat();
  });
  alan.addEventListener("blur", () => setTimeout(kapat, 150));
}

// ---------- Rollü ek referans (nesne / stil / sahne) ----------
function referansAlani() {
  const dosya = dosyaAlani({ coklu: true });
  const rol = h("select", {}, h("option", { value: "nesne" }, "Nesne / ürün"), h("option", { value: "stil" }, "Stil"),
    h("option", { value: "sahne" }, "Sahne / arka plan"), h("option", { value: "kimlik" }, "Kimlik (kişi)"));
  const kutu = h("details", { class: "ref-kutu" }, h("summary", { class: "ipucu" }, "Ek referans görselleri (rol ver: ürün, stil, sahne)"),
    dosya, h("label", {}, "Bu görsellerin rolü", rol));
  kutu.deger = () => (dosya.deger() || []).map((yol) => ({ yol, rol: rol.value }));
  kutu.ayarla = (refs) => { if (refs && refs.length) { dosya.ayarla(refs.map((r) => r.yol)); rol.value = refs[0].rol || "nesne"; kutu.open = true; } };
  return kutu;
}

// ---------- Onay penceresi ----------
let BEKLEYEN = null;
function onayGoster(t, sonra) {
  BEKLEYEN = { t, sonra };
  const f = t.fiyat || {};
  // Ücretsiz iş (abonelik metni, ChatGPT resmi, yerel işlem): satın alma onayı sorulmaz, doğrudan başlar
  if (f.tutar === 0 && !t.kredi) { onayEvet(); return; }
  const basit = document.body.classList.contains("basit") || document.body.classList.contains("studyo");   // Stüdyo da sade onay
  const satirlar = [["Model", t.model_adi], ["İş", t.baslik],
    ...Object.entries(t.ozet || {}).filter(([k]) => !/_urls?$/.test(k)).map(([k, v]) => [ETIKET[k] || k, String(v)])];
  const adimSatirlari = (t.adimlar || []).map((a, n) => h("div", { class: "satir" },
    h("span", {}, `${n + 1}. ${a.ad}`),
    h("span", {}, a.kredi ? `≈ ${a.kredi} ElevenLabs kredisi` : a.tutar ? `${dolar(a.tutar)} · ${a.detay || ""}` : "ücretsiz")));
  const yeniToplam = (t.ay_toplami || 0) + (f.tutar || 0);
  if (basit) {   // Basit: tek bakışta fiyat; teknik ayrıntılar katlanır kutuda
    const asim = t.limit && yeniToplam > t.limit;
    $("#onay-icerik").replaceChildren(
      h("div", { class: "tutar" }, f.tutar === null || f.tutar === undefined ? "Fiyat bilinmiyor" : "≈ " + dolar(f.tutar)),
      h("div", { class: "ipucu" }, "Tahmini fiyat. Onaylamadan hiçbir şey ödenmez."),
      t.kredi ? h("div", { class: "ipucu" }, "Seslendirme ses aboneliğinden düşer.") : null,
      ...(f.notlar || []).filter((n) => !/[a-z]_[a-z]/.test(n)).map((n) => h("div", { class: "not" }, "⚠ " + n)),
      h("div", { class: "satir" }, h("span", {}, "Bu ay harcadığın"), h("span", {}, `${dolar(t.ay_toplami)} → ${dolar(yeniToplam)}`)),
      asim ? h("div", { class: "satir asim" }, h("span", {}, "Aylık sınırın"), h("span", {}, `${dolar(t.limit)} — aşılıyor`)) : null,
      h("details", { class: "onay-ayrinti" }, h("summary", { class: "ipucu" }, "Ayrıntılar (model, adımlar)"),
        ...adimSatirlari, ...satirlar.map(([a, b]) => h("div", { class: "satir" }, h("span", {}, a), h("span", {}, b))),
        t.prompt ? h("div", { class: "prompt-kutu" }, t.prompt) : null));
    $("#onay h2").textContent = "Onaylıyor musun?";
    $("#onay-evet").onclick = onayEvet;
    $("#onay-evet").textContent = f.tutar ? `Evet, yap (${dolar(f.tutar)})` : "Evet, yap";
    $("#onay-evet").disabled = !!asim;
    $("#onay").classList.remove("gizli");
    return;
  }
  $("#onay-icerik").replaceChildren(
    h("div", { class: "tutar" }, f.tutar === null || f.tutar === undefined ? "Fiyat bilinmiyor" : dolar(f.tutar)),
    h("div", { class: "ipucu" }, t.adimlar && t.adimlar.length ? `${t.adimlar.length} adım · tahmini` : `${f.detay || f.aciklama || ""} · tahmini`),
    t.kredi ? h("div", { class: "ipucu" }, `+ ElevenLabs ≈ ${t.kredi} kredi` + (t.kalan_kredi ? ` (kalan ${t.kalan_kredi.kalan.toLocaleString("tr")})` : "")) : null,
    ...(f.notlar || []).map((n) => h("div", { class: "not" }, "⚠ " + n)),
    ...(t.atilan_alanlar && t.atilan_alanlar.length ? [h("div", { class: "not" }, "Modelin desteklemediği alanlar çıkarıldı: " + t.atilan_alanlar.join(", "))] : []),
    adimSatirlari.length ? h("div", { style: "margin-top:12px" }, ...adimSatirlari) : null,
    h("div", { style: "margin-top:12px" }, ...satirlar.map(([a, b]) => h("div", { class: "satir" }, h("span", {}, a), h("span", {}, b)))),
    h("div", { class: "satir" }, h("span", {}, "Bu ay toplam"), h("span", {}, `${dolar(t.ay_toplami)} → ${dolar(yeniToplam)}`)),
    t.limit ? h("div", { class: "satir" + (yeniToplam > t.limit ? " asim" : "") }, h("span", {}, "Aylık limit"),
      h("span", {}, yeniToplam > t.limit ? `${dolar(t.limit)} — AŞILIYOR, onaylanamaz` : `${dolar(t.limit)} (kalan ${dolar(t.limit - yeniToplam)})`)) : null,
    t.prompt ? h("details", {}, h("summary", { class: "ipucu" }, "Gönderilecek prompt"), h("div", { class: "prompt-kutu" }, t.prompt)) : null,
  );
  $("#onay h2").textContent = "Satın alma onayı";
  $("#onay-evet").onclick = onayEvet;
  $("#onay-evet").textContent = f.tutar ? `Onayla ve üret (${dolar(f.tutar)})` : "Onayla ve üret";
  $("#onay-evet").disabled = !!(t.limit && yeniToplam > t.limit);
  $("#onay").classList.remove("gizli");
}
$("#onay-iptal").onclick = () => { $("#onay").classList.add("gizli"); BEKLEYEN = null; };
async function onayEvet() {
  if (!BEKLEYEN) return;
  const b = $("#onay-evet"); b.disabled = true;
  try {
    const r = await postJSON(`/api/onayla/${BEKLEYEN.t.teklif_id}`, {});
    $("#onay").classList.add("gizli");
    const ucretsiz = BEKLEYEN.t.fiyat && BEKLEYEN.t.fiyat.tutar === 0;
    if (!document.body.classList.contains("basit") && !document.body.classList.contains("studyo")) bildir(ucretsiz ? "Başladı (ücretsiz)." : "Üretim başladı — Galeri'de takip edebilirsin.");
    else if (!ucretsiz) bildir("Başladı! Hazır olunca haber vereceğim.");
    window.__onaySayac = (window.__onaySayac || 0) + 1;   // testler: onaylanan (ücretsizse otomatik) iş sayısı
    if (window.basitIsBasladi) window.basitIsBasladi(r.is_id, BEKLEYEN.t.baslik);
    const sonra = BEKLEYEN.sonra; BEKLEYEN = null;
    ozetGuncelle(); takipBaslat();
    if (sonra) sonra(r); else sekmeAc("galeri");
  } catch (e) { bildir(e.message, true); }
  b.disabled = false;
}
$("#onay-evet").onclick = onayEvet;
async function teklifAl(buton, fn, sonra) {
  buton.disabled = true;
  try { onayGoster(await fn(), sonra); } catch (e) { bildir(e.message, true); }
  buton.disabled = false;
}

// ---------- Prompt iyileştir (her prompt kutusunda kullanılabilir) ----------
function iyilestirCubugu(alanFn, ayarFn) {
  let eski = null;
  const geri = h("button", { class: "kucuk", type: "button", disabled: true, title: "İyileştirmeden önceki metne dön",
    onclick: () => { if (eski !== null) { alanFn().value = eski; eski = null; geri.disabled = true; } } }, "↺ Geri al");
  const durum = h("span", { class: "ipucu" });
  const btn = h("button", { class: "kucuk", type: "button", title: "Kısa taslağı seçili modele uygun ayrıntılı prompt'a çevirir (metin modeli, ~$0.01–0.05)",
    onclick: (ev) => {
      const alan = alanFn();
      if (!alan.value.trim()) return bildir("Önce kısa bir taslak yaz", true);
      teklifAl(ev.target, () => postJSON("/api/iyilestir/teklif", { taslak: alan.value, ...ayarFn() }), async (r) => {
        durum.textContent = " ⏳ yazılıyor…";
        const i = await isBekle(r.is_id);
        durum.textContent = "";
        if (i.durum === "hata") return bildir(i.hata, true);
        const m = i.dosyalar.find((d) => d.metin);
        if (!m) return bildir("Metin modeli boş döndü", true);
        eski = alan.value; alan.value = m.metin.trim(); geri.disabled = false;
        bildir("Prompt iyileştirildi — beğenmezsen ↺ Geri al");
      });
    } }, "✨ İyileştir");
  return h("div", { class: "is-alt iyilestir-cubugu" }, btn, geri, durum);
}

// ---------- Ayarlar ----------
async function ayarlarAc() {
  const [a, sec, ab] = await Promise.all([api("/api/ayarlar"), api("/api/yaratici/secenekler"), api("/api/abonelik/durum")]);
  const kaynak = h("select", { id: "ay-kaynak" },
    h("option", { value: "abonelik", selected: a.metin_kaynagi !== "fal" || undefined }, "Aboneliğimden (ücretsiz, limitimden düşer)"),
    h("option", { value: "fal", selected: a.metin_kaynagi === "fal" || undefined }, "fal üzerinden (ücretli, hızlı)"));
  const saglayici = h("select", { id: "ay-saglayici" },
    h("option", { value: "claude", selected: ab.secili.saglayici === "claude" || undefined }, "Claude aboneliği" + (ab.claude.hazir ? "" : " (hazır değil)")),
    h("option", { value: "codex", selected: ab.secili.saglayici === "codex" || undefined }, "ChatGPT / Codex aboneliği" + (ab.codex.hazir ? "" : " (hazır değil)")));
  const abModel = h("select", { id: "ay-ab-model" });
  const modelleriCiz = () => abModel.replaceChildren(...ab.modeller[saglayici.value].map((m) =>
    h("option", { value: m.id, selected: (saglayici.value === ab.secili.saglayici && m.id === ab.secili.model) || undefined }, m.ad)));
  saglayici.onchange = modelleriCiz; modelleriCiz();
  const deneSonuc = h("span", { class: "ipucu" });
  const dene = h("button", { class: "kucuk", onclick: async () => {
    deneSonuc.textContent = "⏳ deneniyor…";
    try { const r = await postJSON("/api/abonelik/dene", { saglayici: saglayici.value, model: abModel.value });
      deneSonuc.textContent = r.ok ? `✓ çalışıyor (${r.sure_sn} sn)` : "✗ beklenmeyen cevap"; }
    catch (e) { deneSonuc.textContent = "✗ " + e.message; }
  } }, "Bağlantıyı dene");
  const falModel = h("select", {}, ...sec.metin_modelleri.map((m) => h("option", { value: m.id, selected: m.id === a.metin_modeli || undefined }, m.ad)));
  const falSatir = h("label", { id: "ay-fal-satir" }, "fal metin modeli", falModel);
  const abSatir = h("div", { id: "ay-ab-satir" }, h("div", { class: "yan-yana" }, h("label", {}, "Abonelik", saglayici), h("label", {}, "Model", abModel)),
    h("div", { class: "is-alt" }, dene, deneSonuc));
  const goster = () => { falSatir.classList.toggle("gizli", kaynak.value !== "fal"); abSatir.classList.toggle("gizli", kaynak.value === "fal"); };
  kaynak.onchange = goster; goster();
  const limit = h("input", { type: "number", min: 0, step: "1", placeholder: "Limit yok", value: a.aylik_limit ?? "" });
  $("#onay-icerik").replaceChildren(
    h("label", {}, "Metin işleri (İyileştir, Fikir, Varyasyon, YouTube brief, UGC senaryo, 3D sohbet)", kaynak),
    abSatir, falSatir,
    h("label", {}, "Aylık harcama limiti ($) — aşacak üretim onaylanmaz", limit),
    h("p", { class: "ipucu" }, "Anahtarlar ~/fabrika/.env dosyasında durur; buradan görünmez. Abonelik yolunda bu bilgisayardaki claude / codex girişin kullanılır."));
  $("#onay h2").textContent = "Ayarlar";
  $("#onay-evet").disabled = false;
  $("#onay-evet").textContent = "Kaydet";
  $("#onay-evet").onclick = async () => {
    try {
      await postJSON("/api/ayarlar", { metin_modeli: falModel.value, metin_kaynagi: kaynak.value,
        aylik_limit: limit.value === "" ? null : Number(limit.value) });
      await postJSON("/api/abonelik/secim", { saglayici: saglayici.value, model: abModel.value });
      $("#onay").classList.add("gizli"); bildir("Ayarlar kaydedildi"); ozetGuncelle();
    } catch (e) { bildir(e.message, true); }
  };
  $("#onay").classList.remove("gizli");
}

// Galeriden: aynı ayarlarla forma geri yükle / varyasyon
async function tekrarUret(i) {
  sekmeAc("uret");
  ON_DOLDUR = { ...i.girdi };
  await modelSec(i.endpoint);
}
function varyasyon(i, buton) {
  teklifAl(buton, () => postJSON("/api/iyilestir/teklif", { taslak: i.girdi.prompt, hedef_endpoint: i.endpoint, tur: "varyasyon",
    oran: i.girdi.aspect_ratio || null }), async (r) => {
    bildir("Varyasyon prompt'u yazılıyor…");
    const s = await isBekle(r.is_id);
    if (s.durum === "hata") return bildir(s.hata, true);
    const m = s.dosyalar.find((d) => d.metin);
    await tekrarUret({ ...i, girdi: { ...i.girdi, prompt: m ? m.metin.trim() : i.girdi.prompt } });
    bildir("Varyasyon forma yüklendi — fiyatı görüp üretebilirsin");
  });
}

// ---------- ÜRET ----------
const MODLAR = [
  ["gorsel", "Görsel"], ["gorsel-duzenle", "Görsel düzenle"], ["video", "Video"],
  ["gorselden-video", "Görselden video"], ["referansli-video", "Referanslı video (karakter)"],
  ["video-duzenle", "Video düzenle / uzat"],
];
let MOD = "gorsel", ENDPOINT = null, FORM_ALANLARI = [], KARAKTER_SEC = null, KAMERA_SEC = null, ON_DOLDUR = null, REF_SEC = null, ON_EK = null;

function modlariCiz() {
  $("#modlar").replaceChildren(...MODLAR.map(([id, ad]) => h("button", { class: id === MOD ? "aktif" : "", onclick: () => modSec(id) }, ad)));
}
let MOD_SAYAC = 0, MODEL_SAYAC = 0;
async function modSec(mod, onDoldur = null) {
  MOD = mod; ON_DOLDUR = onDoldur; modlariCiz();
  const benim = ++MOD_SAYAC;
  $("#modeller").replaceChildren(h("div", { class: "ipucu" }, "Yükleniyor…"));
  try {
    const liste = await api(`/api/modeller?mod=${mod}`);
    if (benim !== MOD_SAYAC) return; // bu arada başka mod seçildi
    $("#modeller").replaceChildren(...liste.map(modelKarti));
    if (liste[0]) modelSec(liste[0].endpoint);
  } catch (e) { $("#modeller").replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
}
function fiyatYazisi(f) {
  if (!f) return "";
  if (f.birim === "units") return "değişken fiyat";
  const b = f.birim === "seconds" ? "/sn" : f.birim === "images" ? "/görsel" : f.birim === "megapixels" ? "/megapiksel" : ` / ${f.birim}`;
  return `${dolar(f.birim_fiyat)}${b}`;
}
function modelKarti(m) {
  return h("div", { class: "model", "data-endpoint": m.endpoint, onclick: () => modelSec(m.endpoint) },
    h("div", { class: "ad" }, m.ad || m.endpoint),
    m.fiyat ? h("div", { class: "fiyat" }, fiyatYazisi(m.fiyat)) : null,
    h("div", { class: "id" }, m.endpoint));
}
let araZaman;
$("#ara-q").addEventListener("input", () => {
  clearTimeout(araZaman);
  araZaman = setTimeout(async () => {
    const q = $("#ara-q").value.trim();
    if (q.length < 2) return $("#ara-sonuc").replaceChildren();
    try {
      const l = await api(`/api/ara?q=${encodeURIComponent(q)}&mod=${MOD}`);
      $("#ara-sonuc").replaceChildren(...l.map(modelKarti));
    } catch (e) { bildir(e.message, true); }
  }, 350);
});

function alanCiz(a) {
  let el;
  const v = a.varsayilan;
  switch (a.tur) {
    case "uzun_metin": el = h("textarea", { rows: a.ad === "prompt" ? 5 : 2 }); if (v) el.value = v; break;
    case "metin": el = h("input", { value: v ?? "" }); break;
    case "sayi": el = h("input", { type: "number", value: v ?? "", min: a.min, max: a.max, step: "any" }); break;
    case "onay": el = h("input", { type: "checkbox" }); el.checked = !!v; break;
    case "secim": el = h("select", {}, ...(a.zorunlu || v !== null ? [] : [h("option", { value: "" }, "—")]), ...a.secenekler.map((s) => h("option", { value: s, selected: String(s) === String(v) || undefined }, secenekAdi(s)))); break;
    case "gorsel": el = dosyaAlani({}); break;
    case "gorseller": el = dosyaAlani({ coklu: true }); break;
    case "video": el = dosyaAlani({ kabul: "video/*" }); break;
    case "videolar": el = dosyaAlani({ kabul: "video/*", coklu: true }); break;
    case "ses": el = dosyaAlani({ kabul: "audio/*" }); break;
    case "sesler": el = dosyaAlani({ kabul: "audio/*", coklu: true }); break;
    default: el = h("textarea", { rows: 2, placeholder: "JSON" }); if (v) el.value = JSON.stringify(v);
  }
  el.dataset.alan = a.ad;
  const lbl = h("label", { title: a.aciklama || "" }, ETIKET[a.ad] || a.ad, a.zorunlu ? h("span", { class: "zorunlu" }, " *") : null, el);
  lbl.alan = a; lbl.el = el;
  return lbl;
}
function alanDegeri(lbl) {
  const { alan: a, el } = lbl;
  if (el.deger) return el.deger();
  if (a.tur === "onay") return el.checked;
  const v = el.value;
  if (v === "") return null;
  if (a.tur === "sayi") return Number(v);
  if (a.tur === "secim") { const s = a.secenekler.find((x) => String(x) === v); return s ?? v; }
  if (a.tur === "json") { try { return JSON.parse(v); } catch { throw new Error(`${a.ad}: geçersiz JSON`); } }
  return v;
}

async function modelSec(endpoint) {
  ENDPOINT = endpoint;
  const benim = ++MODEL_SAYAC;
  const eski = () => benim !== MODEL_SAYAC;
  $$(".model").forEach((m) => m.classList.toggle("secili", m.dataset.endpoint === endpoint));
  $("#form").replaceChildren(h("div", { class: "ipucu" }, "Model ayarları yükleniyor…"));
  try {
    const s = await api(`/api/sema?endpoint=${encodeURIComponent(endpoint)}`);
    if (eski()) return;
    const b = s.bilgi || {};
    $("#model-baslik").replaceChildren(h("h2", {}, b.ad || endpoint, s.fiyat ? h("span", { class: "fiyat", style: "font-size:13px;color:var(--vurgu);margin-left:8px" }, fiyatYazisi(s.fiyat)) : null), h("p", {}, b.aciklama || ""));
    const onemli = s.alanlar.filter((a) => a.onemli), diger = s.alanlar.filter((a) => !a.onemli);
    FORM_ALANLARI = [];
    const ciz = (a) => { const l = alanCiz(a); FORM_ALANLARI.push(l); return l; };
    $("#form").replaceChildren(...onemli.map(ciz), diger.length ? h("details", { class: "gelismis" }, h("summary", {}, `Gelişmiş ayarlar (${diger.length})`), ...diger.map(ciz)) : "");
    // ekstra: karakter + kamera
    const ekstra = [];
    const referansli = s.alanlar.some((a) => ["image_urls", "image_url", "start_image_url"].includes(a.ad));
    KARAKTER_SEC = null; KAMERA_SEC = null; REF_SEC = null;
    if (referansli && MOD !== "gorsel") {
      await karakterleriGetir();
      if (eski()) return;
      KARAKTER_SEC = karakterSecici({ coklu: true });
      REF_SEC = referansAlani();
      ekstra.push(h("label", {}, "Kişiler (prompt'ta @Ad yazınca da seçilir · aynı kişinin fotoğrafları tek kişi sayılır)", KARAKTER_SEC), REF_SEC);
    }
    if (MOD.includes("video") && s.alanlar.some((a) => a.ad === "prompt")) {
      if (!KAMERA.length) KAMERA = await api("/api/kamera");
      if (eski()) return;
      KAMERA_SEC = h("select", {}, ...KAMERA.map((k) => h("option", { value: k.id }, k.etiket)));
      ekstra.push(h("label", {}, "Kamera hareketi", KAMERA_SEC));
    }
    $("#ekstra").replaceChildren(...ekstra);
    const promptLbl = FORM_ALANLARI.find((l) => l.alan.ad === "prompt");
    if (promptLbl && KARAKTER_SEC) etiketTamamla(promptLbl.el, () => KARAKTER_SEC);
    if (promptLbl) promptLbl.after(iyilestirCubugu(() => promptLbl.el, () => ({
      hedef_endpoint: ENDPOINT,
      tur: MOD.includes("video") ? "video" : MOD === "gorsel-duzenle" ? "duzenle" : "gorsel",
      karakterler: KARAKTER_SEC ? KARAKTER_SEC.deger() : [],
      oran: (FORM_ALANLARI.find((l) => l.alan.ad === "aspect_ratio") || {}).el?.value || null,
      sure: Number(String((FORM_ALANLARI.find((l) => l.alan.ad === "duration") || {}).el?.value || "").replace(/\D/g, "")) || null,
    })));
    if (ON_DOLDUR) {
      for (const l of FORM_ALANLARI) {
        const v = ON_DOLDUR[l.alan.ad];
        if (v === undefined || v === null) continue;
        if (l.el.ayarla) l.el.ayarla(v);
        else if (l.alan.tur === "onay") l.el.checked = !!v;
        else l.el.value = typeof v === "object" ? JSON.stringify(v) : v;
      }
      ON_DOLDUR = null;
    }
    if (ON_EK) {
      if (KARAKTER_SEC && ON_EK.karakterler) KARAKTER_SEC.ayarla(ON_EK.karakterler);
      if (REF_SEC && ON_EK.referanslar) REF_SEC.ayarla(ON_EK.referanslar);
      if (KAMERA_SEC && ON_EK.kamera) KAMERA_SEC.value = ON_EK.kamera;
      ON_EK = null;
    }
  } catch (e) { $("#form").replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
}

function formDurumu() {
  const girdi = {};
  for (const l of FORM_ALANLARI) { const v = alanDegeri(l); if (v !== null && !(Array.isArray(v) && !v.length)) girdi[l.alan.ad] = v; }
  return { mod: MOD, endpoint: ENDPOINT, girdi, karakterler: KARAKTER_SEC ? KARAKTER_SEC.deger() : [],
    referanslar: REF_SEC ? REF_SEC.deger() : [], kamera: KAMERA_SEC && KAMERA_SEC.value !== "yok" ? KAMERA_SEC.value : null };
}

// ---------- Şablonlarım ----------
let SABLONLAR = [];
async function sablonCubuguCiz() {
  try { SABLONLAR = await api("/api/sablonlar"); } catch { SABLONLAR = []; }
  const sec = h("select", { id: "sablon-sec" }, h("option", { value: "" }, SABLONLAR.length ? `Şablonlarım (${SABLONLAR.length})…` : "Henüz şablon yok"),
    ...SABLONLAR.map((x) => h("option", { value: x.id }, x.ad)));
  sec.onchange = () => { const x = SABLONLAR.find((y) => y.id === sec.value); if (x) sablonYukle(x); };
  $("#sablon-cubugu").replaceChildren(sec,
    h("button", { class: "kucuk", id: "sablon-kaydet", onclick: sablonKaydet }, "💾 Şablon olarak kaydet"),
    h("button", { class: "kucuk", title: "Seçili şablonu sil", onclick: async () => {
      if (!sec.value) return bildir("Silmek için önce şablon seç", true);
      await fetch(`/api/sablonlar/${sec.value}`, { method: "DELETE" }); bildir("Şablon silindi"); sablonCubuguCiz();
    } }, "🗑"));
}
async function sablonKaydet() {
  if (!ENDPOINT) return bildir("Önce bir model seç", true);
  let d;
  try { d = formDurumu(); } catch (e) { return bildir(e.message, true); }
  const ad = h("input", { id: "sablon-ad", placeholder: "ör. Kafe sahnesi — Ayşe", value: (d.girdi.prompt || "").slice(0, 40) });
  $("#onay-icerik").replaceChildren(h("label", {}, "Şablon adı (aynı ad varsa üzerine yazılır)", ad),
    h("p", { class: "ipucu" }, "Model, prompt, tüm ayarlar, kişiler ve referanslar kaydedilir. Ücret yok."));
  $("#onay h2").textContent = "Şablon kaydet";
  $("#onay-evet").disabled = false; $("#onay-evet").textContent = "Kaydet";
  $("#onay-evet").onclick = async () => {
    try { await postJSON("/api/sablonlar", { ...d, ad: ad.value }); $("#onay").classList.add("gizli"); bildir("Şablon kaydedildi"); sablonCubuguCiz(); }
    catch (e) { bildir(e.message, true); }
  };
  $("#onay").classList.remove("gizli"); ad.focus(); ad.select();
}
async function sablonYukle(x) {
  sekmeAc("uret");
  await modSec(x.mod || "gorsel");
  ON_DOLDUR = { ...x.girdi }; ON_EK = { karakterler: x.karakterler, referanslar: x.referanslar, kamera: x.kamera };
  await modelSec(x.endpoint);
  bildir(`"${x.ad}" şablonu yüklendi`);
}
sablonCubuguCiz();

$("#fiyat-al").addEventListener("click", (ev) => teklifAl(ev.target, () => {
  const d = formDurumu(), girdi = d.girdi;
  return postJSON("/api/teklif", {
    endpoint: ENDPOINT, girdi, referanslar: d.referanslar,
    karakterler: d.karakterler,
    kamera: KAMERA_SEC && KAMERA_SEC.value !== "yok" ? KAMERA_SEC.value : null,
    baslik: (girdi.prompt || "").slice(0, 60) || "Serbest üretim",
  });
}));

// ---------- TARİFLER ----------
let TARIFLER = [];
async function tarifleriYukle() {
  TARIFLER = await api("/api/tarifler");
  $("#tarif-form-alan").classList.add("gizli");
  $("#tarif-liste").classList.remove("gizli");
  $("#tarif-liste").replaceChildren(...TARIFLER.map((t) => h("div", { class: "kart tik", onclick: () => tarifAc(t) },
    h("h3", {}, t.ad), h("p", {}, t.aciklama), h("span", { class: "etiket" }, t.tur === "video" ? "🎬 video" : "🖼 görsel"))));
}
$("#tarif-geri").onclick = () => tarifleriYukle();
let TARIF_ALANLARI = [], AKTIF_TARIF = null;
async function tarifAc(t) {
  AKTIF_TARIF = t;
  await karakterleriGetir();
  $("#tarif-liste").classList.add("gizli");
  $("#tarif-form-alan").classList.remove("gizli");
  $("#tarif-ad").textContent = t.ad;
  $("#tarif-aciklama").textContent = t.aciklama;
  TARIF_ALANLARI = t.alanlar.map((a) => {
    let el;
    if (a.tur === "karakter") el = karakterSecici({ coklu: false });
    else if (a.tur === "gorsel") el = dosyaAlani({});
    else if (a.tur === "video") el = dosyaAlani({ kabul: "video/*" });
    else if (a.tur === "secim") el = h("select", {}, ...a.secenekler.map((s) => h("option", { value: s.id }, s.etiket)));
    else if (a.tur === "uzun_metin") { el = h("textarea", { rows: 3 }); el.value = a.varsayilan || ""; }
    else el = h("input", { value: a.varsayilan || "" });
    return { a, el, lbl: h("label", {}, a.etiket, a.zorunlu === false ? " (isteğe bağlı)" : "", el) };
  });
  $("#tarif-form").replaceChildren(...TARIF_ALANLARI.map((x) => x.lbl));
}
$("#tarif-fiyat").addEventListener("click", (ev) => teklifAl(ev.target, () => {
  const degerler = {};
  for (const { a, el } of TARIF_ALANLARI) degerler[a.ad] = el.deger ? el.deger() : el.value;
  return postJSON(`/api/tarifler/${AKTIF_TARIF.id}/teklif`, { degerler });
}));

// ---------- KARAKTERLER ----------
$("#yeni-karakter-ac").onclick = () => $("#yeni-karakter").classList.toggle("gizli");
$$("[data-yk]").forEach((b) => b.addEventListener("click", () => {
  $$("[data-yk]").forEach((x) => x.classList.toggle("aktif", x === b));
  $("#yk-foto").classList.toggle("gizli", b.dataset.yk !== "foto");
  $("#yk-ai").classList.toggle("gizli", b.dataset.yk !== "ai");
}));
$("#yk-kaydet").onclick = async () => {
  const ad = $("#yk-ad").value.trim();
  if (!ad) return bildir("Ad gerekli", true);
  const fd = new FormData();
  fd.append("ad", ad); fd.append("tanim", $("#yk-tanim").value.trim());
  for (const f of $("#yk-dosyalar").files) fd.append("dosyalar", f);
  try {
    await api("/api/karakterler", { method: "POST", body: fd });
    $("#yk-ad").value = ""; $("#yk-tanim").value = ""; $("#yk-dosyalar").value = "";
    $("#yeni-karakter").classList.add("gizli");
    bildir("Karakter kaydedildi"); karakterleriYukle();
  } catch (e) { bildir(e.message, true); }
};
$("#yk-ai-uret").addEventListener("click", (ev) => {
  const ad = $("#yk-ad").value.trim(), tanim = $("#yk-tanim").value.trim();
  if (!ad || !tanim) return bildir("AI ile üretmek için ad ve tanım gerekli", true);
  teklifAl(ev.target, () => postJSON("/api/karakterler/ai-teklif", { ad, tanim, adet: Number($("#yk-adet").value), endpoint: $("#yk-model").value }),
    () => { bildir("Adaylar üretiliyor — bitince burada görünecek."); karakterleriYukle(); });
});

async function karakterleriYukle() {
  await karakterleriGetir();
  // Adaylar: tamamlanmış "karakter_taslak" işleri
  const isler = await api("/api/isler?limit=60");
  const adaylar = isler.filter((i) => i.ek && i.ek.karakter_taslak && !i.ek.secildi);
  const bekleyen = adaylar.filter((i) => i.durum === "kuyrukta" || i.durum === "isleniyor");
  const hazir = adaylar.filter((i) => i.durum === "tamamlandi");
  $("#adaylar").replaceChildren(
    ...(bekleyen.length ? [h("p", { class: "ipucu" }, `⏳ ${bekleyen.length} aday üretimi sürüyor…`)] : []),
    ...hazir.map((i) => h("div", { class: "panel" },
      h("h3", {}, `Adaylar: ${i.ek.karakter_taslak.ad}`),
      h("p", { class: "ipucu" }, "Beğendiğini seç; karakter o görselle oluşturulur."),
      h("div", { class: "kartlar" }, ...i.dosyalar.map((d, n) => h("div", { class: "kart" },
        h("img", { src: d.yol }),
        h("button", { class: "ana-buton", style: "margin-top:8px;width:100%", onclick: async () => {
          try {
            await postJSON("/api/karakterler/istan", { is_id: i.id, index: n, ad: i.ek.karakter_taslak.ad, tanim: i.ek.karakter_taslak.tanim });
            bildir("Karakter oluşturuldu"); karakterleriYukle();
          } catch (e) { bildir(e.message, true); }
        } }, "Bunu seç")))))),
  );
  if (bekleyen.length) takipBaslat();
  $("#karakter-liste").replaceChildren(...KARAKTERLER.map(karakterKarti));
}
function karakterKarti(k) {
  const tanim = h("textarea", { rows: 2 }); tanim.value = k.tanim || "";
  tanim.addEventListener("change", () => api(`/api/karakterler/${k.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tanim: tanim.value }) }).then(() => bildir("Tanım kaydedildi")));
  const dosya = h("input", { type: "file", accept: "image/*", multiple: true, class: "gizli" });
  dosya.addEventListener("change", async () => {
    const fd = new FormData(); for (const f of dosya.files) fd.append("dosyalar", f);
    try { await api(`/api/karakterler/${k.id}/gorsel`, { method: "POST", body: fd }); karakterleriYukle(); } catch (e) { bildir(e.message, true); }
  });
  return h("div", { class: "kart" },
    h("h3", {}, k.ad),
    h("div", { class: "karakter-gorseller" }, ...k.gorseller.map((g) => h("div", { class: "kg" }, h("img", { src: g }),
      h("button", { class: "sil", title: "Görseli sil", onclick: () => api(`/api/karakterler/${k.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sil_gorsel: g }) }).then(karakterleriYukle) }, "×")))),
    h("label", {}, "Tanım (prompt'a eklenir)", tanim),
    h("div", { class: "is-alt" },
      dosya,
      h("button", { class: "kucuk", onclick: () => dosya.click() }, "+ Görsel"),
      h("button", { class: "kucuk", onclick: (ev) => teklifAl(ev.target, () => postJSON(`/api/karakterler/${k.id}/aci-teklif`, {}), () => bildir("Açı seti üretiliyor; bitince karaktere otomatik eklenecek.")) }, "Açı seti üret"),
      h("button", { class: "kucuk tehlike", onclick: async () => { if (confirmSil(k.ad)) { await api(`/api/karakterler/${k.id}`, { method: "DELETE" }); karakterleriYukle(); } } }, "Sil")));
}
// Tarayıcı confirm() yerine iki tık ile silme
const SIL_BEKLE = {};
function confirmSil(ad) {
  if (SIL_BEKLE[ad] && Date.now() - SIL_BEKLE[ad] < 4000) { delete SIL_BEKLE[ad]; return true; }
  SIL_BEKLE[ad] = Date.now(); bildir(`Silmek için tekrar tıkla: ${ad}`); return false;
}

// ---------- GALERİ ----------
// ---------- Galeri: filtre, seçim, toplu işlem ----------
const SECILI = new Set();           // seçili dosya yolları
const YOL_IS = new Map();           // dosya yolu -> iş id
const GF = { q: "", klasor: "", favori: false, tur: "" };
let GALERI_ISLER = [];
function galeriSorgu(limit = 120) {
  const p = new URLSearchParams({ limit });
  if (GF.q) p.set("q", GF.q);
  if (GF.favori) p.set("favori", "true");
  else if (GF.klasor) p.set("klasor", GF.klasor);
  if (GF.tur) p.set("tur", GF.tur);
  return "/api/isler?" + p;
}
function secimKutusu(yol) {
  const k = h("input", { type: "checkbox", title: "Seç (karşılaştır, klasöre taşı, zip…)", class: "secim-kutu" });
  k.checked = SECILI.has(yol);
  k.onchange = () => { k.checked ? SECILI.add(yol) : SECILI.delete(yol); k.closest("figure").classList.toggle("secili-medya", k.checked); secimCubuguCiz(); };
  return k;
}
const seciliIsler = () => [...new Set([...SECILI].map((y) => YOL_IS.get(y)).filter(Boolean))];

async function galeriAracKur() {
  if ($("#galeri-arac").dataset.kurulu) return klasorleriCiz();
  $("#galeri-arac").dataset.kurulu = "1";
  let zaman = null;
  const ara = h("input", { id: "galeri-ara", type: "search", placeholder: "🔍 Başlık, prompt veya model ara…" });
  ara.oninput = () => { clearTimeout(zaman); zaman = setTimeout(() => { GF.q = ara.value.trim(); galeriYukle(); }, 300); };
  const turler = [["", "Tümü"], ["gorsel", "Görsel"], ["video", "Video"], ["ses", "Ses"], ["metin", "Metin"]];
  const turKutu = h("div", { class: "tur-filtre", id: "tur-filtre" }, ...turler.map(([id, ad]) => h("button", {
    class: "kucuk" + (GF.tur === id ? " aktif" : ""), "data-tur": id,
    onclick: (e) => { GF.tur = id; $$("#tur-filtre button").forEach((b) => b.classList.toggle("aktif", b === e.target)); galeriYukle(); } }, ad)));
  const yukle = dosyaAlani({ degisince: (v) => { if (v) duzenleAc(v); } });
  $("#galeri-arac").replaceChildren(
    h("div", { class: "galeri-satir" }, ara, h("select", { id: "klasor-sec" }), turKutu,
      h("details", { class: "galeri-yukle" }, h("summary", { class: "kucuk" }, "✏ Görsel yükle ve düzenle"), yukle)),
    h("div", { class: "galeri-satir", id: "secim-cubugu" }));
  $("#klasor-sec").onchange = (e) => {
    const v = e.target.value;
    GF.favori = v === "__fav"; GF.klasor = v === "__fav" ? "" : v;
    galeriYukle();
  };
  klasorleriCiz(); secimCubuguCiz();
}
async function klasorleriCiz() {
  let k = { klasorler: [], favori: 0 };
  try { k = await api("/api/klasorler"); } catch {}
  const sec = $("#klasor-sec"), deger = GF.favori ? "__fav" : GF.klasor;
  sec.replaceChildren(h("option", { value: "" }, "📂 Tüm klasörler"), h("option", { value: "__fav" }, `⭐ Favoriler (${k.favori})`),
    h("option", { value: "-" }, "Klasörsüz"), ...k.klasorler.map((x) => h("option", { value: x.ad }, `📁 ${x.ad} (${x.adet})`)));
  sec.value = deger;
  KLASORLER = k.klasorler.map((x) => x.ad);
}
let KLASORLER = [];
function secimCubuguCiz() {
  const n = SECILI.size, isN = seciliIsler().length;
  $("#secim-cubugu").replaceChildren(
    h("button", { class: "kucuk", disabled: n < 2 || undefined, onclick: () => karsilastirAc([...SECILI].slice(0, 6)) }, `⇆ Karşılaştır`),
    h("button", { class: "kucuk", disabled: !n || undefined, onclick: () => klasorSor(seciliIsler()) }, "📁 Klasöre taşı"),
    h("button", { class: "kucuk", disabled: !n || undefined, onclick: () => topluIslem({ favori: true }, "Favorilere eklendi") }, "⭐ Favori"),
    h("button", { class: "kucuk", disabled: !n || undefined, onclick: zipIndir }, "⬇ Zip indir"),
    h("button", { class: "kucuk tehlike", disabled: !n || undefined, onclick: () => { if (confirmSil(`${isN} iş`)) topluIslem({ sil: true }, `${isN} iş silindi`); } }, "Sil"),
    h("button", { class: "kucuk", onclick: () => { GALERI_ISLER.forEach((i) => i.dosyalar.forEach((d) => d.yol && SECILI.add(d.yol))); galeriCiz(); } }, "Hepsini seç"),
    n ? h("button", { class: "kucuk", onclick: () => { SECILI.clear(); galeriCiz(); } }, "Seçimi temizle") : null,
    h("span", { class: "ipucu" }, n ? `${n} dosya · ${isN} iş seçili` : "Kutularla seç · görsele tıkla: tam ekran (← → gezin, F favori, Esc kapat)"));
}
async function topluIslem(govde, mesaj) {
  try {
    await postJSON("/api/isler/toplu", { idler: seciliIsler(), ...govde });
    if (govde.sil) SECILI.clear();
    bildir(mesaj); await galeriYukle(); ozetGuncelle();
  } catch (e) { bildir(e.message, true); }
}
function klasorSor(idler, mevcut = "") {
  const ad = h("input", { id: "klasor-ad", list: "klasor-oneri", placeholder: "ör. Kurban kampanyası", value: mevcut });
  $("#onay-icerik").replaceChildren(h("label", {}, "Klasör adı (boş bırak = klasörden çıkar)", ad),
    h("datalist", { id: "klasor-oneri" }, ...KLASORLER.map((k) => h("option", { value: k }))),
    h("div", { class: "is-alt" }, ...KLASORLER.map((k) => h("button", { class: "kucuk", onclick: () => { ad.value = k; } }, "📁 " + k))));
  $("#onay h2").textContent = `Klasöre taşı (${idler.length} iş)`;
  $("#onay-evet").disabled = false; $("#onay-evet").textContent = "Taşı";
  $("#onay-evet").onclick = async () => {
    try { await postJSON("/api/isler/toplu", { idler, klasor: ad.value }); $("#onay").classList.add("gizli"); bildir(ad.value ? `"${ad.value}" klasörüne taşındı` : "Klasörden çıkarıldı"); galeriYukle(); }
    catch (e) { bildir(e.message, true); }
  };
  $("#onay").classList.remove("gizli"); ad.focus();
}
async function zipIndir() {
  try {
    const r = await fetch("/api/zip", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ yollar: [...SECILI] }) });
    if (!r.ok) throw new Error((await r.json()).detail || "Zip hazırlanamadı");
    const url = URL.createObjectURL(await r.blob());
    const a = h("a", { href: url, download: `fabrika_${SECILI.size}_dosya.zip` }); document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    bildir(`${SECILI.size} dosya zip olarak indiriliyor`);
  } catch (e) { bildir(e.message, true); }
}
async function favoriDegistir(i) {
  try { await api(`/api/isler/${i.id}`, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify({ favori: !i.favori }) });
    i.favori = i.favori ? 0 : 1; galeriCiz(); klasorleriCiz(); } catch (e) { bildir(e.message, true); }
}
async function detayGoster(i) {
  const d = await api(`/api/isler/${i.id}`);
  const satir = (k, v) => v === undefined || v === null || v === "" ? null : h("div", { class: "satir" }, h("span", {}, k), h("span", {}, String(v)));
  $("#onay-icerik").replaceChildren(
    satir("Başlık", d.baslik), satir("Durum", DURUM_YAZI[d.durum] || d.durum), satir("Model", d.endpoint), satir("Tutar", dolar(d.tutar)),
    satir("Başladı", (d.olusturma || "").replace("T", " ")), satir("Süre", d.sure_sn != null ? `${d.sure_sn} sn` : null),
    satir("Klasör", d.klasor), satir("Favori", d.favori ? "⭐" : null),
    ...(d.adimlar || []).map((a, n) => {
      const g = { ...(a.girdi || Object.fromEntries(Object.entries(a).filter(([k]) => !["ad", "tur", "girdi"].includes(k)))) };
      const metin = g.prompt || g.metin; delete g.prompt; delete g.metin;
      return h("details", { open: n === 0 || undefined }, h("summary", {}, `Adım ${n + 1}: ${a.ad || a.endpoint || a.islem || a.tur}`),
        metin ? h("pre", { class: "prompt-kutu detay-json" }, metin) : null,
        Object.keys(g).length ? h("pre", { class: "prompt-kutu detay-json" }, JSON.stringify(g, null, 2)) : null);
    }),
    d.ek && Object.keys(d.ek).length ? h("details", {}, h("summary", {}, "Ek bilgi"), h("pre", { class: "prompt-kutu detay-json" }, JSON.stringify(d.ek, null, 2))) : null,
    d.girdi && d.girdi.prompt ? h("button", { class: "kucuk", onclick: () => { navigator.clipboard.writeText(d.girdi.prompt); bildir("Prompt kopyalandı"); } }, "📋 Prompt'u kopyala") : null);
  $("#onay h2").textContent = "Üretim detayı";
  $("#onay-evet").disabled = false; $("#onay-evet").textContent = "Kapat";
  $("#onay-evet").onclick = () => $("#onay").classList.add("gizli");
  $("#onay").classList.remove("gizli");
}

// ---------- Tam ekran görüntüleyici: ← → gezin, F favori, D indir, E düzenle, Esc kapat ----------
let GORUNTU = null;
// Basit moddayken görüntüleyici Pro ekranlarına atlamaz: düzenleme Basit'in "Değiştir" akışında açılır
const basitMi = () => document.body.classList.contains("basit");
const duzenle = (yol) => (basitMi() && window.basitDegistir ? window.basitDegistir(yol) : duzenleAc(yol));
// disaridan: [{ yol, baslik }] verilirse galeri yerine o liste gezilir (ör. hikâye kareleri)
function goruntuleyiciAc(yol, disaridan = null) {
  const liste = disaridan ? disaridan.map((x) => ({ d: { yol: x.yol, tip: x.tip || "image/png" }, i: { baslik: x.baslik || "", favori: false } })) : GALERI_ISLER.flatMap((i) => i.dosyalar.filter((d) => d.yol && /^(image|video)/.test(d.tip || (/\.(mp4|mov|webm)$/i.test(d.yol) ? "video" : "image"))).map((d) => ({ d, i })));
  let n = Math.max(0, liste.findIndex((x) => x.d.yol === yol));
  if (!liste.length) return;
  const perde = h("div", { class: "goruntu-perde", id: "goruntuleyici" });
  const ciz = () => {
    const { d, i } = liste[n];
    const video = /video/.test(d.tip || "") || /\.(mp4|mov|webm)$/i.test(d.yol);
    perde.replaceChildren(
      h("div", { class: "goruntu-ust" }, h("b", {}, `${n + 1} / ${liste.length}`), h("span", { class: "ipucu" }, i.baslik || ""),
        h("span", { style: "margin-left:auto" }),
        i.id ? h("button", { class: "kucuk", onclick: () => favoriDegistir(i).then(ciz) }, i.favori ? "★ Favoride" : "☆ Favori (F)") : null,
        !video ? h("button", { class: "kucuk", onclick: () => { kapat(); duzenle(d.yol); } }, basitMi() ? "🪄 Değiştir (E)" : "✏ Düzenle (E)") : null,
        h("a", { class: "kucuk", href: d.yol, download: "" }, "⬇ İndir (D)"),
        basitMi() || !i.id ? null : h("button", { class: "kucuk", onclick: () => { kapat(); detayGoster(i); } }, "ℹ Detay (I)"),
        h("button", { class: "kucuk", onclick: kapat }, "✕")),
      h("button", { class: "goruntu-ok sol", onclick: () => git(-1) }, "‹"),
      video ? h("video", { class: "goruntu-medya", src: d.yol, controls: true, autoplay: true, loop: true })
        : h("img", { class: "goruntu-medya", src: d.yol }),
      h("button", { class: "goruntu-ok sag", onclick: () => git(1) }, "›"));
  };
  const git = (k) => { n = (n + k + liste.length) % liste.length; ciz(); };
  const tus = (e) => {
    if (e.key === "ArrowRight") git(1); else if (e.key === "ArrowLeft") git(-1);
    else if (e.key === "Escape") kapat();
    else if ((e.key === "f" || e.key === "F") && liste[n].i.id) favoriDegistir(liste[n].i).then(ciz);
    else if (e.key === "d" || e.key === "D") perde.querySelector("a[download]").click();
    else if (e.key === "e" || e.key === "E") { const y = liste[n].d.yol; kapat(); duzenle(y); }
    else if ((e.key === "i" || e.key === "I") && !basitMi() && liste[n].i.id) { const i = liste[n].i; kapat(); detayGoster(i); }
  };
  const kapat = () => { perde.remove(); window.removeEventListener("keydown", tus); GORUNTU = null; };
  perde.onclick = (e) => { if (e.target === perde) kapat(); };
  window.addEventListener("keydown", tus);
  document.body.append(perde); GORUNTU = { kapat }; ciz();
}

function galeriCiz() {
  YOL_IS.clear();
  GALERI_ISLER.forEach((i) => i.dosyalar.forEach((d) => d.yol && YOL_IS.set(d.yol, i.id)));
  const filtreli = GF.q || GF.klasor || GF.favori || GF.tur;
  $("#is-liste").replaceChildren(...(GALERI_ISLER.length ? GALERI_ISLER.map(isKarti)
    : [h("p", { class: "ipucu" }, filtreli ? "Bu filtreye uyan üretim yok." : "Henüz üretim yok.")]));
  secimCubuguCiz();
}
async function galeriYukle() {
  await galeriAracKur();
  GALERI_ISLER = await api(galeriSorgu());
  const calisan = GALERI_ISLER.filter((i) => i.durum === "kuyrukta" || i.durum === "isleniyor").length;
  $("#calisan").textContent = calisan; $("#calisan").classList.toggle("gizli", !calisan);
  galeriCiz();
  if (calisan) takipBaslat();
}
const DURUM_YAZI = { kuyrukta: "⏳ Kuyrukta", isleniyor: "⚙️ Üretiliyor", tamamlandi: "✓ Hazır", hata: "✗ Hata" };
const tekrarlanabilir = (i) => i.girdi && !(i.adim && i.adim.toplam > 1) && !String(i.endpoint).startsWith("openrouter")
  && i.endpoint !== "yerel" && !Object.values(i.girdi).some((v) => typeof v === "string" && /^@\d+\./.test(v));
// Toplu üretim destesi: aynı işin birden çok resmi/videosu üst üste durur; üstüne gelince (dokununca) açılır
function deste(yollar, icerik, etiket = "") {
  const vid = (y) => /\.(mp4|mov|webm)$/i.test(y);
  const kapak = yollar.slice(0, 3).map((y, n) => vid(y)
    ? h("video", { class: "deste-kat", src: y, muted: true, preload: "metadata", style: `--n:${n}` })
    : h("img", { class: "deste-kat", src: y, loading: "lazy", alt: "", style: `--n:${n}` }));
  const acik = h("div", { class: "deste-acik" }, h("div", { class: "deste-acik-ust" }, h("b", {}, `${yollar.length} sonuç`), etiket ? h("span", { class: "ipucu" }, etiket) : null,
    h("button", { type: "button", class: "kucuk deste-kapat", onclick: (e) => { e.stopPropagation(); kutu.classList.remove("acik"); } }, "✕")),
    h("div", { class: "deste-izgara" }, ...icerik));
  const kutu = h("div", { class: "deste", "data-adet": yollar.length },
    h("div", { class: "deste-yigin", title: "Üstüne gel ya da dokun: hepsini gör",
      onclick: () => { document.querySelectorAll(".deste.acik").forEach((x) => x !== kutu && x.classList.remove("acik")); kutu.classList.toggle("acik"); yerlestir(); } },
      ...kapak.reverse(), h("span", { class: "deste-sayi" }, `▦ ${yollar.length}`)),
    acik);
  // açılan pencere ekranın sağından taşmasın
  const yerlestir = () => { acik.style.left = "0"; acik.style.right = "auto";
    const r = acik.getBoundingClientRect(); if (r.right > innerWidth - 8) { acik.style.left = "auto"; acik.style.right = "0"; } };
  kutu.addEventListener("mouseenter", yerlestir);
  return kutu;
}
// Pro Galeri: destenin hepsini tek kutuyla seç (içteki tek tek kutular açılan pencerede)
function desteSecimli(kutu, yollar) {
  const k = h("input", { type: "checkbox", class: "secim-kutu deste-secim", title: "Bu destenin hepsini seç" });
  k.checked = yollar.every((y) => SECILI.has(y));
  k.onclick = (e) => e.stopPropagation();
  k.onchange = () => { for (const y of yollar) k.checked ? SECILI.add(y) : SECILI.delete(y);
    kutu.querySelectorAll(".deste-acik .secim-kutu").forEach((x) => { x.checked = k.checked; x.closest("figure")?.classList.toggle("secili-medya", k.checked); });
    secimCubuguCiz(); };
  kutu.querySelector(".deste-yigin").append(k);
  return kutu;
}
document.addEventListener("click", (e) => { if (!e.target.closest(".deste")) document.querySelectorAll(".deste.acik").forEach((x) => x.classList.remove("acik")); });

// Metin sonucu: ham JSON yerine okunur hâl (fikir listesi, senaryo vb.)
function metinGoster(metin) {
  let v = null;
  const ham = String(metin || "").trim().replace(/^```(?:json)?\s*|\s*```$/g, "");
  if (/^[\[{]/.test(ham)) { try { v = JSON.parse(ham); } catch { v = null; } }
  if (v === null || typeof v !== "object") return h("div", { class: "prompt-kutu" }, metin);
  const AD = { baslik: "Başlık", title: "Başlık", aciklama: "Açıklama", description: "Açıklama", prompt: "Tarif", sahne: "Sahne", metin: "Metin",
    replik: "Replik", sure: "Süre", ozet: "Özet", hook: "Kanca", cta: "Çağrı" };
  const deger = (x) => (x === null || x === undefined ? "" : typeof x === "object" ? (Array.isArray(x) && x.every((y) => typeof y !== "object") ? x.join(", ") : JSON.stringify(x)) : String(x));
  const nesne = (o) => {
    const bas = o.baslik || o.title || o.ad || o.name;
    return h("div", { class: "metin-oge" }, bas ? h("b", {}, bas) : null,
      ...Object.entries(o).filter(([k]) => !["baslik", "title", "ad", "name"].includes(k) && deger(o[k]))
        .map(([k, x]) => h("div", {}, h("span", { class: "ipucu" }, (AD[k] || k) + ": "), deger(x))));
  };
  const liste = Array.isArray(v) ? v : Object.values(v).find(Array.isArray) || [v];
  return h("div", { class: "prompt-kutu metin-okunur" }, ...liste.map((o) => (o && typeof o === "object" ? nesne(o) : h("div", {}, deger(o)))),
    h("details", {}, h("summary", { class: "ipucu" }, "Ham metin"), h("pre", {}, ham)));
}
// Model şemalarındaki ham seçenek değerlerinin okunur adları (değer aynı kalır, yalnız görünen yazı)
const SECENEK_AD = {
  square_hd: "Kare (yüksek çözünürlük)", square: "Kare", portrait_4_3: "Dik 3:4", portrait_16_9: "Dik 9:16 (telefon)",
  landscape_4_3: "Yatay 4:3", landscape_16_9: "Yatay 16:9", auto: "Otomatik", "720p": "720p (HD)", "1080p": "1080p (Full HD)",
  "480p": "480p (taslak)", "1K": "1K", "2K": "2K", "4K": "4K", true: "Evet", false: "Hayır",
};
const secenekAdi = (s) => SECENEK_AD[String(s)] ? `${SECENEK_AD[String(s)]}` : String(s);
function isKarti(i) {
  const medyalar = i.dosyalar.filter((d) => d.yol || d.metin);
  const coklu = medyalar.length > 1;
  const oge = (d, n) => {
    const video = (d.tip || "").startsWith("video") || /\.(mp4|mov|webm)$/i.test(d.yol || "");
    const ses = (d.tip || "").startsWith("audio");
    const resim = !video && !ses && d.yol && ((d.tip || "").startsWith("image") || /\.(png|jpe?g|webp)$/i.test(d.yol));
    const medya = d.metin ? metinGoster(d.metin)
      : video ? h("video", { class: "medya", src: d.yol, controls: true, loop: true, playsinline: true, preload: "metadata" })
      : ses ? h("audio", { src: d.yol, controls: true, style: "width:100%" })
      : h("img", { class: "medya", src: d.yol, loading: "lazy", onclick: () => goruntuleyiciAc(d.yol), style: "cursor:zoom-in" });
    const dugmeler = h("div", { class: "medya-dugmeler" },
      d.yol ? h("a", { class: "simge", href: d.yol, download: "", title: "İndir" }, "⬇") : null,
      resim ? h("button", { class: "simge", title: "Videoya çevir", onclick: () => { sekmeAc("uret"); modSec("gorselden-video", { image_url: d.yol, start_image_url: d.yol }); } }, "🎬") : null,
      resim ? h("button", { class: "simge", title: "Karaktere ekle", onclick: () => karaktereEkle(i.id, n) }, "👤") : null,
      resim ? h("button", { class: "simge", title: "Alan seçip düzenle", onclick: () => duzenleAc(d.yol) }, "✏") : null,
      resim ? secimKutusu(d.yol) : null);
    return h("figure", { class: "medya-oge" + (SECILI.has(d.yol) ? " secili-medya" : "") }, medya, dugmeler);
  };
  return h("div", { class: "kart" },
    medyalar.length ? (coklu && medyalar.every((d) => d.yol)
      ? desteSecimli(deste(medyalar.map((d) => d.yol), medyalar.map((d) => h("div", { class: "deste-oge" }, oge(d, i.dosyalar.indexOf(d)))), i.baslik || ""), medyalar.map((d) => d.yol))
      : h("div", { class: coklu ? "medya-izgara" : "" }, ...medyalar.map((d) => oge(d, i.dosyalar.indexOf(d))))) : null,
    h("div", { class: `durum ${i.durum}` }, DURUM_YAZI[i.durum] || i.durum, i.sira ? ` (sıra ${i.sira})` : "",
      i.adim && i.durum !== "tamamlandi" && i.durum !== "hata" ? ` · adım ${i.adim.aktif}/${i.adim.toplam}${i.adim.ad ? ": " + i.adim.ad : ""}` : ""),
    h("h3", { class: "kart-baslik" }, i.baslik || "",
      h("button", { class: "simge yildiz" + (i.favori ? " aktif" : ""), title: i.favori ? "Favoriden çıkar" : "Favorilere ekle", onclick: () => favoriDegistir(i) }, i.favori ? "★" : "☆")),
    i.klasor ? h("span", { class: "klasor-etiket", onclick: () => { GF.klasor = i.klasor; GF.favori = false; galeriYukle().then(klasorleriCiz); } }, "📁 " + i.klasor) : null,
    h("p", {}, `${i.endpoint} · ${dolar(i.tutar)} · ${i.olusturma.replace("T", " ").slice(0, 16)}`),
    i.hata ? h("div", { class: "hata-metin" }, i.hata) : null,
    i.ara_ciktilar && i.ara_ciktilar.length ? h("details", {}, h("summary", { class: "ipucu" }, `Ara adım çıktıları (${i.ara_ciktilar.length})`),
      h("div", { class: "is-alt" }, ...i.ara_ciktilar.map((d) => h("a", { class: "kucuk", href: d.yol, target: "_blank" }, d.yol.split("/").pop())))) : null,
    h("div", { class: "is-alt" },
      h("button", { class: "kucuk", title: "Tüm parametreler", onclick: () => detayGoster(i) }, "ℹ"),
      h("button", { class: "kucuk", title: "Klasöre taşı", onclick: () => klasorSor([i.id], i.klasor || "") }, "📁"),
      tekrarlanabilir(i) ? h("button", { class: "kucuk", title: "Aynı model ve ayarlarla forma yükle", onclick: () => tekrarUret(i) }, "↻ Tekrar") : null,
      i.ek && i.ek.duzenle && i.durum === "tamamlandi" && i.dosyalar[0] ? h("button", { class: "kucuk", title: "Kaynak ile sonucu kaydırıcıyla karşılaştır",
        onclick: () => onceSonraAc(i.ek.duzenle.kaynak, i.dosyalar[0].yol) }, "⇆ Önce/sonra") : null,
      i.ek && i.ek.donustur && i.durum === "tamamlandi" && i.dosyalar[0] && window.donusturKarsilastir ? h("button", { class: "kucuk",
        title: "Kaynak ve sonuç videolarını birlikte oynat (yan yana / kaydırıcı)", onclick: () => window.donusturKarsilastir(i) }, "⇆ Kaynakla karşılaştır") : null,
      tekrarlanabilir(i) && i.girdi.prompt ? h("button", { class: "kucuk", title: "Aynı fikrin farklı bir uygulaması (metin modeli yazar)", onclick: (ev) => varyasyon(i, ev.target) }, "✨ Varyasyon") : null,
      i.durum === "tamamlandi" && (i.dosyalar || []).some((d) => d.draft_id) ? h("button", { class: "kucuk", title: "Beğendiğin 480p taslağı aynı videonun 1080p sürümüne tamamlar (yeniden üretilmez). Önce fiyatı gösterir.",
        onclick: (ev) => teklifAl(ev.target, () => postJSON(`/api/isler/${i.id}/tamamla-teklif`, { cozunurluk: "1080p" }), () => { bildir("Taslak 1080p'ye tamamlanıyor"); galeriYukle(); }) }, "⬆ 1080p yap") : null,
      i.durum === "tamamlandi" && (i.dosyalar || []).some((d) => d.draft_id) ? h("button", { class: "kucuk", title: "Taslağı 4K'ya tamamlar (daha pahalı). Önce fiyatı gösterir.",
        onclick: (ev) => teklifAl(ev.target, () => postJSON(`/api/isler/${i.id}/tamamla-teklif`, { cozunurluk: "4k" }), () => { bildir("Taslak 4K'ya tamamlanıyor"); galeriYukle(); }) }, "4K") : null,
      h("button", { class: "kucuk tehlike", onclick: async () => { if (confirmSil(i.id)) { await api(`/api/isler/${i.id}`, { method: "DELETE" }); galeriYukle(); ozetGuncelle(); klasorleriCiz(); } } }, "Sil")));
}
async function karaktereEkle(isId, index) {
  await karakterleriGetir();
  const sec = h("select", {}, h("option", { value: "" }, "+ Yeni karakter"), ...KARAKTERLER.map((k) => h("option", { value: k.id }, k.ad)));
  const ad = h("input", { placeholder: "Yeni karakterin adı" });
  $("#onay-icerik").replaceChildren(h("label", {}, "Hangi karaktere?", sec), h("label", {}, "Ad (yeni ise)", ad));
  $("#onay").querySelector("h2").textContent = "Karaktere ekle";
  $("#onay-evet").textContent = "Ekle";
  $("#onay").classList.remove("gizli");
  BEKLEYEN = null;
  $("#onay-evet").onclick = async () => {
    try {
      await postJSON("/api/karakterler/istan", { is_id: isId, index, karakter_id: sec.value || null, ad: ad.value || null });
      bildir("Karaktere eklendi");
    } catch (e) { bildir(e.message, true); }
    $("#onay").classList.add("gizli");
    $("#onay-evet").onclick = onayEvet;
  };
}

// Bir işin bitmesini bekler (sekmelerin kendi akışları için)
async function isBekle(iid, durumYaz) {
  for (;;) {
    let i = null;
    try { i = await api(`/api/isler/${iid}`); } catch { /* ağ kesintisi: tekrar dene */ }
    if (i && (i.durum === "tamamlandi" || i.durum === "hata")) return i;
    if (durumYaz && i) durumYaz(i);
    await new Promise((r) => setTimeout(r, 2000));
  }
}

// ---------- Takip ----------
let takipZaman = null;
function takipBaslat() {
  if (takipZaman) return;
  takipZaman = setInterval(async () => {
    try {
      const isler = await api(galeriSorgu());
      const calisan = isler.filter((i) => i.durum === "kuyrukta" || i.durum === "isleniyor").length;
      $("#calisan").textContent = calisan; $("#calisan").classList.toggle("gizli", !calisan);
      if (!$("#galeri").classList.contains("gizli") && !GORUNTU) { GALERI_ISLER = isler; galeriCiz(); }
      if (!$("#karakterler").classList.contains("gizli") && !document.activeElement.closest("#karakterler")) karakterleriYukle();
      if (!calisan) { clearInterval(takipZaman); takipZaman = null; ozetGuncelle(); }
    } catch {}
  }, 4000);
}

// ---------- Başlat ----------
modlariCiz(); modSec("gorsel"); ozetGuncelle(); galeriYukle().catch(() => {});
// adres çubuğundaki #sekme (modüller yüklendikten sonra)
window.addEventListener("load", () => {
  const ad = location.hash.slice(1);
  if (ad && document.getElementById(ad) && document.getElementById(ad).classList.contains("sekme")) sekmeAc(ad);
});
// sahte mod rozeti
api("/api/ozet").then((o) => { if (o.sahte) document.querySelector(".logo").append(h("span", { class: "rozet", style: "margin-left:8px" }, "SAHTE MOD")); }).catch(() => {});
