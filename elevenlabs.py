"""ElevenLabs: ses listesi (ücretsiz) ve seslendirme (kredi harcar; sahte modda harcamaz)."""
import os
import time
import uuid

import httpx

import fal_katman as fk

API = "https://api.elevenlabs.io"
MODELLER = {
    "eleven_multilingual_v2": {"ad": "Multilingual v2 (en doğal)", "kredi_carpani": 1.0},
    "eleven_v3": {"ad": "Eleven v3 (en duygusal)", "kredi_carpani": 1.0},
    "eleven_flash_v2_5": {"ad": "Flash v2.5 (yarı kredi)", "kredi_carpani": 0.5},
}
_SES_BELLEK = {"zaman": 0, "liste": []}


def _anahtar():
    return os.environ.get("ELEVENLABS_API_KEY", "")


def var_mi():
    return bool(_anahtar())


def sesler():
    if not var_mi():
        return []
    if time.time() - _SES_BELLEK["zaman"] < 3600 and _SES_BELLEK["liste"]:
        return _SES_BELLEK["liste"]
    liste, token = [], None
    for _ in range(10):
        p = {"page_size": 100}
        if token:
            p["next_page_token"] = token
        r = httpx.get(f"{API}/v2/voices", params=p, headers={"xi-api-key": _anahtar()}, timeout=30)
        r.raise_for_status()
        d = r.json()
        for v in d.get("voices", []):
            et = v.get("labels") or {}
            liste.append({"id": v["voice_id"], "ad": v["name"], "onizleme": v.get("preview_url"),
                          "cinsiyet": et.get("gender", ""), "aksan": et.get("accent", ""),
                          "dil": et.get("language", ""), "kategori": v.get("category", "")})
        token = d.get("next_page_token")
        if not d.get("has_more"):
            break
    _SES_BELLEK.update(zaman=time.time(), liste=liste)
    return liste


def kalan_kredi():
    if not var_mi():
        return None
    try:
        r = httpx.get(f"{API}/v1/user/subscription", headers={"xi-api-key": _anahtar()}, timeout=20)
        d = r.json()
        return {"kalan": d["character_limit"] - d["character_count"], "limit": d["character_limit"]}
    except Exception:
        return None


def kredi_tahmini(metin, model):
    return int(len(metin) * MODELLER.get(model, {"kredi_carpani": 1})["kredi_carpani"])


def sure_tahmini(metin):
    """Konuşma süresi tahmini (sn): ortalama ~14 karakter/sn."""
    return max(2.0, round(len(metin) / 14, 1))


def seslendir(metin, ses_id, model, hedef_klasor):
    hedef_klasor.mkdir(parents=True, exist_ok=True)
    hedef = hedef_klasor / f"ses_{uuid.uuid4().hex[:10]}.mp3"
    if fk.SAHTE:
        fk._ffmpeg("-f", "lavfi", "-i", f"sine=frequency=220:duration={sure_tahmini(metin)}", str(hedef))
        return hedef
    if not var_mi():
        raise RuntimeError("ElevenLabs anahtarı yok (.env → ELEVENLABS_API_KEY).")
    r = httpx.post(f"{API}/v1/text-to-speech/{ses_id}", params={"output_format": "mp3_44100_128"},
                   headers={"xi-api-key": _anahtar()}, timeout=180,
                   json={"text": metin, "model_id": model})
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs hatası ({r.status_code}): {r.text[:300]}")
    hedef.write_bytes(r.content)
    return hedef


def _yaz_ya_da_hata(r, hedef, ne):
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs {ne} hatası ({r.status_code}): {r.text[:300]}")
    hedef.write_bytes(r.content)
    return hedef


def efekt(metin, sure, hedef_klasor):
    """Ses efekti / ortam sesi (Sound Effects API). sure: saniye (0.5–22)."""
    hedef_klasor.mkdir(parents=True, exist_ok=True)
    hedef = hedef_klasor / f"efekt_{uuid.uuid4().hex[:10]}.mp3"
    sure = max(0.5, min(22.0, float(sure)))
    if fk.SAHTE:
        fk._ffmpeg("-f", "lavfi", "-i", f"anoisesrc=d={sure}:a=0.05", str(hedef))
        return hedef
    r = httpx.post(f"{API}/v1/sound-generation", params={"output_format": "mp3_44100_128"}, headers={"xi-api-key": _anahtar()},
                   timeout=180, json={"text": metin, "duration_seconds": sure, "prompt_influence": 0.5})
    return _yaz_ya_da_hata(r, hedef, "efekt")


def muzik(prompt, sure, hedef_klasor):
    """Fon müziği (Music API, sözsüz). sure: saniye."""
    hedef_klasor.mkdir(parents=True, exist_ok=True)
    hedef = hedef_klasor / f"muzik_{uuid.uuid4().hex[:10]}.mp3"
    if fk.SAHTE:
        fk._ffmpeg("-f", "lavfi", "-i", f"sine=frequency=330:duration={sure}", str(hedef))
        return hedef
    r = httpx.post(f"{API}/v1/music", params={"output_format": "mp3_44100_128"}, headers={"xi-api-key": _anahtar()},
                   timeout=400, json={"prompt": prompt + " Instrumental only, no vocals.", "music_length_ms": int(max(10, min(300, sure)) * 1000)})
    return _yaz_ya_da_hata(r, hedef, "müzik")
