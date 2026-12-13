"""📜 Senaryo kapısı (PLAN_STUDYO.md · A): kullanıcının iki cümlelik fikrini, mantığı kapalı bir senaryoya çevirir.

Akış: yazar (Story Circle 8 adım + olaylar + nedenler + mantık tablosu + kurulum→karşılık) → yerel kesin denetim +
bağımsız eleştirmen ("şüpheci izleyici") → sorun varsa yazar düzeltir (en çok 2 tur). Metin modeli abonelikten
(ücretsiz). Sonuç planlayıcıya `plana_metin(s)` ile İngilizce "STORY BIBLE" olarak gider.
"""
import json
import re
import threading
import time

from fastapi import APIRouter, HTTPException

import fal_katman as fk

router = APIRouter()

SURELER = (20, 30, 50, 60)
ADIMLAR = ["Sen", "İhtiyaç", "Git", "Ara", "Bul", "Bedel", "Dönüş", "Değişim"]
ELESTIRI_TURU = 1            # ciddi sorun varsa yazarın en çok kaç kez düzelteceği (yazar+eleştirmen+düzeltme+eleştirmen ≤ 4)
KELIME_SINIRI = 16           # bir olayın replik dışı metni (yazara 14 söylenir, yerelde 16 üstü ciddi)
REPLIK_SINIRI = 8            # bir repliğin kelime sayısı
EYLEM_SINIRI = 2             # bir olaydaki çekimli fiil öbeği (ana eylem) sayısı
ADIM_SINIRI = 2              # bir olayın taşıyabileceği çember adımı
ZORUNLU_SINIRI = 3           # bir olayın "atılamaz içerik" maddesi
YAZAR_MODELI = "sonnet"      # Claude seçiliyse; Codex seçiliyse kullanıcının Codex modeli
ZAMAN = 240
YABANCI = re.compile(r"[\u0370-\u03FF\u0400-\u04FF\u0590-\u06FF\u3040-\u30FF\u3400-\u9FFF\uAC00-\uD7AF]+")
MARKALAR = {"instagram", "whatsapp", "tiktok", "google", "iphone", "youtube", "facebook", "twitter", "uber", "metro"}


# --- süre kuralları ---------------------------------------------------------------------------------------------
def sure_duzelt(sure):
    try:
        s = int(float(sure))
    except (TypeError, ValueError):
        s = 20
    return min(SURELER, key=lambda x: abs(x - s))


OLAY_HEDEFI = {20: 4, 30: 6, 50: 9, 60: 11}   # ≈ süre/5: her olay tek görünür an


def olay_hedefi(sure):
    return OLAY_HEDEFI[sure_duzelt(sure)]


def olay_siniri(sure):
    """Süreye sığan olay sayısı (kabaca 5 sn'de bir olay)."""
    sure = sure_duzelt(sure)
    return max(3, olay_hedefi(sure) - 2), sure // 5


def soru_siniri(sure):
    """Mantık tablosunda en az kaç soru olmalı."""
    return 4 if sure_duzelt(sure) <= 30 else 6


def _sure_kurali(sure):
    a, b = olay_siniri(sure)
    if sure <= 20:
        ek = "ONE location, ONE conflict, at most 3 people who act, no subplot, no flashback, no second place"
    elif sure <= 30:
        ek = "one location (a second one only if an event visibly moves there), one conflict, at most 3–4 people who act"
    else:
        ek = "at most 2 locations, one main conflict, at most 4 people who act"
    return f"{sure} s film → about {olay_hedefi(sure)} events (allowed {a}–{b}); {ek}"


# --- yardımcılar ------------------------------------------------------------------------------------------------
def _katla(t):
    """Türkçe büyük/küçük harf duyarsız karşılaştırma için."""
    return str(t or "").replace("İ", "i").replace("I", "ı").lower().strip()


def _metin(x, uzun=600):
    if x is None:
        return ""
    if isinstance(x, (dict, list)):
        x = json.dumps(x, ensure_ascii=False)
    return re.sub(r"\s+", " ", str(x)).strip()[:uzun]


def _virgul_temizle(t):
    return re.sub(r",\s*([}\]])", r"\1", t)


def _kapat(t):
    """Yarım kalmış JSON'u kapatır (açık tırnak, köşeli ve süslü parantezler)."""
    yigin, tirnak, kac = [], False, False
    for ch in t:
        if tirnak:
            if kac:
                kac = False
            elif ch == "\\":
                kac = True
            elif ch == '"':
                tirnak = False
        elif ch == '"':
            tirnak = True
        elif ch in "{[":
            yigin.append("}" if ch == "{" else "]")
        elif ch in "}]" and yigin:
            yigin.pop()
    if tirnak:
        t += '"'
    t = re.sub(r"[,:]\s*$", "", t.rstrip())
    t = re.sub(r',\s*"[^"]*"\s*$', "", t)  # yarım kalan "anahtar"
    return t + "".join(reversed(yigin))


def json_coz(metin):
    """Modelin cevabından JSON nesnesini çıkarır; kod çiti, sondaki virgül, yarım kalma onarılır. Olmazsa None."""
    t = re.sub(r"```(?:json)?", "", str(metin or ""))
    bas = t.find("{")
    if bas < 0:
        return None
    t = t[bas:]
    son = t.rfind("}")
    adaylar = ([t[:son + 1]] if son >= 0 else []) + [t]
    for a in adaylar:
        for b in (a, _virgul_temizle(a), _virgul_temizle(_kapat(a)), _kapat(_virgul_temizle(a))):
            try:
                o = json.loads(b)
            except (json.JSONDecodeError, ValueError):
                continue
            if isinstance(o, dict):
                return o
    return None


# --- normalleştirme -----------------------------------------------------------------------------------------------
def _liste(x):
    if isinstance(x, list):
        return x
    if isinstance(x, dict):
        return [{"anahtar": k, "deger": v} if not isinstance(v, dict) else {"adim": k, **v} for k, v in x.items()]
    if isinstance(x, str) and x.strip():
        return [p for p in re.split(r"\n+", x) if p.strip()]
    return []


def _sayi(x, varsayilan=None):
    try:
        return int(float(str(x).strip()))
    except (TypeError, ValueError):
        return varsayilan


def _cember(x, adlari_duzelt):
    sonuc = []
    for n, a in enumerate(_liste(x), 1):
        if isinstance(a, str):
            m = re.match(r"\s*(\d)\s*[.):\-–]?\s*(?:([^:]{2,12}):)?\s*(.*)", a)
            a = {"adim": m.group(1), "ad": m.group(2) or "", "metin": m.group(3)} if m else {"metin": a}
        elif "anahtar" in a:
            a = {"adim": a["anahtar"], "metin": a["deger"]}
        adim = _sayi(a.get("adim"))
        if adim is None:
            adim = next((i + 1 for i, ad in enumerate(ADIMLAR) if _katla(ad) == _katla(a.get("ad") or a.get("anahtar"))), n)
        ad = _metin(a.get("ad"), 30)
        if adlari_duzelt and 1 <= adim <= 8:
            ad = ADIMLAR[adim - 1]
        elif not ad and 1 <= adim <= 8:
            ad = ADIMLAR[adim - 1]
        sonuc.append({"adim": adim, "ad": ad, "olay": _sayi(a.get("olay")),
                      "metin": _metin(a.get("metin") or a.get("aciklama") or a.get("deger"))})
    return sorted(sonuc, key=lambda a: a["adim"])


def _zorunlu_liste(x):
    if isinstance(x, str):
        x = [p for p in re.split(r"\s*[;\n]\s*", x) if p.strip()]
    return [_metin(m, 160) for m in (x if isinstance(x, list) else []) if _metin(m, 160)]


def _olaylar(x):
    """olaylar: [str]; model nesne dönerse {olay, neden, zorunlu} ayrılır. -> (olaylar, nedenler, zorunlular)"""
    olay, neden, zor = [], [], []
    for o in _liste(x):
        z = None
        if isinstance(o, dict):
            z = o.get("zorunlu")
            o, n = o.get("olay") or o.get("metin") or o.get("deger") or "", o.get("neden") or o.get("sebep") or ""
        else:
            n = None
        o = re.sub(r"^\s*\d+\s*[.)\-–]\s*", "", _metin(o))
        if o:
            olay.append(o)
            neden.append(None if n is None else _metin(n))
            zor.append(None if z is None else _zorunlu_liste(z))
    return olay, neden, zor


def _cift(x, a1, a2, ayrac):
    sonuc = []
    for o in _liste(x):
        if isinstance(o, str):
            p = re.split(ayrac, o, maxsplit=1)
            o = {a1: p[0], a2: p[1] if len(p) > 1 else ""}
        elif "anahtar" in o:
            o = {a1: o["anahtar"], a2: o["deger"]}
        o = dict(o)
        d = {a1: _metin(o.get(a1) or o.get("soru" if a1 == "soru" else "setup")),
             a2: _metin(o.get(a2) or o.get("cevap" if a2 == "cevap" else "payoff"))}
        if a1 == "kurulum":
            d["kurulum_olay"] = _sayi(o.get("kurulum_olay"))
            d["karsilik_olay"] = _sayi(o.get("karsilik_olay"))
        if any(v for v in d.values()):
            sonuc.append(d)
    return sonuc


