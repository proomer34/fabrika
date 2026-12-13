"""2. aşama: videoda karakter değiştirme.

Video yükle → yerel analiz (kareler + macOS Vision ile kişi tespiti, ücretsiz) → kişi seç →
karakter + mod (tüm karakter / sadece yüz) + model seç → teklif → onay → zincir:
[kırp (yerel)] → [model (fal)] → [orijinal sesi geri koy (yerel)].
"""
import json
import pathlib
import subprocess
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import fal_katman as fk
import sunucu as S

router = APIRouter()
ANALIZ = S.VERI / "analiz"
DEDEKTOR = S.KOK / "araclar" / "insan_bul"

MODELLER = {
    "wan": {
        "endpoint": "fal-ai/wan/v2.2-14b/animate/replace",
        "ad": "Wan Animate Replace (ekonomik)",
        "aciklama": "Videodaki ana kişiyi karakterinle değiştirir; ortam ve ışık korunur. Tek kişili videolar için ideal.",
        "modlar": ["tum"], "min": 2, "max": 30,
    },
    "recast": {
        "endpoint": "minimax/h3-max/recast",
        "ad": "MiniMax H3 Recast (en iyi, pahalı)",
        "aciklama": "Kalabalık videoda seçtiğin kişiyi değiştirir; ses, kurgu ve kamera korunur. 'Sadece yüz' modu da bununla çalışır.",
        "modlar": ["tum", "yuz"], "min": 5, "max": 30,
    },
    "kling": {
        "endpoint": "fal-ai/kling-video/v3/standard/motion-control",
        "ad": "Kling Motion Control (hareket aktarımı)",
        "aciklama": "Videodaki hareketi karakterine aktarır; arka plan karakter görselinden gelir, videonun ortamı değil.",
        "modlar": ["tum"], "min": 3, "max": 30,
    },
}


def _calistir(*args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[-400:] or "komut başarısız")
    return r.stdout


