"""🧰 Varlık kiti (film planı adım 1): bir filmde tekrar tekrar görünen her şeyin SABİT referansı.

- Kişi kimlik kartı (karakter.json → "kit"): fotoğraflardan abonelikle çıkarılan kimlik (EN modele, TR kullanıcıya),
  imza kıyafet, cinsiyet, stil (gerçekçi/3D), sabit ses (6 ana dili Türkçe ElevenLabs sesi, önizleme ücretsiz) ve
  ses örneği dosyası (Seedance'e yalnız TINI referansı olarak gider; filmde çalınmaz).
- 3 panelli karakter sayfası (başsız ön gövde | arka | yüz yakın, düz gri fon, gözenek/çil gibi kusurlar), kıyafet
  varyantı sayfaları (ayrı sayfa; yüz paneli kimliği taşır).
- Eşya sayfası (2+ sahnede görünen nesne, 3 açı) ve mekân kartı (BOŞ mekân, 3 açı): veri/varliklar/{id}.json.
- Stil testi: aynı sahne 4 stilde → seçilen görsel "stil referansı" olur, her kareye/videoya eklenir.
Çizim modeli seçilebilir: ücretsiz (ChatGPT planı) | hızlı | dengeli (fal, teklif → onay)."""
import json
import re
import shutil
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import basit as BS
import codex
import fal_katman as fk
import sunucu as S

router = APIRouter()

VARLIK = S.VERI / "varliklar"
VARLIK.mkdir(parents=True, exist_ok=True)
_VID = re.compile(r"^[a-z0-9-]{3,40}$")

# Ana dili Türkçe ElevenLabs ortak sesleri (Ömer 1 Ara 2026'da dinleyip onayladı)
SESLER = [
    {"id": "7VqWGAWwo2HMrylfKrcm", "ad": "Fatih Yıldırım", "cinsiyet": "erkek", "alt": "olgun, sıcak"},
    {"id": "DpEiQMnL9WxMsymCsjPY", "ad": "Emrullah", "cinsiyet": "erkek", "alt": "genç, enerjik"},
    {"id": "IuRRIAcbQK5AQk1XevPj", "ad": "Doğa", "cinsiyet": "erkek", "alt": "sakin, anlatıcı"},
    {"id": "oPC5I9GKjMReiaM29gjY", "ad": "Gökçe Deniz", "cinsiyet": "kadın", "alt": "genç, canlı"},
    {"id": "aEJD8mYP0nuof1XHShVY", "ad": "Gözde Arıkan", "cinsiyet": "kadın", "alt": "net, güven veren"},
    {"id": "MzfWWOj9g3sIKex1YFMV", "ad": "Duygu Eriş", "cinsiyet": "kadın", "alt": "yumuşak, samimi"},
]
SES_ORNEK_METNI = "Merhaba! Bugün sana çok güzel bir haberim var, inanmayacaksın. Gel otur, anlatayım."
KIT_STILLER = [{"id": "gercekci", "ad": "Gerçekçi", "ek": "photorealistic live-action film look"},
               {"id": "3d", "ad": "3D animasyon", "ek": "high-quality 3D animated feature film look"}]
CIZIM = {   # kalite → (referanslı düzenleme, yazıdan çizim)
    "hizli": ("fal-ai/nano-banana/edit", "fal-ai/nano-banana"),
    "dengeli": ("fal-ai/nano-banana-2/edit", "fal-ai/nano-banana-2"),
}
KUSUR = ("Real, imperfect surfaces: visible skin pores, a few freckles or small moles, slight facial asymmetry, "
         "fine flyaway hairs, natural fabric creases and lint. No beauty retouch, no plastic skin.")

KARAKTER_SAYFASI = (
    "CHARACTER REFERENCE SHEET — ONE image made of THREE equal panels side by side on a flat, even, neutral mid-grey "
    "studio background, soft even light, no shadows on the background:\n"
    "LEFT panel: the outfit from the FRONT, body from the neck down to the shoes (the crop starts below the chin, so "
    "this panel shows clothing only).\n"
    "MIDDLE panel: the same outfit from the BACK, neck down to the shoes.\n"
    "RIGHT panel: close-up of the FACE, front view, head and shoulders, neutral expression, looking at the camera.\n"
    "All three panels show the SAME single person: {kim}.\n"
    "Outfit: {kiyafet}.\n{stil}\n" + KUSUR + "\nNo text, no labels, no numbers, no borders between panels other than "
    "the grey background.")