def _sorunlar(x):
    sonuc = []
    for o in _liste(x):
        if isinstance(o, str):
            o = {"sorun": o}
        if isinstance(o, dict) and _metin(o.get("sorun")):
            sonuc.append({"alan": _metin(o.get("alan"), 30) or "genel", "sorun": _metin(o.get("sorun"), 400),
                          "oneri": _metin(o.get("oneri"), 400), "kaynak": _metin(o.get("kaynak"), 20) or "elestirmen",
                          "onem": "ciddi" if _katla(o.get("onem")) in ("ciddi", "serious", "blocking") else "kucuk"})
    return sonuc


def _ogeler(x):
    sonuc = []
    for o in _liste(x):
        if isinstance(o, str):
            o = {"oge": o}
        elif "anahtar" in o:
            o = {"oge": o["anahtar"], "olay": o["deger"]}
        oge = _metin(o.get("oge") or o.get("metin"), 160)
        if oge:
            sonuc.append({"oge": oge, "olay": _sayi(o.get("olay"))})
    return sonuc


def normalle(s, sure=None, adlari_duzelt=True):
    """Her alanı sözleşmedeki tipe getirir; eksik alan boş kalır (denetim yakalar). Asla hata vermez."""
    if not isinstance(s, dict):
        s = {}
    olaylar, nedenler, zorunlu = _olaylar(s.get("olaylar"))
    hazir = s.get("nedenler")
    if isinstance(hazir, list) and hazir:
        nedenler = [_metin(n) for n in hazir]
    nedenler = [n or "" for n in nedenler]
    hazir = s.get("zorunlu")
    if isinstance(hazir, list) and hazir:
        zorunlu = [_zorunlu_liste(z) for z in hazir]
    zorunlu = [z or [] for z in zorunlu]
    kisiler = []
    for k in _liste(s.get("kisiler")):
        if isinstance(k, str):
            k = {"ad": k}
        elif "anahtar" in k:
            k = {"ad": k["anahtar"], "ozellik": k["deger"]}
        ad = _metin(k.get("ad"), 40).lstrip("@")
        if ad:
            et = _metin(k.get("etiket"), 40)
            kisiler.append({"ad": ad, "rol": _metin(k.get("rol"), 80), "ozellik": _metin(k.get("ozellik"), 300),
                            **({"etiket": et if et.startswith("@") else "@" + et} if et else {})})
    return {"baslik": _metin(s.get("baslik"), 60) or "Senaryom", "tek_cumle": _metin(s.get("tek_cumle"), 300),
            "sure": sure_duzelt(sure if sure is not None else s.get("sure")), "fikir": _metin(s.get("fikir"), 1500),
            "mekan": _metin(s.get("mekan"), 300), "sir": _metin(s.get("sir"), 400), "kisiler": kisiler,
            "cember": _cember(s.get("cember"), adlari_duzelt), "olaylar": olaylar, "nedenler": nedenler,
            "zorunlu": zorunlu, "fikir_ogeleri": _ogeler(s.get("fikir_ogeleri")), "mantik": _cift(s.get("mantik"), "soru", "cevap", r"\?\s*|→|->|:"),
            "kurulum": _cift(s.get("kurulum"), "kurulum", "karsilik", r"→|->|=>"),
            "gecti": bool(s.get("gecti")), "sorunlar": _sorunlar(s.get("sorunlar")),
            "turlar": _sayi(s.get("turlar"), 0)}


# --- yerel, kesin denetim ---------------------------------------------------------------------------------------
def _sorun(alan, sorun, oneri):
    return {"alan": alan, "sorun": sorun, "oneri": oneri, "kaynak": "denetim", "onem": "ciddi"}   # kesin kural


def ciddiler(sorunlar):
    return [x for x in sorunlar or [] if x.get("onem", "ciddi") == "ciddi"]


def _ozel_adlar(olaylar):
    """Olaylarda geçen özel adlar: replik dışındaki büyük harfli sözcükler. Cümle başındakiler yalnız kesme işaretiyle
    ("Elif'in") ya da başka yerde cümle ortasında büyük harfle geçiyorsa sayılır."""
    adlar = {}
    for o in olaylar:
        o = re.sub(r"[\"“”«»][^\"“”«»]*[\"“”«»]", " . ", o)         # replikler
        for cumle in re.split(r"[.!?:;…]+", o):
            for n, m in enumerate(re.finditer(r"([A-Za-zÇĞİÖŞÜÂÎÛçğıöşüâîû]+)(['’][a-zçğıöşü]+)?", cumle)):
                w = m.group(1)
                if len(w) < 3 or not w[0].isupper() or w.isupper():
                    continue
                if n > 0 or m.group(2):
                    adlar.setdefault(_katla(w), w)
    return adlar


def _govde(w):
    return w[:-3] if len(w) >= 7 else w


_KELIME = r"[0-9A-Za-zÇĞİÖŞÜÂÎÛçğıöşüâîû]+(?:['’][a-zçğıöşü]+)?"
_YUKLEM = re.compile(r"(?:yor|[aeıiuü]r|[dt][ıiuü]|m[ıiuü]ş|[ae]c[ae]k|m[ae]z)$")   # 3. tekil çekimli fiil sonu
_KOSAC = re.compile(r"[dt][ıiuü]r$")                                                # "boştur": durum, eylem değil


def _yuklem_mi(w, tek=False):
    """Öbeğin son sözcüğü çekimli fiil mi. -lar/-ler: ya çoğul fiil ("kaçarlar"), ya "-la" fiilinin geniş zamanı
    ("sallar"), ya da çoğul ad ("kuşlar"); tek sözcüklük öbekte ("Emre ve kuşlar") ad sayılır."""
    w = _katla(w)
    if len(w) < 4:
        return False
    if re.search(r"l[ae]r$", w):
        return not tek
    return bool(_YUKLEM.search(w)) and not _KOSAC.search(w)


def _replikler(olay):
    return re.findall(r"[\"“”«»]([^\"“”«»]*)[\"“”«»]", olay)


def olay_yuku(olay):
    """Bir olayın yükü: replik dışı kelime, replik sayısı/en uzun replik, çekimli fiil öbeği (ana eylem) sayısı."""
    replik = _replikler(olay)
    duz = re.sub(r"(?:[A-ZÇĞİÖŞÜ][\wçğıöşü]*\s*(?:\([^)]*\)\s*)?:\s*)?[\"“”«»][^\"“”«»]*[\"“”«»]", " ", olay)
    kelime = re.findall(_KELIME, duz)
    eylem = 0
    for obek in re.split(r"[,;.!?:]|\bve\b|\bama\b|\bsonra\b", duz):
        w = re.findall(_KELIME, obek)
        if w and _yuklem_mi(w[-1], tek=len(w) == 1):
            eylem += 1
    return {"kelime": len(kelime), "replik": len(replik),
            "replik_kelime": max((len(re.findall(_KELIME, x)) for x in replik), default=0), "eylem": eylem}


def _stem(w):
    return _katla(w)[:5]


def _geciyor(parca, maddeler):
    """Kurulum/karşılık metninin anlamlı kelimelerinin en az yarısı bu olayın zorunlu maddelerinde geçiyor mu."""
    sozler = {_stem(w) for w in re.findall(_KELIME, parca or "") if len(w) >= 4}
    if not sozler:
        return True
    hedef = {_stem(w) for w in re.findall(_KELIME, " ".join(maddeler))}
    return len(sozler & hedef) * 2 >= len(sozler)


def zorunlu_tamamla(s):
    """Kurulum/karşılık ilgili olayın zorunlu listesinde yoksa ve yer varsa kendiliğinden ekler (model çağrısı yok)."""
    zor = s.get("zorunlu") or []
    while len(zor) < len(s.get("olaylar") or []):
        zor.append([])
    for k in s.get("kurulum") or []:
        for alan, no in (("kurulum", k.get("kurulum_olay")), ("karsilik", k.get("karsilik_olay"))):
            if isinstance(no, int) and 1 <= no <= len(zor) and k.get(alan) and not _geciyor(k[alan], zor[no - 1]):
                zor[no - 1].append(k[alan][:160])   # liste doluysa aşağıdaki kırpma kurulum/karşılığı öne alır
    bagli = {}
    for k in s.get("kurulum") or []:
        for alan, no in (("kurulum", k.get("kurulum_olay")), ("karsilik", k.get("karsilik_olay"))):
            if isinstance(no, int) and k.get(alan):
                bagli.setdefault(no, []).append(k[alan])
    for i, z in enumerate(zor):   # fazla madde: kurulum/karşılık, replik, ana eylem önce; gerisi atılır
        if len(z) > ZORUNLU_SINIRI:
            def puan(m, i=i):
                return (0 if any(_geciyor(b, [m]) for b in bagli.get(i + 1, [])) else 1 if re.search(r"[\"“”]", m) else 2)
            sirali = sorted(range(len(z)), key=lambda j: (puan(z[j]), j))[:ZORUNLU_SINIRI]
            zor[i] = [z[j] for j in sorted(sirali)]
    s["zorunlu"] = zor[:len(s.get("olaylar") or [])]
    return s


