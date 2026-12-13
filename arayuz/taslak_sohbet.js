// 3D Taslak sohbeti: yan panelde Claude/Codex (abonelik) ile konuşarak kil sahneyi kur.
// Sunucu: POST /api/taslak/sohbet → {cevap, islemler (doğrulanmış), notlar, ozet_prompt, aksiyon_prompt, sure_sn}
// Her asistan mesajından önce sahnenin kopyası alınır → "↺ Geri al" o mesajın bütün değişikliğini tek adımda geri alır.
let C = null;          // taslak.js bağlamı: { S, sahneJson, sahneYukle, islemleriUygula, ekranGoruntusu, videoAkisi }
let bekliyor = false;
let DURUM = null;

const SECENEKLER = [
  { s: "claude", m: "haiku", ad: "Claude Haiku (hızlı)" },
  { s: "claude", m: "sonnet", ad: "Claude Sonnet (önerilen)" },
  { s: "claude", m: "opus", ad: "Claude Opus (en güçlü)" },
  { s: "codex", m: "", ad: "Codex (ChatGPT planı)" },
];

export function sohbetKur(ctx) {
  C = ctx;
  const kok = $("#ts-sohbet");
  if (!kok) return;
  const secim = h("select", { id: "ts-sohbet-model", title: "Sohbet modeli (abonelik)", onchange: async (e) => {
    const [s, m] = e.target.value.split("|");
    try { await postJSON("/api/abonelik/secim", { saglayici: s, model: m }); bildir("Sohbet modeli kaydedildi"); }
    catch (er) { bildir(er.message, true); }
  } }, ...SECENEKLER.map((x) => h("option", { value: `${x.s}|${x.m}` }, x.ad)));
  const giris = h("textarea", { id: "ts-sohbet-giris", rows: 3,
    placeholder: "Ör. \"kafe kur, iki kişi masada otursun, kamera karşıdan\" · @Ad ile kişi ata · Enter gönder, Shift+Enter yeni satır" });
  giris.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && !document.querySelector(".etiket-liste:not(.gizli)")) { e.preventDefault(); gonder(); }
  });
  kok.replaceChildren(
    h("div", { class: "ts-sohbet-bas" },
      h("h3", {}, "💬 Sahne asistanı"),
      secim),
    h("p", { class: "ipucu ts-sohbet-not" }, "Abonelik limitinden düşer, fal ücreti yok. Asistan her mesajda sahnenin JSON'unu ve çekim kamerasından küçük bir görüntüyü görür."),
    h("div", { class: "ts-mesajlar", id: "ts-mesajlar" }),
    h("div", { class: "ts-sohbet-alt" },
      giris,
      h("div", { class: "is-alt" },
        h("button", { class: "ana-buton", id: "ts-gonder", onclick: gonder }, "Gönder"),
        h("button", { class: "kucuk", id: "ts-geri-al", title: "Son asistan değişikliğini geri al", onclick: () => geriAl() }, "↺ Geri al"),
        h("label", { class: "ts-ekran-sec", title: "Çekim kamerasının küçük görüntüsünü de gönder" },
          h("input", { type: "checkbox", id: "ts-ekran", checked: true }), "görüntü"),
        h("button", { class: "kucuk ts-video-btn", id: "ts-video", title: "Kil render → anahtar kare → video akışına geç", onclick: () => C.videoAkisi() }, "🎬 Bu sahneden video üret")),
    ),
  );
  etiketTamamla(giris, null);
  api("/api/abonelik/durum").then((d) => {
    DURUM = d;
    secim.value = `${d.secili.saglayici}|${d.secili.model || ""}`;
    if (!secim.value) secim.value = "claude|sonnet";
  }).catch(() => {});
  window.__sahneSohbet = { gonder: (m) => { giris.value = m; return gonder(); }, sablon, geriAl };
  sohbetCiz();
}

