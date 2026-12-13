"""3. aşama: UGC stüdyosu.

Akış: bilgiler → senaryo (şablondan ücretsiz / AI ile) → anahtar kare (karakter + ürün, 2 aday) →
ses + video: (A) modelin kendi sesi (Veo 3.1)  (B) ElevenLabs seslendirme + konuşan avatar modeli.
"""
import math

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import elevenlabs as el
import fal_katman as fk
import sunucu as S

router = APIRouter()

DILLER = {"tr": "Turkish", "en": "English", "ro": "Romanian"}

SABLONLAR = {
    "inceleme": {
        "ad": "Ürün inceleme", "aciklama": "Ürünü kameraya gösterip deneyimini anlatır.",
        "kare": "holding the product from the second reference image up next to their face toward the camera, mid-sentence, natural smile",
        "video": "holding the product up to the camera while talking, natural head movement and hand gestures",
        "senaryo": {
            "tr": "Bunu {sure} kullanıyorum ve dürüst olayım, beklediğimden çok daha iyi çıktı. {urun}: {fayda}. Ben bayıldım, siz de mutlaka deneyin!",
            "en": "I've been using this for {sure} and honestly, it's way better than I expected. {urun}: {fayda}. I love it, you have to try it!",
            "ro": "Îl folosesc de {sure} și sincer, e mult mai bun decât mă așteptam. {urun}: {fayda}. Sunt încântată, trebuie să-l încercați!",
        },
    },
    "kutu": {
        "ad": "Kutu açılışı", "aciklama": "Paketi açar, ilk tepkisini verir.",
        "kare": "opening a package and revealing the product from the second reference image, excited surprised expression",
        "video": "opening the package and taking out the product, excited, showing it to the camera",
        "senaryo": {
            "tr": "Sonunda geldi! Hemen açıyorum... Vay, {urun} gerçekten çok şık. {fayda}. İlk izlenim: harika!",
            "en": "It finally arrived! Let's open it... Wow, {urun} looks so good. {fayda}. First impression: amazing!",
            "ro": "A sosit în sfârșit! Hai să-l deschid... Wow, {urun} arată superb. {fayda}. Prima impresie: minunat!",
        },
    },
    "tavsiye": {
        "ad": "Arkadaşına tavsiye", "aciklama": "Samimi bir şekilde, arkadaşına anlatır gibi önerir.",
        "kare": "talking casually to the camera like a friend, holding the product from the second reference image at chest height",
        "video": "talking casually and warmly to the camera like to a close friend, relaxed gestures",
        "senaryo": {
            "tr": "Bak sana bir şey söyleyeceğim, {urun} hayatımı kolaylaştırdı. {fayda}. Bence sen de almalısın, sonra bana teşekkür edersin!",
            "en": "Okay, let me tell you something: {urun} made my life so much easier. {fayda}. You should get it too, thank me later!",
            "ro": "Ascultă, trebuie să-ți spun ceva: {urun} mi-a făcut viața mult mai ușoară. {fayda}. Ar trebui să-l iei și tu, o să-mi mulțumești!",
        },
    },
    "ogretici": {
        "ad": "Nasıl kullanılır", "aciklama": "Ürünü elinde gösterip adım adım anlatır.",
        "kare": "demonstrating how to use the product from the second reference image with their hands, product clearly visible",
        "video": "demonstrating how to use the product step by step with their hands, explaining to the camera",
        "senaryo": {
            "tr": "Size {urun} nasıl kullanılır göstereyim. Çok basit: {fayda}. İşte bu kadar, gerçekten bu kadar kolay!",
            "en": "Let me show you how to use {urun}. It's super simple: {fayda}. That's it, it's really that easy!",
            "ro": "Să vă arăt cum se folosește {urun}. E foarte simplu: {fayda}. Gata, chiar e atât de ușor!",
        },
    },
    "tepki": {
        "ad": "Şaşkın tepki", "aciklama": "Sonuca şaşırmış, heyecanlı tepki.",
        "kare": "with a surprised delighted expression, one hand on cheek, holding the product from the second reference image",
        "video": "reacting with genuine surprise and excitement, expressive face, looking at the product then at the camera",
        "senaryo": {
            "tr": "Durun, bu gerçek mi?! {urun} denedim ve inanamıyorum. {fayda}. Neden daha önce kimse söylemedi bunu?",
            "en": "Wait, is this real?! I tried {urun} and I can't believe it. {fayda}. Why did nobody tell me about this sooner?",
            "ro": "Stați, chiar e adevărat?! Am încercat {urun} și nu-mi vine să cred. {fayda}. De ce nu mi-a spus nimeni mai devreme?",
        },
    },
}

