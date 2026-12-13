"""fal.ai ile konuşan katman: katalog, model şeması, fiyat, yükleme, kuyruk."""
import hashlib
import json
import os
import pathlib
import re
import time

import fal_client
import httpx

KOK = pathlib.Path(__file__).parent
VERI = pathlib.Path(os.environ.get("FABRIKA_VERI", KOK / "veri"))
API = "https://api.fal.ai/v1"
# Sahte mod: fal.ai'ye hiçbir üretim isteği gitmez; sonuçlar yerelde taklit edilir (test için).
SAHTE = os.environ.get("FABRIKA_SAHTE") == "1"
SAHTE_URL = os.environ.get("FABRIKA_URL", "http://127.0.0.1:8800")


def env_yukle():
    env = KOK / ".env"
    if env.exists():
        for satir in env.read_text().splitlines():
            satir = satir.strip()
            if satir and not satir.startswith("#") and "=" in satir:
                k, v = satir.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if v:
                    os.environ[k.strip()] = v


def _h():
    return {"Authorization": f"Key {os.environ.get('FAL_KEY', '')}"}


# --- Öne çıkan modeller (mod → endpoint listesi) -------------------------------
ONE_CIKANLAR = {  # ucuzdan pahalıya
    "gorsel": [
        "fal-ai/flux/schnell",
        "fal-ai/z-image/turbo",
        "bytedance/seedream/v5/flash/text-to-image",
        "fal-ai/nano-banana",
        "fal-ai/nano-banana-2",
        "google/nano-banana-2.1",
        "bytedance/seedream/v5.5/text-to-image",
        "fal-ai/nano-banana-pro",
        "openai/gpt-image-2",
        "openai/gpt-image-2.5/sunburst/text-to-image",
    ],
    "gorsel-duzenle": [
        "bytedance/seedream/v5.5/edit",
        "fal-ai/nano-banana/edit",
        "fal-ai/nano-banana-2/edit",
        "google/nano-banana-2.1/edit",
        "minimax/h3-image/edit",
        "fal-ai/nano-banana-pro/edit",
        "openai/gpt-image-2/edit",
        "openai/gpt-image-2.5/sunburst/edit",
        "bytedance/seedream/v5.5/layerize",
    ],
    "video": [
        "fal-ai/bytedance/seedance/v1/pro/fast/text-to-video",
        "fal-ai/minimax/hailuo-02/standard/text-to-video",
        "fal-ai/veo3.1/lite",
        "alibaba/wan-3.0/text-to-video",
        "bytedance/seedance-2.0/mini/text-to-video",
        "bytedance/seedance-2.5/flash/text-to-video",
        "minimax/h3-max-turbo/text-to-video",
        "google/gemini-omni-flash/v1.2/text-to-video",
        "fal-ai/veo3.1/fast",
        "kling/v4/text-to-video",
        "minimax/h3-max/text-to-video",
    ],
    "gorselden-video": [
        "fal-ai/bytedance/seedance/v1/pro/fast/image-to-video",
        "fal-ai/kling-video/v2.5-turbo/standard/image-to-video",
        "fal-ai/veo3.1/lite/image-to-video",
        "alibaba/wan-3.0/image-to-video",
        "minimax/h3/image-to-video",
        "bytedance/seedance-2.0/mini/image-to-video",
        "bytedance/seedance-2.5/flash/image-to-video",
        "minimax/h3-max-turbo/image-to-video",
        "google/gemini-omni-flash/v1.2/image-to-video",
        "kling/v4/flash/image-to-video",
        "kling/v4/image-to-video",
        "minimax/h3-max/image-to-video",
    ],
    "referansli-video": [
        "bytedance/seedance-2.5/flash/reference-to-video",
        "bytedance/seedance-2.5/us/reference-to-video",
        "kling/v4/flash/reference-to-video",
        "minimax/h3/reference-to-video",
        "bytedance/seedance-2.0/mini/reference-to-video",
        "google/gemini-omni-flash/v1.2/reference-to-video",
        "kling/v4/reference-to-video",
        "minimax/h3-max/reference-to-video",
    ],
    "video-duzenle": [  # uzat, düzenle, nesne ekle, ışık, dudak senkronu, büyüt
        "minimax/h3-max-turbo/extend-video",
        "minimax/h3-max/extend-video",
        "google/gemini-omni-flash/v1.2/extend",
        "google/gemini-omni-flash/v1.2/edit",
        "minimax/h3-max/insert-video",
        "minimax/h3-max/relight",
        "minimax/h3-max/lip-sync/image-to-video",
        "google/gemini-omni-flash/v1.2/upscale",
        "fal-ai/seedvr/upscale/video",
    ],
}

