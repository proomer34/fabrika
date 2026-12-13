// Basit mod — 🎞️ Hikâyemi film yap. Hikâye → sahne planı (ücretsiz) → her sahnenin ilk karesi (ücretsiz/ucuz)
// → filme çevir (ücretli) → tek video. Kullanıcı her adımda neyin anlaşıldığını Türkçe görür ve düzeltir.
// Her film bir PROJE olarak sunucuda saklanır (/api/hikaye/projeler): sayfa yenilense, başka ekrana geçilse bile
// "Filmlerim"den kaldığın yerden devam edilir; arka planda biten kareler projeye kendiliğinden işlenir.
import { K, secKartlar, ornekliKutu } from "./basit_c_ortak.js";

const HK = { pid: null, plan: null, kareler: {}, bekleyen: new Set(), film: null, filmYol: null, kok: null, sec: null, izle: null, kayitZaman: null,
  denetim: null, denetliyor: false };
let METIN, KISI, LISTE_KUTU, PLAN_KUTU, KARE_KUTU, FILM_KUTU;
const SON = "fabrika_son_hikaye";
const sonAl = () => { try { return localStorage.getItem(SON); } catch { return null; } };
const sonYaz = (v) => { try { v ? localStorage.setItem(SON, v) : localStorage.removeItem(SON); } catch { /* yok */ } };

const ORNEKLER = [
  "Paris'te gün batımında Eyfel Kulesi'ne karşı sevgilimle kahve içiyoruz. Yandan siyah bir minivan geliyor, içinden kötü adamlar çıkıyor. Fark edip masayı devirip arkasına saklanıyoruz. Telefonla polisi çağırıyorum, sonra el ele kaçıyoruz.",
  "Küçük bir kız sabah uyanıp penceresini açıyor, bahçede bir yavru köpek görüyor. Koşarak aşağı iniyor, köpekle sarılıyor, sonra birlikte çimenlerde koşuyorlar.",
  "Yorgun bir öğrenci gece masasında ders çalışıyor, uyuyakalıyor. Sabah alarmla uyanıyor, sınava koşuyor, sınavdan çıkınca sonucu görüp sevinçle zıplıyor.",
];
const KARE_KALITE = [
  { id: "ucretsiz", simge: "🆓", ad: "Ücretsiz", alt: "ChatGPT planından · kare başına ~1–3 dk" },
  { id: "hizli", simge: "⚡", ad: "Hızlı", alt: "Birkaç saniye · kare başına ≈ $0.04" },
  { id: "dengeli", simge: "🌟", ad: "Dengeli", alt: "Daha tutarlı yüzler · kare başına ≈ $0.08" },
];
const MOTOR = [
  { id: "sekans", simge: "🎬", ad: "Sekans (önerilen)", alt: "Seedance 2.5 · her parça 10–30 sn, içinde birden çok çekim · daha sinematik" },
  { id: "klasik", simge: "🎞️", ad: "Klasik", alt: "Her sahne 5–8 sn tek çekim · daha ucuz" },
];
const SEKANS_KALITE = [
  { id: "hizli", simge: "⚡", ad: "Hızlı taslak", alt: "480p · önce bununla bak" },
  { id: "taslak", simge: "⬆", ad: "Yükseltilebilir taslak", alt: "480p · beğenirsen aynısı 1080p olur" },
  { id: "dengeli", simge: "🌟", ad: "Dengeli", alt: "720p · paylaşmaya yeter" },
  { id: "eniyi", simge: "💎", ad: "En iyi", alt: "1080p · pahalı" },
];
const SES_YOLU = [
  { id: "b", ad: "🎙️ Ana dili Türkçe sesler + dudak senkronu", alt: "ElevenLabs replikler (kredi) + Kling LipSync · güvenli yol" },
  { id: "a", ad: "🎬 Videonun kendi sesi", alt: "Seedance konuşur; kayıtlı kişinin ses örneği tınısını tarif eder · Türkçesi denenmeli" },
];
const SURELER = [6, 8, 10, 12, 15, 20, 25, 30];
const sekansMi = () => HK.plan?.motor === "sekans";
const FILM_KALITE = [
  { id: "hizli", simge: "⚡", ad: "Hızlı taslak", alt: "Önce bununla bak" },
  { id: "dengeli", simge: "🌟", ad: "Dengeli", alt: "Paylaşmaya yeter" },
  { id: "eniyi", simge: "💎", ad: "En iyi", alt: "En akıcı hareket" },
];
const sahneler = () => (HK.plan ? HK.plan.sahneler : []);
const kareYol = (s) => HK.kareler[s.id] || null;

// ---------------- Açılış: Filmlerim + son proje ----------------
async function ac(kok, pid) {
  HK.kok = kok;
  if (!HK.sec) HK.sec = await api("/api/basit/secenekler");
  await karakterleriGetir();
  let acilacak = pid === undefined ? sonAl() : pid;
  if (!acilacak && pid === undefined) {   // bu tarayıcıda son film bilinmiyorsa: çizimi/filmi süren son filmi aç
    try { acilacak = (await api("/api/hikaye/projeler")).find((x) => /çiziliyor|yapılıyor/.test(x.asama))?.id || null; } catch { /* yok */ }
  }
  let p = null;
  if (acilacak) { try { p = await api(`/api/hikaye/projeler/${acilacak}`); } catch { sonYaz(null); } }
  ekranKur(p);
}

