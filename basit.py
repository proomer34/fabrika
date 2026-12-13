"""Basit mod: terim bilmeyen biri görsel seçimlerle (stil/çekim/ışık/kamera/oran/süre/kalite) ne istediğini söyler;
burada bu seçimler doğru modele ve o modelin şemasına uygun ayarlara çevrilir. Arka uç kopyalanmaz: sonuç her zaman
Pro'daki /api/teklif ile aynı istektir (Pro'da aç = birebir aynı form).
"""
import json
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import codex
import fal_katman as fk
import sunucu as S

router = APIRouter()

# --- Seçenek kataloğu (adlar sade Türkçe; ek = modele giden İngilizce tarif) ---------------------------------
STILLER = [
    {"id": "gercek", "ad": "Gerçek fotoğraf", "ek": "photorealistic photo, natural detail, real camera look"},
    {"id": "sinema", "ad": "Sinema filmi", "ek": "cinematic film still, dramatic composition, shallow depth of field, film color grading"},
    {"id": "animasyon", "ad": "3D animasyon filmi", "ek": "high-quality 3D animated family film style, soft stylized shapes, expressive"},
    {"id": "anime", "ad": "Anime", "ek": "Japanese anime style, clean line art, cel shading"},
    {"id": "cizgi", "ad": "Çizgi film (2D)", "ek": "colorful 2D cartoon illustration, bold outlines, flat shading"},
    {"id": "kil", "ad": "Hamur / kil", "ek": "claymation style, handmade plasticine look, visible fingerprints, stop-motion feel"},
    {"id": "oyuncak", "ad": "Oyuncak / minyatür", "ek": "miniature toy world, tilt-shift look, plastic toy materials"},
    {"id": "suluboya", "ad": "Suluboya", "ek": "soft watercolor painting, paper texture, gentle color bleeds"},
    {"id": "yagliboya", "ad": "Yağlı boya tablo", "ek": "classic oil painting, visible brush strokes, rich colors"},
    {"id": "karakalem", "ad": "Karakalem", "ek": "pencil sketch drawing, graphite shading, sketchbook paper"},
    {"id": "roman", "ad": "Çizgi roman", "ek": "comic book art, ink lines, halftone dots, dynamic panels look"},
    {"id": "piksel", "ad": "Piksel oyun", "ek": "retro pixel art, 16-bit video game style"},
    {"id": "urun", "ad": "Stüdyo ürün çekimi", "ek": "professional studio product photography, clean seamless background, softbox lighting"},
    {"id": "neon", "ad": "Neon / gelecek", "ek": "futuristic neon-lit cyberpunk look, glowing signs, reflections"},
    {"id": "eski", "ad": "Eski fotoğraf", "ek": "vintage 1970s film photo, faded colors, film grain"},
    {"id": "duz", "ad": "Sade çizim (flat)", "ek": "minimal flat vector illustration, simple shapes, limited palette"},
]
CEKIMLER = [
    {"id": "detay", "ad": "Çok yakın (detay)", "ek": "extreme close-up detail shot"},
    {"id": "yuz", "ad": "Yüz", "ek": "close-up shot of the face"},
    {"id": "bel", "ad": "Belden yukarı", "ek": "medium shot from the waist up"},
    {"id": "boy", "ad": "Tüm boy", "ek": "full body shot"},
    {"id": "genis", "ad": "Uzaktan, ortam görünsün", "ek": "wide establishing shot showing the whole environment"},
    {"id": "ust", "ad": "Tepeden", "ek": "top-down bird's-eye view"},
    {"id": "alt", "ad": "Aşağıdan", "ek": "low-angle shot looking up, heroic"},
    {"id": "omuz", "ad": "Omuz üstünden", "ek": "over-the-shoulder shot"},
]
ISIKLAR = [
    {"id": "gunduz", "ad": "Gündüz", "ek": "bright natural daylight"},
    {"id": "altin", "ad": "Gün batımı", "ek": "warm golden hour sunset light, long soft shadows"},
    {"id": "bulut", "ad": "Bulutlu, yumuşak", "ek": "soft overcast diffused light"},
    {"id": "gece", "ad": "Gece", "ek": "night scene, moonlight and city lights"},
    {"id": "studyo", "ad": "Stüdyo ışığı", "ek": "clean professional studio lighting"},
    {"id": "mum", "ad": "Loş / sıcak", "ek": "dim cozy warm lamp light"},
    {"id": "neon", "ad": "Renkli neon", "ek": "colorful neon lighting, pink and blue glow"},
]
ORANLAR = [
    {"id": "9:16", "ad": "Telefon (dik)", "aciklama": "Reels, TikTok, Shorts", "g": 9, "y": 16},
    {"id": "16:9", "ad": "Yatay ekran", "aciklama": "YouTube, TV, bilgisayar", "g": 16, "y": 9},
    {"id": "1:1", "ad": "Kare", "aciklama": "Instagram gönderisi", "g": 1, "y": 1},
    {"id": "4:5", "ad": "Dik gönderi", "aciklama": "Instagram akışı", "g": 4, "y": 5},
]
KALITELER = {
    "resim": [
        {"id": "ucretsiz", "ad": "Ücretsiz", "aciklama": "ChatGPT planından · ~1 dk", "simge": "🆓"},
        {"id": "hizli", "ad": "Hızlı taslak", "aciklama": "Birkaç saniye · en ucuz", "simge": "⚡"},
        {"id": "dengeli", "ad": "Dengeli", "aciklama": "İyi kalite, makul fiyat", "simge": "🌟"},
        {"id": "eniyi", "ad": "En iyi", "aciklama": "En yüksek kalite", "simge": "💎"},
    ],
    "video": [
        {"id": "hizli", "ad": "Hızlı taslak", "aciklama": "Ucuz deneme · 480p", "simge": "⚡"},
        {"id": "dengeli", "ad": "Dengeli", "aciklama": "İyi kalite · 720p", "simge": "🌟"},
        {"id": "eniyi", "ad": "En iyi", "aciklama": "En yüksek kalite · 1080p", "simge": "💎"},
    ],
}
MODELLER = {
    ("resim", "yazi"): {"hizli": "fal-ai/z-image/turbo", "dengeli": "fal-ai/nano-banana-2", "eniyi": "fal-ai/nano-banana-pro"},
    ("resim", "gorselli"): {"hizli": "fal-ai/nano-banana/edit", "dengeli": "fal-ai/nano-banana-2/edit",
                            "eniyi": "fal-ai/nano-banana-pro/edit"},
    ("video", "yazi"): {"hizli": "minimax/h3-max-turbo/text-to-video", "dengeli": "fal-ai/veo3.1/lite",
                        "eniyi": "kling/v4/text-to-video"},
    ("video", "baslangic"): {"hizli": "minimax/h3-max-turbo/image-to-video", "dengeli": "kling/v4/flash/image-to-video",
                             "eniyi": "kling/v4/image-to-video"},
    ("video", "referans"): {"hizli": "bytedance/seedance-2.0/mini/reference-to-video", "dengeli": "kling/v4/flash/reference-to-video",
                            "eniyi": "kling/v4/reference-to-video"},
}
COZUNURLUK = {"hizli": ["480p", "512p", "540p", "720p"], "dengeli": ["720p", "768p", "1080p"], "eniyi": ["1080p", "1K", "2K", "720p"]}