MOD_KATEGORI = {
    "gorsel": "text-to-image",
    "gorsel-duzenle": "image-to-image",
    "video": "text-to-video",
    "gorselden-video": "image-to-video",
    "referansli-video": "image-to-video",
    "video-duzenle": "video-to-video",
}

ONEMLI = {
    "prompt", "negative_prompt", "image_url", "image_urls", "start_image_url", "end_image_url",
    "video_url", "video_urls", "audio_url", "audio_urls", "duration", "aspect_ratio", "resolution",
    "num_images", "generate_audio", "image_size",
}
GIZLI = {
    "sync_mode", "end_user_id", "limit_generations", "include_thoughts", "max_output_tokens",
    "history", "return_history", "context", "enable_web_search", "system_prompt", "thinking_level",
    "temperature", "top_p",
}

# --- Basit dosya önbelleği ------------------------------------------------------
_BELLEK = {}


def _onbellek(anahtar, sure, uret):
    simdi = time.time()
    if anahtar in _BELLEK and simdi - _BELLEK[anahtar][0] < sure:
        return _BELLEK[anahtar][1]
    ad = re.sub(r"[^a-zA-Z0-9]+", "_", anahtar)[:60] + "_" + hashlib.sha1(anahtar.encode()).hexdigest()[:10]
    dosya = VERI / "onbellek" / (ad + ".json")
    if dosya.exists() and simdi - dosya.stat().st_mtime < sure:
        deger = json.loads(dosya.read_text())
    else:
        deger = uret()
        dosya.parent.mkdir(parents=True, exist_ok=True)
        dosya.write_text(json.dumps(deger))
    _BELLEK[anahtar] = (simdi, deger)
    return deger


# --- Katalog --------------------------------------------------------------------
def model_bilgileri(endpointler):
    """Birden fazla modelin adını/açıklamasını getirir (1 gün önbellek)."""
    def uret():
        veri = _get(f"{API}/models", [("endpoint_id", e) for e in endpointler])
        return {m["endpoint_id"]: {
            "endpoint": m["endpoint_id"],
            "ad": m["metadata"].get("display_name", m["endpoint_id"]),
            "aciklama": m["metadata"].get("description", ""),
            "kategori": m["metadata"].get("category", ""),
        } for m in veri.get("models", [])}
    return _onbellek("bilgi:" + ",".join(sorted(endpointler)), 86400, uret)


def one_cikanlar(mod):
    liste = ONE_CIKANLAR.get(mod, [])
    bilgi = model_bilgileri(liste)
    fiyatlar = fiyat_listesi(liste)
    return [{**bilgi.get(e, {"endpoint": e, "ad": e, "aciklama": ""}), "fiyat": fiyatlar.get(e)}
            for e in liste]


def katalog_ara(sorgu, mod=None):
    params = {"q": sorgu, "limit": 30, "status": "active"}
    if mod in MOD_KATEGORI:
        params["category"] = MOD_KATEGORI[mod]
    r = httpx.get(f"{API}/models", params=params, headers=_h(), timeout=30)
    r.raise_for_status()
    return [{"endpoint": m["endpoint_id"], "ad": m["metadata"].get("display_name", ""),
             "aciklama": m["metadata"].get("description", ""), "kategori": m["metadata"].get("category", "")}
            for m in r.json().get("models", [])]


