"""WaveSpeed istemcisi (MAGI-2 image-to-video): yükle / gönder / sorgula / indir.

Anahtar ortamdan (WAVESPEED_API_KEY; sunucu .env'i fal_katman.env_yukle ile yükler). Anahtar hiçbir yere yazılmaz.
SAHTE modda (FABRIKA_SAHTE=1) hiçbir istek gitmez: fal_katman'ın sahte kalıbı gibi yerelde sahte video üretilir.
Sahte istek kimliği zaman damgası taşır → sunucu yeniden başlasa da durumu hesaplanır (bellek gerekmez).
Uyarı (WaveSpeed belgesi): gönderim isteği asla otomatik tekrarlanmaz — tekrar = ikinci, ücretli iş.
"""
import json
import os
import pathlib
import shutil
import subprocess
import time
import uuid

import httpx

import fal_katman as fk

B = "https://api.wavespeed.ai/api/v3"
MAGI2 = "sand-ai/magi-2/image-to-video"
SN_FIYAT = 0.08          # $/sn (WaveSpeed sayfası: 5 sn $0.40, 30 sn $2.40; ses ve oran ek ücret değil)
EN_AZ_SN, EN_COK_SN = 4, 30
ORANLAR = ("16:9", "9:16", "1:1", "4:3", "3:4", "21:9")


def _anahtar():
    a = os.environ.get("WAVESPEED_API_KEY")
    if not a:
        fk.env_yukle()
        a = os.environ.get("WAVESPEED_API_KEY")
    if not a:
        raise RuntimeError("WaveSpeed anahtarı tanımlı değil (.env içinde WAVESPEED_API_KEY olmalı).")
    return a


def _h():
    return {"Authorization": f"Bearer {_anahtar()}"}


def fiyat(sure):
    return round(int(sure) * SN_FIYAT, 4)


def _jpg(yol):
    """Önceden denenmiş yol (magi_zincir): kareyi %90 JPG olarak yükle."""
    yol = pathlib.Path(yol)
    if yol.suffix.lower() in (".jpg", ".jpeg"):
        return yol
    hedef = yol.with_suffix(".ws.jpg")
    if not hedef.exists():
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "90", str(yol), "--out", str(hedef)],
                       check=True, capture_output=True)
    return hedef


def yukle(yol):
    """Yerel görseli WaveSpeed'e yükler (ücretsiz), indirme adresini döndürür."""
    yol = _jpg(yol)
    if fk.SAHTE:
        return f"{fk.SAHTE_URL}/veri/sahte/ws_{yol.name}"
    with open(yol, "rb") as f:
        r = httpx.post(f"{B}/media/upload/binary", headers=_h(), files={"file": (yol.name, f, "image/jpeg")}, timeout=120)
    r.raise_for_status()
    return r.json()["data"]["download_url"]


def govde(resim_url, istem, sure, oran="9:16", ses=True):
    """MAGI-2 i2v istek gövdesi (araclar/magi_zincir.py ile aynı)."""
    return {"image": resim_url, "prompt": istem, "duration": int(sure),
            "aspect_ratio": oran if oran in ORANLAR else "9:16", "generate_audio": bool(ses)}


def gonder(model, g):
    """Tek gönderim (tekrar YOK). İstek kimliğini döndürür."""
    if fk.SAHTE:
        if "SAHTE_HATA" in json.dumps(g):
            raise RuntimeError("Sahte hata: WaveSpeed isteği reddetti (test)")
        return f"sahte-ws-{time.time():.3f}-{uuid.uuid4().hex[:8]}"
    r = httpx.post(f"{B}/{model}", headers={**_h(), "Content-Type": "application/json"}, json=g, timeout=60)
    d = r.json() if r.content else {}
    if r.status_code != 200 or d.get("code") != 200:
        raise RuntimeError(f"WaveSpeed isteği kabul etmedi: {str(d.get('message') or r.text)[:300]}")
    return d["data"]["id"]


def sorgula(rid):
    """-> ("kuyrukta" | "isleniyor" | "bitti" | "hata", {"cikti": [url...], "hata": str})"""
    if rid.startswith("sahte-ws-"):
        gecen = time.time() - float(rid.split("-")[2])
        if gecen < 1:
            return "kuyrukta", {}
        if gecen < 2:
            return "isleniyor", {}
        return "bitti", {"cikti": [f"sahte:{rid}"]}
    r = httpx.get(f"{B}/predictions/{rid}/result", headers=_h(), timeout=60)
    if r.status_code == 429 or r.status_code >= 500:
        return "kuyrukta", {}
    r.raise_for_status()
    d = r.json().get("data") or {}
    st = d.get("status")
    if st == "completed":
        return "bitti", {"cikti": [x for x in d.get("outputs") or [] if isinstance(x, str)]}
    if st in ("failed", "cancelled", "timeout", "deleted"):
        return "hata", {"hata": f"WaveSpeed: {st} — {str(d.get('error') or '')[:300]}"}
    return ("isleniyor" if st == "processing" else "kuyrukta"), {}


def indir(url, hedef):
    """Sonuç videosunu hedef yola indirir (sahte modda yerelde sahte video)."""
    hedef = pathlib.Path(hedef)
    if url.startswith("sahte:"):
        f, _ = fk._sahte_medya("video", {})
        shutil.move(str(f), hedef)
        return hedef
    with httpx.stream("GET", url, timeout=300, follow_redirects=True) as r:
        r.raise_for_status()
        with open(hedef, "wb") as f:
            for parca in r.iter_bytes():
                f.write(parca)
    return hedef
