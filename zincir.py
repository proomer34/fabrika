"""zincir — Stüdyo üretim kapısı (PLAN_STUDYO.md · C, FILM_KURALLARI.md A1–A5).

Kör zincir yok: parça N+1, parça N incelenip onaylanmadan üretilemez ve her zaman parça N'nin SON KARESİNDEN
(image-to-video) başlar. Her parça sunucunun standart teklif → onay → iş akışıyla üretilir (fiyat onayı, aylık limit,
çift gönderim kilidi aynen geçerli). Parça işi üç adımdır:
  0 zincir_kapi       (ücretsiz) onaydan sonra koşulları yeniden denetler; tutmazsa iş ücretsiz durur
  1 video             magi2 = WaveSpeed MAGI-2 (tur "wavespeed"), seedance / happywan = fal (tur "fal")
  2 zincir_parca_isle (ücretsiz) son kare + 2 kare/sn inceleme sayfası + otomatik kalite kontrol (abonelik görsel modeli)
Durum veri/zincir/<proje>.json'da; işler sunucunun iş tablosunda (sunucu yeniden başlasa da kaldığı yerden sürer).
"""
import copy
import hashlib
import json
import math
import re
import threading

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import fal_katman as fk
import sunucu as S
import wavespeed as ws

router = APIRouter()
KLASOR = S.VERI / "zincir"
KLASOR.mkdir(parents=True, exist_ok=True)
_KILIT = threading.RLock()
_PROJE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SURUYOR = ("kuyrukta", "isleniyor")

HAPPYWAN = "alibaba/happy-wan/image-to-video"
SEEDANCE_I2V = {"480p": "bytedance/seedance-2.5/flash/image-to-video", "720p": "bytedance/seedance-2.5/flash/image-to-video",
                "1080p": "bytedance/seedance-2.5/us/image-to-video"}
MOTORLAR = {
    "magi2": {"ad": "MAGI-2 (WaveSpeed)", "en_az_sn": ws.EN_AZ_SN, "en_cok_sn": ws.EN_COK_SN, "cozunurlukler": ["1080p"],
              "denenmis": True, "not": "Denenmiş yol. Her zaman 1080p, sesiyle birlikte üretir."},
    "seedance": {"ad": "Seedance 2.5 (fal)", "en_az_sn": 4, "en_cok_sn": 30, "cozunurlukler": ["480p", "720p", "1080p"],
                 "denenmis": False, "not": "Seedance başka araçlarda kullanıldı; parça parça zincirde henüz denenmedi. "
                                           "Fiyat çözünürlüğe göre değişir."},
    "happywan": {"ad": "HappyWan (fal)", "en_az_sn": 2, "en_cok_sn": 45, "cozunurlukler": ["480p", "720p", "1080p"],
                 "denenmis": False, "not": "Henüz denenmedi; ilk kullanımda kısa bir parça ile dene."},
}


# ---------------- durum dosyası ----------------
def _yol(proje):
    if not _PROJE.match(proje or ""):
        raise HTTPException(400, "Geçersiz film adı.")
    return KLASOR / f"{proje}.json"


def _oku(proje):
    y = _yol(proje)
    return json.loads(y.read_text()) if y.exists() else {"proje": proje, "parcalar": {}}


def _yaz(st):
    y = _yol(st["proje"])
    gecici = y.with_suffix(".tmp")
    gecici.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    gecici.replace(y)