# --- Şema -----------------------------------------------------------------------
def _coz(dugum, semalar, derinlik=0):
    if derinlik > 8:
        return dugum
    if isinstance(dugum, dict):
        if "$ref" in dugum:
            ad = dugum["$ref"].split("/")[-1]
            return _coz(semalar.get(ad, {}), semalar, derinlik + 1)
        return {k: _coz(v, semalar, derinlik + 1) for k, v in dugum.items()}
    if isinstance(dugum, list):
        return [_coz(x, semalar, derinlik + 1) for x in dugum]
    return dugum


def _ham_sema(endpoint):
    def uret():
        r = httpx.get(f"{API}/models", params={"endpoint_id": endpoint, "expand": "openapi-3.0"},
                      headers=_h(), timeout=30)
        r.raise_for_status()
        modeller = r.json().get("models", [])
        if not modeller:
            raise ValueError(f"Model bulunamadı: {endpoint}")
        o = modeller[0].get("openapi", {})
        semalar = o.get("components", {}).get("schemas", {})
        girdi = None
        for yol, ops in o.get("paths", {}).items():
            post = ops.get("post") if isinstance(ops, dict) else None
            if post and "requestBody" in post and "/requests/" not in yol:
                girdi = post["requestBody"]["content"]["application/json"]["schema"]
                break
        if girdi is None:
            adaylar = [n for n in semalar if n.endswith("Input")]
            girdi = {"$ref": "#/components/schemas/" + adaylar[0]} if adaylar else {}
        return _coz(girdi, semalar)
    return _onbellek("sema:" + endpoint, 86400, uret)


def _alan(ad, p, zorunlu):
    p = dict(p)
    if "anyOf" in p:
        dolu = [a for a in p["anyOf"] if a.get("type") != "null"]
        dolu.sort(key=lambda a: "enum" not in a)  # seçenek listesi olanı tercih et
        if dolu:
            p = {**dolu[0], **{k: v for k, v in p.items() if k != "anyOf"}}
    tip = p.get("type", "string")
    ui = (p.get("ui") or {}).get("field") or p.get("_fal_ui_field")
    oge = p.get("items") or {}
    oge_ui = (oge.get("ui") or {}).get("field") or oge.get("_fal_ui_field")
    if tip == "array" and (oge_ui == "image" or ad.endswith("image_urls")):
        tur = "gorseller"
    elif tip == "array" and (oge_ui == "video" or ad.endswith("video_urls")):
        tur = "videolar"
    elif tip == "array" and (oge_ui == "audio" or ad.endswith("audio_urls")):
        tur = "sesler"
    elif ui == "image" or ad.endswith("image_url"):
        tur = "gorsel"
    elif ui == "video" or ad.endswith("video_url"):
        tur = "video"
    elif ui == "audio" or ad.endswith("audio_url"):
        tur = "ses"
    elif "enum" in p:
        tur = "secim"
    elif tip == "boolean":
        tur = "onay"
    elif tip in ("integer", "number"):
        tur = "sayi"
    elif tip == "string":
        tur = "uzun_metin" if "prompt" in ad else "metin"
    else:
        tur = "json"
    return {
        "ad": ad, "tur": tur, "varsayilan": p.get("default"), "secenekler": p.get("enum"),
        "aciklama": (p.get("description") or "")[:300], "zorunlu": zorunlu,
        "min": p.get("minimum"), "max": p.get("maximum"),
        "onemli": ad in ONEMLI or zorunlu,
    }


