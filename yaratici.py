"""Yaratıcı metin işleri: prompt iyileştirme, beyin fırtınası, varyasyon, YouTube brief.

Talimat metinleri Banana Studio'dan (github.com/orkunisitmak/banana-studio, MIT lisansı) uyarlanmıştır;
bkz. UCUNCU_TARAF.md. Metin modeli fal.ai'nin openrouter/router uç noktası üzerinden çağrılır (tek FAL_KEY).
"""
import json
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import fal_katman as fk
from ayikla import fikirleri_ayikla
import sunucu as S
import codex

router = APIRouter()

METIN_MODELLERI = [
    {"id": "anthropic/claude-opus-5.5", "ad": "Claude Opus 5.5 (en iyi)"},
    {"id": "anthropic/claude-sonnet-5.5", "ad": "Claude Sonnet 5.5 (dengeli)"},
    {"id": "anthropic/claude-haiku-5.5", "ad": "Claude Haiku 5.5 (en ucuz)"},
    {"id": "google/gemini-4-hydrogen", "ad": "Gemini 4 Hydrogen"},
    {"id": "openai/gpt-6.2-sol", "ad": "GPT-6.2 Sol"},
]

# görsel modelleri: metin→görsel ve referanslı (edit) uç noktaları
GORSEL_MODELLERI = [
    {"id": "flux-schnell", "ad": "FLUX schnell (test, referans almaz)", "metin": "fal-ai/flux/schnell", "duzenle": None},
    {"id": "nano-banana", "ad": "Nano Banana (ekonomik)", "metin": "fal-ai/nano-banana", "duzenle": "fal-ai/nano-banana/edit"},
    {"id": "nano-banana-2", "ad": "Nano Banana 2", "metin": "fal-ai/nano-banana-2", "duzenle": "fal-ai/nano-banana-2/edit"},
    {"id": "nano-banana-2.1", "ad": "Nano Banana 2.1", "metin": "google/nano-banana-2.1", "duzenle": "google/nano-banana-2.1/edit"},
    {"id": "nano-banana-pro", "ad": "Nano Banana Pro (kapak için önerilen)", "metin": "fal-ai/nano-banana-pro",
     "duzenle": "fal-ai/nano-banana-pro/edit"},
    {"id": "seedream-5.5", "ad": "Seedream 5.5", "metin": "bytedance/seedream/v5.5/text-to-image",
     "duzenle": "bytedance/seedream/v5.5/edit"},
    {"id": "codex", "ad": "GPT Image · ChatGPT planı ($0, ~1 dk/görsel)", "metin": "codex", "duzenle": "codex", "codex": True},
    {"id": "gpt-image-2.5", "ad": "GPT Image 2.5 Sunburst", "metin": "openai/gpt-image-2.5/sunburst/text-to-image",
     "duzenle": "openai/gpt-image-2.5/sunburst/edit"},
]
ORAN_BOYUT = {"16:9": "landscape_16_9", "9:16": "portrait_16_9", "1:1": "square_hd", "4:3": "landscape_4_3",
              "3:4": "portrait_4_3"}

KATEGORILER = {
    "simple": ("Basit", "Explore distinct visual directions for the brief or the draft concept."),
    "youtube_thumbnail": ("YouTube kapağı", "Explore distinct premium YouTube thumbnail concepts, not generic scene "
                          "descriptions. Vary the visual hook, hierarchy, framing and staging; color changes alone are not "
                          "a new concept."),
    "product_shot": ("Ürün çekimi", "Explore commercial product presentations while keeping the supplied product, "
                     "packaging geometry and branding recognizable."),
    "portrait": ("Portre", "Explore portrait framing and visual storytelling within the identity and appearance constraints."),
    "social_media": ("Sosyal medya", "Explore distinct social compositions suitable for the intended audience and "
                     "selected canvas."),
}

DIL_KURALI = """OUTPUT LANGUAGE
Write the production instructions in English, even when the user's draft is in Turkish or another language. Translate the scene, action, composition and outfit descriptions faithfully; preserve the user's meaning, quantities, exclusions and reference roles.
This applies to production instructions only. Preserve exact visible text, titles, labels and quoted dialogue in their original language, spelling and characters, including Turkish characters. Do not translate proper names, brands or @ labels. Only text the user wants displayed or spoken is literal copy."""