const sn = (x) => (x === undefined || x === null ? "" : `${x} sn`);
export function sohbetCiz() {
  const kutu = $("#ts-mesajlar");
  if (!kutu) return;
  const S = C.S;
  if (!S.sohbet.length) {
    kutu.replaceChildren(h("div", { class: "ts-bos ipucu" },
      h("p", {}, "Sahneyi yazarak kur. Örnekler:"),
      ...["kafe kur, iki kişi masada otursun", "masayı biraz sağa al, kamerayı yaklaştır", "soldaki adam kapıdan girip masaya yürüsün",
        "sokak şablonu, araba kameraya doğru gelsin"].map((o) => h("button", { class: "kucuk ts-oneri", onclick: () => { $("#ts-sohbet-giris").value = o; $("#ts-sohbet-giris").focus(); } }, o))));
    return;
  }
  kutu.replaceChildren(...S.sohbet.map((m, i) => {
    if (m.rol === "user") return h("div", { class: "ts-mesaj kullanici" }, m.metin);
    const ek = [];
    if (m.islem_sayisi !== undefined) ek.push(`${m.islem_sayisi} değişiklik`);
    if (m.sure_sn !== undefined) ek.push(sn(m.sure_sn));
    if (m.model) ek.push(m.model);
    return h("div", { class: "ts-mesaj asistan" + (m.geri ? " geri-alindi" : "") + (m.hata ? " hata" : "") },
      h("div", {}, m.metin),
      m.notlar && m.notlar.length ? h("ul", { class: "ts-notlar" }, ...m.notlar.map((n) => h("li", {}, n))) : null,
      h("div", { class: "ts-meta" }, ek.join(" · "),
        m._once && !m.geri ? h("button", { class: "kucuk ts-mesaj-geri", title: "Bu mesajdaki değişiklikleri geri al", onclick: () => geriAl(i) }, "↺") : null,
        m.geri ? h("span", {}, " · geri alındı") : null));
  }), bekliyor ? h("div", { class: "ts-mesaj asistan bekliyor" }, h("span", { class: "ts-nokta" }), " düşünüyor… ", h("span", { id: "ts-sayac" }, "0 sn")) : null);
  kutu.scrollTop = kutu.scrollHeight;
}

function geriAl(i) {
  const S = C.S;
  if (i === undefined) i = S.sohbet.map((m, k) => (m._once && !m.geri ? k : -1)).filter((k) => k >= 0).pop();
  if (i === undefined || i < 0) return bildir("Geri alınacak değişiklik yok", true);
  const m = S.sohbet[i];
  // sonraki (geri alınmamış) mesajlar bu sahnenin üstüne kurulmuştu: onlar da geri alınmış sayılır
  C.sahneYukle(m._once);
  for (let k = i; k < S.sohbet.length; k++) if (S.sohbet[k]._once) S.sohbet[k].geri = true;
  bildir("Değişiklik geri alındı");
  sohbetCiz();
}

async function sablon(id) {
  const S = C.S;
  try {
    const once = C.sahneJson();
    const r = await postJSON("/api/taslak/islemler", { sahne: once, islemler: [{ islem: "sablon", ad: id }] });
    C.islemleriUygula(r.islemler);
    S.sohbet.push({ rol: "assistant", metin: `"${id}" şablonu yüklendi.`, notlar: r.notlar, islem_sayisi: r.islemler.length, _once: once });
    sohbetCiz();
  } catch (e) { bildir(e.message, true); }
}

async function gonder() {
  const S = C.S;
  const giris = $("#ts-sohbet-giris");
  const metin = giris.value.trim();
  if (!metin || bekliyor) return;
  giris.value = "";
  S.sohbet.push({ rol: "user", metin });
  bekliyor = true; sohbetCiz();
  const btn = $("#ts-gonder"); btn.disabled = true;
  const t0 = Date.now();
  const sayac = setInterval(() => { const s = $("#ts-sayac"); if (s) s.textContent = `${Math.round((Date.now() - t0) / 1000)} sn`; }, 500);
  try {
    const once = C.sahneJson();
    let ekran = null;
    if ($("#ts-ekran")?.checked) { try { ekran = C.ekranGoruntusu(512); } catch (e) { console.warn(e); } }
    const [s, m] = ($("#ts-sohbet-model")?.value || "claude|sonnet").split("|");
    const r = await postJSON("/api/taslak/sohbet", {
      sahne: once, ekran, saglayici: s, model: m,
      mesajlar: S.sohbet.filter((x) => !x.hata).map((x) => ({ rol: x.rol, metin: x.metin })),
    });
    C.islemleriUygula(r.islemler);
    for (const [alan, deger, eski] of [["#ts-sahne", r.ozet_prompt, S.ozet], ["#ts-aksiyon", r.aksiyon_prompt || r.ozet_prompt, S.aksiyon || S.ozet]]) {
      const el = $(alan);   // kullanıcı elle yazmadıysa formdaki prompt'u güncel tut
      if (el && deger && (!el.value.trim() || el.value === eski)) el.value = deger;
    }
    if (r.ozet_prompt) S.ozet = r.ozet_prompt;
    if (r.aksiyon_prompt) S.aksiyon = r.aksiyon_prompt;
    S.sohbet.push({ rol: "assistant", metin: r.cevap, notlar: r.notlar, islem_sayisi: r.islemler.length, sure_sn: r.sure_sn,
      model: `${r.saglayici}${r.model ? " " + r.model : ""}`, _once: r.islemler.length ? once : null });
  } catch (e) {
    S.sohbet.push({ rol: "assistant", metin: "⚠ " + e.message, hata: true });
  } finally {
    clearInterval(sayac);
    bekliyor = false; btn.disabled = false;
    sohbetCiz(); giris.focus();
  }
}
