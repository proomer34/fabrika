"""🎞️ Hikâyemi film yap: kullanıcının uzun hikâyesini sahne sahne çekim planına böler (abonelik, ücretsiz),
her sahnenin ilk karesini çizer (ChatGPT planı ücretsiz ya da fal), sonra her kareyi kısa videoya çevirip
hepsini tek filmde birleştirir. Amaç: kullanıcının aklındaki şeyin modele BİREBİR gitmesi ve parayı
harcamadan önce ne çıkacağını görmesi."""
import json
import random
import re
import subprocess
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import basit as BS
import codex
import fal_katman as fk
import sunucu as S

router = APIRouter()

KAMERALAR = [k["id"] for k in json.loads((S.TARIF / "kamera.json").read_text())]

PLAN_TALIMATI = """You are a film director's assistant. A non-expert describes, in Turkish, a short film they imagine.
Split it into SHOTS that a text/image-to-video model can produce: each shot is ONE clear moment of 5 or 8 seconds.

Rules:
- Keep EVERY concrete detail the person gave (places, landmarks, time of day, vehicle type/colour, who does what, in which
  order). Do not drop, soften or replace story beats. Add only what is visually necessary (positions, expressions, motion).
- Physically plausible and continuous: same people, same clothes, same place and light across shots unless the story moves.
- SPATIAL CONTINUITY (most important): first fix ONE set layout in "mekan" — where the camera looks, what is on the left,
  right and in the background (landmarks, street, café front), and from which side things arrive (e.g. "the van arrives
  from the RIGHT along the street between the café tables and the river"). Keep the camera on the same side of the action
  in every shot (180-degree rule): left stays left, right stays right, the background landmark stays in the same direction.
- Every shot has "yerlesim": English, where EVERY visible person/vehicle/key prop is in THIS first frame, relative to the
  camera (left/right/centre, foreground/midground/background, facing which way, distance to each other). A position may
  only change if a previous shot's "hareket" moved it there (people who approached from the right are now in front-right
  of the couple, never suddenly behind them). Write "kare" consistent with "yerlesim".
- DIRECTION (video models turn people around when the start pose and the motion disagree): describe every direction
  ONLY relative to the camera — "toward the camera", "away from the camera", "toward screen-left", "toward screen-right".
  Never mix two directions ("left and toward the tower"). In "kare" state which way each moving person FACES and in
  "hareket" make them move exactly that way — the motion must continue the pose of the first frame; nobody turns around
  unless the story says so. A chase keeps ONE screen direction across all its shots (e.g. everyone always runs toward
  screen-left).
- Keep each shot's action simple enough for a video model: at most two people doing big movements, one clear beat
  (a fight becomes several shots: one kick, one man falls). No complex choreography inside one shot.
- DIALOGUE makes the film feel alive: add short, natural spoken lines in everyday Turkish where a real person would
  speak (a laugh line at the café, a shout "Çantam!", "Dur!", a breathless "Kahramanım!" at the end, a phone call). Lines
  the person wrote must be used word for word. At most ONE line per shot, 1–7 words, and a shot with a line keeps the
  speaker's face clearly visible to the camera, mouth not covered, not too small in frame (medium shot or closer).
  "replik": {{"kim": "@Name or character name", "metin": "Turkish line", "ton": "English delivery (excited, breathless,
  whispering…)", "zaman": seconds into the shot when it starts (0.3–2.5), "ekranda": true if the speaker's face is on
  screen while speaking}}. Omit "replik" (null) when nobody speaks.
- "efekt": English description of the background sound of the shot (ambience + the key sound effect, e.g. "café chatter,
  clinking cups, then tires screeching"). "muzik" (plan level): English prompt for a short instrumental film score that
  fits the whole story (mood changes in order).
- 3 to 8 shots. Prefer 5 s; use 8 s only for a longer single action or a camera move that follows something to a new place.
- ONE main action per shot, and it starts within the first second (no idle lead-in). Impact moments name their physical
  effects (dust, splashing coffee, shattering cup, sparks) and a short camera shake.
- State the light/time of day explicitly in every "kare" (e.g. "golden sunset backlight"); it only changes when the story moves on.
- Camera: default to a slow, smooth push-in or tracking; use fast moves (crash-zoom, handheld) only at the dramatic beat.
- Characters: the person's saved people are given as @Name tags (use those tags exactly). Other people the story mentions
  (girlfriend, villains, police…) become characters with a short consistent English appearance ("blonde woman, late 20s,
  cream trench coat"). Repeat that appearance in every shot they appear in.
- "kare": English description of the FIRST FRAME of the shot as a still photo (who is where, pose, setting, light). It must
  be self-contained: every image is drawn separately, so always restate location, time of day and each visible character's
  appearance. No camera jargon beyond framing (wide / medium / close-up).
- "hareket": English description of what MOVES during the shot (actions in order, speed). Spoken lines in double quotes in
  the language the person wants (default Turkish).
- "ozet": the same shot in simple everyday Turkish for the user to check (one or two sentences, no English).
- "kamera": one of {kameralar}.
- If something cannot be shown (inner thoughts, off-screen events), turn it into a visible action or leave it out and say so
  in "notlar".
Return ONLY JSON:
{{"baslik": "short Turkish title",
  "mekan": "English fixed set layout and camera axis (left / right / background / arrival directions)",
  "muzik": "English instrumental score prompt",
  "oyuncular": [{{"ad": "Turkish name/role", "etiket": "@Name or null", "gorunus": "English appearance or empty for saved people",
                  "tarif": "same appearance in simple Turkish, empty for saved people", "cinsiyet": "erkek|kadın"}}],
  "sahneler": [{{"ozet": "...", "yerlesim": "...", "kare": "...", "hareket": "...", "kamera": "...", "sure": 5,
                 "replik": null, "efekt": "..."}}],
  "notlar": ["Turkish note about anything simplified"]}}"""

SAHNE_TALIMATI = """The user edited ONE shot of a film plan in Turkish. Rewrite that shot's English fields to match the new
Turkish text exactly, keeping continuity with the film context (same characters' appearance, place, light, the fixed set
layout "mekan" and where everyone stood at the end of the previous shot).
Directions only relative to the camera; the motion continues the first frame's pose. Keep the shot's spoken line
("replik") as it is unless the edit changes it.
Return ONLY JSON: {"yerlesim": "...", "kare": "...", "hareket": "...", "kamera": "one of the given ids", "sure": 5 or 8,
"efekt": "...", "replik": {"kim": "...", "metin": "...", "ton": "...", "zaman": 0.6, "ekranda": true} or null}"""


class PlanIstek(BaseModel):
    metin: str
    karakterler: list[str] = []
    stil: str | None = None
    motor: str = "klasik"          # klasik (5–8 sn tek çekimler) | sekans (Seedance 2.5, 4–30 sn çok çekimli parçalar)
    dizi: str | None = None        # dizi hafızası: önceki bölümler, kayıtlı mekân/eşya/ses
    senaryo: dict | None = None    # Stüdyo: senaryo.py çıktısı; varsa STORY BIBLE planlayıcıya gider


class OyuncuIstek(BaseModel):
    tarif: str


@router.post("/api/hikaye/oyuncu")
def oyuncu_cevir(i: OyuncuIstek):
    """Kullanıcı bir oyuncunun görünüşünü Türkçe yazdı → İngilizce görünüş (ücretsiz)."""
    metin = _sor("Translate this Turkish description of a film character's appearance into a short English appearance phrase "
                 "(age, hair, clothes). Return only the phrase.", i.tarif, model="haiku", sahte=lambda: i.tarif + " (sahte)")
    return {"gorunus": metin.strip().strip('"').splitlines()[0][:200]}


class SahneIstek(BaseModel):
    sahne: dict
    plan: dict


class KareIstek(BaseModel):
    plan: dict
    karakterler: list[str] = []
    oran: str = "9:16"
    stil: str | None = None
    kalite: str = "ucretsiz"      # ucretsiz (ChatGPT) | hizli | dengeli
    sadece: int | None = None      # yalnız bu sahneyi yeniden çiz (0'dan)
    ilk_kare: str | None = None    # tutarlılık referansı (1. sahnenin seçilmiş karesi)
    onceki_kare: str | None = None  # tek sahne yeniden çizilirken bir önceki sahnenin karesi
    baslangic: int | None = None    # bu sahneden sona kadar yeniden çiz (öncekiler kalır; ilk_kare/onceki_kare onlardan)
    yuz_duzelt: str | None = None   # sadece ile: bu karenin yalnız kayıtlı kişilerinin yüzünü/kıyafetini düzelt
    proje: str | None = None       # kayıtlı hikâye projesi: biten kareler kendiliğinden ona işlenir
    oz_denetim: bool | None = None  # her kare çizilince abonelikle denetle, kusurluysa en çok 2 kez yeniden çiz (sekansta açık)


