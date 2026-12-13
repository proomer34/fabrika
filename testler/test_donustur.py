"""Dönüştür (video→video, Genjutsu mantığı): teklif, kırpma, parçalama, ses, hedef rehberi, stil, otomatik, hareketler."""
import json
import re
import subprocess

import numpy as np
from PIL import Image


def _video(yol, sure, ses=True, boyut="720x1280"):
    arg = ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=s={boyut}:d={sure}:r=24"]
    if ses:
        arg += ["-f", "lavfi", "-i", f"sine=f=520:d={sure}", "-c:a", "aac", "-shortest"]
    subprocess.run(arg + ["-pix_fmt", "yuv420p", str(yol)], check=True)


def _probe(yol):
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(yol)],
                                  capture_output=True, text=True).stdout)
    return float(d["format"]["duration"]), {s["codec_type"] for s in d["streams"]}


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    veri, kid, yukle = ctx["veri"], ctx["kid"], ctx["yukle"]
    g = veri / "_girdi"
    yol = lambda p: veri / p[len("/veri/"):]
    v12, v20, v35, sessiz = g / "dn12.mp4", g / "dn20.mp4", g / "dn35.mp4", g / "dn_sessiz.mp4"
    _video(v12, 12)
    _video(v20, 20)
    _video(v35, 35, boyut="640x360")
    _video(sessiz, 6, ses=False)
    k12, k20, k35, ks = yukle(v12), yukle(v20), yukle(v35), yukle(sessiz)

    s = c.get("/api/donustur/secenekler").json()
    kontrol("seçenekler: 4 mod + ≥8 model + ≥20 hazır stil",
            len(s["modlar"]) == 4 and len(s["modeller"]) >= 8 and len(s["stiller"]) >= 20, str(s)[:200])
    b = c.post("/api/donustur/bilgi", json={"video": k12}).json()
    kontrol("bilgi: süre, ses, kapak", abs(b["sure"] - 12) < 0.2 and b["ses_var"] and yol(b["kapak"]).exists(), str(b)[:200])
    b35 = c.post("/api/donustur/bilgi", json={"video": k35}).json()
    kontrol("35 sn video: kırp uyarısı", any("kırp" in u for u in b35["uyarilar"]), str(b35["uyarilar"]))

    # --- model karşılaştırma tablosu
    for mod in ("hareket", "nesne", "stil", "otomatik"):
        t = c.post("/api/donustur/tablo", json={"mod": mod, "video": k12}).json()
        sat = t.get("satirlar", [])
        kontrol(f"tablo {mod}: {len(sat)} model, en ucuz + önerilen işaretli",
                len(sat) >= 3 and sum(1 for x in sat if x.get("en_ucuz")) == 1 and sum(1 for x in sat if x.get("onerilen")) == 1,
                json.dumps(sat)[:400])
        ucuz = next((x for x in sat if x.get("en_ucuz")), {})
        kontrol(f"tablo {mod}: en ucuz gerçekten en düşük tutar",
                all(ucuz["tutar"] <= x["tutar"] for x in sat if x["uygun"] and x["tutar"] is not None))
    t = c.post("/api/donustur/tablo", json={"mod": "stil", "video": k12}).json()
    grok = next(x for x in t["satirlar"] if x["id"] == "grok")
    kontrol("tablo: Grok (8 sn sınırı) 12 sn klipte 2 parça", grok["parca"] == 2, str(grok))
    t = c.post("/api/donustur/tablo", json={"mod": "hareket", "video": k12, "bas": 0, "son": 4.5}).json()
    rc = next(x for x in t["satirlar"] if x["id"] == "recast")
    kontrol("tablo: 4.5 sn klipte Recast uygun değil (en az 5 sn)", not rc["uygun"] and "5" in rc["neden"], str(rc))
    t = c.post("/api/donustur/tablo", json={"mod": "nesne", "video": k12, "karakterler": [kid]}).json()
    om = next(x for x in t["satirlar"] if x["id"] == "omni-flash")
    kontrol("tablo: referans varken Omni (referanssız) uygun değil", not om["uygun"], str(om))

    # --- hareket aktar (Kling O3, karakter + ek referans)
    t, is_ = teklif_onay(c, "/api/donustur/teklif", {
        "mod": "hareket", "model": "kling-o3", "video": k12, "karakterler": [kid],
        "referanslar": [{"yol": ctx["urun"], "rol": "sahne"}],
        "prompt": "Videodaki hareketi @Test_Ayşe yapsın; mekân gün batımında çatı katı."}, "dönüştür hareket (kling-o3)")
    if t:
        a = t["adimlar"]
        kontrol("hareket: 2 adım (model + ücretsiz ses) ", len(a) == 2 and a[1]["tutar"] == 0, str(a)[:300])
        kontrol("hareket: fiyat 12 sn × $0.14 = $1.68", abs((t["fiyat"]["tutar"] or 0) - 1.68) < 0.01, str(t["fiyat"]))
        kontrol("hareket: prompt'ta @Video1, numaralı referans, koruma",
                "@Video1" in t["prompt"] and "SAME SINGLE person @Test_Ayşe" in t["prompt"] and "scene/background reference" in t["prompt"]
                and t["prompt"].index("SAME SINGLE") < t["prompt"].index("scene/background")
                and "PRESERVE" in t["prompt"], t["prompt"][:600])
        kontrol("hareket: keep_audio açık", t["ozet"].get("keep_audio") is True, str(t["ozet"]))
    if is_ and is_["durum"] == "tamamlandi":
        sure, akis = _probe(yol(is_["dosyalar"][0]["yol"]))
        kontrol(f"hareket: çıktı ≈ kaynak süresi ({sure:.2f} sn) ve sesli", abs(sure - 12) < 0.3 and "audio" in akis, str(akis))
        d = is_["ek"].get("donustur") or {}
        kontrol("ek.donustur: kaynak + mod + istek (yeniden üretim için)",
                d.get("mod") == "hareket" and d.get("kaynak") and d.get("istek", {}).get("model") == "kling-o3", str(d)[:200])
        hareket_is = is_
    else:
        hareket_is = None

    # --- nesne değiştir: hedef rehber karesi + referans sıralaması
    k = c.post("/api/donustur/kare", json={"video": k12, "zaman": 2}).json()
    kontrol("hedef karesi çıkarıldı", yol(k["kare"]).exists() and k["genislik"] == 720, str(k))
    kis = c.post("/api/donustur/kisiler", json={"kare": k["kare"]})
    kontrol("kişi bulma uç noktası çalışıyor", kis.status_code == 200 and "kisiler" in kis.json(), kis.text[:200])
    hedef = {"kare": k["kare"], "katmanlar": [{"tur": "dikdortgen", "x": 0.3, "y": 0.3, "w": 0.4, "h": 0.3}],
             "aciklama": "the colorful box in the middle"}
    r = c.post("/api/donustur/teklif", json={"mod": "nesne", "model": "kling-o3", "video": k12, "bas": 2, "son": 10,
                                              "karakterler": [kid], "referanslar": [{"yol": ctx["urun"], "rol": "nesne"}],
                                              "hedef": hedef, "prompt": "Ortadaki kutuyu ürünle değiştir."})
    kontrol("nesne: teklif", r.status_code == 200, r.text[:300])
    if r.status_code == 200:
        t = r.json()
        p = t["prompt"]
        kontrol("nesne: Image 1 = rehber, sonra kişi (Image 2…), sonra ürün",
                "Image 1: GUIDE" in p and re.search(r"Images? 2(-\d+)?: identity", p) and "object/product" in p
                and p.index("GUIDE") < p.index("identity") < p.index("object/product"), p[:700])
        iid = c.post(f"/api/onayla/{t['teklif_id']}").json()["is_id"]
        bekle(c, iid)
        urller = c.get(f"/api/isler/{iid}").json()["adimlar"][0]["girdi"]["image_urls"]
        kontrol("nesne: referans URL sırası = rehber, kişi foto(ları), ürün",
                "/donustur/rehber/" in urller[0] and all("/karakterler/" in u for u in urller[1:-1]) and urller[-1] == ctx["urun"],
                str(urller))
        kontrol("nesne: 'outlined in red' + çizme talimatı", "outlined in red" in p and "never" in p)
        kontrol("nesne: 8 sn kırpıldı, fiyat 8 × 0.14", abs((t["fiyat"]["tutar"] or 0) - 1.12) < 0.01, str(t["fiyat"]))
        kontrol("nesne: teklif özeti kırpılmış kaynak", t["donustur"]["sure"] == 8 and "klipler" in t["donustur"]["kaynak"])
        klip_sure, _ = _probe(yol(t["donustur"]["kaynak"]))
        kontrol(f"nesne: kırpılmış klip ≈ 8 sn ({klip_sure:.2f})", abs(klip_sure - 8) < 0.15)
    rehberler = sorted((veri / "donustur" / "rehber").glob("*.png"))
    if kontrol("rehber kare dosyası üretildi", bool(rehberler)):
        a = np.asarray(Image.open(rehberler[-1]).convert("RGB"))
        kirmizi = ((a[..., 0] == 255) & (a[..., 1] == 0) & (a[..., 2] == 0)).sum()
        kontrol(f"rehber karede kırmızı çerçeve ({kirmizi} px)", kirmizi > 500)
        kontrol("rehber çerçeve seçimin dışında (iç alan kırmızı değil)", not (a[400:600, 300:420] == [255, 0, 0]).all(axis=-1).any())
    r = c.post("/api/donustur/teklif", json={"mod": "nesne", "model": "omni-flash", "video": k12, "hedef": hedef,
                                              "prompt": "kutuyu kırmızı top yap"})
    kontrol("nesne + referanssız model: hedef koordinatla tarif", r.status_code == 200 and "first frame" in r.json()["prompt"].lower()
            and "image_urls" not in json.dumps(r.json()["ozet"]), r.text[:300])

    # --- stil (hazır stil, en ucuz model, düşük kalite)
    t, is_ = teklif_onay(c, "/api/donustur/teklif", {"mod": "stil", "model": "omni-flash", "video": k12, "stil": "anime",
                                                    "kalite": "480p"}, "dönüştür stil (omni)")
    if t:
        kontrol("stil: hazır stil prompt'u eklendi", "anime" in t["prompt"].lower() and "STYLE" in t["prompt"])
        kontrol("stil: kalite 480p → modelin en yakın seçeneği", t["ozet"].get("resolution") in ("360p", "720p"), str(t["ozet"]))
        kontrol("stil: fiyat 12 × 0.0273", abs((t["fiyat"]["tutar"] or 0) - 0.3276) < 0.002, str(t["fiyat"]))

    # --- kırpma / süre denetimi
    r = c.post("/api/donustur/teklif", json={"mod": "stil", "model": "omni-flash", "video": k12, "bas": 1, "son": 4, "stil": "anime"})
    kontrol("3 sn klip reddedildi", r.status_code == 400 and "en az" in r.text, r.text[:200])
    r = c.post("/api/donustur/teklif", json={"mod": "stil", "model": "omni-flash", "video": k35, "bas": 0, "son": 31, "stil": "anime"})
    kontrol("31 sn klip reddedildi", r.status_code == 400 and "en fazla" in r.text, r.text[:200])
    r = c.post("/api/donustur/teklif", json={"mod": "stil", "model": "omni-flash", "video": k35, "stil": "anime"})
    kontrol("kırpılmamış 35 sn video reddedildi", r.status_code == 400)
    r = c.post("/api/donustur/teklif", json={"mod": "hareket", "model": "recast", "video": k12, "prompt": "x"})
    kontrol("Recast karaktersiz reddedildi", r.status_code == 400)
    r = c.post("/api/donustur/teklif", json={"mod": "stil", "model": "omni-flash", "video": k12, "karakterler": [kid], "prompt": "x"})
    kontrol("referanssız modele referans reddedildi", r.status_code == 400)
    r = c.post("/api/donustur/teklif", json={"mod": "stil", "model": "recast", "video": k12, "karakterler": [kid], "prompt": "x"})
    kontrol("moda uymayan model reddedildi", r.status_code == 400)
    r = c.post("/api/donustur/teklif", json={"mod": "stil", "model": "omni-flash", "video": k12})
    kontrol("prompt/stil yoksa reddedildi", r.status_code == 400)
    t = c.post("/api/donustur/teklif", json={"mod": "nesne", "model": "wan-2.7", "video": k12, "karakterler": [kid],
                                             "referanslar": [{"yol": ctx["urun"], "rol": "nesne"}], "prompt": "x"}).json()
    kontrol("Wan (tek referans): yalnız ilki gönderildi notu", any("tek referans" in n for n in t["fiyat"]["notlar"]), str(t["fiyat"]["notlar"]))
    t = c.post("/api/donustur/teklif", json={"mod": "hareket", "model": "kling-v4", "video": k35, "bas": 0, "son": 6, "prompt": "x"}).json()
    kontrol("Kling 4 küçük kaynak (640×360) yerelde büyütüldü notu", any("büyütüldü" in n for n in t["fiyat"]["notlar"]), str(t)[:300])

    # --- parçalama: 20 sn + Grok (8 sn sınırı) → 3 parça + birleştirme
    t, is_ = teklif_onay(c, "/api/donustur/teklif", {"mod": "stil", "model": "grok", "video": k20, "stil": "kil"},
                         "dönüştür parçalı (grok)")
    if t:
        a = t["adimlar"]
        kontrol("parçalama: 3 fal adımı + 1 yerel birleştirme", len(a) == 4 and all("parça" in x["ad"] for x in a[:3])
                and a[3]["tutar"] == 0, str([x["ad"] for x in a]))
        kontrol("parçalama: parça başına fiyat (≈ 6.67 × 0.05)", all(abs(x["tutar"] - 0.3333) < 0.01 for x in a[:3]), str(a))
        kontrol("parçalama: toplam ≈ 20 × 0.05", abs(t["fiyat"]["tutar"] - 1.0) < 0.01, str(t["fiyat"]))
    if is_ and is_["durum"] == "tamamlandi":
        sure, akis = _probe(yol(is_["dosyalar"][0]["yol"]))
        kontrol(f"parçalama: birleşmiş video ≈ kaynak ({sure:.2f} sn)", abs(sure - 20) < 0.3)
        kontrol("parçalama: orijinal ses korundu", "audio" in akis, str(akis))
        kontrol("parçalama: ara çıktılar (3 parça)", len(is_.get("ara_ciktilar") or []) == 3, str(is_.get("ara_ciktilar")))
    t = c.post("/api/donustur/teklif", json={"mod": "nesne", "model": "wan-2.7", "video": k12, "prompt": "x"}).json()
    kontrol("Wan (10 sn) 12 sn klip → 2 parça", len(t.get("adimlar") or []) == 3, str(t)[:300])

    # --- sessiz kaynak
    t, is_ = teklif_onay(c, "/api/donustur/teklif", {"mod": "stil", "model": "omni-flash", "video": ks, "stil": "noir"},
                         "dönüştür sessiz kaynak")
    if t:
        kontrol("sessiz kaynak: ses adımı eklenmedi (tek adım)", not t["adimlar"], str(t["adimlar"]))
    t, is_ = teklif_onay(c, "/api/donustur/teklif", {"mod": "stil", "model": "grok", "video": ks, "bas": 0, "son": 6,
                                                    "stil": "noir", "ses_koru": False}, "dönüştür sessiz + ses kapalı")
    t, is_ = teklif_onay(c, "/api/donustur/teklif", {"mod": "stil", "model": "flux-3", "video": k20, "stil": "piksel",
                                                    "ses_koru": False}, "dönüştür 2 parça, model sesiyle")
    if is_ and is_["durum"] == "tamamlandi":
        sure, _ = _probe(yol(is_["dosyalar"][0]["yol"]))
        kontrol(f"ses kapalı + 2 parça birleşti ({sure:.2f} sn)", abs(sure - 20) < 0.3)

    # --- kalite yükselt: büyüt (daha ucuz model seçilir)
    if hareket_is:
        t, is_ = teklif_onay(c, "/api/donustur/buyut", {"is_id": hareket_is["id"]}, "büyüt")
        if t:
            kontrol("büyüt: ucuz olan seçildi + ses adımı", len(t["adimlar"]) == 2 and "upscale" in t["endpoint"], str(t)[:300])
        if is_ and is_["durum"] == "tamamlandi":
            kontrol("büyüt: ek.donustur kaynak korunuyor (karşılaştırma)", is_["ek"]["donustur"].get("kaynak") == hareket_is["ek"]["donustur"]["kaynak"])
    r = c.post("/api/donustur/buyut", json={"is_id": "yok"})
    kontrol("olmayan iş büyütülemez", r.status_code == 400)

    # --- stil kütüphanesi + kendi stilin (sahte abonelik)
    st = c.get("/api/donustur/stiller").json()
    kontrol("hazır stiller: id/ad/prompt/açıklama", all(x.get("id") and x.get("prompt") and x.get("aciklama") for x in st["hazir"]))
    gorseller = []
    for n, renk in enumerate(["0xaa3322", "0x2233aa", "0x22aa55"]):
        p = g / f"stil_{n}.png"
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={renk}:s=400x400",
                        "-frames:v", "1", str(p)], check=True)
        gorseller.append(yukle(p))
    r = c.post("/api/donustur/stiller", json={"ad": "Benim stilim", "gorseller": gorseller[:2]})
    kontrol("kendi stilin: 2 görsel reddedildi", r.status_code == 400)
    r = c.post("/api/donustur/stiller", json={"ad": "Benim stilim", "gorseller": gorseller})
    kontrol("kendi stilin: abonelik tarifi yazdı (sahte)", r.status_code == 200 and "Sahte stil" in r.json().get("prompt", ""), r.text[:200])
    sid = r.json().get("id")
    kontrol("kendi stilin listede", any(x["id"] == sid for x in c.get("/api/donustur/stiller").json()["kullanici"]))
    t = c.post("/api/donustur/teklif", json={"mod": "stil", "model": "kling-o3", "video": k12, "stil": sid}).json()
    kontrol("kendi stilin: prompt + stil görselleri referans", "Sahte stil" in t.get("prompt", "") and "style reference" in t.get("prompt", ""),
            str(t)[:300])
    kontrol("kendi stilin silindi", c.delete(f"/api/donustur/stiller/{sid}").status_code == 200 and
            not c.get("/api/donustur/stiller").json()["kullanici"])
    kontrol("hazır stil silinemez", c.delete("/api/donustur/stiller/anime").status_code == 404)

    # --- otomatik öneri (sahte abonelik)
    o = c.post("/api/donustur/oneri", json={"video": k12, "istek": "videoyu anime stiline çevir"}).json()
    kontrol("otomatik: stil modu + uygun model + 5 kare", o.get("mod") == "stil" and o.get("model") == "omni-flash"
            and len(o.get("kareler", [])) == 5 and o.get("prompt"), str(o)[:300])
    o = c.post("/api/donustur/oneri", json={"video": k12, "istek": "@Test_Ayşe bu dansı yapsın", "karakterler": [kid]}).json()
    kontrol("otomatik: kişili istek → hareket modu", o.get("mod") == "hareket" and o.get("gerekce"), str(o)[:300])
    r = c.post("/api/donustur/oneri", json={"video": k12, "istek": "  "})
    kontrol("otomatik: boş istek reddedildi", r.status_code == 400)
    r = c.post("/api/donustur/teklif", json={"mod": "otomatik", "model": "kling-o3", "video": k12, "prompt": "değiştir"})
    kontrol("otomatik modda doğrudan teklif (Lite)", r.status_code == 200, r.text[:200])

    # --- hareket kütüphanesi
    r = c.post("/api/donustur/hareketler", json={"ad": "Dans 1", "video": k20, "bas": 2, "son": 9})
    kontrol("hareket kaydedildi", r.status_code == 200 and abs(r.json()["sure"] - 7) < 0.1, r.text[:200])
    hk = r.json()
    kontrol("hareket klibi + kapak diskte", yol(hk["video"]).exists() and yol(hk["kapak"]).exists())
    kontrol("hareket listesi", [x["id"] for x in c.get("/api/donustur/hareketler").json()] == [hk["id"]])
    t = c.post("/api/donustur/teklif", json={"mod": "stil", "model": "omni-flash", "video": hk["video"], "stil": "vhs"})
    kontrol("hareket kaynak olarak kullanılabilir", t.status_code == 200, t.text[:200])
    kontrol("hareket silindi", c.delete(f"/api/donustur/hareketler/{hk['id']}").status_code == 200 and
            not c.get("/api/donustur/hareketler").json() and not yol(hk["video"]).exists())
    kontrol("olmayan hareket silinemez", c.delete("/api/donustur/hareketler/yok").status_code == 404)
    kontrol("adsız hareket reddedildi", c.post("/api/donustur/hareketler", json={"ad": " ", "video": k12}).status_code == 400)

    # --- link
    for kotu in ("merhaba", "ftp://ornek.com/v.mp4", "http://localhost:8800/x.mp4", "javascript:alert(1)"):
        kontrol(f"link reddedildi: {kotu}", c.post("/api/donustur/link", json={"url": kotu}).status_code == 400)
    r = c.post("/api/donustur/link", json={"url": "https://www.example.com/video/123"})
    kontrol("link (sahte) indirildi + bilgi", r.status_code == 200 and abs(r.json()["sure"] - 8) < 0.3 and r.json()["ses_var"], r.text[:200])