def _kamera():
    return [k for k in json.loads((S.TARIF / "kamera.json").read_text())]


@router.get("/api/basit/secenekler")
def secenekler():
    return {"stiller": STILLER, "cekimler": CEKIMLER, "isiklar": ISIKLAR, "oranlar": ORANLAR, "kaliteler": KALITELER,
            "kamera": _kamera(), "codex": codex.durum()}


class BasitIstek(BaseModel):
    tur: str = "resim"                 # resim | video
    ne: str = ""                       # kullanıcının düz cümlesi
    kalite: str = "dengeli"
    stil: str | None = None
    cekim: str | None = None
    isik: str | None = None
    kamera: str | None = None          # video
    oran: str = "9:16"
    sure: int = 5                      # video, saniye
    ses: bool = True                   # video: ses/ortam sesi üret
    adet: int = 1                      # resim
    baslangic: str | None = None       # video: bu resimden başlasın
    karakterler: list[str] = []
    referanslar: list[dict] = []       # [{"yol","rol"}]
    duzeltmeler: list[str] = []        # sonuçtan sonra istenen değişiklikler ("daha yakından", "kedi siyah olsun")
    anlat: bool = True                 # isteği abonelikle modele uygun İngilizce tarife çevir (ücretsiz)


def _bul(liste, sid):
    return next((x for x in liste if x["id"] == sid), None)