function ekranKur(p) {
  izleDur();
  HK.pid = p ? p.id : null;
  HK.plan = p ? p.plan || null : null;
  HK.kareler = p ? { ...(p.kareler || {}) } : {};
  HK.bekleyen = new Set(p ? (p.isler?.kare || []).flatMap((x) => x.bekleyen) : []);
  HK.film = p ? p.isler?.film || null : null;
  HK.filmYol = p ? p.film || null : null;
  HK.denetim = p ? p.denetim || null : null; HK.denetliyor = false;
  K.B.secim = { ...K.B.secim, hk_stil: p?.stil ?? null, hk_oran: p?.oran || "9:16",
    hk_kare: p?.kare_kalite || (HK.sec.codex.hazir ? "ucretsiz" : "hizli"), hk_film: p?.film_kalite || "hizli", hk_ses: p?.ses ?? true,
    hk_motor: p?.motor || p?.plan?.motor || "sekans", hk_ses_yolu: p?.ses_yolu || "b", hk_altyazi: p?.altyazi ?? true, hk_dizi: p?.dizi ?? null };
  HK.planDenetim = p?.plan_denetim || null;
  METIN = ornekliKutu({ id: "hk-metin", satir: 6, ornekler: ORNEKLER,
    placeholder: "Aklındaki filmi baştan sona anlat: nerede, kimler var, sırayla ne oluyor. Ne kadar ayrıntı, o kadar birebir." });
  METIN.alan.value = p?.metin || "";
  METIN.alan.addEventListener("change", kaydet);
  KISI = karakterSecici({ coklu: true });
  if (p?.karakterler?.length) KISI.ayarla(p.karakterler);
  KISI.addEventListener("click", () => setTimeout(kaydet, 0));
  LISTE_KUTU = h("div", { id: "hk-filmlerim" });
  PLAN_KUTU = h("div", { id: "hk-plan" }); KARE_KUTU = h("div", { id: "hk-kare" }); FILM_KUTU = h("div", { id: "hk-film" });
  const S = HK.sec;
  HK.kok.replaceChildren(
    K.ust("🎞️ Hikâyemi film yap"),
    LISTE_KUTU,
    h("p", { class: "ipucu b-giris" }, "Uzun bir hikâyeyi önce parçalara böleriz (her parça tek seferde üretilen, içinde birkaç çekim olan 10–30 saniyelik bir video); " +
      "her parçanın ilk karesini ücretsiz çizip sana gösteririz. Beğenince videoya çevirip tek filmde birleştiririz. Her şey kendiliğinden kaydedilir."),
    K.soru(1, "Hikâyeni anlat", "Düz cümlelerle, olaylar sırayla. Konuşma varsa ne dediğini de yaz.", METIN),
    K.soru(2, "Kimler oynasın?", "Kayıtlı kişilerinden seç (yüzü aynı kalır). Hikâyedeki diğer kişileri yapay zekâ tarif eder; sonra değiştirebilirsin.", KISI),
    K.soru(3, "Nasıl görünsün?", "Seçmezsen gerçekçi film gibi olur.",
      secKartlar("hk_stil", S.stiller, (x) => [K.gorselVeyaYedek(K.ornekGorsel("stil", x.id), { simge: "🎞️" }), h("b", {}, x.ad)],
        { bos: { id: null, ad: "Gerçekçi film" }, degisince: kaydet })),
    K.soru(4, "Nasıl çekilsin?", "Sekans: her parça tek seferde 10–30 saniyelik, içinde birkaç çekim olan bir video olur (iyi sonuçlar böyle çıkıyor).",
      secKartlar("hk_motor", MOTOR, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt)], { degisince: kaydet }),
      diziSecici()),
    K.soru(5, "Nerede paylaşacaksın?", null,
      secKartlar("hk_oran", S.oranlar, (x) => [h("div", { class: "b-cerceve-kutu" }, h("div", { class: "b-cerceve", style: `aspect-ratio:${x.g}/${x.y}` })),
        h("b", {}, x.ad), h("small", {}, x.aciklama)], { degisince: kaydet })),
    h("div", { class: "b-yap" }, h("button", { class: "ana-buton b-yap-dugme", id: "hk-bol", onclick: planla }, HK.plan ? "📝 Baştan yeniden böl (ücretsiz)" : "📝 Sahnelere böl (ücretsiz)"),
      h("span", { class: "ipucu" }, "Aboneliğinden yazılır, para harcanmaz.")),
    PLAN_KUTU, KARE_KUTU, FILM_KUTU);
  filmlerimCiz();
  if (HK.plan) { planCiz(); KARE_KUTU.replaceChildren(kareBolumu()); kareleriCiz(); filmBolumu(); }
  if (p?.isler?.kare_hata) bildir("😕 Bazı kareler çizilemedi: " + String(p.isler.kare_hata).slice(0, 120), true);
  if (HK.bekleyen.size || (HK.film && !["tamamlandi", "hata"].includes(HK.film.durum))) izleBasla();
}

async function filmlerimCiz() {
  let liste = [];
  try { liste = await api("/api/hikaye/projeler"); } catch { /* boş */ }
  if (!LISTE_KUTU.isConnected) return;
  LISTE_KUTU.replaceChildren(liste.length ? h("div", { class: "hk-filmlerim" },
    h("div", { class: "hk-filmlerim-ust" }, h("b", {}, "🎞️ Filmlerim"), h("span", { class: "ipucu" }, "Dokun, kaldığın yerden devam et")),
    h("div", { class: "hk-filmlerim-liste" },
      h("button", { type: "button", class: "hk-film-kart hk-yeni" + (HK.pid ? "" : " secili"), onclick: () => { sonYaz(null); ekranKur(null); window.scrollTo({ top: 0 }); } },
        h("div", { class: "hk-film-kapak" }, h("span", {}, "＋")), h("b", {}, "Yeni film")),
      ...liste.map((x) => h("div", { class: "hk-film-kart" + (x.id === HK.pid ? " secili" : ""), "data-proje": x.id, role: "button", tabindex: 0,
        onclick: () => projeAc(x.id) },
      h("div", { class: "hk-film-kapak" }, x.kapak ? h("img", { src: x.kapak, alt: "", loading: "lazy" }) : h("span", {}, "📝"), x.film ? h("i", {}, "▶") : null),
      h("b", {}, x.baslik), h("small", {}, x.asama),
      h("button", { type: "button", class: "hk-film-sil", title: "Bu filmi listeden kaldır (kareler Albüm'de kalır)",
        onclick: async (e) => { e.stopPropagation(); await api(`/api/hikaye/projeler/${x.id}`, { method: "DELETE" });
          if (x.id === HK.pid) { sonYaz(null); ekranKur(null); } else filmlerimCiz(); } }, "×"))))) : "");
}

async function projeAc(pid) {
  try { const p = await api(`/api/hikaye/projeler/${pid}`); sonYaz(pid); ekranKur(p); window.scrollTo({ top: 0, behavior: "smooth" }); }
  catch (e) { bildir(e.message, true); }
}

// ---------------- Kaydetme ----------------
function govde() {
  return { id: HK.pid, metin: METIN.alan.value, karakterler: KISI.deger() || [], stil: K.B.secim.hk_stil, oran: K.B.secim.hk_oran,
    kare_kalite: K.B.secim.hk_kare, film_kalite: K.B.secim.hk_film, ses: K.B.secim.hk_ses, plan: HK.plan,
    motor: K.B.secim.hk_motor, ses_yolu: K.B.secim.hk_ses_yolu, altyazi: K.B.secim.hk_altyazi, dizi: K.B.secim.hk_dizi };
}
function kaydet() {   // kısa gecikmeli; yalnız planı olan proje kaydedilir
  clearTimeout(HK.kayitZaman);
  HK.kayitZaman = setTimeout(() => kaydetHemen().catch(() => {}), 500);
}
async function kaydetHemen(ek = {}) {
  clearTimeout(HK.kayitZaman);
  if (!HK.plan) return null;
  const p = await postJSON("/api/hikaye/projeler", { ...govde(), ...ek });
  if (!HK.pid) { HK.pid = p.id; sonYaz(p.id); filmlerimCiz(); }
  return p;
}
const kareAyarla = (sid, yol) => { HK.kareler[sid] = yol || undefined; if (!yol) delete HK.kareler[sid]; return kaydetHemen({ kare_ayarla: { [sid]: yol || null } }); };

// ---------------- Arka plan işlerini izle (kareler kare kare gelir) ----------------
function izleBasla() {
  if (HK.izle || !HK.pid) return;
  const pid = HK.pid;
  HK.izle = setInterval(async () => {
    if (HK.pid !== pid || !document.getElementById("hk-kare")) return izleDur();
    let p; try { p = await api(`/api/hikaye/projeler/${pid}`); } catch { return; }
    const once = JSON.stringify([HK.kareler, [...HK.bekleyen], HK.film?.durum, HK.film?.aktif, HK.filmYol]);
    const yeniGelen = Object.keys(p.kareler || {}).filter((k) => p.kareler[k] !== HK.kareler[k]).length;
    HK.kareler = { ...(p.kareler || {}) };
    HK.bekleyen = new Set((p.isler?.kare || []).flatMap((x) => x.bekleyen));
    const filmOnce = HK.film?.durum;
    HK.film = p.isler?.film || null; HK.filmYol = p.film || null;
    if (JSON.stringify([HK.kareler, [...HK.bekleyen], HK.film?.durum, HK.film?.aktif, HK.filmYol]) !== once) {
      kareleriCiz(); filmDurumCiz();
      if (!HK.bekleyen.size && yeniGelen && !p.isler?.kare_hata) { filmBolumu(); }
    }
    if (p.isler?.kare_hata) bildir("😕 Bazı kareler çizilemedi: " + String(p.isler.kare_hata).slice(0, 120), true);
    if (filmOnce && filmOnce !== HK.film?.durum && HK.film?.durum === "tamamlandi") bildir("🎉 Filmin hazır!");
    const surenFilm = HK.film && !["tamamlandi", "hata"].includes(HK.film.durum);
    if (!HK.bekleyen.size && !surenFilm) { izleDur(); filmBolumu(); filmlerimCiz(); }
  }, 3000);
}
function izleDur() { clearInterval(HK.izle); HK.izle = null; }