PROMPT_BICIMI = """PROMPT FORM
Use plain language and scale detail to the request, with no word-count target or mandatory template. Start with the intended image and subject. Add useful framing, relative scale, gaze, pose and interaction, then the visible materials, light, color and medium needed for the result. Prefer concrete appearance over quality buzzwords. Camera details are optional appearance cues. Explicitly request a photograph when that is the intended medium; retain natural texture without heavy retouching. Write flowing sentences, not comma-separated keyword lists."""

YOUTUBE_KAPAK = """YOUTUBE THUMBNAILS
Create ONE finished premium photorealistic YouTube thumbnail: an editorial photographic composite, not an ordinary scene snapshot. Choose one clear visual question or contrast grounded in the episode. Use large recognizable faces with believable expressive emotion, crisp eyes, natural skin texture and anatomy. Build 2-3 major visual masses, a simple readable hierarchy, deliberate lighting and strong subject-background separation. The hook, faces and any text must remain legible at 320x180; simplify distracting small props. Full-bleed canvas, no borders, no contact sheet, no YouTube UI.
If text is requested, preserve the exact quoted wording and characters with very bold clean sans serif lettering and clear negative space. For an open concept with no specified copy, propose a short hook (max 4 words) in the episode language grounded only in the premise; if the brief requests no text, add none. Keep eyes and text inset 5%, and keep the bottom-right 15% free of critical content (duration overlay).
Do not invent identifiable participants, winners, outcomes, injuries or scandal. Identity photos supply likeness, not a mandatory pose: give each person a specific natural head angle, expression and gesture serving the concept, with direct eye contact with the camera."""

YAZISIZ = ("IMAGE TEXT POLICY: Convey every idea visually. This overrides requests for visible text. No text, no letters, "
           "no words, no numbers, no captions, no logos-with-words, no typography, no watermark anywhere in the image.")

VIDEO_BICIMI = """VIDEO PROMPT FORM
Describe one continuous shot (or clearly numbered shots if the user asks for cuts): subject and appearance, the action as it unfolds in time (beginning -> middle -> end), camera movement and framing, lighting and atmosphere, and sound (ambience, effects, spoken lines in quotes with the speaker named). Keep motion physically plausible and achievable within the clip length. Do not describe more events than fit in the duration."""

ROL_ADI = {"kimlik": "identity reference", "nesne": "object/product reference", "stil": "style reference",
           "sahne": "scene/background reference", "kaynak": "source image"}


def _metin_modeli(istenen=None):
    m = istenen or S.ayar_oku()["metin_modeli"]
    if m not in {x["id"] for x in METIN_MODELLERI}:
        raise HTTPException(400, "Bilinmeyen metin modeli.")
    return m


def referanslar(karakterler, ekler, bas=0, foto_siniri=5):
    """Karakterleri (aynı kişinin birkaç fotoğrafı = TEK kişi) ve rol verilmiş ek görselleri numaralı bir
    listeye çevirir. Dönüş: (url listesi, açıklama metni). foto_siniri: kişi başına en çok fotoğraf."""
    urller, satirlar = [], []
    for kid in karakterler or []:
        k = S._karakter_oku(kid)
        foto = k["gorseller"][:max(1, foto_siniri)]
        if not foto:
            continue
        ilk = bas + len(urller) + 1
        urller += foto
        aralik = f"Image {ilk}" if len(foto) == 1 else f"Images {ilk}-{ilk + len(foto) - 1}"
        kimlik = "; ".join(x for x in (k.get("tanim"), (k.get("kit") or {}).get("kimlik")) if x)
        tanim = f" (saved note: {kimlik})" if kimlik else ""
        satirlar.append(f"{aralik}: identity photos of the SAME SINGLE person @{k['ad'].replace(' ', '_')}{tanim}. "
                        "Use them for face and likeness only; they show one person, never several people. "
                        "Clothing and setting come from the prompt, not from these photos; clothes in the note are only a "
                        "fallback when the prompt says nothing about clothing.")
    for r in ekler or []:
        urller.append(r["yol"])
        ad = f" @{r['ad']}" if r.get("ad") else ""
        satirlar.append(f"Image {bas + len(urller)}: {ROL_ADI.get(r.get('rol'), 'reference')}{ad}.")
    if not satirlar:
        return [], "No image inputs are attached. Never invent numbered image references."
    return urller, ("REFERENCES (in order)\n" + "\n".join(satirlar) +
                    "\nUse the @ labels in the returned prompt. Do not regroup or renumber images by person.")