def _ozet(sahne):
    return hashlib.sha1(json.dumps(sahne, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _isler(proje, anahtar="zincir_proje"):
    """Bu filme bağlı işler, yeniden eskiye (ek alanından)."""
    sonuc = []
    for r in S._sql("SELECT id, durum, hata, tutar, ek, dosyalar FROM isler WHERE ek LIKE ? ORDER BY rowid DESC",
                    (f'%"{anahtar}": "{proje}"%',)):
        ek = json.loads(r["ek"] or "{}")
        if ek.get(anahtar) == proje:
            sonuc.append({**r, "ek": ek})
    return sonuc


def _parca(st, n, haric=None, isler=None):
    """Parça n'nin güncel hâli: kayıt + iş tablosundaki son iş (yeni iş henüz işlenmediyse 'uretiliyor' / 'hata')."""
    p = dict(st["parcalar"].get(str(n)) or {})
    eski = set(p.get("eski_isler") or [])
    isler = isler if isler is not None else _isler(st["proje"])
    benim = [j for j in isler if j["ek"].get("zincir_parca") == n and j["id"] not in eski and j["id"] != haric]
    son = benim[0] if benim else None
    durum = p.get("durum") or "bekliyor"
    if son and son["id"] != p.get("is_id"):
        durum = "hata" if son["durum"] == "hata" else "uretiliyor"
        p["hata"] = son["hata"] if son["durum"] == "hata" else None
    p.update(n=n, durum=durum)
    if son:
        p["is_id"] = son["id"]
        p["maliyet"] = round(son["tutar"] or 0, 4)
    p.setdefault("maliyet", 0)
    return p


# ---------------- ffmpeg yardımcıları (araclar/magi_zincir.py de kullanır) ----------------
def son_kare_cikar(video, hedef):
    import film
    for geri in ("-0.1", "-0.5", "-1.5"):
        try:
            film._ffmpeg("-sseof", geri, "-i", video, "-frames:v", "1", "-update", "1", hedef)
        except RuntimeError:
            continue
        if hedef.exists() and hedef.stat().st_size:
            return hedef
    raise RuntimeError("Videonun son karesi çıkarılamadı.")


def inceleme_sayfasi(video, hedef):
    """2 kare/sn, satırda 10 kare: tek resimde bütün parça (gözle süreklilik kontrolü)."""
    import film
    adet = max(1, math.ceil((film._sure(video) or 1) * 2))
    sutun = min(10, adet)
    film._ffmpeg("-i", video, "-vf", f"fps=2,scale=240:-2,tile={sutun}x{math.ceil(adet / sutun)}", "-frames:v", "1",
                 "-q:v", "3", hedef)
    return hedef


# ---------------- otomatik kalite kontrol ----------------
KK_TALIMATI = """You are the continuity checker of ONE part of a short AI-generated film. An image-to-video model made this part
starting from a given first frame. You get frames of the part in order (the LAST film image is the FINAL frame), the
planned start state, the planned shots, and the planned END state (the state the next part must start from).
1. son_durum: describe the world in the FINAL frame as a STATE line for the next part, in plain English only. Writing rules
   (the video model takes every word literally): name every person with their name from PEOPLE (never count them: not
   "two men", not "exactly"); for each person say WHERE they are and their POSTURE (standing / sitting / lying / kneeling)
   and facing direction; for every prop say where it is and its state (upright, toppled on its side, broken, on the floor,
   in whose hand). Positive wording only — say what IS there; never use "no", "not", "without", "empty", "never",
   "nobody", "none", "nothing". Plain words, no quality adjectives.
2. uyusuyor: does the FINAL frame match the planned END state? true / false (small framing differences are fine; a toppled
   thing standing again, a person in another place, a missing or extra person are NOT fine). null if no END state is given.
3. sorunlar: real visible defects, each one simple Turkish sentence that says what is wrong: extra or missing people
   compared to the plan, a duplicated person, objects that teleport / appear / disappear between frames, a person whose
   look changes, action that contradicts the planned shots, and every way the final frame differs from the END state.
4. maddeler (only when a PLANNED END ITEMS list is given): one entry for EACH listed item, in the same order:
   {"ad": exact item name, "uyusuyor": true|false, "alan": the field that differs — "yer" | "durus" | "hal" | "elinde" |
   "yok" (item not visible), "gorulen": what you SEE for that field in the same terms as the plan (yer = one of the PLACE
   ids if one fits, else a short English place phrase; durus / hal = short English phrase like "stands upright" or
   "lies on its side"; elinde = list of item names), "gorulen_cumle": one short positive English sentence of what you see,
   "aciklama": one simple Turkish sentence for the user, like "Parça 2'nin sonunda sandalye devrik olmalıydı; videoda dik
   duruyor."}. For a matching item only "ad" and "uyusuyor": true are needed. Add every extra person you see as
   {"ad": ..., "uyusuyor": false, "alan": "fazla", "gorulen_cumle": ..., "aciklama": ...}.
Return ONLY JSON: {"son_durum": "...", "son_durum_tr": "the same in simple Turkish", "uyusuyor": true|false|null,
"maddeler": [...], "sorunlar": ["..."], "genel": "one short Turkish sentence verdict"}"""


def _kk_sahte(bilgi):
    hedef = bilgi.get("hedef_durum") or ""
    maddeler = bilgi.get("maddeler") or []
    if bilgi.get("sahte_uyusmaz") and maddeler:   # dünya defterli plan: ilk eşya dik kalmış gibi (klasik hata)
        e = next((m for m in maddeler if m["tur"] != "kisi"), maddeler[0])
        cevap = [{"ad": m["ad"], "uyusuyor": True} for m in maddeler]
        cevap[maddeler.index(e)] = {"ad": e["ad"], "uyusuyor": False, "alan": "durus", "gorulen": "stands upright",
                                    "gorulen_cumle": f"The {e['ad']} stands upright.",
                                    "aciklama": f"Parça {bilgi.get('parca')}'in sonunda {e['ad']} devrik olmalıydı; videoda dik duruyor (sahte kontrol)."}
        return json.dumps({"son_durum": f"The {e['ad']} stands upright.", "son_durum_tr": "Sahte kontrol: eşya dik duruyor.",
                           "uyusuyor": False, "maddeler": cevap, "sorunlar": [], "genel": "Sahte kontrol: son kare planla uyuşmuyor."},
                          ensure_ascii=False)
    if "SAHTE_UYUSMAZ" in hedef:
        return json.dumps({"son_durum": "Observed in the final frame (fake check): the table stands upright, Ali sits on the chair",
                           "son_durum_tr": "Sahte kontrol: masa dik duruyor, Ali sandalyede oturuyor.", "uyusuyor": False,
                           "sorunlar": ["Sahte kontrol: son karede masa dik duruyor; planda devrik olmalıydı."],
                           "genel": "Sahte kontrol: son kare planla uyuşmuyor."}, ensure_ascii=False)
    return json.dumps({"son_durum": hedef or "Fake check: the scene as planned.", "son_durum_tr": "Sahte kontrol: plandaki gibi.",
                       "uyusuyor": True if hedef else None, "sorunlar": [], "genel": "Sahte kontrol: sorun görülmedi."},
                      ensure_ascii=False)


def kalite_kontrol(video, son_kare, bilgi, on_ek):
    """bilgi: {durum, hedef_durum, cekimler, karakterler}. Sade Türkçe sonuç; denetim yapılamazsa geçmiş sayılmaz."""
    import abonelik
    import film
    sure = film._sure(video) or 1.0
    kareler, metin = [], []
    for ci, c in enumerate(bilgi.get("cekimler") or [], 1):
        if len(kareler) >= 6:
            break
        t = min((float(c.get("bas", 0)) + float(c.get("son", 0))) / 2, max(0.0, sure - 0.2))
        f = KLASOR / f"{on_ek}_kk{ci}.jpg"
        try:
            film._ffmpeg("-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", "-q:v", "4", f)
        except RuntimeError:
            continue
        kareler.append(f)
        metin.append(f"Image {len(kareler)} = shot {ci} (at {t:.1f} s): {c.get('aksiyon', '')}")
    kareler.append(son_kare)
    metin.append(f"Image {len(kareler)} = the FINAL frame of this part.")
    gorseller = [f"/veri/{k.relative_to(S.VERI)}" for k in kareler]
    for kid in (bilgi.get("karakterler") or [])[:3]:
        try:
            k = S._karakter_oku(kid)
        except HTTPException:
            continue
        if k["gorseller"]:
            gorseller.append(k["gorseller"][0])
            metin.append(f"Image {len(gorseller)}: identity photo of @{S.etiket_adi(k['ad'])} (not a film frame).")
    metin.append("PEOPLE (use these names): " + (", ".join(bilgi.get("kisiler") or []) or "(unnamed)"))
    metin.append(f"PART NUMBER: {bilgi.get('parca') or '?'}")
    metin.append("PLANNED START STATE: " + (bilgi.get("durum") or "(not written)"))
    metin.append("PLANNED END STATE: " + (bilgi.get("hedef_durum") or "(none — this is the last part)"))
    if bilgi.get("maddeler"):
        metin.append("PLACES (ids): " + "; ".join(f"{k} = {v}" for k, v in (bilgi.get("noktalar") or {}).items()))
        metin.append("PLANNED END ITEMS (check each one in the FINAL frame):")
        for m_ in bilgi["maddeler"]:
            metin.append(f"- {m_['ad']} ({m_['tur']}): yer = {m_['yer'] or '?'} ({m_['yer_tarif']}); durus = {m_['durus'] or '-'}; "
                         f"hal = {m_['hal'] or '-'}; elinde = {', '.join(m_['elinde']) or '-'}")
    try:
        if abonelik.kaynak() != "abonelik":
            raise RuntimeError("Ayarlar'da metin kaynağı 'Aboneliğimden' olmalı")
        sec = abonelik.secim()
        r = abonelik.sor(KK_TALIMATI, [{"rol": "user", "metin": "\n".join(metin), "gorseller": gorseller}], sec["saglayici"],
                         "sonnet" if sec["saglayici"] == "claude" else sec["model"], sahte=lambda: _kk_sahte(bilgi), zaman=300)
        m = re.search(r"\{.*\}", r["metin"] or "", re.S)
        j = json.loads(m.group(0)) if m else {}
        if not j:
            raise RuntimeError("cevap okunamadı")
    except Exception as e:   # noqa: BLE001
        msg = str(getattr(e, "detail", "") or e)[:150]
        return {"gecti": False, "yapildi": False, "uyusuyor": None, "son_durum": "", "son_durum_tr": "",
                "sorunlar": [f"Otomatik kontrol yapılamadı ({msg}). İnceleme sayfasına kendin bak."],
                "genel": "Otomatik kontrol yapılamadı.", "kareler": gorseller[:len(kareler)]}
    sorunlar = [str(x) for x in j.get("sorunlar") or [] if str(x).strip()]
    uyusuyor = j.get("uyusuyor") if j.get("uyusuyor") in (True, False) else None
    maddeler = _maddeleri_oku(j.get("maddeler"), bilgi)
    farklar = [m_ for m_ in maddeler if not m_["uyusuyor"]]
    if farklar:
        uyusuyor = False
        sorunlar = [m_["aciklama"] for m_ in farklar if m_["aciklama"] not in sorunlar] + sorunlar
    if uyusuyor is False and not sorunlar:
        sorunlar.append("Son kare plandaki bitiş durumuyla uyuşmuyor.")
    return {"gecti": not sorunlar, "yapildi": True, "uyusuyor": uyusuyor, "son_durum": str(j.get("son_durum") or "").strip(),
            "son_durum_tr": str(j.get("son_durum_tr") or "").strip(), "maddeler": maddeler, "sorunlar": sorunlar,
            "genel": str(j.get("genel") or "").strip(), "kareler": gorseller[:len(kareler)]}


_ALAN_TR = {"yer": "yeri", "durus": "duruşu", "hal": "hâli", "elinde": "elindekiler", "yok": "görünmüyor", "fazla": "fazladan"}


def _maddeleri_oku(ham, bilgi):
    """KK'nın madde madde cevabı → [{ad, uyusuyor, alan, gorulen, gorulen_cumle, aciklama (TR)}]; bozuk girdiler atılır."""
    sonuc = []
    for x in ham if isinstance(ham, list) else []:
        if not isinstance(x, dict) or not str(x.get("ad") or "").strip():
            continue
        uy = x.get("uyusuyor") is not False
        alan = str(x.get("alan") or "").strip() if not uy else ""
        aciklama = str(x.get("aciklama") or "").strip()
        if not uy and not aciklama:
            aciklama = f"Parça {bilgi.get('parca')}'in sonunda {x['ad']} planla uyuşmuyor ({_ALAN_TR.get(alan, alan) or 'farklı'})."
        sonuc.append({"ad": str(x["ad"]).strip(), "uyusuyor": uy, "alan": alan, "gorulen": x.get("gorulen") if not uy else None,
                      "gorulen_cumle": str(x.get("gorulen_cumle") or "").strip() if not uy else "", "aciklama": aciklama})
    return sonuc


def son_maddeleri(plan, i):
    """Dünya defterli planda parça i'nin (0'dan) planlanan SON hâli, varlık başına (kalite kontrolüne madde madde gider).
    Dünyasız planda ([], {})."""
    import film
    if not film.dunya_var(plan):
        return [], {}
    p = film.dunya_yurut(plan)["parcalar"][i]
    nok = p["nok"]
    ogeler = []
    for e in p["son"].values():
        if e.get("cikti") or (e["tur"] == "esya" and e.get("tutan")):
            continue
        ogeler.append({"ad": e["ad"], "tur": e["tur"], "yer": e.get("yer"), "yer_tarif": nok.get(e.get("yer")) or "",
                       "durus": e.get("durus") or "", "hal": e.get("hal") or "",
                       "elinde": [p["son"][k]["ad"] for k in e.get("elinde") or [] if k in p["son"]]})
    return ogeler, nok


# ---------------- iş adımları (yerel, ücretsiz) ----------------
def zincir_kapi(iid, adim, ciktilar):
    """Onaydan sonra, ücretli adımdan ÖNCE: koşullar hâlâ tutuyor mu? (iki teklif aynı anda onaylanırsa ikincisi durur)"""
    with _KILIT:
        st = _oku(adim["proje"])
        n = adim["parca"]
        isler = _isler(st["proje"])
        p = _parca(st, n, haric=iid, isler=isler)
        neden = None
        if p["durum"] in ("uretiliyor", "inceleme", "onayli"):
            neden = (f"Parça {n} zaten {'üretiliyor' if p['durum'] == 'uretiliyor' else 'üretilmiş'}; "
                     "bu iş ücret alınmadan durduruldu.")
        elif n > 1:
            o = _parca(st, n - 1, isler=isler)
            if o["durum"] != "onayli" or o.get("son_kare") != adim["onceki_son_kare"]:
                neden = (f"Parça {n - 1} bu arada değişti ya da onayı kalktı; bu iş ücret alınmadan durduruldu. "
                         "Yeniden fiyat al.")
        kayit = st["parcalar"].setdefault(str(n), {})
        if neden:   # bu iş parçanın görünen durumunu bozmasın
            kayit["eski_isler"] = sorted(set(kayit.get("eski_isler") or []) | {iid})
            _yaz(st)
            raise RuntimeError(neden)
        kayit["aktif_is"] = iid
        _yaz(st)
    return [{"tip": "text/plain", "metin": f"Parça {n}: kapı geçti."}]


def zincir_parca_isle(iid, adim, ciktilar):
    """Video geldi: son kare + inceleme sayfası + kalite kontrol (arka planda) → parça 'inceleme' olur."""
    import film
    v = film._ilk(ciktilar[adim["video_adim"]], "video")
    if not v:
        raise RuntimeError("Video gelmedi.")
    video = S._yerel_yol(v["yol"])
    n, proje = adim["parca"], adim["proje"]
    (KLASOR / proje).mkdir(exist_ok=True)
    on_ek = f"{proje}/p{n}_{iid}"
    son_kare = KLASOR / f"{on_ek}_son_kare.png"
    inceleme = KLASOR / f"{on_ek}_inceleme.jpg"
    if not son_kare.exists():
        son_kare_cikar(video, son_kare)
    if not inceleme.exists():
        inceleme_sayfasi(video, inceleme)
    kk = film.arka_planda(f"zkk:{iid}:{len(ciktilar)}", lambda: kalite_kontrol(video, son_kare, adim["kk"], on_ek))
    if kk is None:
        return None
    yol = lambda f: f"/veri/{f.relative_to(S.VERI)}"   # noqa: E731
    with _KILIT:
        st = _oku(proje)
        p = st["parcalar"].setdefault(str(n), {})
        p.update(durum="inceleme", is_id=iid, video=v["yol"], son_kare=yol(son_kare), inceleme=yol(inceleme), kk=kk,
                 istem=adim["istem"], motor=adim["motor"], sure=adim["sure"], sahne_ozeti=adim["sahne_ozeti"],
                 durum_notu=adim.get("durum_notu"), baslangic_duzeltme=adim.get("baslangic_duzeltme"), aktif_is=None, hata=None)
        _yaz(st)
    return [{**v, "zincir_parca": n}, {"yol": yol(son_kare), "tip": "image/png", "son_kare": True},
            {"yol": yol(inceleme), "tip": "image/jpeg", "inceleme": True}]


def zincir_parcalar(iid, adim, ciktilar):
    """Bitiş işinin ilk adımı: onaylı parça videoları (film.py adımları parça k'yı 'alt': k olarak okur)."""
    sonuc = []
    for k, (video, kare) in enumerate(adim["parcalar"]):
        if not S._yerel_yol(video).exists():
            raise RuntimeError(f"Parça {k + 1} videosu diskte yok.")
        sonuc += [{"yol": video, "tip": "video/mp4", "alt": k}, {"yol": kare, "tip": "image/png", "alt": k}]
    return sonuc


S.YEREL_ISLEMLER["zincir_kapi"] = zincir_kapi
S.YEREL_ISLEMLER["zincir_parca_isle"] = zincir_parca_isle
S.YEREL_ISLEMLER["zincir_parcalar"] = zincir_parcalar


# ---------------- motorlar ----------------
def _sn_fiyat(motor, cz):
    if motor == "magi2":
        return ws.SN_FIYAT
    ep = HAPPYWAN if motor == "happywan" else SEEDANCE_I2V.get(cz, SEEDANCE_I2V["720p"])
    try:
        t = fk.fiyat_tahmin(ep, {"duration": 10, "resolution": cz}).get("tutar")
        return round(t / 10, 4) if t is not None else None
    except Exception:   # noqa: BLE001
        return None


@router.get("/api/zincir/motorlar")
def motorlar():
    liste = []
    for mid, m in MOTORLAR.items():
        cz = "1080p" if mid == "magi2" else "720p"
        liste.append({"id": mid, "ad": m["ad"], "sn_fiyat": _sn_fiyat(mid, cz), "fiyat_cozunurluk": cz,
                      "en_az_sn": m["en_az_sn"], "en_cok_sn": m["en_cok_sn"], "cozunurlukler": m["cozunurlukler"],
                      "denenmis": m["denenmis"], "kapali": False, "not": m["not"]})
    return liste


def _video_adimi(motor, cozunurluk, kare, istem, sure, n, oran="9:16"):
    if motor == "magi2":
        return {"tur": "wavespeed", "endpoint": "wavespeed/" + ws.MAGI2, "model": ws.MAGI2, "ad_ek": f"Parça {n}",
                "girdi": ws.govde(kare, istem, sure, oran)}
    if motor == "seedance":
        return {"tur": "fal", "endpoint": SEEDANCE_I2V[cozunurluk], "ad_ek": f"Parça {n}",
                "girdi": {"prompt": istem, "image_url": kare, "duration": str(sure), "resolution": cozunurluk,
                          "aspect_ratio": oran, "generate_audio": True}}
    return {"tur": "fal", "endpoint": HAPPYWAN, "ad_ek": f"Parça {n}",
            "girdi": {"prompt": istem, "start_image_url": kare, "duration": sure, "resolution": cozunurluk,
                      "aspect_ratio": oran, "audio": True}}


# ---------------- kapılar ----------------
ORANLAR = {"9:16": "dik", "16:9": "yatay"}


def _kare_yonu(yol):
    """Görselin gerçek en/boyu (ffprobe) → "dik" | "yatay" | "kare" | None."""
    import subprocess
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of",
                        "csv=p=0:s=x", str(yol)], capture_output=True, text=True)
    try:
        g, y = (int(x) for x in r.stdout.strip().split("x")[:2])
    except ValueError:
        return None
    return "dik" if y > g * 1.05 else "yatay" if g > y * 1.05 else "kare"