// ---------------- 1) Plan ----------------
async function planla(ev) {
  const metin = METIN.alan.value.trim();
  if (metin.length < 10) { METIN.alan.focus(); return bildir("Önce hikâyeni birkaç cümleyle anlat.", true); }
  if (HK.plan && !confirm("Sahneler baştan yeniden yazılacak; bu filmin çizilmiş kareleri bu planla eşleşmeyecek. Devam edilsin mi?")) return;
  const d = ev.currentTarget, eski = d.textContent;
  d.disabled = true; d.textContent = "📝 Sahnelere bölünüyor… (~20 sn)";
  try {
    d.textContent = K.B.secim.hk_motor === "sekans" ? "📝 Parçalara ve çekimlere bölünüyor… (~1 dk)" : d.textContent;
    HK.plan = await postJSON("/api/hikaye/plan", { metin, karakterler: KISI.deger() || [], stil: K.B.secim.hk_stil,
      motor: K.B.secim.hk_motor || "sekans", dizi: K.B.secim.hk_dizi || null });
    HK.planDenetim = null;
    HK.kareler = {}; HK.filmYol = null; HK.film = null;
    await kaydetHemen(HK.pid ? { kare_ayarla: {}, film_sifirla: true } : {});
    planCiz(); KARE_KUTU.replaceChildren(kareBolumu()); kareleriCiz(); FILM_KUTU.replaceChildren();
    PLAN_KUTU.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e) { bildir(e.message, true); }
  d.disabled = false; d.textContent = eski;
}

function planCiz() {
  const P = HK.plan;
  const oyuncular = (P.oyuncular || []).filter((o) => !o.etiket && (o.tarif || o.gorunus));
  PLAN_KUTU.replaceChildren(K.soru(6, `Böyle anladım: “${P.baslik}”`,
    sekansMi() ? "Her kart bir PARÇA: tek seferde üretilen 6–30 saniyelik video, içindeki çekimler sırayla. Yazıyı değiştirirsen çekimler yeniden yazılır (ücretsiz)."
      : "Her kart bir sahne. Yazıyı değiştirebilir, sırasını değiştirebilir, silebilir ya da yeni sahne ekleyebilirsin. Değiştirdiğin sahneyi yapay zekâya yeniden anlatırız (ücretsiz).",
    sekansMi() && P.kanca ? h("div", { class: "ipucu hk-kanca" }, "🪝 İlk saniye: " + P.kanca) : null,
    (P.notlar || []).length ? h("div", { class: "hk-notlar" }, ...P.notlar.map((n) => h("div", { class: "ipucu" }, "ℹ️ " + n))) : null,
    oyuncular.length ? h("div", { class: "hk-oyuncular" }, h("b", {}, "Oyuncular"), ...oyuncular.map(oyuncuSatiri)) : null,
    h("div", { class: "hk-sahneler" }, ...P.sahneler.map(sahneKarti)),
    h("div", { class: "is-alt" }, h("button", { class: "kucuk", onclick: () => { P.sahneler.push({ id: Math.random().toString(36).slice(2, 8), ozet: "", kare: "", hareket: "", kamera: "yok",
      sure: sekansMi() ? 10 : 5, ...(sekansMi() ? { cekimler: [], ses: {}, devam: false } : {}) });
      planCiz(); kareleriCiz(); filmBolumu(); kaydet(); } }, sekansMi() ? "➕ Parça ekle" : "➕ Sahne ekle"),
      h("span", { class: "ipucu" }, `${P.sahneler.length} ${sekansMi() ? "parça" : "sahne"} · yaklaşık ${P.sahneler.reduce((t, s) => t + (s.sure || 5), 0)} saniyelik film`),
      sekansMi() ? h("button", { class: "kucuk", id: "hk-plan-denetle", onclick: planDenetle }, "🔍 Planı denetle (ücretsiz)") : null),
    h("div", { id: "hk-plan-denetim" }),
    sekansMi() ? h("div", { id: "hk-varliklar" }) : null));
  planDenetimCiz(); if (sekansMi()) varliklarCiz();
}

// 🔍 Plan metin denetimi: çizmeden/ödemeden önce (iki kişi aynı anda konuşuyor mu, kanca var mı, devam mantıklı mı…)
async function planDenetle(ev) {
  const d = ev.currentTarget; d.disabled = true; d.textContent = "🔍 Denetleniyor… (~30 sn)";
  try { HK.planDenetim = { ...(await postJSON("/api/film/plan-denetle", { plan: HK.plan })), anahtar: JSON.stringify(HK.plan.sahneler) }; kaydetHemen({ plan_denetim: HK.planDenetim }); }
  catch (e) { bildir(e.message, true); }
  d.disabled = false; d.textContent = "🔍 Planı denetle (ücretsiz)"; planDenetimCiz();
}
function planDenetimCiz() {
  const kutu = $("#hk-plan-denetim"); if (!kutu) return;
  const d = HK.planDenetim;
  if (!d || d.anahtar !== JSON.stringify(HK.plan.sahneler)) return kutu.replaceChildren();
  kutu.replaceChildren(h("div", { class: "hk-denetim" + (d.sorunlar.length ? " hk-denetim-sorun" : " hk-denetim-tamam") },
    h("b", {}, (d.puan ? `Plan hazırlığı: ${d.puan}/10 · ` : "") + (d.sorunlar.length ? `${d.sorunlar.length} öneri` : "Sorun yok ✅")),
    d.genel ? h("div", { class: "ipucu" }, d.genel) : null,
    ...d.sorunlar.map((x) => h("div", { class: "hk-sorun" }, h("b", {}, `Parça ${x.sahne + 1}: `), x.sorun, x.oneri ? h("div", { class: "ipucu" }, "💡 " + x.oneri) : null))));
}

// 📺 Dizi: aynı kişiler, mekânlar, eşyalar ve sesler bölümden bölüme taşınır
function diziSecici() {
  const sec = h("select", { id: "hk-dizi", title: "Bu film bir dizinin bölümü mü?" }, h("option", { value: "" }, "📺 Tek film (dizi değil)"));
  const doldur = async () => {
    let liste = []; try { liste = await api("/api/diziler"); } catch { /* yok */ }
    sec.replaceChildren(h("option", { value: "" }, "📺 Tek film (dizi değil)"),
      ...liste.map((x) => h("option", { value: x.id, selected: K.B.secim.hk_dizi === x.id || undefined }, `📺 ${x.ad} (${x.bolum} bölüm)`)),
      h("option", { value: "__yeni" }, "➕ Yeni dizi başlat…"));
  };
  sec.onchange = async () => {
    if (sec.value === "__yeni") {
      const ad = prompt("Dizinin adı?"); if (!ad) { sec.value = K.B.secim.hk_dizi || ""; return; }
      try { const d = await postJSON("/api/diziler", { ad, karakterler: KISI.deger() || [] }); K.B.secim.hk_dizi = d.id; await doldur(); }
      catch (e) { bildir(e.message, true); }
    } else K.B.secim.hk_dizi = sec.value || null;
    kaydet();
  };
  doldur();
  return h("div", { class: "is-alt hk-dizi" }, sec, h("span", { class: "ipucu" }, "Dizi seçersen önceki bölümler, mekânlar, eşyalar ve sesler hatırlanır; yeni bölüm kaldığı yerden başlar."));
}

