// Dönüştür: video→video (Genjutsu mantığı) — hareket aktar / nesne değiştir / stil / otomatik
(() => {
  const DN = {
    sec: null, mod: "hareket", video: null, bilgi: null, bas: 0, son: 0, model: null, tablo: [], tabloSure: null,
    ks: null, ref: null, stil: null, hedef: { kare: null, katmanlar: [], aciklama: "" }, arac: "dikdortgen",
    kalite: "720p", ses: true, sablon: "", kaynakSekme: "yukle", oneri: null, sonIs: null, kisiler: [],
  };
  const SABLON = {
    hareket: (et) => `${et || "@Kişi"} videodaki kişinin yerine geçsin; hareketi, kamerayı ve zamanlamayı birebir koru; diğer her şey aynı kalsın.`,
    nesne: (et) => `Kırmızı çerçeveyle işaretlenen hedefi ${et || "referanstaki ürün"} ile değiştir; kişiler, arka plan, ışık, kamera ve hareket aynı kalsın.`,
    stil: () => "Videoyu seçili stile çevir; hareket, kompozisyon ve zamanlama aynı kalsın.",
    otomatik: () => "",
  };
  const IPUCLARI = [
    "Önce 480p / 720p ve tablodaki en ucuz modelle dene; beğenince sonuçta ⬆ ile yüksek kalitede yeniden üret ya da 🔍 Büyüt.",
    "Neyin değişip neyin AYNI kalacağını açıkça yaz (hareket, kamera, arka plan, diğer kişiler).",
    "Tam vücut değişimi için karakterin tam boy fotoğrafını kullan.",
  ];
  let tabloZaman = null;

  // ---------- Kurulum ----------
  async function hazirla() {
    if (!DN.sec) DN.sec = await api("/api/donustur/secenekler");
    await karakterleriGetir();
    if (!$("#dn-kok").childElementCount) iskelet();
  }
  function iskelet() {
    DN.ks = karakterSecici({ coklu: true });
    DN.ref = referansAlani();
    const degisti = () => setTimeout(() => { kapasiteYaz(); tabloYenile(); }, 50);
    DN.ks.addEventListener("click", degisti);
    DN.ref.addEventListener("click", degisti);
    DN.ref.addEventListener("change", degisti);
    $("#dn-kok").replaceChildren(
      h("div", { class: "dn-modlar", id: "dn-modlar" }),
      h("div", { class: "dn-duzen" },
        h("div", {},
          h("div", { class: "panel", id: "dn-kaynak" }),
          h("div", { class: "panel", id: "dn-ayar" })),
        h("div", {},
          h("div", { class: "panel", id: "dn-prompt-panel" }),
          h("div", { class: "panel", id: "dn-model-panel" }),
          h("div", { id: "dn-sonuc" }))),
    );
    modlariCiz(); kaynakCiz(); ayarCiz(); promptCiz(); modelPanelCiz();
  }

  // ---------- Mod seçici ----------
  function modlariCiz() {
    $("#dn-modlar").replaceChildren(...DN.sec.modlar.map((m) => h("div", {
      class: "dn-mod" + (DN.mod === m.id ? " secili" : ""), "data-mod": m.id,
      onclick: () => modSecDn(m.id),
    }, h("span", { class: "dn-mod-simge" }, m.simge), h("b", {}, m.ad), h("small", {}, m.aciklama))));
  }
  function modSecDn(mod) {
    const eskiSablon = DN.sablon;
    DN.mod = mod;
    modlariCiz(); ayarCiz();
    const p = $("#dn-prompt");
    if (p && (!p.value.trim() || p.value === eskiSablon)) sablonDoldur();
    DN.model = null;
    tabloYenile();
  }

  // ---------- 1. Kaynak video ----------
  function kaynakCiz() {
    const sekmeler = [["yukle", "⬆ Yükle"], ["galeri", "🖼 Galeriden"], ["link", "🔗 Link"], ["hareket", "🕺 Hareketlerim"]];
    const alan = h("div", { id: "dn-kaynak-alan" });
    $("#dn-kaynak").replaceChildren(
      h("h3", {}, h("span", { class: "adim-no" }, "1"), "Kaynak video"),
      h("div", { class: "sekme-ici" }, ...sekmeler.map(([id, ad]) => h("button", {
        class: DN.kaynakSekme === id ? "aktif" : "", "data-kaynak": id,
        onclick: () => { DN.kaynakSekme = id; kaynakCiz(); } }, ad))),
      alan,
      h("div", { id: "dn-oynatici" }),
    );
    if (DN.kaynakSekme === "yukle") {
      alan.append(dosyaAlani({ kabul: "video/*", degisince: (v) => { if (v) kaynakSec(v); } }),
        h("p", { class: "ipucu" }, "4–30 sn'lik bir klip seç (uzunsa aşağıda kırp). Kırpma yerelde ve ücretsiz."));
    } else if (DN.kaynakSekme === "galeri") {
      alan.append(h("div", { class: "ipucu" }, "Yükleniyor…"));
      api("/api/isler?tur=video&limit=40").then((isler) => {
        const vids = isler.flatMap((i) => i.dosyalar.filter((d) => d.yol && /^video|\.(mp4|mov|webm)$/i.test(d.tip || d.yol)).map((d) => ({ d, i })));
        alan.replaceChildren(vids.length ? h("div", { class: "dn-izgara" }, ...vids.slice(0, 40).map(({ d, i }) => h("div", {
          class: "dn-galeri-oge" + (DN.video === d.yol ? " secili" : ""), title: i.baslik || "",
          onclick: () => kaynakSec(d.yol) },
          h("video", { src: d.yol + "#t=0.5", preload: "metadata", muted: true }),
          h("small", {}, (i.baslik || i.endpoint || "").slice(0, 34)))))
          : h("p", { class: "ipucu" }, "Galeride henüz video yok."));
      }).catch((e) => alan.replaceChildren(h("div", { class: "hata-metin" }, e.message)));
    } else if (DN.kaynakSekme === "link") {
      const url = h("input", { id: "dn-link", placeholder: "https://… (YouTube, Instagram, TikTok, X, doğrudan .mp4)" });
      alan.append(h("div", { class: "ses-satir" }, url, h("button", { class: "kucuk", onclick: async (ev) => {
        if (!url.value.trim()) return bildir("Linki yapıştır", true);
        ev.target.disabled = true; ev.target.textContent = "İndiriliyor…";
        try { const b = await postJSON("/api/donustur/link", { url: url.value.trim() }); await kaynakSec(b.video, b); }
        catch (e) { bildir(e.message, true); }
        ev.target.disabled = false; ev.target.textContent = "İndir (ücretsiz)";
      } }, "İndir (ücretsiz)")),
      h("p", { class: "ipucu" }, "yt-dlp ile yerele indirilir. Yalnızca kullanma hakkın olan videoları kullan."));
    } else {
      hareketleriCiz(alan);
    }
    oynaticiCiz();
  }
  async function hareketleriCiz(alan) {
    let liste = [];
    try { liste = await api("/api/donustur/hareketler"); } catch (e) { return alan.replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
    alan.replaceChildren(liste.length ? h("div", { class: "dn-izgara" }, ...liste.map((x) => h("div", { class: "dn-galeri-oge" + (DN.video === x.video ? " secili" : "") },
      h("img", { src: x.kapak, onclick: () => kaynakSec(x.video) }),
      h("small", {}, `${x.ad} · ${x.sure} sn`),
      h("div", { class: "is-alt" },
        h("button", { class: "kucuk", onclick: () => kaynakSec(x.video) }, "Kullan"),
        h("button", { class: "kucuk tehlike", title: "Sil", onclick: async () => {
          if (!confirmSil(x.ad)) return;
          try { await api(`/api/donustur/hareketler/${x.id}`, { method: "DELETE" }); bildir("Hareket silindi"); hareketleriCiz(alan); }
          catch (e) { bildir(e.message, true); }
        } }, "🗑")))))
      : h("p", { class: "ipucu" }, "Henüz kayıtlı hareket yok. Beğendiğin bir kaynak klibi seçince \"💾 Hareketlerime kaydet\" ile buraya ekle."));
  }
  async function kaynakSec(yol, bilgi = null) {
    try {
      DN.bilgi = bilgi || await postJSON("/api/donustur/bilgi", { video: yol });
      DN.video = yol; DN.bas = 0; DN.son = Math.min(DN.bilgi.sure, DN.sec.en_fazla);
      DN.hedef = { kare: null, katmanlar: [], aciklama: DN.hedef.aciklama }; DN.kisiler = [];
      oynaticiCiz(); ayarCiz(); tabloYenile();
      if (DN.kaynakSekme === "galeri" || DN.kaynakSekme === "hareket")
        $$("#dn-kaynak-alan .dn-galeri-oge").forEach((x) => x.classList.toggle("secili", !!x.querySelector(`[src^="${yol}"]`)));
    } catch (e) { bildir(e.message, true); }
  }
  function oynaticiCiz() {
    const kutu = $("#dn-oynatici");
    if (!kutu) return;
    if (!DN.bilgi) return kutu.replaceChildren();
    const b = DN.bilgi;
    const vid = h("video", { id: "dn-video", src: DN.video, controls: true, playsinline: true, preload: "metadata" });
    vid.muted = true;
    vid.addEventListener("timeupdate", () => { if (vid.currentTime > DN.son + 0.05 || vid.currentTime < DN.bas - 0.3) vid.currentTime = DN.bas; });
    const adim = 0.1, max = b.sure;
    const basR = h("input", { type: "range", min: 0, max, step: adim, value: DN.bas, id: "dn-bas-r" });
    const sonR = h("input", { type: "range", min: 0, max, step: adim, value: DN.son, id: "dn-son-r" });
    const basN = h("input", { type: "number", min: 0, max, step: adim, value: DN.bas, id: "dn-bas" });
    const sonN = h("input", { type: "number", min: 0, max, step: adim, value: DN.son, id: "dn-son" });
    const yaz = () => {
      const s = Math.round((DN.son - DN.bas) * 10) / 10;
      const ok = s >= DN.sec.en_az && s <= DN.sec.en_fazla;
      $("#dn-sure").className = "dn-sure " + (ok ? "iyi" : "kotu");
      $("#dn-sure").textContent = ok ? `Seçili: ${s} sn ✓` : s < DN.sec.en_az ? `Seçili: ${s} sn — en az ${DN.sec.en_az} sn olmalı` : `Seçili: ${s} sn — en fazla ${DN.sec.en_fazla} sn, kırp`;
    };
    const ayarla = (kim, v) => {
      v = Math.max(0, Math.min(max, Number(v) || 0));
      if (kim === "bas") { DN.bas = Math.min(v, DN.son - 0.5); basR.value = basN.value = DN.bas; vid.currentTime = DN.bas; }
      else { DN.son = Math.max(v, DN.bas + 0.5); sonR.value = sonN.value = DN.son; vid.currentTime = Math.max(DN.bas, DN.son - 1); }
      yaz(); tabloYenile(); if (DN.hedef.kare) { DN.hedef = { kare: null, katmanlar: [], aciklama: DN.hedef.aciklama }; ayarCiz(); }
    };
    basR.oninput = () => ayarla("bas", basR.value); sonR.oninput = () => ayarla("son", sonR.value);
    basN.onchange = () => ayarla("bas", basN.value); sonN.onchange = () => ayarla("son", sonN.value);
    const kaydetAd = h("input", { id: "dn-hareket-ad", placeholder: "Hareketin adı (ör. Dans 1)" });
    kutu.replaceChildren(
      vid,
      h("p", { class: "ipucu" }, `${b.sure} sn · ${b.genislik}×${b.yukseklik} · ${b.ses_var ? "sesli" : "sessiz"}`),
      ...(b.uyarilar || []).map((u) => h("div", { class: "uyari" }, "⚠ " + u)),
      h("div", { class: "dn-kirp" },
        h("label", {}, "Başlangıç (sn)", basN, basR),
        h("label", {}, "Bitiş (sn)", sonN, sonR)),
      h("div", { id: "dn-sure", class: "dn-sure" }),
      h("details", { class: "dn-hareket-kaydet" }, h("summary", { class: "ipucu" }, "💾 Hareketlerime kaydet"),
        h("div", { class: "ses-satir" }, kaydetAd, h("button", { class: "kucuk", onclick: async () => {
          if (!kaydetAd.value.trim()) return bildir("Harekete bir ad ver", true);
          try {
            await postJSON("/api/donustur/hareketler", { ad: kaydetAd.value.trim(), video: DN.video, bas: DN.bas, son: DN.son });
            kaydetAd.value = ""; bildir("Hareket kütüphanene kaydedildi");
            if (DN.kaynakSekme === "hareket") hareketleriCiz($("#dn-kaynak-alan"));
          } catch (e) { bildir(e.message, true); }
        } }, "Kaydet"))),
    );
    yaz();
  }

  // ---------- 2. Mod ayarları: referans / hedef / stil / otomatik ----------
  function ayarCiz() {
    const p = $("#dn-ayar");
    const bolumler = [h("h3", {}, h("span", { class: "adim-no" }, "2"), DN.mod === "stil" ? "Stil" : DN.mod === "otomatik" ? "Ne istiyorsun?" : "Referanslar")];
    if (DN.mod === "otomatik") bolumler.push(otomatikCiz());
    if (DN.mod === "stil") bolumler.push(stilCiz());
    if (DN.mod !== "stil") bolumler.push(
      h("label", {}, "Kişiler (prompt'ta @Ad yazınca da seçilir · aynı kişinin fotoğrafları tek kişi sayılır)", DN.ks),
      DN.ref);
    else bolumler.push(h("details", { class: "ref-kutu" }, h("summary", { class: "ipucu" }, "Kişi / stil referansı da ekle (referans alan modellerde)"),
      h("label", {}, "Kişiler", DN.ks), DN.ref));
    bolumler.push(h("div", { id: "dn-kapasite", class: "ipucu" }));
    if (DN.mod === "nesne") bolumler.push(hedefPaneli());
    p.replaceChildren(...bolumler);
    if (DN.mod === "nesne" && DN.hedef.kare) hedefSahneCiz();
    kapasiteYaz();
  }
  function kapasiteYaz() {
    const el = $("#dn-kapasite");
    if (!el) return;
    const m = (DN.tablo || []).find((x) => x.id === DN.model) || (DN.sec.modeller.find((x) => x.id === DN.model));
    const kisi = DN.ks ? DN.ks.deger().length : 0, ek = DN.ref ? DN.ref.deger().length : 0;
    const rehber = DN.mod === "nesne" && DN.hedef.katmanlar.length ? 1 : 0;
    const n = kisi + ek + rehber;
    if (!m) return el.replaceChildren();
    const kap = m.ref_kapasite ?? m.ref_en_fazla;
    let yazi, uyari = false;
    if (m.kisi_modu) { yazi = `${m.ad}: karakter başına TEK fotoğraf, en fazla ${kap} kişi; ek görsel ve rehber kare almaz.`; uyari = ek > 0 || !kisi; }
    else if (kap === 0) { yazi = `${m.ad} referans görsel ALMAZ — yalnız prompt.` + (rehber ? " Hedef koordinatla tarif edilir." : ""); uyari = kisi + ek > 0; }
    else if (kap === 1) { yazi = `⚠ ${m.ad} TEK referans görsel alır` + (n > 1 ? ` — ${n} seçtin, yalnız ilki gönderilir.` : "."); uyari = n > 1; }
    else { yazi = `${m.ad}: en fazla ${kap} referans görsel (seçili: ${n}${rehber ? ", rehber kare dahil" : ""}). Kişi fotoğrafları gerekirse azaltılır.`; uyari = n > kap; }
    el.replaceChildren(h("span", { class: uyari ? "uyari" : "" }, yazi));
  }

  // --- Nesne: hedef seçme (ilk kare + dikdörtgen/fırça → kırmızı çerçeveli rehber) ---
  function hedefPaneli() {
    const acik = h("input", { id: "dn-hedef-aciklama", placeholder: "ör. the red mug on the table (İngilizce en iyisi)", value: DN.hedef.aciklama || "" });
    acik.oninput = () => { DN.hedef.aciklama = acik.value; };
    const aracBtn = (id, yazi) => h("button", { class: "kucuk" + (DN.arac === id ? " aktif" : ""), onclick: () => { DN.arac = id; ayarCiz(); } }, yazi);
    return h("div", { class: "dn-hedef" },
      h("h3", {}, "🎯 Hedef (ne değişecek?)"),
      DN.hedef.kare ? h("div", { class: "is-alt" }, aracBtn("dikdortgen", "▭ Dikdörtgen"), aracBtn("maske", "✎ Fırça"),
        h("button", { class: "kucuk", onclick: kisileriBul }, "👤 Kişileri bul"),
        h("button", { class: "kucuk", onclick: () => { DN.hedef.katmanlar = []; ayarCiz(); } }, "Temizle"))
        : h("button", { class: "kucuk", id: "dn-hedef-ac", onclick: hedefKaresiAl }, "Hedefi ilk karede işaretle"),
      h("div", { id: "dn-hedef-sahne" }),
      h("p", { class: "ipucu" }, DN.hedef.katmanlar.length
        ? `${DN.hedef.katmanlar.length} alan işaretli — modele kırmızı çerçeveli rehber kare gider ("the object outlined in red"), çerçeve çıktıya çizilmez.`
        : "İşaretlemezsen hedefi yalnız yazıyla tarif et."),
      h("label", {}, "Hedef tarifi (isteğe bağlı)", acik));
  }
  async function hedefKaresiAl() {
    if (!DN.video) return bildir("Önce kaynak video seç", true);
    try {
      const k = await postJSON("/api/donustur/kare", { video: DN.video, zaman: DN.bas });
      DN.hedef.kare = k.kare; DN.hedef.katmanlar = []; DN.kisiler = [];
      ayarCiz();
    } catch (e) { bildir(e.message, true); }
  }
  async function kisileriBul() {
    try {
      const r = await postJSON("/api/donustur/kisiler", { kare: DN.hedef.kare });
      DN.kisiler = r.kisiler || [];
      if (r.uyari) bildir(r.uyari, true);
      else bildir(DN.kisiler.length ? `${DN.kisiler.length} kişi bulundu — hedef kişiye tıkla` : "Kişi bulunamadı");
      hedefSahneCiz();
    } catch (e) { bildir(e.message, true); }
  }
  function hedefSahneCiz() {
    const sahne = $("#dn-hedef-sahne");
    if (!sahne) return;
    const img = h("img", { src: DN.hedef.kare, draggable: false });
    const tuval = h("canvas", { class: "dz-tuval" });
    const kisiKutulari = DN.kisiler.map((k) => h("div", { class: "kisi-kutu", title: k.konum_tr,
      style: `left:${k.kutu.x * 100}%;top:${k.kutu.y * 100}%;width:${k.kutu.w * 100}%;height:${k.kutu.h * 100}%`,
      onclick: () => { DN.hedef.katmanlar.push({ tur: "dikdortgen", ...k.kutu }); if (!DN.hedef.aciklama) DN.hedef.aciklama = k.konum_en; DN.kisiler = []; ayarCiz(); },
    }, h("span", {}, String(k.no + 1))));
    const kutu = h("div", { class: "dn-hedef-kutu kare-kutu" }, img, tuval, ...kisiKutulari);
    sahne.replaceChildren(kutu);
    let ciz = null;
    const boya = () => {
      const c = tuval.getContext("2d"), W = tuval.width, H = tuval.height;
      c.clearRect(0, 0, W, H);
      const yol = (k) => { c.beginPath(); if (k.tur === "maske") { k.noktalar.forEach(([x, y], i) => (i ? c.lineTo(x * W, y * H) : c.moveTo(x * W, y * H))); c.closePath(); } else c.rect(k.x * W, k.y * H, k.w * W, k.h * H); };
      c.strokeStyle = "#ff2020"; c.lineWidth = 3;
      for (const k of DN.hedef.katmanlar) { yol(k); c.stroke(); }
      if (ciz) {
        c.setLineDash([6, 4]); c.strokeStyle = "#c6ff3d"; c.beginPath();
        if (DN.arac === "maske") ciz.noktalar.forEach(([x, y], i) => (i ? c.lineTo(x * W, y * H) : c.moveTo(x * W, y * H)));
        else { const [a, b] = ciz.bas, [x, y] = ciz.noktalar[ciz.noktalar.length - 1]; c.rect(Math.min(a, x) * W, Math.min(b, y) * H, Math.abs(x - a) * W, Math.abs(y - b) * H); }
        c.stroke(); c.setLineDash([]);
      }
    };
    img.onload = () => { tuval.width = img.clientWidth; tuval.height = img.clientHeight; boya(); };
    const nokta = (e) => { const r = tuval.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))]; };
    tuval.onpointerdown = (e) => { tuval.setPointerCapture(e.pointerId); ciz = { bas: nokta(e), noktalar: [nokta(e)] }; };
    tuval.onpointermove = (e) => { if (!ciz) return; ciz.noktalar.push(nokta(e)); boya(); };
    tuval.onpointerup = () => {
      const c = ciz; ciz = null;
      if (!c) return;
      const xs = c.noktalar.map((p) => p[0]), ys = c.noktalar.map((p) => p[1]);
      const x = Math.min(...xs), y = Math.min(...ys), w = Math.max(...xs) - x, hh = Math.max(...ys) - y;
      if (w < 0.01 || hh < 0.01) return boya();
      const adim = Math.max(1, Math.ceil(c.noktalar.length / 200));
      DN.hedef.katmanlar.push(DN.arac === "maske" && c.noktalar.length > 3
        ? { tur: "maske", x, y, w, h: hh, noktalar: c.noktalar.filter((_, i) => i % adim === 0) } : { tur: "dikdortgen", x, y, w, h: hh });
      ayarCiz();
    };
  }

  // --- Stil kütüphanesi + kendi stilin ---
  function stilCiz() {
    const kart = (s, kullanici) => h("div", { class: "dn-stil" + (DN.stil === s.id ? " secili" : ""), "data-stil": s.id, title: s.prompt,
      onclick: () => { DN.stil = DN.stil === s.id ? null : s.id; ayarCiz(); } },
      h("div", { class: "dn-stil-rozet", style: `background:${s.renk || "linear-gradient(135deg,#3a3f4b,#1f2229)"}` },
        kullanici && s.gorseller && s.gorseller[0] ? h("img", { src: s.gorseller[0] }) : h("span", {}, s.simge || "🎨")),
      h("b", {}, s.ad), h("small", {}, s.aciklama || ""),
      kullanici ? h("button", { class: "dn-stil-sil", title: "Stili sil", onclick: async (e) => {
        e.stopPropagation();
        if (!confirmSil(s.ad)) return;
        try { await api(`/api/donustur/stiller/${s.id}`, { method: "DELETE" }); if (DN.stil === s.id) DN.stil = null; await stilleriYenile(); }
        catch (er) { bildir(er.message, true); }
      } }, "×") : null);
    const ad = h("input", { id: "dn-stil-ad", placeholder: "Stilin adı (ör. Benim kapak stilim)" });
    const gorseller = dosyaAlani({ coklu: true });
    return h("div", {},
      h("div", { class: "dn-stiller", id: "dn-stiller" }, ...DN.sec.kullanici_stilleri.map((s) => kart(s, true)), ...DN.sec.stiller.map((s) => kart(s, false))),
      h("details", { class: "ref-kutu", id: "dn-kendi-stil" }, h("summary", { class: "ipucu" }, "🖌 Kendi stilini oluştur (3–5 görsel · ücretsiz, aboneliğinle)"),
        h("label", {}, "Ad", ad), h("label", {}, "Stil görselleri (3–5)", gorseller),
        h("button", { class: "kucuk", onclick: async (ev) => {
          const g = gorseller.deger() || [];
          if (!ad.value.trim()) return bildir("Stile bir ad ver", true);
          if (g.length < 3 || g.length > 5) return bildir("3–5 görsel yükle", true);
          ev.target.disabled = true; ev.target.textContent = "Abonelik modeli inceliyor…";
          try {
            const s = await postJSON("/api/donustur/stiller", { ad: ad.value.trim(), gorseller: g });
            DN.stil = s.id; await stilleriYenile(); bildir(`"${s.ad}" stili kaydedildi`);
          } catch (e) { bildir(e.message, true); ev.target.disabled = false; ev.target.textContent = "Stili çıkar ve kaydet"; }
        } }, "Stili çıkar ve kaydet")));
  }
  async function stilleriYenile() {
    const s = await api("/api/donustur/stiller");
    DN.sec.stiller = s.hazir; DN.sec.kullanici_stilleri = s.kullanici;
    ayarCiz();
  }

  // --- Otomatik (abonelik önerisi) ---
  function otomatikCiz() {
    const istek = h("textarea", { id: "dn-oneri-istek", rows: 3, placeholder: "ör. @Ayşe bu dansı yapsın, mekân sahil olsun · ya da: videoyu kil animasyonuna çevir" });
    const kutu = h("div", { id: "dn-oneri" });
    const o = DN.oneri;
    if (o) {
      const mod = DN.sec.modlar.find((x) => x.id === o.mod), model = DN.sec.modeller.find((x) => x.id === o.model);
      kutu.append(h("div", { class: "dn-oneri-kart" },
        h("div", { class: "satir" }, h("span", {}, "Mod"), h("span", {}, `${mod.simge} ${mod.ad}`)),
        h("div", { class: "satir" }, h("span", {}, "Model"), h("span", {}, model ? model.ad : o.model)),
        h("div", { class: "prompt-kutu" }, o.prompt),
        o.gerekce ? h("p", { class: "ipucu" }, "💡 " + o.gerekce) : null,
        h("p", { class: "ipucu" }, `${o.saglayici} · ${o.sure_sn} sn · ücretsiz`),
        h("button", { class: "ana-buton", onclick: oneriUygula }, "Önerilen ayarları uygula")));
    }
    setTimeout(() => etiketTamamla(istek, () => DN.ks), 0);
    return h("div", {},
      h("p", { class: "ipucu" }, "Kısa isteğini yaz; kaynak videodan 5 kare ve referanslarınla birlikte abonelik modeline (Claude/Codex) gider, mod + model + prompt önerir. Bu adım ücretsiz; üretim yine fiyat onayıyla."),
      istek,
      h("button", { class: "kucuk", style: "margin:8px 0", onclick: async (ev) => {
        if (!DN.video) return bildir("Önce kaynak video seç", true);
        if (!istek.value.trim()) return bildir("Ne istediğini yaz", true);
        ev.target.disabled = true; ev.target.textContent = "Düşünüyor… (abonelik)";
        try {
          DN.oneri = await postJSON("/api/donustur/oneri", { video: DN.video, bas: DN.bas, son: DN.son, istek: istek.value,
            karakterler: DN.ks.deger(), referanslar: DN.ref.deger() });
          const v = istek.value; ayarCiz(); $("#dn-oneri-istek").value = v;
        } catch (e) { bildir(e.message, true); ev.target.disabled = false; ev.target.textContent = "✨ Öner (ücretsiz)"; }
      } }, "✨ Öner (ücretsiz)"),
      kutu);
  }
  function oneriUygula() {
    const o = DN.oneri;
    DN.mod = o.mod; modlariCiz(); ayarCiz();
    $("#dn-prompt").value = o.prompt; DN.sablon = "";
    DN.model = o.model; tabloYenile(true);
    bildir("Öneri uygulandı — istersen değiştir, sonra fiyatı gör");
  }

  // ---------- 3. Prompt + kalite ----------
  function promptCiz() {
    const p = h("textarea", { id: "dn-prompt", rows: 5, placeholder: "Neyin değişip neyin aynı kalacağını yaz. @Ad ile kişi seç." });
    const kalite = h("select", { id: "dn-kalite" }, ...["480p", "720p", "1080p"].map((k) => h("option", { value: k, selected: k === DN.kalite || undefined },
      k === "480p" ? "480p (deneme, ucuz)" : k === "720p" ? "720p (önerilen)" : "1080p (yüksek)")));
    kalite.onchange = () => { DN.kalite = kalite.value; tabloYenile(); };
    const ses = h("input", { type: "checkbox", id: "dn-ses" }); ses.checked = DN.ses;
    ses.onchange = () => { DN.ses = ses.checked; };
    $("#dn-prompt-panel").replaceChildren(
      h("h3", {}, h("span", { class: "adim-no" }, "3"), "Prompt"),
      h("label", {}, "Ne olsun?", p),
      iyilestirCubugu(() => $("#dn-prompt"), () => ({
        tur: "video", hedef_endpoint: ((DN.tablo || []).find((x) => x.id === DN.model) || {}).endpoint || null,
        karakterler: DN.ks.deger(), sure: DN.son - DN.bas || null })),
      h("div", { class: "is-alt", style: "margin-top:-4px;margin-bottom:10px" },
        h("button", { class: "kucuk", onclick: sablonDoldur, title: "Bu modun hazır prompt şablonunu yükle" }, "📋 Hazır şablon")),
      h("div", { class: "yan-yana" }, h("label", {}, "Kalite", kalite), h("label", { class: "dn-ses-label" }, ses, "Orijinal sesi koru")),
      h("details", { class: "dn-ipuclari", open: true }, h("summary", { class: "ipucu" }, "İpuçları"),
        h("ul", {}, ...IPUCLARI.map((x) => h("li", {}, x)), h("li", { class: "uyari" }, "⚠ " + DN.sec.yazi_uyarisi)))),
    etiketTamamla(p, () => DN.ks);
    p.addEventListener("input", () => { clearTimeout(p.t); p.t = setTimeout(() => { kapasiteYaz(); }, 300); });
    sablonDoldur();
  }
  function sablonDoldur() {
    const kisi = DN.ks ? DN.ks.deger()[0] : null;
    const k = kisi && KARAKTERLER.find((x) => x.id === kisi);
    DN.sablon = SABLON[DN.mod](k ? "@" + etiketAdi(k.ad) : "");
    $("#dn-prompt").value = DN.sablon;
  }

  // ---------- 4. Model karşılaştırma tablosu ----------
  function modelPanelCiz() {
    $("#dn-model-panel").replaceChildren(
      h("h3", {}, h("span", { class: "adim-no" }, "4"), "Model ", h("small", { class: "ipucu" }, "· bu klibin süresine göre tahmini fiyat")),
      h("div", { id: "dn-tablo" }, h("p", { class: "ipucu" }, "Kaynak video seçince modeller fiyatlarıyla burada listelenir.")),
      h("button", { class: "ana-buton", id: "dn-uret", onclick: teklifIste }, "Fiyatı gör ve dönüştür"));
  }
  function istekGovdesi() {
    return {
      mod: DN.mod, model: DN.model, video: DN.video, bas: DN.bas, son: DN.son, prompt: $("#dn-prompt").value,
      karakterler: DN.ks.deger(), referanslar: DN.ref.deger(), stil: DN.mod === "stil" || DN.stil ? DN.stil : null,
      hedef: DN.mod === "nesne" ? { kare: DN.hedef.kare, katmanlar: DN.hedef.katmanlar, aciklama: DN.hedef.aciklama || "" } : null,
      kalite: DN.kalite, ses_koru: DN.ses,
    };
  }
  function tabloYenile(hemen = false) {
    clearTimeout(tabloZaman);
    if (!DN.video) return;
    tabloZaman = setTimeout(async () => {
      const s = DN.son - DN.bas;
      if (s < DN.sec.en_az || s > DN.sec.en_fazla + 0.05) {
        $("#dn-tablo").replaceChildren(h("p", { class: "uyari" }, `Klip ${DN.sec.en_az}–${DN.sec.en_fazla} sn olmalı (şu an ${s.toFixed(1)} sn).`));
        return;
      }
      if (!$("#dn-tablo table")) $("#dn-tablo").replaceChildren(h("p", { class: "bekliyor" }, "⏳ Fiyatlar hesaplanıyor (ücretsiz)…"));
      $("#dn-tablo").classList.add("yukleniyor");
      try {
        const g = istekGovdesi();
        const t = await postJSON("/api/donustur/tablo", { ...g, model: null });
        DN.tablo = t.satirlar; DN.tabloSure = t.sure;
        const mevcut = DN.tablo.find((x) => x.id === DN.model && x.uygun);
        if (!mevcut) DN.model = (DN.tablo.find((x) => x.onerilen) || DN.tablo.find((x) => x.uygun) || {}).id || null;
        tabloCiz();
      } catch (e) { $("#dn-tablo").replaceChildren(h("div", { class: "hata-metin" }, e.message)); }
      $("#dn-tablo").classList.remove("yukleniyor");
    }, hemen ? 0 : 350);
  }
  function tabloCiz() {
    const satir = (x) => h("tr", {
      class: (x.id === DN.model ? "secili " : "") + (x.uygun ? "" : "pasif"), "data-model": x.id,
      onclick: () => { if (!x.uygun) return bildir(`${x.ad}: ${x.neden}`, true); DN.model = x.id; tabloCiz(); kapasiteYaz(); },
    },
      h("td", {}, h("b", {}, x.ad), x.onerilen ? h("span", { class: "dn-etiket oneri" }, "önerilen") : null,
        x.en_ucuz ? h("span", { class: "dn-etiket ucuz" }, "en ucuz") : null,
        h("small", {}, x.uygun ? (x.neden ? "⚠ " + x.neden + " · " : "") + x.aciklama : "✗ " + x.neden + (x.neden && x.aciklama ? " · " : "") + x.aciklama)),
      h("td", { class: "dn-kucuk-sutun" }, `${x.min}–${x.max} sn`, x.parca > 1 ? h("div", { class: "dn-parca" }, `${x.parca} parça`) : null),
      h("td", { class: "dn-kucuk-sutun" }, x.kisi_modu ? "kişi başına 1" : x.ref_kapasite === 0 ? "yok" : x.ref_kapasite === 1 ? "⚠ tek" : `≤ ${x.ref_kapasite}`),
      h("td", { class: "dn-fiyat", title: [x.detay, ...(x.notlar || [])].filter(Boolean).join("\n") },
        x.tutar === null || x.tutar === undefined ? "?" : ((x.notlar || []).length ? "≈ " : "") + dolar(x.tutar)));
    $("#dn-tablo").replaceChildren(
      h("table", { class: "dn-tablo" },
        h("thead", {}, h("tr", {}, h("th", {}, "Model"), h("th", {}, "Kaynak"), h("th", {}, "Referans"), h("th", {}, "Tahmini"))),
        h("tbody", {}, ...DN.tablo.map(satir))),
      h("p", { class: "ipucu" }, `${DN.tabloSure} sn klip · ${DN.kalite} · fiyatlar tahmini, kesin tutar onay penceresinde (parça başına).`));
  }

  // ---------- Teklif → onay → sonuç ----------
  function teklifIste(ev) {
    if (!DN.video) return bildir("Önce kaynak video seç", true);
    if (DN.mod === "stil" && !DN.stil && !$("#dn-prompt").value.trim()) return bildir("Bir stil seç ya da prompt yaz", true);
    if (!DN.model) return bildir("Tablodan bir model seç", true);
    teklifAl(ev.target, () => postJSON("/api/donustur/teklif", istekGovdesi()), (r) => sonucIzle(r.is_id));
  }
  async function sonucIzle(iid) {
    const kutu = $("#dn-sonuc");
    kutu.replaceChildren(h("div", { class: "panel" }, h("h3", {}, "Sonuç"), h("div", { class: "bekliyor", id: "dn-durum" }, "⏳ Kuyrukta…")));
    const i = await isBekle(iid, (x) => {
      const d = $("#dn-durum");
      if (d) d.textContent = `${DURUM_YAZI[x.durum] || x.durum}` + (x.adim ? ` · adım ${x.adim.aktif}/${x.adim.toplam}: ${x.adim.ad}` : "");
    });
    sonucCiz(i);
  }
  function sonucCiz(i) {
    DN.sonIs = i;
    const kutu = $("#dn-sonuc");
    if (i.durum === "hata") return kutu.replaceChildren(h("div", { class: "panel" }, h("h3", {}, "Sonuç"), h("div", { class: "hata-metin" }, i.hata)));
    const v = i.dosyalar.find((d) => d.yol && /video|\.mp4$/i.test(d.tip || d.yol));
    kutu.replaceChildren(h("div", { class: "panel", id: "dn-sonuc-panel" },
      h("h3", {}, "Sonuç ", h("small", { class: "ipucu" }, dolar(i.tutar))),
      v ? h("video", { class: "dn-sonuc-video", src: v.yol, controls: true, loop: true, playsinline: true }) : null,
      kaliteDugmeleri(i)));
  }
  function kaliteDugmeleri(i, kapat = null) {
    const d = (i.ek || {}).donustur || {};
    const sonra = (r) => { if (kapat) kapat(); sekmeAc("donustur"); hazirla().then(() => sonucIzle(r.is_id)); };
    return h("div", { class: "is-alt dn-kalite" },
      kapat ? null : h("button", { class: "kucuk", onclick: () => window.donusturKarsilastir(i) }, "⇆ Kaynakla karşılaştır"),
      d.istek ? h("button", { class: "kucuk", title: "Aynı ayarlarla, modelin 1080p'ye en yakın kalitesinde yeniden üret",
        onclick: (ev) => teklifAl(ev.target, () => postJSON("/api/donustur/teklif", { ...d.istek, kalite: "1080p" }), sonra) },
        "⬆ Yüksek kalitede yeniden üret") : null,
      h("button", { class: "kucuk", title: "Sonucu büyüt (Omni / SeedVR; hangisi ucuzsa)",
        onclick: (ev) => teklifAl(ev.target, () => postJSON("/api/donustur/buyut", { is_id: i.id }), sonra) },
        "🔍 Büyüt (daha ucuz)"),
      h("a", { class: "kucuk", href: (i.dosyalar[0] || {}).yol, download: "" }, "⬇ İndir"));
  }

  // ---------- Senkron karşılaştırma: yan yana + önce/sonra kaydırıcısı ----------
  function karsilastir(i) {
    const d = (i.ek || {}).donustur || {};
    const sonuc = (i.dosyalar.find((x) => x.yol && /video|\.mp4$/i.test(x.tip || x.yol)) || {}).yol;
    if (!d.kaynak || !sonuc) return bildir("Karşılaştırılacak kaynak/sonuç yok", true);
    $("#dn-karsi")?.remove();
    const K = { gorunum: "yan", oran: 0.5 };
    const kaynakV = h("video", { src: d.kaynak, playsinline: true, preload: "auto" });
    const sonucV = h("video", { src: sonuc, playsinline: true, preload: "auto" });
    kaynakV.muted = true;
    const oynat = h("button", { class: "ana-buton dn-oynat" }, "▶");
    const cubuk = h("input", { type: "range", min: 0, max: 1, step: 0.01, value: 0, class: "dn-zaman" });
    const zamanYazi = h("span", { class: "ipucu" }, "0.0 / 0.0 sn");
    const sesSec = h("select", { class: "dn-ses-sec" }, h("option", { value: "sonuc" }, "🔊 Sonucun sesi"), h("option", { value: "kaynak" }, "🔊 Kaynağın sesi"), h("option", { value: "yok" }, "🔇 Sessiz"));
    const sahne = h("div", { class: "dn-karsi-sahne" });
    const sure = () => Math.min(kaynakV.duration || 0, sonucV.duration || 0) || sonucV.duration || 0;
    const esitle = () => { if (Math.abs(kaynakV.currentTime - sonucV.currentTime) > 0.12) kaynakV.currentTime = sonucV.currentTime; };
    sonucV.addEventListener("timeupdate", () => {
      esitle();
      if (sure() && sonucV.currentTime >= sure() - 0.05) { sonucV.currentTime = 0; kaynakV.currentTime = 0; }
      cubuk.value = sure() ? sonucV.currentTime / sure() : 0;
      zamanYazi.textContent = `${sonucV.currentTime.toFixed(1)} / ${sure().toFixed(1)} sn`;
    });
    const oynatDur = () => {
      if (sonucV.paused) { kaynakV.currentTime = sonucV.currentTime; Promise.all([sonucV.play(), kaynakV.play()]).catch(() => {}); oynat.textContent = "❚❚"; }
      else { sonucV.pause(); kaynakV.pause(); oynat.textContent = "▶"; }
    };
    oynat.onclick = oynatDur;
    cubuk.oninput = () => { const t = Number(cubuk.value) * sure(); sonucV.currentTime = t; kaynakV.currentTime = t; };
    sesSec.onchange = () => { sonucV.muted = sesSec.value !== "sonuc"; kaynakV.muted = sesSec.value !== "kaynak"; };
    const ciz = () => {
      if (K.gorunum === "yan") {
        sahne.className = "dn-karsi-sahne yan";
        sahne.replaceChildren(
          h("div", { class: "karsi-hucre" }, kaynakV, h("span", { class: "kd-etiket sol" }, "Kaynak")),
          h("div", { class: "karsi-hucre" }, sonucV, h("span", { class: "kd-etiket sol" }, "Sonuç")));
        sonucV.style.clipPath = "";
      } else {
        sahne.className = "dn-karsi-sahne ust-uste";
        const cizgi = h("div", { class: "kd-cizgi" });
        const kutu = h("div", { class: "dn-kaydirici kaydirici" }, kaynakV, sonucV, cizgi,
          h("span", { class: "kd-etiket sol" }, "Kaynak"), h("span", { class: "kd-etiket sag" }, "Sonuç"));
        const ayarla = (o) => { K.oran = o; sonucV.style.clipPath = `inset(0 0 0 ${o * 100}%)`; cizgi.style.left = `${o * 100}%`; };
        const tasi = (e) => { const r = kutu.getBoundingClientRect(); ayarla(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width))); };
        kutu.onpointerdown = (e) => { kutu.setPointerCapture(e.pointerId); tasi(e); kutu.onpointermove = tasi; };
        kutu.onpointerup = () => { kutu.onpointermove = null; };
        sahne.replaceChildren(kutu); ayarla(K.oran);
      }
      $$("#dn-karsi .dn-gorunum button").forEach((b) => b.classList.toggle("aktif", b.dataset.g === K.gorunum));
    };
    const kapat = () => { sonucV.pause(); kaynakV.pause(); perde.remove(); window.removeEventListener("keydown", tus); };
    const tus = (e) => {
      if (["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName) && e.key !== "Escape") return;
      if (e.key === "Escape") kapat();
      else if (e.key === " ") { e.preventDefault(); oynatDur(); }
    };
    const perde = h("div", { id: "dn-karsi", class: "tam-ekran" },
      h("div", { class: "duzen-ust" },
        h("b", {}, "⇆ Kaynakla karşılaştır"), h("span", { class: "ipucu" }, i.baslik || ""),
        h("div", { class: "dn-gorunum" },
          h("button", { class: "kucuk", "data-g": "yan", onclick: () => { K.gorunum = "yan"; ciz(); } }, "Yan yana"),
          h("button", { class: "kucuk", "data-g": "kaydir", onclick: () => { K.gorunum = "kaydir"; ciz(); } }, "Önce / sonra kaydırıcısı")),
        h("button", { class: "kucuk", onclick: kapat }, "Kapat ✕")),
      sahne,
      h("div", { class: "dn-karsi-alt" }, oynat, cubuk, zamanYazi, sesSec, kaliteDugmeleri(i, () => kapat())));
    document.body.append(perde);
    window.addEventListener("keydown", tus);
    sesSec.onchange();
    ciz();
  }
  window.donusturKarsilastir = (i) => hazirla().then(() => karsilastir(i)).catch((e) => bildir(e.message, true));

  // Basit mod "⚙ Tüm ayarlar (Pro'da aç)": aynı istek gövdesiyle Pro formunu doldurur (arayuz/basit_donustur.js)
  window.donusturDoldur = async (g) => {
    sekmeAc("donustur");
    await hazirla();
    DN.mod = g.mod || "hareket"; DN.oneri = null; modlariCiz();
    if (g.video) { await kaynakSec(g.video); DN.bas = g.bas ?? 0; DN.son = g.son ?? DN.son; oynaticiCiz(); }
    DN.stil = g.stil || null;
    DN.ks.ayarla(g.karakterler || []); DN.ref.ayarla(g.referanslar || []);
    DN.hedef = g.hedef ? { kare: g.hedef.kare || null, katmanlar: g.hedef.katmanlar || [], aciklama: g.hedef.aciklama || "" }
      : { kare: null, katmanlar: [], aciklama: "" };
    DN.kalite = g.kalite || DN.kalite; DN.ses = g.ses_koru !== false;
    promptCiz(); ayarCiz();
    $("#dn-prompt").value = g.prompt || ""; DN.sablon = "";
    DN.model = g.model || null; tabloYenile(true);
  };

  window.sekme_donustur = () => hazirla().catch((e) => bildir(e.message, true));
})();
