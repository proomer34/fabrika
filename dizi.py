"""📺 Dizi hafızası (film planı adım 9): aynı karakterler/mekânlar/eşyalar/sesler/stil bölümden bölüme taşınır.

Bir dizi = kayıtlı kişiler + plan oyuncuları (görünüş, ses) + mekân/eşya/stil varlıkları + bölüm özetleri.
Yeni bölüm senaryodan başlar: senariste "önceki bölümler + sabit görünüşler + son merak" verilir, dönen plana
dizinin varlıkları (mekân kartı, eşya sayfası, stil) kendiliğinden bağlanır."""
import datetime
import json
import re
import uuid

from fastapi import APIRouter, HTTPException

import sunucu as S

router = APIRouter()
DIZI = S.VERI / "diziler"
DIZI.mkdir(parents=True, exist_ok=True)
_ID = re.compile(r"^[a-f0-9]{8,16}$")


def _yol(did):
    if not _ID.match(did or ""):
        raise HTTPException(400, "Geçersiz dizi.")
    return DIZI / f"{did}.json"


def oku(did):
    y = _yol(did)
    if not y.exists():
        raise HTTPException(404, "Dizi bulunamadı.")
    return json.loads(y.read_text())


def yaz(d):
    d["guncelleme"] = datetime.datetime.now().isoformat(timespec="seconds")
    _yol(d["id"]).write_text(json.dumps(d, ensure_ascii=False, indent=1))


@router.get("/api/diziler")
def liste():
    sonuc = []
    for y in DIZI.glob("*.json"):
        try:
            d = json.loads(y.read_text())
        except Exception:
            continue
        sonuc.append({"id": d["id"], "ad": d["ad"], "bolum": len(d.get("bolumler") or []), "guncelleme": d.get("guncelleme")})
    return sorted(sonuc, key=lambda x: x.get("guncelleme") or "", reverse=True)


@router.post("/api/diziler")
def olustur(govde: dict):
    ad = str(govde.get("ad") or "").strip()
    if not ad:
        raise HTTPException(400, "Diziye bir ad ver.")
    d = {"id": uuid.uuid4().hex[:10], "ad": ad[:60], "aciklama": str(govde.get("aciklama") or "")[:500],
         "karakterler": list(govde.get("karakterler") or []), "oyuncular": [], "mekanlar": {}, "esyalar": {}, "stil": None,
         "bolumler": [], "olusturma": datetime.datetime.now().isoformat(timespec="seconds")}
    yaz(d)
    return d


@router.get("/api/diziler/{did}")
def getir(did: str):
    return oku(did)


@router.patch("/api/diziler/{did}")
def guncelle(did: str, govde: dict):
    d = oku(did)
    for k in ("ad", "aciklama"):
        if k in govde:
            d[k] = str(govde[k] or "").strip()[:500] or d[k]
    if "karakterler" in govde:
        d["karakterler"] = list(govde["karakterler"] or [])
    if "stil" in govde:
        d["stil"] = govde["stil"] or None
    yaz(d)
    return d


@router.delete("/api/diziler/{did}")
def sil(did: str):
    _yol(did).unlink(missing_ok=True)
    return {"ok": True}


