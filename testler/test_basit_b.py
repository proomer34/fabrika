# Basit mod 2. kısım: dönüştür kalite kademeleri + sahne fiyatları (ücretsiz hesap; teklif Pro uçlarıyla aynı).
def calistir(c, kontrol, teklif_onay, bekle, ctx):
    vid = ctx["video"]
    for mod, ek in (("stil", {"stil": "anime"}), ("nesne", {"prompt": "kırmızı arabayı yeşil karavan yap"}),
                    ("hareket", {"karakterler": [ctx["kid"]]}), ("otomatik", {"prompt": "x", "tercih": "wan-2.7"})):
        r = c.post("/api/basit/donustur/kademeler", json={"mod": mod, "video": vid, "bas": 0, "son": 5, **ek})
        k = r.json() if r.status_code == 200 else {}
        ok = r.status_code == 200 and all(k.get(x) and k[x]["tutar"] is not None for x in ("hizli", "dengeli", "eniyi"))
        kontrol(f"dönüştür kademeleri ({mod}): 3 kalite, her birinde model + fiyat", ok, r.text[:300])
        if ok:
            kontrol(f"  Hızlı 480p ≤ Dengeli ({mod})", k["hizli"]["kalite"] == "480p" and k["hizli"]["tutar"] <= k["dengeli"]["tutar"] + 1e-9,
                    str(k)[:300])
            if mod == "otomatik":
                kontrol("  'Sen anla' önerisinin modeli Dengeli kademede", k["dengeli"]["model"] == "wan-2.7", str(k["dengeli"]))
            if mod == "stil":
                kontrol("  En iyi kademe 1080p + güçlü model", k["eniyi"]["kalite"] == "1080p" and k["eniyi"]["model"] in ("kling-v4", "kling-o3", "happy-horse"),
                        str(k["eniyi"]))
    r = c.post("/api/basit/donustur/kademeler", json={"mod": "stil", "video": vid, "bas": 0, "son": 2, "stil": "anime"})
    kontrol("çok kısa kırpma: kademe yok ya da anlaşılır hata", r.status_code in (200, 400) and (r.status_code == 400 or not all(r.json().values())),
            r.text[:200])
    t, _ = teklif_onay(c, "/api/donustur/teklif", {"mod": "stil", "video": vid, "bas": 0, "son": 5, "stil": "suluboya",
                                                    "model": c.post("/api/basit/donustur/kademeler", json={"mod": "stil", "video": vid, "bas": 0, "son": 5, "stil": "suluboya"}).json()["hizli"]["model"],
                                                    "kalite": "480p"}, "Basit dönüştür (Hızlı kademe)")
    if t:
        kontrol("basit kademe → Pro'nun aynı dönüştür teklifi", t["fiyat"]["tutar"] is not None and "watercolor" in t["prompt"])

    f = c.post("/api/basit/sahne/fiyatlar", json={"sure": 5}).json()
    v = [f["video"][x]["tutar"] for x in ("hizli", "dengeli", "eniyi")]
    kontrol("sahne video kademeleri fiyat sırasında (5 sn)", None not in v and v == sorted(v) and f["video"]["dengeli"]["cozunurluk"] == "720p", str(f))
    kontrol("sahne fotoğraf kademeleri fiyatlı", all(f["kare"][x]["tutar"] is not None for x in ("hizli", "dengeli", "eniyi")), str(f["kare"]))
    f = c.post("/api/basit/sahne/fiyatlar", json={"sure": 10}).json()
    kontrol("uzun sahne (10 sn) otomatik 480p", f["uzun"] and f["video"]["dengeli"]["cozunurluk"] == "480p", str(f["video"]))
    kontrol("sahne süresi sınır dışı → 400", c.post("/api/basit/sahne/fiyatlar", json={"sure": 40}).status_code == 400)