def prompt_kur(i: BasitIstek, tarif=None):
    parca = [(tarif or i.ne).strip().rstrip(".")]
    if not tarif and i.duzeltmeler:
        parca.append("Changes: " + "; ".join(i.duzeltmeler))
    for liste, sid in ((CEKIMLER, i.cekim), (STILLER, i.stil), (ISIKLAR, i.isik)):
        x = _bul(liste, sid) if sid else None
        if x:
            parca.append(x["ek"])
    return ". ".join(p for p in parca if p)


def _oran_degeri(s):
    m = re.fullmatch(r"(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)", str(s))
    return float(m.group(1)) / float(m.group(2)) if m else None


def _en_yakin_oran(secenekler, oran):
    hedef = _oran_degeri(oran)
    aday = [(abs(_oran_degeri(s) - hedef), s) for s in secenekler if _oran_degeri(s)]
    return min(aday)[1] if aday else None


IMAGE_SIZE = {"9:16": "portrait_16_9", "16:9": "landscape_16_9", "1:1": "square_hd", "4:5": "portrait_4_3"}


def girdi_uydur(endpoint, i: BasitIstek, prompt):
    """Basit seçimleri modelin kendi şemasına uydurur (izinli değerlerden en yakını)."""
    alanlar = {a["ad"]: a for a in fk.form_semasi(endpoint)["alanlar"]}
    g = {"prompt": prompt}
    if "aspect_ratio" in alanlar:
        a = alanlar["aspect_ratio"]
        g["aspect_ratio"] = (_en_yakin_oran(a.get("secenekler") or [], i.oran) if a.get("secenekler") else i.oran) or i.oran
    elif "image_size" in alanlar:
        g["image_size"] = IMAGE_SIZE.get(i.oran, "square_hd")
    if i.tur == "video" and "duration" in alanlar:
        a = alanlar["duration"]
        if a.get("secenekler"):
            sayilar = [(abs(int(re.sub(r"\D", "", str(s)) or 0) - i.sure), s) for s in a["secenekler"] if re.sub(r"\D", "", str(s))]
            if sayilar:
                g["duration"] = min(sayilar)[1]
        else:
            lo, hi = a.get("min") or 1, a.get("max") or 60
            g["duration"] = max(lo, min(hi, i.sure))
    if "resolution" in alanlar and alanlar["resolution"].get("secenekler"):
        sec = [str(s) for s in alanlar["resolution"]["secenekler"]]
        for tercih in COZUNURLUK.get(i.kalite, []):
            esles = next((s for s in sec if s.lower() == tercih.lower()), None)
            if esles:
                g["resolution"] = esles
                break
    if i.tur == "video":
        for ad in ("generate_audio", "audio"):
            if ad in alanlar:
                g[ad] = bool(i.ses)
    if i.tur == "resim" and "num_images" in alanlar:
        g["num_images"] = max(1, min(4, i.adet))
    if i.baslangic:
        for ad in ("image_url", "start_image_url"):
            if ad in alanlar:
                g[ad] = i.baslangic
                break
        else:
            if "image_urls" in alanlar:
                g["image_urls"] = [i.baslangic]
    return g


