"""Sekans filmi (PLAN_FILM v2 adım 2–9) — sahte mod, hiçbir ücretli istek gitmez."""
import json
import time


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    # GÜVENLİK: bu test yalnız sahte sunucuda koşar (11 Ara: gerçek sunucuya yanlışlıkla bağlanıldı → ayarlar/karakter yazıldı)
    try:
        sahte = c.get("/api/ozet").json().get("sahte")
    except Exception:
        sahte = None
    if sahte is not True:
        raise SystemExit("DUR: sunucu sahte modda değil (/api/ozet sahte != true). Testi FABRIKA_SAHTE=1 ve gerçek sunucudan "
                         "farklı bir portla (ör. TEST_PORT=8822) çalıştır.")
    c.post("/api/ayarlar", json={"metin_kaynagi": "abonelik"})
    try:
        _birim(kontrol, ctx)
        _calistir(c, kontrol, teklif_onay, bekle, ctx)
    finally:
        c.post("/api/ayarlar", json={"metin_kaynagi": "fal"})


def _birim(kontrol, ctx):
    import os
    import sys
    os.environ["FABRIKA_SAHTE"] = "1"   # birim testi ayrı, geçici veri klasörüyle (gerçek veriye dokunmaz)
    os.environ["FABRIKA_VERI"] = str(ctx["veri"] / "_birim")
    sys.path.insert(0, str(ctx["kok"]))
    import importlib
    importlib.import_module("sunucu")   # önce sunucu (modüller onu içe aktarır)
    film = importlib.import_module("film")
    kontrol("yasak kelimeler temizlendi", film.temizle("a perfect 8k masterpiece shot, ultra realistic") == "a shot,")
    cek = film.cekimleri_duzelt([{"bas": 5, "son": 9, "aksiyon": "b"}, {"bas": 0, "son": 3, "aksiyon": "a"}], 12)
    kontrol("çekimler sıralandı ve 0..süre boşluksuz", cek[0]["aksiyon"] == "a" and cek[0]["bas"] == 0 and cek[1]["bas"] == cek[0]["son"]
            and cek[-1]["son"] == 12, str(cek))
    ob = film.obekler([{"t0": 0, "t1": .3, "metin": "Dur!"}, {"t0": .3, "t1": .6, "metin": "Bir"}, {"t0": .6, "t1": .9, "metin": "dakika"},
                       {"t0": 3, "t1": 3.4, "metin": "sonra"}])
    kontrol("altyazı öbekleri: nokta ve uzun boşlukta bölünür", [len(x) for x in ob] == [1, 2, 1], str(ob))
    plan = film.sekans_duzelt(film.sahte_sekans("Kafede oturuyoruz. Hırsız çantamı kapıyor.", [("k", "@Test_Ayşe", "")]))
    kontrol("sekans planı: devam ilk parçada kapalı", plan["sahneler"][0]["devam"] is False and plan["sahneler"][1]["devam"] is True)
    p = film.seedance_prompt(plan, plan["sahneler"][0], ["@Image2: character sheet of @Test_Ayşe"], 1, False, [], "a")
    for ad, parca in [("referans listesi", "REFERENCES:"), ("ilk kare", "@Image1 is the FIRST FRAME"), ("tek kişi kuralı", "ONE complete person"),
                      ("numaralı çekim + zaman", "Shot 1 (0–4 s)"), ("diyalog tırnakta", '"Dur! Çantam!"'), ("tek ağız", "only ONE mouth"),
                      ("Türkçe", "ALL DIALOGUE IS IN TURKISH"), ("ses katmanları", "near: breath"), ("CTLT", "handheld cinema camera"),
                      ("negatifler", "AVOID:")]:
        kontrol(f"Seedance şablonu: {ad}", parca in p, p[:200])
    kontrol("Seedance şablonu: yasak kelime yok", "8k" not in p.lower() and "perfect" not in p.lower())
    pb = film.seedance_prompt(plan, plan["sahneler"][0], [], None, True, [], "b")
    kontrol("(b) yolunda modele ses bölümü yok, devam satırı var", "AUDIO:" not in pb and "@Video1" in pb)
    kotu = {"sahneler": [{"durum": "", "kare": "café terrace", "cekimler": [{"aksiyon": "a masked man aims his rifle"}]},
                         {"durum": "", "kare": "empty terrace", "cekimler": [{"aksiyon": "exactly three men run, then jump, then fall, then roll"}]}]}
    sor = " | ".join(x["sorun"] for x in film.mantik_denetle(kotu))
    for ad, parca in [("akıbetsiz silah", "silah/eşya"), ("eksik durum", "durum) yazılmamış"), ("olumsuz ifade", "'empty'"),
                      ("sayı ile kişi", "exactly"), ("çok eylem", "çok fazla eylem")]:
        kontrol(f"mantık denetimi: {ad}", parca in sor, sor)
    plan["sahneler"][1]["durum"] = "the red bag lies on the ground"
    kontrol("Seedance şablonu: durum satırı", "STATE AT THE FIRST FRAME" in film.seedance_prompt(plan, plan["sahneler"][1], [], None, True, [], "b"))
    mp = film.magi_prompt(plan, plan["sahneler"][1])
    kontrol("MAGI istemi: son kareden devam + durum", "last frame of the previous shot" in mp and "red bag lies" in mp, mp[:200])
    kontrol("gruplar: devam eden parçalar aynı grupta", film._gruplar([{"devam": False}, {"devam": True}, {"devam": False}]) == [[0, 1], [2]])