def form_semasi(endpoint):
    s = _ham_sema(endpoint)
    zorunlu = set(s.get("required", []))
    alanlar = [_alan(ad, p, ad in zorunlu) for ad, p in s.get("properties", {}).items() if ad not in GIZLI]
    alanlar.sort(key=lambda a: (not a["onemli"], a["ad"] != "prompt"))
    return {"endpoint": endpoint, "alanlar": alanlar}


# --- Fiyat ----------------------------------------------------------------------
_FIYAT = {}


def _get(url, params):
    """429 (hız sınırı), 5xx ve bağlantı kopması gelirse bekleyip tekrar dener."""
    r = None
    for deneme in range(5):
        try:
            r = httpx.get(url, params=params, headers=_h(), timeout=30)
        except httpx.TransportError:
            if deneme == 4:
                raise
            time.sleep(1.5 * (deneme + 1))
            continue
        if r.status_code != 429 and r.status_code < 500:
            r.raise_for_status()
            return r.json()
        time.sleep(1.5 * (deneme + 1))
    r.raise_for_status()


def _ortalama_maliyet(endpoint):
    """fal.ai'nin geçmiş ortalama çağrı maliyeti (birimi belirsiz modeller için)."""
    def uret():
        for deneme in range(5):
            r = httpx.post(f"{API}/models/pricing/estimate", headers=_h(), timeout=30, json={
                "estimate_type": "historical_api_price", "endpoints": {endpoint: {"call_quantity": 1}}})
            if r.status_code != 429:
                r.raise_for_status()
                return r.json().get("total_cost")
            time.sleep(1.5 * (deneme + 1))
        return None
    return _onbellek("ort:" + endpoint, 86400, uret)


def fiyat_listesi(endpointler):
    """Fiyatları model bazında 1 saat önbellekte tutar; eksikleri tek istekte çeker."""
    dosya = VERI / "onbellek" / "fiyatlar.json"
    if not _FIYAT and dosya.exists():
        _FIYAT.update(json.loads(dosya.read_text()))
    simdi = time.time()
    eksik = [e for e in endpointler if e not in _FIYAT or simdi - _FIYAT[e]["_zaman"] > 3600]
    for k in range(0, len(eksik), 20):
        parca = eksik[k:k + 20]
        veri = _get(f"{API}/models/pricing", [("endpoint_id", e) for e in parca])
        for p in veri.get("prices", []):
            _FIYAT[p["endpoint_id"]] = {"birim_fiyat": p["unit_price"], "birim": p["unit"],
                                        "para": p.get("currency", "USD"), "_zaman": simdi}
        dosya.parent.mkdir(parents=True, exist_ok=True)
        dosya.write_text(json.dumps(_FIYAT))
    return {e: _FIYAT[e] for e in endpointler if e in _FIYAT}


COZUNURLUK = {"480p": (854, 480), "540p": (960, 540), "720p": (1280, 720), "1080p": (1920, 1080),
              "1440p": (2560, 1440), "4k": (3840, 2160), "2160p": (3840, 2160)}


def _girdi_video_suresi(girdi, sema):
    """Girdideki yerel videonun süresi (sn); video alanı yoksa None."""
    for a in sema["alanlar"]:
        if a["tur"] not in ("video", "videolar"):
            continue
        v = girdi.get(a["ad"])
        v = v[0] if isinstance(v, list) and v else v
        if isinstance(v, str) and v.startswith("/veri/"):
            try:
                r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    str(VERI / v[len("/veri/"):])], capture_output=True, text=True, timeout=20)
                return round(float(r.stdout.strip()), 1)
            except (ValueError, OSError, subprocess.SubprocessError):
                return 5.0
        return 5.0  # uzak video: süre bilinmiyor → 5 sn varsay
    return None


def _sure(girdi, sema):
    d = girdi.get("duration")
    if d is None:
        d = next((a["varsayilan"] for a in sema["alanlar"] if a["ad"] == "duration"), None)
    m = re.search(r"\d+(\.\d+)?", str(d or ""))
    return float(m.group()) if m else 5.0