ESYA_SAYFASI = (
    "PROP REFERENCE SHEET — the SAME single object shown THREE times side by side on a flat neutral mid-grey background: "
    "front view, three-quarter view, back or side view. Object: {tarif}. Real materials with small wear marks, scratches "
    "and fingerprints where natural. Same scale in every view. {stil} No hands, no people, no text, no labels.")
MEKAN_KARTI = (
    "LOCATION REFERENCE CARD — ONE image with THREE panels side by side showing the SAME EMPTY place (no people at all): "
    "LEFT wide establishing view, MIDDLE the reverse angle (looking back the other way), RIGHT a detail corner. "
    "Place: {tarif}. Physically motivated light sources are visible (windows, lamps, sun direction) and consistent in all "
    "panels. Lived-in details, dust, worn edges. {stil} No people, no text, no labels.")
STIL_TESTI = ("A single film still: {sahne}. {stil}. No text, no captions, no split screen.")


# ---------------- yardımcılar ----------------
def kit(k):
    return dict(k.get("kit") or {})


def kit_metni(k):
    """Modele giden İngilizce kimlik notu (referans listesine eklenir)."""
    x = kit(k)
    parca = []
    if x.get("kimlik"):
        parca.append(x["kimlik"])
    if x.get("kiyafet"):
        parca.append("signature outfit: " + x["kiyafet"])
    return "; ".join(parca)


def sayfa_yolu(k, varyant=None):
    """Karakter sayfası (ya da kıyafet varyantı sayfası) — yoksa None."""
    x = kit(k)
    if varyant:
        v = next((v for v in x.get("varyantlar") or [] if v.get("ad") == varyant and v.get("sayfa")), None)
        if v:
            return v["sayfa"]
    return x.get("sayfa")


def _stil_ek(stil):
    s = next((s for s in KIT_STILLER if s["id"] == stil), KIT_STILLER[0])
    return "Style: " + s["ek"] + "."


def _cizim_adimi(kalite, prompt, gorseller, oran, ad):
    if kalite == "ucretsiz":
        a = codex.adim(prompt, oran, gorseller, 1)
        a["ad"] = ad + " · ChatGPT planı (ücretsiz)"
        return a
    if kalite not in CIZIM:
        raise HTTPException(400, "Bu çizim kalitesi yok.")
    duzenle, yazi = CIZIM[kalite]
    ep = duzenle if gorseller else yazi
    g = BS.girdi_uydur(ep, BS.BasitIstek(tur="resim", ne="x", oran=oran, adet=1), prompt)
    if gorseller:
        g["image_urls"] = list(gorseller)
    return {"tur": "fal", "endpoint": ep, "girdi": g, "ad_ek": ad}


def _kaydet_adimi(hedef):
    return {"tur": "yerel", "islem": "varlik_kaydet", "ad": "Kite kaydet (ücretsiz)", "hedef": hedef}


def varlik_kaydet(iid, adim, ciktilar):
    """Zincirin son görselini ilgili kite kalıcı olarak kaydeder (karakter klasörü / varlık dosyası)."""
    g = next((d for c in reversed(ciktilar) for d in c if (d.get("tip") or "").startswith("image") and d.get("yol")), None)
    if not g:
        raise RuntimeError("Kaydedilecek görsel yok.")
    h = adim["hedef"]
    kaynak = S._yerel_yol(g["yol"])
    if h["tur"] == "karakter":
        k = S._karakter_oku(h["id"])
        y = S.KARAKTER / h["id"] / f"sayfa_{uuid.uuid4().hex[:6]}{kaynak.suffix or '.png'}"
        shutil.copy(kaynak, y)
        yol = f"/veri/karakterler/{h['id']}/{y.name}"
        x = kit(k)
        if h.get("varyant"):
            vs = [v for v in x.get("varyantlar") or [] if v.get("ad") != h["varyant"]]
            vs.append({"ad": h["varyant"], "kiyafet": h.get("kiyafet") or "", "sayfa": yol})
            x["varyantlar"] = vs
        else:
            x["sayfa"] = yol
        k["kit"] = x
        S._karakter_yaz(k)
    else:
        v = _varlik_oku(h["id"])
        y = VARLIK / f"{h['id']}_{uuid.uuid4().hex[:6]}{kaynak.suffix or '.png'}"
        shutil.copy(kaynak, y)
        yol = f"/veri/varliklar/{y.name}"
        if h.get("stil_secenek") is not None:   # stil testi: 4 seçenek birikir
            v.setdefault("secenekler", []).append({"yol": yol, "stil": h["stil_secenek"]})
        else:
            v["sayfa"] = yol
        _varlik_yaz(v)
    return [{**g, "yol": yol, "kit": True}]