def _plan(c, kontrol, ctx, metin="Kafede oturuyoruz. Hırsız çantamı kapıyor. Peşinden koşuyorum."):
    r = c.post("/api/hikaye/plan", json={"metin": metin, "karakterler": [ctx["kid"]], "motor": "sekans"})
    kontrol("sekans planı alındı", r.status_code == 200 and r.json().get("motor") == "sekans", r.text[:300])
    return r.json()


def _uzun_onay(kontrol, bekle, ctx, sure=240):
    """Harness'taki teklif_onay ile aynı denetimler, ama yük altında uzun zincirler için daha uzun bekleme (40 sn yetmiyor)."""
    def onay(c, yol, govde, ad):
        r = c.post(yol, json=govde)
        if not kontrol(f"{ad}: teklif", r.status_code == 200, r.text[:300]):
            return None, None
        t = r.json()
        kontrol(f"{ad}: fiyat hesaplandı ({t['fiyat'].get('tutar')})", t["fiyat"].get("tutar") is not None or t.get("kredi"),
                json.dumps(t["fiyat"])[:200])
        r = c.post(f"/api/onayla/{t['teklif_id']}")
        if not kontrol(f"{ad}: onay", r.status_code == 200, r.text[:300]):
            return t, None
        is_ = bekle(c, r.json()["is_id"], sure)
        kontrol(f"{ad}: tamamlandı", is_ and is_["durum"] == "tamamlandi", json.dumps(is_)[:400] if is_ else "")
        if is_ and is_["durum"] == "tamamlandi":
            ok = all((ctx["veri"] / d["yol"][len("/veri/"):]).exists() for d in is_["dosyalar"] if d.get("yol"))
            kontrol(f"{ad}: çıktı dosyaları diskte ({len(is_['dosyalar'])})", ok and is_["dosyalar"])
        return t, is_
    return onay


def _kareler(c, kontrol, teklif_onay, bekle, plan, pid, ctx, ad):
    t, is_ = teklif_onay(c, "/api/hikaye/kareler-teklif", {"plan": plan, "karakterler": [ctx["kid"]], "kalite": "hizli", "proje": pid}, ad)
    p = c.get(f"/api/hikaye/projeler/{pid}").json()
    return t, is_, p