class FilmIstek(BaseModel):
    plan: dict
    kareler: list[str]             # her sahnenin seçilmiş ilk karesi
    oran: str = "9:16"
    kalite: str = "dengeli"        # hizli | dengeli | eniyi (sekansta ayrıca: taslak = 480p, sonra 1080p'ye yükseltilebilir)
    ses: bool = True
    proje: str | None = None
    karakterler: list[str] = []    # sekans: kayıtlı kişiler (sayfa, ses örneği, sabit ses)
    ses_yolu: str = "b"            # sekans: a = Seedance kendi Türkçesi (ses örneği tını referansı) | b = ElevenLabs + LipSync
    altyazi: bool = True
    rotus: bool = True
    muzik: bool = True


def _json_ayikla(metin):
    m = re.search(r"\{.*\}", metin or "", re.S)
    if not m:
        raise HTTPException(502, "Yapay zekâ planı okunamadı; tekrar dene.")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        raise HTTPException(502, "Yapay zekâ planı yarım döndü; tekrar dene.")


def _etiketler(karakterler):
    sonuc = []
    for kid in karakterler or []:
        try:
            k = S._karakter_oku(kid)
            sonuc.append((kid, "@" + S.etiket_adi(k["ad"]), k.get("tanim") or ""))
        except HTTPException:
            pass
    return sonuc


def _sahte_plan(metin, etiketler):
    """Sahte mod: cümlelere bölerek tutarlı bir plan (test için)."""
    parcalar = [p.strip() for p in re.split(r"[.!?]|\bsonra\b|\bardından\b|\bve sonra\b", metin) if len(p.strip()) > 3][:6] or [metin]
    kim = etiketler[0][1] if etiketler else "a young man"
    return {"baslik": "Sahte film", "oyuncular": [{"ad": e[1][1:], "etiket": e[1], "gorunus": ""} for e in etiketler],
            "sahneler": [{"ozet": p, "kare": f"{kim} — {p} (sahte kare)", "hareket": f"{p} (sahte hareket)",
                          "kamera": random.choice(KAMERALAR[1:4]), "sure": 5} for p in parcalar],
            "notlar": []}


def _replik(r):
    if not isinstance(r, dict) or not str(r.get("metin") or "").strip():
        return None
    try:
        zaman = max(0.0, min(4.0, float(r.get("zaman") or 0.6)))
    except (TypeError, ValueError):
        zaman = 0.6
    return {"kim": str(r.get("kim") or "").strip(), "metin": str(r["metin"]).strip()[:120], "ton": str(r.get("ton") or "").strip(),
            "zaman": zaman, "ekranda": bool(r.get("ekranda", True))}


def _duzelt(plan):
    sahneler = []
    for s in plan.get("sahneler") or []:
        if not isinstance(s, dict) or not (s.get("kare") or s.get("ozet")):
            continue
        sure = 8 if str(s.get("sure")) == "8" else 5
        kamera = s.get("kamera") if s.get("kamera") in KAMERALAR else "yok"
        sahneler.append({"id": s.get("id") or uuid.uuid4().hex[:6], "ozet": str(s.get("ozet") or "").strip(),
                         "kare": str(s.get("kare") or "").strip(), "hareket": str(s.get("hareket") or "").strip(),
                         "yerlesim": str(s.get("yerlesim") or "").strip(), "efekt": str(s.get("efekt") or "").strip(),
                         "replik": _replik(s.get("replik")),
                         "kamera": kamera, "sure": sure})
    if not sahneler:
        raise HTTPException(502, "Plan boş döndü; hikâyeyi biraz daha açık yazıp tekrar dene.")
    return {"baslik": str(plan.get("baslik") or "Filmim")[:60], "mekan": str(plan.get("mekan") or "").strip(),
            "muzik": str(plan.get("muzik") or "").strip(),
            "oyuncular": plan.get("oyuncular") or [],
            "sahneler": sahneler[:8], "notlar": [str(n) for n in (plan.get("notlar") or [])][:5]}


def _senaryo_metni(senaryo):
    """senaryo.py (Paket A) varsa onun STORY BIBLE bloğu; yoksa ya da hata verirse sessizce boş."""
    if not senaryo:
        return ""
    try:
        import senaryo as SN
        metin = SN.plana_metin(senaryo) if hasattr(SN, "plana_metin") else ""
    except Exception:
        return ""
    return ("\n" + str(metin).strip() + "\n") + _butce_satiri(senaryo) if metin else _butce_satiri(senaryo)


def senaryo_butcesi(senaryo):
    """(süre, parça sayısı, parça süresi, toplam çekim bütçesi, olay sayısı) ya da None."""
    import film
    try:
        sure = float((senaryo or {}).get("sure"))
    except (TypeError, ValueError, AttributeError):
        return None
    if sure <= 0:
        return None
    parca = 1 if sure <= 15 else max(2, round(sure / 12))
    ps = sure / parca
    return sure, parca, ps, film.cekim_butcesi(ps) * parca, len((senaryo or {}).get("olaylar") or [])


def _butce_satiri(senaryo):
    """Toplam süreden parça/çekim bütçesi: planlayıcı sığmayanı baştan atsın (11 Ara: 20 sn → 15 çekim, 1 sn'lik)."""
    import film
    b = senaryo_butcesi(senaryo)
    if not b:
        return ""
    sure, parca, ps, toplam, olay = b
    return (f"TIME BUDGET: the film is {sure:g} s -> {parca} part(s) of about {ps:g} s; each part at most "
            f"{film.cekim_butcesi(ps)} shots (= at most {film.cekim_butcesi(ps)} visible actions, every shot >= 2 s). "
            f"Total shots in the film at most {toplam}" + (f" for {olay} story events: every event gets at least one shot "
                                                         f"(\"olay\" field), never drop an event" if olay else "")
            + ". Keep the actions that carry the story events, drop decoration.\n")


def _sor(sistem, kullanici, sahte, model="sonnet"):
    import abonelik
    if abonelik.kaynak() != "abonelik":
        raise HTTPException(400, "Hikâye planı için Ayarlar'da 'Aboneliğimden' seçili olmalı (ücretsiz).")
    sec = abonelik.secim()
    r = abonelik.sor(sistem, [{"rol": "user", "metin": kullanici, "gorseller": []}], sec["saglayici"],
                     model if sec["saglayici"] == "claude" else sec["model"], sahte=sahte, zaman=300)
    return r["metin"]


@router.post("/api/hikaye/plan")
def plan(i: PlanIstek):
    """Hikâye → sahne sahne çekim planı (abonelik, ücretsiz). Kullanıcı Türkçe özetleri görür ve düzeltir."""
    if len(i.metin.strip()) < 10:
        raise HTTPException(400, "Hikâyeni birkaç cümleyle anlat.")
    et = _etiketler(i.karakterler)
    stil = next((s for s in BS.STILLER if s["id"] == i.stil), None)
    kullanici = (f"STORY (Turkish): {i.metin.strip()}\n"
                 + (f"SAVED PEOPLE: {', '.join(f'{e[1]} ({e[2]})' if e[2] else e[1] for e in et)}\n" if et else "")
                 + (f"VISUAL STYLE: {stil['ek']}\n" if stil else ""))
    if i.motor == "sekans":
        import film
        import dizi
        kullanici += dizi.baglam(i.dizi) if i.dizi else ""
        b = senaryo_butcesi(i.senaryo)
        if b and b[4] > b[3]:
            raise HTTPException(400, f"Senaryoda {b[4]} olay var ama {b[0]:g} saniyeye en çok {b[3]} çekim sığıyor (her çekim en az "
                                     f"2 saniye). Süreyi uzat ya da senaryoyu sadeleştir; hiçbir olayı sessizce atmıyorum.")
        kullanici += _senaryo_metni(i.senaryo)
        metin = _sor(film.SEKANS_TALIMATI.format(kameralar=", ".join(film.INSAN_KAMERASI)), kullanici,
                     sahte=lambda: json.dumps(film.sahte_sekans(i.metin, et, i.senaryo), ensure_ascii=False))
        p = film.sekans_duzelt(_json_ayikla(metin))
        if i.dizi:
            p = dizi.plana_isle(i.dizi, p)
        return p
    metin = _sor(PLAN_TALIMATI.format(kameralar=", ".join(KAMERALAR)), kullanici,
                 sahte=lambda: json.dumps(_sahte_plan(i.metin, et), ensure_ascii=False))
    return _duzelt(_json_ayikla(metin))


SEKANS_SAHNE_TALIMATI = """The user edited ONE part of a multi-shot film plan in Turkish. Rewrite that part's English fields to
match the new Turkish text exactly, keeping continuity with the film context (same characters, places, props, light,
staging) and the plan rules: shots with timestamps covering the whole duration, at most one Turkish line per shot,
listener reactions, human camera moves, no words like perfect/8k/masterpiece.
If the part has a WORLD BOOK (its shots have "degisim", the places have "noktalar"): keep it - every shot gets "degisim"
(what is different at the END of the shot: "yer" = spot id, "durus", "hal", "elinde" = full new list, "girer"/"cikar";
[] if nothing changes) saying exactly what the new text shows; keep "dunya" if the part has one; never write "durum".
Return ONLY JSON: {"kare": "...", "yerlesim": "...", "sure": 12, "cekimler": [{"bas": 0, "son": 3, "kadraj": "...",
"kamera": "...", "aksiyon": "...", "replik": {"kim": "...", "metin": "...", "ton": "..."} or null, "tepki": "...",
"degisim": [...] (world book only)}], "ses": {"yakin": "...", "orta": "...", "uzak": "..."}, "merak": "Turkish"}"""


