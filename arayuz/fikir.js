// Beyin fırtınası: brief → N fikir (metin modeli) → seçilen fikirler × M görsel (paralel işler)
(() => {
  const F = { sec: null, fikirler: [], idler: [], ks: null, ek: null, yt: null, kanal: [] };

  async function hazirla() {
    if (!F.sec) F.sec = await api("/api/yaratici/secenekler");
    await karakterleriGetir();
    if (!$("#fk-1").childElementCount) ciz1();
    ciz2();
  }
  const secim = (id, liste, deger) => h("select", { id }, ...liste.map((x) => h("option", { value: x.id ?? x, selected: (x.id ?? x) === deger || undefined }, x.ad ?? x)));

  function ciz1() {
    F.ks = karakterSecici({ coklu: true });
    F.ek = dosyaAlani({ coklu: true });
    const sayi = (id, v, min, max) => h("input", { id, type: "number", min, max, value: v });
    const modelSec = h("select", { id: "fk-model" }, ...F.sec.gorsel_modelleri.map((m) => h("option", { value: m.id, selected: m.id === (F.sec.gorsel_modelleri.some((x) => x.id === "codex") ? "codex" : "nano-banana-2") || undefined },
      m.ad + (m.fiyat && m.fiyat.birim === "images" ? ` · ${dolar(m.fiyat.birim_fiyat)}/görsel` : ""))));
    const yazisiz = h("input", { type: "checkbox", id: "fk-yazisiz" });
    $("#fk-1").replaceChildren(
      h("h3", {}, h("span", { class: "adim-no" }, "1"), "Brief"),
      h("details", { class: "yt-kutu", id: "fk-yt" }, h("summary", {}, "▶ YouTube videosundan başla"),
        h("div", { class: "ses-satir" }, h("input", { id: "fk-yt-url", placeholder: "https://youtu.be/..." }),
          h("button", { class: "kucuk", onclick: ytOku }, "Oku (ücretsiz)")),
        h("div", { id: "fk-yt-sonuc" })),
      h("label", {}, "Ne istiyorsun? (Türkçe yazabilirsin)", h("textarea", { id: "fk-brief", rows: 5,
        placeholder: "ör. 'Ehliyet sınavını ilk denemede geçmenin 5 sırrı' videosu için kapak; @Ayşe şaşkın, elinde ehliyet (@ yazınca kişiler çıkar)" })),
      h("div", { class: "yan-yana" },
        h("label", {}, "Tür", secim("fk-kategori", F.sec.kategoriler, "simple")),
        h("label", {}, "Oran", secim("fk-oran", F.sec.oranlar, "16:9"))),
      h("div", { class: "yan-yana" },
        h("label", {}, "Fikir sayısı", sayi("fk-sayi", 4, 1, 12)),
        h("label", {}, "Fikir başına görsel", sayi("fk-adet", 2, 1, 4))),
      h("label", {}, "Görsel modeli", modelSec),
      h("label", {}, "Kişiler (aynı kişinin fotoğrafları tek kişi sayılır)", F.ks),
      h("details", {}, h("summary", { class: "ipucu" }, "Ek referans görselleri (ürün, stil, sahne)"),
        F.ek, h("label", {}, "Bu görsellerin rolü", h("select", { id: "fk-rol" },
          h("option", { value: "stil" }, "Stil (eski kapaklar, renk/kompozisyon)"),
          h("option", { value: "nesne" }, "Nesne / ürün"), h("option", { value: "sahne" }, "Sahne / arka plan")))),
      h("label", {}, yazisiz, "Görselde yazı olmasın"),
      h("div", { id: "fk-toplam", class: "ipucu" }),
      h("button", { class: "ana-buton", onclick: fikirUret }, "Fikirleri yazdır (fiyatı gör)"),
    );
    etiketTamamla($("#fk-brief"), () => F.ks);
    for (const id of ["fk-sayi", "fk-adet", "fk-model"]) $("#" + id).addEventListener("input", toplamYaz);
    toplamYaz();
  }
  function toplamYaz() {
    const n = Number($("#fk-sayi").value) || 0, m = Number($("#fk-adet").value) || 0;
    const model = F.sec.gorsel_modelleri.find((x) => x.id === $("#fk-model").value);
    const birim = model && model.fiyat && model.fiyat.birim === "images" ? model.fiyat.birim_fiyat : null;
    $("#fk-toplam").textContent = `${n} fikir × ${m} görsel = ${n * m} görsel` + (birim ? ` · görseller ≈ ${dolar(n * m * birim)}` : "");
  }
  // ---------- YouTube ----------
  async function ytOku(ev) {
    const url = $("#fk-yt-url").value.trim();
    if (!url) return bildir("YouTube linkini yapıştır", true);
    ev.target.disabled = true;
    $("#fk-yt-sonuc").replaceChildren(h("div", { class: "bekliyor" }, "⏳ Video okunuyor (başlık, altyazı, kareler)…"));
    try { F.yt = await postJSON("/api/youtube/oku", { url }); ytCiz(); }
    catch (e) { $("#fk-yt-sonuc").replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
    ev.target.disabled = false;
  }
  function ytCiz() {
    const b = F.yt;
    const kanalKutu = h("input", { type: "checkbox", id: "fk-yt-kanal" }); kanalKutu.checked = F.kanal.length > 0;
    kanalKutu.onchange = async () => {
      if (!kanalKutu.checked) { F.kanal = []; return ytCiz(); }
      try { F.kanal = await postJSON("/api/youtube/kanal-kapaklari", { kanal_url: b.kanal_url, adet: 6 }); ytCiz(); }
      catch (e) { kanalKutu.checked = false; bildir(e.message, true); }
    };
    $("#fk-yt-sonuc").replaceChildren(
      h("div", { class: "yt-bilgi" }, b.kapak ? h("img", { src: b.kapak }) : null,
        h("div", {}, h("b", {}, b.baslik), h("div", { class: "ipucu" }, `${b.kanal} · ${Math.round((b.sure || 0) / 60)} dk · ${b.metin_uzunlugu ? b.metin_uzunlugu + " karakter konuşma metni" : "altyazı yok"}`))),
      b.uyari ? h("div", { class: "not" }, "⚠ " + b.uyari) : null,
      h("div", { class: "yt-kareler" }, ...(b.kareler || []).map((k) => h("img", { src: k }))),
      h("label", {}, "Notun (isteğe bağlı)", h("input", { id: "fk-yt-not", placeholder: "ör. kapakta Ayşe olsun, şaşkın ifade" })),
      h("label", {}, kanalKutu, "Kanalın son kapaklarını stil referansı olarak ekle (ücretsiz)"),
      F.kanal.length ? h("div", { class: "yt-kareler" }, ...F.kanal.map((k) => h("img", { src: k.kapak, title: k.baslik }))) : null,
      h("button", { class: "kucuk", onclick: ytBrief }, "Brief çıkar (metin modeli okur, fiyatı gör)"));
  }
  function ytBrief(ev) {
    teklifAl(ev.target, () => postJSON("/api/youtube/brief-teklif", { id: F.yt.id, karakterler: F.ks.deger(), notlar: $("#fk-yt-not").value }), async (r) => {
      $("#fk-brief").value = "⏳ Video analiz ediliyor…";
      const i = await isBekle(r.is_id);
      if (i.durum === "hata") { $("#fk-brief").value = ""; return bildir(i.hata, true); }
      try {
        const br = await api(`/api/youtube/brief/${r.is_id}`);
        $("#fk-brief").value = `${br.brief}\n\nBölüm: ${br.ozet}\nAna vaat: ${br.vaat}` + (br.kisiler?.length ? `\nKişiler: ${br.kisiler.join(", ")}` : "");
        $("#fk-kategori").value = "youtube_thumbnail"; $("#fk-oran").value = "16:9";
        bildir("Brief hazır — düzenleyip fikirleri yazdırabilirsin");
      } catch (e) { $("#fk-brief").value = ""; bildir(e.message, true); }
    });
  }

  const govde = () => ({
    kategori: $("#fk-kategori").value, oran: $("#fk-oran").value, karakterler: F.ks.deger(),
    referanslar: [...(F.ek.deger() || []).map((yol) => ({ yol, rol: $("#fk-rol").value })),
                  ...F.kanal.map((k) => ({ yol: k.kapak, rol: "stil" }))],
    yazisiz: $("#fk-yazisiz").checked, gorsel_modeli: $("#fk-model").value,
  });

  function fikirUret(ev) {
    const brief = $("#fk-brief").value.trim();
    if (!brief) return bildir("Önce brief yaz", true);
    teklifAl(ev.target, () => postJSON("/api/beyin/fikir-teklif", { brief, fikir_sayisi: Number($("#fk-sayi").value), ...govde() }), async (r) => {
      $("#fk-2").replaceChildren(h("div", { class: "bekliyor" }, "⏳ Fikirler yazılıyor…"));
      const i = await isBekle(r.is_id);
      if (i.durum === "hata") return $("#fk-2").replaceChildren(h("div", { class: "hata-metin" }, i.hata));
      try { F.fikirler = (await api(`/api/beyin/fikirler/${r.is_id}`)).fikirler.map((f) => ({ ...f, secili: true })); }
      catch (e) { return $("#fk-2").replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
      ciz2();
    });
  }

  function ciz2() {
    if (!F.fikirler.length) {
      $("#fk-2").replaceChildren(h("h3", {}, h("span", { class: "adim-no" }, "2"), "Fikirler"),
        h("p", { class: "ipucu" }, "Fikirler burada çıkacak. İstediğini düzeltebilir, istemediğini kaldırabilirsin."));
      return;
    }
    const kartlar = F.fikirler.map((f, n) => {
      const kutu = h("input", { type: "checkbox" }); kutu.checked = f.secili;
      kutu.onchange = () => { f.secili = kutu.checked; altYaz(); };
      const metin = h("textarea", { rows: 4, oninput: (e) => { f.prompt = e.target.value; } }); metin.value = f.prompt;
      return h("div", { class: "fikir-kart" + (f.secili ? "" : " soluk") },
        h("label", { class: "fikir-baslik" }, kutu, `${n + 1}. ${f.baslik}`), metin);
    });
    const alt = h("div", { class: "ipucu", id: "fk-alt" });
    $("#fk-2").replaceChildren(
      h("h3", {}, h("span", { class: "adim-no" }, "2"), `Fikirler (${F.fikirler.length})`),
      h("div", { class: "is-alt" },
        h("button", { class: "kucuk", onclick: () => { F.fikirler.forEach((f) => (f.secili = true)); ciz2(); } }, "Hepsini seç"),
        h("button", { class: "kucuk", onclick: () => { F.fikirler.forEach((f) => (f.secili = false)); ciz2(); } }, "Hiçbiri")),
      ...kartlar, alt,
      h("button", { class: "ana-buton", onclick: gorselUret }, "Seçili fikirlerden görsel üret (fiyatı gör)"));
    altYaz();
  }
  function altYaz() {
    const n = F.fikirler.filter((f) => f.secili).length, m = Number($("#fk-adet").value) || 1;
    $("#fk-alt") && ($("#fk-alt").textContent = `${n} fikir seçili × ${m} görsel = ${n * m} görsel`);
    $$("#fk-2 .fikir-kart").forEach((k, i) => k.classList.toggle("soluk", !F.fikirler[i].secili));
  }

  function gorselUret(ev) {
    const secili = F.fikirler.filter((f) => f.secili);
    if (!secili.length) return bildir("En az bir fikir seç", true);
    teklifAl(ev.target, () => postJSON("/api/beyin/gorsel-teklif", { fikirler: secili, adet: Number($("#fk-adet").value),
      baslik: ($("#fk-brief").value.trim().slice(0, 40) || "Beyin fırtınası"), ...govde() }), (r) => {
      F.idler = r.is_idler || [r.is_id];
      sonuclariIzle();
    });
  }

  async function sonuclariIzle() {
    const idler = F.idler;
    for (;;) {
      if (idler !== F.idler) return; // yeni bir üretim başladı
      const isler = (await api("/api/isler").catch(() => [])).filter((i) => idler.includes(i.id));
      isler.sort((a, b) => idler.indexOf(a.id) - idler.indexOf(b.id));
      $("#fk-sonuc").replaceChildren(...isler.map((i) => h("div", { class: "panel fikir-sonuc" },
        h("h3", {}, (i.ek && i.ek.fikir) || i.baslik, " ", h("span", { class: `durum ${i.durum}` }, DURUM_YAZI[i.durum] || i.durum)),
        i.hata ? h("div", { class: "hata-metin" }, i.hata) : null,
        h("div", { class: "aday-izgara" }, ...i.dosyalar.filter((d) => d.yol).map((d) => h("figure", { class: "medya-oge" },
          h("img", { src: d.yol, loading: "lazy", onclick: () => window.open(d.yol, "_blank"), style: "cursor:zoom-in" }),
          h("div", { class: "medya-dugmeler" },
            h("button", { class: "simge", title: "YouTube'da nasıl görünür?", onclick: () => ytOnizle(d.yol) }, "▶"),
            h("button", { class: "simge", title: "Alan seçip düzenle", onclick: () => duzenleAc(d.yol) }, "✏"),
            h("a", { class: "simge", href: d.yol, download: "", title: "İndir" }, "⬇"))))))));
      if (isler.length && isler.every((i) => ["tamamlandi", "hata"].includes(i.durum))) { ozetGuncelle(); return; }
      await new Promise((r) => setTimeout(r, 2500));
    }
  }

  // ---------- YouTube önizleme: kapağı ana sayfa ızgarasında göster ----------
  function ytOnizle(yol) {
    const sure = F.yt ? `${Math.floor(F.yt.sure / 60)}:${String(Math.round(F.yt.sure % 60)).padStart(2, "0")}` : "12:34";
    const baslik = F.yt ? F.yt.baslik : ($("#fk-brief").value.split("\n")[0] || "Video başlığı").slice(0, 90);
    const kanal = F.yt ? F.yt.kanal : "Kanalın";
    const kart = (kapak, bas, vurgu) => h("div", { class: "yt-kart" + (vurgu ? " yt-vurgu" : "") },
      h("div", { class: "yt-kapak" }, h("img", { src: kapak }), h("span", { class: "yt-sure" }, sure)),
      h("div", { class: "yt-alt" }, h("div", { class: "yt-avatar" }, kanal[0] || "K"),
        h("div", {}, h("div", { class: "yt-baslik" }, bas), h("div", { class: "yt-kanal" }, `${kanal} · 1 B görüntüleme · 1 saat önce`))));
    const digerleri = (F.kanal.length ? F.kanal : []).slice(0, 5).map((k) => kart(k.kapak, k.baslik));
    const perde = h("div", { class: "perde yt-perde", onclick: (e) => { if (e.target === perde) perde.remove(); } },
      h("div", { class: "yt-sayfa" },
        h("div", { class: "yt-ust" }, h("b", {}, "▶ YouTube önizleme"), h("span", { class: "ipucu" }, " — küçük boyutta okunuyor mu? Süre etiketi bir şeyi kapatıyor mu?"),
          h("button", { class: "kucuk", style: "margin-left:auto", onclick: () => perde.remove() }, "Kapat ✕")),
        h("div", { class: "yt-izgara" }, kart(yol, baslik, true), ...digerleri),
        h("div", { class: "yt-kucuk" }, h("span", { class: "ipucu" }, "Telefonda öneri listesi boyutu (168×94):"), kart(yol, baslik, true))));
    document.body.append(perde);
  }
  window.ytOnizle = ytOnizle;

  window.sekme_fikir = () => hazirla().catch((e) => bildir(e.message, true));
})();
