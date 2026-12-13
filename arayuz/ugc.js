// 3. aşama: UGC stüdyosu
(() => {
  const U = { sec: null, kare: null, kareler: [], sesler: null, ses_yolu: "elevenlabs", model: "kling-avatar" };
  let karakterSec, urunAlan, refAlan;

  async function hazirla() {
    if (!U.sec) U.sec = await api("/api/ugc/secenekler");
    await karakterleriGetir();
    if (!U.sec.elevenlabs) U.ses_yolu = "model";
    if (!$("#ugc-1").childElementCount) ciz1();
    ciz2(); ciz3(); ciz4();
  }

  const secim = (id, liste, deger) => h("select", { id }, ...liste.map((x) => h("option", { value: x.id, selected: x.id === deger || undefined }, x.ad)));

  function ciz1() {
    karakterSec = karakterSecici({ coklu: false });
    urunAlan = dosyaAlani({});
    $("#ugc-1").replaceChildren(
      h("h3", {}, h("span", { class: "adim-no" }, "1"), "Bilgiler"),
      h("label", {}, "Karakter", karakterSec),
      h("label", {}, "Ürün fotoğrafı (isteğe bağlı)", urunAlan),
      h("label", {}, "Ürün adı", h("input", { id: "ugc-urun-adi", placeholder: "ör. Lumi C vitamini serumu" })),
      h("label", {}, "Ne işe yarıyor / öne çıkan özellik", h("textarea", { id: "ugc-urun-acik", rows: 2, placeholder: "ör. 3 günde cildi aydınlatıyor, yapış yapış değil" })),
      h("label", {}, "Konu / açı / hedef kitle (isteğe bağlı)", h("textarea", { id: "ugc-konu", rows: 2,
        placeholder: "ör. sabah rutini; 25–35 yaş çalışan kadınlar; 'pahalı serumlara gerek yok' açısı" })),
      refAlan = referansAlani(),
      h("div", { class: "yan-yana" },
        h("label", {}, "Şablon", secim("ugc-sablon", U.sec.sablonlar, "inceleme")),
        h("label", {}, "Dil", secim("ugc-dil", U.sec.diller, "tr"))),
      h("label", {}, "Ortam", h("input", { id: "ugc-ortam", value: "a cozy, bright apartment living room" })),
    );
  }

  function ciz2() {
    const sure = h("input", { id: "ugc-sure", type: "number", min: 4, max: 40, value: 12 });
    $("#ugc-2").replaceChildren(
      h("h3", {}, h("span", { class: "adim-no" }, "2"), "Senaryo"),
      h("div", { class: "yan-yana" }, h("label", {}, "Hedef süre (sn)", sure),
        h("label", {}, "Ton", h("input", { id: "ugc-ton", value: "samimi ve heyecanlı" }))),
      h("div", { class: "is-alt", style: "margin-bottom:10px" },
        h("button", { class: "kucuk", onclick: sablondan }, "Şablondan doldur (ücretsiz)"),
        h("button", { class: "kucuk", id: "ugc-ai", onclick: aiIle }, "AI ile yaz (konu + ürün + görseller)")),
      h("label", {}, "Söylenecek metin", h("textarea", { id: "ugc-senaryo", rows: 6, oninput: sureYaz })),
      h("div", { id: "ugc-sure-bilgi", class: "ipucu" }),
      h("div", { id: "ugc-senaryo-durum" }),
    );
  }
  function sureYaz() {
    const n = $("#ugc-senaryo").value.trim().length;
    $("#ugc-sure-bilgi").textContent = n ? `${n} karakter · ~${Math.max(2, Math.round(n / 14))} sn konuşma` : "";
  }
  const senaryoGovde = () => ({
    sablon: $("#ugc-sablon").value, dil: $("#ugc-dil").value, urun_adi: $("#ugc-urun-adi").value,
    urun_aciklama: $("#ugc-urun-acik").value, sure_hedef: Number($("#ugc-sure").value) || 12, ton: $("#ugc-ton").value,
    konu: $("#ugc-konu").value, urun_gorseli: urunAlan.deger() || null, karakter_id: karakterSec.deger() || null,
    referanslar: refAlan ? refAlan.deger() : [],
  });
  async function sablondan() {
    try { const r = await postJSON("/api/ugc/senaryo-sablon", senaryoGovde()); $("#ugc-senaryo").value = r.senaryo; sureYaz(); }
    catch (e) { bildir(e.message, true); }
  }
  function aiIle(ev) {
    teklifAl(ev.target, () => postJSON("/api/ugc/senaryo-teklif", senaryoGovde()), async (r) => {
      $("#ugc-senaryo-durum").replaceChildren(h("div", { class: "bekliyor" }, "⏳ Senaryo yazılıyor…"));
      const i = await isBekle(r.is_id);
      if (i.durum === "hata") { $("#ugc-senaryo-durum").replaceChildren(h("div", { class: "hata-metin" }, i.hata)); return; }
      const m = i.dosyalar.find((d) => d.metin);
      $("#ugc-senaryo").value = (m ? m.metin : "").trim().replace(/^"|"$/g, "");
      $("#ugc-senaryo-durum").replaceChildren(); sureYaz();
    });
  }

  function ciz3() {
    const adet = h("select", { id: "ugc-adet" }, h("option", { value: 1 }, "1"), h("option", { value: 2, selected: true }, "2"), h("option", { value: 4 }, "4"));
    const model = h("select", { id: "ugc-kare-model" },
      h("option", { value: "fal-ai/nano-banana/edit" }, "Nano Banana (ucuz)"),
      h("option", { value: "bytedance/seedream/v5.5/edit" }, "Seedream 5.5"),
      h("option", { value: "fal-ai/nano-banana-pro/edit" }, "Nano Banana Pro (kaliteli)"));
    const kendi = dosyaAlani({ degisince: (v) => { if (v) { U.kare = v; U.kareler = [v]; adaylariCiz(); } } });
    $("#ugc-3").replaceChildren(
      h("h3", {}, h("span", { class: "adim-no" }, "3"), "Anahtar kare"),
      h("p", { class: "ipucu" }, "Videonun ilk karesi. Yüz net ve ürün görünür olmalı. Birkaç aday üretip en iyisini seç."),
      h("div", { class: "yan-yana" }, h("label", {}, "Aday sayısı", adet), h("label", {}, "Model", model)),
      h("button", { class: "ana-buton", onclick: kareUret }, "Fiyatı gör ve kare üret"),
      h("details", { style: "margin-top:10px" }, h("summary", { class: "ipucu" }, "…ya da kendi görselimi kullanayım"), kendi),
      h("div", { id: "ugc-adaylar" }),
    );
    adaylariCiz();
  }
  function kareUret(ev) {
    const kid = karakterSec.deger();
    if (!kid) return bildir("1. adımda karakter seç", true);
    teklifAl(ev.target, () => postJSON("/api/ugc/kare-teklif", {
      karakter_id: kid, urun: urunAlan.deger(), sablon: $("#ugc-sablon").value, ortam: $("#ugc-ortam").value,
      adet: Number($("#ugc-adet").value), endpoint: $("#ugc-kare-model").value,
    }), async (r) => {
      $("#ugc-adaylar").replaceChildren(h("div", { class: "bekliyor" }, "⏳ Kareler üretiliyor…"));
      const i = await isBekle(r.is_id);
      if (i.durum === "hata") { $("#ugc-adaylar").replaceChildren(h("div", { class: "hata-metin" }, i.hata)); return; }
      U.kareler = i.dosyalar.filter((d) => (d.tip || "").startsWith("image")).map((d) => d.yol);
      U.kare = U.kareler[0] || null; adaylariCiz();
    });
  }
  function adaylariCiz() {
    if (!U.kareler.length) return;
    $("#ugc-adaylar").replaceChildren(
      h("p", { class: "ipucu", style: "margin-top:10px" }, "Kullanılacak kareye tıkla:"),
      h("div", { class: "aday-izgara" }, ...U.kareler.map((y) => h("img", { src: y, class: y === U.kare ? "secili" : "", onclick: () => { U.kare = y; adaylariCiz(); } }))));
  }

  function ciz4() {
    const yol = [["elevenlabs", "ElevenLabs + konuşan avatar", "Sesi ElevenLabs üretir, avatar modeli dudakları eşler. Uzun metin, tutarlı ses."],
                 ["model", "Modelin kendi sesi (Veo)", "Tek adım; ses ve görüntü birlikte üretilir. En fazla 8 sn."]];
    const modeller = U.ses_yolu === "model" ? U.sec.veo_modelleri : U.sec.avatar_modelleri;
    if (!modeller.find((m) => m.id === U.model)) U.model = modeller[0].id;
    const fyz = (m) => m.fiyat && m.fiyat.birim === "seconds" ? ` · ${dolar(m.fiyat.birim_fiyat)}/sn` : "";
    $("#ugc-4").replaceChildren(
      h("h3", {}, h("span", { class: "adim-no" }, "4"), "Ses ve video"),
      ...yol.map(([id, ad, acik]) => h("div", {
        class: "secenek-kart" + (U.ses_yolu === id ? " secili" : "") + (id === "elevenlabs" && !U.sec.elevenlabs ? " pasif" : ""),
        onclick: () => { if (id === "elevenlabs" && !U.sec.elevenlabs) return; U.ses_yolu = id; ciz4(); },
      }, h("b", {}, ad), h("small", {}, acik))),
      h("label", { style: "margin-top:10px" }, "Model", h("select", { id: "ugc-model", onchange: (e) => { U.model = e.target.value; } },
        ...modeller.map((m) => h("option", { value: m.id, selected: m.id === U.model || undefined }, m.ad + fyz(m))))),
      U.ses_yolu === "elevenlabs" ? sesAlani() : null,
      h("button", { class: "ana-buton", onclick: videoUret }, "Fiyatı gör ve videoyu üret"),
    );
    if (U.ses_yolu === "elevenlabs" && !U.sesler) sesleriYukle();
  }
  function sesAlani() {
    const kutu = h("div", { id: "ugc-ses-kutu" }, h("div", { class: "ipucu" }, "Sesler yükleniyor…"));
    if (U.sesler) setTimeout(sesleriCiz, 0);
    return kutu;
  }
  async function sesleriYukle() {
    try { U.sesler = await api("/api/ugc/sesler"); sesleriCiz(); }
    catch (e) { $("#ugc-ses-kutu") && $("#ugc-ses-kutu").replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
  }
  function sesleriCiz() {
    const k = $("#ugc-ses-kutu"); if (!k) return;
    const ses = h("select", { id: "ugc-ses" }, ...U.sesler.sesler.map((v) => h("option", { value: v.id },
      `${v.ad}${v.cinsiyet ? " · " + v.cinsiyet : ""}${v.dil ? " · " + v.dil : v.aksan ? " · " + v.aksan : ""}`)));
    const oynat = h("button", { class: "kucuk", type: "button", onclick: () => {
      const v = U.sesler.sesler.find((x) => x.id === ses.value);
      if (v && v.onizleme) new Audio(v.onizleme).play(); else bildir("Bu sesin önizlemesi yok");
    } }, "▶ Dinle");
    const kredi = U.sesler.kredi ? h("div", { class: "ipucu" }, `ElevenLabs kalan kredi: ${U.sesler.kredi.kalan.toLocaleString("tr")}`) : null;
    k.replaceChildren(
      h("label", {}, "Ses", h("div", { class: "ses-satir" }, ses, oynat)),
      h("label", {}, "Ses modeli", secim("ugc-ses-modeli", U.sec.ses_modelleri, "eleven_multilingual_v2")),
      kredi);
  }
  function videoUret(ev) {
    if (!U.kare) return bildir("3. adımda bir anahtar kare seç", true);
    const senaryo = $("#ugc-senaryo").value.trim();
    if (!senaryo) return bildir("2. adımda senaryoyu yaz", true);
    teklifAl(ev.target, () => postJSON("/api/ugc/video-teklif", {
      kare: U.kare, senaryo, dil: $("#ugc-dil").value, sablon: $("#ugc-sablon").value,
      ses_yolu: U.ses_yolu, model: $("#ugc-model").value,
      ses_id: $("#ugc-ses") ? $("#ugc-ses").value : null,
      ses_modeli: $("#ugc-ses-modeli") ? $("#ugc-ses-modeli").value : "eleven_multilingual_v2",
    }));
  }

  window.sekme_ugc = () => hazirla().catch((e) => bildir(e.message, true));
})();
