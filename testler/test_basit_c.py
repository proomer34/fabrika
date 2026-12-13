# Basit mod: ürün videosu / kapak / hazır tarif akışlarının ücretsiz fiyat tahminleri (teklif oluşturmaz).
def calistir(c, kontrol, teklif_onay, bekle, ctx):
    kisa = "Bunu bir haftadır kullanıyorum, bayıldım!"
    r = c.post("/api/basit/urun-fiyatlar", json={"senaryo": kisa})
    f = r.json() if r.status_code == 200 else {}
    kontrol("ürün videosu fiyatları: 3 konuşan model + 2 kendi sesli model", r.status_code == 200
            and len(f.get("avatar", {})) == 3 and len(f.get("veo", {})) == 2, r.text[:300])
    kontrol("kısa metin kendi sesli modele sığar", f.get("veo_sigar") is True and f["sure"] < 8.5)
    kontrol("konuşan model fiyatı süreye göre (> 0)", any((v.get("tutar") or 0) > 0 for v in f.get("avatar", {}).values()), str(f)[:300])
    uzun = c.post("/api/basit/urun-fiyatlar", json={"senaryo": kisa * 6}).json()
    kontrol("uzun metin: kendi sesli model sığmaz, konuşan model daha pahalı",
            uzun["veo_sigar"] is False and uzun["veo"]["veo-lite"]["tutar"] is None
            and (uzun["avatar"]["kling-avatar"]["tutar"] or 0) > (f["avatar"]["kling-avatar"]["tutar"] or 0), str(uzun)[:300])
    once = c.get("/api/ozet").json()
    t = c.get("/api/basit/tarif-fiyatlar").json()
    tarifler = c.get("/api/tarifler").json()
    kontrol("her tarifin tahmini fiyatı var", set(t) == {x["id"] for x in tarifler} and all(v["tutar"] for v in t.values()), str(t)[:300])
    kontrol("fiyat tahmini harcama yazmaz", c.get("/api/ozet").json()["ay_toplami"] == once["ay_toplami"])