def senaryo_denetle(s):
    """Yerel, kesin denetim. -> sorunlar listesi (boşsa senaryo geçer)."""
    s = normalle(s, adlari_duzelt=False)
    sorunlar = []
    sure = sure_duzelt(s.get("sure"))
    # 1) Story Circle: 8 adım, doğru sırada, dolu
    cember = s.get("cember") or []
    if [a.get("adim") for a in cember] != list(range(1, 9)):
        sorunlar.append(_sorun("cember", f"Hikâye çemberinde 8 adım olmalı, {len(cember)} adım var ya da sıra bozuk.",
                               "Sen, İhtiyaç, Git, Ara, Bul, Bedel, Dönüş, Değişim adımlarının hepsini sırayla yaz."))
    for i, a in enumerate(cember[:8]):
        beklenen = ADIMLAR[i]
        if _katla(a.get("ad")) != _katla(beklenen):
            sorunlar.append(_sorun("cember", f"{i + 1}. adımın adı '{a.get('ad')}', '{beklenen}' olmalı.",
                                   f"{i + 1}. adımı '{beklenen}' olarak düzelt."))
        if len(a.get("metin") or "") < 8:
            sorunlar.append(_sorun("cember", f"'{beklenen}' adımı boş.",
                                   f"'{beklenen}' adımında bu filmde ne olduğunu bir cümleyle yaz."))
    olay_say, onceki = len(s.get("olaylar") or []), 0
    for i, a in enumerate(cember[:8]):
        n = a.get("olay")
        if not (isinstance(n, int) and 1 <= n <= olay_say):
            sorunlar.append(_sorun("cember", f"'{ADIMLAR[i]}' adımının hangi olayda görüldüğü yazmıyor.",
                                   f"'{ADIMLAR[i]}' adımını olaylardan birinde görünür yap ve numarasını yaz."))
            continue
        if n < onceki:
            sorunlar.append(_sorun("cember", f"'{ADIMLAR[i]}' adımı {n}. olayda, ama bir önceki adım {onceki}. olayda; "
                                   "adımlar olaylarda sırayla görülmeli.", "Adımları olay sırasına göre yerleştir."))
        onceki = max(onceki, n)
    say = {}
    for a in cember[:8]:
        if isinstance(a.get("olay"), int):
            say[a["olay"]] = say.get(a["olay"], 0) + 1
    for n, adet in sorted(say.items()):
        if adet > ADIM_SINIRI:
            sorunlar.append(_sorun("cember", f"{n}. olay {adet} çember adımı taşıyor; bir olay en çok {ADIM_SINIRI} adım taşır.",
                                   "Adımları olaylara yay (20 sn'de her olaya 2 adım)."))
    if not s.get("sir"):
        sorunlar.append(_sorun("sir", "Kahramanın ihtiyacı ya da sırrı yazılmamış.",
                               "Kahramanı harekete geçiren isteği ya da sakladığı şeyi bir cümleyle yaz."))
    # 2) olaylar: süreye sığıyor, her birinin sebebi var
    olaylar = s.get("olaylar") or []
    a, b = olay_siniri(sure)
    if not a <= len(olaylar) <= b:
        sorunlar.append(_sorun("olaylar", f"{sure} saniyelik filmde {len(olaylar)} olay var; {a}–{b} olay sığar.",
                               "Sığmayan ayrıntıyı at." if len(olaylar) > b else "Eksik olayı ekle."))
    nedenler = s.get("nedenler") or []
    for i, o in enumerate(olaylar):
        if i >= len(nedenler) or len(nedenler[i] or "") < 5:
            sorunlar.append(_sorun("olaylar", f"{i + 1}. olayın neden olduğu yazmıyor.",
                                   f"{i + 1}. olayın bir öncekinden nasıl doğduğunu bir cümleyle yaz."))
    # 2b) olay yükü (kesin sınır: planlayıcı her olayı ~2 çekime sığdırabilsin)
    for i, o in enumerate(olaylar, 1):
        y = olay_yuku(o)
        asim = []
        if y["kelime"] > KELIME_SINIRI:
            asim.append(f"{y['kelime']} kelime (en çok {KELIME_SINIRI})")
        if y["eylem"] > EYLEM_SINIRI:
            asim.append(f"{y['eylem']} ayrı eylem (en çok {EYLEM_SINIRI})")
        if y["replik"] > 1:
            asim.append(f"{y['replik']} replik (en çok 1)")
        if y["replik_kelime"] > REPLIK_SINIRI:
            asim.append(f"{y['replik_kelime']} kelimelik replik (en çok {REPLIK_SINIRI})")
        if asim:
            sorunlar.append(_sorun("olaylar", f"{i}. olay çok yüklü: {', '.join(asim)}.",
                                   f"Yalnız {i}. olayı sadeleştir: ayrıntıyı at; kurulum, karşılık ve repliği koru."))
    # 2c) zorunlu içerik (plan kapısı bunları atılamaz sayar)
    zorunlu = s.get("zorunlu") or []
    for i in range(len(olaylar)):
        z = zorunlu[i] if i < len(zorunlu) else []
        if not z:
            sorunlar.append(_sorun("olaylar", f"{i + 1}. olayın atılamaz içeriği (zorunlu) yazılmamış.",
                                   f"{i + 1}. olayda mutlaka görünmesi gerekenleri en çok {ZORUNLU_SINIRI} maddeyle yaz."))
        elif len(z) > ZORUNLU_SINIRI:
            sorunlar.append(_sorun("olaylar", f"{i + 1}. olayın zorunlu listesinde {len(z)} madde var; en çok {ZORUNLU_SINIRI}.",
                                   "Yalnız ana eylemi, repliği ve bağlı kurulumu/karşılığı bırak."))
    for k in s.get("kurulum") or []:
        for alan, no in (("kurulum", k.get("kurulum_olay")), ("karsilik", k.get("karsilik_olay"))):
            if isinstance(no, int) and 1 <= no <= len(olaylar) and no <= len(zorunlu) and zorunlu[no - 1] \
                    and not _geciyor(k.get(alan), zorunlu[no - 1]):
                ne = "Kurulum" if alan == "kurulum" else "Karşılık"
                sorunlar.append(_sorun("kurulum", f"{ne} \"{k.get(alan)}\" {no}. olayın zorunlu listesinde yok.",
                                       f"{no}. olayın zorunlu listesine bunu ekle (atılmasın)."))
    # 2d) kullanıcının fikrine sadakat: fikirdeki her açık öğe bir olayda
    ogeler = s.get("fikir_ogeleri") or []
    if not ogeler:
        sorunlar.append(_sorun("fikir", "Fikrindeki olayların listesi (fikir öğeleri) çıkarılmamış.",
                               "Fikirde açıkça geçen her olayı/kişiyi/yeri/sonu yaz ve hangi olayda olduğunu belirt."))
    for o in ogeler:
        if not (isinstance(o.get("olay"), int) and 1 <= o["olay"] <= len(olaylar)):
            sorunlar.append(_sorun("fikir", f"İstediğin \"{o['oge']}\" filmde hiçbir olayda yer almıyor.",
                                   f"\"{o['oge']}\" olayını geri koy; mantık boşluğunu olayı değiştirmeden sebeple kapat."))
    # 3) mantık tablosu
    mantik = s.get("mantik") or []
    n = soru_siniri(sure)
    if len(mantik) < n:
        sorunlar.append(_sorun("mantik", f"'Neden?' tablosunda {len(mantik)} soru var; en az {n} olmalı.",
                               "İzleyicinin soracağı neden/nasıl sorularını ekleyip cevapla."))
    for i, m in enumerate(mantik, 1):
        if len(m.get("soru") or "") < 4:
            sorunlar.append(_sorun("mantik", f"'Neden?' tablosunun {i}. satırında soru boş.", "Soruyu yaz ya da satırı sil."))
        elif len(m.get("cevap") or "") < 3:
            sorunlar.append(_sorun("mantik", f"Cevapsız soru: \"{m['soru']}\"", "Bu sorunun filmde görülen cevabını yaz."))
    # 4) kurulum → karşılık
    for i, k in enumerate(s.get("kurulum") or [], 1):
        ad = k.get("kurulum") or f"{i}. kurulum"
        if not k.get("kurulum"):
            sorunlar.append(_sorun("kurulum", f"{i}. kurulum boş.", "Önceden gösterilecek beceriyi/eşyayı yaz ya da satırı sil."))
        if not k.get("karsilik"):
            sorunlar.append(_sorun("kurulum", f"\"{ad}\" kuruluyor ama hiçbir yerde karşılığı yok.",
                                   "Bu kurulumun sonradan nerede işe yaradığını yaz ya da kurulumu çıkar."))
        ko, kr = k.get("kurulum_olay"), k.get("karsilik_olay")
        if not (isinstance(ko, int) and isinstance(kr, int) and 1 <= ko <= len(olaylar) and 1 <= kr <= len(olaylar)):
            sorunlar.append(_sorun("kurulum", f"\"{ad}\" hangi olayda kuruluyor, hangisinde karşılık buluyor yazmıyor.",
                                   "Kurulum ve karşılık için olay numaralarını yaz."))
        elif ko >= kr:
            sorunlar.append(_sorun("kurulum", f"\"{ad}\" {ko}. olayda kuruluyor ama karşılığı {kr}. olayda; önce gösterilmeli.",
                                   "Kurulumu karşılıktan önceki bir olaya taşı."))
    # 5) Türkçe dışı yazı (model bazen başka alfabeden sözcük karıştırıyor)
    alanlar = [(f"{i + 1}. olay", o) for i, o in enumerate(olaylar)] + [(f"'{a.get('ad')}' adımı", a.get("metin")) for a in cember]
    alanlar += [("'Neden?' tablosu", m.get("soru", "") + m.get("cevap", "")) for m in mantik]
    alanlar += [("kurulum", k.get("kurulum", "") + k.get("karsilik", "")) for k in s.get("kurulum") or []]
    for yer, t in alanlar:
        m = YABANCI.search(t or "")
        if m:
            sorunlar.append(_sorun("genel", f"{yer} içinde Türkçe olmayan bir sözcük var ('{m.group(0)}').",
                                   "O sözcüğü Türkçesiyle değiştir."))
    # 6) kişiler ↔ olaylar
    kisiler = s.get("kisiler") or []
    if not kisiler:
        sorunlar.append(_sorun("kisiler", "Kişi listesi boş.", "Filmde rol alan herkesi adıyla yaz."))
    metin = _katla(" ".join(olaylar))
    izinli = set()
    for k in kisiler:
        sozler = [w for w in re.findall(r"[^\W\d_]+", _katla(k.get("ad"))) if len(w) >= 3]
        izinli.update(sozler)
        if sozler and not any(_govde(w) in metin for w in sozler):
            sorunlar.append(_sorun("kisiler", f"{k['ad']} kişilerde var ama hiçbir olayda geçmiyor.",
                                   f"{k['ad']} adını rol aldığı olaylarda aynen kullan ya da kişilerden çıkar."))
    izinli.update(w for w in re.findall(r"[^\W\d_]+", _katla(s.get("mekan"))) if len(w) >= 3)
    for kat, ad in _ozel_adlar(olaylar).items():
        if kat in MARKALAR or any(kat.startswith(_govde(w)) or w.startswith(kat) for w in izinli):
            continue
        sorunlar.append(_sorun("kisiler", f"Olaylarda '{ad}' geçiyor ama kişilerde (ya da mekânda) yok.",
                               f"'{ad}' kimse kişilere ekle; yer adıysa mekâna yaz."))
    return sorunlar