AVATAR_MODELLERI = {
    "kling-avatar": {"endpoint": "fal-ai/kling-video/ai-avatar/v2/standard", "ad": "Kling AI Avatar v2 (ekonomik)"},
    "fabric": {"endpoint": "veed/fabric-1.0", "ad": "VEED Fabric 1.0", "sabit": {"resolution": "720p"}},
    "omnihuman": {"endpoint": "bytedance/omnihuman/v2", "ad": "OmniHuman v2 (en canlı beden dili)"},
}
VEO_MODELLERI = {
    "veo-lite": {"endpoint": "fal-ai/veo3.1/lite/image-to-video", "ad": "Veo 3.1 Lite (ucuz)"},
    "veo-fast": {"endpoint": "fal-ai/veo3.1/fast/image-to-video", "ad": "Veo 3.1 Fast (daha kaliteli)"},
}
SENARYO_LLM = "anthropic/claude-sonnet-5"


@router.get("/api/ugc/secenekler")
def secenekler():
    eps = [m["endpoint"] for m in {**AVATAR_MODELLERI, **VEO_MODELLERI}.values()]
    fiyat = fk.fiyat_listesi(eps)
    paket = lambda d: [{"id": k, "ad": v["ad"], "endpoint": v["endpoint"],
                        "fiyat": {a: b for a, b in fiyat.get(v["endpoint"], {}).items() if not a.startswith("_")}}
                       for k, v in d.items()]
    return {"sablonlar": [{"id": k, "ad": v["ad"], "aciklama": v["aciklama"]} for k, v in SABLONLAR.items()],
            "diller": [{"id": k, "ad": {"tr": "Türkçe", "en": "İngilizce", "ro": "Romence"}[k]} for k in DILLER],
            "avatar_modelleri": paket(AVATAR_MODELLERI), "veo_modelleri": paket(VEO_MODELLERI),
            "elevenlabs": el.var_mi(),
            "ses_modelleri": [{"id": k, "ad": v["ad"]} for k, v in el.MODELLER.items()]}


@router.get("/api/ugc/sesler")
def sesler():
    try:
        return {"sesler": el.sesler(), "kredi": el.kalan_kredi()}
    except Exception as e:
        raise HTTPException(502, f"ElevenLabs ses listesi alınamadı: {e}")


class SenaryoIstek(BaseModel):
    sablon: str = "inceleme"
    dil: str = "tr"
    urun_adi: str = ""
    urun_aciklama: str = ""
    sure_hedef: int = 12          # saniye
    ton: str = "samimi ve heyecanlı"
    konu: str = ""                # videonun anlatacağı şey / kampanya / hedef kitle
    urun_gorseli: str | None = None
    karakter_id: str | None = None
    referanslar: list[dict] = []  # [{"yol","rol"}] ek görseller (ambalaj, kullanım, rakip, stil…)


def _sablon(sid):
    if sid not in SABLONLAR:
        raise HTTPException(400, "Bilinmeyen şablon.")
    return SABLONLAR[sid]


@router.post("/api/ugc/senaryo-sablon")
def senaryo_sablon(i: SenaryoIstek):
    s = _sablon(i.sablon)
    sure = {"tr": "bir haftadır", "en": "a week", "ro": "o săptămână"}[i.dil]
    metin = s["senaryo"][i.dil].format(urun=i.urun_adi or {"tr": "bu ürün", "en": "this product", "ro": "acest produs"}[i.dil],
                                       fayda=i.urun_aciklama or {"tr": "kullanımı çok kolay", "en": "it's so easy to use",
                                                                 "ro": "e foarte ușor de folosit"}[i.dil], sure=sure)
    return {"senaryo": metin, "sure_tahmini": el.sure_tahmini(metin)}