def _sorun_metni(x):
    if isinstance(x, dict):
        return x.get("sorun") or x.get("aciklama") or json.dumps(x, ensure_ascii=False)
    return str(x)


def _plan_kapisi(plan):
    """Mühür: mühürsüz ya da kesin kurallara artık uymayan plan → 409 (kapi.zorunlu)."""
    import kapi
    kapi.zorunlu(plan)


def _istem_sorunlari(istem, plan, n, motor):
    """İstem kapısı (kapi.istem_denetle). i2v isteminde tek görsel var: başlangıç karesi. motor: uzunluk sınırı için."""
    import kapi
    return kapi.istem_denetle(istem, {"Image": 1}, plan, n - 1, motor=motor) or []


def _yapisal_uygula(plan, i, farklar):
    """'Bu hâliyle devam': KK'nın gördüğü farkları parça i'nin (0'dan) BAŞLANGIÇ hâline veri olarak işler (duruş / hâl
    serbest İngilizce öbek, yer yalnız bilinen nokta id'si) ve durum satırını koddan yeniden yazar.
    Döner: (durum metni, işlenen farklar, işlenemeyen farklar)."""
    import film
    p = film.dunya_yurut(plan)["parcalar"][i]
    hal, nok = copy.deepcopy(p["bas"]), p["nok"]
    islenen, kalan = [], []
    for f in farklar:
        e = hal.get(film._k(f["ad"]))
        g = f.get("gorulen")
        if e and f["alan"] in ("durus", "hal") and isinstance(g, str) and g.strip() and len(g) < 80:
            e[f["alan"]] = g.strip().rstrip(".")
            islenen.append(f)
        elif e and f["alan"] == "yer" and isinstance(g, str) and g.strip() in nok:
            e["yer"] = g.strip()
            islenen.append(f)
        else:
            kalan.append(f)
    return film._durum_metni(hal, nok), islenen, kalan