# --- planlayıcıya giden blok ----------------------------------------------------------------------------------------
def plana_metin(s):
    """Planlayıcının kullanıcı istemine eklenen İngilizce STORY BIBLE bloğu (Türkçe içerik ve replikler aynen)."""
    s = normalle(s, adlari_duzelt=False)
    sat = ["STORY BIBLE — approved screenplay. The shot plan must follow it exactly.",
           "(Content lines are in Turkish: translate them for the English visual fields; text in double quotes is spoken "
           "dialogue and must be used word for word, in Turkish.)",
           f"Title: {s['baslik']} · Duration: {s['sure']} s",
           f"Logline: {s['tek_cumle']}"]
    if s.get("mekan"):
        sat.append(f"Setting: {s['mekan']}")
    if s.get("sir"):
        sat.append(f"Hidden need / secret that drives the hero: {s['sir']}")
    sat.append("CHARACTERS (keep these traits visible and consistent):")
    for k in s["kisiler"]:
        et = f" ({k['etiket']} — saved person, use this tag)" if k.get("etiket") else ""
        sat.append(f"- {k['ad']}{et} — role: {k.get('rol') or '-'}; traits: {k.get('ozellik') or '-'}")
    if s.get("fikir_ogeleri"):
        sat.append("THE PERSON'S OWN STORY ITEMS (must appear on screen exactly as asked): "
                   + " · ".join(f"{o['oge']} (event {o['olay']})" for o in s["fikir_ogeleri"]))
    sat.append("EVENTS IN ORDER (each one is caused by the previous one; one event may span several shots):")
    for i, o in enumerate(s["olaylar"]):
        neden = s["nedenler"][i] if i < len(s["nedenler"]) else ""
        sat.append(f"{i + 1}. {o}" + (f"  [why: {neden}]" if neden else ""))
        z = s["zorunlu"][i] if i < len(s["zorunlu"]) else []
        if z:
            sat.append(f"   MUST SHOW (never cut): {' · '.join(z)}")
    if s["kurulum"]:
        sat.append("SETUPS → PAYOFFS (show each setup clearly in a shot BEFORE the shot of its payoff; never cut a setup):")
        for k in s["kurulum"]:
            yer = (f"event {k['kurulum_olay']} → event {k['karsilik_olay']}: "
                   if k.get("kurulum_olay") and k.get("karsilik_olay") else "")
            sat.append(f"- {yer}{k['kurulum']} → {k['karsilik']}")
    if s["mantik"]:
        sat.append("LOGIC THE VIEWER MUST BE ABLE TO SEE (do not contradict; keep the visible evidence in the shots):")
        sat += [f"- {m['soru']} → {m['cevap']}" for m in s["mantik"]]
    if s["cember"]:
        sat.append("STORY CIRCLE: " + " | ".join(f"{a['adim']} {a['ad']}: {a['metin']}" for a in s["cember"]))
    sat.append("RULES: Do not go outside these events. Do not add, remove or reorder events, people or props. Every "
               "listed setup must be visible on screen before its payoff. Keep the Turkish dialogue exactly as written.")
    return "\n".join(sat)


