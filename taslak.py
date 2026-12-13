"""4. aşama: 3D taslak → video.

Tarayıcıdaki Three.js editöründe sahne kurulur (mankenler, objeler, kamera yolu) ve "kil" render kareleri
buraya gönderilir → ffmpeg ile clay.mp4 + ilk kare. Sonra:
  (1) anahtar kare: ilk kil karesi + karakter referansları → görsel düzenleme modeli (geometri kilitli prompt)
  (2) video: fal-ai/ltx-2.3-quality/render-to-real (kil video = hareket, anahtar kare = görünüm)
Yöntem fal.ai'nin "clay render to real" yazısındaki boru hattına dayanır.
"""
import datetime
import json
import shutil
import subprocess
import uuid

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

import sunucu as S

router = APIRouter()
TASLAK = S.VERI / "taslak"
RENDER_TO_REAL = "fal-ai/ltx-2.3-quality/render-to-real"
SINIR = {"720p": 145, "480p": 361}   # ~6 sn / ~15 sn @24fps (8k+1 kare)


def _klasor(tid):
    if not tid or "/" in tid or ".." in tid:
        raise HTTPException(400, "Geçersiz taslak.")
    k = TASLAK / tid
    if not (k / "taslak.json").exists():
        raise HTTPException(404, "Taslak bulunamadı.")
    return k


def _oku(tid):
    return json.loads((_klasor(tid) / "taslak.json").read_text())


@router.post("/api/taslak/kaydet")
async def kaydet(ad: str = Form("Taslak"), sahne: str = Form("{}"), fps: int = Form(24),
                 tid: str = Form(""), sohbet: str = Form("[]"), kareler: list[UploadFile] = File(...)):
    if len(kareler) < 9:
        raise HTTPException(400, "En az 9 kare gerekli.")
    n = len(kareler)
    if (n - 1) % 8:
        raise HTTPException(400, f"Kare sayısı 8k+1 olmalı (şu an {n}).")
    yeni = not tid
    tid = tid or uuid.uuid4().hex[:10]
    k = TASLAK / tid
    if k.exists() and not yeni:
        shutil.rmtree(k / "kareler", ignore_errors=True)
    (k / "kareler").mkdir(parents=True, exist_ok=True)
    for i, f in enumerate(kareler):
        (k / "kareler" / f"f_{i:04d}.jpg").write_bytes(await f.read())
    video = k / "clay.mp4"
    r = subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-framerate", str(fps), "-i",
                        str(k / "kareler" / "f_%04d.jpg"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                        "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-movflags", "+faststart",
                        str(video)], capture_output=True, text=True)
    if r.returncode != 0:
        raise HTTPException(500, f"Video oluşturulamadı: {r.stderr[-300:]}")
    shutil.copy(k / "kareler" / "f_0000.jpg", k / "ilk_kare.jpg")
    shutil.rmtree(k / "kareler", ignore_errors=True)
    try:
        sahne_json = json.loads(sahne)
    except Exception:
        sahne_json = {}
    try:
        sohbet_json = json.loads(sohbet)
        sohbet_json = sohbet_json if isinstance(sohbet_json, list) else []
    except Exception:
        sohbet_json = []
    bilgi = {"id": tid, "ad": ad, "kare_sayisi": n, "fps": fps, "sure": round(n / fps, 2), "sahne": sahne_json,
             "sohbet": sohbet_json[-200:],
             "video": f"/veri/taslak/{tid}/clay.mp4", "ilk_kare": f"/veri/taslak/{tid}/ilk_kare.jpg",
             "tarih": datetime.datetime.now().isoformat(timespec="seconds")}
    (k / "taslak.json").write_text(json.dumps(bilgi, ensure_ascii=False))
    return bilgi