_OR_FIYAT = {}


def openrouter_fiyatlari():
    """OpenRouter'ın herkese açık model fiyatları (ücretsiz uç nokta), 24 sa önbellek."""
    yol = VERI / "onbellek" / "openrouter_fiyat.json"
    if yol.exists() and time.time() - yol.stat().st_mtime < 86400:
        return json.loads(yol.read_text())
    try:
        d = httpx.get("https://openrouter.ai/api/v1/models", timeout=20).json()["data"]
        f = {m["id"]: {"girdi": float(m["pricing"]["prompt"]), "cikti": float(m["pricing"]["completion"]),
                       "gorsel": "image" in m.get("architecture", {}).get("input_modalities", [])} for m in d}
        yol.parent.mkdir(parents=True, exist_ok=True)
        yol.write_text(json.dumps(f))
        return f
    except Exception:
        return json.loads(yol.read_text()) if yol.exists() else {}


def llm_tahmin(girdi):
    """Token tahmini: girdi ≈ karakter/3.5 + görsel başına ~1600 token; çıktı üst sınır = max_tokens."""
    model = girdi.get("model", "")
    f = openrouter_fiyatlari().get(model)
    if not f:
        return {"tutar": 0.05, "detay": f"{model}: fiyat bilinmiyor, üst sınır varsayıldı",
                "notlar": ["Yaklaşık: metin modeli fiyatı bulunamadı."]}
    metin = len(str(girdi.get("prompt", ""))) + len(str(girdi.get("system_prompt", "")))
    gorsel = len(girdi.get("image_urls") or [])
    giris = metin / 3.5 + gorsel * 1600
    cikis = int(girdi.get("max_tokens") or 1500)
    tutar = giris * f["girdi"] + cikis * f["cikti"]
    return {"tutar": round(max(tutar, 0.0005), 4), "para": "USD", "birim": "token",
            "detay": f"{model.split('/')[-1]} · ~{giris/1000:.1f}K girdi + en fazla {cikis/1000:.1f}K çıktı token",
            "notlar": []}