def stil_topla(iid, adim, ciktilar):
    """Stil testi: 4 seçeneği stil adlarıyla birlikte varlığa yazar."""
    v = _varlik_oku(adim["varlik"])
    secenekler, dosyalar = [], []
    for n, stil in enumerate(adim["stiller"]):
        g = next((d for d in ciktilar[n] if (d.get("tip") or "").startswith("image") and d.get("yol")), None)
        if not g:
            continue
        kaynak = S._yerel_yol(g["yol"])
        y = VARLIK / f"{v['id']}_{stil}_{uuid.uuid4().hex[:4]}{kaynak.suffix or '.png'}"
        shutil.copy(kaynak, y)
        secenekler.append({"stil": stil, "yol": f"/veri/varliklar/{y.name}"})
        dosyalar.append({**g, "yol": f"/veri/varliklar/{y.name}", "stil": stil})
    v["secenekler"] = secenekler
    _varlik_yaz(v)
    return dosyalar or [{"atlandi": True}]


S.YEREL_ISLEMLER["varlik_kaydet"] = varlik_kaydet
S.YEREL_ISLEMLER["stil_topla"] = stil_topla


# ---------------- seçenekler + ses ----------------
@router.get("/api/varlik/secenekler")
def secenekler():
    return {"sesler": SESLER, "stiller": KIT_STILLER, "ses_ornek_metni": SES_ORNEK_METNI,
            "film_stilleri": [{"id": s["id"], "ad": s["ad"]} for s in BS.STILLER[:6]]}


@router.get("/api/varlik/ses-onizleme/{sid}")
def ses_onizleme(sid: str):
    """ElevenLabs'in hazır önizleme kaydı (kredi harcamaz)."""
    if sid not in {s["id"] for s in SESLER}:
        raise HTTPException(404, "Bu ses listede yok.")
    import elevenlabs as el
    if fk.SAHTE or not el.var_mi():
        return {"url": None}
    import httpx
    try:
        r = httpx.get(f"{el.API}/v1/voices/{sid}", headers={"xi-api-key": el._anahtar()}, timeout=20)
        return {"url": r.json().get("preview_url")}
    except Exception:
        return {"url": None}


# ---------------- kişi kimlik kartı ----------------
KIMLIK_TALIMATI = """You look at photos of ONE real person who will be a recurring film character. Describe what must stay
identical in every shot, as a casting/continuity note. Be concrete and visual; no guesses about personality or name.
Return ONLY JSON:
{"kimlik": "English, 1-2 sentences: apparent age range, build, face shape, skin tone, eyes, eyebrows, nose, hair (colour,
length, style) or headscarf, facial hair, glasses, distinctive marks",
 "kimlik_tr": "the same in simple Turkish",
 "kiyafet": "English, ONE signature outfit only (the clearest one in the photos): garments, colours, materials, shoes if seen. Never list alternatives.",
 "kiyafet_tr": "the same in simple Turkish",
 "cinsiyet": "erkek" or "kadın"}"""
CEVIR_TALIMATI = ("Translate this Turkish film-continuity note about a character's {ne} into one concise English phrase "
                  "(concrete visual words only). Return only the phrase.")


