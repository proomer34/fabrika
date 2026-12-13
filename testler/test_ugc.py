"""3. aşama testleri (test_uctan_uca.py içinden çağrılır)."""


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    s = c.get("/api/ugc/secenekler").json()
    kontrol("seçenekler: 5 şablon, 3 dil", len(s["sablonlar"]) == 5 and len(s["diller"]) == 3)
    kontrol("avatar + veo modelleri fiyatlı", all(m["fiyat"] for m in s["avatar_modelleri"] + s["veo_modelleri"]),
            str(s["avatar_modelleri"])[:200])
    for dil in ("tr", "en", "ro"):
        for sab in [x["id"] for x in s["sablonlar"]]:
            r = c.post("/api/ugc/senaryo-sablon", json={"sablon": sab, "dil": dil, "urun_adi": "Lumi", "urun_aciklama": "parlatır"})
            if not (r.status_code == 200 and "Lumi" in r.json()["senaryo"] and "{" not in r.json()["senaryo"]):
                kontrol(f"şablon senaryo {sab}/{dil}", False, r.text[:200])
                break
        else:
            kontrol(f"şablon senaryoları ({dil}, 5 şablon)", True)
    r = c.post("/api/ugc/senaryo-sablon", json={"sablon": "inceleme", "dil": "tr"}).json()
    kontrol("boş ürünle senaryo anlamlı", "bu ürün" in r["senaryo"] and "süredir" not in r["senaryo"], r["senaryo"])

    t, is_ = teklif_onay(c, "/api/ugc/senaryo-teklif", {"sablon": "tavsiye", "dil": "ro", "urun_adi": "Lumi"}, "AI senaryo")
    if is_ and is_["durum"] == "tamamlandi":
        kontrol("senaryo metni döndü", any(d.get("metin") for d in is_["dosyalar"]))
    if t:
        kontrol("LLM prompt'u Romence istiyor", "Romanian" in t["prompt"])

    t, is_ = teklif_onay(c, "/api/ugc/kare-teklif", {"karakter_id": ctx["kid"], "urun": ctx["urun"], "adet": 2}, "anahtar kare")
    kare = None
    if is_ and is_["durum"] == "tamamlandi":
        kontrol("2 aday kare", len(is_["dosyalar"]) == 2)
        kare = is_["dosyalar"][0]["yol"]
    if not kare:
        return
    kisa = "Merhaba, bunu çok sevdim!"
    t, is_ = teklif_onay(c, "/api/ugc/video-teklif", {"kare": kare, "senaryo": kisa, "ses_yolu": "model", "model": "veo-lite"},
                         "UGC Veo")
    if t:
        kontrol("Veo süresi 4s seçildi", t["ozet"].get("duration") == "4s", str(t["ozet"]))
    uzun = "Bu cümle çok uzun bir senaryo. " * 6
    r = c.post("/api/ugc/video-teklif", json={"kare": kare, "senaryo": uzun, "ses_yolu": "model", "model": "veo-lite"})
    kontrol("Veo için uzun senaryo reddedildi", r.status_code == 400)
    sesler = c.get("/api/ugc/sesler")
    ses_id = sesler.json()["sesler"][0]["id"] if sesler.status_code == 200 and sesler.json()["sesler"] else "test"
    kontrol("ElevenLabs ses listesi (ücretsiz)", sesler.status_code == 200, sesler.text[:200])
    for model in ("kling-avatar", "fabric", "omnihuman"):
        t, is_ = teklif_onay(c, "/api/ugc/video-teklif", {"kare": kare, "senaryo": uzun, "ses_yolu": "elevenlabs",
                                                          "model": model, "ses_id": ses_id}, f"UGC ElevenLabs+{model}")
        if t:
            kontrol(f"{model}: 2 adım, ElevenLabs kredisi gösterildi", len(t["adimlar"]) == 2 and t["kredi"] > 0,
                    str(t)[:300])