def _llm_adimi(ad, sistem, kullanici, urller, model, max_tokens=1500):
    """Metin modeli adımı. Ayar 'abonelik' ise Claude/Codex aboneliğine gider ($0, limitten düşer); 'fal' ise ücretli."""
    import abonelik
    if abonelik.kaynak() == "abonelik":
        return abonelik.metin_adimi(ad, sistem, kullanici, urller)
    girdi = {"model": model, "prompt": kullanici, "system_prompt": sistem, "max_tokens": max_tokens}
    endpoint = "openrouter/router"
    if urller:
        endpoint = "openrouter/router/vision"
        girdi["image_urls"] = list(urller)
    return {"tur": "fal", "endpoint": endpoint, "ad": ad, "girdi": girdi}


def _hedef_adi(endpoint):
    if not endpoint:
        return "a modern image model"
    try:
        return fk.model_bilgileri([endpoint]).get(endpoint, {}).get("ad", endpoint)
    except Exception:
        return endpoint


# --- Prompt iyileştir / varyasyon --------------------------------------------------------
class IyilestirIstek(BaseModel):
    taslak: str
    hedef_endpoint: str | None = None
    tur: str = "gorsel"                # gorsel | video | varyasyon | duzenle
    kategori: str = "simple"
    karakterler: list[str] = []
    referanslar: list[dict] = []       # [{"yol", "rol", "ad"}]
    oran: str | None = None
    sure: float | None = None
    yazisiz: bool = False
    metin_modeli: str | None = None


def iyilestir_talimati(i: IyilestirIstek, ref_metni):
    hedef = _hedef_adi(i.hedef_endpoint)
    if i.tur == "video":
        niyet = ("Clarify the existing video request with the minimum useful additions. Keep the user's subject, action, "
                 "exact dialogue and exclusions. Do not invent extra plot.")
        bicim = VIDEO_BICIMI + (f"\nClip length: about {i.sure:g} seconds." if i.sure else "")
    elif i.tur == "duzenle":
        niyet = ("Write a short, directly usable edit instruction: identify the source image, describe the requested "
                 "change, name the important unaffected details, and finish with \"Do not change anything else.\" "
                 "Do not add global quality, lighting or color-grading instructions.")
        bicim = ""
    elif i.tur == "varyasyon":
        niyet = ("Create one distinct execution of the same concept. Preserve the facts, identities, roles, exact copy and "
                 "canvas. Vary the staging, framing or visual hierarchy without inventing a different premise.")
        bicim = PROMPT_BICIMI
    else:
        niyet = ("Clarify the existing request with the minimum useful additions. Keep an already precise request concise. "
                 "Do not invent mood, people, props, logos or scenery beyond what the request calls for.")
        bicim = PROMPT_BICIMI
    youtube = YOUTUBE_KAPAK if i.kategori == "youtube_thumbnail" and i.tur != "video" else ""
    return "\n\n".join(x for x in [
        f"Prepare one {'video' if i.tur == 'video' else 'image'} prompt for {hedef}.",
        "USER INTENT\n" + niyet + "\nKeep the requested medium, exact wording (including Turkish characters), quantities "
        "and explicit exclusions. Do not translate visible text. Do not invent slogans.",
        bicim, youtube, ref_metni, YAZISIZ if i.yazisiz else "",
        f"OUTPUT SETTINGS (sent separately by the app)\nCanvas: {i.oran or 'automatic'}. Composition context only; do not "
        "repeat dimensions, model names or quality settings in the prompt.",
        DIL_KURALI,
        "RETURN: one improved prompt only, without commentary, headings or code fences.",
    ] if x)