def _sekans_sahne_guncelle(i):
    import film
    baglam = {k: i.plan.get(k) for k in ("baslik", "oyuncular", "mekanlar", "esyalar")}
    baglam["parcalar"] = [{"ozet": s.get("ozet"), "kare": s.get("kare"), "mekan": s.get("mekan")} for s in i.plan.get("sahneler", [])]
    kullanici = (f"FILM CONTEXT: {json.dumps(baglam, ensure_ascii=False)}\nTHIS PART NOW: {json.dumps(i.sahne, ensure_ascii=False)}\n"
                 f"EDITED PART (Turkish): {i.sahne.get('ozet', '')}")
    metin = _sor(SEKANS_SAHNE_TALIMATI, kullanici, model="sonnet",
                 sahte=lambda: json.dumps({"kare": i.sahne.get("ozet", "") + " (sahte)", "sure": i.sahne.get("sure", 12),
                                           "cekimler": [{"bas": 0, "son": 5, "kadraj": "medium", "kamera": "handheld follow",
                                                         "aksiyon": i.sahne.get("ozet", "") + " (sahte)", "replik": None, "tepki": ""}]}))
    yeni = _json_ayikla(metin)
    tek = film.sekans_duzelt({"sahneler": [{**i.sahne, **{k: v for k, v in yeni.items() if v}}]})["sahneler"][0]
    tek["id"] = i.sahne.get("id") or tek["id"]
    tek["devam"] = bool(i.sahne.get("devam"))
    return tek


@router.post("/api/hikaye/sahne")
def sahne_guncelle(i: SahneIstek):
    """Kullanıcı bir sahnenin Türkçe özetini değiştirdi → İngilizce kare/hareket yeniden yazılır (ücretsiz)."""
    if i.plan.get("motor") == "sekans":
        return _sekans_sahne_guncelle(i)
    baglam = {"baslik": i.plan.get("baslik"), "mekan": i.plan.get("mekan"), "oyuncular": i.plan.get("oyuncular"),
              "sahneler": [{"ozet": s.get("ozet"), "yerlesim": s.get("yerlesim"), "kare": s.get("kare"), "hareket": s.get("hareket")}
                           for s in i.plan.get("sahneler", [])]}
    kullanici = (f"FILM CONTEXT: {json.dumps(baglam, ensure_ascii=False)}\nCAMERA IDS: {', '.join(KAMERALAR)}\n"
                 f"EDITED SHOT (Turkish): {i.sahne.get('ozet', '')}")
    metin = _sor(SAHNE_TALIMATI, kullanici, model="haiku",
                 sahte=lambda: json.dumps({"kare": i.sahne.get("ozet", "") + " (sahte)", "hareket": i.sahne.get("ozet", ""),
                                           "kamera": i.sahne.get("kamera", "yok"), "sure": i.sahne.get("sure", 5)}))
    yeni = _json_ayikla(metin)
    s = dict(i.sahne)
    s.update({k: yeni[k] for k in ("kare", "hareket", "yerlesim", "efekt") if yeni.get(k)})
    if "replik" in yeni:
        s["replik"] = _replik(yeni["replik"])
    if yeni.get("kamera") in KAMERALAR:
        s["kamera"] = yeni["kamera"]
    return s


# ---------------- 1) İlk kareler ----------------
KARE_MODEL = {"hizli": ("fal-ai/nano-banana/edit", "fal-ai/nano-banana"), "dengeli": ("fal-ai/nano-banana-2/edit", "fal-ai/nano-banana-2")}


def _oyuncu_metni(plan):
    satir = [f"{o.get('ad')}: {o.get('gorunus')}" for o in plan.get("oyuncular") or [] if o.get("gorunus")]
    return ("Recurring characters (keep identical in every shot): " + "; ".join(satir) + ".") if satir else ""


def _kare_prompt(plan, s, stil, ref_metni, ilk_ref_no, onceki_ref_no=None):
    parca = [ref_metni] if ref_metni else []
    if ilk_ref_no:
        parca.append(f"Image {ilk_ref_no}: an earlier shot of this SAME film — keep exactly the same people (faces, hair, "
                     "clothes), the same place and the same light; only the moment and framing change.")
    if onceki_ref_no:
        parca.append(f"Image {onceki_ref_no}: the shot RIGHT BEFORE this one. Continue from it: the camera stays on the same "
                     "side, landmarks stay in the same direction, and every person, vehicle and prop stays where it was "
                     "unless the description below says it moved.")
    if plan.get("mekan"):
        parca.append("Fixed set layout (identical in every shot): " + plan["mekan"])
    parca.append("A single cinematic film still, the first frame of a shot: " + film_kare(s))
    if s.get("yerlesim"):
        parca.append("Positions in this frame: " + s["yerlesim"])
    parca.append("Show ONLY the people this description mentions; nobody else is in the scene yet.")
    if stil:
        parca.append("Style: " + stil["ek"])
    parca.append("No text, no captions, no split screen, no collage.")
    return "\n".join(parca)


YUZ_KILIDI = ("Image {taslak}: a DRAFT film frame. Keep its composition, camera angle, poses, places, props, background and "
              "light EXACTLY. Only fix the saved people: redraw {kimler} so each one's face, hair, headscarf, skin tone, "
              "build and clothing match their identity photos above as closely as possible (clothing: follow the shot "
              "description if it names clothes, otherwise their photos). Same expressions and gaze direction as in the draft. "
              "Everyone else stays unchanged.")


def _kare_adimi(i, prompt, gorseller, ad, sahne_k, sahne_id):
    if i.kalite == "ucretsiz":
        a = codex.adim(prompt, i.oran, gorseller, 1)
        a.update({"islem": "hikaye_kare", "ad": ad + " · ChatGPT planı (ücretsiz)"})
    else:
        duzenle, yazi = KARE_MODEL.get(i.kalite, KARE_MODEL["hizli"])
        ep = duzenle if gorseller else yazi
        g = BS.girdi_uydur(ep, BS.BasitIstek(tur="resim", ne="x", oran=i.oran, adet=1), prompt)
        if gorseller:
            g["image_urls"] = gorseller
        a = {"tur": "fal", "endpoint": ep, "girdi": g, "ad_ek": ad}
    a["sahne"] = sahne_k
    a["sahne_id"] = sahne_id
    return a


def film_kare(s):
    """İlk kare tarifi; plan 'kare' yazmadıysa güvenli varsayılan (500 olmasın): durum (dünya defterinde koddan) + ilk çekim."""
    import film
    return film.kare_metni(s)


def _yuz_kilidi_adimi(i, s, k, et, urller, ref_metni, taslak):
    gorunen = [e[1] for e in et if e[1] in (s.get("kare") or "")] or [e[1] for e in et]
    kilit = (ref_metni + "\n" + YUZ_KILIDI.format(taslak=len(urller) + 1, kimler=", ".join(gorunen))
             + "\nShot description: " + film_kare(s) + "\nNo text, no captions, no split screen, no collage.")
    return _kare_adimi(i, kilit, list(urller) + [taslak], f"Sahne {k + 1} yüz kilidi", k, s.get("id"))


def _parca_refleri(i, s, et, urller, ref_metni):
    """Sekans planında her parça kendi referanslarını alır: karakter sayfası, mekân kartı, eşya sayfası, stil."""
    if i.plan.get("motor") != "sekans":
        return urller, ref_metni
    import film
    import varlik as V
    kidler, esyalar, mekan, stil, varyant = film.parca_referanslari(i.plan, s, i.karakterler)
    u, satir = V.film_referanslari(kidler or [e[0] for e in et], esyalar, mekan, stil, varyant, en_fazla=6)
    if not u:
        return urller, ref_metni
    return u, ("REFERENCES (in order)\n" + "\n".join(re.sub(r"^@Image(\d+)", r"Image \1", x) for x in satir)
               + "\nCharacter sheets show neck-down outfit panels: in the frame every person is ONE complete person with head and face.")