// 🧰 Filmin varlıkları: mekân kartı, eşya sayfası, stil referansı (her kareye ve videoya referans olarak eklenir)
function varliklarCiz() {
  const kutu = $("#hk-varliklar"); if (!kutu || !sekansMi()) return;
  const P = HK.plan; P.varliklar ||= {};
  const V = P.varliklar;
  const satir = (tur, o) => {
    const harita = (V[tur === "mekan" ? "mekanlar" : "esyalar"] ||= {});
    const vid = harita[o.ad];
    const resim = h("div", { class: "hk-varlik-resim" }, h("span", {}, tur === "mekan" ? "🗺" : "📦"));
    if (vid) api(`/api/varliklar`).then((l) => { const v = l.find((x) => x.id === vid); if (v?.sayfa) resim.replaceChildren(h("img", { src: v.sayfa, alt: o.ad, onclick: () => goruntuleyiciAc(v.sayfa) })); }).catch(() => {});
    return h("div", { class: "hk-varlik", "data-varlik": o.ad }, resim, h("b", {}, (tur === "mekan" ? "🗺 " : "📦 ") + o.ad), h("small", {}, o.tarif || ""),
      h("button", { class: "kucuk", onclick: (ev) => varlikCiz(ev.currentTarget, tur, o, harita) }, vid ? "🔁 Yeniden çiz" : (tur === "mekan" ? "🗺 Mekân kartı çiz" : "📦 Eşya sayfası çiz")));
  };
  const kisiler = (KISI.deger() || []).map((kid) => KARAKTERLER.find((k) => k.id === kid)).filter(Boolean);
  kutu.replaceChildren(h("div", { class: "hk-varliklar" },
    h("b", {}, "🧰 Filmin varlıkları"),
    h("p", { class: "ipucu" }, "Bir filmde tekrar görünen her şey tek bir sabit resimden gelirse sahneler birbirini tutar. Çizdiğin kartlar her kareye ve videoya referans olarak eklenir. (Çizim kalitesi: aşağıdaki kare seçimiyle aynı.)"),
    kisiler.length ? h("div", { class: "hk-varlik-kisiler" }, ...kisiler.map((k) => h("span", { class: "ipucu" },
      `🧑 ${k.ad}: ` + (k.kit?.sayfa ? "karakter sayfası ✓" : "karakter sayfası yok") + (k.kit?.ses_id ? " · ses ✓" : " · ses seçilmedi")))) : null,
    kisiler.some((k) => !k.kit?.sayfa) ? h("small", { class: "ipucu" }, "İpucu: Kişilerim → 🪪 Kimlik kartı'ndan karakter sayfası çizersen yüz ve kıyafet her parçada aynı kalır.") : null,
    h("div", { class: "hk-varlik-izgara" }, ...(P.mekanlar || []).map((o) => satir("mekan", o)), ...(P.esyalar || []).map((o) => satir("esya", o))),
    stilBolumu()));
}
async function varlikCiz(dugme, tur, o, harita) {
  try {
    if (!harita[o.ad]) { const v = await postJSON("/api/varliklar", { tur, ad: o.ad, tarif: o.tarif || o.ad, tarif_en: o.tarif_en || null }); harita[o.ad] = v.id; await kaydetHemen(); }
  } catch (e) { return bildir(e.message, true); }
  teklifAl(dugme, () => postJSON(`/api/varliklar/${harita[o.ad]}/sayfa-teklif`, { kalite: K.B.secim.hk_kare === "ucretsiz" ? "ucretsiz" : K.B.secim.hk_kare, stil: K.B.secim.hk_stil }), async (r) => {
    bildir(`${o.ad} çiziliyor; bitince burada görünür.`);
    const i = await isBekle(r.is_id);
    if (i.durum === "hata") return bildir("😕 " + hataOzet(i), true);
    varliklarCiz();
  });
}
function stilBolumu() {
  const V = HK.plan.varliklar; const kutu = h("div", { class: "hk-stil-testi" });
  const ciz = async () => {
    let v = null;
    if (V.stil_testi) { try { v = (await api("/api/varliklar?tur=stil")).find((x) => x.id === V.stil_testi); } catch { /* yok */ } }
    kutu.replaceChildren(h("b", {}, "🎨 Stil testi"), h("small", { class: "ipucu" }, "1. parçanın sahnesi 4 farklı stilde çizilir; seçtiğin resim bütün filmin görünüş referansı olur."),
      v?.secenekler?.length ? h("div", { class: "hk-stil-secenek" }, ...v.secenekler.map((x) => h("button", { type: "button", class: "b-kart" + (V.stil === v.id && v.sayfa === x.yol ? " secili" : ""),
        onclick: async () => { try { await api(`/api/varliklar/${v.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sec: x.yol }) });
          V.stil = v.id; await kaydetHemen(); ciz(); bildir("Stil referansı seçildi ✓"); } catch (e) { bildir(e.message, true); } } },
        h("img", { src: x.yol, alt: x.stil }), h("small", {}, (HK.sec.stiller.find((s) => s.id === x.stil) || {}).ad || x.stil)))) : null,
      h("button", { class: "kucuk", id: "hk-stil-testi", onclick: (ev) => teklifAl(ev.currentTarget, () => postJSON("/api/varlik/stil-testi-teklif", {
        sahne: HK.plan.sahneler[0]?.kare || HK.plan.sahneler[0]?.ozet || "", karakterler: KISI.deger() || [], kalite: K.B.secim.hk_kare, ad: `Stil · ${HK.plan.baslik}` })
        .then((t) => { V.stil_testi = t.varlik?.id || V.stil_testi; return t; }), async (r) => {
        await kaydetHemen(); bildir("4 stil çiziliyor…");
        const i = await isBekle(r.is_id); if (i.durum === "hata") return bildir("😕 " + hataOzet(i), true);
        ciz();
      }) }, V.stil_testi ? "🔁 Stil testini yeniden yap" : "🎨 4 stilde dene"));
  };
  ciz();
  return kutu;
}

function oyuncuSatiri(o) {
  const alan = h("input", { value: o.tarif || o.gorunus || "", title: "Görünüşünü değiştir" });
  alan.addEventListener("change", async () => {
    o.tarif = alan.value;
    try { o.gorunus = (await postJSON("/api/hikaye/oyuncu", { tarif: alan.value })).gorunus; kaydet(); bildir(`${o.ad} güncellendi. Kareleri yeniden çizince değişir.`); }
    catch (e) { bildir(e.message, true); }
  });
  return h("label", { class: "hk-oyuncu" }, h("span", {}, o.ad), alan);
}

function sahneKarti(s, n) {
  const P = HK.plan;
  const ozet = h("textarea", { rows: 3, placeholder: "Bu sahnede ne oluyor?" }); ozet.value = s.ozet;
  const durum = h("span", { class: "ipucu" });
  ozet.addEventListener("change", async () => {
    s.ozet = ozet.value; durum.textContent = " ⏳ anlatılıyor…";
    try {
      Object.assign(s, await postJSON("/api/hikaye/sahne", { sahne: s, plan: P }));
      durum.textContent = " ✓ güncellendi — karesini yeniden çiz";
      await kareAyarla(s.id, null); kareleriCiz(); filmBolumu();
    } catch (e) { durum.textContent = ""; bildir(e.message, true); }
  });
  if (sekansMi()) return parcaKarti(s, n, ozet, durum);
  const kamera = h("select", { title: "Kamera ne yapsın?" }, ...Object.entries(K.KAMERA_AD).map(([id, ad]) => h("option", { value: id, selected: s.kamera === id || undefined }, ad)));
  kamera.onchange = () => { s.kamera = kamera.value; kaydet(); };
  const sure = h("select", { title: "Süre" }, ...[5, 8].map((x) => h("option", { value: x, selected: s.sure === x || undefined }, `${x} sn`)));
  sure.onchange = () => { s.sure = Number(sure.value); planCiz(); kaydet(); };
  const tasi = (y) => () => { const k = n + y; if (k < 0 || k >= P.sahneler.length) return;
    [P.sahneler[n], P.sahneler[k]] = [P.sahneler[k], P.sahneler[n]]; planCiz(); kareleriCiz(); filmBolumu(); kaydet(); };
  return h("div", { class: "hk-sahne", "data-sahne": n },
    h("div", { class: "hk-sahne-ust" }, h("b", {}, `Sahne ${n + 1}`),
      h("button", { class: "kucuk", title: "Yukarı", onclick: tasi(-1) }, "↑"), h("button", { class: "kucuk", title: "Aşağı", onclick: tasi(1) }, "↓"),
      h("button", { class: "kucuk tehlike", title: "Sahneyi sil", onclick: () => { P.sahneler.splice(n, 1); planCiz(); kareleriCiz(); filmBolumu(); kaydet(); } }, "🗑")),
    ozet, h("div", { class: "is-alt" }, "🎥", kamera, "⏱", sure, durum), replikSatiri(s),
    s.hareket ? h("details", {}, h("summary", { class: "ipucu" }, "Yapay zekâya giden tarif"), h("div", { class: "prompt-kutu" }, s.kare + "\n\n→ " + s.hareket)) : null);
}

// 🎬 Sekans parçası: süre (6–30 sn), önceki parçanın devamı mı, içindeki numaralı çekimler ve çekim çekim replikler
function parcaKarti(s, n, ozet, durum) {
  const P = HK.plan;
  const sure = h("select", { title: "Parçanın süresi" }, ...[...new Set([...SURELER, s.sure])].sort((a, b) => a - b).map((x) => h("option", { value: x, selected: s.sure === x || undefined }, `${x} sn`)));
  sure.onchange = () => { const eski = s.sure, yeni = Number(sure.value); s.sure = yeni;
    const oran = yeni / (eski || yeni); (s.cekimler || []).forEach((c) => { c.bas = Math.round(c.bas * oran * 10) / 10; c.son = Math.round(c.son * oran * 10) / 10; });
    if (s.cekimler?.length) s.cekimler[s.cekimler.length - 1].son = yeni; planCiz(); kaydet(); };
  const devam = h("input", { type: "checkbox", checked: s.devam || undefined, disabled: n === 0 || undefined });
  devam.onchange = () => { s.devam = devam.checked; kaydet(); };
  const kisiler = [...new Set((P.oyuncular || []).map((o) => o.etiket || o.ad).filter(Boolean))];
  const tasi = (y) => () => { const k = n + y; if (k < 0 || k >= P.sahneler.length) return;
    [P.sahneler[n], P.sahneler[k]] = [P.sahneler[k], P.sahneler[n]]; P.sahneler[0].devam = false; planCiz(); kareleriCiz(); filmBolumu(); kaydet(); };
  const cekimler = (s.cekimler || []).map((c, ci) => {
    const r = c.replik || {};
    const kim = h("select", { title: "Kim konuşuyor?" }, h("option", { value: "" }, "—"), ...kisiler.map((k) => h("option", { value: k, selected: r.kim === k || undefined }, k.replace(/^@/, ""))));
    const metin = h("input", { placeholder: "💬 Bu çekimde biri bir şey söylesin mi?", value: r.metin || "" });
    const yaz = () => { const m = metin.value.trim(); c.replik = m ? { ...(c.replik || { ton: "" }), metin: m, kim: kim.value || kisiler[0] || "" } : null;
      s.replik = (s.cekimler.find((x) => x.replik) || {}).replik || null; kaydet(); filmBolumu(); };
    metin.addEventListener("change", yaz); kim.onchange = yaz;
    return h("div", { class: "hk-cekim", "data-cekim": ci },
      h("div", { class: "hk-cekim-ust" }, h("b", {}, `${ci + 1}`), h("span", { class: "ipucu" }, `${c.bas}–${c.son} sn · ${c.kadraj} · ${c.kamera}`)),
      h("small", { class: "hk-cekim-aksiyon" }, c.aksiyon), c.tepki ? h("small", { class: "ipucu" }, "👂 Dinleyen: " + c.tepki) : null,
      h("div", { class: "hk-replik" }, kim, metin));
  });
  const tarif = h("div", { class: "prompt-kutu" }, s.kare);
  const ayrinti = h("details", {}, h("summary", { class: "ipucu" }, "Yapay zekâya giden tarif (Seedance)"), tarif);
  ayrinti.addEventListener("toggle", async () => {
    if (!ayrinti.open) return;
    try { const r = await postJSON("/api/film/prompt-onizleme", { plan: P, sahne: n, karakterler: KISI.deger() || [], kareler: sahneler().map(kareYol),
      ses_yolu: K.B.secim.hk_ses_yolu, kalite: K.B.secim.hk_film, oran: K.B.secim.hk_oran });
      tarif.textContent = `${r.gorseller.length} referans görsel${r.sesler.length ? ` + ${r.sesler.length} ses örneği` : ""}\n\n` + r.prompt; } catch { /* kare tarifi kalır */ }
  });
  return h("div", { class: "hk-sahne hk-parca", "data-sahne": n },
    h("div", { class: "hk-sahne-ust" }, h("b", {}, `Parça ${n + 1}`), s.mekan ? h("span", { class: "ipucu" }, "🗺 " + s.mekan) : null,
      h("button", { class: "kucuk", title: "Yukarı", onclick: tasi(-1) }, "↑"), h("button", { class: "kucuk", title: "Aşağı", onclick: tasi(1) }, "↓"),
      h("button", { class: "kucuk tehlike", title: "Parçayı sil", onclick: () => { P.sahneler.splice(n, 1); if (P.sahneler[0]) P.sahneler[0].devam = false; planCiz(); kareleriCiz(); filmBolumu(); kaydet(); } }, "🗑")),
    ozet, h("div", { class: "is-alt" }, "⏱", sure, h("label", { class: "hk-devam", title: "Aynı yer ve an: önceki parçanın videosunun sonu referans olur" }, devam, " önceki parçanın devamı"), durum),
    h("div", { class: "hk-cekimler" }, ...cekimler),
    s.merak ? h("small", { class: "ipucu" }, "❓ Sonunda: " + s.merak) : null,
    s.flashback ? h("small", { class: "ipucu" }, `⏪ ${s.flashback.zaman} sn'de flashback: ${s.flashback.tarif || ""}`) : null,
    ayrinti);
}

// 💬 Sahnedeki konuşma: kim + ne diyor (ElevenLabs seslendirir, yüz görünüyorsa dudak senkronu yapılır)
function replikSatiri(s) {
  const kisiler = [...new Set((HK.plan.oyuncular || []).map((o) => o.etiket || o.ad).filter(Boolean))];
  const r = s.replik || {};
  const kim = h("select", { title: "Kim konuşuyor?" }, h("option", { value: "" }, "—"), ...kisiler.map((k) => h("option", { value: k, selected: r.kim === k || undefined }, k.replace(/^@/, ""))));
  const metin = h("input", { placeholder: "💬 Bu sahnede biri bir şey söylesin mi? (ör. Kahramanım!)", value: r.metin || "" });
  const yaz = () => {
    const m = metin.value.trim();
    s.replik = m ? { ...(s.replik || { zaman: 0.6, ekranda: true, ton: "" }), metin: m, kim: kim.value || kisiler[0] || "" } : null;
    kaydet(); filmBolumu();
  };
  metin.addEventListener("change", yaz); kim.onchange = yaz;
  return h("div", { class: "hk-replik" }, kim, metin);
}

// ---------------- 2) İlk kareler ----------------
function kareBolumu() {
  return K.soru(7, sekansMi() ? "Her parçanın ilk karesi" : "Her sahnenin ilk karesi", "Para harcamadan önce ne çıkacağını gör. Her kare biter bitmez burada görünür; bu ekrandan çıksan da çizim sürer, döndüğünde kaldığın yerde olur.",
    secKartlar("hk_kare", KARE_KALITE, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt)], { degisince: kaydet }),
    h("div", { class: "b-yap" }, h("button", { class: "ana-buton b-yap-dugme", id: "hk-kareler", onclick: kareleriYap }, "🖼 İlk kareleri çiz")),
    h("div", { class: "hk-kare-izgara", id: "hk-kare-izgara" }),
    h("div", { id: "hk-denetim" }));
}

// Kapı (kapi.py): sekans planı ücretli/çizim adımına ancak kontrolden geçip mühürlenince gider.
// Mühürlüyse dokunmaz; değilse denetler, sorunları kendiliğinden onarır; geçmezse sorunları gösterip durur.
async function kapidanGecir() {
  if (!sekansMi()) return;
  const { muhurlu } = await postJSON("/api/kapi/durum", { plan: HK.plan });
  if (muhurlu) return;
  bildir("Plan kurallara göre denetleniyor (ücretsiz, ~1 dk)…");
  const d = await postJSON("/api/kapi/denetle", { plan: HK.plan, onar: true });
  if (d.plan) HK.plan = d.plan;
  HK.planDenetim = { puan: null, genel: d.gecti ? "Kontrolden geçti ve mühürlendi." : "Kontrolden geçmedi; aşağıdakileri düzeltip yeniden dene.",
    sorunlar: (d.sorunlar || []).map((x) => ({ sahne: Math.max(0, (x.sahne || 1) - 1), sorun: x.sorun, oneri: x.oneri })), anahtar: JSON.stringify(HK.plan.sahneler) };
  await kaydetHemen({ plan_denetim: HK.planDenetim });
  planCiz();
  if (!d.gecti) throw new Error("Plan kontrolden geçmedi; sorunlar planın altında. Düzeltip yeniden dene.");
  if ((d.onarilanlar || []).length) bildir(`Plan kontrolden geçti; ${d.onarilanlar.length} şeyi kendiliğinden düzelttim.`);
}

async function kareTeklif(sadece, yuz) {
  await kapidanGecir();
  await kaydetHemen();
  const govde_ = { plan: HK.plan, karakterler: KISI.deger() || [], oran: K.B.secim.hk_oran, stil: K.B.secim.hk_stil, kalite: K.B.secim.hk_kare, proje: HK.pid };
  if (sadece !== undefined) Object.assign(govde_, { sadece, ilk_kare: sadece !== 0 ? kareYol(sahneler()[0]) : null,
    onceki_kare: sadece >= 2 ? kareYol(sahneler()[sadece - 1]) : null, yuz_duzelt: yuz || null });
  return postJSON("/api/hikaye/kareler-teklif", govde_);
}

function kareleriYap(ev) {
  if (sahneler().some((s) => !s.kare)) return bildir("Boş sahne var: yazısını doldur ya da sil.", true);
  teklifAl(ev.currentTarget, () => kareTeklif(), () => {
    for (const s of sahneler()) HK.bekleyen.add(s.id);
    kareleriCiz(); filmBolumu();
    $("#hk-kare-izgara")?.scrollIntoView({ behavior: "smooth", block: "start" });
    izleBasla();
  });
}

function yuzDuzelt(n) {
  return (ev) => teklifAl(ev.currentTarget, () => kareTeklif(n, kareYol(sahneler()[n])), () => { HK.bekleyen.add(sahneler()[n].id); kareleriCiz(); filmBolumu(); izleBasla(); });
}
function tekKare(n) {
  return (ev) => teklifAl(ev.currentTarget, () => kareTeklif(n), () => { HK.bekleyen.add(sahneler()[n].id); kareleriCiz(); filmBolumu(); izleBasla(); });
}

function kareleriCiz() {
  const izgara = $("#hk-kare-izgara"); if (!izgara || !HK.plan) return;
  const toplam = sahneler().length, hazir = sahneler().filter((s) => kareYol(s)).length;
  const bekleyen = sahneler().filter((s) => HK.bekleyen.has(s.id)).length;
  izgara.replaceChildren(bekleyen ? h("div", { class: "bekliyor", id: "hk-kare-durum" },
    `⏳ ${bekleyen} kare çiziliyor… (${hazir}/${toplam} hazır) — her kare 1–3 dk sürebilir, biten kare hemen burada görünür.`) : "",
    ...sahneler().map((s, n) => {
      const k = kareYol(s), bekliyor = HK.bekleyen.has(s.id);
      const yukle = dosyaAlani({ degisince: async (y) => { if (y) { await kareAyarla(s.id, y); kareleriCiz(); filmBolumu(); } } });
      const sorun = gecerliDenetim()?.sorunlar.find((x) => x.sahne_id === s.id);
      return h("div", { class: "hk-kare" + (bekliyor ? " hk-kare-bekliyor" : "") + (sorun ? " hk-kare-sorunlu" : ""), title: sorun ? "⚠️ " + sorun.sorun : "" },
        sorun ? h("span", { class: "hk-kare-uyari" }, "⚠️") : null,
        k ? h("img", { src: k, class: "hk-kare-resim", title: "Büyüt", onclick: () => kareBuyut(k) }) : h("div", { class: "b-gorsel" }, h("span", {}, bekliyor ? "⏳" : "🖼")),
        h("b", {}, `${sekansMi() ? "Parça" : "Sahne"} ${n + 1}`), h("small", {}, s.ozet),
        bekliyor ? h("small", { class: "ipucu" }, k ? "⏳ yeniden çiziliyor…" : "⏳ sırada / çiziliyor…")
          : h("div", { class: "is-alt" }, h("button", { class: "kucuk", onclick: tekKare(n) }, k ? "🔁 Yeniden çiz" : "🖌 Çiz"),
            k && (KISI.deger() || []).length ? h("button", { class: "kucuk", title: "Kareyi bozmadan yalnız kayıtlı kişilerin yüzünü fotoğraflarına benzet", onclick: yuzDuzelt(n) }, "🙂 Yüzü düzelt") : null,
            h("details", { class: "hk-kendi" }, h("summary", { class: "ipucu" }, "📷 Kendi resmim"), yukle)));
    }));
  denetimCiz(); denetimGerekirse();
}

// Kareye dokununca tam ekran; ← → ile sahneler arasında gezilir (tutarlılığı yan yana görmek için)
function kareBuyut(yol) {
  const liste = sahneler().map((s, n) => ({ s, n, yol: kareYol(s) })).filter((x) => x.yol)
    .map((x) => ({ yol: x.yol, baslik: `Sahne ${x.n + 1}: ${x.s.ozet || ""}` }));
  goruntuleyiciAc(yol, liste);
}

// ---------------- Sahneler arası tutarlılık denetimi ----------------
// Bütün kareler hazır olunca yapay zekâ kareleri sırayla görür: kim nerede, kamera hangi tarafta, kıyafet/ışık aynı mı.
// Sorun varsa Türkçe söyler ve o sahne için düzeltilmiş tarif önerir; tek dokunuşla tarif değişir ve kare yeniden çizilir.
const kareAnahtari = () => sahneler().map(kareYol).join("|");
const hepsiHazir = () => sahneler().length >= 2 && sahneler().every((s) => kareYol(s) && !HK.bekleyen.has(s.id));
const gecerliDenetim = () => (HK.denetim && HK.denetim.anahtar === kareAnahtari() ? HK.denetim : null);

function denetimGerekirse() {
  if (!HK.pid || HK.denetliyor || !hepsiHazir() || gecerliDenetim() || HK.denetimHata === kareAnahtari()) return;
  denetle();
}
async function denetle() {
  const anahtar = kareAnahtari(), pid = HK.pid;
  HK.denetliyor = true; denetimCiz();
  try {
    const d = await postJSON("/api/hikaye/denetle", { plan: HK.plan, kareler: sahneler().map(kareYol), karakterler: KISI.deger() || [] });
    if (HK.pid !== pid) return;
    HK.denetim = { ...d, anahtar }; HK.denetimHata = null;
    await kaydetHemen({ denetim: HK.denetim });
  } catch (e) { HK.denetimHata = anahtar; HK.denetimMesaj = e.message; }
  HK.denetliyor = false;
  if (HK.pid === pid) { kareleriCiz(); filmBolumu(); }
}
function denetimCiz() {
  const kutu = $("#hk-denetim"); if (!kutu) return;
  if (HK.denetliyor) return kutu.replaceChildren(h("div", { class: "bekliyor hk-denetim" }, "🔍 Sahneler arası tutarlılık denetleniyor… (ücretsiz, ~1 dk) — kim nerede, kamera hangi tarafta, kıyafet ve ışık aynı mı."));
  if (!hepsiHazir()) return kutu.replaceChildren();
  const d = gecerliDenetim();
  if (!d) return kutu.replaceChildren(h("div", { class: "hk-denetim" }, HK.denetimHata === kareAnahtari() ? h("span", { class: "ipucu" }, "😕 Denetlenemedi: " + (HK.denetimMesaj || "")) : null,
    h("button", { class: "kucuk", onclick: () => { HK.denetimHata = null; denetle(); } }, "🔍 Tutarlılığı denetle")));
  if (!d.sorunlar.length) return kutu.replaceChildren(h("div", { class: "hk-denetim hk-denetim-tamam" }, "✅ Sahneler birbirini tutuyor. " + (d.genel || ""),
    h("button", { class: "kucuk", onclick: denetle }, "🔍 Yeniden denetle")));
  kutu.replaceChildren(h("div", { class: "hk-denetim hk-denetim-sorun" },
    h("b", {}, `⚠️ Videoda göze batacak ${d.sorunlar.length} tutarsızlık`), d.genel ? h("div", { class: "ipucu" }, d.genel) : null,
    ...d.sorunlar.map((x) => {
      const n = sahneler().findIndex((s) => s.id === x.sahne_id);
      if (n < 0) return null;
      return h("div", { class: "hk-sorun" }, h("b", {}, `Sahne ${n + 1}: `), x.sorun,
        h("details", {}, h("summary", { class: "ipucu" }, "Önerilen yeni tarif"), h("div", { class: "prompt-kutu" }, x.duzeltme)),
        h("button", { class: "kucuk", onclick: async (ev) => {
          const dugme = ev.currentTarget, s = sahneler()[n]; s.kare = x.duzeltme; s.yerlesim = "";
          await kaydetHemen(); planCiz(); tekKare(n)({ currentTarget: dugme });
        } }, "🔧 Düzelt ve yeniden çiz"));
    }),
    h("div", { class: "is-alt" }, h("button", { class: "kucuk", onclick: denetle }, "🔍 Yeniden denetle"),
      h("span", { class: "ipucu" }, "Önemsizse görmezden gelip filmi yine de yapabilirsin."))));
}

// ---------------- 3) Film ----------------
async function filmBolumu() {
  if (!HK.plan) return FILM_KUTU.replaceChildren();
  const eksik = sahneler().some((s) => !kareYol(s) || HK.bekleyen.has(s.id));
  if (eksik && !HK.filmYol && !HK.film) {
    FILM_KUTU.replaceChildren(sahneler().some((s) => kareYol(s)) ? h("p", { class: "ipucu" }, "Bütün sahnelerin karesi hazır olunca filmi yapabilirsin.") : "");
    return;
  }
  const fiyat = h("div", {}, h("div", { class: "ipucu" }, "Fiyatlar hesaplanıyor…"));
  const replikSay = sekansMi() ? sahneler().reduce((t, s) => t + (s.cekimler || []).filter((c) => c.replik).length, 0) : sahneler().filter((s) => s.replik).length;
  FILM_KUTU.replaceChildren(K.soru(8, "Filmi yap", sekansMi() ? "Her parça kendi karesinden başlayıp tek seferde çok çekimli bir video olur (bağımsız parçalar aynı anda üretilir), sonra hepsi birleşir, sesler karışır, altyazı eklenir."
      : "Her kare kendi sahnesinin videosu olur, sonra hepsi art arda tek filmde birleşir.",
    secKartlar("hk_ses", [{ id: true, ad: "🎙️ Konuşma + efekt + müzik", alt: `ElevenLabs kredinden · ${replikSay} replik` + (sekansMi() ? "" : ", dudak senkronlu") },
      { id: false, ad: "🔇 Sessiz", alt: "Sesi sonra kendin eklersin" }],
      (x) => [h("b", {}, x.ad), h("small", {}, x.alt)], { degisince: () => { filmBolumu(); kaydet(); } }),
    sekansMi() && K.B.secim.hk_ses ? h("div", {}, h("div", { class: "ipucu" }, "Türkçe konuşma nasıl yapılsın?"),
      secKartlar("hk_ses_yolu", SES_YOLU, (x) => [h("b", {}, x.ad), h("small", {}, x.alt)], { degisince: () => { fiyatlar(); kaydet(); } }),
      h("label", { class: "hk-altyazi" }, (() => { const c = h("input", { type: "checkbox", checked: K.B.secim.hk_altyazi || undefined });
        c.onchange = () => { K.B.secim.hk_altyazi = c.checked; kaydet(); }; return c; })(), " Kelime kelime renkli altyazı ekle (ücretsiz)")) : null,
    eksik ? h("p", { class: "ipucu" }, "Yeni bir filme geçmek için önce bütün karelerin hazır olmasını bekle.") : fiyat,
    eksik ? null : h("div", { class: "b-yap" }, h("button", { class: "ana-buton b-yap-dugme", id: "hk-film-yap", onclick: filmYap }, HK.filmYol ? "🎬 Filmi yeniden yap" : "🎬 Filmi yap"),
      h("span", { class: "ipucu" }, "Önce fiyatı gösteririz; onaylamadan hiçbir şey ödenmez.")),
    h("div", { id: "hk-sonuc" })));
  HK.fiyatKutu = fiyat; if (!eksik) fiyatlar();
  filmDurumCiz();
}

async function fiyatlar() {
  const kutu = HK.fiyatKutu; if (!kutu) return;
  let f = {};
  try { f = await postJSON("/api/hikaye/film-fiyatlar", filmGovde()); } catch { /* fiyatsız göster */ }
  const liste = sekansMi() ? SEKANS_KALITE : FILM_KALITE;
  if (!liste.some((x) => x.id === K.B.secim.hk_film)) K.B.secim.hk_film = "hizli";
  kutu.replaceChildren(secKartlar("hk_film", liste, (x) => [h("span", { class: "b-gorev-simge" }, x.simge), h("b", {}, x.ad), h("small", {}, x.alt),
    h("span", { class: "b-fiyat" }, f[x.id]?.tutar != null ? `≈ ${dolar(f[x.id].tutar)}` : "…"), h("small", { class: "b-model" }, f[x.id]?.model || "")], { degisince: kaydet }));
}

const filmGovde = () => ({ plan: HK.plan, kareler: sahneler().map(kareYol), oran: K.B.secim.hk_oran, kalite: K.B.secim.hk_film, ses: K.B.secim.hk_ses, proje: HK.pid,
  karakterler: KISI.deger() || [], ses_yolu: K.B.secim.hk_ses_yolu || "b", altyazi: K.B.secim.hk_altyazi ?? true });

function filmYap(ev) {
  teklifAl(ev.currentTarget, async () => { await kapidanGecir(); await kaydetHemen(); return postJSON("/api/hikaye/film-teklif", filmGovde()); }, (r) => {
    HK.film = { id: r.is_id, durum: "kuyrukta", aktif: 0, toplam: sahneler().length + 1 };
    filmDurumCiz(); $("#hk-sonuc")?.scrollIntoView({ behavior: "smooth", block: "center" });
    izleBasla();
  });
}

function filmDurumCiz() {
  const kutu = $("#hk-sonuc"); if (!kutu) return;
  const f = HK.film, toplam = sahneler().length;
  if (f && !["tamamlandi", "hata"].includes(f.durum)) {
    return kutu.replaceChildren(h("div", { class: "bekliyor b-bekle", id: "hk-film-durum" },
      f.sekans ? `🎬 ${f.adim_ad || "Hazırlanıyor"}… (adım ${Math.min((f.aktif || 0) + 1, f.toplam || 1)}/${f.toplam || "?"}) Bu ekrandan çıkabilirsin; döndüğünde burada olur.`
        : f.aktif >= toplam ? "🎞 Sahneler birleştiriliyor…" : `🎬 Sahne ${Math.min((f.aktif || 0) + 1, toplam)}/${toplam} videoya çevriliyor… Bu ekrandan çıkabilirsin; döndüğünde burada olur.`));
  }
  if (f && f.durum === "hata" && !HK.filmYol) return kutu.replaceChildren(hataKutusu({ hata: f.hata, durum: "hata" }, () => filmYap({ currentTarget: $("#hk-film-yap") })));
  if (!HK.filmYol) return kutu.replaceChildren();
  const sahneVid = f?.sahneler || [];
  kutu.replaceChildren(h("div", { class: "b-sonuc" }, h("h3", {}, "Filmin hazır! 🎉"),
    h("video", { class: "hk-film", src: HK.filmYol, controls: true }),
    h("div", { class: "is-alt" }, h("a", { class: "kucuk dugme", href: HK.filmYol, download: "" }, "⬇ Filmi indir"),
      h("button", { class: "kucuk", onclick: () => K.gorevAc("album") }, "🖼 Albümümde gör")),
    sahneVid.length ? h("details", {}, h("summary", { class: "ipucu" }, "Sahneleri tek tek gör"),
      h("div", { class: "b-sonuc-izgara" }, ...sahneVid.map((y, n) => h("div", { class: "b-sonuc-oge" }, h("video", { src: y, controls: true, muted: true, loop: true }),
        h("small", {}, `Sahne ${n + 1}`), h("a", { class: "kucuk dugme", href: y, download: "" }, "⬇"))))) : null,
    f?.temiz ? h("a", { class: "kucuk dugme", href: f.temiz, download: "" }, "⬇ Altyazısız hâli") : null,
    f?.yukseltilebilir ? h("div", { class: "is-alt" }, h("button", { class: "ana-buton", id: "hk-yukselt", onclick: (ev) => teklifAl(ev.currentTarget,
      () => postJSON("/api/hikaye/film-yukselt", { is_id: f.id }), (r) => { HK.film = { id: r.is_id, durum: "kuyrukta", aktif: 0, sekans: true }; HK.filmYol = null; filmDurumCiz(); izleBasla(); }) },
      "⬆ Bu taslağı 1080p yap"), h("span", { class: "ipucu" }, "Aynı video yeniden üretilmez; taslak 1080p'ye tamamlanır.")) : null,
    f?.kalite ? h("div", { id: "hk-kalite" }) : null,
    K.B.secim.hk_dizi ? h("button", { class: "kucuk", onclick: async () => { try { await postJSON(`/api/diziler/${K.B.secim.hk_dizi}/bolum-ekle`, { proje: HK.pid });
      bildir("📺 Diziye bölüm olarak eklendi; sonraki bölüm buradan devam eder."); } catch (e) { bildir(e.message, true); } } }, "📺 Diziye bölüm olarak ekle") : null,
    h("p", { class: "ipucu" }, "Bir sahne beğenmediysen: yukarıda o sahnenin yazısını ya da karesini değiştir, filmi yeniden yap.")));
  if (f?.kalite) kaliteCiz(f.kalite);
}

// ✅ Kalite kontrol raporu: iki ağız birden, başsız gövde, fazladan kişi, duyulmayan replik…
async function kaliteCiz(yol) {
  const kutu = $("#hk-kalite"); if (!kutu) return;
  let r; try { r = await api(yol); } catch { return; }
  const TUR = { iki_agiz: "👄 İki ağız", basliksiz: "🫥 Başsız gövde", fazla_kisi: "👥 Fazladan kişi", kimlik: "🪪 Yüz benzemiyor", replik: "💬 Replik", diger: "⚠️" };
  kutu.replaceChildren(h("div", { class: "hk-denetim" + (r.sorunlar?.length ? " hk-denetim-sorun" : " hk-denetim-tamam") },
    h("b", {}, r.sorunlar?.length ? `🔎 Kalite kontrol: ${r.sorunlar.length} sorun` : "✅ Kalite kontrol: sorun bulunmadı"),
    r.genel ? h("div", { class: "ipucu" }, r.genel) : null,
    ...(r.sorunlar || []).map((x) => h("div", { class: "hk-sorun" }, h("b", {}, `Parça ${x.parca}, çekim ${x.cekim} · ${TUR[x.tur] || x.tur}: `), x.aciklama)),
    (r.replikler || []).length ? h("details", {}, h("summary", { class: "ipucu" }, "Replikler: senaryo ↔ duyulan"),
      ...r.replikler.map((x) => h("div", { class: "ipucu" }, `${x.tamam ? "✅" : "❌"} P${x.parca}Ç${x.cekim}: “${x.beklenen}” → “${x.duyulan || "—"}”`))) : null));
}

window.BASIT_GOREV.hikaye = (k) => ac(k).catch((e) => bildir(e.message, true));
window.BASIT_DONUS = window.BASIT_DONUS || {};
window.BASIT_DONUS.hikaye = () => { if (HK.pid) projeAc(HK.pid); };   // bellekten dönünce sunucudaki son hâli çek
window.hikayeTest = { HK, planla, kareleriCiz, projeAc };
