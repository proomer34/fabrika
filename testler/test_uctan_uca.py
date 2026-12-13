"""Uçtan uca test — SAHTE modda, ayrı veri klasörüyle. Hiçbir ücretli istek gönderilmez.

Kullanım:  .venv/bin/python testler/test_uctan_uca.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

import httpx

KOK = pathlib.Path(__file__).resolve().parent.parent
PORT = int(os.environ.get("TEST_PORT", 8801))
URL = f"http://127.0.0.1:{PORT}"
VERI = pathlib.Path(os.environ.get("TEST_VERI", "/tmp/fabrika_test_veri"))

SONUC = {"gecti": 0, "kaldi": 0}


def kontrol(ad, kosul, ek=""):
    if kosul:
        SONUC["gecti"] += 1
        print(f"  ✓ {ad}")
    else:
        SONUC["kaldi"] += 1
        print(f"  ✗ {ad}  {ek}")
    return kosul


def test_gorseli(yol, renk="0x885533", boyut="640x800"):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"color=c={renk}:s={boyut}", "-frames:v", "1", str(yol)], check=True)


def test_videosu(yol, sure=4):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc2=s=720x1280:d={sure}:r=24", "-pix_fmt", "yuv420p", str(yol)], check=True)


def bekle(c, iid, sure=40):
    son = None
    for _ in range(sure * 2):
        son = c.get(f"/api/isler").json()
        r = next((x for x in son if x["id"] == iid), None)
        if r and r["durum"] in ("tamamlandi", "hata"):
            return r
        time.sleep(0.5)
    return r


def teklif_onay(c, yol, govde, ad):
    r = c.post(yol, json=govde)
    if not kontrol(f"{ad}: teklif", r.status_code == 200, r.text[:300]):
        return None, None
    t = r.json()
    kontrol(f"{ad}: fiyat hesaplandı ({t['fiyat'].get('tutar')})", t["fiyat"].get("tutar") is not None or t.get("kredi"),
            json.dumps(t["fiyat"])[:200])
    r = c.post(f"/api/onayla/{t['teklif_id']}")
    if not kontrol(f"{ad}: onay", r.status_code == 200, r.text[:300]):
        return t, None
    is_ = bekle(c, r.json()["is_id"])
    kontrol(f"{ad}: tamamlandı", is_ and is_["durum"] == "tamamlandi", json.dumps(is_)[:400] if is_ else "")
    if is_ and is_["durum"] == "tamamlandi":
        ok = all((VERI / d["yol"][len("/veri/"):]).exists() for d in is_["dosyalar"] if d.get("yol"))
        kontrol(f"{ad}: çıktı dosyaları diskte ({len(is_['dosyalar'])})", ok and is_["dosyalar"])
    return t, is_


def main():
    if VERI.exists():
        shutil.rmtree(VERI)
    VERI.mkdir(parents=True)
    ortam = {**os.environ, "FABRIKA_SAHTE": "1", "FABRIKA_VERI": str(VERI), "FABRIKA_URL": URL}
    log = open(VERI / "sunucu.log", "w")
    sunucu = subprocess.Popen([str(KOK / ".venv/bin/uvicorn"), "sunucu:app", "--port", str(PORT)],
                              cwd=KOK, env=ortam, stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                httpx.get(URL + "/api/ozet", timeout=1)
                break
            except Exception:
                time.sleep(0.5)
        # Koruma: bu port başka (GERÇEK) bir sunucuya aitse testler ona karşı koşmasın (ayar yazar, iş açar).
        if sunucu.poll() is not None or httpx.get(URL + "/api/ozet", timeout=5).json().get("sahte") is not True:
            print(f"DURDU: {URL} sahte modda bu testin açtığı sunucu değil (port dolu olabilir). TEST_PORT ile boş bir port ver.")
            sys.exit(2)
        calistir()
    finally:
        sunucu.terminate()
        sunucu.wait()
    print(f"\nSONUÇ: {SONUC['gecti']} geçti, {SONUC['kaldi']} kaldı")
    if SONUC["kaldi"]:
        print("Sunucu günlüğü:", VERI / "sunucu.log")
    sys.exit(1 if SONUC["kaldi"] else 0)


def calistir():
    c = httpx.Client(base_url=URL, timeout=120)
    c.post("/api/ayarlar", json={"metin_kaynagi": "fal"})  # eski modüller fal LLM yolunu test eder; abonelik yolu test_abonelik'te
    gecici = VERI / "_girdi"
    gecici.mkdir()
    yuz = gecici / "yuz.png"
    urun = gecici / "urun.png"
    vid = gecici / "kaynak.mp4"
    test_gorseli(yuz)
    test_gorseli(urun, "0x2255aa", "800x800")
    test_videosu(vid)

    print("\n[1] Temel")
    kontrol("ana sayfa", c.get("/").status_code == 200)
    r = c.get("/api/ozet").json()
    kontrol("özet sahte modu bildiriyor", r.get("sahte") is True, str(r))
    for mod in ["gorsel", "gorsel-duzenle", "video", "gorselden-video", "referansli-video"]:
        r = c.get(f"/api/modeller?mod={mod}")
        kontrol(f"model listesi: {mod}", r.status_code == 200 and len(r.json()) >= 3, r.text[:200])
    r = c.get("/api/sema", params={"endpoint": "kling/v4/image-to-video"})
    kontrol("şema", r.status_code == 200 and any(a["ad"] == "prompt" for a in r.json()["alanlar"]))

    print("\n[2] Karakter")
    r = c.post("/api/karakterler", data={"ad": "Test Ayşe", "tanim": "28 yaşında kadın"},
               files=[("dosyalar", ("yuz.png", yuz.read_bytes(), "image/png"))])
    kontrol("karakter oluştur", r.status_code == 200 and r.json()["gorseller"], r.text[:200])
    kid = r.json()["id"]
    yukle = lambda p: c.post("/api/yukle", files={"dosya": (p.name, p.read_bytes())}).json()["yol"]
    urun_yol = yukle(urun)
    kontrol("yükleme", urun_yol.startswith("/veri/"))

    sadece = [m for m in os.environ.get("TEST_SADECE", "").split(",") if m]
    if sadece:   # hızlı geliştirme turu: temel kurulum + yalnız seçilen modüller
        return _moduller(c, sadece, kid, urun_yol, None, yukle)

    print("\n[3] Serbest üretim")
    teklif_onay(c, "/api/teklif", {"endpoint": "fal-ai/flux/schnell", "girdi": {"prompt": "kedi", "num_images": 2}},
                "flux 2 görsel")
    t, _ = teklif_onay(c, "/api/teklif", {"endpoint": "fal-ai/nano-banana/edit", "girdi": {"prompt": "sahilde"},
                                          "karakterler": [kid]}, "karakterli düzenleme")
    if t:
        kontrol("karakter tanımı prompt'a eklendi", "28 yaşında" in t["prompt"])
    teklif_onay(c, "/api/teklif", {"endpoint": "kling/v4/image-to-video",
                                   "girdi": {"prompt": "yürüyor", "start_image_url": urun_yol, "duration": 5},
                                   "kamera": "orbit"}, "kamera hareketli video")
    r = c.post("/api/teklif", json={"endpoint": "fal-ai/flux/schnell", "girdi": {"prompt": "x", "image_size": "olmayan"}})
    kontrol("geçersiz seçenek reddedildi", r.status_code == 400)
    r = c.post("/api/teklif", json={"endpoint": "kling/v4/image-to-video", "girdi": {"prompt": "x"}})
    kontrol("zorunlu alan eksik reddedildi", r.status_code == 400)
    r = c.post("/api/onayla/olmayan-teklif")
    kontrol("onaysız/sahte teklif reddedildi", r.status_code == 410)

    print("\n[4] Tarifler")
    tarifler = c.get("/api/tarifler").json()
    kontrol(f"{len(tarifler)} tarif yüklendi", len(tarifler) >= 5)
    for tr in tarifler:
        d = {}
        for a in tr["alanlar"]:
            if a["tur"] == "karakter":
                d[a["ad"]] = kid
            elif a["tur"] == "gorsel":
                d[a["ad"]] = urun_yol
            elif a["tur"] == "secim":
                d[a["ad"]] = a["secenekler"][0]["id"]
            else:
                d[a["ad"]] = a.get("varsayilan") or "deneme metni"
        teklif_onay(c, f"/api/tarifler/{tr['id']}/teklif", {"degerler": d}, f"tarif {tr['id']}")

    print("\n[5] AI karakter + açı seti")
    t, is_ = teklif_onay(c, "/api/karakterler/ai-teklif", {"ad": "Aday", "tanim": "genç adam", "adet": 3}, "AI aday")
    if is_ and is_["durum"] == "tamamlandi":
        kontrol("3 aday üretildi", len(is_["dosyalar"]) == 3)
        r = c.post("/api/karakterler/istan", json={"is_id": is_["id"], "index": 1, "ad": "Aday", "tanim": "genç adam"})
        kontrol("aday seçildi → karakter", r.status_code == 200 and len(r.json()["gorseller"]) == 1, r.text[:200])
    once = len(next(k for k in c.get("/api/karakterler").json() if k["id"] == kid)["gorseller"])
    teklif_onay(c, f"/api/karakterler/{kid}/aci-teklif", None, "açı seti")
    sonra = len(next(k for k in c.get("/api/karakterler").json() if k["id"] == kid)["gorseller"])
    kontrol("açı seti karaktere eklendi", sonra == once + 1, f"{once}->{sonra}")

    print("\n[6] Hata yolu")
    ay_once = c.get("/api/ozet").json()["ay_toplami"]
    r = c.post("/api/teklif", json={"endpoint": "fal-ai/flux/schnell", "girdi": {"prompt": "SAHTE_HATA"}}).json()
    iid = c.post(f"/api/onayla/{r['teklif_id']}").json()["is_id"]
    is_ = bekle(c, iid)
    kontrol("hata durumu yakalandı", is_["durum"] == "hata" and "Sahte hata" in (is_["hata"] or ""), str(is_)[:300])
    kontrol("tek adımlı hatalı iş aylık toplama girmedi", c.get("/api/ozet").json()["ay_toplami"] == ay_once)
    # 2 adımlı zincir: 1. adım (görsel) başarılı, 2. adım (video) hata → sadece 1. adımın tutarı sayılır
    ay_once = c.get("/api/ozet").json()["ay_toplami"]
    # 2 adımlı zincir: 1. adım kırpma (yerel, ücretsiz) → 2. adım kling SAHTE_HATA ile düşer
    vid_yol = gecici / "kaynak_hata.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=6:r=24",
                    "-pix_fmt", "yuv420p", str(vid_yol)], check=True)
    vid = yukle(vid_yol)
    t = c.post("/api/degistir/teklif", json={"video": vid, "karakter_id": kid, "model": "recast", "bas": 1, "son": 6,
                                            "hedef_aciklama": "SAHTE_HATA the man"}).json()
    iid = c.post(f"/api/onayla/{t['teklif_id']}").json()["is_id"]
    is_ = bekle(c, iid)
    kontrol("zincirin 2. adımı hata verdi", is_["durum"] == "hata", str(is_)[:300])
    kontrol("hatalı zincirde sadece biten adımlar sayıldı (kırpma = $0)",
            c.get("/api/ozet").json()["ay_toplami"] == ay_once and is_["tutar"] == 0, str(is_["tutar"]))

    print("\n[7] Çift gönderim koruması")
    import concurrent.futures as cf
    once = c.get("/api/ozet").json()["sahte_gonderim"]
    teklifler = [c.post("/api/teklif", json={"endpoint": "fal-ai/flux/schnell", "girdi": {"prompt": f"p{n}"}}).json()["teklif_id"]
                 for n in range(6)]
    with cf.ThreadPoolExecutor(6) as ex:
        idler = list(ex.map(lambda t: httpx.post(f"{URL}/api/onayla/{t}", timeout=60).json()["is_id"], teklifler))
    for iid in idler:
        bekle(c, iid)
    sonra = c.get("/api/ozet").json()["sahte_gonderim"]
    kontrol(f"6 paralel onay → tam 6 gönderim ({sonra - once})", sonra - once == 6)
    r = c.post(f"/api/onayla/{teklifler[0]}")
    kontrol("aynı teklif ikinci kez onaylanamaz", r.status_code == 410)

    _moduller(c, None, kid, urun_yol, vid, yukle)


def _moduller(c, sadece, kid, urun_yol, vid, yukle):
    ctx = {"kid": kid, "urun": urun_yol, "video": vid, "yukle": yukle, "veri": VERI, "kok": KOK}   # modüller arası paylaşılır
    for modul in ("statik", "degistir", "ugc", "taslak", "yaratici", "duzenle", "youtube", "codex", "etiket", "galeri", "abonelik", "donustur", "sahne", "basit", "basit_b", "basit_c", "varlik", "hikaye_film", "senaryo", "kapi", "zincir"):
        f = KOK / "testler" / f"test_{modul}.py"
        if f.exists() and (not sadece or modul in sadece):
            print(f"\n[{modul}]")
            ns = {}
            exec(compile(f.read_text(), str(f), "exec"), ns)
            ns["calistir"](c, kontrol, teklif_onay, bekle, ctx)


if __name__ == "__main__":
    main()