def _denetim_adimlari(i, adimlar, kare_no, s, k):
    """Kendini denetleyen kare: denetle → (gerekirse) yeniden çiz → denetle → (gerekirse) yeniden çiz → seç.
    En çok 2 otomatik yeniden çizim; denetimden geçerse yeniden çizim adımları atlanır ve ücret sayılmaz."""
    ilk = adimlar[kare_no]
    tarif = s.get("kare") or ""

    def denetle(kaynaklar, onceki=None):
        adimlar.append({"tur": "yerel", "islem": "kare_denetle", "ad": f"Sahne {k + 1} karesini denetle (abonelik, ücretsiz)",
                        "kaynaklar": kaynaklar, "onceki": onceki, "tarif": tarif, "yerlesim": s.get("yerlesim") or "",
                        "karakterler": list(i.karakterler or [])})
        return len(adimlar) - 1

    def yeniden(d_no):
        a = json.loads(json.dumps(ilk))
        a.pop("sahne_id", None)
        a["kosul"] = d_no
        ek = f"\nREVIEW OF THE PREVIOUS ATTEMPT — fix exactly this: {{{{@{d_no}.metin}}}}"
        if a["tur"] == "yerel":
            a["prompt"] = a["prompt"] + ek
            a["ad"] = f"Sahne {k + 1} otomatik yeniden çizim (gerekirse)"
        else:
            a["girdi"]["prompt"] = a["girdi"]["prompt"] + ek
            a["ad_ek"] = f"Sahne {k + 1} otomatik yeniden çizim (gerekirse)"
        adimlar.append(a)
        return len(adimlar) - 1
    d1 = denetle([kare_no])
    r1 = yeniden(d1)
    d2 = denetle([r1, d1], onceki=d1)
    r2 = yeniden(d2)
    adimlar.append({"tur": "yerel", "islem": "kare_sec", "ad": f"Sahne {k + 1} karesi hazır (ücretsiz)", "kaynaklar": [r2, d2],
                    "sahne": k, "sahne_id": s.get("id")})
    return len(adimlar) - 1


def _kare_adimlari(i: KareIstek):
    import yaratici as Y
    et = _etiketler(i.karakterler)
    kisiler = [e[0] for e in et]
    urller, ref_metni = Y.referanslar(kisiler, [], bas=0, foto_siniri=3)
    if i.yuz_duzelt and i.sadece is not None:   # yalnız yüz düzeltme: mevcut kare referanslarla düzenlenir
        if not urller:
            raise HTTPException(400, "Yüz düzeltmek için 'Kimler oynasın?' kısmında kayıtlı kişi seç.")
        k = i.sadece
        return [_yuz_kilidi_adimi(i, i.plan["sahneler"][k], k, et, urller, ref_metni, i.yuz_duzelt),
                {"tur": "yerel", "islem": "hikaye_topla", "ad": "Kareleri topla (ücretsiz)", "sahneler": [k], "adim_no": [0]}]
    stil = next((s for s in BS.STILLER if s["id"] == i.stil), None)
    sahneler = i.plan["sahneler"]
    sekans = i.plan.get("motor") == "sekans"
    oz = i.oz_denetim if i.oz_denetim is not None else sekans
    sira = [i.sadece] if i.sadece is not None else list(range(i.baslangic or 0, len(sahneler)))
    adimlar, sahne_adimi = [], {}   # sahne index → o sahnenin SON (geçerli) karesinin adım no'su
    for k in sira:
        s = sahneler[k]
        p_urller, p_ref = _parca_refleri(i, s, et, urller, ref_metni)
        # tutarlılık: 1. sahne kendisi; diğerleri 1. sahnenin karesini referans alır
        ilk = (f"@{sahne_adimi[0]}.gorsel" if 0 in sahne_adimi else i.ilk_kare) if k != 0 else None
        # bir önceki sahnenin karesi: kim nerede, kamera hangi tarafta — sahneden sahneye süreklilik
        onceki = None
        if k >= 2:
            onceki = f"@{sahne_adimi[k - 1]}.gorsel" if (k - 1) in sahne_adimi else i.onceki_kare
        gorseller = list(p_urller) + ([ilk] if ilk else []) + ([onceki] if onceki else [])
        prompt = _kare_prompt(i.plan, s, stil, p_ref if p_urller else "", len(p_urller) + 1 if ilk else None,
                              len(p_urller) + (2 if ilk else 1) if onceki else None)
        if sekans:
            import film
            prompt = film.temizle(prompt) + "\n" + film.KUSUR_KARE
        adimlar.append(_kare_adimi(i, prompt, gorseller, f"Sahne {k + 1} ilk karesi", k, s.get("id")))
        sahne_adimi[k] = len(adimlar) - 1
        # YÜZ KİLİDİ: kayıtlı kişi varsa ve bu karede kimseye dayanacak önceki kare yoksa (1. sahne), taslağı referans
        # fotoğraflarla düzenleyerek yüzleri/kıyafetleri sabitle. Düzenleme, sıfırdan çizimden çok daha sadık çıkıyor.
        if p_urller and not ilk and et:
            adimlar.append(_yuz_kilidi_adimi(i, s, k, et, p_urller, p_ref, f"@{sahne_adimi[k]}.gorsel"))
            sahne_adimi[k] = len(adimlar) - 1
        if oz:
            sahne_adimi[k] = _denetim_adimlari(i, adimlar, sahne_adimi[k], s, k)
        fb = s.get("flashback") or {}
        if sekans and fb.get("tarif") and i.sadece is None:   # flashback görseli (filmde 1–2 sn donup bu gösterilir)
            fprompt = ((p_ref + "\n") if p_urller else "") + ("A single film still, a MEMORY / flashback moment: " + fb["tarif"]
                       + (". Style: " + stil["ek"] if stil else "") + ". No text, no captions.")
            adimlar.append(_kare_adimi(i, fprompt, list(p_urller), f"Sahne {k + 1} flashback karesi", k, f"{s.get('id')}_fb"))
    adimlar.append({"tur": "yerel", "islem": "hikaye_topla", "ad": "Kareleri topla (ücretsiz)", "sahneler": sira,
                    "adim_no": [sahne_adimi[k] for k in sira]})
    return adimlar


def hikaye_kare(iid, adim, ciktilar):
    """Codex adımı ama görsel listesindeki '@0.gorsel' gibi önceki çıktılar çözülür."""
    adim = {**adim, "gorseller": [S._yer_tutucu_coz(g, ciktilar) for g in adim.get("gorseller", [])],
            "prompt": S._yer_tutucu_coz(adim.get("prompt", ""), ciktilar)}
    return codex.codex_gorsel(iid, adim, ciktilar)


def hikaye_topla(iid, adim, ciktilar):
    """Zincirin sonunda bütün sahne karelerini sonuç olarak döndür (sırayla, sahne numarasıyla)."""
    dosyalar = []
    for n, k in enumerate(adim["sahneler"]):
        gorsel = next((d for d in ciktilar[(adim.get("adim_no") or range(len(adim["sahneler"])))[n]] if (d.get("tip") or "").startswith("image")), None)
        if gorsel:
            dosyalar.append({**gorsel, "sahne": k})
    return dosyalar


S.YEREL_ISLEMLER["hikaye_kare"] = hikaye_kare
S.YEREL_ISLEMLER["hikaye_topla"] = hikaye_topla


@router.post("/api/hikaye/kareler-teklif")
def kareler_teklif(i: KareIstek):
    if not i.plan.get("sahneler"):
        raise HTTPException(400, "Önce sahneleri oluştur.")
    if i.plan.get("motor") == "sekans":
        import kapi
        kapi.zorunlu(i.plan)       # kapı: kontrolden geçmemiş plana kare çizilmez
    adimlar = _kare_adimlari(i)
    baslik = f"Film · {i.plan.get('baslik', 'Filmim')} · " + (f"{i.sadece + 1}. sahne yüz düzeltme" if i.yuz_duzelt
                                                               else f"{i.sadece + 1}. sahne karesi" if i.sadece is not None
                                                               else f"{i.baslangic + 1}. sahneden itibaren" if i.baslangic else "ilk kareler")
    return S.zincir_teklif(baslik[:70], adimlar, {"basit": True, "hikaye": True, "proje": i.proje, "hikaye_tur": "kare"})


# ---------------- 2) Film ----------------
# Sesler: Türkçe erkek sesi (Emrullah), genç kadın (Jessica, v3 ile Türkçe konuşur), ikinci erkek (Adam)
# Ana dili Türkçe ElevenLabs ortak sesleri (İngilizce sesler aksanlı konuşuyordu; Ömer 1 Ara 2026 dinleyip onayladı)
SES_ERKEK = ["7VqWGAWwo2HMrylfKrcm", "DpEiQMnL9WxMsymCsjPY", "IuRRIAcbQK5AQk1XevPj"]   # Fatih Yıldırım, Emrullah, Doğa
SES_KADIN = ["oPC5I9GKjMReiaM29gjY", "aEJD8mYP0nuof1XHShVY", "MzfWWOj9g3sIKex1YFMV"]   # Gökçe Deniz, Gözde Arıkan, Duygu Eriş
DUDAK_EP = "fal-ai/kling-video/lipsync/audio-to-video"   # 1 Ara 2026 testinde HeyGen/LatentSync'i geçti
TTS_MODEL = "eleven_v3"


def _ses_ata(plan):
    """Her oyuncuya ses: kayıtlı ses_id varsa o; yoksa cinsiyete göre sıradaki ses."""
    erkek, kadin, sonuc = list(SES_ERKEK), list(SES_KADIN), {}
    for o in plan.get("oyuncular") or []:
        anahtarlar = {x.lstrip("@").lower() for x in (o.get("ad"), o.get("etiket")) if x}
        if o.get("ses_id"):
            sid = o["ses_id"]
        else:
            havuz = kadin if str(o.get("cinsiyet", "")).lower().startswith("k") else erkek
            sid = havuz.pop(0) if len(havuz) > 1 else havuz[0]
        for a in anahtarlar:
            sonuc[a] = sid
    return sonuc


