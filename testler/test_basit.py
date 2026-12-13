# Basit mod: seçimler → doğru model + şemaya uygun ayarlar; Pro ile aynı teklif yolu.
def calistir(c, kontrol, teklif_onay, bekle, ctx):
    s = c.get("/api/basit/secenekler").json()
    kontrol("basit seçenekleri (stil/çekim/ışık/oran/kamera/kalite)",
            len(s["stiller"]) >= 12 and len(s["cekimler"]) >= 6 and len(s["isiklar"]) >= 5 and len(s["kamera"]) >= 10
            and {"resim", "video"} <= set(s["kaliteler"]))
    p = c.post("/api/basit/plan", json={"tur": "video", "ne": "kedi esniyor", "kalite": "hizli", "kamera": "orbit",
                                        "stil": "sinema", "cekim": "yuz", "isik": "altin", "oran": "9:16", "sure": 6}).json()
    kontrol("video planı: yazıdan video modeli + oran/süre/çözünürlük", p["mod"] == "video" and p["girdi"].get("aspect_ratio") == "9:16"
            and str(p["girdi"].get("duration")).startswith("6") and "resolution" in p["girdi"] and p["kamera"] == "orbit", str(p)[:300])
    kontrol("prompt'a çekim + stil + ışık tarifi eklendi", all(x in p["girdi"]["prompt"] for x in ("close-up", "cinematic", "golden hour")))
    p = c.post("/api/basit/plan", json={"tur": "video", "ne": "x", "baslangic": ctx["urun"]}).json()
    kontrol("resimden başlayan video → görselden video", p["mod"] == "gorselden-video" and ctx["urun"] in str(p["girdi"]))
    p = c.post("/api/basit/plan", json={"tur": "video", "ne": "x", "karakterler": [ctx["kid"]]}).json()
    kontrol("kişili video → referanslı video", p["mod"] == "referansli-video" and p["karakterler"] == [ctx["kid"]])
    p = c.post("/api/basit/plan", json={"tur": "resim", "ne": "x", "kalite": "dengeli", "referanslar": [{"yol": ctx["urun"], "rol": "nesne"}]}).json()
    kontrol("ürünlü resim → düzenleme modeli", p["mod"] == "gorsel-duzenle")
    p = c.post("/api/basit/plan", json={"tur": "resim", "ne": "x", "kalite": "ucretsiz"}).json()
    kontrol("ücretsiz resim → ChatGPT planı", p["codex"] is True)
    kontrol("boş istek anlaşılır hata", c.post("/api/basit/plan", json={"tur": "resim", "ne": " "}).status_code == 400)
    kontrol("videoda ücretsiz kalite yok", c.post("/api/basit/plan", json={"tur": "video", "ne": "x", "kalite": "ucretsiz"}).status_code == 400)
    for tur, g in (("video", {}), ("video", {"baslangic": ctx["urun"]}), ("video", {"karakterler": [ctx["kid"]]}), ("resim", {})):
        f = c.post("/api/basit/fiyatlar", json={"tur": tur, "ne": "x", **g}).json()
        t = [f[k]["tutar"] for k in ("hizli", "dengeli", "eniyi")]
        kontrol(f"kalite kademeleri fiyat sırasında ({tur} {list(g) or 'yazı'})", None not in t and t == sorted(t), str(f))
    t, is_ = teklif_onay(c, "/api/basit/teklif", {"tur": "resim", "ne": "deniz kenarında fener", "kalite": "hizli", "stil": "suluboya", "oran": "16:9"}, "Basit resim")
    if t:
        kontrol("basit teklif = normal satın alma onayı (fiyat + plan)", (t["fiyat"]["tutar"] or 0) > 0 and t["plan"]["endpoint"] and "watercolor" in t["prompt"])
    if is_:
        kontrol("basit resim üretildi", any((d.get("tip") or "").startswith("image") for d in is_["dosyalar"]))
    t, is_ = teklif_onay(c, "/api/basit/teklif", {"tur": "resim", "ne": "fener", "kalite": "ucretsiz", "adet": 2}, "Basit resim (ücretsiz)")
    if t:
        kontrol("ücretsiz resim $0", t["fiyat"]["tutar"] == 0)
    t, is_ = teklif_onay(c, "/api/basit/teklif", {"tur": "video", "ne": "fener", "kalite": "hizli", "kamera": "dolly-in", "sure": 5}, "Basit video")
    if t:
        kontrol("basit video teklifinde kamera hareketi prompt'ta", "dolly-in" in t["prompt"])
    # İsteği modele anlatma (abonelikle, ücretsiz) + düzeltmeler
    c.post("/api/ayarlar", json={"metin_kaynagi": "abonelik"})
    t = c.post("/api/basit/teklif", json={"tur": "resim", "ne": "kırmızı şemsiyeli kadın", "kalite": "hizli",
                                         "stil": "suluboya", "duzeltmeler": ["daha aydınlık olsun"]}).json()
    kontrol("basit: istek abonelikle modele anlatıldı ($0 ek ücret)", (t.get("anlatim") or "").startswith("Sahte iyileştirilmiş")
            and t["prompt"].startswith("Sahte iyileştirilmiş") and "watercolor" in t["prompt"], str(t)[:300])
    kontrol("düzeltme isteği anlatıma gitti", "daha aydınlık" in t["anlatim"])
    t2 = c.post("/api/basit/teklif", json={"tur": "resim", "ne": "kırmızı şemsiyeli kadın", "kalite": "hizli", "anlat": False}).json()
    kontrol("anlatma kapalıysa kullanıcının cümlesi gider", t2["prompt"].startswith("kırmızı şemsiyeli kadın") and not t2.get("anlatim"))
    c.post("/api/ayarlar", json={"metin_kaynagi": "fal"})
    t3 = c.post("/api/basit/teklif", json={"tur": "resim", "ne": "fener", "kalite": "hizli", "duzeltmeler": ["daha yakın"]}).json()
    kontrol("abonelik kapalıyken düzeltme prompt'a eklenir", "Changes: daha yakın" in t3["prompt"] and not t3.get("anlatim"))
    # başlangıç resmi + kişi/ürün birlikte (kullanıcı hatası 30 Kas): referanslı videoya geç, teklif hatasız
    for kal in ("hizli", "dengeli", "eniyi"):
        r = c.post("/api/basit/teklif", json={"tur": "video", "ne": "x", "kalite": kal, "baslangic": ctx["urun"],
                                             "karakterler": [ctx["kid"]], "referanslar": [{"yol": ctx["urun"], "rol": "nesne"}], "anlat": False})
        kontrol(f"başlangıç resmi + kişi + ürün birlikte teklif verir ({kal})", r.status_code == 200 and r.json()["plan"]["mod"] == "referansli-video"
                and any(x["rol"] == "sahne" for x in r.json()["plan"]["referanslar"]), r.text[:300])