@router.post("/api/ugc/senaryo-teklif")
def senaryo_teklif(i: SenaryoIstek):
    """Konuya, ürüne ve referans görsellerine göre özel UGC senaryosu. Metin kaynağı ayarı 'abonelik' ise ücretsiz."""
    import yaratici as Y
    s = _sablon(i.sablon)
    karakter = i.sure_hedef * 14
    gorseller, satirlar = [], []
    if i.urun_gorseli:
        gorseller.append(i.urun_gorseli)
        satirlar.append(f"Image {len(gorseller)}: THE PRODUCT (packaging/look). Describe only what is really visible; read its label.")
    kisi = ""
    if i.karakter_id:
        k = S._karakter_oku(i.karakter_id)
        if k["gorseller"]:
            gorseller.append(k["gorseller"][0])
            satirlar.append(f"Image {len(gorseller)}: the person who will speak in the video ({k['ad']}).")
        kisi = f"Speaker: {k['ad']}" + (f" — {k['tanim']}" if k.get("tanim") else "") + ". "
    for r in i.referanslar[:6]:
        gorseller.append(r["yol"])
        satirlar.append(f"Image {len(gorseller)}: {Y.ROL_ADI.get(r.get('rol'), 'reference')} (context only).")
    sistem = ("You write short spoken scripts for authentic UGC (user-generated content) social media videos. "
              "Output ONLY the words the person says out loud: no title, no quotes, no stage directions, no emojis, "
              "no hashtags. Natural, conversational, believable, like a real person filming with their phone. "
              "Use the attached images (if any) to talk about the product concretely and truthfully: never invent "
              "claims, prices, ingredients or results that are not given or visible.")
    prompt = (("\n".join(satirlar) + "\n\n" if satirlar else "")
              + f"Language: {DILLER[i.dil]}. Format: {s['ad']} ({s['aciklama']}). Product: {i.urun_adi or 'the product'}. "
              f"What it does / benefits: {i.urun_aciklama or '-'}. "
              + (f"Topic / angle / audience of this video: {i.konu.strip()}. " if i.konu.strip() else "")
              + kisi + f"Tone: {i.ton}. "
              f"Length: about {i.sure_hedef} seconds spoken (~{karakter} characters). Start with a strong hook in the "
              f"first sentence and end with a short call to action. Write it in {DILLER[i.dil]}.")
    import abonelik
    if abonelik.kaynak() == "abonelik":
        adim = abonelik.metin_adimi("Senaryo (abonelik)", sistem, prompt, gorseller)
    else:
        adim = Y._llm_adimi("Senaryo (LLM)", sistem, prompt, gorseller, Y._metin_modeli(None), 600)
        if not gorseller:
            adim["girdi"]["temperature"] = 0.9
    return S.zincir_teklif(f"UGC senaryo ({s['ad']}, {i.dil})", [adim], {"ugc": "senaryo"})


class KareIstek(BaseModel):
    karakter_id: str
    urun: str | None = None
    sablon: str = "inceleme"
    ortam: str = "a cozy, bright apartment living room"
    adet: int = 2
    endpoint: str = "fal-ai/nano-banana/edit"