def _calistir(c, kontrol, teklif_onay, bekle, ctx):
    kid = ctx["kid"]
    teklif_onay = _uzun_onay(kontrol, bekle, ctx)
    var = bool(ctx.get("varliklar"))   # mekân/eşya/stil varlıkları 'varlik' test modülünde oluşur (TEST_SADECE'de yoksa atlanır)
    plan = _plan(c, kontrol, ctx)
    s0 = plan["sahneler"][0]
    kontrol("parçada çekimler, ses katmanları, merak", s0["cekimler"] and s0["ses"]["uzak"] and s0["merak"], json.dumps(s0)[:300])
    kontrol("plan eşya ve mekân listesi", plan["esyalar"] and plan["mekanlar"])
    kontrol("kare tarifinden yasak kelimeler atıldı", "8k" not in s0["kare"].lower())

    # varlıkları plana bağla (adım 1 test modülünün oluşturduğu mekân/eşya/stil)
    v = ctx.get("varliklar") or {}
    plan["varliklar"] = {"mekanlar": {"Kafe": v.get("mekan")}, "esyalar": {"Çanta": v.get("esya")}, "stil": v.get("stil")}

    r = c.post("/api/film/plan-denetle", json={"plan": plan})
    kontrol("plan metin denetimi", r.status_code == 200 and r.json()["sorunlar"] and r.json()["puan"], r.text[:200])
    r = c.post("/api/film/prompt-onizleme", json={"plan": plan, "sahne": 0, "karakterler": [kid]})
    j = r.json() if r.status_code == 200 else {}
    if var:
        kontrol("prompt önizleme: ilk kare + karakter sayfası + mekân + stil", r.status_code == 200 and len(j.get("gorseller", [])) >= 4
                and "character sheet" in j.get("prompt", "") and "location card" in j.get("prompt", ""), r.text[:400])
    else:
        kontrol("prompt önizleme: ilk kare + kişi referansı (varlıklar yok)", r.status_code == 200 and len(j.get("gorseller", [])) >= 2
                and "@Image1" in j.get("prompt", ""), r.text[:400])
    kontrol("prompt önizleme: istem kapısı temiz", j.get("sorunlar") == [], json.dumps(j.get("sorunlar"), ensure_ascii=False)[:300])
    r = c.post("/api/film/prompt-onizleme", json={"plan": plan, "sahne": 1, "karakterler": [kid], "ses_yolu": "a"})
    j = r.json() if r.status_code == 200 else {}
    kontrol("devam parçası: önceki videonun sonu referansı + ses örneği tını referansı (a)",
            "@Video1" in j.get("prompt", "") and "LAST FRAME" in j.get("prompt", ""), j.get("prompt", "")[:300])

    # parça düzenleme
    r = c.post("/api/hikaye/sahne", json={"sahne": {**s0, "ozet": "Ayşe kahvesini döküyor"}, "plan": plan})
    kontrol("parça Türkçe düzenlendi → çekimler yeniden", r.status_code == 200 and r.json()["cekimler"] and r.json()["id"] == s0["id"], r.text[:200])

    # proje + kendini denetleyen kareler: 1. parça "SAHTE_KUSUR" → bir kez yeniden çizilir, diğerleri atlanır
    plan["sahneler"][0]["kare"] += " SAHTE_KUSUR"
    r = c.post("/api/hikaye/kareler-teklif", json={"plan": plan, "karakterler": [kid], "kalite": "hizli"})
    kontrol("kapı: kontrolden geçmemiş plana kare çizilmez (409)", r.status_code == 409, r.text[:200])
    r = c.post("/api/kapi/denetle", json={"plan": plan})
    kontrol("kapı: sahte sekans planı kontrolden geçer ve mühürlenir", r.status_code == 200 and r.json().get("gecti") and r.json().get("muhur"),
            r.text[:400])
    plan = r.json().get("plan") or plan
    pid =c.post("/api/hikaye/projeler", json={"metin": "x", "karakterler": [kid], "plan": plan, "oran": "9:16"}).json()["id"]
    t, is_, p = _kareler(c, kontrol, teklif_onay, bekle, plan, pid, ctx, "sekans kareleri (öz denetimli)")
    if t:
        kontrol("teklifte koşullu yeniden çizim notu", any("yalnız kare denetimden geçemezse" in n for n in t["fiyat"]["notlar"]), str(t["fiyat"]["notlar"])[:200])
        tam = t["fiyat"]["tutar"]
    if is_:
        kontrol("tüm parçaların karesi projede", all(p["kareler"].get(s["id"]) for s in plan["sahneler"]), str(p["kareler"])[:300])
        kontrol("flashback karesi çizildi", any(k.endswith("_fb") for k in p["kareler"]))
        kontrol("atlanan yeniden çizimler harcamadan düştü", is_["tutar"] < tam, f"{is_['tutar']} / {tam}")
    kareler = [p["kareler"][s["id"]] for s in plan["sahneler"]]

    # fiyat kartları
    r = c.post("/api/hikaye/film-fiyatlar", json={"plan": plan, "kareler": kareler, "karakterler": [kid], "proje": pid})
    f = r.json()
    kontrol("sekans fiyatları: 4 kalite", r.status_code == 200 and all(f.get(k, {}).get("tutar") for k in ("hizli", "dengeli", "eniyi", "taslak")), r.text[:300])
    if r.status_code == 200 and all(f.get(k, {}).get("tutar") for k in ("hizli", "eniyi")):
        kontrol("1080p 480p'den pahalı", f["eniyi"]["tutar"] > f["hizli"]["tutar"])

    # (b) yolu: ElevenLabs + LipSync, altyazı, flashback
    govde = {"plan": plan, "kareler": kareler, "karakterler": [kid], "proje": pid, "kalite": "taslak", "ses_yolu": "b", "oran": "9:16"}
    t, is_ = teklif_onay(c, "/api/hikaye/film-teklif", govde, "sekans filmi (b yolu, taslak)")
    if t:
        adlar = " | ".join(a["ad"] for a in t["adimlar"])
        kontrol("zincir: paralel Seedance + devam + seslendirme + dudak + birleştir + kalite + altyazı",
                all(x in adlar for x in ("Seedance", "Devam", "dudak", "birleştir", "Kalite", "altyazı")), adlar[:400])
    if is_ and is_["durum"] == "tamamlandi":
        d = is_["dosyalar"]
        kontrol("film + temiz film + kalite raporu + parçalar", any(x.get("film") for x in d) and any(x.get("film_temiz") for x in d)
                and any(x.get("kalite") for x in d) and sum(1 for x in d if x.get("sahne") is not None) == len(plan["sahneler"]), json.dumps(d)[:400])
        rapor = next(x for x in d if x.get("kalite"))
        rj = c.get(rapor["yol"]).json()
        kontrol("kalite raporu: sorunlar + kareler", rj.get("sorunlar") and rj.get("kareler"), json.dumps(rj)[:200])
        kontrol("parçalarda taslak kimliği (yükseltilebilir)", any(x.get("draft_id") for x in d))
        p = c.get(f"/api/hikaye/projeler/{pid}").json()
        kontrol("proje: film + kalite + yükseltilebilir", p.get("film") and p["isler"]["film"]["kalite"] and p["isler"]["film"]["yukseltilebilir"],
                json.dumps(p["isler"]["film"])[:300])
        sure = _sure(ctx, p["film"])
        kontrol(f"film süresi parçalar + flashback ({sure:.1f} sn)", sure > 2 * len(plan["sahneler"]) - 0.5)
        t2, is2 = teklif_onay(c, "/api/hikaye/film-yukselt", {"is_id": is_["id"]}, "taslağı 1080p'ye yükselt")
        if t2:
            kontrol("yükseltme Seedance'i yeniden üretmiyor (draft/complete)", "1080p" in t2["adimlar"][0]["ad"])
    # (a) yolu: Seedance kendi sesi, ses örneği referansı
    t, is_ = teklif_onay(c, "/api/hikaye/film-teklif", {**govde, "kalite": "hizli", "ses_yolu": "a", "altyazi": False}, "sekans filmi (a yolu)")
    if t:
        kontrol("(a) yolunda dudak senkronu yok", not any("dudak" in a["ad"] for a in t["adimlar"]))
        r = c.post("/api/film/prompt-onizleme", json={"plan": plan, "sahne": 0, "karakterler": [kid], "ses_yolu": "a"})
        j = r.json() if r.status_code == 200 else {}
        if ctx.get("varliklar"):   # ses örneği varlık modülünde yapıldı
            kontrol("(a): ses örneği @Audio tını referansı olarak gidiyor", j.get("sesler") and "@Audio1: voice timbre" in j.get("prompt", ""),
                    json.dumps(j)[:300])
    r = c.post("/api/hikaye/film-teklif", json={**govde, "kalite": "yok"})
    kontrol("bilinmeyen kalite reddedildi", r.status_code == 400)
    r = c.post("/api/hikaye/film-yukselt", json={"is_id": is_["id"] if is_ else "x"})
    kontrol("taslak olmayan film yükseltilemez", r.status_code == 400)

    # dizi hafızası
    r = c.post("/api/diziler", json={"ad": "Çanta Dedektifi", "karakterler": [kid]})
    kontrol("dizi oluşturuldu", r.status_code == 200, r.text[:200])
    did = r.json()["id"]
    r = c.post(f"/api/diziler/{did}/bolum-ekle", json={"proje": pid})
    d = r.json()
    kontrol("bölüm eklendi: özet, merak" + (", mekân/eşya/stil hafızada" if var else ""), r.status_code == 200 and d["bolumler"]
            and d["bolumler"][0]["merak"] and (not var or (d["mekanlar"].get("Kafe") and d["esyalar"].get("Çanta") and d["stil"])),
            json.dumps(d)[:300])
    r = c.post("/api/hikaye/plan", json={"metin": "Ertesi gün kafeye dönüyoruz. Çanta masada duruyor.", "karakterler": [kid], "motor": "sekans", "dizi": did})
    p2 = r.json()
    kontrol("yeni bölüm: dizinin planı" + (" + mekân kartı/eşyası/stili bağlandı" if var else ""), r.status_code == 200 and p2.get("dizi") == did
            and (not var or (p2["varliklar"].get("mekanlar", {}).get("Kafe") and p2["varliklar"].get("stil"))), json.dumps(p2.get("varliklar"))[:300])
    # yeni bölüm de kapıdan geçer ve ücretli adıma gidebilir (dizi varlıkları mühürü bozmaz)
    r = c.post("/api/kapi/denetle", json={"plan": p2})
    k2 = r.json() if r.status_code == 200 else {}
    kontrol("yeni bölüm: kapıdan geçer, dizi ve varlıklar korunur", k2.get("gecti") and k2["plan"].get("dizi") == did
            and k2["plan"].get("varliklar") == p2.get("varliklar"), r.text[:300])
    r = c.post("/api/hikaye/kareler-teklif", json={"plan": k2.get("plan") or p2, "karakterler": [kid], "kalite": "hizli"})
    kontrol("yeni bölüm: mühürlü plan kare teklifine gider", r.status_code == 200, r.text[:200])
    kontrol("dizi listesi", any(x["id"] == did and x["bolum"] == 1 for x in c.get("/api/diziler").json()))
    kontrol("geçersiz dizi kimliği reddedildi", c.get("/api/diziler/../x").status_code in (400, 404))


def _sure(ctx, yol):
    import subprocess
    f = ctx["veri"] / yol[len("/veri/"):]
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0