@router.post("/api/diziler/{did}/bolum-ekle")
def bolum_ekle(did: str, govde: dict):
    """Bitmiş (ya da planı hazır) bir hikâye projesini dizinin bölümü yapar: özet, son merak, oyuncu görünüşleri ve
    varlık bağlantıları hafızaya yazılır."""
    import hikaye as H
    d = oku(did)
    p = H._proje_oku(govde.get("proje") or "")
    plan = p.get("plan") or {}
    if not plan.get("sahneler"):
        raise HTTPException(400, "Bu filmin planı yok.")
    ozet = " ".join(s.get("ozet", "") for s in plan["sahneler"])[:900]
    merak = next((s.get("merak") for s in reversed(plan["sahneler"]) if s.get("merak")), "")
    d["bolumler"] = [b for b in d.get("bolumler") or [] if b.get("proje") != p["id"]]
    d["bolumler"].append({"proje": p["id"], "baslik": plan.get("baslik") or "Bölüm", "ozet": ozet, "merak": merak,
                          "tarih": datetime.datetime.now().isoformat(timespec="seconds")})
    var = plan.get("varliklar") or {}
    d["mekanlar"].update({k: v for k, v in (var.get("mekanlar") or {}).items() if v})
    d["esyalar"].update({k: v for k, v in (var.get("esyalar") or {}).items() if v})
    if var.get("stil"):
        d["stil"] = var["stil"]
    for kid in p.get("karakterler") or []:
        if kid not in d["karakterler"]:
            d["karakterler"].append(kid)
    eski = {o.get("ad"): o for o in d.get("oyuncular") or []}
    for o in plan.get("oyuncular") or []:
        if o.get("ad") and not o.get("etiket") and o.get("gorunus"):
            eski[o["ad"]] = {k: o.get(k) for k in ("ad", "gorunus", "tarif", "cinsiyet", "ses_id", "kisilik") if o.get(k)}
    d["oyuncular"] = list(eski.values())
    yaz(d)
    p["dizi"] = did
    H._proje_yaz(p)
    return d


def baglam(did):
    """Senariste giden dizi hafızası (İngilizce + Türkçe özetler)."""
    try:
        d = oku(did)
    except HTTPException:
        return ""
    import varlik as V
    satir = [f"SERIES MEMORY — this is a new episode of the series “{d['ad']}”. {d.get('aciklama') or ''}"]
    for n, b in enumerate(d.get("bolumler") or [], 1):
        satir.append(f"Episode {n} “{b['baslik']}”: {b['ozet']}" + (f" (ended on: {b['merak']})" if b.get("merak") else ""))
    if d.get("bolumler"):
        satir.append("Start this episode from where the last one ended (pick up its open question), with a new hook.")
    if d.get("oyuncular"):
        satir.append("Recurring characters — keep EXACTLY this appearance: " +
                     "; ".join(f"{o['ad']}: {o.get('gorunus', '')}" for o in d["oyuncular"]))
    adlar = []
    for ad, vid in (d.get("mekanlar") or {}).items():
        try:
            v = V._varlik_oku(vid)
            adlar.append(f"{ad} ({v.get('tarif_en') or v.get('tarif')})")
        except HTTPException:
            continue
    if adlar:
        satir.append("Known places (reuse these exact names in \"mekan\" when the story goes there): " + "; ".join(adlar))
    esya = list((d.get("esyalar") or {}).keys())
    if esya:
        satir.append("Known props (reuse these exact names): " + ", ".join(esya))
    return "\n" + "\n".join(satir) + "\n"


def plana_isle(did, plan):
    """Senaristin planına dizinin varlıklarını bağlar (aynı ad → aynı mekân kartı / eşya sayfası) ve oyuncu
    görünüşlerini/seslerini dizideki hâliyle sabitler."""
    try:
        d = oku(did)
    except HTTPException:
        return plan
    var = plan.setdefault("varliklar", {})

    def bul(ad, sozluk):
        a = (ad or "").casefold()
        return next((v for k, v in sozluk.items() if k.casefold() == a or k.casefold() in a or a in k.casefold()), None)
    for m in plan.get("mekanlar") or []:
        vid = bul(m.get("ad"), d.get("mekanlar") or {})
        if vid:
            var.setdefault("mekanlar", {})[m["ad"]] = vid
    for e in plan.get("esyalar") or []:
        vid = bul(e.get("ad"), d.get("esyalar") or {})
        if vid:
            var.setdefault("esyalar", {})[e["ad"]] = vid
    if d.get("stil") and not var.get("stil"):
        var["stil"] = d["stil"]
    kayitli = {o["ad"].casefold(): o for o in d.get("oyuncular") or [] if o.get("ad")}
    for o in plan.get("oyuncular") or []:
        x = kayitli.get(str(o.get("ad") or "").casefold())
        if x and not o.get("etiket"):
            o.update({k: x[k] for k in ("gorunus", "tarif", "cinsiyet", "ses_id") if x.get(k)})
    plan["dizi"] = did
    return plan