@router.post("/api/iyilestir/teklif")
def iyilestir_teklif(i: IyilestirIstek):
    i.karakterler = S.etiketli_karakterler(i.taslak, i.karakterler)
    if not i.taslak.strip():
        raise HTTPException(400, "Önce kısa bir taslak yaz.")
    urller, ref_metni = referanslar(i.karakterler, i.referanslar)
    adim = _llm_adimi("Prompt iyileştir", iyilestir_talimati(i, ref_metni), "USER BRIEF:\n" + i.taslak.strip(),
                      urller, _metin_modeli(i.metin_modeli), 1200)
    baslik = {"varyasyon": "Varyasyon prompt'u", "video": "Video prompt'u iyileştir"}.get(i.tur, "Prompt iyileştir")
    return S.zincir_teklif(baslik, [adim], {"yaratici": "iyilestir"})


# --- Beyin fırtınası ----------------------------------------------------------------------
class FikirIstek(BaseModel):
    brief: str
    kategori: str = "simple"
    fikir_sayisi: int = 5
    karakterler: list[str] = []
    referanslar: list[dict] = []
    yazisiz: bool = False
    oran: str = "16:9"
    gorsel_modeli: str = "nano-banana-pro"
    metin_modeli: str | None = None


def fikir_talimati(i: FikirIstek, ref_metni):
    kat = KATEGORILER.get(i.kategori, KATEGORILER["simple"])[1]
    youtube = i.kategori == "youtube_thumbnail"
    kisi = bool(i.karakterler)
    gardirop = ("WARDROBE: give the identity-reference people specific NEW scene-appropriate outfits in every idea (not the "
                "clothes from their reference photos), and vary the outfits across ideas unless the brief fixes one outfit. "
                "State the clothing explicitly in each prompt." if youtube and kisi else "")
    cesit = ("Across the set, change the visual idea as well as the layout. For five or more ideas, use at least three "
             "distinct composition families (e.g. a dominant symbolic object, a camera-facing interaction, an asymmetrical "
             "reaction portrait, a clean graphic comparison). Avoid near-duplicate concepts." if youtube else
             "For each idea vary setting, visual treatment, framing and staging where the brief leaves them open. Keep "
             "specified subjects and constraints fixed.")
    model = next((m for m in GORSEL_MODELLERI if m["id"] == i.gorsel_modeli), GORSEL_MODELLERI[4])
    return "\n\n".join(x for x in [
        f"Prepare exactly {i.fikir_sayisi} independently usable image ideas for {model['ad']}.",
        "CREATIVE RANGE\n" + kat + " Each idea must be independently usable, with a different execution inside the allowed "
        "creative scope. Keep the same intended use, subject, facts, requested medium, people, exact text and exclusions "
        "in every idea.\n" + cesit,
        PROMPT_BICIMI, YOUTUBE_KAPAK if youtube else "", gardirop, ref_metni, YAZISIZ if i.yazisiz else "",
        f"Canvas: {i.oran}. Composition context only; do not write dimensions or model names into prompts.",
        DIL_KURALI,
        f"RETURN FORMAT\nReturn only a valid JSON array of exactly {i.fikir_sayisi} objects: "
        '[{"baslik": "<3-6 word Turkish title for the user>", "prompt": "<full English image prompt>"}]. '
        "No commentary, no code fences.",
    ] if x)


@router.post("/api/beyin/fikir-teklif")
def fikir_teklif(i: FikirIstek):
    i.karakterler = S.etiketli_karakterler(i.brief, i.karakterler)
    if not i.brief.strip():
        raise HTTPException(400, "Bir brief yaz: ne için, kim, ne anlatsın?")
    i.fikir_sayisi = max(1, min(i.fikir_sayisi, 12))
    urller, ref_metni = referanslar(i.karakterler, i.referanslar)
    adim = _llm_adimi("Fikir üret", fikir_talimati(i, ref_metni), "USER BRIEF:\n" + i.brief.strip(), urller,
                      _metin_modeli(i.metin_modeli), 900 * i.fikir_sayisi)
    return S.zincir_teklif(f"Beyin fırtınası: {i.fikir_sayisi} fikir ({KATEGORILER.get(i.kategori, ('Basit',))[0]})",
                           [adim], {"yaratici": "fikir"})


