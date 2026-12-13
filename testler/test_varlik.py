"""Varlık kiti (film planı adım 1) — sahte mod. test_uctan_uca.py içinden calistir(...) ile çağrılır."""


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    c.post("/api/ayarlar", json={"metin_kaynagi": "abonelik"})
    try:
        _calistir(c, kontrol, teklif_onay, bekle, ctx)
    finally:
        c.post("/api/ayarlar", json={"metin_kaynagi": "fal"})


def _calistir(c, kontrol, teklif_onay, bekle, ctx):
    kid = ctx["kid"]
    r = c.get("/api/varlik/secenekler")
    kontrol("varlık seçenekleri: 6 Türkçe ses", r.status_code == 200 and len(r.json()["sesler"]) == 6, r.text[:200])
    sid = r.json()["sesler"][3]["id"]
    r = c.get(f"/api/varlik/ses-onizleme/{sid}")
    kontrol("ses önizleme (sahte: url yok, hata yok)", r.status_code == 200 and "url" in r.json())
    kontrol("bilinmeyen ses önizlemesi 404", c.get("/api/varlik/ses-onizleme/yok").status_code == 404)

    r = c.post(f"/api/karakterler/{kid}/kit-cikar")
    kontrol("kimlik kartı fotoğraflardan çıkarıldı", r.status_code == 200 and r.json().get("kit", {}).get("kimlik"), r.text[:300])
    kit = r.json().get("kit", {})
    kontrol("cinsiyete göre ses atandı (Test Ayşe → kadın sesi)", kit.get("cinsiyet") == "kadın" and kit.get("ses_id") in
            {"oPC5I9GKjMReiaM29gjY", "aEJD8mYP0nuof1XHShVY", "MzfWWOj9g3sIKex1YFMV"}, str(kit))
    r = c.patch(f"/api/karakterler/{kid}/kit", json={"kimlik_tr": "uzun kahverengi saçlı, çilli", "kiyafet_tr": "kırmızı mont",
                                                       "ses_id": sid})
    kit = r.json().get("kit", {})
    kontrol("kimlik Türkçe düzeltme → İngilizcesi yazıldı", r.status_code == 200 and "çilli" in kit.get("kimlik_tr", "")
            and kit.get("kimlik") and kit.get("kiyafet"), str(kit)[:300])
    kontrol("geçersiz ses reddedildi", c.patch(f"/api/karakterler/{kid}/kit", json={"ses_id": "olmayan"}).status_code == 400)
    r = c.post(f"/api/karakterler/{kid}/ses-ornegi")
    kit = r.json().get("kit", {})
    kontrol("ses örneği (sahte, kredi yok) kaydedildi", r.status_code == 200 and kit.get("ses_ornegi", "").startswith("/veri/karakterler/")
            and kit.get("ses_ornegi_ses") == sid, r.text[:200])
    r = c.patch(f"/api/karakterler/{kid}/kit", json={"ses_id": "aEJD8mYP0nuof1XHShVY"})
    kontrol("ses değişince eski örnek silindi", not r.json()["kit"].get("ses_ornegi"))
    c.post(f"/api/karakterler/{kid}/ses-ornegi")   # hikâye testleri için yeni sesle örnek

    # karakter sayfası: ücretli kalite teklifinde fiyat; zincir kitte 'sayfa' alanını doldurur
    t, is_ = teklif_onay(c, f"/api/karakterler/{kid}/sayfa-teklif", {"kalite": "hizli"}, "karakter sayfası")
    if t:
        kontrol("sayfa istemi 3 panel + kusur içeriyor", "THREE equal panels" in t["prompt"] and "pores" in t["prompt"], t["prompt"][:200])
    k = next(x for x in c.get("/api/karakterler").json() if x["id"] == kid)
    kontrol("karakter sayfası kite kaydedildi (fotoğraflara karışmadı)", (k.get("kit") or {}).get("sayfa", "").startswith(f"/veri/karakterler/{kid}/sayfa_")
            and not any("sayfa_" in g for g in k["gorseller"]), str(k.get("kit"))[:300])
    r = c.post(f"/api/karakterler/{kid}/sayfa-teklif", json={"kalite": "hizli", "varyant": "Düğün"})
    kontrol("varyant kıyafetsiz reddedildi", r.status_code == 400)
    t, is_ = teklif_onay(c, f"/api/karakterler/{kid}/sayfa-teklif", {"kalite": "hizli", "varyant": "Düğün", "kiyafet_tr": "beyaz gelinlik"},
                         "kıyafet varyantı")
    if t:
        kontrol("varyant ana sayfayı referans alıyor", "main character sheet" in t["prompt"])
    k = next(x for x in c.get("/api/karakterler").json() if x["id"] == kid)
    kontrol("varyant kaydedildi", any(v["ad"] == "Düğün" and v["sayfa"] for v in (k.get("kit") or {}).get("varyantlar", [])))
    r = c.post(f"/api/karakterler/{kid}/sayfa-teklif", json={"kalite": "yok"})
    kontrol("bilinmeyen çizim kalitesi reddedildi", r.status_code == 400)

    # eşya / mekân
    r = c.post("/api/varliklar", json={"tur": "esya", "ad": "Kırmızı çanta", "tarif": "deri kırmızı el çantası, altın tokalı"})
    kontrol("eşya oluşturuldu + İngilizce tarif", r.status_code == 200 and r.json()["tarif_en"], r.text[:200])
    esya = r.json()["id"]
    r = c.post("/api/varliklar", json={"tur": "mekan", "ad": "Kafe", "tarif": "Paris'te nehir kenarı kafe, ahşap masalar"})
    mekan = r.json()["id"]
    kontrol("geçersiz varlık türü reddedildi", c.post("/api/varliklar", json={"tur": "x", "ad": "a"}).status_code == 400)
    t, _ = teklif_onay(c, f"/api/varliklar/{esya}/sayfa-teklif", {"kalite": "hizli"}, "eşya sayfası")
    if t:
        kontrol("eşya istemi 3 açı", "THREE times" in t["prompt"])
    t, _ = teklif_onay(c, f"/api/varliklar/{mekan}/sayfa-teklif", {"kalite": "hizli", "stil": "sinema"}, "mekân kartı")
    if t:
        kontrol("mekân kartı boş + ışık kaynakları", "No people" in t["prompt"] and "light sources" in t["prompt"])
    v = {x["id"]: x for x in c.get("/api/varliklar").json()}
    kontrol("eşya ve mekân sayfaları kaydedildi", v[esya].get("sayfa") and v[mekan].get("sayfa"), str(v)[:300])
    kontrol("tür süzgeci", all(x["tur"] == "mekan" for x in c.get("/api/varliklar", params={"tur": "mekan"}).json()))

    # stil testi: 4 stil → seç → stil referansı
    t, is_ = teklif_onay(c, "/api/varlik/stil-testi-teklif", {"sahne": "kafede kahve içen bir kadın", "kalite": "hizli",
                                                             "karakterler": [kid]}, "stil testi")
    stil = t and t.get("varlik", {}).get("id")
    if stil:
        sv = next(x for x in c.get("/api/varliklar").json() if x["id"] == stil)
        kontrol("stil testi 4 seçenek topladı", len(sv.get("secenekler") or []) == 4, str(sv)[:300])
        r = c.patch(f"/api/varliklar/{stil}", json={"sec": sv["secenekler"][1]["yol"]})
        kontrol("stil seçildi → referans", r.status_code == 200 and r.json()["sayfa"] == sv["secenekler"][1]["yol"]
                and r.json()["secilen_stil"] == "sinema")
        kontrol("olmayan seçenek reddedildi", c.patch(f"/api/varliklar/{stil}", json={"sec": "/veri/yok.png"}).status_code == 400)
    kontrol("tek stilli test reddedildi", c.post("/api/varlik/stil-testi-teklif", json={"sahne": "kafede kahve", "stiller": ["gercek"]}).status_code == 400)

    # film referans listesi (Seedance'e gidecek sıra): sayfa + kimlik fotoğrafı, eşya, mekân, stil
    ctx["varliklar"] = {"esya": esya, "mekan": mekan, "stil": stil}
    r = c.post("/api/varlik/referans-onizleme", json={"karakterler": [kid], "esyalar": [esya], "mekan": mekan, "stil": stil})
    j = r.json() if r.status_code == 200 else {}
    kontrol("referans listesi: sayfa, foto, eşya, mekân, stil sırasıyla", r.status_code == 200 and len(j.get("urller", [])) == 5
            and "character sheet" in j["satirlar"][0] and "STYLE" in j["satirlar"][-1], r.text[:400])
    kontrol("varlık silindi", c.delete(f"/api/varliklar/{esya}x").status_code in (200, 400))