# --- yazar ve eleştirmen ----------------------------------------------------------------------------------------------
YAZAR_TALIMATI = """You are a screenwriter for very short live-action films (20–60 seconds) that an AI video model will shoot.
An ordinary person describes an idea in one or two Turkish sentences. Turn it into a screenplay whose logic is CLOSED:
a sceptical viewer may ask "why?" or "how?" about anything on screen, and the film itself answers it.

STRUCTURE — Dan Harmon's Story Circle. All 8 steps filled, in this order, with exactly these Turkish names:
1 Sen (who the hero is, normal world, one visible moment) · 2 İhtiyaç (what the hero wants, fears or hides — a need or a
secret; it must drive the hero's choices) · 3 Git (pushed into an unfamiliar situation) · 4 Ara (struggles, adapts)
· 5 Bul (gets what they wanted) · 6 Bedel (pays a real, visible price for it: hurt, loss or a revealed secret — never
skip it, never make it free; it fits the tone: in a gentle or happy story an emotional price is enough — a hidden
fear shown, pride swallowed, the last of something given away. NEVER invent an injury, accident or broken object only
to have a price) · 7 Dönüş (back to the familiar situation, but not the same) · 8 Değişim (the change is
SHOWN in an action or a line that mirrors step 1). Steps 2, 6 and 8 are the ones writers skip: they are mandatory.
In a short film several steps share one event; still write every step's sentence. Each step has "olay": the number of
the event in which the viewer SEES that step (steps 2 and 6 too); the numbers never go down from step 1 to step 8, and
the step must really be visible in that event (if "Dönüş" says he sits down, an event shows him sitting down).

LENGTH: {sure_kurali}. Events ("olaylar") are only what the viewer SEES, in order.
EACH EVENT IS ONE VISIBLE MOMENT of about 5 seconds — HARD LIMITS (checked by a program, over the limit = rejected):
- at most 14 words outside the dialogue;
- at most 2 actions (2 finite verbs: "Can elini sallar; Ela odasına gider." is 2 — never 3 or more);
- at most 1 spoken line, at most 7 words.
A detail that does not fit is DROPPED, never squeezed in. Story Circle steps are spread over the events: one event
carries AT MOST 2 steps (in a 20 s film with 4 events: exactly 2 steps per event).
"zorunlu": for every event, 1–3 short items that must never be cut from the film: the main action, the line (if any),
and every setup or payoff that happens in that event, using the same words as in "kurulum".

CAUSALITY: every event is the CONSEQUENCE of the previous one — the link is "bu yüzden" (therefore) or "ama" (but),
never "ve sonra" (and then). "nedenler" has one entry per event: why it happens exactly then (for event 1: why these
people are here now).

SETUPS AND PAYOFFS: every skill, object, piece of knowledge or helper the story later relies on is SHOWN in an earlier
event (e.g. callused hands + a line about boxing before the fight; a waiter holding a phone before the police are
called). A setup must feel natural: it comes from a normal action, habit or line of that person, never from a prop
placed only so it can pay off later (nobody carries a diploma or licence on a café table).
List each in "kurulum" with its event numbers; kurulum_olay must be lower than karsilik_olay. Nothing appears
from nowhere: no sudden weapon, skill, rescuer or coincidence.

ANTAGONISTS: give them one concrete goal that fits the story; their method must serve that goal and their means
(e.g. they want him alive → sticks, not guns; they need speed → daylight, a van at the kerb). Say how they found the
hero and why now. Their goal also explains why they stop or flee. If the idea has no antagonist, the obstacle must
still be concrete and caused.

THE WORLD REACTS realistically: bystanders, staff and police exist. Say why help does not come in time, or how it comes
(and set that up). Nobody stands frozen without a reason.

LOGIC TABLE "mantik": write every "neden/nasıl" question a sceptical viewer would ask and answer each with a fact
that is visible or said in the film (mention the event number). The viewer only sees "olaylar": a cause that exists
only in "nedenler" or in the table itself does not count — put its visible evidence into an event. At least {en_az_soru} questions. Whenever the story
contains it, you MUST ask: why are the attackers here and now; why this method/weapon; how did they find them; where
did the hero learn this skill; what does the companion know or not know, and why; why does help (police, staff) not
come, or how does it come; how did everyone get to this place; why is the price unavoidable.

VIDEO MODEL LIMITS — never write: text that must be read on screen (more than one or two words), crowds or more than
4 people acting at once, several actions in one moment, inner thoughts, important off-screen events, many places in
a short film, tiny details the viewer must notice. Turn inner states into a visible action or a short line.

PEOPLE: every person who acts has a short proper name, used EXACTLY the same way in every event (a group may be one
entry, e.g. "Maskeliler", rol "3 saldırgan"). "Ben / I" in the idea is the hero. Saved people are given with @tags: use
the name without "@" as "ad" and put the tag in "etiket"; the first saved person is the hero. Place names go into
"mekan". No brand names, no other proper names in events.

CHANGE OF MIND OR FEELING: when a character changes (anger → kindness, fear → courage), something concrete the viewer
SEES or HEARS right before causes it. E.g. the scolded boy says "Dedem de kuşları severdi" and the old man softens;
a look at an empty park, a bag or a sad face is NOT enough of a cause on its own.

EVERYONE PRESENT HAS A JOB: keep groups small (2 attackers rather than 3). In every event each person on screen
either acts or has a visible reason not to (one holds the van door, one watches the street). Idle attackers who just
watch the fight are a logic gap.

SECRETS AND KNOWLEDGE: a secret is not shown or told to the person it is hidden from before the reveal event (the
viewer may see the callused hands; the girlfriend may not hear "I was a boxer" before the fight). A character only
knows what they could know: if someone recognises the attackers, show how (a voice, a tattoo, a word they say).

PHYSICAL CONTINUITY: where each person is and their posture (sitting / standing / on the ground, what they hold)
carries over from event to event; it changes only through an action written in an event.

DIALOGUE makes the film alive: most events have one spoken line — short everyday Turkish, 1–7 words, at most one line
per event, written inside the event sentence as Ad: "replik". Lines the person wrote are used word for word.

FIDELITY TO THE IDEA (most important): the person wants to see THEIR story. Every event, person, place and ending
the idea states explicitly stays in the film as written ("sonra el ele kaçıyoruz" → they run away hand in hand; never
"they walk to the police"). A logic gap is closed by adding a CAUSE, a setup or a small extra event — never by changing
or removing what the person asked for (e.g. police is still far away and a second man jumps out of the van, therefore
they run). "fikir_ogeleri": list every explicit item of the idea as a short Turkish phrase with the number of the
event that shows it.
All text values in simple everyday Turkish. Return ONLY JSON:
{{"baslik": "kısa başlık", "tek_cumle": "tek cümlelik özet", "mekan": "yer ve zaman (ör. Paris, Seine kıyısında kafe
terası, gün batımı)", "sir": "kahramanın ihtiyacı ya da sırrı",
 "kisiler": [{{"ad": "Ömer", "rol": "kahraman", "ozellik": "görünüş + işe yarayan beceri/bilgi", "etiket": "@Tag only for a saved person, else null"}}],
 "cember": [{{"adim": 1, "ad": "Sen", "olay": 1, "metin": "..."}}, ... 8 entries],
 "olaylar": ["1. olay cümlesi", "..."],
 "nedenler": ["1. olayın sebebi", "..."],
 "zorunlu": [["1. olayın ana eylemi", "replik", "bu olaydaki kurulum"], ...],
 "fikir_ogeleri": [{{"oge": "fikirde açıkça geçen olay/kişi/yer/son", "olay": 1}}, ...],
 "mantik": [{{"soru": "Neden ...?", "cevap": "... (2. olay)"}}],
 "kurulum": [{{"kurulum": "...", "kurulum_olay": 1, "karsilik": "...", "karsilik_olay": 3}}]}}"""

ELESTIRMEN_TALIMATI = """You are a sceptical viewer reading this short-film screenplay for the first time. You have not seen the
idea or the writer's intentions: judge only what is on the page. Find BLOCKING problems only — things a normal viewer watching once would notice and be confused by:
- a "why / how" question a normal viewer would ask that the film does not answer on screen (logic table included —
  an answer that relies on something never shown counts as unanswered);
- contradictions between events, the logic table, the character traits or the setups;
- a skill, object, rescuer or piece of knowledge used without being shown in an EARLIER event;
- a contrived setup: a prop or person that is there only so it can pay off later, with no natural reason to be there;
- a change of mind or feeling with no concrete cause the viewer sees or hears right before it;
- a person's place or posture changing between events (sitting → standing, holding → empty hands) with no action causing it;
- an event that does not follow from the previous one ("and then" instead of "therefore / but");
- antagonists acting against their own goal or means; bystanders/police behaving unrealistically without a reason;
- a Story Circle step that is empty or not visible in the event its "olay" number points to, or a Bedel where
  nothing at all is lost. A price that is real but small or emotional is fine — an emotional price shown by a look,
  a gesture or a line IS visible (e.g. the little sister leaves hurt and the brother realises he hurt her). Whether
  the price is big, lasting or "really felt" is at most "kucuk"; never ask for a bigger, more dramatic or physical price;
- something an AI video model cannot show at all (readable text, crowds, inner thoughts that are never shown).
NOT YOUR JOB: how many shots an event needs, whether it fits 5 seconds, pacing. Shot planning is done later. Remarks
like "too crowded / too much for 5 seconds / split this event" may be written only as "kucuk", never "ciddi".
"fikir_ogeleri" are what the person explicitly asked for. Never suggest removing or replacing them; if one lacks a
cause, ask for the cause (a setup, a reason, a small extra event).
Ignore taste and wording. Do not invent problems: if the screenplay is logically closed, return an empty list.

Give every problem a severity "onem":
- "ciddi" (serious) = the viewer would stop and think "why did that happen / how is that possible": a logic gap,
  a contradiction, a setup with no payoff or a payoff with no setup, an unmotivated change of feeling, a posture jump,
  a missing Story Circle step, something the video model cannot shoot at all.
  Examples: "Polis sokağın ucunda ama dövüş boyunca hiç fark etmiyor, sonra bir anda dönüyor; neden?" ·
  "Kahraman tekmeyle adamı deviriyor ama dövüş bildiği hiçbir yerde gösterilmedi." ·
  "3. olayda kız kaçırılıyor, 4. olayda sebepsizce masada oturuyor."
- "kucuk" (minor) = pacing, style, "could be better": the story still makes sense without the fix.
  Examples: "Kabullenme biraz hızlı oluyor." · "1. olay biraz kalabalık, sadeleşebilir." · "Final repliği daha
  duygusal olabilir."
If you are not sure, use "kucuk". Crowding and pacing are always "kucuk". The wording, timing or placement of a spoken
line, or a mixed emotion in one moment, is "kucuk" unless the line contradicts a fact of the story.
At most 6 problems, serious first. Write in simple everyday Turkish (no technical words).
Return ONLY JSON: {"sorunlar": [{"alan": "olaylar|mantik|kurulum|cember|kisiler|genel", "onem": "ciddi|kucuk",
"sorun": "...", "oneri": "..."}]}"""

DUZELT_ISTEGI = """CURRENT SCREENPLAY (JSON):
{senaryo}

{gorev}
Items of "fikir_ogeleri" are the person's own story: keep every one of them in the film and keep the list; close
gaps around them with causes, setups or a small extra event, never by changing or removing them.
Return the full JSON in the same format, with the SMALLEST POSSIBLE CHANGE: change only the events and fields the
task points to; copy every other event, neden, Story Circle step, person, logic row and setup WORD FOR WORD. Keep the
number of events unless the task demands otherwise. An overloaded event is fixed by DROPPING detail from that event
only (keep its setup/payoff, its line and its zorunlu items), never by moving the detail into another event. Then check that nothing else broke: every Story Circle step is
still visible in its "olay", postures still carry over, every setup still comes before its payoff, no logic question
is left unanswered (update numbers if events moved)."""


_OLCUM = threading.local()


def _sor(sistem, kullanici, sahte, ad="yazar"):
    import abonelik
    sec = abonelik.secim()
    t0 = time.time()
    try:
        r = abonelik.sor(sistem, [{"rol": "user", "metin": kullanici, "gorseller": []}], sec["saglayici"],
                         YAZAR_MODELI if sec["saglayici"] == "claude" else sec["model"], sahte=sahte, zaman=ZAMAN)
    finally:
        if getattr(_OLCUM, "liste", None) is not None:
            _OLCUM.liste.append({"ad": ad, "sn": round(time.time() - t0, 1)})
    return r["metin"]