@router.post("/api/karakterler/{kid}/kit-cikar")
def kit_cikar(kid: str):
    """Fotoğraflardan kimlik kartı (abonelik, ücretsiz). Ses seçilmemişse cinsiyete göre bir ses atanır."""
    import abonelik
    k = S._karakter_oku(kid)
    if not k["gorseller"]:
        raise HTTPException(400, "Önce bu kişiye bir fotoğraf ekle.")
    if abonelik.kaynak() != "abonelik":
        raise HTTPException(400, "Kimlik kartı için Ayarlar'da 'Aboneliğimden' seçili olmalı (ücretsiz).")
    sahte = json.dumps({"kimlik": f"adult person, {k.get('tanim') or 'short dark hair'} (sahte)", "kimlik_tr": "sahte kimlik",
                        "kiyafet": "navy jacket, white shirt (sahte)", "kiyafet_tr": "lacivert ceket, beyaz gömlek",
                        "cinsiyet": "kadın" if any(w in (k.get("tanim") or "").lower() for w in ("kadın", "kız")) else "erkek"},
                       ensure_ascii=False)
    sec = abonelik.secim()
    r = abonelik.sor(KIMLIK_TALIMATI, [{"rol": "user", "metin": f"Person's saved note: {k.get('tanim') or '-'}",
                                        "gorseller": k["gorseller"][:3]}],
                     sec["saglayici"], "sonnet" if sec["saglayici"] == "claude" else sec["model"], sahte=lambda: sahte, zaman=180)
    m = re.search(r"\{.*\}", r["metin"] or "", re.S)
    try:
        j = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        j = {}
    if not j.get("kimlik"):
        raise HTTPException(502, "Kimlik çıkarılamadı; tekrar dene.")
    x = kit(k)
    for a in ("kimlik", "kimlik_tr", "kiyafet", "kiyafet_tr"):
        if j.get(a):
            x[a] = str(j[a]).strip()[:400]
    cins = "kadın" if str(j.get("cinsiyet", "")).lower().startswith("k") else "erkek"
    x["cinsiyet"] = x.get("cinsiyet") or cins
    if not x.get("ses_id"):
        x["ses_id"] = next(s["id"] for s in SESLER if s["cinsiyet"] == x["cinsiyet"])
    x.setdefault("stil", "gercekci")
    k["kit"] = x
    S._karakter_yaz(k)
    return k


class KitGuncelle(BaseModel):
    kimlik_tr: str | None = None
    kiyafet_tr: str | None = None
    cinsiyet: str | None = None
    ses_id: str | None = None
    stil: str | None = None
    sil_varyant: str | None = None


def _cevir(metin, ne):
    from hikaye import _sor
    return _sor(CEVIR_TALIMATI.format(ne=ne), metin, model="haiku",
                sahte=lambda: metin + " (sahte)").strip().strip('"').splitlines()[0][:400]


@router.patch("/api/karakterler/{kid}/kit")
def kit_guncelle(kid: str, g: KitGuncelle):
    """Türkçe düzeltmeler → İngilizcesi abonelikle yeniden yazılır (ücretsiz)."""
    k = S._karakter_oku(kid)
    x = kit(k)
    if g.kimlik_tr is not None and g.kimlik_tr.strip() != x.get("kimlik_tr"):
        x["kimlik_tr"] = g.kimlik_tr.strip()
        x["kimlik"] = _cevir(x["kimlik_tr"], "appearance and identity") if x["kimlik_tr"] else ""
    if g.kiyafet_tr is not None and g.kiyafet_tr.strip() != x.get("kiyafet_tr"):
        x["kiyafet_tr"] = g.kiyafet_tr.strip()
        x["kiyafet"] = _cevir(x["kiyafet_tr"], "signature outfit") if x["kiyafet_tr"] else ""
    if g.cinsiyet in ("erkek", "kadın"):
        x["cinsiyet"] = g.cinsiyet
    if g.ses_id is not None:
        if g.ses_id and g.ses_id not in {s["id"] for s in SESLER}:
            raise HTTPException(400, "Bu ses listede yok.")
        if g.ses_id != x.get("ses_id"):
            x.pop("ses_ornegi", None)   # ses değişti: eski örnek artık bu sesin değil
        x["ses_id"] = g.ses_id or None
    if g.stil in {s["id"] for s in KIT_STILLER}:
        x["stil"] = g.stil
    if g.sil_varyant:
        x["varyantlar"] = [v for v in x.get("varyantlar") or [] if v.get("ad") != g.sil_varyant]
    k["kit"] = x
    S._karakter_yaz(k)
    return k