def _gorulen_baslangic(plan, n, kk):
    """Önceki parça farklı bittiyse ve kullanıcı 'Bu hâliyle devam' dediyse (uyuşmazlığa rağmen onay) bu parçanın
    başlangıç durumu. Döner: (durum metni, düzeltme türü "yapisal" | "yapisal+not" | "not" | "metin")."""
    import film
    farklar = [m for m in kk.get("maddeler") or [] if not m.get("uyusuyor")]
    if film.dunya_var(plan) and farklar:
        metin, islenen, kalan = _yapisal_uygula(plan, n - 1, farklar)
        ek = " ".join(f["gorulen_cumle"].rstrip(".") + "." for f in kalan if f.get("gorulen_cumle"))
        if ek:
            metin = f"{metin} In the first frame: {ek}"
        return metin, ("yapisal+not" if islenen and ek else "yapisal" if islenen else "not")
    if film.dunya_var(plan) and kk.get("son_durum"):
        return f"{film.dunya_metni(plan, n - 1, 'bas')} In the first frame: {kk['son_durum'].rstrip('.')}.", "not"
    return kk.get("son_durum") or "", "metin"   # dünyasız eski plan: görülen hâl durumun yerine (eski davranış)


def _zincir_istemi(plan, n, onceki, oran="9:16", motor="magi2"):
    """film.magi_prompt + gerçekte görülen durum: önceki parça plandan farklı bittiyse (KK 'uyuşmuyor' dedi) ve kullanıcı
    'Bu hâliyle devam' dediyse (uyuşmazlığa rağmen onay), bu parçanın STATE satırı görülen hâle göre kurulur: dünya
    defterli planda farklar başlangıç hâline yapısal işlenir, işlenemeyenler serbest not olarak eklenir; eski planda görülen
    hâl durumun yerine geçer. O istem de istem kapısından geçer; takılırsa plandaki durum kullanılır ve not düşülür.
    Plandaki durumla kurulan istem takılırsa 409.
    Döner: (istem, not | None, kullanılan başlangıç durumu, düzeltme türü | None)"""
    import film
    s = copy.deepcopy(plan["sahneler"][n - 1])
    kk = (onceki or {}).get("kk") or {}
    notu = None
    if n > 1 and kk.get("uyusuyor") is False and (kk.get("son_durum") or kk.get("maddeler")):
        durum_, tur = _gorulen_baslangic(plan, n, kk)
        if durum_:
            gorulen = copy.deepcopy(s)
            gorulen["durum"] = durum_
            istem = film.magi_prompt(plan, gorulen, onceki_son_kare=True, oran=oran)
            if not _istem_sorunlari(istem, plan, n, motor):
                farklar = "; ".join(m["aciklama"] for m in kk.get("maddeler") or [] if not m.get("uyusuyor")) or \
                    (kk.get("son_durum_tr") or kk.get("son_durum"))
                return istem, (f"Parça {n - 1} plandan farklı bitti ve 'Bu hâliyle devam' seçildi; bu parçanın başlangıcı "
                               f"videoda görülen hâle göre yazıldı: {farklar}"), durum_, tur
        notu = (f"Parça {n - 1}'in son karesi plandan farklı çıktı, ama görülen hâl modele uygun yazılamadı; bu parçada "
                f"plandaki başlangıç durumu kullanıldı. Parça {n - 1}'in son karesine bak; plandan çok farklıysa parça "
                f"{n - 1}'i yeniden çek.")
    istem = film.magi_prompt(plan, s, onceki_son_kare=n > 1, oran=oran)
    sorun = _istem_sorunlari(istem, plan, n, motor)
    if sorun:
        raise HTTPException(409, f"Parça {n} için modele gidecek metinde sorun var: " + " ".join(_sorun_metni(x) for x in sorun)
                            + " Planı Kontrol adımından yeniden geçir.")
    return istem, notu, film.dunya_metni(plan, n - 1, "bas") or s.get("durum") or "", ("plan" if notu else None)