def _olcumlu(f):
    """Model çağrılarının sürelerini senaryoya `sureler` olarak ekler."""
    def sar(*a, **k):
        _OLCUM.liste, t0 = [], time.time()
        try:
            s = f(*a, **k)
            s["sureler"] = {"cagrilar": _OLCUM.liste, "cagri_sayisi": len(_OLCUM.liste),
                            "toplam": round(time.time() - t0, 1)}
            return s
        finally:
            _OLCUM.liste = None
    return sar


ORNEK_SENARYO = {
    "baslik": "Resim", "tek_cumle": "Telefona dalan Can, kardeşinin çizdiği resmi görünce ona döner.",
    "mekan": "Evde oturma odası, akşam", "sir": "Can kardeşini seviyor ama telefona kapanıp onu fark etmiyor.",
    "kisiler": [{"ad": "Can", "rol": "abi, 16 yaşında", "ozellik": "kapüşonlu, elinde telefon"},
                {"ad": "Ela", "rol": "kardeş, 7 yaşında", "ozellik": "örgülü saç, elinde boya kalemiyle çizilmiş resim"}],
    "cember": [{"adim": 1, "ad": "Sen", "olay": 1, "metin": "Can koltukta telefona gömülü."},
               {"adim": 2, "ad": "İhtiyaç", "olay": 1, "metin": "Ela abisinin ilgisini istiyor; Can bunu görmüyor."},
               {"adim": 3, "ad": "Git", "olay": 2, "metin": "Can bakmadan kardeşini geri çeviriyor."},
               {"adim": 4, "ad": "Ara", "olay": 2, "metin": "Ela kırılıp resmi yere bırakıyor ve gidiyor."},
               {"adim": 5, "ad": "Bul", "olay": 3, "metin": "Can resmi alıyor; çizimde ikisi el ele."},
               {"adim": 6, "ad": "Bedel", "olay": 3, "metin": "Can kardeşini kırdığını anlıyor; o an geri gelmiyor."},
               {"adim": 7, "ad": "Dönüş", "olay": 4, "metin": "Can telefonu bırakıp Ela'nın kapısını çalıyor."},
               {"adim": 8, "ad": "Değişim", "olay": 4, "metin": "Telefona dalan Can şimdi resmi duvara asıp onu övüyor."}],
    "olaylar": ['Can koltukta telefona gömülü; Ela elinde resimle yanına gelir. Ela: "Abi, bak!"',
                'Can bakmadan elini sallar; Ela resmi yere bırakıp odasına gider. Can: "Sonra, Ela."',
                "Bu yüzden Can yerdeki resmi alır; çizimde ikisi el ele duruyor.",
                'Can telefonu bırakıp Ela\'nın kapısını çalar; resmi duvara asar. Can: "Çok güzel olmuş."'],
    "nedenler": ["Akşam; Ela okulda çizdiği resmi abisine göstermek istiyor.",
                 "Can telefona dalmış, kardeşine bakmıyor; Ela kırılıyor.",
                 "Resim Can'ın ayağının dibinde kaldı; Can merak edip bakıyor.",
                 "Resimde kendini kardeşinin elini tutarken görüyor; ona haksızlık ettiğini anlıyor."],
    "zorunlu": [["Can telefona gömülü", "Ela resimle gelir", 'Ela: "Abi, bak!"'],
                ["Can bakmadan el sallar", "Ela resmi yere bırakıp gider", 'Can: "Sonra, Ela."'],
                ["Can yerdeki resmi alır", "çizimde ikisi el ele"],
                ["Can telefonu bırakır", "resmi duvara asar", 'Can: "Çok güzel olmuş."']],
    "mantik": [{"soru": "Can neden kardeşine bakmıyor?", "cevap": "Telefona gömülü (1. olay)."},
               {"soru": "Ela neden gidiyor?", "cevap": "Abisi bakmadan el sallayıp onu geri çevirdi (2. olay)."},
               {"soru": "Resim Can'ın eline nasıl geçiyor?", "cevap": "Ela onu yere bırakıp gitti (2. olay)."},
               {"soru": "Can neden fikrini değiştiriyor?", "cevap": "Resimde ikisini el ele görüyor (3. olay)."}],
    "fikir_ogeleri": [{"oge": "Can telefona dalmış", "olay": 1}, {"oge": "kardeşi çizdiği resmi göstermek istiyor", "olay": 1},
                      {"oge": "Can resmi görünce kardeşine dönüyor", "olay": 4}],
    "kurulum": [{"kurulum": "Ela resmi yere bırakır", "kurulum_olay": 2, "karsilik": "Can yerdeki resmi alır", "karsilik_olay": 3},
                {"kurulum": "Can telefona gömülü", "kurulum_olay": 1, "karsilik": "Can telefonu bırakır", "karsilik_olay": 4}]}


def _yazar_talimati(sure):
    return (YAZAR_TALIMATI.format(sure_kurali=_sure_kurali(sure), en_az_soru=soru_siniri(sure))
            + "\n\nA GOOD 20-SECOND EXAMPLE (different story — copy its shape, not its content; note the short events,"
            " 2 Story Circle steps per event, the zorunlu lists and the emotional price):\n"
            + json.dumps(ORNEK_SENARYO, ensure_ascii=False))


def _model_json(s):
    """Modele geri gönderilen senaryo (denetim alanları olmadan)."""
    return json.dumps({k: v for k, v in s.items() if k not in ("gecti", "sorunlar", "turlar", "fikir", "sureler", "_uyari")},
                      ensure_ascii=False, indent=1)


def _yaz_cagir(sistem, kullanici, sahte, sure, eski=None, istek=""):
    """Yazar çağrısı → normalleştirilmiş senaryo. Bozuk cevapta anlaşılır hata."""
    metin = _sor(sistem, kullanici, sahte)
    o = json_coz(metin)
    if not o or not (o.get("olaylar") or o.get("cember")):
        raise HTTPException(502, "Senaryo yarım ya da okunamaz geldi. Bir kez daha dene; olmazsa fikrini biraz daha açık yaz.")
    s = zorunlu_tamamla(normalle(o, sure=sure))
    if eski:
        ogeleri_koru(eski, s, istek)
        _etiket_suz(s, [k.get("etiket") for k in eski.get("kisiler") or []])
        s["fikir"] = eski.get("fikir") or ""
        for k in s["kisiler"]:   # kayıtlı kişinin etiketi kaybolmasın
            ek = next((e for e in eski.get("kisiler") or [] if _katla(e["ad"]) == _katla(k["ad"]) and e.get("etiket")), None)
            if ek and not k.get("etiket"):
                k["etiket"] = ek["etiket"]
    return s


def ogeleri_koru(eski, yeni, istek=""):
    """Düzeltmeden sonra fikir öğeleri aynı kalır: model bir öğeyi silerse öğe geri konur (olayı boş kalır, denetim
    yakalar). Kullanıcı /duzelt isteğinde o öğeyi açıkça andıysa silinmesine izin verilir."""
    eskiler = eski.get("fikir_ogeleri") or []
    if not eskiler:
        return yeni
    yeniler = {_katla(o["oge"]): o.get("olay") for o in yeni.get("fikir_ogeleri") or []}
    istek_kok = {_stem(w) for w in re.findall(_KELIME, istek or "") if len(w) >= 4}
    sonuc = []
    for o in eskiler:
        k = _katla(o["oge"])
        if k in yeniler:
            sonuc.append({"oge": o["oge"], "olay": yeniler[k]})
        elif istek_kok & {_stem(w) for w in re.findall(_KELIME, o["oge"]) if len(w) >= 4}:
            continue   # kullanıcı bu öğeyi açıkça değiştirmek istedi
        else:
            sonuc.append({"oge": o["oge"], "olay": None})
    yeni["fikir_ogeleri"] = sonuc
    return yeni


def _etiket_suz(s, izinli):
    """Etiket yalnız kullanıcının seçtiği kayıtlı kişilerde kalır (model uydurmasın)."""
    izinli = {e for e in izinli if e}
    for k in s["kisiler"]:
        if k.get("etiket") not in izinli:
            k.pop("etiket", None)
    return s


OKUNAMADI = "Bağımsız mantık kontrolü bu sefer okunamadı."


def _elestir(s, onceki=None):
    """Bağımsız eleştirmen turu -> sorunlar (kaynak: elestirmen). `onceki`: bir önceki turda bulunan sorunlar."""
    kul = f"DURATION: {s['sure']} seconds\nSCREENPLAY (JSON):\n{_model_json(s)}"
    if onceki:
        kul += ("\n\nTHIS IS A REVISED VERSION. Earlier problems (check whether each is fixed; repeat only those that are "
                "not):\n" + "\n".join(f"- {x['sorun']}" for x in onceki) +
                "\nReport a NEW problem only if a normal viewer watching once would really be confused by it.")
    metin = _sor(ELESTIRMEN_TALIMATI, kul, sahte=lambda: json.dumps(_sahte_elestiri(s), ensure_ascii=False), ad="elestirmen")
    o = json_coz(metin)
    if o is None:
        return [{"alan": "genel", "sorun": OKUNAMADI, "onem": "ciddi",   # kapı sessizce açılmasın
                 "oneri": "'Değiştir' kutusuna 'kontrol et' yazıp bir kez daha gönder.", "kaynak": "elestirmen"}]
    return [{**x, "kaynak": "elestirmen"} for x in _sorunlar(o.get("sorunlar"))][:6]