ANLAT_TALIMATI = """You turn a non-expert's request (often Turkish) into ONE clear English description for an image or video
generation model. Keep EVERY detail the person asked for (who, what, where, actions, colors, counts, text) and add nothing that
changes the meaning; only add the concrete visual detail a model needs (appearance, setting, action in order for video).
If CHANGES are listed, apply them to the request. Do not describe art style, camera framing, camera movement or lighting:
those are added separately. If people are referred to with @Name, keep the @Name tags exactly.
SPEECH: if someone should say something, write the exact spoken line in double quotes IN THE LANGUAGE THE PERSON ASKED FOR
(translate it naturally; e.g. "say something in French" → invent a short fitting French line). If no language is named, keep the
line in Turkish. Never label a line as one language while writing it in another.
If a START IMAGE is given, the video begins from that photo: describe what moves and happens over time, not the scene itself.
If PEOPLE are listed, they are the main characters; refer to them with their @Name.
RETURN: one improved prompt, plain text, no preamble, max 90 words."""
_ANLATIM = {}
_ANLATIM_HATA = {}


def anlat(i: BasitIstek):
    """Kullanıcının cümlesini abonelikle İngilizce model tarifine çevirir (ücretsiz). Abonelik yoksa None."""
    import abonelik
    if not i.anlat or abonelik.kaynak() != "abonelik":
        return None
    anahtar = (i.tur, i.ne.strip(), tuple(i.duzeltmeler), tuple(i.karakterler or []), bool(i.baslangic))
    if anahtar in _ANLATIM:
        return _ANLATIM[anahtar]
    kisiler = S.etiketli_karakterler(i.ne, i.karakterler)
    adlar = []
    for kid in kisiler:
        try:
            k = S._karakter_oku(kid)
            adlar.append(f"@{S.etiket_adi(k['ad'])}")
        except HTTPException:
            pass
    kullanici = (f"TYPE: {'video (describe the action over time)' if i.tur == 'video' else 'still image'}\n"
                 f"USER BRIEF: {i.ne.strip()}" + (f"\nCHANGES: {'; '.join(i.duzeltmeler)}" if i.duzeltmeler else "")
                 + (f"\nPEOPLE: {', '.join(adlar)}" if adlar else "")
                 + ("\nSTART IMAGE: yes (the user's photo is the first frame)" if i.tur == "video" and i.baslangic else ""))
    sec = abonelik.secim()
    try:
        r = abonelik.sor(ANLAT_TALIMATI, [{"rol": "user", "metin": kullanici, "gorseller": []}], sec["saglayici"],
                         "haiku" if sec["saglayici"] == "claude" else sec["model"],
                         sahte=lambda: fk.sahte_metin(ANLAT_TALIMATI, kullanici), zaman=90)
    except HTTPException as e:
        _ANLATIM_HATA["son"] = str(e.detail)
        return None   # abonelik yanıt vermezse kullanıcının cümlesiyle devam (teklifte uyarı gösterilir)
    metin = r["metin"].strip().strip('"').strip()
    if metin:
        _ANLATIM[anahtar] = metin
    return metin or None