class TeklifIstek(BaseModel):
    proje: str
    plan: dict
    parca: int
    motor: str = "magi2"
    cozunurluk: str = "1080p"
    oran: str = "9:16"             # "9:16" dik | "16:9" yatay; 1. parçada sabitlenir
    ilk_kare: str | None = None
    karakterler: list[str] = []


@router.post("/api/zincir/teklif")
def teklif(i: TeklifIstek):
    plan, n = i.plan.get("plan") or i.plan, i.parca
    sahneler = plan.get("sahneler") or []
    if not sahneler:
        raise HTTPException(400, "Planda hiç parça yok.")
    if not 1 <= n <= len(sahneler):
        raise HTTPException(400, f"Parça 1 ile {len(sahneler)} arasında olmalı.")
    m = MOTORLAR.get(i.motor)
    if not m:
        raise HTTPException(400, "Bu video modeli seçilemez. Seçenekler: " + ", ".join(x["ad"] for x in MOTORLAR.values()))
    cz = i.cozunurluk if i.cozunurluk in m["cozunurlukler"] else m["cozunurlukler"][-1 if i.motor == "magi2" else 1]
    if i.oran not in ORANLAR:
        raise HTTPException(400, "Oran dik (9:16) ya da yatay (16:9) olmalı.")
    _plan_kapisi(plan)
    st = _oku(i.proje)
    isler = _isler(i.proje)
    p = _parca(st, n, isler=isler)
    uretilen = [k for k in range(1, len(sahneler) + 1) if k != n and _parca(st, k, isler=isler)["durum"] != "bekliyor"]
    if st.get("oran") and st["oran"] != i.oran and uretilen:
        raise HTTPException(409, f"Bu film {ORANLAR[st['oran']]} ({st['oran']}) olarak başladı; parçalar aynı oranda olmalı. "
                                 f"{ORANLAR[i.oran].capitalize()} istiyorsan 1. parçadan yeniden çek.")
    if p["durum"] == "uretiliyor":
        raise HTTPException(409, f"Parça {n} şu an üretiliyor; bitmesini bekle.")
    if p["durum"] in ("inceleme", "onayli"):
        raise HTTPException(409, f"Parça {n} zaten üretildi. Yeniden çekmek istiyorsan önce 'Yeniden çek' de.")
    onceki = None
    for k in range(1, n):   # önceki onaylı parçaların planı sonradan değişmiş olmasın
        o = _parca(st, k, isler=isler)
        if o["durum"] == "onayli" and o.get("sahne_ozeti") != _ozet(sahneler[k - 1]):
            raise HTTPException(409, f"Parça {k}'in planı, parça onaylandıktan sonra değişti. Parça {k}'yı yeniden çek "
                                     "ya da planı eski hâline getir.")
        onceki = o
    if n > 1:
        if i.ilk_kare:
            raise HTTPException(409, f"Parça {n}, parça {n - 1}'in son karesinden başlar; başka bir başlangıç karesi verilemez.")
        if onceki["durum"] != "onayli":
            raise HTTPException(409, f"Parça {n - 1} henüz onaylanmadı. Önce inceleme sayfasına bak; uygunsa "
                                     f"'Beğendim, devam' de.")
        kare = onceki.get("son_kare")
        if not kare or not S._yerel_yol(kare).exists():
            raise HTTPException(409, f"Parça {n - 1}'in son karesi bulunamadı; parça {n - 1}'i yeniden çek.")
    else:
        kare = i.ilk_kare
        if not kare:
            raise HTTPException(409, "1. parça için başlangıç karesi gerekli (senaryodaki ilk duruma birebir uyan kare).")
        y = S._yerel_yol(kare)
        if not y or not y.exists():
            raise HTTPException(409, "Başlangıç karesi bulunamadı; yeniden yükle.")
        yon = _kare_yonu(y)
        if yon in ("dik", "yatay") and yon != ORANLAR[i.oran]:
            raise HTTPException(409, f"Önizleme karesi {yon}, film {ORANLAR[i.oran]} seçilmiş. Ya oranı {yon} yap ya da "
                                     f"ilk kareyi {ORANLAR[i.oran]} olarak yeniden çiz; model kareyi keser ve sahne bozulur.")
    sure = int(sahneler[n - 1].get("sure") or 10)
    if not m["en_az_sn"] <= sure <= m["en_cok_sn"]:
        raise HTTPException(409, f"Parça {n} {sure} sn; {m['ad']} {m['en_az_sn']}–{m['en_cok_sn']} sn üretir. "
                                 "Parçanın süresini değiştir ya da başka model seç.")
    istem, notu, bas_durum, duzeltme = _zincir_istemi(plan, n, onceki, i.oran, i.motor)
    import film
    maddeler, noktalar = son_maddeleri(plan, n - 1)
    adimlar = [
        {"tur": "yerel", "islem": "zincir_kapi", "ad": "Zincir kapısı: önceki parça onaylı mı (ücretsiz)", "proje": i.proje,
         "parca": n, "onceki_son_kare": kare if n > 1 else None},
        _video_adimi(i.motor, cz, kare, istem, sure, n, i.oran),
        {"tur": "yerel", "islem": "zincir_parca_isle", "ad": "Son kare + inceleme sayfası + kalite kontrol (ücretsiz)",
         "proje": i.proje, "parca": n, "video_adim": 1, "istem": istem, "motor": i.motor, "sure": sure,
         "sahne_ozeti": _ozet(sahneler[n - 1]), "durum_notu": notu, "baslangic_duzeltme": duzeltme,
         "kk": {"durum": bas_durum, "kisiler": [o.get("etiket") or o.get("ad") for o in plan.get("oyuncular") or []
                                               if o.get("etiket") or o.get("ad")],
                "hedef_durum": film.dunya_metni(plan, n - 1, "son"), "maddeler": maddeler, "noktalar": noktalar, "parca": n,
                "sahte_uyusmaz": fk.SAHTE and n == 1 and "SAHTE_UYUSMAZ" in str(plan.get("baslik") or ""),
                "cekimler": sahneler[n - 1].get("cekimler") or [],
                "karakterler": list(i.karakterler)}},
    ]
    t = S.zincir_teklif(f"{plan.get('baslik') or 'Film'} · Parça {n}/{len(sahneler)}", adimlar,
                        {"zincir_proje": i.proje, "zincir_parca": n})
    with _KILIT:   # planı ve kişileri sakla (durum / bitiş bunu kullanır)
        st = _oku(i.proje)
        st.update(plan=plan, karakterler=list(i.karakterler), motor=i.motor, cozunurluk=cz, oran=i.oran)
        _yaz(st)
    t.update(prompt=istem, endpoint=adimlar[1]["endpoint"], model_adi=f"{m['ad']} · Parça {n}",
             ozet={"süre": f"{sure} sn", "model": m["ad"], "çözünürlük": cz, "oran": i.oran,
                   "başlangıç": "önceki parçanın son karesi" if n > 1 else "ilk kare"},
             zincir={"proje": i.proje, "parca": n, "motor": i.motor, "baslangic_karesi": kare, "durum_notu": notu,
                     "baslangic_duzeltme": duzeltme})
    if notu:
        t["fiyat"]["notlar"] = t["fiyat"].get("notlar", []) + [notu]
    if not m["denenmis"]:
        t["fiyat"]["notlar"] = t["fiyat"].get("notlar", []) + [m["not"]]
    return t