def video_bilgi(yol):
    d = json.loads(_calistir("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(yol)))
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    if not v:
        raise HTTPException(400, "Dosyada video akışı yok.")
    sure = float(d["format"].get("duration") or v.get("duration") or 0)
    w, h = int(v["width"]), int(v["height"])
    don = int((v.get("tags") or {}).get("rotate", 0) or 0)
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            don = int(sd["rotation"])
    if abs(don) in (90, 270):
        w, h = h, w
    return {"sure": round(sure, 2), "genislik": w, "yukseklik": h,
            "ses_var": any(s["codec_type"] == "audio" for s in d["streams"])}


def _konum_etiketleri(n):
    if n == 1:
        return [("the person", "Kişi")]
    if n == 2:
        return [("the person on the left", "Soldaki"), ("the person on the right", "Sağdaki")]
    if n == 3:
        return [("the person on the left", "Soldaki"), ("the person in the middle", "Ortadaki"),
                ("the person on the right", "Sağdaki")]
    sira = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"]
    return [(f"the {sira[i] if i < len(sira) else str(i + 1) + 'th'} person from the left", f"Soldan {i + 1}.")
            for i in range(n)]


def _kisileri_birlestir(kayit):
    """İnsan kutuları + insan kutusuna düşmeyen yüzlerden tahmini gövde kutuları."""
    kisiler = [dict(i["kutu"], guven=i["guven"]) for i in kayit.get("insanlar", []) if i["guven"] >= 0.3]
    for y in kayit.get("yuzler", []):
        k = y["kutu"]
        cx, cy = k["x"] + k["w"] / 2, k["y"] + k["h"] / 2
        if not any(p["x"] <= cx <= p["x"] + p["w"] and p["y"] <= cy <= p["y"] + p["h"] for p in kisiler):
            gw, gh = k["w"] * 3, k["h"] * 6
            x, yy = max(0, cx - gw / 2), max(0, k["y"] - k["h"] * 0.3)
            kisiler.append({"x": x, "y": yy, "w": min(gw, 1 - x), "h": min(gh, 1 - yy), "guven": y["guven"],
                            "yuzden": True})
    kisiler.sort(key=lambda p: p["x"] + p["w"] / 2)
    return kisiler


class AnalizIstek(BaseModel):
    video: str


@router.post("/api/degistir/analiz")
def analiz(istek: AnalizIstek):
    yol = S._yerel_yol(istek.video)
    if not yol or not yol.exists():
        raise HTTPException(400, "Video bulunamadı, tekrar yükle.")
    bilgi = video_bilgi(yol)
    aid = uuid.uuid4().hex[:10]
    klasor = ANALIZ / aid
    klasor.mkdir(parents=True)
    kareler = []
    for n, oran in enumerate((0.15, 0.5, 0.85)):
        hedef = klasor / f"kare_{n}.jpg"
        _calistir("ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", f"{bilgi['sure'] * oran:.2f}", "-i", str(yol),
                  "-frames:v", "1", "-q:v", "3", str(hedef))
        if hedef.exists():
            kareler.append(hedef)
    if not kareler:
        raise HTTPException(400, "Videodan kare çıkarılamadı.")
    tespit = []
    uyarilar = []
    if DEDEKTOR.exists():
        try:
            tespit = json.loads(_calistir(str(DEDEKTOR), *map(str, kareler)))
        except Exception as e:
            uyarilar.append(f"Kişi tespiti çalışmadı: {e}")
    else:
        uyarilar.append("Kişi dedektörü derlenmemiş (araclar/insan_bul).")
    adaylar = [(_kisileri_birlestir(k), i) for i, k in enumerate(tespit)]
    # en çok kişinin göründüğü kare; eşitlikte ortadaki
    adaylar.sort(key=lambda a: (len(a[0]), a[1] == 1), reverse=True)
    kisiler, kare_no = adaylar[0] if adaylar else ([], 1 if len(kareler) > 1 else 0)
    kare = kareler[kare_no]
    W, H = bilgi["genislik"], bilgi["yukseklik"]
    etiketler = _konum_etiketleri(len(kisiler)) if kisiler else []
    sonuc_kisiler = []
    for n, (p, (en, tr)) in enumerate(zip(kisiler, etiketler)):
        kesit = klasor / f"kisi_{n}.jpg"
        x, y, w, h = int(p["x"] * W), int(p["y"] * H), max(2, int(p["w"] * W)), max(2, int(p["h"] * H))
        try:
            _calistir("ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(kare), "-vf",
                      f"crop={min(w, W - x)}:{min(h, H - y)}:{x}:{y}", "-q:v", "3", str(kesit))
        except Exception:
            kesit = None
        sonuc_kisiler.append({"no": n, "kutu": {k: round(p[k], 4) for k in ("x", "y", "w", "h")},
                              "konum_en": en, "konum_tr": tr,
                              "kesit": f"/veri/analiz/{aid}/{kesit.name}" if kesit else None})
    if not sonuc_kisiler:
        uyarilar.append("Videoda kişi bulunamadı. Yine de 'ana kişi' değiştirilmeyi denenebilir.")
    if bilgi["sure"] > 30:
        uyarilar.append("Video 30 saniyeden uzun: modeller en fazla 30 sn kabul ediyor, aşağıdan kırp.")
    return {"id": aid, **bilgi, "video": istek.video,
            "kareler": [f"/veri/analiz/{aid}/{k.name}" for k in kareler],
            "secili_kare": f"/veri/analiz/{aid}/{kare.name}", "kisiler": sonuc_kisiler, "uyarilar": uyarilar}


@router.get("/api/degistir/modeller")
def modeller():
    fiyat = fk.fiyat_listesi([m["endpoint"] for m in MODELLER.values()])
    sonuc = []
    for mid, m in MODELLER.items():
        f = fiyat.get(m["endpoint"], {})
        sonuc.append({"id": mid, **m, "fiyat": {k: v for k, v in f.items() if not k.startswith("_")} or None})
    return sonuc


class DegistirIstek(BaseModel):
    video: str
    karakter_id: str
    mod: str = "tum"            # tum | yuz
    model: str = "wan"          # wan | recast | kling
    bas: float | None = None
    son: float | None = None
    kisi_no: int | None = None
    kisi_sayisi: int = 0
    hedef_aciklama: str = ""    # kullanıcının yazdığı/öntanımlı hedef tarifi (İngilizce olması daha iyi)
    ses_koru: bool = True
    cozunurluk: str | None = None


def _prompt(istek, hedef, tanim):
    kim = f" ({tanim})" if tanim else ""
    if istek.model == "kling":
        return "The character from the reference image performs exactly the same movements and gestures as in the video."
    if istek.mod == "yuz":
        return (f"Swap only the face of {hedef} with the face from the reference photo{kim}: facial features and "
                "skin tone. Keep their original hairstyle, body, clothing, motion, expressions, timing, camera, "
                "lighting and audio. Everyone and everything else stays exactly the same.")
    return (f"Replace only {hedef} with the person from the reference photo{kim}: new identity, face, hair, body "
            "and clothing from the reference. Keep the original motion, timing, camera, cuts, lighting, background "
            "and audio. All other people stay exactly as they are.")


@router.post("/api/degistir/teklif")
def teklif(istek: DegistirIstek):
    if istek.model not in MODELLER:
        raise HTTPException(400, "Bilinmeyen model.")
    m = MODELLER[istek.model]
    if istek.mod not in m["modlar"]:
        raise HTTPException(400, f"'{m['ad']}' modeli bu modu desteklemiyor. 'Sadece yüz' için Recast seç.")
    yol = S._yerel_yol(istek.video)
    if not yol or not yol.exists():
        raise HTTPException(400, "Video bulunamadı.")
    bilgi = video_bilgi(yol)
    bas = max(0.0, istek.bas or 0.0)
    son = min(bilgi["sure"], istek.son or bilgi["sure"])
    if son - bas < 0.5:
        raise HTTPException(400, "Kırpma aralığı çok kısa.")
    sure = round(son - bas, 2)
    if sure < m["min"]:
        raise HTTPException(400, f"{m['ad']} en az {m['min']} sn video ister (şu an {sure} sn).")
    if sure > m["max"]:
        raise HTTPException(400, f"{m['ad']} en fazla {m['max']} sn video kabul eder (şu an {sure} sn). Kırp.")
    k = S._karakter_oku(istek.karakter_id)
    if not k["gorseller"]:
        raise HTTPException(400, "Karakterin görseli yok.")
    hedef = istek.hedef_aciklama.strip() or (
        _konum_etiketleri(istek.kisi_sayisi)[istek.kisi_no][0]
        if istek.kisi_no is not None and istek.kisi_sayisi else "the main person")

    adimlar = []
    kirp = bas > 0.05 or son < bilgi["sure"] - 0.05
    kaynak = istek.video
    if kirp:
        adimlar.append({"tur": "yerel", "islem": "kirp", "ad": f"Kırp ({bas:g}–{son:g} sn)",
                        "kaynak": istek.video, "bas": bas, "son": son})
        kaynak = "@0.video"
    if istek.model == "wan":
        girdi = {"video_url": kaynak, "image_url": k["gorseller"][0], "resolution": istek.cozunurluk or "720p"}
    elif istek.model == "recast":
        girdi = {"video_url": kaynak, "reference_image_urls": [k["gorseller"][0]],
                 "prompt": _prompt(istek, hedef, k.get("tanim", "")), "resolution": istek.cozunurluk or "768P"}
    else:
        girdi = {"video_url": kaynak, "image_url": k["gorseller"][0], "character_orientation": "video",
                 "keep_original_sound": istek.ses_koru, "prompt": _prompt(istek, hedef, "")}
    adimlar.append({"tur": "fal", "endpoint": m["endpoint"], "girdi": girdi, "ad": m["ad"],
                    "fiyat_girdi": {"duration": sure}})
    if istek.ses_koru and bilgi["ses_var"] and istek.model == "wan":
        adimlar.append({"tur": "yerel", "islem": "ses_ekle", "ad": "Orijinal sesi geri koy",
                        "video": f"@{len(adimlar) - 1}.video", "ses_kaynak": kaynak})
    t = S.zincir_teklif(f"Değiştir: {k['ad']} ({'sadece yüz' if istek.mod == 'yuz' else 'tüm karakter'})",
                        adimlar, {"degistir": {"kaynak": istek.video, "karakter": k["id"]}})
    if istek.model == "recast":
        t["fiyat"]["notlar"].append("Recast'in fiyatı videoya göre değişir; gösterilen tutar fal.ai ortalaması.")
    return t


# --- Yerel işlemler --------------------------------------------------------------
def _yerel_dosya(ref, ciktilar):
    """'@1.video' veya '/veri/...' → diskteki dosya yolu."""
    if ref.startswith("@"):
        i, tur = ref[1:].split(".")[:2]
        onek = {"video": "video", "ses": "audio", "gorsel": "image"}[tur]
        d = next(d for d in ciktilar[int(i)] if (d.get("tip") or "").startswith(onek))
        ref = d["yol"]
    yol = S._yerel_yol(ref)
    if not yol or not yol.exists():
        raise RuntimeError(f"Yerel dosya bulunamadı: {ref}")
    return yol


def _kirp(iid, adim, ciktilar):
    kaynak = _yerel_dosya(adim["kaynak"], ciktilar)
    hedef = S.CIKTI / f"{iid}_kirp.mp4"
    _calistir("ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", str(adim["bas"]), "-to", str(adim["son"]),
              "-i", str(kaynak), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
              "-c:a", "aac", "-movflags", "+faststart", str(hedef))
    return [{"yol": f"/veri/ciktilar/{hedef.name}", "tip": "video/mp4"}]


def _ses_ekle(iid, adim, ciktilar):
    video = _yerel_dosya(adim["video"], ciktilar)
    ses = _yerel_dosya(adim["ses_kaynak"], ciktilar)
    hedef = S.CIKTI / f"{iid}_sesli.mp4"
    _calistir("ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(video), "-i", str(ses),
              "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "copy", "-c:a", "aac", "-shortest",
              "-movflags", "+faststart", str(hedef))
    return [{"yol": f"/veri/ciktilar/{hedef.name}", "tip": "video/mp4"}]


S.YEREL_ISLEMLER.update({"kirp": _kirp, "ses_ekle": _ses_ekle})