@router.get("/api/beyin/fikirler/{iid}")
def fikirler(iid: str):
    r = S._sql("SELECT * FROM isler WHERE id=?", (iid,), tek=True)
    if not r:
        raise HTTPException(404, "İş bulunamadı.")
    metin = next((d.get("metin") for d in json.loads(r["dosyalar"] or "[]") if d.get("metin")), None)
    if not metin:
        raise HTTPException(409, "Fikirler henüz hazır değil.")
    try:
        return {"fikirler": fikirleri_ayikla(metin)}
    except (ValueError, json.JSONDecodeError) as e:
        raise HTTPException(502, f"{e} Ham çıktı: {metin[:300]}")


class GorselIstek(BaseModel):
    fikirler: list[dict]               # [{baslik, prompt}]
    adet: int = 4                      # fikir başına görsel
    gorsel_modeli: str = "nano-banana-pro"
    karakterler: list[str] = []
    referanslar: list[dict] = []
    oran: str = "16:9"
    yazisiz: bool = False
    baslik: str = "Beyin fırtınası"


def gorsel_adimi(model_id, prompt, urller, ref_metni, oran, adet, yazisiz=False):
    m = next((x for x in GORSEL_MODELLERI if x["id"] == model_id), None)
    if not m:
        raise HTTPException(400, "Bilinmeyen görsel modeli.")
    endpoint = m["duzenle"] if urller else m["metin"]
    if not endpoint:
        raise HTTPException(400, f"{m['ad']} referans görsel almıyor; karakter/referans için başka model seç.")
    if yazisiz and YAZISIZ not in prompt:
        prompt = prompt.rstrip() + "\n\n" + YAZISIZ
    if urller:
        prompt = prompt.rstrip() + "\n\n" + ref_metni
    if m.get("codex"):
        return codex.adim(prompt, oran, urller, adet)
    girdi = {"prompt": prompt, "num_images": max(1, min(adet, 4)), "aspect_ratio": oran,
             "image_size": ORAN_BOYUT.get(oran, "landscape_16_9")}
    if urller:
        girdi["image_urls"] = list(urller)
    return {"tur": "fal", "endpoint": endpoint, "girdi": girdi}


@router.post("/api/beyin/gorsel-teklif")
def gorsel_teklif(i: GorselIstek):
    i.karakterler = S.etiketli_karakterler(" ".join(str(f.get("prompt", "")) for f in i.fikirler), i.karakterler)
    fikirler = [f for f in i.fikirler if str(f.get("prompt", "")).strip()]
    if not fikirler:
        raise HTTPException(400, "En az bir fikir seç.")
    urller, ref_metni = referanslar(i.karakterler, i.referanslar)
    isler = []
    for n, f in enumerate(fikirler):
        isler.append({"baslik": f"{i.baslik} · {f.get('baslik') or f'Fikir {n + 1}'}",
                      "adimlar": [gorsel_adimi(i.gorsel_modeli, f["prompt"], urller, ref_metni, i.oran, i.adet, i.yazisiz)],
                      "ek": {"fikir": f.get("baslik"), "ayar": {"gorsel_modeli": i.gorsel_modeli, "oran": i.oran,
                                                              "karakterler": i.karakterler}}})
    return S.coklu_teklif(f"{i.baslik}: {len(isler)} fikir × {i.adet} görsel", isler, {"yaratici": "beyin"})


@router.get("/api/yaratici/secenekler")
def secenekler():
    fiyat = fk.fiyat_listesi([m["metin"] for m in GORSEL_MODELLERI if not m.get("codex")])
    fiyat["codex"] = {"birim_fiyat": 0, "birim": "images", "para": "USD"}
    cd = codex.durum()
    return {"codex": cd,"metin_modelleri": METIN_MODELLERI, "metin_modeli": S.ayar_oku()["metin_modeli"],
            "gorsel_modelleri": [{**m, "fiyat": fiyat.get(m["metin"])} for m in GORSEL_MODELLERI
                                 if not m.get("codex") or cd["hazir"]],
            "kategoriler": [{"id": k, "ad": v[0]} for k, v in KATEGORILER.items()],
            "oranlar": list(ORAN_BOYUT)}