# ---------------- durum / onay / ret ----------------
def _film_durumu(proje):
    j = next(iter(_isler(proje, "zincir_bitir")), None)
    if not j:
        return None
    dosyalar = json.loads(j["dosyalar"] or "[]")
    film = next((d for d in dosyalar if d.get("film")), None)
    return {"is_id": j["id"], "durum": j["durum"], "hata": j["hata"], "video": film["yol"] if film else None,
            "maliyet": round(j["tutar"] or 0, 4)}


def _secenekler(p):
    """İncelemedeki parça için kullanıcının seçenekleri (arayüz düğmeleri). Son kare plandan farklıysa iki yol."""
    if p.get("durum") != "inceleme":
        return []
    kk = p.get("kk") or {}
    yeniden = {"id": "yeniden_cek", "ad": "Yeniden çek", "onerilen": False, "istek": {"yol": "/api/zincir/reddet"}}
    if kk.get("uyusuyor") is False:
        return [{**yeniden, "onerilen": True, "aciklama": "Parça plandaki gibi bitmedi; yeniden çekmek en güvenlisi."},
                {"id": "bu_haliyle_devam", "ad": "Bu hâliyle devam", "onerilen": False,
                 "aciklama": "Sonraki parça videoda görülen hâlden başlar; plandaki farklar ona göre düzeltilir.",
                 "istek": {"yol": "/api/zincir/onayla", "sorunlari_kabul": True}}]
    if kk.get("gecti"):
        return [{"id": "devam", "ad": "Beğendim, devam", "onerilen": True, "istek": {"yol": "/api/zincir/onayla"}}, yeniden]
    return [{**yeniden, "onerilen": True},
            {"id": "sorunlara_ragmen_devam", "ad": "Sorunlara rağmen devam", "onerilen": False,
             "istek": {"yol": "/api/zincir/onayla", "sorunlari_kabul": True}}]