@router.post("/api/karakterler/{kid}/ses-ornegi")
def ses_ornegi(kid: str):
    """Seçili sesle kısa Türkçe örnek (ElevenLabs kredisi ≈ 90 karakter; dolar harcamaz). Seedance'e tını referansı olur."""
    import elevenlabs as el
    k = S._karakter_oku(kid)
    x = kit(k)
    if not x.get("ses_id"):
        raise HTTPException(400, "Önce bir ses seç.")
    if not fk.SAHTE and not el.var_mi():
        raise HTTPException(400, "ElevenLabs anahtarı yok.")
    try:
        y = el.seslendir(SES_ORNEK_METNI, x["ses_id"], "eleven_multilingual_v2", S.KARAKTER / kid)
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    x["ses_ornegi"] = f"/veri/karakterler/{kid}/{y.name}"
    x["ses_ornegi_ses"] = x["ses_id"]
    k["kit"] = x
    S._karakter_yaz(k)
    return k


class SayfaIstek(BaseModel):
    kalite: str = "ucretsiz"
    varyant: str | None = None      # kıyafet varyantı adı (ör. "Düğün")
    kiyafet_tr: str | None = None   # varyantın kıyafeti (Türkçe)


@router.post("/api/karakterler/{kid}/sayfa-teklif")
def karakter_sayfasi_teklif(kid: str, i: SayfaIstek):
    k = S._karakter_oku(kid)
    if not k["gorseller"]:
        raise HTTPException(400, "Önce bu kişiye bir fotoğraf ekle.")
    x = kit(k)
    kiyafet = x.get("kiyafet") or "the outfit from the photos"
    if i.varyant:
        if not (i.kiyafet_tr or "").strip():
            raise HTTPException(400, "Varyantın kıyafetini yaz.")
        kiyafet = _cevir(i.kiyafet_tr.strip(), "outfit")
    kim = x.get("kimlik") or k.get("tanim") or "the person in the reference photos"
    gorseller = list(k["gorseller"][:3])
    if i.varyant and x.get("sayfa"):
        gorseller.append(x["sayfa"])   # aile benzerliği / varyant: ana sayfa yüzü taşır
    prompt = ("Images 1-{n}: identity photos of the SAME single person (face, hair, skin tone, build).".format(n=len(k['gorseller'][:3]))
              + (f" Image {len(gorseller)}: this person's main character sheet — keep the face identical, only the outfit changes."
                 if i.varyant and x.get("sayfa") else "")
              + "\n" + KARAKTER_SAYFASI.format(kim=kim, kiyafet=kiyafet, stil=_stil_ek(x.get("stil"))))
    adimlar = [_cizim_adimi(i.kalite, prompt, gorseller, "16:9", f"{k['ad']} karakter sayfası"),
               _kaydet_adimi({"tur": "karakter", "id": kid, "varyant": i.varyant, "kiyafet": i.kiyafet_tr})]
    return S.zincir_teklif(f"Karakter sayfası: {k['ad']}" + (f" · {i.varyant}" if i.varyant else ""), adimlar,
                           {"basit": True, "varlik": kid})


# ---------------- eşya / mekân / stil varlıkları ----------------
def _varlik_yolu(vid):
    if not _VID.match(vid or ""):
        raise HTTPException(400, "Geçersiz varlık.")
    return VARLIK / f"{vid}.json"


def _varlik_oku(vid):
    y = _varlik_yolu(vid)
    if not y.exists():
        raise HTTPException(404, "Varlık bulunamadı.")
    return json.loads(y.read_text())


def _varlik_yaz(v):
    _varlik_yolu(v["id"]).write_text(json.dumps(v, ensure_ascii=False, indent=1))


def _vslug(ad, tur):
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = (tur[:2] + "-" + re.sub(r"[^a-z0-9]+", "-", (ad or "").translate(tr).lower()).strip("-"))[:32].strip("-") or tur
    aday, n = s, 2
    while (VARLIK / f"{aday}.json").exists():
        aday, n = f"{s}-{n}", n + 1
    return aday


def varliklar(tur=None):
    liste = []
    for y in sorted(VARLIK.glob("*.json")):
        try:
            v = json.loads(y.read_text())
        except Exception:
            continue
        if tur is None or v.get("tur") == tur:
            liste.append(v)
    return liste