def _konusan_ses(sesler, kim):
    k = str(kim or "").lstrip("@").lower()
    return sesler.get(k) or next((v for a, v in sesler.items() if a and (a in k or k in a)), SES_ERKEK[0])


def _film_adimlari(i: FilmIstek):
    sahneler = i.plan["sahneler"]
    if len(i.kareler) != len(sahneler) or not all(i.kareler):
        raise HTTPException(400, "Her sahnenin bir ilk karesi olmalı.")
    adimlar, tts, video, dudak = [], {}, {}, {}
    sesli = i.ses and any(s.get("replik") or s.get("efekt") for s in sahneler)
    # 1) replikleri seslendir (ElevenLabs kredisi)
    if sesli:
        sesler = _ses_ata(i.plan)
        for k, s in enumerate(sahneler):
            r = s.get("replik")
            if r and r.get("metin"):
                metin = (f"[{r['ton']}] " if r.get("ton") else "") + r["metin"]
                adimlar.append({"tur": "elevenlabs", "metin": metin, "ses_id": _konusan_ses(sesler, r.get("kim")), "model": TTS_MODEL,
                                "sahne": k})
                tts[k] = len(adimlar) - 1
    # 2) sahne videoları
    for k, (s, kare) in enumerate(zip(sahneler, i.kareler)):
        ep = BS.MODELLER[("video", "baslangic")][i.kalite]
        istek = BS.BasitIstek(tur="video", ne="x", kalite=i.kalite, oran=i.oran, sure=s.get("sure", 5), ses=i.ses,
                              baslangic=kare, kamera=s.get("kamera") or "yok")
        prompt = s["hareket"]   # kim nerede: ilk kare zaten gösteriyor; oyuncu listesi eklemek olmayan kişileri getirir
        r = s.get("replik")
        if r and r.get("ekranda") and sesli:
            prompt += " They say a short line while doing this, mouth moving naturally, face kept toward the camera."
        g = BS.girdi_uydur(ep, istek, prompt)
        g = S._kamera_ekle(g, s.get("kamera") if s.get("kamera") not in (None, "yok") else None)
        g, _ = S._seffafi_duzlestir(g, ep)
        try:   # en yüksek çözünürlük (1080'e kadar): ucuz modelin varsayılanı 480p kalıyordu
            sec = next((a.get("secenekler") for a in fk.form_semasi(ep)["alanlar"] if a["ad"] == "resolution"), None) or []
            uygun = [x for x in sec if any(t in str(x).lower() for t in ("1080", "768", "720"))]
            if uygun:
                g["resolution"] = sorted(uygun, key=lambda x: int(re.sub(r"\D", "", str(x)) or 0))[-1]
        except Exception:
            pass
        adimlar.append({"tur": "fal", "endpoint": ep, "girdi": g, "sahne": k, "ad_ek": f"Sahne {k + 1}"})
        video[k] = len(adimlar) - 1
    # 3) ekranda konuşan sahneler: dudak senkronu (başarısız olursa atlanır, film yine biter)
    if sesli:
        for k, s in enumerate(sahneler):
            r = s.get("replik")
            if k in tts and r.get("ekranda"):
                adimlar.append({"tur": "yerel", "islem": "replik_hazirla", "ad": f"Sahne {k + 1} repliği yerleştir (ücretsiz)",
                                "ses_adim": tts[k], "video_adim": video[k], "zaman": r.get("zaman", 0.6)})
                adimlar.append({"tur": "fal", "endpoint": DUDAK_EP, "atlanabilir": True, "ad_ek": f"Sahne {k + 1} dudak senkronu",
                                "girdi": {"video_url": f"@{video[k]}.video", "audio_url": f"@{len(adimlar) - 1}.ses"},
                                "fiyat_girdi": {"duration": s.get("sure", 5)}})
                dudak[k] = len(adimlar) - 1
        # 4) efektler + müzik (ElevenLabs kredisi)
        adimlar.append({"tur": "yerel", "islem": "hikaye_sesler", "ad": "Efektler ve fon müziği · ElevenLabs (kredi)",
                        "efektler": [[k, s.get("efekt") or "", s.get("sure", 5)] for k, s in enumerate(sahneler) if s.get("efekt")],
                        "muzik": i.plan.get("muzik") or "", "toplam": sum(s.get("sure", 5) for s in sahneler),
                        "detay": f"ElevenLabs kredisi: {sum(1 for s in sahneler if s.get('efekt'))} efekt + "
                                 f"{sum(s.get('sure', 5) for s in sahneler)} sn müzik — dolar harcamaz"})
    adimlar.append({"tur": "yerel", "islem": "hikaye_birlestir", "ad": "Sahneleri tek filmde birleştir" + (" ve sesleri karıştır" if sesli else "") + " (ücretsiz)",
                    "adet": len(sahneler), "oran": i.oran, "videolar": [video[k] for k in range(len(sahneler))],
                    "dudak": {str(k): v for k, v in dudak.items()},
                    "replikler": [{"adim": v, "sahne": k, "zaman": sahneler[k]["replik"].get("zaman", 0.6)} for k, v in tts.items()],
                    "sesler_adim": len(adimlar) - 1 if sesli else None, "sesli": bool(sesli)})
    return adimlar


def _sure(yol):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(yol)],
                                capture_output=True, text=True).stdout.strip() or 5)


def replik_hazirla(iid, adim, ciktilar):
    """Repliği sahne süresinde doğru ana yerleştir (dudak senkronu modeli sesi baştan oynatır)."""
    ses = S._yerel_yol(next(d for d in ciktilar[adim["ses_adim"]] if (d.get("tip") or "").startswith("audio"))["yol"])
    vid = S._yerel_yol(next(d for d in ciktilar[adim["video_adim"]] if (d.get("tip") or "").startswith("video"))["yol"])
    sure = _sure(vid)
    hedef = S.CIKTI / f"{iid}_replik_{adim['ses_adim']}.mp3"
    gecikme = int(float(adim.get("zaman", 0.6)) * 1000)
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(ses), "-af",
                        f"adelay={gecikme}|{gecikme},apad,atrim=0:{sure:.3f},aresample=44100", "-ac", "2", str(hedef)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("Replik hazırlanamadı: " + r.stderr[-200:])
    return [{"yol": f"/veri/ciktilar/{hedef.name}", "tip": "audio/mpeg"}]


def hikaye_sesler(iid, adim, ciktilar):
    import elevenlabs as el
    dosyalar = []
    for k, metin, sure in adim.get("efektler") or []:
        try:
            y = el.efekt(metin, sure, S.CIKTI)
            dosyalar.append({"yol": f"/veri/ciktilar/{y.name}", "tip": "audio/mpeg", "sahne": k, "efekt": True})
        except Exception as e:   # efekt olmazsa film yine sesli biter
            print(f"[{iid}] efekt atlandı (sahne {k + 1}): {e}")
    if adim.get("muzik"):
        try:
            y = el.muzik(adim["muzik"], adim.get("toplam", 40) + 2, S.CIKTI)
            dosyalar.append({"yol": f"/veri/ciktilar/{y.name}", "tip": "audio/mpeg", "muzik": True})
        except Exception as e:
            print(f"[{iid}] müzik atlandı: {e}")
    return dosyalar or [{"atlandi": True}]


S.YEREL_ISLEMLER["replik_hazirla"] = replik_hazirla
S.YEREL_ISLEMLER["hikaye_sesler"] = hikaye_sesler


def hikaye_birlestir(iid, adim, ciktilar):
    """Sahne videolarını aynı boyut/fps'e getirip art arda ekler. Sesi olmayanlara sessiz ses eklenir."""
    videolar = []
    for n in range(adim["adet"]):
        kaynak = [adim.get("dudak", {}).get(str(n))] if adim.get("dudak", {}).get(str(n)) is not None else []
        kaynak.append((adim.get("videolar") or list(range(adim["adet"])))[n])
        v = None
        for a_ in kaynak:   # dudak senkronlu hâl varsa o, yoksa sahnenin kendi videosu
            v = next((d for d in ciktilar[a_] if (d.get("tip") or "").startswith("video")), None)
            if v:
                break
        if v:
            videolar.append(S._yerel_yol(v["yol"]))
    if not videolar:
        raise RuntimeError("Birleştirilecek video yok.")
    if adim.get("sesli"):
        return _sesli_birlestir(iid, adim, ciktilar, videolar)
    g, y = {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (960, 960), "4:5": (864, 1080)}.get(adim.get("oran"), (720, 1280))
    hedef = S.CIKTI / f"{iid}_film.mp4"
    girisler, filtre = [], []
    for n, v in enumerate(videolar):
        girisler += ["-i", str(v)]
    for n, v in enumerate(videolar):
        filtre.append(f"[{n}:v]scale={g}:{y}:force_original_aspect_ratio=increase,crop={g}:{y},fps=24,setsar=1,format=yuv420p[v{n}]")
        ses_var = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(v)],
                                 capture_output=True, text=True).stdout.strip()
        sure = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(v)],
                                    capture_output=True, text=True).stdout.strip() or 5)
        if ses_var:
            filtre.append(f"[{n}:a]aresample=44100,aformat=channel_layouts=stereo,apad,atrim=0:{sure:.3f}[a{n}]")
        else:
            filtre.append(f"anullsrc=r=44100:cl=stereo,atrim=0:{sure:.3f}[a{n}]")
    filtre.append("".join(f"[v{n}][a{n}]" for n in range(len(videolar))) + f"concat=n={len(videolar)}:v=1:a=1[v][ham]")
    filtre.append("[ham]loudnorm=I=-14:TP=-1.5:LRA=11[a]")   # sahneler arası ses seviyesi eşit, telefon için -14 LUFS
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *girisler, "-filter_complex", ";".join(filtre),
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "20", "-c:a", "aac", "-movflags", "+faststart", str(hedef)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("Sahneler birleştirilemedi: " + r.stderr[-300:])
    sahne_dosyalari = [{"yol": f"/veri/ciktilar/{v.name}", "tip": "video/mp4", "sahne": n} for n, v in enumerate(videolar)]
    return [{"yol": f"/veri/ciktilar/{hedef.name}", "tip": "video/mp4", "film": True}] + sahne_dosyalari


