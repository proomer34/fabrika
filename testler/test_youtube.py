"""YouTube referansı (sahte mod: yt-dlp çağrılmaz)."""


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    r = c.post("/api/youtube/oku", json={"url": "https://youtu.be/2s0cDTc_pSM?si=x"})
    kontrol("video okundu", r.status_code == 200, r.text[:300])
    b = r.json()
    kontrol("id linkten ayrıştırıldı", b.get("id") == "2s0cDTc_pSM")
    kontrol("6 kare + kapak", len(b.get("kareler", [])) == 6 and b.get("kapak"))
    kontrol("ikinci okuma önbellekten", c.post("/api/youtube/oku", json={"url": "2s0cDTc_pSM"}).json()["baslik"] == b["baslik"])
    for kotu in ["https://example.com/x", "", "abc"]:
        kontrol(f"geçersiz link reddedildi ({kotu!r})", c.post("/api/youtube/oku", json={"url": kotu}).status_code == 400)
    k = c.post("/api/youtube/kanal-kapaklari", json={"kanal_url": "https://www.youtube.com/@x", "adet": 4}).json()
    kontrol("4 kanal kapağı", len(k) == 4 and all(x["kapak"].startswith("/veri/") for x in k))
    t, is_ = teklif_onay(c, "/api/youtube/brief-teklif", {"id": b["id"], "karakterler": [ctx["kid"]], "notlar": "Ayşe kapakta"},
                         "YouTube brief")
    if t:
        kontrol("vision LLM, kapak + kareler + karakter görselleri", t["endpoint"] == "openrouter/router/vision")
    if is_:
        br = c.get(f"/api/youtube/brief/{is_['id']}").json()
        kontrol("brief JSON alanları", all(k in br for k in ("ozet", "vaat", "kisiler", "brief")), str(br))
    from ayikla import json_nesne
    kontrol("json_nesne kod bloğu", json_nesne('```json\n{"a": 1}\n```') == {"a": 1})