def fiyat_tahmin(endpoint, girdi):
    if endpoint.startswith("openrouter/router"):
        return llm_tahmin(girdi)
    f = fiyat_listesi([endpoint]).get(endpoint)
    if not f:
        return {"tutar": None, "aciklama": "Bu model için fiyat bilgisi alınamadı."}
    sema = form_semasi(endpoint)
    birim = f["birim"].lower()
    adet = int(girdi.get("num_images") or 1)
    notlar = []
    if "second" in birim:
        miktar = _sure(girdi, sema)
        if str(girdi.get("duration", "")).lower() == "auto":
            notlar.append("Süre 'auto' — 5 sn varsayıldı.")
        detay = f"{miktar:g} sn × {f['birim_fiyat']} $"
    elif "token" in birim:
        cz = str(girdi.get("resolution") or next((a["varsayilan"] for a in sema["alanlar"] if a["ad"] == "resolution"), "720p")).lower()
        if girdi.get("draft"):   # Seedance taslağı çözünürlüğü ezer: her zaman 480p
            cz = "480p"
            notlar.append("Taslak (480p): beğenirsen galeriden 1080p/4K'ya tamamlarsın — tamamlama ayrıca ücretlenir, beğenmezsen 1080p parası ödemezsin.")
        w, h = COZUNURLUK.get(cz, (1280, 720))
        sn = _sure(girdi, sema)
        token = w * h * 24 * sn / 1024
        bolen = 1000 if "1000" in birim else (1_000_000 if "million" in birim or "1m" in birim else 1)
        miktar = token / bolen
        detay = f"{cz} · {sn:g} sn ≈ {token/1000:,.0f}K token"
        if endpoint.endswith("draft/complete"):   # fal sayfası (5 Ara 2026): 1080p $0.0234, 4K $0.0094 / 1000 token
            f = {**f, "birim_fiyat": 0.0094 if cz in ("4k", "2160p") else 0.0234}
            notlar.append("Taslağın 480p ücretine ek olarak tam çözünürlük ücreti.")
    elif birim == "units":
        ort = _ortalama_maliyet(endpoint)
        if not ort:  # yeni modellerde geçmiş ortalama yok/0 → $0 göstermek yanıltır: liste fiyatıyla tahmin et
            bf = f["birim_fiyat"]
            if not bf or bf >= 1:
                return {"tutar": None, "aciklama": "Bu yeni modelin fiyatı henüz hesaplanamıyor (fal geçmiş verisi yok)."}
            sn = _girdi_video_suresi(girdi, sema)
            if sn:
                return {"tutar": round(bf * sn, 4), "para": f["para"], "birim": f["birim"], "birim_fiyat": bf,
                        "detay": f"≈ {sn:g} sn video × {bf} $ (tahmini)",
                        "notlar": ["Bu modelin fiyat birimi fal'da belirsiz; tutar video süresine göre tahmin edildi."]}
            return {"tutar": round(bf * adet, 4), "para": f["para"], "birim": f["birim"], "birim_fiyat": bf,
                    "detay": f"{adet} × {bf} $ liste fiyatı (tahmini)",
                    "notlar": ["Bu yeni modelin fiyat birimi fal'da belirsiz; liste fiyatıyla tahmin edildi."]}
        return {"tutar": round(ort * adet, 4), "para": f["para"], "birim": f["birim"],
                "birim_fiyat": ort, "detay": "fal.ai geçmiş ortalaması (çağrı başına)",
                "notlar": ["Yaklaşık: diğer kullanıcıların ortalama ayarlarına göre; senin ayarına göre değişebilir."]}
    elif "megapixel" in birim and (girdi.get("num_frames") or "video" in str(girdi.get("video_url", "")) or "video" in endpoint or "render-to-real" in endpoint):
        cz = str(girdi.get("resolution") or next((a["varsayilan"] for a in sema["alanlar"] if a["ad"] == "resolution"), "720p")).lower()
        w, h = COZUNURLUK.get(cz, (1280, 720))
        kare = int(girdi.get("num_frames") or next((a["varsayilan"] for a in sema["alanlar"] if a["ad"] == "num_frames"), 0)
                   or _sure(girdi, sema) * 24)
        carpan = 4 if girdi.get("enable_detail_refine") else 1
        miktar = w * h * kare / 1e6 * carpan
        detay = f"{cz} · {kare} kare ≈ {miktar:,.0f} MP" + (" (detay ×4)" if carpan > 1 else "")
    elif "megapixel" in birim:
        boyut = str(girdi.get("image_size") or "")
        mp = {"square_hd": 1.05, "square": 0.26, "portrait_4_3": 0.79, "portrait_16_9": 0.59,
              "landscape_4_3": 0.79, "landscape_16_9": 0.59}.get(boyut, 1.0)
        miktar = adet * mp
        detay = f"{adet} görsel × ~{mp:g} MP × {f['birim_fiyat']} $"
    elif "image" in birim:
        miktar = adet
        detay = f"{adet} görsel × {f['birim_fiyat']} $"
    else:
        miktar = 1
        detay = f"1 {f['birim']} × {f['birim_fiyat']} $"
    tutar = round(f["birim_fiyat"] * miktar, 4)
    cz = str(girdi.get("resolution", "")).lower()
    if cz in ("4k", "2160p") and "token" not in birim:
        notlar.append("4K seçeneği ek ücretli olabilir.")
    return {"tutar": tutar, "para": f["para"], "detay": detay, "birim": f["birim"],
            "birim_fiyat": f["birim_fiyat"], "notlar": notlar}


# --- Yükleme / kuyruk -----------------------------------------------------------
import shutil
import subprocess
import uuid

