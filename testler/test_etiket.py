"""D: @etiket, numaralı/rollü referanslar, şablonlar."""


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    r = c.post("/api/teklif", json={"endpoint": "fal-ai/nano-banana/edit", "girdi": {"prompt": "@test_ayşe kafede kahve içiyor"},
                                    "referanslar": [{"yol": ctx["urun"], "rol": "nesne"}]})
    kontrol("@etiketli teklif", r.status_code == 200, r.text[:300])
    t = r.json()
    p = t.get("prompt", "")
    kontrol("@etiket kişiyi buldu (büyük/küçük harf duyarsız)", "SAME SINGLE person @Test_Ayşe" in p, p[-400:])
    kontrol("ek referans rolüyle numaralandı", "object/product reference" in p)
    r = c.post("/api/teklif", json={"endpoint": "fal-ai/flux/schnell", "girdi": {"prompt": "@Bilinmeyen biri, e-posta a@b.com"}})
    kontrol("bilinmeyen @ ve e-posta sorun çıkarmaz", r.status_code == 200 and "REFERENCES" not in r.json()["prompt"], r.text[:200])
    r = c.post("/api/teklif", json={"endpoint": "fal-ai/flux/schnell", "girdi": {"prompt": "@Test_Ayşe sahilde"}})
    kontrol("referans almayan modelde @kişi → anlaşılır hata", r.status_code == 400 and "almıyor" in r.text, r.text[:200])
    r = c.post("/api/beyin/fikir-teklif", json={"brief": "@Test_Ayşe için kapak", "fikir_sayisi": 2})
    kontrol("Fikir brief'indeki @ kişiyi görsel olarak ekledi", r.status_code == 200 and r.json()["endpoint"] == "openrouter/router/vision")
    # şablonlar
    s = c.post("/api/sablonlar", json={"ad": "Kafe sahnesi", "mod": "gorsel-duzenle", "endpoint": "fal-ai/nano-banana/edit",
                                       "girdi": {"prompt": "@Test_Ayşe kafede"}, "karakterler": [ctx["kid"]]})
    kontrol("şablon kaydedildi", s.status_code == 200)
    c.post("/api/sablonlar", json={"ad": "Kafe sahnesi", "endpoint": "fal-ai/nano-banana/edit", "girdi": {"prompt": "yeni"}})
    liste = c.get("/api/sablonlar").json()
    kontrol("aynı ad üzerine yazdı", len([x for x in liste if x["ad"] == "Kafe sahnesi"]) == 1 and liste[0]["girdi"]["prompt"] == "yeni")
    kontrol("adsız şablon reddedildi", c.post("/api/sablonlar", json={"endpoint": "x"}).status_code == 400)
    kontrol("şablon silindi", c.delete(f"/api/sablonlar/{liste[0]['id']}").status_code == 200 and
            not any(x["ad"] == "Kafe sahnesi" for x in c.get("/api/sablonlar").json()))