@router.get("/api/taslak/liste")
def liste():
    if not TASLAK.exists():
        return []
    sonuc = []
    for f in sorted(TASLAK.glob("*/taslak.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        d = json.loads(f.read_text())
        d.pop("sahne", None)
        d.pop("sohbet", None)
        sonuc.append(d)
    return sonuc


@router.get("/api/taslak/{tid}")
def getir(tid: str):
    return _oku(tid)


@router.delete("/api/taslak/{tid}")
def sil(tid: str):
    shutil.rmtree(_klasor(tid))
    return {"ok": True}


class KareIstek(BaseModel):
    taslak_id: str
    sahne_tarifi: str               # "rainy neon street at night, a woman walking toward camera"
    stil: str = "photorealistic, cinematic 35mm film, natural light"
    karakterler: list[str] = []
    adet: int = 2
    endpoint: str = "fal-ai/nano-banana-pro/edit"


@router.post("/api/taslak/kare-teklif")
def kare_teklif(i: KareIstek):
    t = _oku(i.taslak_id)
    if not i.sahne_tarifi.strip():
        raise HTTPException(400, "Sahne tarifi boş olamaz.")
    import sahne_sohbet as SS
    sema = {a["ad"] for a in S.fk.form_semasi(i.endpoint)["alanlar"]}
    if SS.sahne_referanslari(t.get("sahne")):
        return _kare_teklif_referansli(i, t, sema)
    refs = [t["ilk_kare"]]
    tanimlar = []
    for kid in i.karakterler:
        k = S._karakter_oku(kid)
        if k["gorseller"]:
            refs.append(k["gorseller"][0])
            tanimlar.append(f"{k['ad']}" + (f" ({k['tanim']})" if k.get("tanim") else ""))
    rol = ""
    if len(refs) > 1:
        rol = (f" Images 2-{len(refs)} are identity references for the characters ({'; '.join(tanimlar)}): use their faces, "
               "hair and clothing for the grey mannequins, in the same order from left to right.")
    prompt = ("Image 1 is a grey clay 3D layout render and the ONLY source of truth for composition: keep the exact camera "
              "angle, framing, perspective, horizon line, and the position, size, pose and silhouette of every object and "
              "figure. Do not zoom out, do not recompose, do not add or remove objects." + rol +
              f" Turn it into a real photograph: {i.sahne_tarifi.strip()}. Style: {i.stil.strip()}. Grey mannequins become "
              "real people, grey blocks become the real objects they stand for. Self-check: overlaid at 50% on image 1 "
              "there must be no double edges.")
    return S.zincir_teklif("3D taslak → anahtar kare", [{
        "tur": "fal", "endpoint": i.endpoint, "ad": "Anahtar kare",
        "girdi": {"prompt": prompt, "image_urls": refs, "num_images": max(1, min(i.adet, 4)), "aspect_ratio": "auto"},
    }], {"taslak": i.taslak_id})


KILIT = ("Image 1 is a grey clay 3D layout render and the ONLY source of truth for composition: keep the exact camera "
         "angle, framing, perspective, horizon line, and the position, size, pose and silhouette of every object and "
         "figure. Do not zoom out, do not recompose, do not add or remove objects.")


def _kare_teklif_referansli(i, t, sema):
    """Sahnedeki nesnelere atanmış referanslar: kil kare = Image 1, referanslar onun ardından numaralanır ve her
    nesne için "the clay mannequin 'Ayşe' (left side of the frame) must become @Ayşe" eşlemesi prompt'a girer."""
    import sahne_sohbet as SS
    import yaratici as Y
    urller, tarif, kisiler = SS.referans_paketi(t.get("sahne"), bas=1)
    ekstra = [k for k in S.etiketli_karakterler(i.sahne_tarifi, i.karakterler) if k not in kisiler]
    if ekstra:                                     # sahnede eşlenmemiş, elle seçilmiş kişiler: soldan sağa
        e_urller, e_tarif = Y.referanslar(ekstra, [], 1 + len(urller))
        urller += e_urller
        tarif += "\n" + e_tarif.replace("REFERENCES (in order)\n", "") + \
            "\nThe remaining unmapped grey mannequins become these people, from left to right."
    notlar = []
    if "image_urls" in sema:
        girdi_ref = {"image_urls": [t["ilk_kare"]] + urller}
    else:
        girdi_ref = {"image_url": t["ilk_kare"]}
        notlar.append("Bu model tek görsel alıyor: nesnelere atanan referans görselleri GÖNDERİLEMEDİ (yalnız metin "
                      "eşlemesi gider). Referanslar için Nano Banana Pro / Seedream gibi çok görselli bir model seç.")
    prompt = (KILIT + "\n\n" + tarif + f"\n\nTurn it into a real photograph: {i.sahne_tarifi.strip()}. Style: {i.stil.strip()}. "
              "Grey mannequins become real people, grey blocks become the real objects they stand for. Self-check: "
              "overlaid at 50% on image 1 there must be no double edges.")
    teklif = S.zincir_teklif("3D taslak → anahtar kare", [{
        "tur": "fal", "endpoint": i.endpoint, "ad": "Anahtar kare",
        "girdi": {"prompt": prompt, **girdi_ref, "num_images": max(1, min(i.adet, 4)), "aspect_ratio": "auto"},
    }], {"taslak": i.taslak_id})
    teklif["fiyat"]["notlar"] = notlar + teklif["fiyat"].get("notlar", [])
    teklif["referans_sayisi"] = len(urller)
    return teklif


class VideoIstek(BaseModel):
    taslak_id: str
    kare: str | None = None          # seçilen anahtar kare; yoksa sadece kil render sürer
    aksiyon: str                     # ne oluyor: hareket, yön, kamera, ses ipuçları
    yogunluk: str = "strong-v2"
    cozunurluk: str = "720p"
    ses: bool = True
    detay: bool = False


@router.post("/api/taslak/video-teklif")
def video_teklif(i: VideoIstek):
    t = _oku(i.taslak_id)
    if i.cozunurluk not in SINIR:
        raise HTTPException(400, "Çözünürlük 480p veya 720p olmalı.")
    if t["kare_sayisi"] > SINIR[i.cozunurluk]:
        raise HTTPException(400, f"{i.cozunurluk} için en fazla {SINIR[i.cozunurluk]} kare (~{SINIR[i.cozunurluk] // 24} sn) "
                                 f"olabilir; taslak {t['kare_sayisi']} kare. 480p seç ya da süreyi kısalt.")
    if not i.aksiyon.strip():
        raise HTTPException(400, "Ne olduğunu anlatan bir aksiyon cümlesi yaz.")
    girdi = {"video_url": t["video"], "prompt": "3DREAL. " + i.aksiyon.strip(), "intensity": i.yogunluk,
             "resolution": i.cozunurluk, "num_frames": t["kare_sayisi"], "frames_per_second": t["fps"],
             "generate_audio": i.ses, "enable_detail_refine": i.detay}
    import sahne_sohbet as SS
    refs = SS.sahne_referanslari(t.get("sahne"))
    notlar = []
    if i.kare:
        girdi["image_url"] = i.kare
        if refs:
            kisiler = []
            for n, r in refs:
                if r.get("karakter"):
                    k = S._karakter_oku(r["karakter"])
                    kisiler.append(f"'{n.get('ad')}' is @{S.etiket_adi(k['ad'])}" + (f" ({k['tanim']})" if k.get("tanim") else ""))
            if kisiler:
                girdi["prompt"] += " Keep every person's identity exactly as in the start image: " + "; ".join(kisiler) + "."
    elif refs:
        notlar.append("Render-to-real yalnız TEK görsel (anahtar kare) alır: nesnelere atanan referanslar bu videoya "
                      "gidemez. Önce 2. adımda anahtar kare üret ve seç; referanslar oradan videoya taşınır.")
    teklif = S.zincir_teklif("3D taslak → video", [{"tur": "fal", "endpoint": RENDER_TO_REAL, "ad": "Render-to-real",
                                                  "girdi": girdi}], {"taslak": i.taslak_id})
    teklif["fiyat"]["notlar"] = notlar + teklif["fiyat"].get("notlar", [])
    return teklif
