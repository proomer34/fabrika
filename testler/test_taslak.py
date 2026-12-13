"""4. aşama testleri (test_uctan_uca.py içinden çağrılır)."""
import json
import subprocess


def _kareler(klasor, n, w=720, h=1280):
    klasor.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc2=s={w}x{h}:r=24", "-frames:v", str(n), "-q:v", "4", str(klasor / "f_%04d.jpg")], check=True)
    return sorted(klasor.glob("f_*.jpg"))


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    veri = ctx["veri"]
    kareler = _kareler(veri / "_girdi" / "kil", 121)
    dosyalar = [("kareler", (f.name, f.read_bytes(), "image/jpeg")) for f in kareler]
    sahne = {"sure": 5, "oran": "9:16", "nesneler": [{"tur": "insan"}]}
    r = c.post("/api/taslak/kaydet", data={"ad": "Test sahnesi", "fps": "24", "sahne": json.dumps(sahne)}, files=dosyalar)
    kontrol("kil render kaydedildi", r.status_code == 200, r.text[:300])
    t = r.json()
    kontrol("121 kare, 5.04 sn", t.get("kare_sayisi") == 121 and abs(t.get("sure", 0) - 5.04) < 0.01, str(t)[:200])
    mp4 = veri / t["video"][len("/veri/"):]
    s = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_frames,width,height", "-of", "json", str(mp4)], capture_output=True, text=True).stdout
    st = json.loads(s)["streams"][0]
    kontrol("mp4: 121 kare 720x1280", int(st["nb_read_frames"]) == 121 and st["width"] == 720, str(st))
    kontrol("ilk kare dosyası", (veri / t["ilk_kare"][len("/veri/"):]).exists())
    kontrol("liste", any(x["id"] == t["id"] for x in c.get("/api/taslak/liste").json()))
    kontrol("sahne JSON geri okunuyor", c.get(f"/api/taslak/{t['id']}").json()["sahne"]["nesneler"][0]["tur"] == "insan")

    bad = [("kareler", (f.name, f.read_bytes(), "image/jpeg")) for f in kareler[:10]]
    r = c.post("/api/taslak/kaydet", data={"ad": "x"}, files=bad)
    kontrol("8k+1 olmayan kare sayısı reddedildi", r.status_code == 400)

    tk, is_ = teklif_onay(c, "/api/taslak/kare-teklif", {"taslak_id": t["id"], "sahne_tarifi": "a woman in a cafe",
                                                         "karakterler": [ctx["kid"]], "adet": 2}, "taslak anahtar kare")
    if tk:
        kontrol("prompt geometri kilidi içeriyor", "ONLY source of truth" in tk["prompt"] and "Images 2-2" in tk["prompt"],
                tk["prompt"][:200])
    kare = is_["dosyalar"][0]["yol"] if is_ and is_["durum"] == "tamamlandi" else None
    tv, is_ = teklif_onay(c, "/api/taslak/video-teklif", {"taslak_id": t["id"], "kare": kare, "aksiyon": "she walks"},
                          "render-to-real")
    if tv:
        kontrol("render-to-real fiyatı ~0.27$", abs((tv["fiyat"]["tutar"] or 0) - 0.2685) < 0.01, str(tv["fiyat"]))
        kontrol("prompt 3DREAL ile başlıyor", tv["prompt"].startswith("3DREAL."))
    tv = c.post("/api/taslak/video-teklif", json={"taslak_id": t["id"], "aksiyon": "x", "detay": True}).json()
    kontrol("detay iyileştirme ~4× fiyat", abs((tv["fiyat"]["tutar"] or 0) - 0.2685 * 4) < 0.02, str(tv["fiyat"]))

    uzun = _kareler(veri / "_girdi" / "kil2", 161, 360, 640)
    r = c.post("/api/taslak/kaydet", data={"ad": "uzun"}, files=[("kareler", (f.name, f.read_bytes(), "image/jpeg")) for f in uzun])
    t2 = r.json()
    r = c.post("/api/taslak/video-teklif", json={"taslak_id": t2["id"], "aksiyon": "x", "cozunurluk": "720p"})
    kontrol("720p'de 6 sn sınırı uygulandı", r.status_code == 400, r.text[:200])
    r = c.post("/api/taslak/video-teklif", json={"taslak_id": t2["id"], "aksiyon": "x", "cozunurluk": "480p"})
    kontrol("480p'de uzun taslak kabul", r.status_code == 200, r.text[:200])
    kontrol("taslak silme", c.delete(f"/api/taslak/{t2['id']}").status_code == 200)
    kontrol("geçersiz taslak id reddedildi", c.get("/api/taslak/..%2F..").status_code in (400, 404))
