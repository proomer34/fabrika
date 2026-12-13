"""E: klasör, favori, arama, filtre, toplu işlem, zip, detay."""
import io
import zipfile


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    hepsi = c.get("/api/isler", params={"limit": 500}).json()
    gorsel = [i for i in hepsi if i["durum"] == "tamamlandi" and any((d.get("tip") or "").startswith("image") for d in i["dosyalar"])]
    kontrol("tamamlanmış görsel işler var", len(gorsel) >= 3)
    a, b, x = gorsel[0], gorsel[1], gorsel[2]
    r = c.patch(f"/api/isler/{a['id']}", json={"klasor": "Kampanya 1", "favori": True})
    kontrol("klasör + favori ayarlandı", r.status_code == 200 and r.json()["klasor"] == "Kampanya 1" and r.json()["favori"] == 1)
    c.post("/api/isler/toplu", json={"idler": [b["id"]], "klasor": "Kampanya 1"})
    k = c.get("/api/klasorler").json()
    kontrol("klasör listesi + sayılar", {"ad": "Kampanya 1", "adet": 2} in k["klasorler"] and k["favori"] >= 1, str(k))
    kontrol("klasör filtresi", {i["id"] for i in c.get("/api/isler", params={"klasor": "Kampanya 1"}).json()} == {a["id"], b["id"]})
    kontrol("favori filtresi", [i["id"] for i in c.get("/api/isler", params={"favori": True}).json()] == [a["id"]])
    kontrol("klasörsüz filtresi", all(not i.get("klasor") for i in c.get("/api/isler", params={"klasor": "-"}).json()))
    kelime = (x["baslik"] or "").split()[0] if x["baslik"] else "x"
    bulunan = c.get("/api/isler", params={"q": kelime}).json()
    kontrol(f"arama ('{kelime}')", any(i["id"] == x["id"] for i in bulunan) and len(bulunan) <= len(hepsi))
    kontrol("tür filtresi: görsel", all(any((d.get("tip") or "").startswith("image") or d.get("yol", "").endswith((".png", ".jpg"))
                                         for d in i["dosyalar"]) for i in c.get("/api/isler", params={"tur": "gorsel"}).json()))
    kontrol("tür filtresi: video", all(any("video" in (d.get("tip") or "") or d.get("yol", "").endswith(".mp4") for d in i["dosyalar"])
                                        for i in c.get("/api/isler", params={"tur": "video"}).json()))
    c.post("/api/isler/toplu", json={"idler": [a["id"], b["id"]], "klasor": "", "favori": False})
    kontrol("toplu: klasörden çıkar + favori kaldır", c.get("/api/klasorler").json()["klasorler"] == [] or
            all(x["ad"] != "Kampanya 1" for x in c.get("/api/klasorler").json()["klasorler"]))
    d = c.get(f"/api/isler/{a['id']}").json()
    kontrol("detay: adımlar + girdi", d["adimlar"] and "girdi" in d["adimlar"][0], str(d)[:200])
    yollar = [d["yol"] for i in (a, b) for d in i["dosyalar"] if d.get("yol")]
    r = c.post("/api/zip", json={"yollar": yollar + ["/veri/../.env", "/veri/yok.png", "/etc/passwd"]})
    ok = r.status_code == 200
    adlar = zipfile.ZipFile(io.BytesIO(r.content)).namelist() if ok else []
    kontrol("zip: seçili dosyalar, kaçış/olmayan yollar atlandı", ok and len(adlar) == len(yollar) and ".env" not in adlar, str(adlar))
    kontrol("boş zip reddedildi", c.post("/api/zip", json={"yollar": ["/veri/../.env"]}).status_code == 400)
    kontrol("özet limit alanı", "limit" in c.get("/api/ozet").json())