def _sorun_satirlari(sorunlar):
    return "\n".join(f"- [{x['alan']}] {x['sorun']}" + (f" → {x['oneri']}" if x.get("oneri") else "") for x in sorunlar)


def _anilan_olaylar(sorunlar):
    """Sorun metinlerinde adı geçen olay numaraları ("2. olay", "2., 3. ve 4. olaylarda", "olay 3")."""
    n = set()
    for x in sorunlar:
        metin = f"{x.get('sorun', '')} {x.get('oneri', '')}"
        for m in re.finditer(r"((?:\d+\.?\s*(?:,|ve|ile|-|–)?\s*)+)olay", metin):
            n.update(int(d) for d in re.findall(r"\d+", m.group(1)))
        n.update(int(d) for d in re.findall(r"olay\s*(\d+)", metin))
    return n


def degisim_uyarisi(eski, yeni, sorunlar):
    """En küçük değişiklik denetimi: sorunlarda anılmayan olaylar değiştiyse küçük uyarı (yerel)."""
    anilan = _anilan_olaylar(sorunlar)
    if not anilan or len(eski["olaylar"]) != len(yeni["olaylar"]):
        return []
    degisen = [i + 1 for i, (a, b) in enumerate(zip(eski["olaylar"], yeni["olaylar"])) if a != b and i + 1 not in anilan]
    if not degisen:
        return []
    return [{"alan": "olaylar", "onem": "kucuk", "kaynak": "denetim",
             "sorun": f"Düzeltme sırasında sorunla ilgisi olmayan {', '.join(map(str, degisen))}. olay da değişti.",
             "oneri": "Bu olayları oku; istemediğin bir değişiklik varsa 'Değiştir' kutusuyla geri al."}]


def _onar(s, sorunlar):
    anilan = sorted(_anilan_olaylar(sorunlar))
    gorev = ("PROBLEMS FOUND BY A SCEPTICAL READER AND THE CHECKER (fix every one):\n" + _sorun_satirlari(sorunlar)
             + (f"\nThe problems point to event(s) {', '.join(map(str, anilan))}: change those (and only what they force);"
                " every other event stays word for word." if anilan else ""))
    kul = (f"ORIGINAL IDEA (Turkish): {s.get('fikir') or s.get('tek_cumle')}\n\n"
           + DUZELT_ISTEGI.format(senaryo=_model_json(s), gorev=gorev))
    yeni = _yaz_cagir(_yazar_talimati(s["sure"]), kul, lambda: json.dumps(_sahte_onar(s), ensure_ascii=False),
                      s["sure"], eski=s)
    yeni["_uyari"] = degisim_uyarisi(s, yeni, sorunlar)
    return yeni


def _tamamla(s, en_cok_tur=ELESTIRI_TURU):
    """Denetim + eleştirmen; sorun varsa yazar düzeltir (en çok `en_cok_tur` kez). Kalan sorunlar senaryoda döner."""
    turlar, elest, en_iyi = 0, None, None
    while True:
        uyari = s.pop("_uyari", [])
        elest = _elestir(s, elest)
        sorunlar = senaryo_denetle(s) + elest + uyari
        n = len(ciddiler(sorunlar))
        if en_iyi is not None and n >= en_iyi[2]:
            break   # düzeltme ciddi sorunları azaltmadı: dur, en iyi sürüm döner
        en_iyi = (s, sorunlar, n)
        duzeltilecek = [x for x in ciddiler(sorunlar) if x["sorun"] != OKUNAMADI]
        if not duzeltilecek or turlar >= en_cok_tur:   # küçük sorunlar için yeniden yazma yok
            break
        try:
            s = _onar(s, duzeltilecek)
        except HTTPException:
            break   # düzeltme gelmediyse eldeki en iyi sürüm döner
        turlar += 1
    s, sorunlar, _ = en_iyi
    s.pop("_uyari", None)
    sorunlar = ciddiler(sorunlar) + [x for x in sorunlar if x not in ciddiler(sorunlar)]   # ciddiler önce
    s["sorunlar"], s["gecti"], s["turlar"] = sorunlar, not ciddiler(sorunlar), turlar
    return s


@_olcumlu
def senaryo_yaz(metin, sure=20, karakterler=None, dizi=None, en_cok_tur=ELESTIRI_TURU):
    metin = str(metin or "").strip()
    if len(metin) < 10:
        raise HTTPException(400, "Aklındaki hikâyeyi bir iki cümleyle anlat (en az birkaç kelime).")
    sure = sure_duzelt(sure)
    import hikaye
    et = hikaye._etiketler(karakterler or [])
    kul = (f"IDEA (Turkish): {metin}\nDURATION: {sure} seconds\n"
           + (f"SAVED PEOPLE: {', '.join(f'{e[1]} ({e[2]})' if e[2] else e[1] for e in et)}\n" if et else ""))
    if dizi:
        import dizi as D
        kul += D.baglam(dizi)
    s = _yaz_cagir(_yazar_talimati(sure), kul, lambda: _sahte_yazar(metin, sure, et), sure)
    s["fikir"] = metin
    _etiket_suz(s, [e[1] for e in et])
    for kid, etiket, _ in et:   # kayıtlı kişiler: etiket güvenceye
        ad = etiket[1:].replace("_", " ")
        k = next((k for k in s["kisiler"] if _katla(k["ad"]) in (_katla(ad), _katla(etiket[1:]))), None)
        if k:
            k["etiket"] = etiket
    return _tamamla(s, en_cok_tur)


@_olcumlu
def senaryo_duzelt(s, istek, en_cok_tur=ELESTIRI_TURU):
    istek = str(istek or "").strip()
    if not isinstance(s, dict) or not (s.get("olaylar") or s.get("cember")):
        raise HTTPException(400, "Düzeltilecek senaryo gelmedi; önce senaryoyu yazdır.")
    if len(istek) < 3:
        raise HTTPException(400, "Neyi değiştirmek istediğini yaz (ör. \"sonu mutlu bitsin\").")
    fikir = s.get("fikir")
    s = normalle(s)
    gorev = (f"THE USER WANTS THIS CHANGE (Turkish, apply it fully even if it changes the plot): {istek}\n"
             "Every item of \"fikir_ogeleri\" stays in the film unless this request explicitly changes that item.")
    acik = s.get("sorunlar") or []
    if acik:
        gorev += ("\nOPEN PROBLEMS OF THE CURRENT VERSION (fix the 'ciddi' ones too; fix the others only if the request "
                  "asks for it):\n" + _sorun_satirlari([{**x, "alan": f"{x['alan']}/{x.get('onem', 'ciddi')}"} for x in acik]))
    kul = (f"ORIGINAL IDEA (Turkish): {fikir or s['tek_cumle']}\n\n" + DUZELT_ISTEGI.format(senaryo=_model_json(s), gorev=gorev))
    yeni = _yaz_cagir(_yazar_talimati(s["sure"]), kul, lambda: json.dumps(_sahte_istek(s, istek), ensure_ascii=False),
                      s["sure"], eski=s, istek=istek)
    return _tamamla(yeni, en_cok_tur)


# --- uç noktalar -----------------------------------------------------------------------------------------------------
def _govde_al(govde):
    if not isinstance(govde, dict):
        raise HTTPException(400, "İstek okunamadı; sayfayı yenileyip tekrar dene.")
    return govde


def _guvenli(f, *a, **k):
    try:
        return f(*a, **k)
    except HTTPException:
        raise
    except Exception as e:   # asla 500 değil
        raise HTTPException(502, f"Senaryo hazırlanırken beklenmedik bir sorun oldu; tekrar dene. ({str(e)[:120]})")


@router.post("/api/senaryo/yaz")
def yaz_api(govde: dict):
    g = _govde_al(govde)
    kar = g.get("karakterler") or []
    kar = [str(k) for k in kar] if isinstance(kar, list) else []
    return _guvenli(senaryo_yaz, g.get("metin"), g.get("sure"), kar, g.get("dizi") or None)


@router.post("/api/senaryo/duzelt")
def duzelt_api(govde: dict):
    g = _govde_al(govde)
    return _guvenli(senaryo_duzelt, g.get("senaryo"), g.get("istek"))


@router.post("/api/senaryo/denetle")
def denetle_api(govde: dict):
    g = _govde_al(govde)
    if not isinstance(g.get("senaryo"), dict):
        raise HTTPException(400, "Denetlenecek senaryo gelmedi.")
    sorunlar = _guvenli(lambda: senaryo_denetle(normalle(g["senaryo"], adlari_duzelt=False)))
    return {"gecti": not ciddiler(sorunlar), "sorunlar": sorunlar}


