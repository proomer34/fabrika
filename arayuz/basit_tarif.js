// Basit mod — 📚 Hazır tarifler (Pro: Tarifler). Aynı uç noktalar: /api/tarifler, /api/tarifler/{id}/teklif.
// Yeni bir tarifler/*.json eklenince burada da kendiliğinden görünür; alanlar türüne göre sade sorulara çevrilir.
import { K, secKartlar, simgeKutu, ornekliKutu, gorselSec, sonucCiz, isiBekle, prodaGec, fiyatYazi, dugmeSatiri, proDugme } from "./basit_c_ortak.js";

const T = { liste: null, fiyat: {}, aktif: null, alanlar: [] };
const SADE = {   // tarif id → sade ad + "bununla ne olur" (yoksa tarifin kendi adı/açıklaması)
  "01-urun-elde-ugc": { ad: "Ürünümü elinde tutan kişi", ne: "Seçtiğin kişi ürününü eline alıp selfie çekiyormuş gibi bir fotoğraf olur.", simge: "🤳" },
  "02-karakter-sahnede": { ad: "Kişimi istediğim yere koy", ne: "Kayıtlı kişin, yüzü aynı kalarak yazdığın yerde ve işte görünür.", simge: "🧑" },
  "03-gorsele-kamera-hareketi": { ad: "Fotoğrafımı hareketlendir", ne: "Bir fotoğraf, seçtiğin kamera hareketiyle 5 saniyelik videoya döner.", simge: "🎥" },
  "04-urun-bullet-time": { ad: "Ürünüm havada dönsün", ne: "Ürün havada donar, kamera etrafında döner: reklam kapanışı gibi.", simge: "🌀" },
  "05-konusan-klip": { ad: "Fotoğraftaki kişi konuşsun", ne: "Yüzü net bir fotoğraf, yazdığın cümleyi sesli söyler (en fazla 8 sn).", simge: "🗣" },
};
const SORU = {   // alan adı → sade soru + örnekler
  karakter: { s: "Kim olsun?", i: "Kayıtlı kişilerinden birine dokun." },
  urun: { s: "Ürününün fotoğrafı", i: "Ürün net ve tek başına görünsün." },
  gorsel: { s: "Hangi fotoğraf?", i: "Yükle ya da albümünden seç." },
  ortam: { s: "Nerede?", i: "Boş bırakırsan aydınlık modern bir mutfak olur.", o: ["Parlak, modern bir mutfak", "Güneşli bir balkon", "Şık bir banyo aynasının önü", "Arabanın içi, gündüz"] },
  sahne: { s: "Nerede, ne yapıyor?", i: "Düz cümleyle anlat.", o: ["Gece pazarında neon ışıklar arasında yürüyor", "Karlı bir dağın tepesinde gülümsüyor", "Kalabalık bir kafede kahve içiyor", "Sahilde gün batımında koşuyor"] },
  aksiyon: { s: "Sahnede ne olsun?", i: "Boş bırakırsan hafif, doğal bir hareket olur.", o: ["Saçları rüzgârda hafifçe uçuşsun", "Bulutlar yavaşça geçsin", "Kişi gülümseyip el sallasın", "Kahvenin buharı yükselsin"] },
  replik: { s: "Ne söylesin?", i: "8 saniyeye sığacak kısa bir cümle (yaklaşık 15–20 kelime).", o: ["Merhaba! Bugün size harika bir şey göstereceğim.", "Bu ürünü bir haftadır kullanıyorum, bayıldım!", "Hafta sonu indirimini sakın kaçırmayın!"] },
  ton: { s: "Nasıl söylesin?", i: "Boş bırakırsan samimi ve heyecanlı.", o: ["Samimi ve heyecanlı", "Sakin ve güven veren", "Esprili ve enerjik"] },
  oran: { s: "Nerede paylaşacaksın?" }, hareket: { s: "Kamera ne yapsın?", i: "Kartlardaki küçük sahne, kameranın ne yapacağını gösteriyor." },
  efekt: { s: "Etrafında ne olsun?" }, dil: { s: "Hangi dilde konuşsun?" },
};
const SECENEK_GORSEL = {
  su: ["💦", "background:linear-gradient(160deg,#9fd8ff,#2a6fb0)"], toz: ["🌈", "background:linear-gradient(135deg,#ff5fa2,#ffd25f,#5fd0ff)"],
  temiz: ["⬜", "background:radial-gradient(circle,#ffffff,#d9dde3)"],
  tr: ["🇹🇷"], en: ["🇬🇧"], ro: ["🇷🇴"],
};
const SELAM = { tr: "“Merhaba!”", en: "“Hello!”", ro: "“Salut!”" };
const sade = (t) => SADE[t.id] || { ad: t.ad, ne: t.aciklama, simge: t.tur === "video" ? "🎬" : "🖼" };
const kameraVar = (t) => t.alanlar.some((a) => a.kaynak === "kamera");