def plan(i: BasitIstek, tarif=None):
    if i.tur not in ("resim", "video"):
        raise HTTPException(400, "tur resim ya da video olmalı.")
    if not i.ne.strip():
        raise HTTPException(400, "Önce ne istediğini yaz (ya da bir örneğe tıkla).")
    if i.kalite not in {k["id"] for k in KALITELER[i.tur]}:
        raise HTTPException(400, "Bu kalite seçeneği bu iş için yok.")
    prompt = prompt_kur(i, tarif)
    kisiler = S.etiketli_karakterler(i.ne, i.karakterler)
    if i.tur == "resim":
        if i.kalite == "ucretsiz":
            return {"codex": True, "mod": "gorsel", "prompt": prompt, "karakterler": kisiler, "referanslar": i.referanslar}
        tip = "gorselli" if (kisiler or i.referanslar or i.baslangic) else "yazi"
        mod = "gorsel-duzenle" if tip == "gorselli" else "gorsel"
    else:
        # başlangıç resmi + kişi/ürün birlikte: resimden-video modelleri referans almaz → referanslı video,
        # başlangıç resmi "sahne" referansı olur
        tip = "referans" if (kisiler or i.referanslar) else "baslangic" if i.baslangic else "yazi"
        mod = {"baslangic": "gorselden-video", "referans": "referansli-video", "yazi": "video"}[tip]
    endpoint = MODELLER[(i.tur, tip)][i.kalite]
    if i.tur == "video" and tip == "referans" and i.baslangic:
        i = i.model_copy(update={"referanslar": [{"yol": i.baslangic, "rol": "sahne"}] + i.referanslar, "baslangic": None})
        prompt += ". The video starts from the scene shown in the scene reference image"
    if i.tur == "resim" and tip == "gorselli" and i.baslangic:
        i = i.model_copy(update={"referanslar": [{"yol": i.baslangic, "rol": "nesne"}] + i.referanslar, "baslangic": None})
    girdi = girdi_uydur(endpoint, i, prompt)
    return {"codex": False, "mod": mod, "endpoint": endpoint, "girdi": girdi, "karakterler": kisiler,
            "referanslar": i.referanslar, "kamera": i.kamera if i.tur == "video" and i.kamera not in (None, "yok") else None}


def _baslik(i):
    return ("Basit · " + ("Resim" if i.tur == "resim" else "Video") + ": " + i.ne.strip())[:70]


@router.post("/api/basit/plan")
def plan_api(i: BasitIstek):
    """Pro'da aç: aynı ayarlarla Üret formunu doldurmak için (ücretsiz, teklif oluşturmaz)."""
    return plan(i)


@router.post("/api/basit/teklif")
def teklif(i: BasitIstek):
    import abonelik
    _ANLATIM_HATA.pop("son", None)
    tarif = anlat(i) if i.ne.strip() else None
    p = plan(i, tarif)
    uyari = None
    if i.anlat and i.ne.strip() and not tarif and abonelik.kaynak() == "abonelik":
        uyari = ("İsteğini yapay zekâya anlatan abonelik şu an cevap vermedi"
                 + (" (limit dolmuş olabilir)" if "limit" in _ANLATIM_HATA.get("son", "").lower() else "")
                 + "; cümlen olduğu gibi gidiyor, sonuç biraz zayıf olabilir.")
    if p["codex"]:
        import yaratici as Y
        urller, metin = Y.referanslar(p["karakterler"], p["referanslar"], bas=0)
        prompt = (metin + "\n\n" if urller else "") + p["prompt"]
        t = S.zincir_teklif(_baslik(i), [codex.adim(prompt, i.oran, urller, i.adet)], {"basit": True})
    else:
        t = S.teklif(S.UretIstek(endpoint=p["endpoint"], girdi=p["girdi"], karakterler=p["karakterler"],
                                 kamera=p["kamera"], referanslar=p["referanslar"], baslik=_baslik(i)))
    t["plan"] = p
    t["anlatim"] = tarif
    if uyari:
        t.setdefault("fiyat", {}).setdefault("notlar", []).append(uyari)
        t["uyari"] = uyari
    return t


