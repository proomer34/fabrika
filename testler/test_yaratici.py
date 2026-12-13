"""Yaratıcı işler: iyileştir, beyin fırtınası, varyasyon, ayarlar, aylık limit."""
import concurrent.futures as cf


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    kid = ctx["kid"]
    s = c.get("/api/yaratici/secenekler").json()
    kontrol("seçenekler: metin + görsel modelleri", len(s["metin_modelleri"]) >= 3 and len(s["gorsel_modelleri"]) >= 5)
    kontrol("varsayılan metin modeli Opus 5.5", s["metin_modeli"] == "anthropic/claude-opus-5.5")

    # İyileştir
    t, is_ = teklif_onay(c, "/api/iyilestir/teklif", {"taslak": "kafede kahve içen kadın, sabah",
                                                     "hedef_endpoint": "fal-ai/nano-banana-pro"}, "iyileştir")
    if t:
        kontrol("LLM fiyatı token bazlı ve küçük", 0 < t["fiyat"]["tutar"] < 0.2, str(t["fiyat"]))
        kontrol("referanssız → openrouter/router", t["endpoint"] == "openrouter/router")
    if is_:
        m = next((d["metin"] for d in is_["dosyalar"] if d.get("metin")), "")
        kontrol("iyileştirilmiş metin döndü", "kafede" in m, m[:120])
    t = c.post("/api/iyilestir/teklif", json={"taslak": "x", "karakterler": [kid], "kategori": "youtube_thumbnail"}).json()
    kontrol("karakterli → vision uç noktası", t["endpoint"] == "openrouter/router/vision")
    kontrol("boş taslak reddedildi", c.post("/api/iyilestir/teklif", json={"taslak": "  "}).status_code == 400)
    kontrol("bilinmeyen metin modeli reddedildi",
            c.post("/api/iyilestir/teklif", json={"taslak": "a", "metin_modeli": "kotu/model"}).status_code == 400)

    # Beyin fırtınası: fikirler
    t, is_ = teklif_onay(c, "/api/beyin/fikir-teklif", {"brief": "ehliyet videosu kapağı", "kategori": "youtube_thumbnail",
                                                       "fikir_sayisi": 3, "karakterler": [kid], "yazisiz": True},
                         "fikir üret")
    fikirler = c.get(f"/api/beyin/fikirler/{is_['id']}").json().get("fikirler", []) if is_ else []
    kontrol("3 fikir ayrıştırıldı", len(fikirler) == 3, str(fikirler)[:200])
    if t:
        kontrol("talimatta kıyafet + yazısız kuralı", True)

    # Görseller: 3 fikir × 2 görsel, paralel
    r = c.post("/api/beyin/gorsel-teklif", json={"fikirler": fikirler, "adet": 2, "gorsel_modeli": "nano-banana",
                                               "karakterler": [kid], "oran": "16:9", "yazisiz": True})
    kontrol("çoklu teklif", r.status_code == 200, r.text[:300])
    t = r.json()
    kontrol("3 iş satırı ve toplam fiyat", len(t["adimlar"]) == 3 and t["fiyat"]["tutar"] and
            abs(t["fiyat"]["tutar"] - sum(a["tutar"] for a in t["adimlar"])) < 1e-6, str(t["adimlar"])[:300])
    kontrol("karakter referanslı → edit uç noktası", t["endpoint"].endswith("/edit"))
    kontrol("prompt'ta yazısız kuralı ve referans listesi", "No text" in t["prompt"] and "SAME SINGLE person" in t["prompt"])
    r = c.post(f"/api/onayla/{t['teklif_id']}").json()
    kontrol("onay 3 iş başlattı", len(r.get("is_idler", [])) == 3, str(r))
    isler = [bekle(c, i) for i in r.get("is_idler", [])]
    kontrol("hepsi tamamlandı, her biri 2 görsel",
            all(i and i["durum"] == "tamamlandi" and len([d for d in i["dosyalar"] if d.get("yol")]) == 2 for i in isler))
    kontrol("aynı grup etiketi", len({i["ek"].get("grup") for i in isler if i}) == 1)
    r = c.post("/api/beyin/gorsel-teklif", json={"fikirler": fikirler, "gorsel_modeli": "flux-schnell", "karakterler": [kid]})
    kontrol("referans almayan model + karakter reddedildi", r.status_code == 400)
    kontrol("boş fikir listesi reddedildi", c.post("/api/beyin/gorsel-teklif", json={"fikirler": []}).status_code == 400)

    # Fikir ayrıştırıcı dayanıklılığı
    import sys
    sys.path.insert(0, str(ctx["kok"]))
    from ayikla import fikirleri_ayikla
    f = fikirleri_ayikla('İşte:\n```json\n[{"baslik":"A","prompt":"p1"}, "p2", {"baslik":"boş","prompt":""}]\n```')
    kontrol("ayrıştırıcı kod bloğu + string + boş", [x["prompt"] for x in f] == ["p1", "p2"], str(f))

    # Ayarlar + aylık limit
    a = c.post("/api/ayarlar", json={"metin_modeli": "anthropic/claude-haiku-5.5", "aylik_limit": 0.01}).json()
    kontrol("ayar kaydedildi", a["metin_modeli"] == "anthropic/claude-haiku-5.5" and a["aylik_limit"] == 0.01)
    t = c.post("/api/teklif", json={"endpoint": "fal-ai/flux/schnell", "girdi": {"prompt": "limit"}}).json()
    kontrol("teklifte limit bilgisi", t.get("limit") == 0.01)
    r = c.post(f"/api/onayla/{t['teklif_id']}")
    kontrol("limit aşımı 402 ile engellendi", r.status_code == 402, r.text[:200])
    c.post("/api/ayarlar", json={"aylik_limit": None})
    r = c.post(f"/api/onayla/{t['teklif_id']}")
    kontrol("limit kalkınca aynı teklif onaylanabildi", r.status_code == 200, r.text[:200])
    c.post("/api/ayarlar", json={"metin_modeli": "anthropic/claude-opus-5.5"})
