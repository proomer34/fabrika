"""2. aşama testleri (test_uctan_uca.py içinden çağrılır)."""
import pathlib
import subprocess

INDIRILEN = pathlib.Path("/private/tmp/claude-501/-Users-omer-studyo/4086f56b-719e-4d17-bfba-49d9b4fde7c9/scratchpad/indirilen")


def _insanli_video(hedef, veri):
    """İki kişilik test videosu (kamu malı astronot görselinden), yoksa test deseni."""
    gorsel = INDIRILEN / "iki_kisi.png"
    if gorsel.exists():
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-loop", "1", "-i", str(gorsel),
                        "-f", "lavfi", "-i", "sine=f=500:d=8", "-t", "8", "-vf", "scale=1024:512,format=yuv420p",
                        "-r", "24", "-shortest", str(hedef)], check=True)
        return True
    return False


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    veri = ctx["veri"]
    vid = veri / "_girdi" / "insanli.mp4"
    insanli = _insanli_video(vid, veri)
    yol = ctx["yukle"](vid if insanli else ctx["video"])
    r = c.post("/api/degistir/analiz", json={"video": yol})
    kontrol("analiz", r.status_code == 200, r.text[:300])
    a = r.json()
    kontrol("süre/boyut okundu", a.get("sure", 0) > 1 and a.get("genislik"), str(a)[:200])
    kontrol("3 kare çıkarıldı", len(a.get("kareler", [])) == 3)
    if insanli:
        kontrol(f"2 kişi bulundu ({len(a['kisiler'])})", len(a["kisiler"]) == 2, str(a["kisiler"])[:300])
        kontrol("kişiler soldan sağa", a["kisiler"][0]["kutu"]["x"] < a["kisiler"][1]["kutu"]["x"])
        kontrol("kişi kesitleri var", all(k["kesit"] for k in a["kisiler"]))
        kontrol("ses algılandı", a["ses_var"] is True)
    m = c.get("/api/degistir/modeller").json()
    kontrol("3 değiştirme modeli", len(m) == 3)
    taban = {"video": yol, "karakter_id": ctx["kid"], "kisi_no": 1, "kisi_sayisi": len(a["kisiler"])}

    # wan + kırpma + ses geri koyma → 3 adımlı zincir
    t, is_ = teklif_onay(c, "/api/degistir/teklif", {**taban, "model": "wan", "bas": 1, "son": 6}, "wan+kırp+ses")
    if t:
        kontrol("3 adımlı zincir teklifi", len(t["adimlar"]) == 3, str(t["adimlar"])[:300])
        kontrol("fiyat 5 sn üzerinden (0.40)", abs((t["fiyat"]["tutar"] or 0) - 0.40) < 0.01, str(t["fiyat"]))
    if is_ and is_["durum"] == "tamamlandi":
        cikti = veri / is_["dosyalar"][0]["yol"][len("/veri/"):]
        s = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(cikti)],
                           capture_output=True, text=True).stdout
        kontrol("çıktıda ses var", "audio" in s, s)
        kontrol("ara çıktılar listelendi", len(is_.get("ara_ciktilar", [])) == 2, str(is_.get("ara_ciktilar")))

    # recast sadece yüz, hedef = sağdaki kişi
    t, is_ = teklif_onay(c, "/api/degistir/teklif", {**taban, "model": "recast", "mod": "yuz"}, "recast sadece yüz")
    if t:
        kontrol("prompt sağdaki kişiyi hedefliyor", "on the right" in t["prompt"] and "face" in t["prompt"], t["prompt"][:200])
        kontrol("tek adım (kırpma yok, ses korunuyor)", len(t["adimlar"]) == 0)

    # kling hareket aktarımı
    teklif_onay(c, "/api/degistir/teklif", {**taban, "model": "kling"}, "kling motion")

    # kurallar
    r = c.post("/api/degistir/teklif", json={**taban, "model": "wan", "mod": "yuz"})
    kontrol("wan + sadece yüz reddedildi", r.status_code == 400)
    r = c.post("/api/degistir/teklif", json={**taban, "model": "recast", "bas": 0, "son": 3})
    kontrol("recast < 5 sn reddedildi", r.status_code == 400)
    r = c.post("/api/degistir/teklif", json={**taban, "model": "wan", "bas": 5, "son": 5.2})
    kontrol("çok kısa aralık reddedildi", r.status_code == 400)
