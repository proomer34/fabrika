"""Abonelik (Claude / Codex CLI) katmanı — sahte modda CLI çağrılmaz."""


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    d = c.get("/api/abonelik/durum").json()
    kontrol("durum: iki sağlayıcı + modeller", "claude" in d and "codex" in d and d["modeller"]["claude"], str(d)[:200])
    r = c.post("/api/abonelik/dene", json={"saglayici": "claude", "model": "haiku"}).json()
    kontrol("dene (sahte)", r.get("ok") and r["saglayici"] == "claude" and r["model"] == "haiku", str(r))
    s = c.post("/api/abonelik/secim", json={"saglayici": "codex"}).json()
    kontrol("seçim kaydedildi: codex", s["saglayici"] == "codex" and c.get("/api/abonelik/durum").json()["secili"]["saglayici"] == "codex")
    c.post("/api/abonelik/secim", json={"saglayici": "claude", "model": "opus"})
    kontrol("seçim: claude/opus", c.get("/api/abonelik/durum").json()["secili"] == {"saglayici": "claude", "model": "opus"})
    kontrol("geçersiz model → varsayılan sonnet", c.post("/api/abonelik/secim", json={"saglayici": "claude", "model": "xx"}).json()["model"] == "sonnet")
    kontrol("geçersiz sağlayıcı reddedildi", c.post("/api/abonelik/secim", json={"saglayici": "gemini"}).status_code == 400)
    kontrol("ayarlar bozulmadı (limit alanı duruyor)", "aylik_limit" in c.get("/api/ayarlar").json())

    # --- metin işleri aboneliğe: zincir adımı, $0, sahte cevap, sonra fal'a geri dön ---
    c.post("/api/ayarlar", json={"metin_kaynagi": "abonelik"})
    c.post("/api/abonelik/secim", json={"saglayici": "claude", "model": "haiku"})
    t, is_ = teklif_onay(c, "/api/iyilestir/teklif", {"taslak": "kafede kedi", "tur": "gorsel"}, "İyileştir (abonelik)")
    if t:
        kontrol("iyileştir abonelikle: $0 ve abonelik satırı", t["fiyat"]["tutar"] == 0 and "abonel" in (t["fiyat"]["detay"] + t["model_adi"]).lower(),
                str(t["fiyat"]) + t["model_adi"])
    if is_:
        m = next((d for d in is_["dosyalar"] if d.get("metin")), {})
        kontrol("iyileştir sonucu geldi (sahte)", m.get("metin", "").startswith("Sahte iyileştirilmiş") and m.get("saglayici") == "claude")
    t, is_ = teklif_onay(c, "/api/beyin/fikir-teklif", {"brief": "@Test_Ayşe için kapak", "fikir_sayisi": 3}, "Fikir (abonelik)")
    if is_:
        f = c.get(f"/api/beyin/fikirler/{is_['id']}").json()
        kontrol("fikirler abonelikle (görselli) ayrıştı", len(f.get("fikirler", [])) == 3, str(f)[:200])
    t, is_ = teklif_onay(c, "/api/ugc/senaryo-teklif", {"urun_adi": "Lumi", "konu": "sabah rutini, 25-35 yaş kadınlar",
                         "urun_gorseli": ctx["urun"], "karakter_id": ctx["kid"], "referanslar": [{"yol": ctx["urun"], "rol": "stil"}]},
                         "UGC senaryo (abonelik)")
    if t:
        kontrol("UGC senaryo abonelikle $0", t["fiyat"]["tutar"] == 0)
    if is_:
        kontrol("UGC senaryo metni geldi", any((d.get("metin") or "").startswith("Sahte senaryo") for d in is_["dosyalar"]))
    t, _ = teklif_onay(c, "/api/youtube/brief-teklif", {"id": "2s0cDTc_pSM"}, "YouTube brief (abonelik)")
    if t:
        kontrol("YouTube brief abonelikle $0", t["fiyat"]["tutar"] == 0)
    kontrol("geçersiz metin kaynağı → abonelik", c.post("/api/ayarlar", json={"metin_kaynagi": "xx"}).json()["metin_kaynagi"] == "abonelik")
    c.post("/api/ayarlar", json={"metin_kaynagi": "fal"})
    t = c.post("/api/ugc/senaryo-teklif", json={"urun_adi": "Lumi", "urun_gorseli": ctx["urun"]}).json()
    kontrol("fal seçilince senaryo ücretli vision adımı", t.get("endpoint") == "openrouter/router/vision" and (t["fiyat"]["tutar"] or 0) > 0, str(t)[:200])