_SAHTE_ISLER = {}


def _cikti_turu(endpoint):
    e = endpoint.lower()
    if "openrouter" in e or "llm" in e:
        return "metin"
    if any(k in e for k in ("tts", "text-to-speech", "/music", "sound-effects")):
        return "ses"
    if "sam-3/image" in e:
        return "gorsel"
    if any(k in e for k in ("video", "recast", "animate", "motion-control", "render-to-real", "fabric",
                            "avatar", "omnihuman", "lipsync", "dreamactor", "omni-flash", "draft/complete")):
        return "video"
    return "gorsel"


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", *args], check=True)


_SAHTE_BOYUT_ADI = {"portrait_16_9": (9, 16), "portrait_4_3": (3, 4), "landscape_16_9": (16, 9), "landscape_4_3": (4, 3),
                    "square": (1, 1), "square_hd": (1, 1)}


def sahte_boyut(girdi, uzun, varsayilan):
    """Sahte medyanın en/boyu isteğin oranına uysun (aspect_ratio / image_size / oran). Bilgi yoksa varsayılan.
    girdi: istek alanları (dict) ya da doğrudan oran metni ("9:16"). Dönüş: "GxY" (çift sayılar)."""
    g = girdi if isinstance(girdi, dict) else {"aspect_ratio": girdi}
    oran = None
    boyut = g.get("image_size")
    if isinstance(boyut, dict) and boyut.get("width") and boyut.get("height"):
        oran = (float(boyut["width"]), float(boyut["height"]))
    elif isinstance(boyut, str) and boyut in _SAHTE_BOYUT_ADI:
        oran = _SAHTE_BOYUT_ADI[boyut]
    for alan in ("aspect_ratio", "oran"):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*", str(g.get(alan) or ""))
        if oran is None and m:
            oran = (float(m.group(1)), float(m.group(2)))
    if not oran or not all(oran):
        return varsayilan
    a, b = oran
    w, h = (uzun, uzun * b / a) if a >= b else (uzun * a / b, uzun)
    return f"{int(w) // 2 * 2}x{int(h) // 2 * 2}"


def _sahte_medya(tur, girdi, n=0):
    d = VERI / "sahte"
    d.mkdir(parents=True, exist_ok=True)
    ad = uuid.uuid4().hex[:10]
    renk = ["0x3a5a40", "0x6a4c93", "0x1d3557", "0x9d4edd"][n % 4]
    if tur == "gorsel":
        f = d / f"{ad}.png"
        _ffmpeg("-f", "lavfi", "-i", f"color=c={renk}:s={sahte_boyut(girdi or {}, 1024, '576x1024')}", "-frames:v", "1", str(f))
        return f, "image/png"
    if tur == "ses":
        f = d / f"{ad}.mp3"
        _ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=3", str(f))
        return f, "audio/mpeg"
    f = d / f"{ad}.mp4"
    _ffmpeg("-f", "lavfi", "-i", f"testsrc2=s={sahte_boyut(girdi or {}, 640, '640x360')}:d=2:r=24", "-f", "lavfi", "-i", "sine=f=330:d=2",
            "-shortest", "-pix_fmt", "yuv420p", str(f))
    return f, "video/mp4"


def yukle(yol):
    if SAHTE:
        d = VERI / "sahte"
        d.mkdir(parents=True, exist_ok=True)
        hedef = d / (uuid.uuid4().hex[:10] + pathlib.Path(yol).suffix)
        shutil.copy(yol, hedef)
        return f"{SAHTE_URL}/veri/sahte/{hedef.name}"
    return fal_client.upload_file(pathlib.Path(yol))


def gonder(endpoint, girdi):
    if SAHTE:
        rid = "sahte-" + uuid.uuid4().hex[:12]
        _SAHTE_ISLER[rid] = {"endpoint": endpoint, "girdi": girdi, "zaman": time.time()}
        return rid
    return fal_client.submit(endpoint, arguments=girdi).request_id