def _sesli_birlestir(iid, adim, ciktilar, videolar):
    """Görüntü: sahneler art arda. Ses: modelin sesi atılır; ElevenLabs replikleri doğru anlara, sahne efektleri,
    fon müziği (konuşurken kısılır) karıştırılır."""
    g, y = {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (960, 960), "4:5": (864, 1080)}.get(adim.get("oran"), (720, 1280))
    hedef = S.CIKTI / f"{iid}_film.mp4"
    sureler = [_sure(v) for v in videolar]
    baslar = [sum(sureler[:n]) for n in range(len(sureler))]
    toplam = sum(sureler)
    girisler, filtre = [], []
    for n, v in enumerate(videolar):
        girisler += ["-i", str(v)]
        filtre.append(f"[{n}:v]scale={g}:{y}:force_original_aspect_ratio=increase,crop={g}:{y},fps=24,setsar=1,format=yuv420p[v{n}]")
    filtre.append("".join(f"[v{n}]" for n in range(len(videolar))) + f"concat=n={len(videolar)}:v=1:a=0[v]")
    gi = len(videolar)
    konusma, efekt, muzik = [], [], None

    def ekle(yol):
        nonlocal gi
        girisler.extend(["-i", str(S._yerel_yol(yol))])
        gi += 1
        return gi - 1
    for r in adim.get("replikler") or []:
        d = next((x for x in ciktilar[r["adim"]] if (x.get("tip") or "").startswith("audio")), None)
        if d and r["sahne"] < len(baslar):
            n = ekle(d["yol"]); ms = int((baslar[r["sahne"]] + float(r.get("zaman", 0.6))) * 1000)
            filtre.append(f"[{n}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume=1.6[k{len(konusma)}]")
            konusma.append(f"[k{len(konusma)}]")
    if adim.get("sesler_adim") is not None:
        for d in ciktilar[adim["sesler_adim"]]:
            if d.get("efekt") and d.get("sahne", 99) < len(baslar):
                k = d["sahne"]; n = ekle(d["yol"]); ms = int(baslar[k] * 1000)
                filtre.append(f"[{n}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{sureler[k]:.3f},"
                              f"afade=t=out:st={max(0, sureler[k] - 0.3):.3f}:d=0.3,volume=0.55,adelay={ms}|{ms}[e{len(efekt)}]")
                efekt.append(f"[e{len(efekt)}]")
            elif d.get("muzik"):
                n = ekle(d["yol"])
                filtre.append(f"[{n}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{toplam:.3f},"
                              f"afade=t=out:st={max(0, toplam - 2):.3f}:d=2,volume=0.32[muz]")
                muzik = "[muz]"
    filtre.append(f"anullsrc=r=44100:cl=stereo,atrim=0:{toplam:.3f}[sessiz]")
    katlar = ["[sessiz]"]
    if konusma:
        filtre.append("".join(konusma) + f"amix=inputs={len(konusma)}:normalize=0:duration=longest,apad,atrim=0:{toplam:.3f}[kon]")
        filtre.append("[kon]asplit=2[kon1][konanahtar]")
        katlar.append("[kon1]")
    if efekt:
        filtre.append("".join(efekt) + f"amix=inputs={len(efekt)}:normalize=0:duration=longest[ef]")
        katlar.append("[ef]")
    if muzik:
        if konusma:   # konuşma varken müzik kısılır
            filtre.append("[muz][konanahtar]sidechaincompress=threshold=0.03:ratio=10:attack=15:release=500[muzk]")
            katlar.append("[muzk]")
        else:
            katlar.append(muzik)
    elif konusma:
        filtre.append("[konanahtar]anullsink")
    filtre.append("".join(katlar) + f"amix=inputs={len(katlar)}:normalize=0:duration=first,atrim=0:{toplam:.3f},"
                  "loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *girisler, "-filter_complex", ";".join(filtre),
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart", str(hedef)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("Film sesle birleştirilemedi: " + r.stderr[-400:])
    sahne_dosyalari = [{"yol": f"/veri/ciktilar/{v.name}", "tip": "video/mp4", "sahne": n} for n, v in enumerate(videolar)]
    return [{"yol": f"/veri/ciktilar/{hedef.name}", "tip": "video/mp4", "film": True}] + sahne_dosyalari


S.YEREL_ISLEMLER["hikaye_birlestir"] = hikaye_birlestir


def _sekans_ayar(i: FilmIstek):
    import film
    if i.kalite not in film.SEEDANCE:
        raise HTTPException(400, "Bu kalite yok.")
    if i.ses_yolu not in ("a", "b"):
        raise HTTPException(400, "Ses yolu a ya da b olmalı.")
    ek_kareler = {}
    if i.proje:
        try:
            ek_kareler = {k: v for k, v in (_proje_oku(i.proje).get("kareler") or {}).items() if k.endswith("_fb")}
        except HTTPException:
            pass
    return {"kalite": i.kalite, "oran": i.oran, "ses_yolu": i.ses_yolu if i.ses else "a", "altyazi": i.altyazi and i.ses,
            "rotus": i.rotus, "muzik": i.muzik and i.ses, "ek_kareler": ek_kareler}


def _sekans_film_adimlari(i: FilmIstek, taslaklar=None):
    import film
    if len(i.kareler) != len(i.plan.get("sahneler") or []) or not all(i.kareler):
        raise HTTPException(400, "Her parçanın bir ilk karesi olmalı.")
    return film.sekans_adimlari(i.plan, i.kareler, i.karakterler, _sekans_ayar(i), taslaklar)


@router.post("/api/hikaye/film-teklif")
def film_teklif(i: FilmIstek):
    if i.plan.get("motor") == "sekans":
        import kapi
        kapi.zorunlu(i.plan)       # kapı: kontrolden geçmemiş plan ücretli üretime gönderilemez
        ek = {"basit": True, "hikaye": True, "proje": i.proje, "hikaye_tur": "film",
              "sekans": i.model_dump(exclude={"plan", "kareler"}) | {"kareler": i.kareler}}
        return S.zincir_teklif(f"Film · {i.plan.get('baslik', 'Filmim')}"[:70], _sekans_film_adimlari(i), ek)
    if i.kalite not in {"hizli", "dengeli", "eniyi"}:
        raise HTTPException(400, "Bu kalite yok.")
    return S.zincir_teklif(f"Film · {i.plan.get('baslik', 'Filmim')}"[:70], _film_adimlari(i),
                           {"basit": True, "hikaye": True, "proje": i.proje, "hikaye_tur": "film"})


@router.post("/api/hikaye/film-fiyatlar")
def film_fiyatlar(i: FilmIstek):
    """Kalite kartları için tahmini toplam (teklif oluşturmaz)."""
    sonuc = {}
    kareler = i.kareler if len(i.kareler) == len(i.plan.get("sahneler", [])) and all(i.kareler) else ["/veri/x.png"] * len(i.plan.get("sahneler", []))
    if i.plan.get("motor") == "sekans":
        import film
        for k, q in film.SEEDANCE.items():
            try:
                toplam = 0.0
                for a in _sekans_film_adimlari(i.model_copy(update={"kalite": k, "kareler": kareler})):
                    if a["tur"] == "fal":
                        toplam += fk.fiyat_tahmin(a["endpoint"], {**a["girdi"], **a.get("fiyat_girdi", {})}).get("tutar") or 0
                    for b in a.get("alt") or []:
                        toplam += fk.fiyat_tahmin(b["endpoint"], {**b["girdi"], **b.get("fiyat_girdi", {})}).get("tutar") or 0
                sonuc[k] = {"tutar": round(toplam, 3), "model": q["ad"]}
            except Exception as e:
                sonuc[k] = {"tutar": None, "hata": str(e)[:120]}
        return sonuc
    for k in ("hizli", "dengeli", "eniyi"):
        try:
            toplam = 0.0
            for a in _film_adimlari(i.model_copy(update={"kalite": k, "kareler": kareler})):
                if a["tur"] == "fal":
                    toplam += fk.fiyat_tahmin(a["endpoint"], a["girdi"]).get("tutar") or 0
            sonuc[k] = {"tutar": round(toplam, 3), "model": fk.model_bilgileri([BS.MODELLER[("video", "baslangic")][k]]).get(
                BS.MODELLER[("video", "baslangic")][k], {}).get("ad", "")}
        except Exception as e:
            sonuc[k] = {"tutar": None, "hata": str(e)[:120]}
    return sonuc



@router.post("/api/hikaye/film-yukselt")
def film_yukselt(govde: dict):
    """Taslak (480p, 'taslak' kalitesi) bitmiş bir sekans filmini 1080p'ye tamamlar: Seedance yeniden üretmez, aynı
    taslağı yükseltir; sonra ses/birleştirme/altyazı adımları yeniden çalışır."""
    r = S._sql("SELECT * FROM isler WHERE id=?", (govde.get("is_id"),), tek=True)
    if not r or r["durum"] != "tamamlandi":
        raise HTTPException(400, "Yükseltilecek bitmiş bir film yok.")
    ek = json.loads(r["ek"] or "{}")
    ayar = ek.get("sekans")
    taslaklar = {d["sahne"]: d["draft_id"] for d in json.loads(r["dosyalar"] or "[]") if d.get("draft_id") and d.get("sahne") is not None}
    if not ayar or not taslaklar:
        raise HTTPException(400, "Bu film yükseltilebilir taslak olarak yapılmamış.")
    p = _proje_oku(ek["proje"]) if ek.get("proje") else None
    plan = (p or {}).get("plan") or govde.get("plan")
    if not plan or len(taslaklar) != len(plan.get("sahneler") or []):
        raise HTTPException(400, "Plan değişmiş; filmi yeniden yap.")
    i = FilmIstek(**{**ayar, "plan": plan, "kalite": "eniyi"})
    return S.zincir_teklif(f"Film 1080p · {plan.get('baslik', 'Filmim')}"[:70], _sekans_film_adimlari(i, taslaklar),
                           {**ek, "sekans": {**ayar, "kalite": "eniyi"}, "yukseltme": r["id"]})


# ---------------- Kayıtlı hikâye projeleri ("Filmlerim") ----------------
# Plan, seçimler ve sahne kareleri sunucuda saklanır: sayfa yenilense / başka ekrana geçilse bile kaldığın yerden devam.
# Kare ve film işleri teklifteki ek.proje ile projeye bağlanır; biten adımların kareleri okunurken projeye işlenir.
import datetime  # noqa: E402
import threading  # noqa: E402

PROJE_DIR = S.VERI / "hikayeler"
PROJE_DIR.mkdir(parents=True, exist_ok=True)
_PKILIT = threading.Lock()
_PID = re.compile(r"^[a-f0-9]{8,16}$")


def _simdi():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _proje_yolu(pid):
    if not _PID.match(pid or ""):
        raise HTTPException(400, "Geçersiz proje.")
    return PROJE_DIR / f"{pid}.json"


def _proje_oku(pid):
    y = _proje_yolu(pid)
    if not y.exists():
        raise HTTPException(404, "Bu film bulunamadı.")
    return json.loads(y.read_text())


def _proje_yaz(p):
    p["guncelleme"] = _simdi()
    _proje_yolu(p["id"]).write_text(json.dumps(p, ensure_ascii=False, indent=1))


def _proje_isleri(pid):
    return S._sql("SELECT * FROM isler WHERE ek LIKE ? ORDER BY olusturma", (f'%"proje": "{pid}"%',))


def _isle(p):
    """Projeye bağlı işlerin biten adımlarını projeye işler; iş durumlarını döndürür."""
    kareler = p.setdefault("kareler", {})
    islenen = p.setdefault("islenen", {})
    durum = {"kare": [], "film": None}
    degisti = False
    for r in _proje_isleri(p["id"]):
        ek = json.loads(r["ek"] or "{}")
        z = json.loads(r["zincir"] or "null") or {"adimlar": [], "ciktilar": []}
        if ek.get("hikaye_tur") == "film":
            film = next((d for d in json.loads(r["dosyalar"] or "[]") if d.get("film")), None)
            dosyalar = json.loads(r["dosyalar"] or "[]")
            aktif = z["adimlar"][z.get("aktif", 0)] if z.get("aktif", 0) < len(z["adimlar"]) else {}
            durum["film"] = {"id": r["id"], "durum": r["durum"], "hata": r["hata"], "yol": film["yol"] if film else None,
                             "aktif": z.get("aktif", 0), "toplam": len(z["adimlar"]), "adim_ad": aktif.get("ad") or aktif.get("ad_ek") or "",
                             "sekans": bool(ek.get("sekans")),
                             "sahneler": [d["yol"] for d in dosyalar if d.get("sahne") is not None and d.get("yol")
                                          and (d.get("tip") or "").startswith("video")] or
                                         [d["yol"] for d in dosyalar if not d.get("film") and d.get("yol") and not d.get("kalite") and not d.get("film_temiz")],
                             "temiz": next((d["yol"] for d in dosyalar if d.get("film_temiz")), None),
                             "kalite": next((d["yol"] for d in dosyalar if d.get("kalite")), None),
                             "yukseltilebilir": any(d.get("draft_id") for d in dosyalar)}
            if film and p.get("film") != film["yol"]:
                p["film"] = film["yol"]
                degisti = True
            continue
        n0 = islenen.get(r["id"], 0)
        for n, cikti in enumerate(z["ciktilar"]):
            sid = z["adimlar"][n].get("sahne_id") if n < len(z["adimlar"]) else None
            if n < n0 or not sid:
                continue
            g = next((d for d in cikti if (d.get("tip") or "").startswith("image") and d.get("yol")), None)
            if g:
                kareler[sid] = g["yol"]
                degisti = True
        if len(z["ciktilar"]) != n0:
            islenen[r["id"]] = len(z["ciktilar"])
            degisti = True
        if r["durum"] not in ("tamamlandi", "hata"):
            bekleyen = [a.get("sahne_id") for a in z["adimlar"][len(z["ciktilar"]):] if a.get("sahne_id")]
            durum["kare"].append({"id": r["id"], "durum": r["durum"], "bekleyen": bekleyen})
        elif r["durum"] == "hata" and r["id"] not in p.setdefault("hata_bildirildi", []):
            p["hata_bildirildi"].append(r["id"])
            durum["kare_hata"] = r["hata"]
            degisti = True
    return durum, degisti


def _ozet(p, durum=None):
    sahneler = (p.get("plan") or {}).get("sahneler") or []
    kareler = p.get("kareler") or {}
    hazir = sum(1 for s in sahneler if kareler.get(s.get("id")))
    if p.get("film"):
        asama = "Film hazır"
    elif durum and durum.get("film") and durum["film"]["durum"] not in ("tamamlandi", "hata"):
        asama = "Film yapılıyor…"
    elif durum and durum.get("kare"):
        asama = f"Kareler çiziliyor ({hazir}/{len(sahneler)})"
    elif sahneler:
        asama = f"{hazir}/{len(sahneler)} kare" if hazir else "Plan hazır"
    else:
        asama = "Yeni"
    kapak = next((kareler.get(s.get("id")) for s in sahneler if kareler.get(s.get("id"))), None)
    return {"id": p["id"], "baslik": (p.get("plan") or {}).get("baslik") or p.get("baslik") or "Filmim", "asama": asama,
            "kapak": kapak, "film": p.get("film"), "sahne": len(sahneler), "hazir": hazir, "guncelleme": p.get("guncelleme")}


def proje_getir(pid):
    with _PKILIT:
        p = _proje_oku(pid)
        durum, degisti = _isle(p)
        if degisti:
            _proje_yaz(p)
    return {**p, "isler": durum, "ozet": _ozet(p, durum)}


ALANLAR = ("metin", "karakterler", "stil", "oran", "kare_kalite", "film_kalite", "ses", "plan", "denetim", "motor", "ses_yolu",
           "altyazi", "dizi", "plan_denetim", "senaryo", "studyo")


@router.post("/api/hikaye/projeler")
def proje_kaydet(govde: dict):
    """Yeni proje (id yoksa) ya da güncelleme. Kareler sahne id'sine göre: {sahne_id: yol | null}."""
    with _PKILIT:
        pid = govde.get("id")
        if pid:
            p = _proje_oku(pid)
        else:
            pid = uuid.uuid4().hex[:12]
            p = {"id": pid, "olusturma": _simdi(), "kareler": {}, "islenen": {}}
        for k in ALANLAR:
            if k in govde:
                p[k] = govde[k]
        if "kareler" in govde:   # yalnız yeni projede: tam liste
            p["kareler"] = {k: v for k, v in (govde["kareler"] or {}).items() if v}
        for k, v in (govde.get("kare_ayarla") or {}).items():   # tek tek değişiklik: arka planda biten kareleri ezmez
            if v:
                p.setdefault("kareler", {})[k] = v
            else:
                p.setdefault("kareler", {}).pop(k, None)
        if govde.get("film_sifirla"):
            p.pop("film", None)
        _proje_yaz(p)
    return proje_getir(pid)


@router.get("/api/hikaye/projeler")
def projeler():
    liste = []
    for y in PROJE_DIR.glob("*.json"):
        try:
            liste.append(proje_getir(y.stem)["ozet"])
        except Exception:
            continue
    return sorted(liste, key=lambda x: x.get("guncelleme") or "", reverse=True)


@router.get("/api/hikaye/projeler/{pid}")
def proje_api(pid: str):
    return proje_getir(pid)


@router.delete("/api/hikaye/projeler/{pid}")
def proje_sil(pid: str):
    y = _proje_yolu(pid)
    if y.exists():
        y.unlink()
    return {"ok": True}


# Eski (projesiz) bir kare işinden projeyi geri kur: kare tarifleri işte durur; Türkçe özet/hareket abonelikle yazılır.
KURTAR_TALIMATI = """These are the first-frame descriptions (English) of the shots of a short film, in order. For EACH shot write:
"ozet": what happens in this shot, in simple everyday Turkish (1–2 sentences), and "hareket": English, what moves during the
5-second shot (one main action, starting immediately). Also give a short Turkish film title.
Return ONLY JSON: {"baslik": "...", "sahneler": [{"ozet": "...", "hareket": "..."}]}"""


def projeyi_kurtar(is_id, metin=""):
    r = S._sql("SELECT * FROM isler WHERE id=?", (is_id,), tek=True)
    if not r:
        raise HTTPException(404, "İş bulunamadı.")
    if '"proje"' in (r["ek"] or "") and json.loads(r["ek"]).get("proje"):
        return proje_getir(json.loads(r["ek"])["proje"])
    z = json.loads(r["zincir"] or "null")
    kare_adimlari = [a for a in z["adimlar"] if a.get("islem") == "hikaye_kare" or a.get("sahne") is not None]
    karelar_en = []
    for a in kare_adimlari:
        pr = a.get("prompt") or (a.get("girdi") or {}).get("prompt") or ""
        m = re.search(r"first frame of a shot:\s*(.*?)(?:\n|$)", pr)
        karelar_en.append(m.group(1).strip() if m else pr[:600])
    cevap = _sor(KURTAR_TALIMATI, json.dumps(karelar_en, ensure_ascii=False),
                 sahte=lambda: json.dumps({"baslik": "Kurtarılan film", "sahneler": [{"ozet": k[:60], "hareket": k[:60]} for k in karelar_en]}))
    j = _json_ayikla(cevap)
    sahneler = []
    for n, k in enumerate(karelar_en):
        x = (j.get("sahneler") or [])[n] if n < len(j.get("sahneler") or []) else {}
        sahneler.append({"id": uuid.uuid4().hex[:6], "ozet": x.get("ozet") or "", "kare": k, "hareket": x.get("hareket") or "",
                         "kamera": "dolly-in", "sure": 5})
    # işin adımlarına sahne id'si yaz: biten/bitecek kareler bu projeye işlensin. Takipçi aynı anda zinciri
    # yazmasın diye işin kilidini al ve güncel zinciri yeniden oku.
    pid = uuid.uuid4().hex[:12]
    with S._KILIT_KILIDI:
        kilit = S._IS_KILITLERI.setdefault(is_id, threading.Lock())
    with kilit:
        g = S._sql("SELECT * FROM isler WHERE id=?", (is_id,), tek=True)
        z = json.loads(g["zincir"] or "null")
        kare_adimlari = [a for a in z["adimlar"] if a.get("islem") == "hikaye_kare" or a.get("sahne") is not None]
        for a, s_ in zip(kare_adimlari, sahneler):
            a["sahne_id"] = s_["id"]
        ek = json.loads(g["ek"] or "{}")
        ek.update({"proje": pid, "hikaye_tur": "kare"})
        S._sql("UPDATE isler SET zincir=?, ek=? WHERE id=?", (json.dumps(z, ensure_ascii=False), json.dumps(ek, ensure_ascii=False), is_id))
    oran = (kare_adimlari[0].get("oran") if kare_adimlari else None) or "9:16"
    p = {"id": pid, "olusturma": r["olusturma"], "metin": metin, "karakterler": [], "stil": None, "oran": oran,
         "plan": {"baslik": j.get("baslik") or "Filmim", "oyuncular": [], "sahneler": sahneler, "notlar": []},
         "kareler": {}, "islenen": {}}
    _proje_yaz(p)
    return proje_getir(pid)


@router.post("/api/hikaye/kurtar/{is_id}")
def kurtar_api(is_id: str):
    return projeyi_kurtar(is_id)



# ---------------- Sahneler arası tutarlılık denetimi (abonelik, ücretsiz, görerek) ----------------
DENETIM_TALIMATI = """You are a film continuity supervisor. You get the FIRST FRAMES of consecutive shots of one short film, in
order (image 1 = shot 1 …), plus the plan text of each shot. The shots will be animated and cut together, so any jump
between consecutive frames will be visible.
Check consecutive pairs for: people or vehicles that switch sides or jump from in front of to behind someone without a
shot that moves them; the camera crossing the action line (left/right flipped, landmark suddenly on the other side);
the set changing (café front, street, river, landmark position); clothes, hair, faces, props or light changing; people
present who should not be there yet or missing who should be there; things that contradict the shot's own text.
DIRECTION: for each frame, read the shot's "action during the shot": can the people in the frame do it by simply
continuing the way they face/move? If the frame shows them facing the camera but the action has them run away from it
(or the opposite), the video model will spin them around — report it and fix the first frame so the pose matches the
motion. In a chase everyone must keep the same screen direction across shots.
DIALOGUE: if a shot has a spoken line, the speaker's face must be clearly visible (medium shot or closer, mouth not
covered) so lip sync works.
If identity photos of saved people are attached after the frames, also check that each saved person (@Name) looks like
THEIR photos in every frame (face, hair, headscarf, build) — a generic or different-looking face is a real problem.
Ignore normal framing changes (wide → close-up) and motion the previous shot's action explains.
Report only real, visible problems, at most one per shot, most serious first. For each, "duzeltme" is a COMPLETE new
English first-frame description for that shot (self-contained: place, light, every visible person's appearance and exact
position relative to the camera) that fixes it while staying consistent with the shots around it.
Return ONLY JSON: {"sorunlar": [{"sahne": <shot number starting at 1>, "sorun": "simple Turkish, what is wrong and why it
will look odd in the video", "duzeltme": "..."}], "genel": "one short Turkish sentence summary"}"""


@router.post("/api/hikaye/denetle")
def denetle(govde: dict):
    import abonelik
    plan, kareler = govde.get("plan") or {}, govde.get("kareler") or []
    sahneler = plan.get("sahneler") or []
    if len(kareler) != len(sahneler) or len(kareler) < 2 or not all(kareler):
        raise HTTPException(400, "Denetim için bütün sahnelerin karesi hazır olmalı.")
    if abonelik.kaynak() != "abonelik":
        raise HTTPException(400, "Tutarlılık denetimi için Ayarlar'da 'Aboneliğimden' seçili olmalı (ücretsiz).")
    metin = (f"Fixed set layout: {plan.get('mekan') or '(not given)'}\n" +
             "\n".join(f"Shot {n + 1}: {s.get('kare', '')}" + (f" | positions: {s['yerlesim']}" if s.get("yerlesim") else "")
                       + (f" | action during the shot: {s.get('hareket', '')}")
                       + (f" | spoken line by {s['replik']['kim']}: \"{s['replik']['metin']}\"" if s.get("replik") else "")
                       for n, s in enumerate(sahneler)))
    sahte = json.dumps({"sorunlar": [{"sahne": 2, "sorun": "Sahte denetim: adamlar bir önceki karede önde, burada arkada.",
                                      "duzeltme": sahneler[1].get("kare", "") + " (fixed positions)"}], "genel": "Sahte denetim."},
                       ensure_ascii=False)
    kareler = list(kareler)[:10]
    gorseller = list(kareler)
    for kid, etiket, _ in _etiketler(govde.get("karakterler") or [])[:3]:
        foto = (S._karakter_oku(kid).get("gorseller") or [None])[0]
        if foto:
            gorseller.append(foto)
            metin += f"\nImage {len(gorseller)}: identity photo of {etiket} (not a film frame)."
    sec = abonelik.secim()
    r = abonelik.sor(DENETIM_TALIMATI, [{"rol": "user", "metin": metin, "gorseller": gorseller}],
                     sec["saglayici"], "sonnet" if sec["saglayici"] == "claude" else sec["model"], sahte=lambda: sahte, zaman=240)
    j = _json_ayikla(r["metin"])
    sorunlar = []
    for x in j.get("sorunlar") or []:
        try:
            n = int(x.get("sahne")) - 1
        except (TypeError, ValueError):
            continue
        if 0 <= n < len(sahneler) and x.get("duzeltme"):
            sorunlar.append({"sahne": n, "sahne_id": sahneler[n].get("id"), "sorun": str(x.get("sorun") or "").strip(),
                             "duzeltme": str(x["duzeltme"]).strip()})
    return {"sorunlar": sorunlar, "genel": str(j.get("genel") or "").strip(), "anahtar": "|".join(kareler)}