@router.post("/api/basit/fiyatlar")
def fiyatlar(i: BasitIstek):
    """Kalite kartlarında gösterilecek tahmini fiyatlar (teklif oluşturmaz, ücretsiz)."""
    sonuc = {}
    for k in KALITELER.get(i.tur, []):
        if k["id"] == "ucretsiz":
            sonuc[k["id"]] = {"tutar": 0, "model": "GPT Image (ChatGPT planı)"}
            continue
        try:
            p = plan(i.model_copy(update={"kalite": k["id"], "ne": i.ne or "x"}))
            f = fk.fiyat_tahmin(p["endpoint"], p["girdi"])
            sonuc[k["id"]] = {"tutar": f.get("tutar"), "model": fk.model_bilgileri([p["endpoint"]]).get(p["endpoint"], {}).get("ad", p["endpoint"])}
        except Exception as e:
            sonuc[k["id"]] = {"tutar": None, "hata": str(e)[:120]}
    return sonuc


class FikirIstek(BaseModel):
    tur: str = "resim"
    yazilan: str = ""     # kutuda bir şey varsa onu geliştirir


FIKIR_TALIMATI = """Sen yaratıcı bir yardımcısın. Kullanıcı yapay zekâyla {tur} üretmek istiyor ama ne yapacağını bilmiyor.
Ona TEK bir somut, görsel olarak çarpıcı, günlük Türkçe cümle öner (kim, nerede, ne yapıyor{video}). 8–20 kelime.
Teknik terim, kamera terimi, tırnak, açıklama yok. Yalnız cümleyi döndür.{ek}"""


@router.post("/api/basit/fikir")
def fikir(i: FikirIstek):
    """🎲 Bana fikir ver: abonelikle yeni bir fikir (ücretsiz). Abonelik yoksa hazır listeden."""
    import random
    import abonelik
    video = i.tur == "video"
    yedek = random.choice(_YEDEK_FIKIR["video" if video else "resim"])
    if abonelik.kaynak() != "abonelik":
        return {"fikir": yedek, "kaynak": "liste"}
    ek = (f"\nKullanıcı şunu yazmış, bunu daha ilginç ve ayrıntılı hâle getir: {i.yazilan.strip()}" if i.yazilan.strip()
          else f"\nŞu konulardan rastgele birini seç: {random.choice(_FIKIR_KONU)}.")
    sistem = FIKIR_TALIMATI.format(tur="video" if video else "resim", video=", zaman içinde ne oluyor" if video else "", ek=ek)
    sec = abonelik.secim()
    try:
        r = abonelik.sor(sistem, [{"rol": "user", "metin": "Bir fikir ver.", "gorseller": []}], sec["saglayici"],
                         "haiku" if sec["saglayici"] == "claude" else sec["model"], sahte=lambda: yedek, zaman=40)
    except HTTPException:
        return {"fikir": yedek, "kaynak": "liste"}
    metin = r["metin"].strip().strip('"').strip("“”").splitlines()[0].strip() if r.get("metin") else ""
    return {"fikir": metin or yedek, "kaynak": "abonelik" if metin else "liste"}


_FIKIR_KONU = ["hayvanlar", "şehir hayatı", "doğa ve mevsimler", "yemek", "spor", "bilim kurgu", "masal", "çocukluk anısı",
               "seyahat", "meslekler", "deniz", "gece", "festival", "eski zamanlar", "komik bir an", "ürün tanıtımı"]
_YEDEK_FIKIR = {
    "resim": ["Karlı bir köy meydanında kırmızı atkılı bir kardan adam ve yanında sıcak çay içen çocuklar",
              "Gece pazarında fener ışıkları altında simit satan yaşlı bir amca",
              "Ay'da piknik yapan bir kedi ailesi, arkada Dünya görünüyor",
              "Eski bir kütüphanede uçan kitapların arasında okuyan bir kız"],
    "video": ["Bir sincap ağaçtan atlayıp parktaki bankın üstüne konuyor ve fındığını yiyor",
              "Yağmurdan sonra ıslak caddede bisikletli bir kurye su birikintisinden geçiyor",
              "Bir çocuk uçurtmasını tepede uçuruyor, rüzgâr güçlenince uçurtma yükseliyor",
              "Fırından çıkan pizzanın peyniri uzayarak dilim ayrılıyor"],
}
