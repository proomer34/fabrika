"""Statik denetimler: CSS parantez dengesi (birleştirme kazaları), JS sözdizimi."""
import json, re, subprocess, shutil


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    kok = ctx["kok"]
    for css in sorted((kok / "arayuz").glob("*.css")):
        s = re.sub(r"/\*.*?\*/", "", css.read_text(), flags=re.S)
        s = re.sub(r'"[^"\n]*"|\'[^\'\n]*\'', "", s)
        derinlik, ilk_hata = 0, None
        for n, satir in enumerate(s.splitlines(), 1):
            for ch in satir:
                derinlik += (ch == "{") - (ch == "}")
                if derinlik < 0 and ilk_hata is None:
                    ilk_hata = n
            # @media içinde düz sınıf kuralı başlarsa derinlik 1 → normal; 2'de kalan @media tespiti için son denge yeter
        kontrol(f"{css.name}: süslü parantezler dengeli", derinlik == 0 and ilk_hata is None,
                f"son derinlik {derinlik}, ilk negatif satır {ilk_hata}")
    if shutil.which("node"):
        for js in sorted((kok / "arayuz").glob("*.js")):
            r = subprocess.run(["node", "--check", "--input-type=module"], input=js.read_text(), capture_output=True, text=True)
            kontrol(f"{js.name}: JS sözdizimi", r.returncode == 0, r.stderr[:300])

    # HEIC (iPhone) → tarayıcı gösteremez; yüklerken JPG'ye çevrilmeli
    import tempfile, pathlib
    t = pathlib.Path(tempfile.mkdtemp())
    png = t / "a.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x885533:s=320x400", "-frames:v", "1", str(png)])
    heic = t / "telefon.HEIC"
    subprocess.run(["sips", "-s", "format", "heic", str(png), "--out", str(heic)], capture_output=True)
    if heic.exists():
        r = c.post("/api/yukle", files={"dosya": ("IMG_0001.HEIC", heic.read_bytes(), "image/heic")})
        yol = r.json().get("yol", "")
        kontrol("HEIC yükleme → JPG", r.status_code == 200 and yol.endswith(".jpg") and c.get(yol).status_code == 200, r.text[:200])
        r = c.post(f"/api/karakterler/{ctx['kid']}/gorsel", files=[("dosyalar", ("IMG_0002.HEIC", heic.read_bytes(), "image/heic"))])
        kontrol("karakter fotoğrafı HEIC → JPG", r.status_code == 200 and r.json()["gorseller"][-1].endswith(".jpg"), r.text[:200])
        c.patch(f"/api/karakterler/{ctx['kid']}", json={"sil_gorsel": r.json()["gorseller"][-1]})

    # Şeffaf arka planlı başlangıç resmi → video teklifinde beyaz zemine oturtulur
    try:
        from PIL import Image
        im = Image.new("RGBA", (300, 400), (0, 0, 0, 0))
        for x in range(100, 200):
            for y in range(150, 250):
                im.putpixel((x, y), (200, 30, 30, 255))
        seffaf = t / "kesik.png"; im.save(seffaf)
        yol = c.post("/api/yukle", files={"dosya": ("kesik.png", seffaf.read_bytes(), "image/png")}).json()["yol"]
        r = c.post("/api/teklif", json={"endpoint": "minimax/h3-max-turbo/image-to-video", "girdi": {"prompt": "dönsün", "image_url": yol}})
        notlar = r.json().get("fiyat", {}).get("notlar", [])
        kontrol("şeffaf başlangıç resmi → beyaz zemin notu", r.status_code == 200 and any("şeffaf" in n for n in notlar), r.text[:300])
        kontrol("şeffaf resim düzleştirilmiş kopyayla gidiyor", "_zeminli" in r.json().get("prompt", "") + str(r.json().get("ozet", {})) + r.text, r.text[:300])
        r = c.post("/api/teklif", json={"endpoint": "fal-ai/nano-banana/edit", "girdi": {"prompt": "x", "image_urls": [yol]}})
        kontrol("resim modellerinde şeffaf resme dokunulmaz", not any("şeffaf" in n for n in r.json().get("fiyat", {}).get("notlar", [])))
    except ImportError:
        pass

    # 🎲 Bana fikir ver: yeni fikir döner (sahte modda yedek listeden)
    r = c.post("/api/basit/fikir", json={"tur": "video"})
    kontrol("Bana fikir ver cevap verir", r.status_code == 200 and len(r.json().get("fikir", "")) > 10, r.text[:200])
    # tek iş sorgusu (bekleme artık son 40 işe bakmıyor)
    hepsi = c.get("/api/isler", params={"limit": 1}).json()
    if hepsi:
        kontrol("/api/isler/{id} tek işi döndürür", c.get(f"/api/isler/{hepsi[0]['id']}").json()["id"] == hepsi[0]["id"])

    # 🎞️ Hikâyemi film yap: plan → ücretsiz kareler (her sahne AYRI dosya) → film (birleşik video + sahneler)
    import time as _t
    onceki_kaynak = c.get("/api/ayarlar").json().get("metin_kaynagi")
    c.post("/api/ayarlar", json={"metin_kaynagi": "abonelik"})   # hikâye planı ve nesne bulma abonelikten
    metin = "Parkta bir kız uçurtma uçuruyor. Sonra rüzgâr ipi koparıyor. Ardından uçurtmanın peşinden koşuyor."
    r = c.post("/api/hikaye/plan", json={"metin": metin})
    plan = r.json()
    kontrol("hikâye planı sahnelere böler", r.status_code == 200 and len(plan.get("sahneler", [])) >= 2, r.text[:300])

    def _bekle(iid):
        for _ in range(240):
            i = c.get(f"/api/isler/{iid}").json()
            if i["durum"] in ("tamamlandi", "hata"):
                return i
            _t.sleep(0.5)
        return i
    pr = c.post("/api/hikaye/projeler", json={"metin": metin, "plan": plan}).json()
    kontrol("hikâye projesi kaydedilir ve listede görünür", pr.get("id") and any(x["id"] == pr["id"] for x in c.get("/api/hikaye/projeler").json()))
    t = c.post("/api/hikaye/kareler-teklif", json={"plan": plan, "kalite": "ucretsiz", "proje": pr["id"]}).json()
    kontrol("ücretsiz kareler $0", t["fiyat"]["tutar"] == 0)
    i = _bekle(c.post(f"/api/onayla/{t['teklif_id']}").json()["is_id"])
    pj = c.get(f"/api/hikaye/projeler/{pr['id']}").json()
    kontrol("biten kareler projeye sahne sahne işlenir (yenilemede kaybolmaz)",
            all(pj["kareler"].get(s_["id"]) for s_ in plan["sahneler"]) and not pj["isler"]["kare"], json.dumps(pj.get("kareler"))[:300])
    kk = c.post("/api/hikaye/projeler", json={"id": pr["id"], "kare_ayarla": {plan["sahneler"][0]["id"]: None}}).json()
    kontrol("tek kare sıfırlanır, diğerleri kalır", plan["sahneler"][0]["id"] not in kk["kareler"] and len(kk["kareler"]) == len(plan["sahneler"]) - 1)
    r = c.post(f"/api/hikaye/kurtar/{i['id']}").json()
    kontrol("projeye bağlı iş kurtarılınca aynı proje döner", r.get("id") == pr["id"])
    c.delete(f"/api/hikaye/projeler/{pr['id']}")
    kontrol("proje silinir", c.get(f"/api/hikaye/projeler/{pr['id']}").status_code == 404)
    yollar = [d["yol"] for d in i.get("dosyalar", [])]
    kontrol("her sahnenin karesi ayrı dosya (üst üste yazılmıyor)", i["durum"] == "tamamlandi" and len(yollar) == len(plan["sahneler"])
            and len(set(yollar)) == len(yollar), str(i.get("hata")) + str(yollar))
    if i["durum"] == "tamamlandi":
        t = c.post("/api/hikaye/film-teklif", json={"plan": plan, "kareler": yollar, "kalite": "hizli"}).json()
        kontrol("film teklifi ücretli ve sahne sayısı kadar video adımı", t["fiyat"]["tutar"] > 0
                and sum(1 for a in t["adimlar"] if a.get("ad", "").startswith("Sahne ")) == len(plan["sahneler"]))
        i = _bekle(c.post(f"/api/onayla/{t['teklif_id']}").json()["is_id"])
        film = [d for d in i.get("dosyalar", []) if d.get("film")]
        kontrol("film tek videoda birleşti", i["durum"] == "tamamlandi" and len(film) == 1, str(i.get("hata")))
    # Dönüştür: karedeki değiştirilebilir nesneler
    r = c.post("/api/donustur/nesneler", json={"kare": yollar[0] if yollar else ""})
    kontrol("nesne bulma kutu + öneri döndürür", r.status_code == 200 and r.json()["nesneler"] and r.json()["nesneler"][0]["oneriler"], r.text[:300])
    c.post("/api/ayarlar", json={"metin_kaynagi": onceki_kaynak or "fal"})
    # 3D sahne: devrik masa + yeni pozlar
    r = c.post("/api/taslak/islemler", json={"sahne": {"nesneler": []}, "islemler": [
        {"islem": "ekle", "tur": "masa", "ad": "Masa", "konum": [0, 0]}, {"islem": "devir", "ad": "Masa", "devrik": "on"},
        {"islem": "ekle", "tur": "insan", "ad": "Ali", "konum": [0, -1], "poz": "comelmis"}]})
    j = r.json()
    kontrol("3D: masa devrilir, çömelme pozu kabul edilir", r.status_code == 200 and any(x.get("islem") == "devir" for x in j.get("islemler", []))
            and any(x.get("poz") == "comelmis" for x in j.get("islemler", [])), r.text[:300])