class VarlikIstek(BaseModel):
    tur: str            # esya | mekan | stil
    ad: str
    tarif: str = ""     # Türkçe
    tarif_en: str | None = None


@router.get("/api/varliklar")
def varlik_listesi(tur: str | None = None):
    return varliklar(tur)


@router.post("/api/varliklar")
def varlik_olustur(i: VarlikIstek):
    if i.tur not in ("esya", "mekan", "stil"):
        raise HTTPException(400, "Tür esya, mekan ya da stil olmalı.")
    if not i.ad.strip():
        raise HTTPException(400, "Bir ad yaz.")
    en = i.tarif_en or (_cevir(i.tarif, "prop" if i.tur == "esya" else "location" if i.tur == "mekan" else "scene")
                        if i.tarif.strip() else "")
    v = {"id": _vslug(i.ad, i.tur), "tur": i.tur, "ad": i.ad.strip()[:60], "tarif": i.tarif.strip()[:500], "tarif_en": en[:500],
         "sayfa": None, "olusturma": S._simdi()}
    _varlik_yaz(v)
    return v


@router.patch("/api/varliklar/{vid}")
def varlik_guncelle(vid: str, govde: dict):
    v = _varlik_oku(vid)
    if "ad" in govde and str(govde["ad"]).strip():
        v["ad"] = str(govde["ad"]).strip()[:60]
    if "tarif" in govde and str(govde["tarif"]).strip() != v.get("tarif"):
        v["tarif"] = str(govde["tarif"]).strip()[:500]
        v["tarif_en"] = _cevir(v["tarif"], "prop" if v["tur"] == "esya" else "location") if v["tarif"] else ""
    if "sec" in govde:   # stil testi: seçilen görsel stil referansı olur
        sec = next((s for s in v.get("secenekler") or [] if s["yol"] == govde["sec"]), None)
        if not sec:
            raise HTTPException(400, "Bu seçenek yok.")
        v["sayfa"], v["secilen_stil"] = sec["yol"], sec["stil"]
    _varlik_yaz(v)
    return v


@router.delete("/api/varliklar/{vid}")
def varlik_sil(vid: str):
    y = _varlik_yolu(vid)
    if y.exists():
        y.unlink()
    return {"ok": True}


class VarlikSayfaIstek(BaseModel):
    kalite: str = "ucretsiz"
    stil: str | None = None      # film stili (BS.STILLER id) — mekân/eşya o stilde çizilir


@router.post("/api/varliklar/{vid}/sayfa-teklif")
def varlik_sayfasi_teklif(vid: str, i: VarlikSayfaIstek):
    v = _varlik_oku(vid)
    if v["tur"] not in ("esya", "mekan"):
        raise HTTPException(400, "Sayfa yalnız eşya ve mekân için çizilir; stil için stil testini kullan.")
    tarif = v.get("tarif_en") or v.get("tarif") or v["ad"]
    st = next((s for s in BS.STILLER if s["id"] == i.stil), None)
    stil = ("Style: " + st["ek"] + ".") if st else "Style: photorealistic live-action film look."
    prompt = (ESYA_SAYFASI if v["tur"] == "esya" else MEKAN_KARTI).format(tarif=tarif, stil=stil)
    adimlar = [_cizim_adimi(i.kalite, prompt, [], "16:9", f"{v['ad']} {'eşya sayfası' if v['tur'] == 'esya' else 'mekân kartı'}"),
               _kaydet_adimi({"tur": v["tur"], "id": vid})]
    return S.zincir_teklif(f"{'Eşya' if v['tur'] == 'esya' else 'Mekân'}: {v['ad']}", adimlar, {"basit": True, "varlik": vid})


class StilTestiIstek(BaseModel):
    sahne: str                     # Türkçe ya da İngilizce kısa sahne
    stiller: list[str] = ["gercek", "sinema", "animasyon", "anime"]
    kalite: str = "ucretsiz"
    karakterler: list[str] = []
    ad: str = "Stil testi"


