"""Basit mod, 2. kısım: "Videomu dönüştür" ve "Sahneyi kendim kurayım" için sade fiyat kademeleri.

Arka uç kopyalanmaz: dönüştür kademeleri donustur.tablo'dan (aynı fiyat hesabı) seçilir; sahne fiyatları
taslak.py'nin göndereceği aynı girdilerle fal_katman.fiyat_tahmin'den gelir. Hiçbiri teklif oluşturmaz, ücretsizdir.
Üretim her zaman Pro'nun aynı teklif uçlarıyla (/api/donustur/teklif, /api/taslak/*-teklif) ve satın alma onayıyla olur.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import donustur as DN
import fal_katman as fk
import taslak as T

router = APIRouter()

# Kademe → Pro'daki kalite + model tercih sırası
EN_IYI_SIRA = ["kling-v4", "kling-o3", "happy-horse", "seedance-2.5"]


class DonusturKademe(DN.DonusturIstek):
    tercih: str | None = None       # "Sen anla" önerisinin modeli (Dengeli kademede kullanılır)


def _satir(satirlar, mid):
    return next((s for s in satirlar if s["id"] == mid and s["uygun"] and s["tutar"] is not None), None)


@router.post("/api/basit/donustur/kademeler")
def donustur_kademeler(i: DonusturKademe):
    """Hızlı / Dengeli / En iyi: her biri {kalite, model, ad, tutar, parca}. Ücretsiz hesap."""
    mod = "otomatik" if i.mod == "otomatik" else i.mod
    sonuc = {}
    for kademe, kalite in (("hizli", "480p"), ("dengeli", "720p"), ("eniyi", "1080p")):
        g = i.model_copy(update={"kalite": kalite, "model": None, "mod": mod})
        satirlar = DN.tablo(g)["satirlar"]
        uygun = [s for s in satirlar if s["uygun"] and s["tutar"] is not None]
        if not uygun:
            sonuc[kademe] = None
            continue
        if kademe == "hizli":
            s = min(uygun, key=lambda x: x["tutar"])
        elif kademe == "dengeli":
            s = (_satir(satirlar, i.tercih) if i.tercih else None) or next((x for x in uygun if x.get("onerilen")), None) \
                or min(uygun, key=lambda x: x["tutar"])
        else:
            s = next((_satir(satirlar, m) for m in EN_IYI_SIRA if _satir(satirlar, m)), None) or max(uygun, key=lambda x: x["tutar"])
        onceki = sonuc.get("dengeli" if kademe == "eniyi" else "hizli") if kademe != "hizli" else None
        if onceki and onceki["model"] == s["id"] and abs(onceki["tutar"] - s["tutar"]) < 0.005:
            # aynı model aynı fiyat → kullanıcıya iki ayrı kart gibi gösterme: daha iyi bir model ara, yoksa kademeyi gizle
            daha = sorted((x for x in uygun if x["id"] != s["id"] and x["tutar"] > onceki["tutar"]), key=lambda x: x["tutar"])
            if not daha:
                sonuc[kademe] = None
                continue
            s = daha[0]
        sonuc[kademe] = {"kalite": kalite, "model": s["id"], "ad": s["ad"], "tutar": s["tutar"], "parca": s["parca"],
                         "uyari": s.get("neden") or ""}
    return sonuc


class SahneFiyat(BaseModel):
    sure: float = 5
    adet: int = 2


KARE_MODEL = {"hizli": "fal-ai/nano-banana/edit", "dengeli": "fal-ai/nano-banana-pro/edit", "eniyi": "fal-ai/nano-banana-pro/edit"}


def _kare_sayisi(sure):
    return max(9, int(sure * 24 / 8) * 8 + 1)


@router.post("/api/basit/sahne/fiyatlar")
def sahne_fiyatlar(i: SahneFiyat):
    """Sahne → gerçek: fotoğraf (anahtar kare) ve video kademelerinin tahmini fiyatı. Ücretsiz hesap."""
    if not 1 <= i.sure <= 15:
        raise HTTPException(400, "Süre 1–15 sn olmalı.")
    n = _kare_sayisi(i.sure)
    uzun = n > T.SINIR["720p"]
    kare, video = {}, {}
    for k, ep in KARE_MODEL.items():
        f = fk.fiyat_tahmin(ep, {"prompt": "x", "num_images": max(1, min(i.adet, 4))})
        kare[k] = {"endpoint": ep, "tutar": f.get("tutar")}
    for k, (cz, detay) in {"hizli": ("480p", False), "dengeli": ("480p" if uzun else "720p", False),
                           "eniyi": ("480p" if uzun else "720p", True)}.items():
        f = fk.fiyat_tahmin(T.RENDER_TO_REAL, {"prompt": "x", "resolution": cz, "num_frames": n, "frames_per_second": 24,
                                               "enable_detail_refine": detay, "generate_audio": True})
        video[k] = {"cozunurluk": cz, "detay": detay, "tutar": f.get("tutar")}
    return {"kare": kare, "video": video, "kare_sayisi": n, "uzun": uzun}
