"""Seedance 2.5 taslak → tamamla — SAHTE modda, ücretsiz. 5 Ara 2026 (Avenox dersi: 480p taslak, beğenince 1080p).
.venv/bin/python testler/test_draft_tamamla.py
"""
import os, pathlib, shutil, subprocess, sys, time
import httpx

KOK = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("TEST_PORT", 8807))
URL = f"http://127.0.0.1:{PORT}"
VERI = pathlib.Path("/tmp/fabrika_test_draft")
EP = "bytedance/seedance-2.5/us/image-to-video"
HATA = []


def kontrol(ad, kosul, ek=""):
    print(("✓ " if kosul else "✗ ") + ad + ("" if kosul else f"  → {str(ek)[:400]}"))
    if not kosul:
        HATA.append(ad)
    return kosul


def bekle(c, iid):
    for _ in range(120):
        i = c.get(f"/api/isler/{iid}").json()
        if i["durum"] in ("tamamlandi", "hata"):
            return i
        time.sleep(0.5)


def main():
    shutil.rmtree(VERI, ignore_errors=True)
    VERI.mkdir(parents=True)
    ortam = {**os.environ, "FABRIKA_SAHTE": "1", "FABRIKA_VERI": str(VERI), "FABRIKA_URL": URL}
    sunucu = subprocess.Popen([str(KOK / ".venv/bin/uvicorn"), "sunucu:app", "--port", str(PORT)], cwd=KOK, env=ortam,
                              stdout=open(VERI / "sunucu.log", "w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                httpx.get(URL + "/api/ozet", timeout=1); break
            except Exception:
                time.sleep(0.5)
        c = httpx.Client(base_url=URL, timeout=60)
        gorsel = VERI / "kare.png"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x885533:s=720x1280", "-frames:v", "1", str(gorsel)], check=True)
        yol = c.post("/api/yukle", files={"dosya": ("kare.png", gorsel.read_bytes())}).json()["yol"]
        g = {"prompt": "a lemon walks to a red button", "image_url": yol, "duration": "5"}
        tam = c.post("/api/teklif", json={"endpoint": EP, "girdi": {**g, "resolution": "720p"}}).json()
        tas = c.post("/api/teklif", json={"endpoint": EP, "girdi": {**g, "resolution": "720p", "draft": True}}).json()
        t720, t480 = tam["fiyat"]["tutar"], tas["fiyat"]["tutar"]
        kontrol(f"taslak fiyatı 480p'den (taslak ${t480} < 720p ${t720})", t480 and t720 and t480 < t720 * 0.5, (t480, t720))
        kontrol("taslak notu var", any("Taslak" in n for n in tas["fiyat"].get("notlar", [])), tas["fiyat"])
        i = bekle(c, c.post(f"/api/onayla/{tas['teklif_id']}").json()["is_id"])
        kontrol("taslak iş tamamlandı", i and i["durum"] == "tamamlandi", i)
        kontrol("draft_id kaydedildi", any(d.get("draft_id") for d in i["dosyalar"]), i["dosyalar"])
        r = c.post(f"/api/isler/{i['id']}/tamamla-teklif", json={"cozunurluk": "1080p"})
        kontrol("tamamlama teklifi", r.status_code == 200, r.text)
        t = r.json()
        beklenen = round(1920 * 1080 * 24 * 5 / 1024 / 1000 * 0.0234, 2)
        kontrol(f"tamamlama fiyatı fal oranıyla (${t['fiyat']['tutar']} ≈ ${beklenen})", abs((t["fiyat"]["tutar"] or 0) - beklenen) < 0.05, t["fiyat"])
        j = bekle(c, c.post(f"/api/onayla/{t['teklif_id']}").json()["is_id"])
        kontrol("1080p tamamlama işi bitti", j and j["durum"] == "tamamlandi" and j["endpoint"].endswith("draft/complete"), j)
        kontrol("gönderilen girdi yalnız draft_id + resolution (+ şema varsayılanları)", set(j["girdi"]) <= {"draft_id", "resolution", "codec", "output_format"}, j["girdi"])
        kontrol("taslak olmayan iş reddedilir", c.post(f"/api/isler/{j['id']}/tamamla-teklif", json={}).status_code == 400)
    finally:
        sunucu.terminate(); sunucu.wait()
    print("SONUÇ:", "HEPSİ GEÇTİ" if not HATA else f"{len(HATA)} hata, günlük {VERI / 'sunucu.log'}")
    sys.exit(1 if HATA else 0)


if __name__ == "__main__":
    main()