@router.post("/api/ugc/kare-teklif")
def kare_teklif(i: KareIstek):
    s = _sablon(i.sablon)
    k = S._karakter_oku(i.karakter_id)
    if not k["gorseller"]:
        raise HTTPException(400, "Karakterin görseli yok.")
    refs = [k["gorseller"][0]] + ([i.urun] if i.urun else [])
    eylem = s["kare"] if i.urun else s["kare"].replace("the product from the second reference image", "a product")
    prompt = (f"Authentic UGC smartphone selfie video frame, vertical 9:16. The person from the first reference image"
              f"{' (' + k['tanim'] + ')' if k.get('tanim') else ''} is {eylem}, in {i.ortam}. Keep the person's face and "
              "identity exactly as in the reference"
              + (", and the product's shape, colors and label exactly as in the second reference" if i.urun else "")
              + ". Face clearly visible and well lit, mouth slightly open as if speaking, natural window light, "
                "realistic phone camera look, no text, no watermark.")
    return S.zincir_teklif(f"UGC anahtar kare ({s['ad']})", [{
        "tur": "fal", "endpoint": i.endpoint, "ad": "Anahtar kare",
        "girdi": {"prompt": prompt, "image_urls": refs, "num_images": max(1, min(i.adet, 4)), "aspect_ratio": "9:16"},
    }], {"ugc": "kare"})


class VideoIstek(BaseModel):
    kare: str                      # seçilen anahtar kare (/veri/...)
    senaryo: str
    dil: str = "tr"
    sablon: str = "inceleme"
    ses_yolu: str = "elevenlabs"   # elevenlabs | model
    model: str = "kling-avatar"    # kling-avatar | fabric | omnihuman | veo-lite | veo-fast
    ses_id: str | None = None
    ses_modeli: str = "eleven_multilingual_v2"


@router.post("/api/ugc/video-teklif")
def video_teklif(i: VideoIstek):
    s = _sablon(i.sablon)
    metin = i.senaryo.strip()
    if not metin:
        raise HTTPException(400, "Senaryo boş.")
    if not S._yerel_yol(i.kare) or not S._yerel_yol(i.kare).exists():
        raise HTTPException(400, "Anahtar kare bulunamadı.")
    sure = el.sure_tahmini(metin)
    eylem = s["video"]
    if i.ses_yolu == "model":
        if i.model not in VEO_MODELLERI:
            raise HTTPException(400, "Modelin kendi sesi için Veo seç.")
        if sure > 8.5:
            raise HTTPException(400, f"Senaryo yaklaşık {sure:g} sn; Veo en fazla 8 sn konuşabilir. Kısalt ya da "
                                     "ElevenLabs + avatar yolunu seç.")
        dur = next(d for d in (4, 6, 8) if d >= sure)
        m = VEO_MODELLERI[i.model]
        prompt = (f"Handheld vertical selfie video, authentic UGC style. The person looks into the phone camera, "
                  f"{eylem}, and says in {DILLER[i.dil]}: \"{metin}\". Natural accurate lip sync, natural voice, "
                  "realistic, no subtitles, no on-screen text, no background music.")
        adimlar = [{"tur": "fal", "endpoint": m["endpoint"], "ad": m["ad"],
                    "girdi": {"prompt": prompt, "image_url": i.kare, "duration": f"{dur}s", "generate_audio": True,
                              "aspect_ratio": "9:16"}}]
    else:
        if not el.var_mi() and not fk.SAHTE:
            raise HTTPException(400, "ElevenLabs anahtarı yok; 'Modelin kendi sesi' yolunu seç.")
        if i.model not in AVATAR_MODELLERI:
            raise HTTPException(400, "ElevenLabs yolu için bir avatar modeli seç.")
        if not i.ses_id:
            raise HTTPException(400, "Bir ses seç.")
        m = AVATAR_MODELLERI[i.model]
        girdi = {"image_url": i.kare, "audio_url": "@0.ses", **m.get("sabit", {}),
                 "prompt": f"Authentic handheld UGC selfie video, the person {eylem}, natural lip sync, realistic."}
        adimlar = [
            {"tur": "elevenlabs", "ad": "Seslendirme", "metin": metin, "ses_id": i.ses_id, "model": i.ses_modeli},
            {"tur": "fal", "endpoint": m["endpoint"], "ad": m["ad"], "girdi": girdi,
             "fiyat_girdi": {"duration": math.ceil(sure)}},
        ]
    t = S.zincir_teklif(f"UGC video ({s['ad']}, {i.dil})", adimlar, {"ugc": "video"})
    t["fiyat"]["notlar"].append(f"Konuşma süresi tahmini ~{sure:g} sn; gerçek süreye göre tutar biraz değişebilir.")
    return t
