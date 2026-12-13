"""🚦 Kapı (PLAN_STUDYO.md · B): geçmeyen plan ücretli adıma gönderilemez.

Sıra: kesin kod onarımları (zaman boşlukları, yasak kelimeler, kısa konuşma çekimi, kullanılmayan oyuncu…) →
yerel kesin denetim (film.mantik_denetle) → yerel temizse yapay zekâ mantık/süreklilik denetimi (abonelik, ücretsiz) →
sorun varsa yalnız sorunlu parçaları modele yeniden yazdır (en çok 3 tur; sorun azalmıyorsa dur) → geçen plan mühürlenir.
Mühür = planın yalnız modele giden alanlarının özeti; Türkçe özet/başlık değişince bozulmaz, model metni değişince bozulur.
İstem kapısı (istem_denetle): modele giden SON metin denetlenir."""
import copy
import datetime
import hashlib
import json
import re
import time

from fastapi import APIRouter, HTTPException

import film
import sunucu as S

router = APIRouter()
HEDEFLI_EN_COK = 2     # genel turlardan sonra hedefli (tek çekim) onarım denemesi
EN_COK_TUR = 2         # onarım turu (her tur TEK model çağrısı); hedef: tipik plan ≤ 4 çağrıda yeşil
# İstem uzunluk sınırları — yalnız belgelenmiş olanlar (uydurma yok):
#   WaveSpeed MAGI-2 image-to-video: prompt 0–15000 karakter (wavespeed.ai/docs, sand-ai/magi-2/image-to-video).
#   fal Seedance 2.5 şeması prompt için sınır vermiyor (veri/onbellek/sema_bytedance_seedance_2_5_*) → None.
ISTEM_SINIRI = {"magi2": 15000, "seedance": None}
MUHUR_YOK = "Bu plan kontrolden geçmedi (ya da kontrolden sonra değişti); önce Kontrol adımını çalıştır."


def _klasor():
    k = S.VERI / "kapi"
    k.mkdir(parents=True, exist_ok=True)
    return k


# ---------------- mühür ----------------
def _n(x):
    if isinstance(x, str):
        return re.sub(r"\s+", " ", x).strip()
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, (int, float)):
        return round(float(x), 2)
    if isinstance(x, list):
        return [_n(v) for v in x]
    if isinstance(x, dict):
        return {k: _n(v) for k, v in sorted(x.items())}
    return str(x)


def _model_alanlari(plan):
    """Yalnız modele (istem/kare/ses) giden alanlar. ozet, merak, baslik, kanca, notlar, Türkçe tarifler, id dışarıda."""
    def secim(d, alanlar):
        return {k: d.get(k) for k in alanlar if isinstance(d, dict) and d.get(k) not in (None, "", [], {})}

    def cekim(c):
        r = c.get("replik") if isinstance(c.get("replik"), dict) else None
        return {**secim(c, ("bas", "son", "kadraj", "kamera", "aksiyon", "tepki", "degisim")),
                "replik": {**secim(r, ("kim", "metin", "ton")), **({"ekranda": False} if r.get("ekranda") is False else {})}
                if r and r.get("metin") else None}
    return _n({
        "motor": plan.get("motor"), "muzik": plan.get("muzik"),
        "oyuncular": [secim(o, ("ad", "etiket", "gorunus", "cinsiyet", "ses_id", "yuz_kapali")) for o in plan.get("oyuncular") or []],
        "mekanlar": [{"ad": m.get("ad"), "tarif": m.get("tarif_en") or m.get("tarif"), **secim(m, ("noktalar", "yakin"))}
                     for m in plan.get("mekanlar") or [] if isinstance(m, dict)],
        "esyalar": [{"ad": e.get("ad"), "tarif": e.get("tarif_en") or e.get("tarif")} for e in plan.get("esyalar") or [] if isinstance(e, dict)],
        # dünya defterli planda durum koddan yazılır (dunya + degisim'den, belirlenimci): mühre ikisi de girer, tutarlı.
        "sahneler": [{**secim(s, ("mekan", "sure", "devam", "yerlesim", "durum", "kare", "ses", "kostum", "dunya")),
                      "flashback": secim(s.get("flashback"), ("zaman", "tarif", "sure")) if isinstance(s.get("flashback"), dict) else None,
                      "cekimler": [cekim(c) for c in s.get("cekimler") or [] if isinstance(c, dict)]}
                     for s in plan.get("sahneler") or [] if isinstance(s, dict)]})


