"""3D Taslak sohbeti + kil kütüphanesi + nesne referansları (test_uctan_uca.py içinden; SAHTE mod, CLI çağrılmaz)."""
import base64
import json
import subprocess


def _kareler(klasor, n=25):
    klasor.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=24",
                    "-frames:v", str(n), "-q:v", "5", str(klasor / "f_%04d.jpg")], check=True)
    return [("kareler", (f.name, f.read_bytes(), "image/jpeg")) for f in sorted(klasor.glob("f_*.jpg"))]


def _n(tur, ad, p, yon_q=(0, 0, 0, 1), **ek):
    return {"tur": tur, "ad": ad, "A": {"p": list(p), "q": list(yon_q), "s": [1, 1, 1]}, "B": None, "yuru": False, **ek}


def _ops(r, islem):
    return [x for x in r["islemler"] if x["islem"] == islem]


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    veri = ctx["veri"]
    sohbet = lambda govde: c.post("/api/taslak/sohbet", json=govde, timeout=60)

    t = c.get("/api/sahne/turler").json()
    turler = {x["id"]: x for x in t["turler"]}
    kontrol(f"kil kütüphanesi: {len(turler)} tür", len(turler) >= 25 and {"sandalye", "kanepe", "kapi", "pencere", "yol", "bina",
            "lamba", "kopek", "kedi", "tezgah", "yatak", "bisiklet", "merdiven", "telefon"} <= set(turler))
    kontrol("pozlar", set(t["pozlar"]) == {"ayakta", "oturuyor", "el_salliyor", "kosuyor", "telefon", "oturuyor_telefon", "telefonla_konusuyor", "comelmis", "isaret_ediyor", "eller_havada", "itiyor"}, str(t["pozlar"]))
    kontrol("6 şablon", {s["id"] for s in t["sablonlar"]} >= {"oda", "sokak", "kafe", "sinif", "sinav_salonu", "araba_ici"})

    # şablonlar hatasız yükleniyor (çakışma / bilinmeyen tür yok)
    for s in t["sablonlar"]:
        r = c.post("/api/taslak/islemler", json={"sahne": {}, "islemler": [{"islem": "sablon", "ad": s["id"]}]}).json()
        ekle = _ops(r, "ekle")
        kontrol(f"şablon {s['id']}: {len(ekle)} nesne, temiz", len(ekle) == s["nesne"] and not r["notlar"] and
                r["islemler"][0]["islem"] == "temizle" and _ops(r, "kamera"), str(r["notlar"])[:200])

    # sahte sohbet: kafe + iki kişi + kamera
    r = sohbet({"sahne": {}, "mesajlar": [{"rol": "user", "metin": "kafe kur, iki kişi masada, kamera karşıdan"}]})
    kontrol("sohbet (sahte) 200", r.status_code == 200, r.text[:300])
    r = r.json()
    kisiler = [x for x in _ops(r, "ekle") if x["tur"] == "insan"]
    sandalye = next(x for x in _ops(r, "ekle") if x["ad"] == "Sandalye 1a")
    kontrol("kafe + iki oturan kişi", len(_ops(r, "ekle")) == 15 and len(kisiler) == 2 and all(k["poz"] == "oturuyor" for k in kisiler))
    kontrol("oturan kişi sandalyenin yerinde (çakışma muafiyeti)", kisiler[0]["p"] == sandalye["p"] and not r["notlar"], str(r["notlar"]))
    kontrol("kamera işlemi normalize (p/t/fov)", _ops(r, "kamera") and set(_ops(r, "kamera")[-1]["A"]) == {"p", "t", "fov"})
    kontrol("cevap + özet prompt + süre", r["cevap"] and r["ozet_prompt"] and r["aksiyon_prompt"] and "sure_sn" in r
            and r["saglayici"] in ("claude", "codex"))
    fincan = next(x for x in _ops(r, "ekle") if x["tur"] == "fincan")
    kontrol("küçük eşya masanın üstüne oturdu (y=0.75)", abs(fincan["p"][1] - 0.75) < 0.01, str(fincan["p"]))

    # doğrulama: bilinmeyen tür, sınır, çakışma, zemine oturtma, kırpma
    sahne = {"sure": 5, "oran": "9:16", "nesneler": [_n("masa", "Masa", [0, 0, -1]), _n("insan", "Ali", [3, 0, 0])]}
    ham = json.dumps({"cevap": "tamam", "ozet_prompt": "x", "islemler": [
        {"islem": "ekle", "tur": "ufo", "ad": "Uçan daire"},
        {"islem": "ekle", "tur": "kutu", "ad": "Uzak", "konum": [99, -500]},
        {"islem": "ekle", "tur": "kutu", "ad": "Çakışan", "konum": [0, -1]},
        {"islem": "ekle", "tur": "insan", "ad": "Havada", "konum": [-3, 4, 2]},
        {"islem": "ekle", "tur": "telefon", "ad": "Telefon", "konum": [0.2, -1]},
        {"ekle": {"tur": "sandalye", "ad": "Kısa biçim", "konum": [-3, -3], "olcek": 500}},
        {"islem": "tasi", "ad": "Yok böyle", "konum": [0, 0]},
        {"islem": "dondur", "ad": "ali", "bak": "Masa"},
        {"islem": "hareket", "ad": "Ali", "hedef": [3, 4]},
        {"islem": "sure", "sn": 99}, {"islem": "oran", "deger": "4:3"},
        {"islem": "kamera", "A": {"konum": [0, -5, 200], "bakis": [0, 1, 0], "mm": 1}},
        "çöp",
    ]}, ensure_ascii=False)
    r = sohbet({"sahne": sahne, "mesajlar": [{"rol": "user", "metin": "test"}], "sahte_cevap": [ham]}).json()
    e = {x["ad"]: x for x in _ops(r, "ekle")}
    notlar = " | ".join(r["notlar"])
    kontrol("bilinmeyen tür atlandı ve belirtildi", "ufo" in notlar and not any(x.get("tur") == "ufo" for x in r["islemler"]), notlar)
    kontrol("sınır dışı konum ±30 m'ye kırpıldı", e["Uzak"]["p"][0] == 30 and e["Uzak"]["p"][2] == -30, str(e["Uzak"]["p"]))
    cak = e["Çakışan"]["p"]
    kontrol("çakışan kutu masanın dışına kaydırıldı", (abs(cak[0]) >= 1.19 or abs(cak[2] + 1) >= 0.89) and "Çakışan" in notlar, str(cak))
    kontrol("insan zemine oturtuldu (y=0)", e["Havada"]["p"][1] == 0, str(e["Havada"]["p"]))
    kontrol("telefon masanın üstünde", abs(e["Telefon"]["p"][1] - 0.78) < 0.01, str(e["Telefon"]["p"]))
    kontrol("kısa biçim işlem kabul + ölçek 10'a kırpıldı", e.get("Kısa biçim", {}).get("s") == [10, 10, 10], str(e.get("Kısa biçim")))
    kontrol("bilinmeyen ad atlandı", "Yok böyle" in notlar)
    d = _ops(r, "dondur")[0]
    kontrol("bak: Ali masaya döndü (≈ -108°)", d["ad"] == "Ali" and abs(d["yon"] + 108.4) < 1, str(d))
    h = _ops(r, "hareket")[0]
    kontrol("hareket: B + yürüyüş + gidiş yönüne dönüş", h["B"]["p"] == [3, 0, 4] and h["yuru"] and h["yonA"] == 0, str(h))
    kontrol("süre 15'e kırpıldı", _ops(r, "sure")[0]["sn"] == 15)
    kontrol("geçersiz oran atlandı", not _ops(r, "oran") and "4:3" in notlar)
    k = _ops(r, "kamera")[0]["A"]
    kontrol("kamera kırpıldı", k["p"][1] >= 0.1 and k["p"][2] == 40 and k["fov"] <= 90, str(k))
    kontrol("metin işlem atlandı", "Anlaşılmayan" in notlar)

    # tasi: masa taşınınca üstündeki telefon da gelsin
    sahne2 = {"nesneler": [_n("masa", "Masa", [0, 0, -1]), _n("telefon", "Telefon", [0.2, 0.78, -1])]}
    r = c.post("/api/taslak/islemler", json={"sahne": sahne2, "islemler": [{"islem": "tasi", "ad": "masa", "kaydir": [2, 0]}]}).json()
    kontrol("masa sağa alındı, telefon da geldi", [x["ad"] for x in r["islemler"]] == ["Masa", "Telefon"] and
            r["islemler"][1]["p"] == [2.2, 0.78, -1], str(r))

    # grup taşıma: masa önce taşınınca ara adımda sandalyeyle çakışır; çözüm sonda yapıldığı için kimse itilmez
    grup = {"nesneler": [_n("masa", "Masa", [0, 0, -1]), _n("sandalye", "Sandalye", [1.05, 0, -1]), _n("insan", "Ali", [1.05, 0, -1], poz="oturuyor")]}
    r = c.post("/api/taslak/islemler", json={"sahne": grup, "islemler": [
        {"islem": "tasi", "ad": "Masa", "kaydir": [1, 0]}, {"islem": "tasi", "ad": "Sandalye", "kaydir": [1, 0]},
        {"islem": "tasi", "ad": "Ali", "kaydir": [1, 0]}]}).json()
    kontrol("grup taşıma: ara çakışma kimseyi itmedi", not r["notlar"] and [x["p"][0] for x in r["islemler"]] == [1, 2.05, 2.05], str(r))
    r = c.post("/api/taslak/islemler", json={"sahne": grup, "islemler": [{"islem": "tasi", "ad": "Masa", "kaydir": [1, 0]}]}).json()
    kontrol("tek başına taşınan masa sandalyeye girince kaydırıldı", r["notlar"] and r["islemler"][0]["p"][0] != 1, str(r))

    # bozuk JSON → bir kez yeniden sorulur
    gecerli = json.dumps({"cevap": "düzeldi", "islemler": [{"islem": "ekle", "tur": "masa", "konum": [0, 0]}]})
    r = sohbet({"sahne": {}, "mesajlar": [{"rol": "user", "metin": "x"}], "sahte_cevap": ["Tabii! İşte sahne: masa ekledim.", gecerli]})
    kontrol("geçersiz JSON → yeniden sorma → başarı", r.status_code == 200 and r.json()["cevap"] == "düzeldi"
            and len(_ops(r.json(), "ekle")) == 1, r.text[:200])
    r = sohbet({"sahne": {}, "mesajlar": [{"rol": "user", "metin": "x"}], "sahte_cevap": ["bozuk", "yine {bozuk"]})
    kontrol("iki kez bozuk → anlaşılır hata (502)", r.status_code == 502 and "JSON" in r.json()["detail"], r.text[:200])
    kontrol("boş mesaj reddedildi", sohbet({"sahne": {}, "mesajlar": []}).status_code == 400)
    kontrol("kod bloklu cevap okunur", sohbet({"sahne": {}, "mesajlar": [{"rol": "user", "metin": "x"}],
                                               "sahte_cevap": ["```json\n" + gecerli + "\n```"]}).status_code == 200)

    # ekran görüntüsü: geçici dosyaya yazılır, sonra silinir
    png = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=gray:s=288x512", "-frames:v", "1",
                          "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
    r = sohbet({"sahne": {}, "mesajlar": [{"rol": "user", "metin": "masa ekle"}],
                "ekran": "data:image/png;base64," + base64.b64encode(png).decode()})
    kalan = list((veri / "taslak" / "_ekran").glob("*")) if (veri / "taslak" / "_ekran").exists() else []
    kontrol("ekran görüntüsüyle sohbet + geçici dosya silindi", r.status_code == 200 and not kalan, r.text[:200])

    # referans: @etiket ile karakter atama
    kar = next(k for k in c.get("/api/karakterler").json() if k["id"] == ctx["kid"])
    etiket = kar["ad"].replace(" ", "_")
    sahne3 = {"nesneler": [_n("insan", "Ayşe", [-1, 0, 0]), _n("araba", "Araba", [2, 0, -2])]}
    r = sohbet({"sahne": sahne3, "mesajlar": [{"rol": "user", "metin": f"Ayşe @{etiket} olsun, @Yokkişi de"}]}).json()
    refs = _ops(r, "referans")
    kontrol("sohbetten referans atandı (@etiket → karakter id)", refs and refs[0]["referans"]["karakter"] == ctx["kid"]
            and refs[0]["referans"]["rol"] == "kimlik", str(r)[:300])
    kontrol("bilinmeyen @kişi atlandı", any("Yokkişi" in n for n in r["notlar"]), str(r["notlar"]))
    gorsel = ctx["urun"]
    r = c.post("/api/taslak/islemler", json={"sahne": sahne3, "islemler": [
        {"islem": "referans", "ad": "Araba", "gorsel": gorsel, "rol": "nesne"},
        {"islem": "referans", "ad": "Araba", "gorsel": "/veri/yok.png"}]}).json()
    kontrol("görsel referansı atandı; olmayan görsel reddedildi", r["islemler"][0]["referans"] == {"gorsel": gorsel, "rol": "nesne"}
            and len(r["islemler"]) == 1 and r["notlar"])

    # kaydet / getir: referans + ekran konumu + sohbet geçmişi saklanır
    sahne_ref = {"sure": 1, "oran": "9:16", "kamera": {"A": None, "B": None}, "nesneler": [
        _n("insan", "Ayşe", [-1, 0, 0], referans={"karakter": ctx["kid"], "ad": kar["ad"], "gorsel": kar["gorseller"][0], "rol": "kimlik"},
           ekran={"x": 0.25, "y": 0.6, "uzaklik": 5.2, "gorunur": True}, poz="el_salliyor"),
        _n("araba", "Araba", [2, 0, -2], referans={"gorsel": gorsel, "rol": "nesne"}, ekran={"x": 0.8, "y": 0.5, "uzaklik": 8, "gorunur": True}),
        _n("insan", "Garson", [0, 0, -1]),
        _n("sandalye", "Sandalye", [1, 0, 1])]}
    gecmis = [{"rol": "user", "metin": "kafe kur"}, {"rol": "assistant", "metin": "Kuruldu.", "sure_sn": 3.2, "model": "claude sonnet"}]
    r = c.post("/api/taslak/kaydet", data={"ad": "Referanslı", "fps": "24", "sahne": json.dumps(sahne_ref), "sohbet": json.dumps(gecmis)},
               files=_kareler(veri / "_girdi" / "sahne_kil"))
    kontrol("referanslı taslak kaydedildi", r.status_code == 200, r.text[:200])
    tid = r.json()["id"]
    g = c.get(f"/api/taslak/{tid}").json()
    kontrol("getir: referans, poz ve sohbet geri geldi", g["sahne"]["nesneler"][0]["referans"]["karakter"] == ctx["kid"]
            and g["sahne"]["nesneler"][0]["poz"] == "el_salliyor" and g["sohbet"] == gecmis, str(g)[:300])
    kontrol("liste sohbeti taşımıyor", all("sohbet" not in x for x in c.get("/api/taslak/liste").json()))

    # anahtar kare: kil kare = Image 1, karakter fotoğrafları sonra, görsel referansı en son; eşleme cümleleri prompt'ta
    tk, is_ = teklif_onay(c, "/api/taslak/kare-teklif", {"taslak_id": tid, "sahne_tarifi": "a cafe terrace", "adet": 1},
                          "referanslı anahtar kare")
    if tk:
        p = tk["prompt"]
        n_foto = len(kar["gorseller"][:5])
        ilk = "Image 2" if n_foto == 1 else f"Images 2-{1 + n_foto}"
        kontrol("prompt: kil kilidi + numaralı referanslar + eşleme", "ONLY source of truth" in p and f"{ilk}: identity photos" in p
                and f"Image {2 + n_foto}: object/product reference @Araba" in p and "OBJECT MAPPING" in p, p[:600])
        kontrol("eşleme: soldaki manken → @kişi, araba → görsel", f"the clay person mannequin 'Ayşe' (left side of the frame, about 5.2 m "
                f"from the camera) must become @{etiket}" in p and "the clay car 'Araba' (right side of the frame" in p and "@Araba" in p, p[-700:])
        kontrol("referanssız Garson eşlemede yok", "'Garson'" not in p)
        kontrol("referans sayısı", tk.get("referans_sayisi") == n_foto + 1, str(tk.get("referans_sayisi")))
    if is_:
        d = c.get(f"/api/isler/{is_['id']}").json()
        urller = d["adimlar"][0]["girdi"]["image_urls"]
        kontrol("image_urls sırası: kil kare, kişi fotoğrafları, araba görseli", urller[0].endswith("ilk_kare.jpg")
                and urller[1:1 + len(kar["gorseller"][:5])] == kar["gorseller"][:5] and urller[-1] == gorsel and
                len(urller) == 2 + len(kar["gorseller"][:5]), str(urller))
        kare = is_["dosyalar"][0]["yol"] if is_["durum"] == "tamamlandi" else None
    else:
        kare = None
    # video: anahtar kare yoksa referans gidemez → uyarı; varsa kimlik cümlesi
    tv = c.post("/api/taslak/video-teklif", json={"taslak_id": tid, "aksiyon": "she waves"}).json()
    kontrol("video (kare yok): tek görsel uyarısı", any("TEK görsel" in n for n in tv["fiyat"]["notlar"]), str(tv["fiyat"]["notlar"]))
    if kare:
        tv = c.post("/api/taslak/video-teklif", json={"taslak_id": tid, "aksiyon": "she waves", "kare": kare}).json()
        kontrol("video (kare var): kimlik cümlesi, uyarı yok", f"'Ayşe' is @{etiket}" in tv["prompt"]
                and not any("TEK görsel" in n for n in tv["fiyat"]["notlar"]), tv["prompt"][:300])

    # eski biçimli taslak (yeni alanlar yok) hâlâ açılıyor ve eski yol çalışıyor
    eski = {"sure": 1, "oran": "9:16", "nesneler": [{"tur": "insan", "ad": "İnsan 1", "A": {"p": [0, 0, 0], "q": [0, 0, 0, 1], "s": [1, 1, 1]},
                                                     "B": None, "yuru": False}]}
    r = c.post("/api/taslak/kaydet", data={"ad": "Eski", "sahne": json.dumps(eski)}, files=_kareler(veri / "_girdi" / "sahne_kil2"))
    te = r.json()["id"]
    g = c.get(f"/api/taslak/{te}").json()
    kontrol("eski biçim açılıyor (sohbet boş)", g["sahne"]["nesneler"][0]["tur"] == "insan" and g.get("sohbet") == [])
    tk = c.post("/api/taslak/kare-teklif", json={"taslak_id": te, "sahne_tarifi": "x", "karakterler": [ctx["kid"]]}).json()
    kontrol("eski biçim: eski referans yolu (Images 2-2, eşleme yok)", "Images 2-2" in tk["prompt"] and "OBJECT MAPPING" not in tk["prompt"])
    r = sohbet({"sahne": eski, "mesajlar": [{"rol": "user", "metin": "masa ekle"}]})
    kontrol("eski biçim sahneyle sohbet", r.status_code == 200 and _ops(r.json(), "ekle"))
    for x in (tid, te):
        c.delete(f"/api/taslak/{x}")
