// Alan düzenleme penceresi + önce/sonra kaydırıcısı + çoklu karşılaştırma (Banana Studio'dan uyarlanan akış)
(() => {
  const D = { kaynak: null, katmanlar: [], arac: "dikdortgen", ciziyor: null, sec: null, sonuclar: [], karsi: null, ks: null, ek: null };

  function kabuk() {
    let k = $("#duzen");
    if (k) return k;
    k = h("div", { id: "duzen", class: "tam-ekran gizli" },
      h("div", { class: "duzen-ust" },
        h("b", {}, "Görsel düzenle"),
        h("span", { class: "ipucu", id: "dz-bilgi" }),
        h("button", { class: "kucuk", onclick: kapat }, "Kapat ✕")),
      h("div", { class: "duzen-govde" },
        h("div", { class: "duzen-sahne", id: "dz-sahne" }),
        h("div", { class: "duzen-yan panel", id: "dz-yan" })));
    document.body.append(k);
    window.addEventListener("keydown", (e) => {
      if ($("#duzen").classList.contains("gizli")) return;
      if (e.key === "Escape") kapat();
      if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
      if (e.key === "r") aracSec("dikdortgen");
      if (e.key === "b") aracSec("maske");
      if ((e.key === "z" && (e.metaKey || e.ctrlKey)) || e.key === "Backspace") { D.katmanlar.pop(); sahneCiz(); }
    });
    return k;
  }
  function kapat() { $("#duzen").classList.add("gizli"); }

  // ---------- Sahne: görsel + seçim katmanları ----------
  function sahneCiz() {
    const sahne = $("#dz-sahne");
    if (D.karsi) return kaydiriciCiz(sahne, D.kaynak, D.karsi);
    const img = h("img", { src: D.kaynak, draggable: false });
    const tuval = h("canvas", { class: "dz-tuval" });
    const kutu = h("div", { class: "dz-kutu" }, img, tuval);
    sahne.replaceChildren(kutu);
    img.onload = () => {
      tuval.width = img.clientWidth; tuval.height = img.clientHeight;
      katmanlariCiz(tuval);
      $("#dz-bilgi").textContent = `${img.naturalWidth}×${img.naturalHeight} · ${D.katmanlar.length} seçim katmanı · R dikdörtgen, B fırça, ⌫ son katmanı geri al`;
    };
    const nokta = (e) => { const r = tuval.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))]; };
    tuval.onpointerdown = (e) => { tuval.setPointerCapture(e.pointerId); D.ciziyor = { bas: nokta(e), noktalar: [nokta(e)] }; };
    tuval.onpointermove = (e) => { if (!D.ciziyor) return; D.ciziyor.noktalar.push(nokta(e)); katmanlariCiz(tuval); };
    tuval.onpointerup = () => {
      const c = D.ciziyor; D.ciziyor = null;
      if (!c) return;
      const xs = c.noktalar.map((p) => p[0]), ys = c.noktalar.map((p) => p[1]);
      const x = Math.min(...xs), y = Math.min(...ys), w = Math.max(...xs) - x, hh = Math.max(...ys) - y;
      if (w < 0.01 || hh < 0.01) return katmanlariCiz(tuval);
      if (D.arac === "maske" && c.noktalar.length > 3) D.katmanlar.push({ tur: "maske", x, y, w, h: hh, noktalar: seyrelt(c.noktalar) });
      else D.katmanlar.push({ tur: "dikdortgen", x, y, w, h: hh });
      sahneCiz(); yanCiz();
    };
  }
  const seyrelt = (n) => { const adim = Math.max(1, Math.ceil(n.length / 200)); return n.filter((_, i) => i % adim === 0); };
  function katmanlariCiz(tuval) {
    const c = tuval.getContext("2d"), W = tuval.width, H = tuval.height;
    c.clearRect(0, 0, W, H);
    c.fillStyle = "rgba(0,0,0,.45)"; c.fillRect(0, 0, W, H);
    c.globalCompositeOperation = "destination-out";
    const yol = (k) => { c.beginPath(); if (k.tur === "maske") { k.noktalar.forEach(([x, y], i) => (i ? c.lineTo(x * W, y * H) : c.moveTo(x * W, y * H))); c.closePath(); } else c.rect(k.x * W, k.y * H, k.w * W, k.h * H); };
    for (const k of D.katmanlar) { yol(k); c.fill(); }
    c.globalCompositeOperation = "source-over";
    c.strokeStyle = "#c6ff3d"; c.lineWidth = 2;
    D.katmanlar.forEach((k, i) => { yol(k); c.stroke(); c.fillStyle = "#c6ff3d"; c.font = "bold 13px sans-serif"; c.fillText(String(i + 1), k.x * W + 4, k.y * H + 15); });
    if (!D.katmanlar.length) { c.clearRect(0, 0, W, H); }
    const z = D.ciziyor;
    if (z) {
      c.setLineDash([6, 4]); c.beginPath();
      if (D.arac === "maske") z.noktalar.forEach(([x, y], i) => (i ? c.lineTo(x * W, y * H) : c.moveTo(x * W, y * H)));
      else { const [a, b] = z.bas, [x, y] = z.noktalar[z.noktalar.length - 1]; c.rect(Math.min(a, x) * W, Math.min(b, y) * H, Math.abs(x - a) * W, Math.abs(y - b) * H); }
      c.stroke(); c.setLineDash([]);
    }
  }
  function aracSec(a) { D.arac = a; yanCiz(); }

  // ---------- Önce/sonra kaydırıcısı ----------
  function kaydiriciCiz(sahne, once, sonra) {
    const ust = h("img", { src: sonra, class: "kd-ust", draggable: false });
    const cizgi = h("div", { class: "kd-cizgi" });
    const kutu = h("div", { class: "dz-kutu kaydirici" }, h("img", { src: once, draggable: false }), ust, cizgi,
      h("span", { class: "kd-etiket sol" }, "Önce"), h("span", { class: "kd-etiket sag" }, "Sonra"));
    const ayarla = (oran) => { ust.style.clipPath = `inset(0 0 0 ${oran * 100}%)`; cizgi.style.left = `${oran * 100}%`; };
    const tasi = (e) => { const r = kutu.getBoundingClientRect(); ayarla(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width))); };
    kutu.onpointerdown = (e) => { kutu.setPointerCapture(e.pointerId); tasi(e); kutu.onpointermove = tasi; };
    kutu.onpointerup = () => { kutu.onpointermove = null; };
    ayarla(0.5);
    sahne.replaceChildren(kutu);
    $("#dz-bilgi").textContent = "Önce/sonra: çizgiyi sürükle";
  }
  window.onceSonraAc = (once, sonra) => {
    kabuk().classList.remove("gizli");
    D.kaynak = once; D.karsi = sonra; D.sonuclar = []; D.katmanlar = [];
    sahneCiz();
    $("#dz-yan").replaceChildren(h("h3", {}, "Karşılaştır"), h("p", { class: "ipucu" }, "Soldaki: kaynak, sağdaki: düzenlenmiş."),
      h("button", { class: "ana-buton", onclick: () => duzenleAc(sonra) }, "Sonucu düzenlemeye devam et"));
  };

  // ---------- Yan panel ----------
  async function yanCiz() {
    if (!D.sec) D.sec = await api("/api/yaratici/secenekler");
    const modeller = D.sec.gorsel_modelleri.filter((m) => m.duzenle);
    const eskiTalimat = $("#dz-talimat") ? $("#dz-talimat").value : "";
    const talimat = h("textarea", { id: "dz-talimat", rows: 4, placeholder: "ör. seçili alandaki bardağı kırmızı bir kupa yap" });
    talimat.value = eskiTalimat;
    const model = h("select", { id: "dz-model" }, ...modeller.map((m) => h("option", { value: m.id, selected: m.id === (D.model || "nano-banana-pro") || undefined }, m.ad)));
    model.onchange = () => { D.model = model.value; };
    const adet = h("select", { id: "dz-adet" }, ...[1, 2, 4].map((n) => h("option", { value: n }, String(n))));
    const rehber = h("input", { type: "checkbox", id: "dz-rehber" }); rehber.checked = true;
    if (!D.ks) { await karakterleriGetir(); D.ks = karakterSecici({ coklu: true }); D.ek = dosyaAlani({ coklu: true }); }
    const aracBtn = (id, yazi) => h("button", { class: "kucuk" + (D.arac === id ? " aktif" : ""), onclick: () => aracSec(id) }, yazi);
    $("#dz-yan").replaceChildren(
      h("h3", {}, "1. Alan seç"),
      h("div", { class: "is-alt" }, aracBtn("dikdortgen", "▭ Dikdörtgen (R)"), aracBtn("maske", "✎ Fırça (B)"),
        h("button", { class: "kucuk", onclick: () => { D.katmanlar = []; sahneCiz(); yanCiz(); } }, "Temizle")),
      h("p", { class: "ipucu" }, D.katmanlar.length
        ? `${D.katmanlar.length} katman seçili — sadece bu alanlar değişir, geri kalan her piksel aynen korunur.`
        : "Alan seçmezsen bütün görsel düzenlenir (koruma yok). Her çizim yeni bir katman ekler."),
      h("div", { class: "is-alt" }, ...D.katmanlar.map((k, i) => h("span", { class: "cip katman-cip" }, `${i + 1}. ${k.tur === "maske" ? "fırça" : "dikdörtgen"}`,
        h("button", { class: "kucuk", style: "margin-left:4px", onclick: () => { D.katmanlar.splice(i, 1); sahneCiz(); yanCiz(); } }, "×")))),
      h("h3", {}, "2. Ne değişsin?"),
      h("label", {}, "Talimat", talimat),
      iyilestirCubugu(() => $("#dz-talimat"), () => ({ tur: "duzenle", hedef_endpoint: (modeller.find((m) => m.id === model.value) || {}).duzenle })),
      h("details", {}, h("summary", { class: "ipucu" }, "Referans ekle (kişi, nesne, stil)"),
        h("label", {}, "Kişi", D.ks), h("label", {}, "Görsel", D.ek),
        h("label", {}, "Görselin rolü", h("select", { id: "dz-rol" }, h("option", { value: "nesne" }, "Nesne / ürün"),
          h("option", { value: "stil" }, "Stil"), h("option", { value: "sahne" }, "Sahne")))),
      h("div", { class: "yan-yana" }, h("label", {}, "Model", model), h("label", {}, "Sonuç sayısı", adet)),
      h("label", {}, rehber, "Modele kırmızı çerçeveli rehber kopya da gönder (önerilen)"),
      h("button", { class: "ana-buton", onclick: gonder }, "Fiyatı gör ve düzenle"),
      h("div", { id: "dz-sonuclar" }),
    );
    etiketTamamla($("#dz-talimat"), () => D.ks);
    sonuclariCiz();
  }

  function gonder(ev) {
    const talimat = $("#dz-talimat").value.trim();
    if (!talimat) return bildir("Ne değişeceğini yaz", true);
    teklifAl(ev.target, () => postJSON("/api/duzenle/teklif", {
      kaynak: D.kaynak, talimat, bolge: D.katmanlar.length ? { katmanlar: D.katmanlar } : null,
      model: $("#dz-model").value, adet: Number($("#dz-adet").value), rehber: $("#dz-rehber").checked,
      karakterler: D.ks.deger(), referanslar: (D.ek.deger() || []).map((yol) => ({ yol, rol: $("#dz-rol").value })),
    }), async (r) => {
      $("#dz-sonuclar").replaceChildren(h("div", { class: "bekliyor" }, "⏳ Düzenleniyor…"));
      const i = await isBekle(r.is_id);
      if (i.durum === "hata") return $("#dz-sonuclar").replaceChildren(h("div", { class: "hata-metin" }, i.hata));
      D.sonuclar = i.dosyalar.filter((d) => d.yol);
      sonuclariCiz();
      if (D.sonuclar[0]) { D.karsi = D.sonuclar[0].yol; sahneCiz(); }
    });
  }
  function sonuclariCiz() {
    if (!$("#dz-sonuclar") || !D.sonuclar.length) return;
    $("#dz-sonuclar").replaceChildren(
      h("h3", {}, "Sonuçlar"),
      ...D.sonuclar.filter((d) => d.uyari).map((d) => h("div", { class: "not" }, "⚠ " + d.uyari)),
      h("div", { class: "aday-izgara" }, ...D.sonuclar.map((d) => h("img", { src: d.yol, class: d.yol === D.karsi ? "secili" : "",
        onclick: () => { D.karsi = d.yol; sahneCiz(); sonuclariCiz(); } }))),
      h("div", { class: "is-alt" },
        D.karsi ? h("button", { class: "kucuk", onclick: () => { const y = D.karsi; duzenleAc(y); } }, "Bu sonucu düzenle") : null,
        h("button", { class: "kucuk", onclick: () => { D.karsi = null; sahneCiz(); } }, "Seçim moduna dön")));
  }

  window.duzenleAc = (yol) => {
    kabuk().classList.remove("gizli");
    D.kaynak = yol; D.katmanlar = []; D.karsi = null; D.sonuclar = [];
    sahneCiz(); yanCiz().catch((e) => bildir(e.message, true));
  };

  // ---------- Çoklu karşılaştırma (galeride seçilen 2–6 görsel) ----------
  window.karsilastirAc = (yollar) => {
    kabuk().classList.remove("gizli");
    D.karsi = null;
    let olcek = 1, kx = 0, ky = 0;
    const resimler = yollar.map((y) => h("img", { src: y, draggable: false }));
    const uygula = () => resimler.forEach((r) => { r.style.transform = `translate(${kx}px, ${ky}px) scale(${olcek})`; });
    const izgara = h("div", { class: "karsi-izgara", style: `grid-template-columns: repeat(${Math.min(3, yollar.length)}, 1fr)` },
      ...resimler.map((r, i) => h("div", { class: "karsi-hucre" }, r, h("span", { class: "kd-etiket sol" }, String(i + 1)))));
    izgara.onwheel = (e) => { e.preventDefault(); olcek = Math.min(8, Math.max(1, olcek * (e.deltaY < 0 ? 1.15 : 1 / 1.15))); if (olcek === 1) { kx = 0; ky = 0; } uygula(); };
    izgara.onpointerdown = (e) => {
      const bx = e.clientX - kx, by = e.clientY - ky; izgara.setPointerCapture(e.pointerId);
      izgara.onpointermove = (m) => { kx = m.clientX - bx; ky = m.clientY - by; uygula(); };
    };
    izgara.onpointerup = () => { izgara.onpointermove = null; };
    $("#dz-sahne").replaceChildren(izgara);
    $("#dz-bilgi").textContent = "Fare tekerleği: hepsini birlikte yakınlaştır · sürükle: kaydır";
    $("#dz-yan").replaceChildren(h("h3", {}, `Karşılaştır (${yollar.length})`),
      h("p", { class: "ipucu" }, "Aynı yeri tüm görsellerde aynı anda yakınlaştırır."),
      ...yollar.map((y, i) => h("div", { class: "is-alt" }, `${i + 1}.`,
        h("button", { class: "kucuk", onclick: () => duzenleAc(y) }, "✏ Düzenle"),
        h("a", { class: "kucuk", href: y, download: "" }, "⬇ İndir"))));
  };
  // Basit mod "⚙ Tüm ayarlar": boyanan katmanları Pro düzenleme ekranına aktarır
  window.duzenleKatmanAyarla = (katmanlar) => { D.katmanlar = (katmanlar || []).map((k) => ({ ...k })); sahneCiz(); yanCiz().catch(() => {}); };
})();
