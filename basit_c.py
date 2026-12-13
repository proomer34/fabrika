"""Basit mod: ürün videosu / kapak / hazır tarif akışları için ücretsiz fiyat tahminleri.

Teklif oluşturmaz, para harcamaz; yalnız kartlarda "≈ $" göstermek için. Asıl işler Pro'nun aynı uç noktalarına gider
(/api/ugc/*, /api/beyin/*, /api/youtube/*, /api/tarifler/{id}/teklif).
"""
import math

from fastapi import APIRouter
from pydantic import BaseModel

import elevenlabs as el
import fal_katman as fk
import sunucu as S
import ugc

router = APIRouter()


def _tahmin(endpoint, girdi):
    try:
        f = fk.fiyat_tahmin(endpoint, girdi)
        return {"tutar": f.get("tutar"), "detay": f.get("detay") or f.get("aciklama") or ""}
    except Exception as e:  # fiyat servisi yoksa kart fiyatsız görünür
        return {"tutar": None, "detay": str(e)[:120]}


class UrunFiyatIstek(BaseModel):
    senaryo: str = ""


@router.post("/api/basit/urun-fiyatlar")
def urun_fiyatlar(i: UrunFiyatIstek):
    """Ürün videosu kalite kartları: her konuşan-video modeli için bu metnin süresine göre tahmini tutar."""
    sure = el.sure_tahmini(i.senaryo.strip() or "x" * 140)
    avatar = {}
    for k, m in ugc.AVATAR_MODELLERI.items():
        avatar[k] = {**_tahmin(m["endpoint"], {"duration": math.ceil(sure), **m.get("sabit", {})}), "ad": m["ad"]}
    veo = {}
    dur = next((d for d in (4, 6, 8) if d >= sure), None)
    for k, m in ugc.VEO_MODELLERI.items():
        veo[k] = {**(_tahmin(m["endpoint"], {"duration": f"{dur}s", "generate_audio": True}) if dur else
                     {"tutar": None, "detay": "8 sn'den uzun"}), "ad": m["ad"]}
    return {"sure": sure, "kredi": el.kredi_tahmini(i.senaryo, "eleven_multilingual_v2"), "avatar": avatar, "veo": veo,
            "veo_sigar": sure <= 8.5}


@router.get("/api/basit/tarif-fiyatlar")
def tarif_fiyatlar():
    """Hazır tarif kartları: tarifin sabit ayarlarıyla tahmini tutar."""
    sonuc = {}
    for t in S._tarifler():
        sonuc[t["id"]] = _tahmin(t["endpoint"], {"prompt": "x", **t.get("sabit", {})})
    return sonuc
