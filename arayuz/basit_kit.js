// 🪪 Kimlik kartı (varlık kiti): kişinin filmde hep aynı kalması için kimlik notu, imza kıyafet, sabit ses + ses örneği,
// 3 panelli karakter sayfası ve kıyafet varyantları. Kişilerim kartındaki "🪪 Kimlik kartı" düğmesi açar.
import { K, secKartlar } from "./basit_c_ortak.js";

let SEC = null;
const CIZIM = [
  { id: "ucretsiz", simge: "🆓", ad: "Ücretsiz", alt: "ChatGPT planından · ~2 dk" },
  { id: "hizli", simge: "⚡", ad: "Hızlı", alt: "≈ $0.04" },
  { id: "dengeli", simge: "🌟", ad: "Dengeli", alt: "≈ $0.08 · yüz daha benzer" },
];

async function kitPanelAc(k, buton, yenile) {
  const eski = document.querySelector(".ba-kit-panel");
  if (eski) { eski.remove(); if (eski.dataset.kisi === k.id) return; }
  if (!SEC) SEC = await api("/api/varlik/secenekler");
  const yer = buton.closest(".ba-kisiler") || buton.parentElement;
  const panel = h("div", { class: "ba-aci-panel ba-kit-panel", "data-kisi": k.id });
  yer.after(panel);
  ciz(panel, k, yenile);
  panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function tazele(panel, k, yenile) {
  const yeni = (await karakterleriGetir()).find((x) => x.id === k.id);
  if (yenile) yenile();
  let p = document.querySelector(`.ba-kit-panel[data-kisi="${k.id}"]`);
  if (!p) {   // liste yeniden çizildi: panel listeyle birlikte silindi → yeni listenin altına geri koy
    p = panel;
    const yer = document.querySelector(`.ba-kisi[data-kisi="${k.id}"]`)?.closest(".ba-kisiler");
    if (yer) yer.after(p);
  }
  if (yeni) ciz(p, yeni, yenile);
}

function ciz(panel, k, yenile) {
  const kit = k.kit || {};
  K.B.secim.kit_cizim ??= "ucretsiz";
  const kimlik = h("textarea", { rows: 3, class: "ba-kit-kimlik", placeholder: "ör. 30'larında, kısa siyah saçlı, sakallı, kahverengi gözlü, ince yapılı" });
  kimlik.value = kit.kimlik_tr || "";
  const kiyafet = h("textarea", { rows: 2, class: "ba-kit-kiyafet", placeholder: "ör. lacivert kot ceket, beyaz tişört, siyah spor ayakkabı" });
  kiyafet.value = kit.kiyafet_tr || "";
  const cins = h("select", { class: "ba-kit-cins" }, ...["erkek", "kadın"].map((c) => h("option", { value: c, selected: kit.cinsiyet === c || undefined }, c)));
  const durum = h("span", { class: "ipucu" });
  const kaydetDugme = h("button", { class: "kucuk", onclick: async () => {
    durum.textContent = "⏳ kaydediliyor…";
    try { await api(`/api/karakterler/${k.id}/kit`, { method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kimlik_tr: kimlik.value, kiyafet_tr: kiyafet.value, cinsiyet: cins.value }) });
      bildir("Kimlik kartı kaydedildi"); await tazele(panel, k, yenile);
    } catch (e) { durum.textContent = ""; bildir(e.message, true); }
  } }, "💾 Kaydet");
  const cikar = h("button", { class: "kucuk", onclick: async (ev) => {
    const d = ev.currentTarget; d.disabled = true; d.textContent = "⏳ Fotoğraflara bakılıyor… (~30 sn)";
    try { await postJSON(`/api/karakterler/${k.id}/kit-cikar`, {}); await tazele(panel, k, yenile); }
    catch (e) { bildir(e.message, true); d.disabled = false; d.textContent = "✨ Fotoğraflardan çıkar (ücretsiz)"; }
  } }, kit.kimlik ? "✨ Fotoğraflardan yeniden çıkar" : "✨ Fotoğraflardan çıkar (ücretsiz)");

  // Ses: 6 ana dili Türkçe ses; ▶ önizleme ücretsiz
  const sesler = SEC.sesler.filter((s) => !kit.cinsiyet || s.cinsiyet === kit.cinsiyet);
  const sesKart = (s) => h("div", { class: "b-kart ba-kit-ses" + (kit.ses_id === s.id ? " secili" : ""), "data-ses": s.id, role: "button", tabindex: 0,
    onclick: async () => {
      try { await api(`/api/karakterler/${k.id}/kit`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ses_id: s.id }) });
        await tazele(panel, k, yenile); } catch (e) { bildir(e.message, true); }
    } },
    h("b", {}, s.ad), h("small", {}, s.alt),
    h("button", { class: "kucuk", title: "Dinle (ücretsiz)", onclick: async (e) => {
      e.stopPropagation();
      const r = await api(`/api/varlik/ses-onizleme/${s.id}`).catch(() => ({}));
      if (!r.url) return bildir("Önizleme şu an yok.", true);
      new Audio(r.url).play().catch(() => bildir("Ses çalınamadı", true));
    } }, "▶"));
  const ornek = kit.ses_ornegi && kit.ses_ornegi_ses === kit.ses_id
    ? h("div", { class: "is-alt" }, h("audio", { src: kit.ses_ornegi, controls: true, class: "ba-kit-ornek" }), h("small", { class: "ipucu" }, "Filmde çalınmaz; videoya yalnız ses tınısını tarif eder."))
    : h("button", { class: "kucuk", disabled: !kit.ses_id || undefined, onclick: async (ev) => {
      const d = ev.currentTarget; d.disabled = true; d.textContent = "⏳ Ses örneği hazırlanıyor…";
      try { await postJSON(`/api/karakterler/${k.id}/ses-ornegi`, {}); await tazele(panel, k, yenile); }
      catch (e) { bildir(e.message, true); d.disabled = false; d.textContent = "🎙 Ses örneği yap"; }
    } }, "🎙 Ses örneği yap");

  // Karakter sayfası + varyantlar
  const sayfa = kit.sayfa ? h("img", { src: kit.sayfa, class: "ba-kit-sayfa", alt: "Karakter sayfası", onclick: () => goruntuleyiciAc(kit.sayfa) })
    : h("p", { class: "ipucu" }, "Henüz karakter sayfası yok. Filmde kıyafet ve yüz bu sayfadan sabitlenir.");
  const vAd = h("input", { placeholder: "Varyant adı (ör. Düğün)", class: "ba-kit-vad", maxlength: 30 });
  const vKiyafet = h("input", { placeholder: "Kıyafeti (ör. lacivert takım elbise, kırmızı kravat)", class: "ba-kit-vkiyafet" });
  const cizDugme = (etiket, govdeFn) => h("button", { class: "ana-buton", onclick: (ev) => {
    const govde = govdeFn(); if (!govde) return;
    teklifAl(ev.currentTarget, () => postJSON(`/api/karakterler/${k.id}/sayfa-teklif`, govde), async (r) => {
      bildir("Karakter sayfası çiziliyor; bitince burada görünecek.");
      const i = await isBekle(r.is_id);
      if (i.durum === "hata") return bildir("😕 " + hataOzet(i), true);
      await tazele(panel, k, yenile); bildir(`${k.ad}: sayfa hazır ✓`);
    });
  } }, etiket);

  panel.replaceChildren(
    h("div", { class: "is-alt" }, h("b", {}, `🪪 ${k.ad}: kimlik kartı`), h("button", { class: "kucuk", onclick: () => panel.remove() }, "Kapat")),
    h("p", { class: "ipucu" }, "Filmde bu kişi her sahnede aynı kalsın diye: yüzü, imza kıyafeti ve sesi burada sabitlenir. Türkçe yaz; modele İngilizcesi gider."),
    h("div", { class: "is-alt" }, cikar),
    h("label", { class: "ba-kit-alan" }, h("span", {}, "Görünüşü"), kimlik),
    h("label", { class: "ba-kit-alan" }, h("span", {}, "İmza kıyafeti"), kiyafet),
    h("div", { class: "is-alt" }, h("span", {}, "Cinsiyet"), cins, kaydetDugme, durum),
    h("b", {}, "🎙 Sesi (filmde hep bu ses konuşur)"),
    h("div", { class: "b-kartlar ba-kit-sesler" }, ...sesler.map(sesKart)),
    ornek,
    h("b", {}, "🧍 Karakter sayfası"),
    h("small", { class: "ipucu" }, "Tek resimde 3 panel: kıyafet önden (boyundan aşağı) · arkadan · yüz yakın. Düz gri fon, gerçek cilt dokusu."),
    sayfa,
    secKartlar("kit_cizim", CIZIM, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt)]),
    h("div", { class: "is-alt" }, cizDugme(kit.sayfa ? "🔁 Sayfayı yeniden çiz" : "🧍 Karakter sayfası çiz", () => ({ kalite: K.B.secim.kit_cizim }))),
    h("b", {}, "👔 Kıyafet varyantları"),
    (kit.varyantlar || []).length ? h("div", { class: "ba-kit-varyantlar" }, ...kit.varyantlar.map((v) => h("div", { class: "ba-kit-varyant" },
      h("img", { src: v.sayfa, alt: v.ad, onclick: () => goruntuleyiciAc(v.sayfa) }), h("b", {}, v.ad), h("small", {}, v.kiyafet || ""),
      h("button", { class: "kucuk tehlike", onclick: async () => {
        await api(`/api/karakterler/${k.id}/kit`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sil_varyant: v.ad }) });
        await tazele(panel, k, yenile);
      } }, "×")))) : h("small", { class: "ipucu" }, "Aynı kişi başka kıyafetle (düğün, iş, pijama) — yüz ana sayfadan gelir."),
    h("div", { class: "is-alt" }, vAd, vKiyafet,
      cizDugme("➕ Varyant çiz", () => {
        if (!vAd.value.trim() || !vKiyafet.value.trim()) { bildir("Varyantın adını ve kıyafetini yaz.", true); return null; }
        return { kalite: K.B.secim.kit_cizim, varyant: vAd.value.trim(), kiyafet_tr: vKiyafet.value.trim() };
      })));
}

window.kitPanelAc = kitPanelAc;