async function liste(kok) {
  if (!T.liste) T.liste = await api("/api/tarifler");
  api("/api/basit/tarif-fiyatlar").then((f) => { T.fiyat = f; for (const el of $$("[data-tarif-fiyat]")) el.textContent = fiyatYazi(f[el.dataset.tarifFiyat]?.tutar); }).catch(() => {});
  T.aktif = null;
  kok.replaceChildren(
    K.ust("📚 Hazır tarifler"),
    h("p", { class: "ipucu b-giris" }, "Bilinen işler tek kalıpta. Birine dokun, birkaç soruya cevap ver, gerisini tarif yapar."),
    h("div", { class: "b-tarifler" }, ...T.liste.map((t) => {
      const s = sade(t);
      return h("button", { type: "button", class: "b-tarif-kart", "data-tarif": t.id, onclick: () => tarifSorulari(kok, t) },
        kameraVar(t) ? h("canvas", { width: 240, height: 150, "data-kamera": "orbit" })
          : SADE[t.id] ? K.gorselVeyaYedek(K.ornekGorsel("tarif", t.id), { simge: s.simge }) : simgeKutu(s.simge),
        h("div", { class: "b-tarif-yazi" },
          h("b", {}, s.ad), h("span", {}, s.ne),
          h("div", { class: "b-tarif-alt" }, h("span", { class: "etiket" }, t.tur === "video" ? "🎬 Video" : "🖼 Resim"),
            h("span", { class: "b-fiyat", "data-tarif-fiyat": t.id }, T.fiyat[t.id] ? fiyatYazi(T.fiyat[t.id].tutar) : "…"))));
    })));
  K.kameraDongusu();
}

async function tarifSorulari(kok, t, geri = null) {
  T.aktif = t;
  await karakterleriGetir();
  T.alanlar = t.alanlar.map((a) => ({ a, el: alanCiz(a) }));
  const s = sade(t);
  kok.replaceChildren(
    h("div", { class: "b-ust" }, h("button", { class: "kucuk", onclick: () => (geri ? geri.fn() : liste(kok)) }, geri ? "← " + geri.ad : "← Tarifler"), h("h2", {}, `${s.simge} ${s.ad}`)),
    h("div", { class: "b-tarif-ozet" },
      kameraVar(t) ? h("canvas", { width: 240, height: 150, "data-kamera": "orbit" })
        : SADE[t.id] ? K.gorselVeyaYedek(K.ornekGorsel("tarif", t.id), { simge: s.simge }) : simgeKutu(s.simge),
      h("div", {}, h("b", {}, "Bununla ne olur?"), h("p", {}, s.ne))),
    ...T.alanlar.map(({ a, el }, n) => K.soru(n + 1, (SORU[a.ad]?.s || a.etiket) + (a.zorunlu === false ? " (isteğe bağlı)" : ""), SORU[a.ad]?.i || null, el)),
    K.soru(T.alanlar.length + 1, "Fiyat", "Onaylamadan hiçbir şey ödenmez.",
      h("div", { class: "b-sure-yazi" }, `${t.tur === "video" ? "🎬 Video" : "🖼 Resim"} · `, h("span", { class: "b-fiyat", "data-tarif-fiyat": t.id }, T.fiyat[t.id] ? fiyatYazi(T.fiyat[t.id].tutar) : "…"))),
    dugmeSatiri(h("button", { class: "ana-buton b-yap-dugme", id: "bt-yap", onclick: yap }, t.tur === "video" ? "🎬 Videoyu yap" : "✨ Resmi yap"), proDugme(prodaAc)),
    h("div", { id: "bt-sonuc" }));
  K.kameraDongusu();
  window.scrollTo({ top: 0 });
}

function alanCiz(a) {
  const ad = `tarif_${a.ad}`;
  if (a.tur === "karakter") { const k = karakterSecici({ coklu: false }); k.deger2 = () => k.deger(); return k; }
  if (a.tur === "gorsel") return gorselSec({});
  if (a.tur === "video") return gorselSec({ kabul: "video/*" });
  if (a.tur === "secim") {
    K.B.secim[ad] = a.secenekler[0]?.id;
    const kamera = a.kaynak === "kamera";
    const kutu = secKartlar(ad, a.secenekler, (x) => {
      if (kamera) return [h("canvas", { width: 240, height: 150, "data-kamera": x.id }), h("b", {}, K.KAMERA_AD[x.id] || x.etiket)];
      const oran = x.girdi?.aspect_ratio;
      if (oran) {
        const [g, y] = oran.split(":");
        return [h("div", { class: "b-cerceve-kutu" }, h("div", { class: "b-cerceve", style: `aspect-ratio:${g}/${y}` })), h("b", {}, x.etiket)];
      }
      const [simge, stil] = SECENEK_GORSEL[x.id] || ["✨"];
      return [simgeKutu(simge, stil || ""), h("b", {}, x.etiket), SELAM[x.id] ? h("small", { class: "b-ornek-soz" }, SELAM[x.id]) : null];
    });
    kutu.deger2 = () => K.B.secim[ad];
    return kutu;
  }
  const o = SORU[a.ad] || {};
  const kutu = ornekliKutu({ id: `bt-${a.ad}`, tek: a.tur === "metin", satir: 3, ornekler: o.o || [],
    placeholder: a.zorunlu === false ? "Boş bırakabilirsin" : "Buraya yaz" });
  kutu.deger2 = () => kutu.alan.value.trim();
  return kutu;
}
const degerler = () => Object.fromEntries(T.alanlar.map(({ a, el }) => [a.ad, el.deger2 ? el.deger2() : el.deger()]));