@router.post("/api/senaryo/plan-metni")
def plan_metni_api(govde: dict):
    """Kolaylık: planlayıcıya gidecek STORY BIBLE bloğunu gösterir (önizleme / hata ayıklama)."""
    g = _govde_al(govde)
    if not isinstance(g.get("senaryo"), dict):
        raise HTTPException(400, "Senaryo gelmedi.")
    return {"metin": _guvenli(plana_metin, normalle(g["senaryo"], adlari_duzelt=False))}


# --- sahte mod (FABRIKA_SAHTE=1): anlamlı, denetimden geçen senaryo ------------------------------------------------
def sahte_senaryo(metin, sure=20, etiketler=None):
    """Sahte mod: denetimden geçen anlamlı senaryo (20/30 sn: 4 olay, 50/60 sn: 9 olay)."""
    sure = sure_duzelt(sure)
    h = etiketler[0][1][1:].replace("_", " ") if etiketler else "Deniz"
    yer = next((m.group(1) for m in re.finditer(r"\b([A-ZÇĞİÖŞÜ][a-zçğıöşü]{2,})['’]", metin or "")), "")
    kisa = sure <= 30
    ilk = (f'{h} ve Elif terasta çay içiyor; Elif, {h}\'in nasırlı ellerine takılıyor. {h}: "Kick boks. Çocukluktan."',
           "Hafta sonu buluşmaları; Elif ellerini ilk kez yakından görüyor.")
    if kisa:
        cift = [ilk,
                ('Ama Maskeliler motosikletten inip Elif\'in çantasını kapmaya çalışıyor. Elif: "Bırak!"',
                 "Çantacılar turistik terasta masadaki çantayı kolay hedef görüyor."),
                (f"Bu yüzden {h} ayağa kalkıp kick boks tekmesiyle bir maskeliyi yere seriyor.",
                 f"Elif'in kolu çantayla birlikte çekiliyor; {h} onu korumak zorunda."),
                (f'Bu yüzden Maskeliler kaçıyor; Elif, {h}\'in sıyrılan kolunu peçeteyle sarıyor. Elif: "Kahramanım."',
                 "Plan bozuldu, çanta alınamadı; yakalanmak istemiyorlar.")]
        kur = [{"kurulum": f"{h}'in nasırlı elleri ve kick boks sözü", "kurulum_olay": 1,
                "karsilik": "Maskeliyi tek tekmeyle yere seriyor", "karsilik_olay": 3}]
        cember_olay = [1, 1, 2, 2, 3, 3, 4, 4]
    else:
        cift = [ilk,
                ("Garson Mert tezgâhın arkasında telefonuyla sipariş alıyor, gözü kaldırımda.",
                 "Kafe kalabalık değil; Mert boşta, kaldırımı görüyor."),
                ('Ama Maskeliler motosikletle kaldırıma yanaşıyor; biri Elif\'in çantasına uzanıyor. Elif: "Bırak!"',
                 "Çantacılar turistik terasta masadaki çantayı kolay hedef görüyor."),
                (f"Bu yüzden {h} ayağa kalkıp maskelinin bileğini tutuyor.", "Elif'in kolu çantayla birlikte çekiliyor."),
                (f"Maskeli kurtulmaya çalışınca {h} kick boks tekmesiyle onu yere seriyor.", "Maskeli bileğini çekip vurmaya kalkıyor."),
                (f"Ama ikinci maskelinin sopası {h}'in koluna iniyor; {h} dizinin üstüne çöküyor.",
                 "İkinci maskeli arkadaşını kurtarmak istiyor."),
                ('Bunu gören Mert telefonla polisi arıyor. Mert: "Polis, çabuk!"', "Mert sopayı görüyor, telefon zaten elinde."),
                ("Bu yüzden Maskeliler siren sesini duyup motosikletle kaçıyor.", "Yakalanmak istemiyorlar."),
                (f'{h} kalkıp masaya oturuyor; Elif kolunu peçeteyle sarıyor. Elif: "Kahramanım."',
                 "Tehlike geçti; Elif ona minnettar.")]
        kur = [{"kurulum": f"{h}'in nasırlı elleri ve kick boks sözü", "kurulum_olay": 1,
                "karsilik": "Maskeliyi tek tekmeyle yere seriyor", "karsilik_olay": 5},
               {"kurulum": "Mert'in elindeki telefon", "kurulum_olay": 2, "karsilik": "Mert polisi arıyor", "karsilik_olay": 7}]
        cember_olay = [1, 1, 3, 4, 5, 6, 9, 9]
    olaylar, nedenler = [c[0] for c in cift], [c[1] for c in cift]
    mantik = [{"soru": "Maskeliler neden burada?", "cevap": "Turistik teraslarda çanta kapıyorlar."},
              {"soru": "Neden silah değil de el ile?", "cevap": "Amaçları çanta; gürültü ve dikkat istemiyorlar."},
              {"soru": f"{h} dövüşmeyi nereden biliyor?", "cevap": "Çocukluktan kick boks; 1. olayda söylüyor."},
              {"soru": "Neden kaçıyorlar?", "cevap": f"Çanta alınamadı, {h} birini yere serdi; yakalanmak istemiyorlar."}]
    if not kisa:
        mantik += [{"soru": "Polis neden geliyor?", "cevap": "Mert olayı görüp arıyor (7. olay)."},
                   {"soru": "Elif neden şaşırıyor?", "cevap": f"{h} kick boksu ondan saklıyordu; şiddetten uzak durmak istiyor."}]
    kisiler = [{"ad": h, "rol": "kahraman", "ozellik": "çocukluktan kick boks bilir, nasırlı eller",
                **({"etiket": etiketler[0][1]} if etiketler else {})},
               {"ad": "Elif", "rol": "sevgili", "ozellik": "krem trençkot, meraklı"},
               {"ad": "Maskeliler", "rol": "2 çantacı", "ozellik": "siyah maske, motosiklet"}]
    if not kisa:
        kisiler.append({"ad": "Mert", "rol": "garson", "ozellik": "önlüklü, elinde telefon"})
    adim = [f"{h} sevgilisiyle sakin bir öğleden sonrada.", f"{h} kick boks geçmişini saklıyor; sakin biri görünmek istiyor.",
            "Maskeliler çantaya uzanınca olayın içine düşüyor.", "Elif'i bırakmadan maskelilerle uğraşıyor.",
            "Çantayı ve Elif'i kurtarıyor.", "Geçmişi ortaya çıkıyor, kolu yaralanıyor.",
            "Masaya geri dönüyorlar.", "Artık saklamıyor; Elif ona 'Kahramanım' diyor."]
    zorunlu = [[re.split(r"[;.]", o)[0][:80]] + [f'"{x}"' for x in _replikler(o)][:1] for o in olaylar]
    return zorunlu_tamamla({"baslik": "Terasta Saldırı", "tek_cumle": metin[:200], "sure": sure, "zorunlu": zorunlu,
            "mekan": (f"{yer}, " if yer else "") + "şehirde bir kafe terası, gün batımı",
            "sir": f"{h} kick boks geçmişini Elif'ten saklıyor.", "kisiler": kisiler,
            "cember": [{"adim": i + 1, "ad": ADIMLAR[i], "olay": cember_olay[i], "metin": m} for i, m in enumerate(adim)],
            "olaylar": olaylar, "nedenler": nedenler, "mantik": mantik, "kurulum": kur,
            "fikir_ogeleri": [{"oge": "çay içiyorlar", "olay": 1}, {"oge": "saldırı", "olay": 2 if kisa else 3},
                              {"oge": "onu koruyor", "olay": 3 if kisa else 5}]})


def _sahte_yazar(metin, sure, et):
    s = json.dumps(sahte_senaryo(metin, sure, et), ensure_ascii=False)
    if "SAHTE_KIRIK" in metin:
        return "Üzgünüm, şu an senaryo yazamıyorum."
    if "SAHTE_BOZUK" in metin:   # kod çiti + sondaki virgül + yarım kalmış son
        return "```json\n" + s[:-1] + ', "notlar": ["x",],\n```'
    return s


def _sahte_elestiri(s):
    if "SAHTE_ELESTIRI" in (s.get("fikir") or "") and "(düzeltildi)" not in s.get("tek_cumle", ""):
        return {"sorunlar": [{"alan": "mantik", "onem": "ciddi", "sorun": "Polis neden gelmiyor, belli değil.",
                              "oneri": "Garsonun aradığını göster."}]}
    if "SAHTE_INAT" in (s.get("fikir") or ""):   # düzeltme işe yaramıyor: yakınsama denetimi
        return {"sorunlar": [{"alan": "olaylar", "onem": "ciddi", "sorun": "2. olayda kız neden ayakta, belli değil.",
                              "oneri": "2. olayda kalkmasını göster."}]}
    if "SAHTE_KUCUK" in (s.get("fikir") or ""):
        return {"sorunlar": [{"alan": "olaylar", "onem": "kucuk", "sorun": "Final biraz hızlı.", "oneri": "Bir bakış ekle."},
                             {"alan": "genel", "sorun": "Önemi yazılmamış not."}]}
    return {"sorunlar": []}


def _sahte_onar(s):
    return {**s, "tek_cumle": s["tek_cumle"] + " (düzeltildi)"}


def _sahte_istek(s, istek):
    return {**s, "tek_cumle": f"{s['tek_cumle']} — istek: {istek}"}