@router.get("/api/zincir/durum/{proje}")
def durum(proje: str):
    st = _oku(proje)
    plan = st.get("plan") or {}
    adet = len(plan.get("sahneler") or [])
    isler = _isler(proje)
    alanlar = ("n", "durum", "video", "son_kare", "inceleme", "istem", "kk", "maliyet", "is_id", "motor", "sure", "hata",
               "durum_notu", "red_nedeni", "baslangic_duzeltme")
    parcalar = [{k: p.get(k) for k in alanlar} | {"gecmis": len(p.get("gecmis") or []), "secenekler": _secenekler(p)}
                for p in (_parca(st, n, isler=isler) for n in range(1, adet + 1))]
    siradaki = next((p["n"] for p in parcalar if p["durum"] != "onayli"), None)
    harcanan = sum(j["tutar"] or 0 for j in isler) + sum(j["tutar"] or 0 for j in _isler(proje, "zincir_bitir"))
    return {"proje": proje, "baslik": plan.get("baslik"), "motor": st.get("motor"), "oran": st.get("oran") or "9:16",
            "parcalar": parcalar, "toplam": adet,
            "harcanan": round(harcanan, 4), "siradaki": siradaki,
            "bitir_hazir": bool(adet) and siradaki is None, "film": _film_durumu(proje)}


class ParcaIstek(BaseModel):
    proje: str
    parca: int
    sorunlari_kabul: bool = False    # kalite kontrol sorun bulduysa "yine de devam" için açıkça true
    neden: str = ""


