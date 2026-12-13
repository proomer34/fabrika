// 2. aşama: videoda karakter değiştirme
(() => {
  const DG = { analiz: null, kisi: null, mod: "tum", model: "wan", modeller: [], karakterSec: null };
  const videoAlan = dosyaAlani({ kabul: "video/*" });
  $("#dg-video-alan").append(videoAlan);

  $("#dg-analiz").addEventListener("click", async (ev) => {
    const video = videoAlan.deger();
    if (!video) return bildir("Önce bir video seç", true);
    ev.target.disabled = true; ev.target.textContent = "Analiz ediliyor…";
    try {
      DG.analiz = await postJSON("/api/degistir/analiz", { video });
      DG.kisi = DG.analiz.kisiler.length ? 0 : null;
      if (!DG.modeller.length) DG.modeller = await api("/api/degistir/modeller");
      // çok kişi varsa Recast öner
      DG.model = DG.analiz.kisiler.length > 1 ? "recast" : "wan";
      analizCiz(); await ayarlarCiz();
    } catch (e) { bildir(e.message, true); }
    ev.target.disabled = false; ev.target.textContent = "Videoyu analiz et (ücretsiz)";
  });

  function analizCiz() {
    const a = DG.analiz;
    const kutu = h("div", { class: "kare-kutu" }, h("img", { src: a.secili_kare }));
    a.kisiler.forEach((k) => {
      const b = k.kutu;
      kutu.append(h("div", {
        class: "kisi-kutu" + (DG.kisi === k.no ? " secili" : ""),
        style: `left:${b.x * 100}%;top:${b.y * 100}%;width:${b.w * 100}%;height:${b.h * 100}%`,
        onclick: () => { DG.kisi = k.no; analizCiz(); hedefGuncelle(); },
      }, h("span", {}, String(k.no + 1))));
    });
    $("#dg-analiz-sonuc").replaceChildren(
      h("p", { class: "ipucu", style: "margin-top:10px" },
        `${a.sure} sn · ${a.genislik}×${a.yukseklik} · ${a.ses_var ? "sesli" : "sessiz"} · `,
        a.kisiler.length ? `${a.kisiler.length} kişi bulundu — değiştirilecek kişiye tıkla` : "kişi bulunamadı"),
      kutu,
      a.kisiler.length ? h("div", { class: "kisi-kartlar" }, ...a.kisiler.map((k) => h("div", {
        class: "kisi-kart" + (DG.kisi === k.no ? " secili" : ""),
        onclick: () => { DG.kisi = k.no; analizCiz(); hedefGuncelle(); },
      }, k.kesit ? h("img", { src: k.kesit }) : null, `${k.no + 1}. ${k.konum_tr}`))) : null,
      ...a.uyarilar.map((u) => h("div", { class: "uyari" }, "⚠ " + u)),
    );
  }

  function hedefGuncelle() {
    const a = DG.analiz, inp = $("#dg-hedef");
    if (!inp || inp.dataset.elle === "1") return;
    inp.value = DG.kisi !== null && a.kisiler[DG.kisi] ? a.kisiler[DG.kisi].konum_en : "the main person";
  }

  async function ayarlarCiz() {
    await karakterleriGetir();
    const a = DG.analiz;
    DG.karakterSec = karakterSecici({ coklu: false });
    const bas = h("input", { type: "number", min: 0, max: a.sure, step: "0.1", value: 0, id: "dg-bas" });
    const son = h("input", { type: "number", min: 0, max: a.sure, step: "0.1", value: Math.min(a.sure, 30), id: "dg-son" });
    const sesKoru = h("input", { type: "checkbox", id: "dg-ses" }); sesKoru.checked = true;
    const hedef = h("input", { id: "dg-hedef", placeholder: "ör. the man in the red shirt" });
    hedef.addEventListener("input", () => { hedef.dataset.elle = "1"; });
    const modKutu = h("div", { id: "dg-mod" }), modelKutu = h("div", { id: "dg-model" });
    $("#dg-ayarlar").replaceChildren(
      h("h3", {}, "2. Ayarlar"),
      h("label", {}, "Kime dönüşsün? (karakter)", DG.karakterSec),
      h("label", {}, "Ne değişsin?", modKutu),
      h("label", {}, "Model", modelKutu),
      h("div", { class: "yan-yana" }, h("label", {}, "Başlangıç (sn)", bas), h("label", {}, "Bitiş (sn)", son)),
      h("label", { title: "Modelin doğru kişiyi seçmesine yardım eder. İngilizce yazmak en iyisi." },
        "Hedef kişi tarifi (prompt'a girer)", hedef),
      h("label", {}, sesKoru, "Orijinal sesi koru"),
      h("button", { class: "ana-buton", onclick: teklifIste }, "Fiyatı gör ve üret"),
    );
    secenekleriCiz(); hedefGuncelle();
  }

  function secenekleriCiz() {
    const modlar = [["tum", "Tüm karakter", "Yüz, saç, vücut ve kıyafet değişir; hareket ve kamera aynı kalır."],
                    ["yuz", "Sadece yüz", "Kişinin kıyafeti ve vücudu kalır, sadece yüzü değişir (Recast ile)."]];
    $("#dg-mod").replaceChildren(...modlar.map(([id, ad, acik]) => h("div", {
      class: "secenek-kart" + (DG.mod === id ? " secili" : ""),
      onclick: () => { DG.mod = id; if (id === "yuz") DG.model = "recast"; secenekleriCiz(); },
    }, h("b", {}, ad), h("small", {}, acik))));
    $("#dg-model").replaceChildren(...DG.modeller.map((m) => {
      const uygun = m.modlar.includes(DG.mod);
      const f = m.fiyat ? (m.fiyat.birim === "seconds" ? `${dolar(m.fiyat.birim_fiyat)}/sn` : "değişken fiyat") : "";
      return h("div", {
        class: "secenek-kart" + (DG.model === m.id ? " secili" : "") + (uygun ? "" : " pasif"),
        onclick: () => { if (uygun) { DG.model = m.id; secenekleriCiz(); } },
      }, h("b", {}, `${m.ad} · ${f}`), h("small", {}, `${m.aciklama} (${m.min}–${m.max} sn)`));
    }));
  }

  async function teklifIste(ev) {
    const kid = DG.karakterSec.deger();
    if (!kid) return bildir("Bir karakter seç", true);
    const a = DG.analiz;
    teklifAl(ev.target, () => postJSON("/api/degistir/teklif", {
      video: a.video, karakter_id: kid, mod: DG.mod, model: DG.model,
      bas: Number($("#dg-bas").value) || 0, son: Number($("#dg-son").value) || a.sure,
      kisi_no: DG.kisi, kisi_sayisi: a.kisiler.length,
      hedef_aciklama: $("#dg-hedef").value, ses_koru: $("#dg-ses").checked,
    }));
  }

  window.sekme_degistir = () => { if (DG.analiz) ayarlarCiz(); };
})();