@router.post("/api/varlik/stil-testi-teklif")
def stil_testi_teklif(i: StilTestiIstek):
    """Aynı sahne 4 stilde; kullanıcı birini seçer → stil referansı (her kareye/videoya eklenir)."""
    stiller = [s for s in i.stiller if any(x["id"] == s for x in BS.STILLER)][:4]
    if len(stiller) < 2:
        raise HTTPException(400, "En az iki stil seç.")
    if len(i.sahne.strip()) < 5:
        raise HTTPException(400, "Test sahnesini birkaç kelimeyle anlat.")
    v = varlik_olustur(VarlikIstek(tur="stil", ad=i.ad, tarif=i.sahne))
    import yaratici as Y
    urller, ref = Y.referanslar(i.karakterler, [], bas=0, foto_siniri=2)
    adimlar = []
    for s in stiller:
        st = next(x for x in BS.STILLER if x["id"] == s)
        prompt = ((ref + "\n") if urller else "") + STIL_TESTI.format(sahne=v["tarif_en"] or i.sahne, stil="Style: " + st["ek"])
        adimlar.append(_cizim_adimi(i.kalite, prompt, urller, "16:9", f"Stil: {st['ad']}"))
    adimlar.append({"tur": "yerel", "islem": "stil_topla", "ad": "Seçenekleri topla (ücretsiz)", "varlik": v["id"], "stiller": stiller})
    t = S.zincir_teklif(f"Stil testi: {i.ad}"[:70], adimlar, {"basit": True, "varlik": v["id"]})
    return {**t, "varlik": v}


# ---------------- filmde kullanım ----------------
def film_referanslari(karakterler, esyalar=(), mekan=None, stil=None, varyantlar=None, en_fazla=9):
    """Seedance/kare için referans görsel listesi + açıklama satırları. Kişi: sayfa varsa sayfa (+1 kimlik fotoğrafı),
    yoksa fotoğraflar. varyantlar: {kid: varyant adı}. Dönüş: (urller, satirlar, etiket→görsel no)."""
    urller, satirlar = [], []

    def ekle(yol, satir):
        if yol and len(urller) < en_fazla:
            urller.append(yol)
            satirlar.append(f"@Image{len(urller)}: " + satir)
            return True
        return False
    for kid in karakterler or []:
        try:
            k = S._karakter_oku(kid)
        except HTTPException:
            continue
        et = "@" + S.etiket_adi(k["ad"])
        var = (varyantlar or {}).get(kid)
        sayfa = sayfa_yolu(k, var)
        not_ = kit_metni(k)
        if sayfa:
            ekle(sayfa, f"character sheet of {et} — left: outfit front (neck down), middle: outfit back, right: face close-up. "
                        f"It is ONE person; in the film {et} always appears as one complete person WITH head and face"
                        + (f" ({not_})" if not_ else "") + (f"; outfit variant: {var}" if var else "") + ".")
            if k["gorseller"]:
                ekle(k["gorseller"][0], f"identity photo of {et} (face likeness only).")
        else:
            for n, g in enumerate(k["gorseller"][:2]):   # kimlik notu yalnız ilk fotoğrafta (tekrar istemi şişirir)
                ekle(g, f"identity photo of {et}" + (f" ({not_})" if not_ and n == 0 else "") + " — face likeness only.")
    for vid in esyalar or []:
        try:
            v = _varlik_oku(vid)
        except HTTPException:
            continue
        if v.get("sayfa"):
            ekle(v["sayfa"], f"prop sheet of the {v.get('tarif_en') or v['ad']} — the SAME object every time it appears.")
    if mekan:
        try:
            v = _varlik_oku(mekan)
            if v.get("sayfa"):
                ekle(v["sayfa"], f"empty location card of {v.get('tarif_en') or v['ad']} — set layout, light sources and details.")
        except HTTPException:
            pass
    if stil:
        try:
            v = _varlik_oku(stil)
            if v.get("sayfa"):
                ekle(v["sayfa"], "STYLE reference only (look, colour, texture, rendering) — not content.")
        except HTTPException:
            pass
    return urller, satirlar


@router.post("/api/varlik/referans-onizleme")
def referans_onizleme(govde: dict):
    """Seedance'e hangi görsellerin hangi sırayla gideceğini gösterir (ücretsiz)."""
    urller, satirlar = film_referanslari(govde.get("karakterler") or [], govde.get("esyalar") or [], govde.get("mekan"),
                                         govde.get("stil"), govde.get("varyantlar") or {})
    return {"urller": urller, "satirlar": satirlar}
