"""Codex (ChatGPT planı) yolu — sahte modda gerçek codex çağrılmaz."""


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    d = c.get("/api/codex/durum").json()
    kontrol("codex durumu (sahte: hazır)", d.get("hazir") is True, str(d))
    sec = c.get("/api/yaratici/secenekler").json()
    m = next((x for x in sec["gorsel_modelleri"] if x["id"] == "codex"), None)
    kontrol("codex modeli listede, $0", m and m["fiyat"]["birim_fiyat"] == 0)
    t, is_ = teklif_onay(c, "/api/beyin/gorsel-teklif", {"baslik": "Codex", "fikirler": [{"baslik": "A", "prompt": "bir kedi"}, {"baslik": "B", "prompt": "bir köpek"}],
                         "gorsel_modeli": "codex", "adet": 2, "oran": "1:1", "karakterler": [ctx["kid"]]}, "Codex görsel")
    if t:
        kontrol("teklif $0", t["fiyat"]["tutar"] == 0, str(t["fiyat"]))
    if is_:
        kontrol("2 codex görseli", len([x for x in is_["dosyalar"] if x.get("yol")]) == 2, str(is_["dosyalar"]))
    # düzenleme + koruyucu birleştirme codex ile
    kaynak = is_["dosyalar"][0]["yol"] if is_ else None
    if kaynak:
        t2, is2 = teklif_onay(c, "/api/duzenle/teklif", {"kaynak": kaynak, "talimat": "şapka ekle", "model": "codex", "adet": 1,
                              "bolge": {"katmanlar": [{"tur": "dikdortgen", "x": .1, "y": .1, "w": .3, "h": .3}]}}, "Codex düzenle")
        if is2:
            kontrol("codex düzenleme + birleştirme bitti", is2["dosyalar"][0]["yol"].endswith(".png") and "_duzen_" in is2["dosyalar"][0]["yol"])