_DURUM_METNI = {"bekliyor": "henüz üretilmedi", "uretiliyor": "hâlâ üretiliyor", "onayli": "zaten onaylı",
                "hata": "üretilemedi; yeniden fiyat al"}


@router.post("/api/zincir/onayla")
def onayla(i: ParcaIstek):
    with _KILIT:
        st = _oku(i.proje)
        p = _parca(st, i.parca)
        if p["durum"] != "inceleme":
            raise HTTPException(409, f"Parça {i.parca} {_DURUM_METNI.get(p['durum'], p['durum'])}.")
        kk = p.get("kk") or {}
        if not kk.get("gecti") and not i.sorunlari_kabul:
            raise HTTPException(409, "Otomatik kontrol şunları buldu: " + " ".join(kk.get("sorunlar") or ["(bilinmiyor)"])
                                + " İnceleme sayfasına bak. Yine de devam etmek istiyorsan "
                                + ("'Bu hâliyle devam'" if kk.get("uyusuyor") is False else "'Sorunlara rağmen devam'")
                                + " de; istemiyorsan 'Yeniden çek'.")
        kayit = st["parcalar"][str(i.parca)]
        kayit.update(durum="onayli", onay=S._simdi(), sorunlar_kabul=bool(kk.get("sorunlar")) and i.sorunlari_kabul)
        _yaz(st)
    return durum(i.proje)


@router.post("/api/zincir/reddet")
def reddet(i: ParcaIstek):
    with _KILIT:
        st = _oku(i.proje)
        adet = len((st.get("plan") or {}).get("sahneler") or [])
        isler = _isler(i.proje)
        p = _parca(st, i.parca, isler=isler)
        if p["durum"] == "bekliyor":
            raise HTTPException(409, f"Parça {i.parca} zaten çekilmeyi bekliyor.")
        if any(_parca(st, k, isler=isler)["durum"] == "uretiliyor" for k in range(i.parca, adet + 1)):
            raise HTTPException(409, "Bu parça ya da sonraki bir parça şu an üretiliyor; bitmesini bekle.")
        for k in range(i.parca, adet + 1):   # sonraki parçalar bu parçanın son karesinden başlamıştı: onlar da düşer
            if k > i.parca and _parca(st, k, isler=isler)["durum"] == "bekliyor":
                continue
            neden = (i.neden or "").strip()[:500] if k == i.parca else f"Parça {i.parca} yeniden çekileceği için bu parça da yeniden çekilmeli."
            eski = st["parcalar"].get(str(k)) or {}
            gecmis = eski.get("gecmis") or []
            if eski.get("video"):
                gecmis.append({"is_id": eski.get("is_id"), "video": eski.get("video"), "inceleme": eski.get("inceleme"),
                               "neden": neden, "zaman": S._simdi()})
            tum = sorted({j["id"] for j in isler if j["ek"].get("zincir_parca") == k} | set(eski.get("eski_isler") or []))
            st["parcalar"][str(k)] = {"durum": "bekliyor", "eski_isler": tum, "gecmis": gecmis, "red_nedeni": neden}
        _yaz(st)
    return durum(i.proje)


# ---------------- bitiş: birleştir + ses + dudak + altyazı (film.py adımları) ----------------
class BitirIstek(BaseModel):
    proje: str
    ses_yolu: str = "a"        # a: modelin kendi sesi | b: ElevenLabs replik + dudak senkronu
    altyazi: bool = True
    muzik: bool = False


@router.post("/api/zincir/bitir-teklif")
def bitir_teklif(i: BitirIstek):
    import film
    st = _oku(i.proje)
    plan = st.get("plan") or {}
    sahneler = plan.get("sahneler") or []
    d = durum(i.proje)
    if not sahneler or not d["bitir_hazir"]:
        eksik = [str(p["n"]) for p in d["parcalar"] if p["durum"] != "onayli"]
        raise HTTPException(409, f"Önce bütün parçalar onaylanmalı (eksik: {', '.join(eksik) or 'hepsi'}).")
    if d["film"] and d["film"]["durum"] in SURUYOR:
        raise HTTPException(409, "Film şu an birleştiriliyor; bitmesini bekle.")
    for p, s in zip(d["parcalar"], sahneler):
        if st["parcalar"][str(p["n"])].get("sahne_ozeti") != _ozet(s):
            raise HTTPException(409, f"Parça {p['n']}'in planı, parça onaylandıktan sonra değişti. O parçayı yeniden çek.")
    ses_yolu = "b" if i.ses_yolu == "b" else "a"
    kopya = copy.deepcopy(plan)
    for s in kopya["sahneler"]:   # tek tur: bütün parçalar adım 0'da 'alt' k olarak (devam zinciri zaten bitti)
        s["devam"] = False
        for c in s.get("cekimler") or []:
            c.setdefault("kamera", "")
            c.setdefault("kadraj", "")
    ayar = {"kalite": "dengeli", "oran": st.get("oran") or "9:16", "ses_yolu": ses_yolu, "altyazi": i.altyazi, "rotus": True,
            "muzik": i.muzik, "ek_kareler": {}}
    adimlar = film.sekans_adimlari(kopya, [None] * len(sahneler), st.get("karakterler") or [], ayar)
    ilk = adimlar[0]
    if ilk.get("islem") != "paralel_fal" or len(ilk.get("alt") or []) != len(sahneler):
        raise HTTPException(500, "Film birleştirme adımları beklenen biçimde değil (film.py değişmiş olabilir).")
    adimlar[0] = {"tur": "yerel", "islem": "zincir_parcalar", "ad": "Onaylı parçaları topla (ücretsiz)",
                  "parcalar": [[p["video"], p["son_kare"]] for p in d["parcalar"]]}
    t = S.zincir_teklif(f"{plan.get('baslik') or 'Film'} · birleştir + ses + altyazı", adimlar, {"zincir_bitir": i.proje})
    t["zincir"] = {"proje": i.proje, "ses_yolu": ses_yolu}
    return t