function yap(ev) {
  const t = T.aktif;
  const eksik = T.alanlar.find(({ a }) => a.zorunlu !== false && [null, "", undefined].includes(degerler()[a.ad]));
  if (eksik) { bildir(`Önce şunu doldur: ${SORU[eksik.a.ad]?.s || eksik.a.etiket}`, true); eksik.el.scrollIntoView({ behavior: "smooth", block: "center" }); return; }
  teklifAl(ev.target, () => postJSON(`/api/tarifler/${t.id}/teklif`, { degerler: degerler() }), async (r) => {
    const i = await isiBekle($("#bt-sonuc"), r.is_id, t.tur === "video" ? "🎬 Video hazırlanıyor… (birkaç dakika sürebilir; Albümüm'de de görünür)" : "✨ Hazırlanıyor…");
    if (i) sonucCiz($("#bt-sonuc"), i.dosyalar);
  });
}

// Pro'da aç: Tarifler sekmesinde aynı tarif, aynı değerler
async function prodaAc() {
  const t = T.aktif, d = degerler();
  if (!(await prodaGec("tarifler", "#tarif-liste .kart"))) return bildir("Pro ekranı açılamadı", true);
  await tarifleriYukle();   // listeyi bitir; yoksa geç gelen liste formu gizler
  await tarifAc(t);   // uygulama.js (Pro) — aynı tarif formu
  for (const { a, el } of TARIF_ALANLARI) {
    const v = d[a.ad];
    if (v === undefined || v === null || v === "") continue;
    if (el.ayarla) el.ayarla(v); else el.value = v;
  }
  bildir("Aynı tarif Pro'da açıldı: bütün alanlar burada.");
}

window.BASIT_GOREV = window.BASIT_GOREV || {};
window.BASIT_GOREV.tarif = (kok) => liste(kok).catch((e) => bildir(e.message, true));

// Fotoğraf / Video ekranında "📚 Hazır tarifler" açılır penceresi: o türün tarifleri, ne çıkacağının örneğiyle
async function tarifPenceresi(tur, geri) {
  try { if (!T.liste) T.liste = await api("/api/tarifler"); } catch (e) { return bildir(e.message, true); }
  const uygun = T.liste.filter((t) => (tur === "video" ? t.tur === "video" : t.tur !== "video"));
  if (!uygun.length) return bildir("Bu tür için hazır tarif yok.");
  const kapat = () => perde.remove();
  const perde = h("div", { class: "perde", onclick: (e) => { if (e.target === perde) kapat(); } },
    h("div", { class: "pencere b-tarif-pencere" },
      h("div", { class: "b-ust" }, h("h2", {}, "📚 Hazır tarifler"), h("button", { class: "kucuk", onclick: kapat, "aria-label": "Kapat" }, "✕")),
      h("p", { class: "ipucu" }, "Bilinen işler tek kalıpta. Resim, bu tarifle ortaya ne çıkacağını gösteriyor. Birini seç, birkaç soruya cevap ver."),
      h("div", { class: "b-tarif-mini" }, ...uygun.map((t) => {
        const s = sade(t);
        return h("button", { type: "button", class: "b-tarif-kart", "data-tarif": t.id, onclick: () => { kapat(); K.git("tarif", (kok) => tarifSorulari(kok, t, geri)); } },
          kameraVar(t) ? h("canvas", { width: 240, height: 150, "data-kamera": "orbit" })
            : SADE[t.id] ? K.gorselVeyaYedek(K.ornekGorsel("tarif", t.id), { simge: s.simge }) : simgeKutu(s.simge),
          h("div", { class: "b-tarif-yazi" }, h("b", {}, s.ad), h("span", {}, s.ne),
            h("span", { class: "b-fiyat", "data-tarif-fiyat": t.id }, T.fiyat[t.id] ? fiyatYazi(T.fiyat[t.id].tutar) : "…")));
      }))));
  document.body.append(perde);
  document.addEventListener("keydown", function esc(e) { if (e.key === "Escape") { kapat(); document.removeEventListener("keydown", esc); } });
  K.kameraDongusu();
  api("/api/basit/tarif-fiyatlar").then((f) => { T.fiyat = f; for (const el of perde.querySelectorAll("[data-tarif-fiyat]")) el.textContent = fiyatYazi(f[el.dataset.tarifFiyat]?.tutar); }).catch(() => {});
}
window.basitTarifPenceresi = tarifPenceresi;