def durum(endpoint, request_id):
    if SAHTE:
        if request_id not in _SAHTE_ISLER:   # sunucu yeniden başladı: sahte iş bitmiş sayılır
            _SAHTE_ISLER[request_id] = {"endpoint": endpoint, "girdi": {}, "zaman": 0}
        gecen = time.time() - _SAHTE_ISLER[request_id]["zaman"]
        if gecen < 1:
            return "kuyrukta", {"sira": 0}
        if gecen < 2:
            return "isleniyor", {}
        return "bitti", {}
    st = fal_client.status(endpoint, request_id)
    if isinstance(st, fal_client.Queued):
        return "kuyrukta", {"sira": st.position}
    if isinstance(st, fal_client.InProgress):
        return "isleniyor", {}
    if isinstance(st, fal_client.Completed):
        return "bitti", {}
    return "bilinmiyor", {}


def sahte_metin(sistem, prompt):
    """Sahte modda metin modeli çıktısı (fal LLM adımı ve abonelik adımı aynı sahte cevabı verir)."""
    tum = str(sistem or "") + "\n" + str(prompt or "")
    m = re.search(r"JSON array of exactly (\d+)", tum)
    if m:  # beyin fırtınası
        return json.dumps([{"baslik": f"Sahte fikir {i + 1}",
                            "prompt": f"Sahte fikir {i + 1}: a photorealistic test scene number {i + 1}"}
                           for i in range(int(m.group(1)))], ensure_ascii=False)
    if "RETURN: one improved prompt" in tum:
        return "Sahte iyileştirilmiş prompt: " + str(prompt or "").split("USER BRIEF:")[-1].strip()[:300]
    if "YOUTUBE BRIEF" in tum:
        return json.dumps({"ozet": "Sahte bölüm özeti", "vaat": "Sahte ana vaat", "kisiler": ["Sunucu"],
                           "brief": "A YouTube thumbnail about a fake test episode"}, ensure_ascii=False)
    if "UGC" in tum:
        return "Sahte senaryo: Merhaba, bu ürünü bir haftadır kullanıyorum ve bayıldım!"
    return json.dumps({"senaryo": "Sahte senaryo: Merhaba, bu ürünü bir haftadır kullanıyorum ve bayıldım!",
                       "aciklama": "sahte"}, ensure_ascii=False)


def sonuc(endpoint, request_id):
    if SAHTE:
        g = _SAHTE_ISLER.get(request_id, {}).get("girdi") or {}
        if "SAHTE_HATA" in json.dumps(g):
            raise RuntimeError("Sahte hata: model isteği reddetti (test)")
        tur = _cikti_turu(endpoint)
        if tur == "metin":
            return {"output": sahte_metin(g.get("system_prompt", ""), g.get("prompt", ""))}
        adet = int(g.get("num_images") or 1) if tur == "gorsel" else 1
        dosyalar = []
        for n in range(adet):
            f, ct = _sahte_medya(tur, g, n)
            dosyalar.append({"url": f"{SAHTE_URL}/veri/sahte/{f.name}", "content_type": ct})
        anahtar = {"gorsel": "images", "video": "video", "ses": "audio"}[tur]
        return {anahtar: dosyalar if tur == "gorsel" else dosyalar[0]}
    return fal_client.result(endpoint, request_id)


def urlleri_bul(veri):
    """Sonuç JSON'undaki bütün medya URL'lerini sırayla döndürür."""
    bulunan = []

    def gez(d):
        if isinstance(d, dict):
            u = d.get("url")
            if isinstance(u, str) and u.startswith("http"):
                bulunan.append({"url": u, "tip": d.get("content_type") or ""})
            for k, v in d.items():
                if k != "url":
                    gez(v)
        elif isinstance(d, list):
            for x in d:
                gez(x)
    gez(veri)
    return bulunan