def muhur(plan) -> str:
    return hashlib.sha256(json.dumps(_model_alanlari(plan or {}), ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:32]


def muhurlu_mu(plan) -> bool:
    return bool(plan and plan.get("sahneler")) and (_klasor() / f"{muhur(plan)}.json").exists()


def _muhurle(plan, **ek):
    m = muhur(plan)
    (_klasor() / f"{m}.json").write_text(json.dumps({"muhur": m, "zaman": datetime.datetime.now().isoformat(timespec="seconds"),
                                                     "baslik": plan.get("baslik"), **ek}, ensure_ascii=False))
    return m


def zorunlu(plan):
    """Ücretli adımdan önce çağrılır: mühürsüz (ya da kesin kurallara artık uymayan) plan → 409."""
    if not muhurlu_mu(plan):
        raise HTTPException(409, MUHUR_YOK)
    if yerel_tam(plan):
        raise HTTPException(409, "Bu plan kurallara uymuyor; önce Kontrol adımını yeniden çalıştır.")


# ---------------- yerel denetim ----------------
def _cevir(x):
    n = x["sahne"] + 1 if x["sahne"] >= 0 else 0
    return {"sahne": n, "sahne_id": x.get("sahne_id"), "tur": x["tur"],
            "sorun": (f"Parça {n}: " if n else "") + x["sorun"][0].upper() + x["sorun"][1:], "oneri": x["oneri"], "_yerel": True}


def yerel(plan, senaryo=None):
    out = []
    for x in film.mantik_denetle(plan) + film.olay_denetle(plan, senaryo):
        y = _cevir(x)
        y["cekim"] = x.get("cekim")
        out.append(y)
    return out


def istem_sorunlari(plan):
    """Zincirin kullanacağı GERÇEK istemler (film.magi_prompt ve seedance_prompt) üretilip istem kapısından geçirilir:
    plan kapısının yeşil dediği plan istem kapısına takılmasın."""
    out = []
    for k, s in enumerate(plan.get("sahneler") or []):
        try:
            istemler = [("magi2", film.magi_prompt(plan, s, onceki_son_kare=k > 0)),
                        ("seedance", film.seedance_prompt(plan, s, [], 1, bool(s.get("devam")) and k > 0, [], "a"))]
        except Exception as e:     # bozuk alan: istem kurulamıyor
            out.append({"sahne": k + 1, "sahne_id": s.get("id"), "tur": "istem", "cekim": None, "_yerel": True,
                        "sorun": f"Parça {k + 1}: yapay zekâya gidecek tarif kurulamadı ({type(e).__name__}).",
                        "oneri": "Parçanın çekimlerini yeniden yazdır."})
            continue
        for motor, metin in istemler:
            for x in istem_denetle(metin, None, plan, k, motor=motor):
                x.update(cekim=None, _yerel=True)
                if x not in out:
                    out.append(x)
    return out


def yerel_tam(plan, senaryo=None):
    """Kesin (modelsiz) denetimlerin hepsi: plan kuralları + senaryo olay eşlemesi + gerçek istemler."""
    y = yerel(plan, senaryo)
    return y if y else istem_sorunlari(plan)


# ---------------- kesin kod onarımları ----------------
def _zaman_duzelt(cek, sure):
    try:
        cek.sort(key=lambda c: float(c.get("bas") or 0))
        bas = [float(c.get("bas") or 0) for c in cek]
    except (TypeError, ValueError):
        bas = [sure * k / len(cek) for k in range(len(cek))]
    for k, c in enumerate(cek):
        c["bas"] = 0.0 if k == 0 else cek[k - 1]["son"]
        c["son"] = round(max(bas[k + 1] if k + 1 < len(cek) else sure, c["bas"] + 0.5), 2)
    if cek[-1]["son"] > sure:   # sığmadı: orantılı sıkıştır
        oran = sure / cek[-1]["son"]
        for c in cek:
            c["bas"], c["son"] = round(c["bas"] * oran, 2), round(c["son"] * oran, 2)
    cek[-1]["son"] = float(sure)


def _gerek(c):
    r = c.get("replik") if isinstance(c.get("replik"), dict) else None
    if not r or not str(r.get("metin") or "").strip():
        return film.CEKIM_EN_AZ
    return max(film.REPLIK_EN_AZ, round(len(str(r["metin"]).split()) / film.KONUSMA_HIZI, 1))


def _replik_uzat(cek):
    """Konuşma çekimi kısaysa komşu çekimden zaman al (komşu kendi en azının altına düşmez)."""
    degisti = False
    for k, c in enumerate(cek):
        konusma = isinstance(c.get("replik"), dict) and str(c["replik"].get("metin") or "").strip()
        eksik = _gerek(c) - (c["son"] - c["bas"])
        if not konusma or eksik <= 0.05:
            continue
        if k + 1 < len(cek):
            x = cek[k + 1]
            al = round(max(0.0, min(eksik, (x["son"] - x["bas"]) - _gerek(x))), 2)
            if al > 0:
                c["son"] = x["bas"] = round(c["son"] + al, 2)
                eksik -= al
                degisti = True
        if eksik > 0.05 and k > 0:
            x = cek[k - 1]
            al = round(max(0.0, min(eksik, (x["son"] - x["bas"]) - _gerek(x))), 2)
            if al > 0:
                c["bas"] = x["son"] = round(c["bas"] - al, 2)
                degisti = True
    return degisti


def kod_onar(plan):
    """Modelsiz, kesin onarımlar. (yeni plan, [{sahne, ne}])."""
    plan = copy.deepcopy(plan)
    ne = []
    sahneler = [s for s in plan.get("sahneler") or [] if isinstance(s, dict)]
    kalan = []
    for o in plan.get("oyuncular") or []:
        if isinstance(o, dict) and not any(film._gecer(film._ad(o), film._parca_metni(s)) for s in sahneler):
            ne.append({"sahne": 0, "ne": f"'{o.get('ad') or film._ad(o)}' hiçbir parçada görünmüyordu; oyuncu listesinden çıkardım."})
        else:
            kalan.append(o)
    if "oyuncular" in plan:
        plan["oyuncular"] = kalan
    for n, s in enumerate(sahneler, 1):
        cek = [c for c in s.get("cekimler") or [] if isinstance(c, dict)]
        try:
            sure = float(s.get("sure"))
        except (TypeError, ValueError):
            sure = None
        if sure is not None and sure < film.MOTOR_SURE[0]:
            s["sure"] = sure = film.MOTOR_SURE[0]
            ne.append({"sahne": n, "ne": f"Parça {n}: süreyi en az {film.MOTOR_SURE[0]} sn'ye çıkardım."})
        if cek and sure is not None:
            once = json.dumps([(c.get("bas"), c.get("son")) for c in cek])
            _zaman_duzelt(cek, sure)
            if json.dumps([(float(c["bas"]), float(c["son"])) for c in cek]) != \
                    json.dumps([(float(b or 0), float(e or 0)) for b, e in json.loads(once)]):
                ne.append({"sahne": n, "ne": f"Parça {n}: çekim zamanlarını baştan sona boşluksuz dizdim."})
            if _replik_uzat(cek):
                ne.append({"sahne": n, "ne": f"Parça {n}: konuşma çekimini uzattım; konuşanın yüzü en az 2 sn görünecek."})
            s["cekimler"] = cek
        yasak = False
        for k in ("durum", "kare", "yerlesim"):
            if isinstance(s.get(k), str) and film.YASAK.search(s[k]):
                s[k], yasak = film.temizle(s[k]), True
        for c in cek:
            for k in ("aksiyon", "kamera", "tepki"):
                if isinstance(c.get(k), str) and film.YASAK.search(c[k]):
                    c[k], yasak = film.temizle(c[k]), True
            r = c.get("replik")
            if isinstance(r, dict) and isinstance(r.get("metin"), str) and (film._REPLIK_TIRNAK.search(r["metin"]) or film._EMOJI.search(r["metin"])):
                r["metin"] = re.sub(r"\s{2,}", " ", film._EMOJI.sub("", film._REPLIK_TIRNAK.sub("", r["metin"]))).strip()
                ne.append({"sahne": n, "ne": f"Parça {n}: konuşmadaki tırnak/emoji işaretlerini sildim."})
        if yasak:
            ne.append({"sahne": n, "ne": f"Parça {n}: görüntüyü yapay gösteren kelimeleri ('perfect', '8k' gibi) sildim."})
    for n, i in film.replik_bayraklari(plan):
        ne.append({"sahne": n, "ne": f"Parça {n}: {i}. çekimde konuşanın yüzü kapalı; konuşmayı maske arkasından ses yaptım "
                                     "(dudak eşlemeye gitmez, dinleyenin yüzü görünür)."})
    if film.dunya_var(plan):      # dünya defteri: başlangıç durumları koddan (model yazmaz, elle değişmiş olsa da)
        once = [s.get("durum") for s in sahneler]
        film.dunya_uygula(plan)
        for n, (a, s) in enumerate(zip(once, sahneler), 1):
            if a and re.sub(r"\s+", " ", a).strip() != s.get("durum"):
                ne.append({"sahne": n, "ne": f"Parça {n}: başlangıç durumunu dünya defterinden yeniden yazdım."})
    return plan, ne


# ---------------- yapay zekâ: mantık denetimi ve onarım ----------------
KAPI_DENETIM_TALIMATI = """You are the last check of a SHOT PLAN before money is spent. The STORY itself was already approved by a
separate story check: NEVER criticise the story, motivations, emotions, pacing or taste ("his softening is weak", "the
stakes are low" are FORBIDDEN here). The video model takes every word literally and remembers nothing between parts.
Check ONLY these three things, with the SAME standard every time:
(a) STORY FIDELITY - if a STORY is given (each shot has "olay" = the event it shows; code already checked that every
    event has a shot and the order): the REQUIRED content of each event is visible in its shots. If the STORY has
    "zorunlu" (a MUST SHOW list per event, parallel to "olaylar"), that list IS the required content - nothing more.
    Otherwise: its spoken line, every setup and payoff tied to that event (e.g. "she hugs her daughter"), its main action.
    The action of a required item keeps ITS STRENGTH: "they drag her toward the van" is not "he pulls her up by the
    wrist" - a weakened required action is blocking. Other details of an event may be left out for time - that is NOT an error. Every setup is shown
    before its payoff; the CAUSE of each event ("why") is visible in its shots or before them.
(b) CONTINUITY - between and inside parts: who is where and in which posture; which object is in whose hand (an object
    "held" must have been picked up or be held in that part's "durum"; left/right hand stays the same unless a shot moves
    it); a toppled/broken/fallen thing stays so; a person or animal far away cannot be close in the next shot without a
    shot of it coming closer; the next part's "durum" matches how the previous part ENDED.
    PART BOUNDARY (always blocking): the next part is generated from the LAST FRAME of the previous part. Blocking if
    anything changes off camera between parts (someone moved, an object changed hands or place without a shot showing
    it), or if the previous part's last shot does not show everyone and every key object named in the next "durum".
    NO OFF-CAMERA MOVES INSIDE A PART (blocking): a person, vehicle or object that is somewhere else in a later shot must
    be seen moving there in a shot (e.g. the waiter is beside the table, later at the door, never seen walking; a man
    crosses a whole room and opens a door within 2 s); everything that entered gets an end (the van leaves on screen
    or stays, written in "durum").
(c) FILMABILITY - every shot shows something the camera can see: an inner feeling ("bittersweet tightness", "he realizes")
    must be a visible action instead; the gaze direction of a speaker is clear; a shot gives its subject ONE main action
    plus at most its immediate result (three or more separate actions in one shot is an error).
If CHANGED SHOTS are listed, this is a re-check after a repair: look ONLY at the changed shots, their direct neighbours
and the "durum" of changed parts; everything else already passed - do not reopen it, do not find new taste issues there.
"sorunlar" (blocking) = a definite violation of (a), (b) or (c) only. Anything else you notice goes to "oneriler" (not
blocking). Each part has a fixed time budget (given below): never ask to ADD shots beyond it - ask to SIMPLIFY or DROP a
decorative action instead. Write "sorun" and "oneri" in simple everyday Turkish for a non-technical person (no words like
prompt, model, JSON, field). "cekim" = shot number inside the part, or null.
Return ONLY JSON: {"sorunlar": [{"sahne": <part number from 1, 0 = whole film>, "cekim": <n or null>, "olcut": "a|b|c",
"sorun": "...", "oneri": "concrete fix"}], "oneriler": [{"sahne": <n>, "cekim": <n or null>, "sorun": "...", "oneri": "..."}]}"""

_B_ESKI = KAPI_DENETIM_TALIMATI[KAPI_DENETIM_TALIMATI.index("(b) CONTINUITY"):KAPI_DENETIM_TALIMATI.index("(c) FILMABILITY")]

# Dünya defterli plan (faz 8): yer/el/giriş-çıkış/parça sınırı KODLA kesin denetlendi → denetçinin (b)'si daralır:
# yalnız "çekim metni ile degisim verisi aynı şeyi mi söylüyor".
_B_DUNYA = """(b) TEXT = DATA - this plan has a WORLD BOOK: places have spots ("noktalar", near pairs "yakin"), part 1 and every
    new place have "dunya" (who/what is where at the first frame), every shot has "degisim" (what is different at the END
    of the shot). Code already simulated it and checked positions, distances, hands, entries/exits and part boundaries
    exactly, and code WROTE every "durum" from it - do NOT re-check those and never ask to edit "durum". Check ONLY that
    each shot's "aksiyon" (and "tepki") and its "degisim" say the same thing: blocking if the text shows a move, a
    pick-up / drop / hand-over, a fall or getting up, a thing breaking or tipping, an entry or an exit that is NOT in that
    shot's "degisim", or if "degisim" has a change the text does not show; also blocking if "kare" contradicts the
    world at the first frame. A look, a line, a smile or a gesture needs no "degisim".
"""
KAPI_DENETIM_TALIMATI_DUNYA = KAPI_DENETIM_TALIMATI.replace(_B_ESKI, _B_DUNYA)

ONARIM_TALIMATI = """You repair specific PARTS of a short-film plan so that it passes a strict rule check. You get the whole
plan (parts numbered from 1), the problems found (in Turkish, per part; part 0 = the whole film), each part's TIME BUDGET,
and maybe the STORY the plan must follow.
- Rewrite ONLY the parts that have problems. Fix every listed problem completely, and do not create new ones.
- TIME BUDGET IS HARD: a part of S seconds has at most floor(S / 2.5) shots; every shot lasts at least 2 s (a shot with a
  spoken line at least 2.5 s and long enough for the words, ~2.5 Turkish words per second); shots cover 0..S without gaps.
  One shot = ONE visible action (plus at most its immediate result), "aksiyon" at most 25 words.
  If the actions do not fit, SIMPLIFY: keep the action that carries the story event, DROP decoration (glances, small
  gestures, extra reactions). Never squeeze several actions into one shot, never make 1-second shots. "Split the shot"
  is only allowed if the budget still holds afterwards.
- Keep every shot's "olay" (story event number). NEVER drop a story event or its required content (the story's
  "zorunlu" MUST SHOW list for that event; without it: its spoken line and the setups/payoffs tied to it): if time is short, drop the other details of the event. Every event keeps at least one shot, in
  order; you may move a shot from an event with spare shots to an event whose required content does not fit.
- Keep what is not part of a problem: the same place ("mekan"), the same story beats, the same Turkish dialogue lines word
  for word, people named exactly as in "oyuncular" (etiket). Keep "sure".
- Objects: anything held must be picked up on screen or be in that hand in "durum" (a weapon carried all along goes
  in the person's "gorunus", then it exists from his first frame); mention left/right hand only when
  needed and keep it identical everywhere. Inner feelings become visible actions.
- If your rewrite changes how a part ENDS (who is where, what is held / toppled / on the ground), give the NEXT part's new
  "durum" in "sonraki_durum" so the chain stays true.
- Problems for part 0 (people, places, props, music): return the complete corrected lists in "genel".
- "degisiklik": for each change one short sentence in simple everyday Turkish for a non-technical person (what changed in
  the film, e.g. "Parça 1'de dedenin kuşlara yem attığı çekimi sadeleştirdim; 1 saniyelik çekimleri birleştirdim.").
Return ONLY JSON: {"parcalar": [{"no": <part number>, "mekan": "...", "sure": 10, "yerlesim": "...", "durum": "...",
"kare": "...", "cekimler": [{"bas": 0, "son": 3, "kadraj": "...", "kamera": "...", "aksiyon": "...",
"replik": {"kim": "...", "metin": "Turkish", "ton": "..."} or null, "tepki": "...", "olay": 1}], "ses": {"yakin": "...",
"orta": "...", "uzak": "..."}, "ozet": "Turkish", "merak": "Turkish"}], "sonraki_durum": [{"no": <part number>, "durum": "..."}],
"genel": {"oyuncular": [...], "mekanlar": [...], "esyalar": [...]} or null, "degisiklik": [{"no": <n>, "ne": "..."}]}

THE PLAN RULES (the same ones the plan was written with):
"""


def _onarim_dunya(eski):
    """ONARIM_TALIMATI'nın dünya defterli sürümü: durum yazılmaz, süreklilik degisim/dunya ile onarılır."""
    degis = [
        ("""- Objects: anything held must be picked up on screen or be in that hand in "durum" (a weapon carried all along goes
  in the person's "gorunus", then it exists from his first frame); mention left/right hand only when
  needed and keep it identical everywhere. Inner feelings become visible actions.
- If your rewrite changes how a part ENDS (who is where, what is held / toppled / on the ground), give the NEXT part's new
  "durum" in "sonraki_durum" so the chain stays true.""",
         """- WORLD BOOK: continuity is data. Fix positions, hands, entries/exits with each shot's "degisim" (what is different at
  the END of the shot; [] if nothing) and, for part 1 or a part in a new place, its "dunya". A spot id must exist in
  that place's "noktalar"; to make two spots crossable in one short shot add the pair to "yakin" (return the place in
  "genel.mekanlar" with its full "noktalar" and "yakin"). NEVER write "durum": code writes it from the world book, and
  the next part starts automatically where your rewrite ends. The text of a shot and its "degisim" say the same thing.
  A weapon carried all along is in the owner's "elinde" in "dunya", never in "gorunus". Inner feelings become visible actions."""),
        ("""Return ONLY JSON: {"parcalar": [{"no": <part number>, "mekan": "...", "sure": 10, "yerlesim": "...", "durum": "...",
"kare": "...", "cekimler": [{"bas": 0, "son": 3, "kadraj": "...", "kamera": "...", "aksiyon": "...",
"replik": {"kim": "...", "metin": "Turkish", "ton": "..."} or null, "tepki": "...", "olay": 1}], "ses": {"yakin": "...",
"orta": "...", "uzak": "..."}, "ozet": "Turkish", "merak": "Turkish"}], "sonraki_durum": [{"no": <part number>, "durum": "..."}],""",
         """Return ONLY JSON: {"parcalar": [{"no": <part number>, "mekan": "...", "sure": 10, "dunya": [...] (part 1 / new place only),
"kare": "...", "cekimler": [{"bas": 0, "son": 3, "kadraj": "...", "kamera": "...", "aksiyon": "...",
"replik": {"kim": "...", "metin": "Turkish", "ton": "..."} or null, "tepki": "...", "olay": 1, "degisim": [...]}],
"ses": {"yakin": "...", "orta": "...", "uzak": "..."}, "ozet": "Turkish", "merak": "Turkish"}],"""),
    ]
    for a, b in degis:
        assert a in eski, a[:50]
        eski = eski.replace(a, b)
    return eski


ONARIM_TALIMATI_DUNYA = _onarim_dunya(ONARIM_TALIMATI)


def _butce_metni(plan):
    satir = []
    for n, s in enumerate(plan.get("sahneler") or [], 1):
        try:
            sure = float(s.get("sure"))
        except (TypeError, ValueError):
            continue
        k = film.cekim_butcesi(sure)
        satir.append(f"- part {n}: {sure:g} s -> at most {k} shots / {k} visible actions (now {len(s.get('cekimler') or [])} shots)")
    return "\nTIME BUDGET PER PART:\n" + "\n".join(satir) if satir else ""


def _sor(talimat, metin, sahte, ad="", kayit=None):
    import abonelik
    if abonelik.kaynak() != "abonelik":
        raise HTTPException(400, "Kontrol için Ayarlar'da 'Aboneliğimden' seçili olmalı (ücretsiz).")
    sec = abonelik.secim()
    t0 = time.time()
    r = abonelik.sor(talimat, [{"rol": "user", "metin": metin, "gorseller": []}], sec["saglayici"],
                     "sonnet" if sec["saglayici"] == "claude" else sec["model"], sahte=sahte, zaman=300)
    if kayit is not None:
        kayit.append({"ad": ad, "sn": round(time.time() - t0, 1)})
    m = re.search(r"\{.*\}", r.get("metin") or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def _plan_metni(plan):
    ozet = {k: plan.get(k) for k in ("baslik", "oyuncular", "mekanlar", "esyalar")}
    ozet["sahneler"] = [{"no": n, **{k: s.get(k) for k in ("ozet", "mekan", "sure", "devam", "yerlesim", "durum", "dunya", "kare",
                                                              "cekimler", "ses", "merak", "flashback") if k in s}}
                        for n, s in enumerate(plan.get("sahneler") or [], 1)]
    return json.dumps(ozet, ensure_ascii=False)


def _senaryo_metni(senaryo):
    if not isinstance(senaryo, dict):
        return ""
    s = {k: senaryo.get(k) for k in ("tek_cumle", "olaylar", "nedenler", "zorunlu", "kurulum", "mantik") if senaryo.get(k)}
    return ("\nSTORY (the plan must show these events in this order; every setup must be paid off): "
            + json.dumps(s, ensure_ascii=False)) if s else ""


def _sahte_denetim(plan):
    """Sahte mod: parçada SAHTE_MANTIK geçiyorsa o parçada bir mantık sorunu (test için)."""
    sorun = [{"sahne": n, "sorun": "Sahte: süreklilik hatası.", "oneri": "Durumu önceki parçaya uydur."}
             for n, s in enumerate(plan.get("sahneler") or [], 1) if "SAHTE_MANTIK" in json.dumps(s, ensure_ascii=False)]
    for n, s in enumerate(plan.get("sahneler") or [], 1):     # SAHTE_INAT: genel onarım silmez, yalnız hedefli onarım siler
        for i, c in enumerate(s.get("cekimler") or [], 1):
            if "SAHTE_INAT" in json.dumps(c, ensure_ascii=False):
                sorun.append({"sahne": n, "cekim": i, "sorun": "Sahte: bu çekimde sebep görünmüyor.", "oneri": "Sebebi göster."})
    return json.dumps({"sorunlar": sorun, "oneriler": [{"sahne": 1, "sorun": "Sahte öneri.", "oneri": "İstersen kancayı güçlendir."}]},
                      ensure_ascii=False)


def ai_denetle(plan, senaryo=None, onceki=None, kayit=None, odak=None):
    """onceki: önceki turların bulguları (düzeldi mi bakılır). odak: {(parça, çekim)} değişen çekimler — varsa denetçi
    yalnız onlara + komşularına bakar ve odak dışı bulgular kodla öneriye indirilir (her tur taze göz = bitmeyen döngü)."""
    ek = ("\nPROBLEMS REPORTED IN EARLIER ROUNDS (the plan was repaired for them; check they are really fixed, judge "
          "by the same standard): " + json.dumps([x["sorun"] for x in onceki], ensure_ascii=False)) if onceki else ""
    if odak:
        ek += "\nCHANGED SHOTS (part, shot): " + ", ".join(f"({a}, {b or 'durum'})" for a, b in sorted(odak, key=lambda x: (x[0], x[1] or 0)))
    j = _sor(KAPI_DENETIM_TALIMATI_DUNYA if film.dunya_var(plan) else KAPI_DENETIM_TALIMATI, "PLAN: " + _plan_metni(plan) + _butce_metni(plan) + _senaryo_metni(senaryo) + ek,
             lambda: _sahte_denetim(plan), "denetim", kayit)
    sahneler = plan.get("sahneler") or []

    def liste(x):
        out = []
        for y in x or []:
            try:
                n = int(y.get("sahne") or 0)
            except (TypeError, ValueError, AttributeError):
                continue
            if 0 <= n <= len(sahneler) and str(y.get("sorun") or "").strip():
                try:
                    cek = int(y.get("cekim")) if y.get("cekim") not in (None, "", "null") else None
                except (TypeError, ValueError):
                    cek = None
                out.append({"sahne": n, "sahne_id": sahneler[n - 1].get("id") if n else None, "tur": "mantik", "cekim": cek,
                            "sorun": (f"Parça {n}: " if n and not str(y["sorun"]).startswith("Parça") else "") + str(y["sorun"]).strip(),
                            "oneri": str(y.get("oneri") or "").strip()})
        return out
    s, o = liste(j.get("sorunlar")), liste(j.get("oneriler"))
    if odak:
        yakin = _komsular(odak)
        kalan = []
        for x in s:
            (kalan if (x["sahne"], x.get("cekim")) in yakin or (x.get("cekim") is None and x["sahne"] in {a for a, _ in odak})
             or x["sahne"] == 0 and 0 in {a for a, _ in odak} else o).append(x)
        s = kalan
    return s, o


def _komsular(odak):
    out = set()
    for a, b in odak:
        out.add((a, b))
        if b:
            out.update({(a, b - 1), (a, b + 1)})
        else:
            out.update({(a, k) for k in range(1, 12)})     # durum değişti: parçanın tamamı
    return out


def _degisen(eski, yeni):
    """İki plan arasında modele giden alanı değişen çekimler {(parça, çekim)}; durum/genel değişimi (parça, None)."""
    out = set()
    if _model_alanlari({k: v for k, v in eski.items() if k != "sahneler"}) != _model_alanlari({k: v for k, v in yeni.items() if k != "sahneler"}):
        out.add((0, None))
    es, ys = eski.get("sahneler") or [], yeni.get("sahneler") or []
    for n, y in enumerate(ys, 1):
        e = es[n - 1] if n - 1 < len(es) else {}
        if any(e.get(k) != y.get(k) for k in ("durum", "mekan", "sure", "yerlesim", "kare", "dunya")):
            out.add((n, None))
        ec, yc = e.get("cekimler") or [], y.get("cekimler") or []
        for i, c in enumerate(yc, 1):
            d = ec[i - 1] if i - 1 < len(ec) else None
            if d is None or any(d.get(k) != c.get(k) for k in ("bas", "son", "kadraj", "kamera", "aksiyon", "replik", "tepki", "olay", "degisim")):
                out.add((n, i))
    return out


def _sahte_onarim(plan, sorunlu):
    """Sahte mod: sorunlu parçalardan SAHTE_* işaretlerini siler (test için)."""
    def temiz(x):
        if isinstance(x, str):
            return re.sub(r"\s{2,}", " ", x.replace("SAHTE_MANTIK", "").replace("SAHTE_YEREL", "")).strip()
        if isinstance(x, list):
            return [temiz(v) for v in x]
        if isinstance(x, dict):
            return {k: (v if k == "replik" else temiz(v)) for k, v in x.items()}
        return x
    return json.dumps({"parcalar": [{"no": n, **temiz(plan["sahneler"][n - 1])} for n in sorunlu if n],
                       "degisiklik": [{"no": n, "ne": f"Parça {n}: sahte onarım."} for n in sorunlu if n]}, ensure_ascii=False)


def _parca_birlestir(eski, yeni):
    alanlar = ("mekan", "sure", "yerlesim", "durum", "kare", "cekimler", "ses", "ozet", "merak", "flashback", "kostum", "dunya")
    s = {**eski, **{k: yeni[k] for k in alanlar if k in yeni and yeni[k] not in (None, "")}}
    bos_ozet = not (s.get("kare") or s.get("ozet"))
    if bos_ozet:
        s["ozet"] = "-"
    tek = film.sekans_duzelt({"sahneler": [s]})["sahneler"][0]
    tek["id"] = eski.get("id") or tek["id"]
    tek["devam"] = bool(eski.get("devam"))
    if bos_ozet:
        tek["ozet"] = ""
    for k in ("hareket", "replik", "efekt", "kamera"):    # eski arayüz alanları: önceden yoksa ekleme
        if k not in eski:
            tek.pop(k, None)
    return tek


HEDEFLI_TALIMATI = """You fix single SHOTS of a short-film shot plan. For each target you get the part's "durum" (state at its
first frame), the shot before, the target shot, the shot after, the story event it belongs to, and the problem (Turkish).
Rewrite ONLY the target shot so the problem is gone and nothing new breaks: same "bas"/"son", same "olay", same spoken
line word for word (if any), same people (exact names), consistent with "durum" and the neighbour shots (who is where, which
hand holds what, posture). ONE visible action for the main subject (a 2 s shot: 1 moving verb; 2.5-4.9 s: at most 2;
turning/looking and "-ing" words are not counted), at most 25 words, English, positive wording only (never no/not/without),
no inner feelings - only what the camera sees. If the problem is a missing reason, make the reason visible in this shot. "zorunlu" lists what this event MUST show
(setups/payoffs, spoken line): keep all of it; drop other details instead (a spoken line already covers one action).
An emptied container is "hangs flat and limp" / "turned inside out" (the word "empty" is forbidden: the model draws contents).
WORLD BOOK (when the shots have "degisim"): "durum" is the world at the START of the target shot (written by code); the
shot's "degisim" lists what is different at its END (positions as spot ids from "noktalar", "elinde" = full new list of
held objects, "girer"/"cikar"). Return the target's "degisim" too, saying exactly what your new text shows (unchanged
things are not written; [] if nothing changes). A far spot (not in "yakin") needs a shot of at least 4 s.
Return ONLY JSON: {"cekimler": [{"parca": <n>, "cekim": <n>, "aksiyon": "...", "tepki": "...", "kadraj": "...",
"kamera": "...", "degisim": [...] (only when the plan has a world book)}], "degisiklik": [{"no": <part>, "ne": "one short sentence in simple Turkish"}]}"""


def zorunlu_icerik(senaryo, o):
    """Olayın atılamaz içeriği: senaryodaki `zorunlu[o-1]` (senaryo ajanı yazar); yoksa kurulum/karşılıktan türetilir."""
    if not isinstance(senaryo, dict) or not o:
        return []
    z = senaryo.get("zorunlu")
    if isinstance(z, list) and o <= len(z) and isinstance(z[o - 1], list) and z[o - 1]:
        return [str(x) for x in z[o - 1] if str(x).strip()]
    kur = [k for k in senaryo.get("kurulum") or [] if isinstance(k, dict)]
    return [x for x in [k.get("kurulum") for k in kur if k.get("kurulum_olay") == o]
            + [k.get("karsilik") for k in kur if k.get("karsilik_olay") == o] if x]


def hedefli_onar(plan, sorunlar, senaryo=None, kayit=None):
    """Kalan çekim sorunlarını TEK çağrıda, yalnız o çekimleri yeniden yazdırarak giderir (komşular + durum bağlam)."""
    hedef = [x for x in sorunlar if x.get("cekim") and x.get("sahne")]
    sahneler = plan.get("sahneler") or []
    olaylar = (senaryo or {}).get("olaylar") or [] if isinstance(senaryo, dict) else []
    nedenler = (senaryo or {}).get("nedenler") or [] if isinstance(senaryo, dict) else []
    parcalar = []
    for x in hedef:
        n, i = x["sahne"], x["cekim"]
        if not (1 <= n <= len(sahneler)):
            continue
        cek = sahneler[n - 1].get("cekimler") or []
        if not (1 <= i <= len(cek)):
            continue
        o = film._olay_no(cek[i - 1].get("olay"))
        zorunlu = zorunlu_icerik(senaryo, o)
        durum = (film.dunya_metni(plan, n - 1, i - 1 if i > 1 else "bas") if film.dunya_var(plan) else sahneler[n - 1].get("durum"))
        parcalar.append({"parca": n, "cekim": i, "durum": durum, "zorunlu": [z for z in zorunlu if z],
                         "onceki": cek[i - 2] if i >= 2 else None, "hedef": cek[i - 1], "sonraki": cek[i] if i < len(cek) else None,
                         "olay": (olaylar[o - 1] if o and o <= len(olaylar) else None),
                         "neden": (nedenler[o - 1] if o and o <= len(nedenler) else None),
                         "sorun": x["sorun"], "oneri": x.get("oneri")})
    if not parcalar:
        return None, []
    yerler = ""
    if film.dunya_var(plan):
        yerler = "\nPLACES: " + json.dumps([{k: m.get(k) for k in ("ad", "noktalar", "yakin")} for m in plan.get("mekanlar") or []
                                            if isinstance(m, dict)], ensure_ascii=False)
    j = _sor(HEDEFLI_TALIMATI, "PEOPLE: " + json.dumps([film._ad(o) for o in plan.get("oyuncular") or []], ensure_ascii=False) + yerler
             + "\nTARGETS: " + json.dumps(parcalar, ensure_ascii=False),
             lambda: _sahte_hedefli(parcalar), "hedefli", kayit)
    yeni = copy.deepcopy(plan)
    degisen = set()
    for c in j.get("cekimler") or []:
        try:
            n, i = int(c.get("parca")), int(c.get("cekim"))
            hedef_c = yeni["sahneler"][n - 1]["cekimler"][i - 1]
        except (TypeError, ValueError, AttributeError, IndexError, KeyError):
            continue
        if (n, i) not in {(x["parca"], x["cekim"]) for x in parcalar}:
            continue
        for k in ("aksiyon", "tepki", "kadraj", "kamera"):
            if isinstance(c.get(k), str) and (c[k].strip() or k == "tepki"):
                hedef_c[k] = film.temizle(c[k].strip()) if k != "tepki" else c[k].strip()
        if isinstance(c.get("degisim"), list) and "degisim" in hedef_c or isinstance(c.get("degisim"), list) and film.dunya_var(plan):
            hedef_c["degisim"] = film._dunya_norm(c["degisim"], degisim=True)
        degisen.add(n)
    for n in degisen:     # eski arayüz alanı varsa güncel kalsın
        s = yeni["sahneler"][n - 1]
        if "hareket" in s:
            s["hareket"] = " ".join(c.get("aksiyon") or "" for c in s["cekimler"])[:600]
    ne = [{"sahne": int(d.get("no") or 0), "ne": str(d.get("ne")).strip()} for d in j.get("degisiklik") or []
          if isinstance(d, dict) and str(d.get("ne") or "").strip() and str(d.get("no") or "").isdigit() and int(d["no"]) in degisen]
    if degisen and not ne:
        ne = [{"sahne": n, "ne": f"Parça {n}'de sorunlu çekimi yeniden yazdım."} for n in sorted(degisen)]
    return (yeni if degisen else None), ne


def _sahte_hedefli(parcalar):
    return json.dumps({"cekimler": [{"parca": x["parca"], "cekim": x["cekim"],
                                     "aksiyon": re.sub(r"\s*SAHTE_(MANTIK|INAT)", "", str(x["hedef"].get("aksiyon") or "")).strip() or "stands still."}
                                    for x in parcalar],
                       "degisiklik": [{"no": x["parca"], "ne": f"Parça {x['parca']}: sahte hedefli onarım."} for x in parcalar]},
                      ensure_ascii=False)


def model_onar(plan, sorunlar, senaryo=None, kayit=None):
    """Yalnız sorunlu parçaları modele yeniden yazdırır; sonraki parçanın durumu zinciri korur."""
    sorunlu = sorted({x["sahne"] for x in sorunlar})
    liste = "\n".join(f"- part {x['sahne']}" + (f", shot {x['cekim']}" if x.get("cekim") else "") + f": {x['sorun']} → {x['oneri']}"
                      for x in sorunlar)
    dv = film.dunya_var(plan)
    j = _sor((ONARIM_TALIMATI_DUNYA + film.SEKANS_KURALLARI) if dv else (ONARIM_TALIMATI + film.SEKANS_KURALLARI_ESKI),
             f"PLAN: {_plan_metni(plan)}{_butce_metni(plan)}{_senaryo_metni(senaryo)}\nPROBLEMS (parts {sorunlu}):\n{liste}",
             lambda: _sahte_onarim(plan, sorunlu), "onarim", kayit)
    yeni = copy.deepcopy(plan)
    sahneler = yeni.get("sahneler") or []
    degisen = set()
    for p in j.get("parcalar") or []:
        try:
            n = int(p.get("no"))
        except (TypeError, ValueError, AttributeError):
            continue
        if n in sorunlu and 1 <= n <= len(sahneler):
            try:
                sahneler[n - 1] = _parca_birlestir(sahneler[n - 1], p)
                degisen.add(n)
            except HTTPException:
                continue
    for d in ([] if dv else j.get("sonraki_durum") or []):     # dünya defterinde sonraki parça kodla taşınır
        try:
            n = int(d.get("no"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 2 <= n <= len(sahneler) and (n - 1) in degisen and n not in degisen and str(d.get("durum") or "").strip():
            sahneler[n - 1]["durum"] = film.temizle(str(d["durum"]))
            degisen.add(n)
    g = j.get("genel") if isinstance(j.get("genel"), dict) and 0 in sorunlu else None
    if g:
        eski = {film._ad(o): o for o in yeni.get("oyuncular") or []}
        if isinstance(g.get("oyuncular"), list) and g["oyuncular"]:
            yeni["oyuncular"] = [{**eski.get(film._ad(o), {}), **o} for o in g["oyuncular"]
                                 if isinstance(o, dict) and (o.get("ad") or o.get("etiket"))]
        for k in ("mekanlar", "esyalar"):
            if isinstance(g.get(k), list) and g[k]:
                yeni[k] = [x for x in g[k] if isinstance(x, dict) and x.get("ad")]
        if yeni.get("mekanlar"):
            eski_m = {m.get("ad"): m for m in plan.get("mekanlar") or [] if isinstance(m, dict)}
            # model noktaları atladıysa eskisi kalır (noktasız mekân bütün dünyayı bozar)
            yeni["mekanlar"] = [film._mekan_norm({**({"noktalar": eski_m[m["ad"]].get("noktalar"), "yakin": eski_m[m["ad"]].get("yakin")}
                                                     if m.get("ad") in eski_m and not m.get("noktalar") else {}),
                                                  **{k: v for k, v in m.items() if v}})
                                for m in yeni["mekanlar"]]
        degisen.add(0)
    if dv:
        ss = yeni.get("sahneler") or []
        for n in range(1, len(ss)):      # aynı mekânda dunya yazılmaz (başlangıç = önceki parçanın sonu)
            if ss[n].get("mekan") == ss[n - 1].get("mekan"):
                ss[n].pop("dunya", None)
        film.dunya_uygula(yeni)
    ne = []
    for d in j.get("degisiklik") or []:
        try:
            n = int(d.get("no") or 0)
        except (TypeError, ValueError, AttributeError):
            continue
        if n in degisen and str(d.get("ne") or "").strip():
            ne.append({"sahne": n, "ne": str(d["ne"]).strip()})
    for n in sorted(degisen - {d["sahne"] for d in ne}):
        ne.append({"sahne": n, "ne": f"Parça {n}: kurala uymayan yerleri yeniden yazdım." if n else "Kişi/mekân listesini düzelttim."})
    return yeni, ne


# ---------------- kapı ----------------
def _hepsi(plan, senaryo, onceki=None, kayit=None, odak=None):
    """Önce kesin (yerel + gerçek istem; ücretsiz); temizse yapay zekâ denetimi."""
    y = yerel_tam(plan, senaryo)
    if y:
        return y, [], False
    s, o = ai_denetle(plan, senaryo, [x for x in onceki or [] if not x.get("_yerel")], kayit, odak)
    return s, o, True


def _agirlik(sorunlar):
    return (1 if any(x.get("_yerel") for x in sorunlar) else 0, len(sorunlar))


SECENEK = {"cekimi_cikar": "Bu çekimi çıkar", "yine_de_onayla": "Yine de onayla", "duzenle": "Parçayı kendim düzelteyim",
           "yeniden_dene": "Bir daha düzeltmeyi dene"}


def _secenekler(x):
    s = []
    if x.get("cekim") and x.get("sahne"):
        s.append("cekimi_cikar")
    if x.get("tur") == "mantik" and not x.get("_yerel"):
        s.append("yine_de_onayla")
    if x.get("sahne"):
        s.append("duzenle")
    s.append("yeniden_dene")
    return [{"id": k, "etiket": SECENEK[k]} for k in s]


def _disari(sorunlar, secenekli=True):
    out = []
    for x in sorunlar:
        y = {k: v for k, v in x.items() if not k.startswith("_")}
        y.setdefault("cekim", None)
        if secenekli:
            y["secenekler"] = _secenekler(x)
        out.append(y)
    return out


@router.post("/api/kapi/denetle")
def denetle(govde: dict):
    plan = govde.get("plan") or {}
    if not plan.get("sahneler"):
        raise HTTPException(400, "Önce sahneleri oluştur.")
    senaryo = govde.get("senaryo")
    onar = govde.get("onar", True) is not False
    kayit, t0 = [], time.time()
    try:   # isteğe bağlı çağrı tavanı (maliyet/süre denetimi); None = sınırsız (en kötü 9)
        tavan = int(govde.get("en_cok_cagri")) if govde.get("en_cok_cagri") not in (None, "") else None
    except (TypeError, ValueError):
        tavan = None

    def yer(n):
        return tavan is None or len(kayit) + n <= tavan
    onarilanlar = []
    if onar:
        plan, onarilanlar = kod_onar(plan)
    sorunlar, oneriler, yz = _hepsi(plan, senaryo, kayit=kayit)
    ilk_tur = {"yerel": 0 if yz else len(sorunlar), "yz": len(sorunlar) if yz else None}
    turlar = 0
    ayrinti = []
    # İş planı (onarılan) ile en iyi plan ayrı tutulur: onarım YZ sorununu çözüp küçük bir kesin sorun (ör. uzun aksiyon)
    # getirdiyse aday atılmaz, bir sonraki tur onu düzeltir; dönen plan yine en iyisidir (11 Ara gerçek deneme).
    is_plan, is_sorun = plan, sorunlar
    gecmis = list(sorunlar)          # önceki turların bütün bulguları denetçiye gider
    while onar and is_sorun and turlar < EN_COK_TUR and yer(2):
        turlar += 1
        aday, ne = model_onar(is_plan, is_sorun, senaryo, kayit)
        aday, ne2 = kod_onar(aday)
        s2, o2, yz2 = _hepsi(aday, senaryo, gecmis, kayit, _degisen(is_plan, aday) if ilk_tur["yz"] is not None else None)
        gecmis += [x for x in s2 if x not in gecmis]
        if yz2 and ilk_tur["yz"] is None:
            ilk_tur["yz"] = len(s2)
        ayrinti.append({"tur": turlar, "yerel": 0 if yz2 else len(s2), "yz": len(s2) if yz2 else None,
                        "sorunlar": [x["sorun"][:160] for x in s2]})
        ayni = sorted(x["sorun"] for x in s2) == sorted(x["sorun"] for x in is_sorun)
        if ayni or len(s2) > len(is_sorun) + 1:      # hiç ilerleme yok ya da belirgin kötüleşme: dur
            break
        is_plan, is_sorun = aday, s2
        onarilanlar += ne + ne2
        if _agirlik(s2) <= _agirlik(sorunlar):     # eşitse en yenisi: önceki turun sorununu çözmüş plan
            plan, sorunlar, oneriler = aday, s2, o2
    # hedefli onarım: genel turlardan sonra kalan çekim(ler) tek tek yeniden yazılır; yerel + kısa YZ doğrulaması
    hedefli = 0
    h_plan, h_sorun, h_ne = plan, sorunlar, []
    while onar and h_sorun and hedefli < HEDEFLI_EN_COK and yer(2) and any(x.get("cekim") and x.get("sahne") for x in h_sorun):
        hedefli += 1
        aday, ne = hedefli_onar(h_plan, h_sorun, senaryo, kayit)
        if aday is None:
            break
        aday, ne2 = kod_onar(aday)
        s2 = yerel_tam(aday, senaryo)
        o2 = oneriler
        if not s2:
            s2, o2b = ai_denetle(aday, senaryo, gecmis, kayit, _degisen(plan, aday))
            o2 = oneriler + o2b
        ayrinti.append({"tur": f"hedefli {hedefli}", "yerel": sum(1 for x in s2 if x.get("_yerel")),
                        "yz": sum(1 for x in s2 if not x.get("_yerel")), "sorunlar": [x["sorun"][:160] for x in s2]})
        gecmis += [x for x in s2 if x not in gecmis]
        h_ne += ne + ne2
        if not s2 or not any(x.get("_yerel") for x in s2) and _agirlik(s2) <= _agirlik(sorunlar):
            plan, sorunlar, oneriler = aday, s2, o2
            onarilanlar += h_ne
            h_ne = []
        # yerel sorun getirdiyse bir sonraki deneme o adaydan, o sorunlarla sürer (aynı hatayı aynı yerden tekrarlamasın)
        h_plan, h_sorun = (aday, s2) if any(x.get("_yerel") for x in s2) else (plan, sorunlar)
    gecti = not sorunlar
    m = _muhurle(plan, turlar=turlar) if gecti else None
    return {"gecti": gecti, "plan": plan, "turlar": turlar, "muhur": m, "sorunlar": _disari(sorunlar),
            "onarilanlar": onarilanlar, "oneriler": _disari(oneriler, False), "ilk_tur": ilk_tur, "tur_ayrinti": ayrinti, "hedefli": hedefli,
            "sureler": {"cagrilar": kayit, "toplam": round(time.time() - t0, 1)}}


@router.post("/api/kapi/cekim-cikar")
def cekim_cikar(govde: dict):
    """'Bu çekimi çıkar': çekim silinir, süresi önceki (ilk çekimse sonraki) çekime eklenir. Plan döner; mühür bozulur →
    arayüz ardından yeniden Kontrol çalıştırır."""
    plan = copy.deepcopy(govde.get("plan") or {})
    try:
        n, c = int(govde.get("sahne")), int(govde.get("cekim"))
        s = plan["sahneler"][n - 1]
        cek = s["cekimler"]
        assert n >= 1 and 1 <= c <= len(cek)
    except Exception:
        raise HTTPException(400, "Böyle bir çekim yok.")
    if len(cek) == 1:
        raise HTTPException(400, "Parçanın tek çekimi çıkarılamaz; parçayı düzenle.")
    x = cek.pop(c - 1)
    if c - 1 > 0:
        cek[c - 2]["son"] = x["son"]
    else:
        cek[0]["bas"] = x["bas"]
    return {"plan": plan, "ne": f"Parça {n}: {c}. çekimi çıkardım; süresini komşu çekime verdim."}


@router.post("/api/kapi/muhurle")
def muhurle_api(govde: dict):
    """'Şuna sen karar ver': yalnız yapay zekânın bulduğu (tartışılabilir) sorunlar kaldıysa kullanıcı planı yine de onaylar.
    Kesin (yerel) kural ihlali varken mühür verilmez."""
    plan = govde.get("plan") or {}
    if not plan.get("sahneler"):
        raise HTTPException(400, "Önce sahneleri oluştur.")
    y = yerel_tam(plan)
    if y:
        raise HTTPException(409, "Planda hâlâ düzeltilmesi gereken yer var: " + " ".join(x["sorun"] for x in y[:3]))
    return {"muhur": _muhurle(plan, kullanici_onayi=True)}


@router.post("/api/kapi/durum")
def durum_api(govde: dict):
    plan = govde.get("plan") or {}
    return {"muhurlu": muhurlu_mu(plan), "muhur": muhur(plan)}


# ---------------- istem kapısı ----------------
_REF = re.compile(r"^@(Image|Video|Audio)\d+\b")
_ISTEM_YER_TUTUCU = re.compile(r"\{[^{}]*\}|\b(None|undefined|null|nan|NaN)\b")


def istem_denetle(metin, referanslar=None, plan=None, sahne=None, motor="magi2"):
    """Modele giden SON metni denetler → [{sahne, sahne_id, tur: "istem", sorun, oneri}].
    referanslar: {"Image": n, "Video": n, "Audio": n} (verilmezse sayı denetlenmez);
    plan + sahne (0'dan) verilirse kişi adları ayıklanır ve o parçada geçmeyen kişinin tarifi aranır."""
    out = []
    no = (sahne + 1) if isinstance(sahne, int) else 0
    sid = None
    if no and plan and 0 < no <= len(plan.get("sahneler") or []):
        sid = plan["sahneler"][no - 1].get("id")

    def ekle(sorun, oneri):
        x = {"sahne": no, "sahne_id": sid, "tur": "istem", "sorun": (f"Parça {no}: " if no else "") + sorun, "oneri": oneri}
        if x not in out:
            out.append(x)
    metin = metin or ""
    adlar = film._adlar(plan) if plan else []
    m = _ISTEM_YER_TUTUCU.search(film._TIRNAK.sub(" ", metin))
    if m:
        ekle(f"yapay zekâya gidecek tarifte doldurulmamış bir yer var ('{m.group(0)}').", "Planı Kontrol adımından yeniden geçir.")
    satirlar = metin.split("\n")
    for satir in satirlar:
        if _REF.match(satir.strip()) or satir.strip().startswith("AVOID:"):
            continue      # referans dosya tarifleri ve kaçınma listesi olumsuz/Türkçe denetiminden muaf
        sade = film._sade(satir, adlar)
        m = film._OLUMSUZ.search(sade)
        if m:
            ekle(f"tarifte olumsuz ifade var ('{m.group(0)}'); model onu yok sayıp çizer.",
                 "Yalnız görüneni yaz; kaçınılacaklar en sondaki listeye.")
        for k in (m_.group(0) for m_ in film._TR_KELIME.finditer(sade)):
            if plan or not k[:1].isupper():
                ekle(f"tarifte Türkçe kelime var ('{k}'); konuşmalar dışında her şey İngilizce olmalı.", "O kısmı İngilizce yaz.")
                break
    m = film.YASAK.search(metin)
    if m:
        ekle(f"tarifte görüntüyü yapay gösteren kelime var ('{m.group(0).strip(' ,')}').", "Bu kelimeyi sil.")
    if referanslar is not None:
        for tur, n in re.findall(r"@(Image|Video|Audio)(\d+)", metin):
            if int(n) < 1 or int(n) > int(referanslar.get(tur) or 0):
                ad = {"Image": "görsel", "Video": "video", "Audio": "ses"}[tur]
                ekle(f"tarif olmayan bir dosyaya ({ad} {n}) işaret ediyor.", "Parçanın görsellerini/kişilerini yeniden seç.")
    sinir = ISTEM_SINIRI.get(motor)
    if sinir and len(metin) > sinir:
        ekle(f"tarif video modelinin sınırından uzun ({len(metin)} / {sinir} harf).", "Parçayı sadeleştir.")
    disari = film._TIRNAK.sub(" ", metin)
    m = re.search(r"(?<![.…])\.\.(?!\.)|,\s*[.,]|\s[.,;:](?!\d)", disari)
    if m:
        ekle(f"tarifte biçim hatası var ('{m.group(0).strip() or m.group(0)}').", "Tarif yeniden üretilince düzelir; düzelmezse bildir.")
    if plan and isinstance(sahne, int) and 0 <= sahne < len(plan.get("sahneler") or []):
        pm = film._parca_metni(plan["sahneler"][sahne])
        for o in plan.get("oyuncular") or []:
            g = str(o.get("gorunus") or "").strip()
            if len(g) > 12 and g in metin and not film._gecer(film._ad(o), pm):
                ekle(f"bu parçada olmayan {film._ad(o)} kişisinin tarifi var; model onu sahneye koyar.",
                     "Planı Kontrol adımından yeniden geçir.")
    gorulen = set()
    for satir in satirlar:
        s_ = satir.strip()
        if len(s_) > 20 and s_ in gorulen:
            ekle("tarifte aynı satır iki kez geçiyor.", "Tekrarı sil.")
        gorulen.add(s_)
    return out
