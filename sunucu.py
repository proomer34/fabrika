"""Fabrika — yerel AI üretim stüdyosu sunucusu.

Akış: (form / tarif / karakter işlemi) → TEKLİF (tahmini fiyat) → kullanıcı ONAYI → fal.ai kuyruğu.
Onaylanmamış hiçbir istek fal.ai'ye gönderilmez.
"""
import datetime
import json
import mimetypes
import pathlib
import re
import shutil
import subprocess
import sqlite3
import threading
import time
import traceback
import uuid

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import elevenlabs as el
import fal_katman as fk

fk.env_yukle()

KOK = fk.KOK
VERI = fk.VERI
CIKTI = VERI / "ciktilar"
YUKLEME = VERI / "yuklemeler"
KARAKTER = VERI / "karakterler"
TARIF = KOK / "tarifler"
for d in (CIKTI, YUKLEME, KARAKTER, TARIF):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Fabrika")

# --- Veritabanı -----------------------------------------------------------------
_kilit = threading.Lock()
_db = sqlite3.connect(VERI / "fabrika.db", check_same_thread=False)
_db.row_factory = sqlite3.Row
_db.execute("""CREATE TABLE IF NOT EXISTS isler (
    id TEXT PRIMARY KEY, endpoint TEXT, request_id TEXT, durum TEXT, girdi TEXT,
    tutar REAL, baslik TEXT, ek TEXT, olusturma TEXT, bitis TEXT,
    dosyalar TEXT, hata TEXT, sira INTEGER)""")
_db.commit()
_sutunlar = [r[1] for r in _db.execute("PRAGMA table_info(isler)")]
for _ad, _tip in [("zincir", "TEXT"), ("klasor", "TEXT"), ("favori", "INTEGER DEFAULT 0")]:
    if _ad not in _sutunlar:
        _db.execute(f"ALTER TABLE isler ADD COLUMN {_ad} {_tip}")
_db.commit()


def _sql(sorgu, args=(), tek=False):
    with _kilit:
        cur = _db.execute(sorgu, args)
        _db.commit()
        rows = cur.fetchall()
    rows = [dict(r) for r in rows]
    return (rows[0] if rows else None) if tek else rows


def _is_json(r):
    r = dict(r)
    for k in ("girdi", "ek", "dosyalar"):
        r[k] = json.loads(r[k]) if r.get(k) else ({} if k != "dosyalar" else [])
    z = json.loads(r.pop("zincir") or "null")
    if z and len(z["adimlar"]) > 1:
        r["adim"] = {"aktif": min(z["aktif"] + 1, len(z["adimlar"])), "toplam": len(z["adimlar"]),
                     "ad": z["adimlar"][min(z["aktif"], len(z["adimlar"]) - 1)].get("ad", "")}
        r["ara_ciktilar"] = [d for c in z["ciktilar"][:-1] for d in c if d.get("yol")]
    return r


# --- Dosya yardımcıları ---------------------------------------------------------
def _yerel_yol(url_veya_yol):
    """/veri/... yolunu diskteki dosyaya çevirir."""
    if url_veya_yol.startswith("/veri/"):
        return VERI / url_veya_yol[len("/veri/"):]
    return None


_FAL_URL = {}  # yerel yol -> (fal url, zaman)


def fal_url(deger):
    """Yerel dosya ise fal.ai'ye yükleyip URL döndürür (3 gün önbellek). http ise aynen döndürür."""
    if not deger:
        return deger
    if isinstance(deger, list):
        return [fal_url(x) for x in deger]
    if deger.startswith("http"):
        return deger
    yol = _yerel_yol(deger)
    if not yol or not yol.exists():
        raise HTTPException(400, f"Dosya bulunamadı: {deger}")
    kayit = _FAL_URL.get(str(yol))
    if kayit and time.time() - kayit[1] < 3 * 86400:
        return kayit[0]
    url = fk.yukle(yol)
    _FAL_URL[str(yol)] = (url, time.time())
    return url


# --- Karakterler ----------------------------------------------------------------
def _karakter_oku(kid):
    f = KARAKTER / kid / "karakter.json"
    if not f.exists():
        raise HTTPException(404, "Karakter yok")
    return json.loads(f.read_text())


def _karakter_yaz(k):
    (KARAKTER / k["id"]).mkdir(parents=True, exist_ok=True)
    (KARAKTER / k["id"] / "karakter.json").write_text(json.dumps(k, ensure_ascii=False, indent=2))


def _yerel_girdi(adim):
    """Yerel adımların (ChatGPT resmi, abonelik metni) isteği de kayda geçsin: albümde görünür, 'bir daha' çalışır."""
    if adim.get("tur") != "yerel":
        return {}
    return {k: adim[k] for k in ("prompt", "oran", "adet", "gorseller") if adim.get(k) not in (None, "", [])}


TARAYICI_DISI = {".heic", ".heif", ".tif", ".tiff"}


def _tarayici_uyumlu(yol):
    """iPhone HEIC/TIFF tarayıcıda görünmez → yüklerken JPG'ye çevir (macOS sips, ücretsiz). Yeni yolu döndürür."""
    yol = pathlib.Path(yol)
    if yol.suffix.lower() not in TARAYICI_DISI:
        return yol
    hedef = yol.with_suffix(".jpg")
    r = subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "92", str(yol), "--out", str(hedef)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not hedef.exists():
        raise HTTPException(400, "Bu fotoğraf açılamadı. JPG ya da PNG olarak yükleyebilir misin?")
    yol.unlink(missing_ok=True)
    return hedef


def _karakter_heic_tasi():
    """Eski kayıtlardaki HEIC fotoğrafları bir kerelik JPG'ye çevirir (kırık resim sorunu)."""
    if not KARAKTER.exists():
        return
    for kj in KARAKTER.glob("*/karakter.json"):
        k = json.loads(kj.read_text())
        degisti = False
        for n, g in enumerate(k.get("gorseller", [])):
            if pathlib.Path(g).suffix.lower() in TARAYICI_DISI:
                yerel = kj.parent / pathlib.Path(g).name
                if yerel.exists():
                    try:
                        yeni = _tarayici_uyumlu(yerel)
                    except HTTPException:
                        continue
                    k["gorseller"][n] = f"/veri/karakterler/{k['id']}/{yeni.name}"
                    degisti = True
        if degisti:
            kj.write_text(json.dumps(k, ensure_ascii=False, indent=2))


_karakter_heic_tasi()


def _karakter_gorsel_ekle(kid, kaynak_yol):
    k = _karakter_oku(kid)
    kaynak_yol = _tarayici_uyumlu(kaynak_yol)
    hedef = KARAKTER / kid / f"{uuid.uuid4().hex[:8]}{pathlib.Path(kaynak_yol).suffix or '.png'}"
    shutil.copy(kaynak_yol, hedef)
    k["gorseller"].append(f"/veri/karakterler/{kid}/{hedef.name}")
    _karakter_yaz(k)
    return k


def _slug(ad):
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = re.sub(r"[^a-z0-9]+", "-", ad.translate(tr).lower()).strip("-") or "karakter"
    aday, n = s, 2
    while (KARAKTER / aday).exists():
        aday, n = f"{s}-{n}", n + 1
    return aday


@app.get("/api/karakterler")
def karakterler():
    liste = []
    for f in sorted(KARAKTER.glob("*/karakter.json")):
        liste.append(json.loads(f.read_text()))
    return liste


@app.post("/api/karakterler")
async def karakter_olustur(ad: str = Form(...), tanim: str = Form(""),
                           dosyalar: list[UploadFile] = File(default=[])):
    k = {"id": _slug(ad), "ad": ad, "tanim": tanim, "gorseller": [],
         "olusturma": datetime.datetime.now().isoformat(timespec="seconds")}
    _karakter_yaz(k)
    for d in dosyalar:
        if not d.filename:
            continue
        gecici = YUKLEME / f"{uuid.uuid4().hex}{pathlib.Path(d.filename).suffix}"
        gecici.write_bytes(await d.read())
        k = _karakter_gorsel_ekle(k["id"], gecici)
    return k


class KarakterGuncelle(BaseModel):
    ad: str | None = None
    tanim: str | None = None
    sil_gorsel: str | None = None


@app.patch("/api/karakterler/{kid}")
def karakter_guncelle(kid: str, g: KarakterGuncelle):
    k = _karakter_oku(kid)
    if g.ad is not None:
        k["ad"] = g.ad
    if g.tanim is not None:
        k["tanim"] = g.tanim
    if g.sil_gorsel and g.sil_gorsel in k["gorseller"]:
        k["gorseller"].remove(g.sil_gorsel)
        yol = _yerel_yol(g.sil_gorsel)
        if yol and yol.exists():
            yol.unlink()
    _karakter_yaz(k)
    return k


@app.delete("/api/karakterler/{kid}")
def karakter_sil(kid: str):
    _karakter_oku(kid)
    shutil.rmtree(KARAKTER / kid)
    return {"ok": True}


@app.post("/api/karakterler/{kid}/gorsel")
async def karakter_gorsel_yukle(kid: str, dosyalar: list[UploadFile] = File(...)):
    k = None
    for d in dosyalar:
        gecici = YUKLEME / f"{uuid.uuid4().hex}{pathlib.Path(d.filename).suffix}"
        gecici.write_bytes(await d.read())
        k = _karakter_gorsel_ekle(kid, gecici)
    return k


class IstenGorsel(BaseModel):
    is_id: str
    index: int = 0
    karakter_id: str | None = None   # yoksa yeni karakter
    ad: str | None = None
    tanim: str | None = None


@app.post("/api/karakterler/istan")
def karakter_isten(g: IstenGorsel):
    """Bir işin çıktısındaki görseli karaktere ekler (ya da yeni karakter oluşturur)."""
    r = _sql("SELECT * FROM isler WHERE id=?", (g.is_id,), tek=True)
    if not r:
        raise HTTPException(404, "İş yok")
    dosyalar = json.loads(r["dosyalar"] or "[]")
    if g.index >= len(dosyalar):
        raise HTTPException(400, "Dosya yok")
    yol = _yerel_yol(dosyalar[g.index]["yol"])
    ek = json.loads(r["ek"] or "{}")
    if ek.get("karakter_taslak"):
        ek["secildi"] = True
        _sql("UPDATE isler SET ek=? WHERE id=?", (json.dumps(ek, ensure_ascii=False), g.is_id))
    kid = g.karakter_id
    if not kid:
        ad = g.ad or "Yeni karakter"
        k = {"id": _slug(ad), "ad": ad, "tanim": g.tanim or "", "gorseller": [],
             "olusturma": datetime.datetime.now().isoformat(timespec="seconds")}
        _karakter_yaz(k)
        kid = k["id"]
    return _karakter_gorsel_ekle(kid, yol)


# --- Teklifler (onaysız üretim yok) ---------------------------------------------
_TEKLIF = {}


def _ay_toplami():
    ay = datetime.date.today().strftime("%Y-%m")
    # hatalı işlerde tutar = o ana kadar tamamlanan (ücretlenen) adımların toplamı
    r = _sql("SELECT COALESCE(SUM(tutar),0) t FROM isler WHERE olusturma LIKE ?", (ay + "%",), tek=True)
    return round(r["t"], 4)


def _yer_tutucu_mu(v):
    if isinstance(v, str):
        return v.startswith("@") or "{{@" in v
    if isinstance(v, list):
        return any(_yer_tutucu_mu(x) for x in v)
    return False


def _girdi_dogrula(endpoint, girdi):
    """Modelin kabul etmediği alanları ayıklar, seçenekleri ve zorunlu alanları denetler."""
    girdi = {k: v for k, v in girdi.items() if v not in (None, "", [])}
    sema = fk.form_semasi(endpoint)
    gecerli = {a["ad"]: a for a in sema["alanlar"]}
    atilan = [k for k in girdi if k not in gecerli and k not in fk.GIZLI]
    for k in atilan:
        girdi.pop(k)
    for k, a in gecerli.items():
        v = girdi.get(k)
        if v is None or _yer_tutucu_mu(v):
            if a["zorunlu"] and v is None and a["varsayilan"] is None:
                raise HTTPException(400, f"'{k}' alanı zorunlu.")
            continue
        if a["secenekler"] and v not in a["secenekler"]:
            esit = next((x for x in a["secenekler"] if str(x).lower() == str(v).lower()), None)
            if esit is None:
                raise HTTPException(400, f"'{k}' için '{v}' geçersiz. Seçenekler: {a['secenekler']}")
            girdi[k] = esit
    return girdi, atilan


def _adim_fiyat(adim):
    if adim.get("islem") == "paralel_fal":   # aynı anda çalışan fal alt adımları: toplam fiyat
        tutar, notlar, detay = 0.0, [], []
        for a in adim["alt"]:
            f = fk.fiyat_tahmin(a["endpoint"], {**a["girdi"], **a.get("fiyat_girdi", {})})
            a["_tutar"] = f.get("tutar") or 0
            if f.get("tutar") is None:
                tutar = None
            elif tutar is not None:
                tutar += f["tutar"]
            notlar += f.get("notlar", [])
            detay.append(f.get("detay") or "")
        return {"tutar": None if tutar is None else round(tutar, 4), "notlar": list(dict.fromkeys(notlar)),
                "detay": " + ".join(d for d in detay if d)[:300]}
    if adim["tur"] == "fal":
        tahmin_girdi = {**adim["girdi"], **adim.get("fiyat_girdi", {})}
        return fk.fiyat_tahmin(adim["endpoint"], tahmin_girdi)
    if adim["tur"] == "wavespeed":   # WaveSpeed MAGI-2: saniye başına sabit fiyat
        import wavespeed as ws
        sn = int(adim["girdi"]["duration"])
        return {"tutar": ws.fiyat(sn), "para": "USD", "detay": f"{sn} sn × {ws.SN_FIYAT} $ · WaveSpeed", "notlar": []}
    if adim["tur"] == "elevenlabs":
        kredi = el.kredi_tahmini(adim["metin"], adim["model"])
        return {"tutar": 0, "kredi": kredi, "detay": f"ElevenLabs ≈ {kredi} kredi ({len(adim['metin'])} karakter)",
                "notlar": []}
    if adim.get("islem") == "abonelik_metin":
        ad = "Claude" if adim.get("saglayici") == "claude" else "ChatGPT (Codex)"
        return {"tutar": 0, "detay": f"{ad} aboneliği{' · ' + adim['model'] if adim.get('model') else ''} — limitinden düşer, ücret yok",
                "notlar": []}
    return {"tutar": 0, "detay": adim.get("detay") or "Yerel işlem (ücretsiz)", "notlar": []}


def _adim_adi(adim):
    if adim["tur"] == "fal":
        try:  # ad yalnızca görüntü için: katalog geçici hata verirse teklif düşmesin
            ad = fk.model_bilgileri([adim["endpoint"]]).get(adim["endpoint"], {}).get("ad", adim["endpoint"])
        except Exception:
            ad = adim["endpoint"]
        return f"{adim['ad_ek']} · {ad}" if adim.get("ad_ek") else ad
    if adim["tur"] == "wavespeed":
        return f"{adim['ad_ek']} · MAGI-2 (WaveSpeed)" if adim.get("ad_ek") else "MAGI-2 (WaveSpeed)"
    if adim["tur"] == "elevenlabs":
        return "ElevenLabs seslendirme"
    if adim.get("islem") == "abonelik_metin":
        return ("Claude" if adim.get("saglayici") == "claude" else "Codex") + f" aboneliği · {adim.get('model') or 'varsayılan'}"
    return adim.get("ad", "Yerel işlem")


def zincir_teklif(baslik, adimlar, ek=None):
    """Bir veya daha fazla adımlık iş için fiyat teklifi oluşturur (onaylanana kadar hiçbir şey çalışmaz)."""
    atilan_tum, satirlar = [], []
    for adim in adimlar:
        if adim["tur"] == "fal":
            adim["girdi"], atilan = _girdi_dogrula(adim["endpoint"], adim["girdi"])
            atilan_tum += atilan
        for a in adim.get("alt") or []:   # paralel alt adımlar da doğrulanır
            a["girdi"], atilan = _girdi_dogrula(a["endpoint"], a["girdi"])
            atilan_tum += atilan
        f = _adim_fiyat(adim)
        if adim.get("kosul") is not None and f.get("tutar"):
            f = {**f, "notlar": f.get("notlar", []) + ["Otomatik yeniden çizim yalnız kare denetimden geçemezse çalışır; çalışmazsa ücret sayılmaz."]}
        adim["_tutar"] = f.get("tutar") or 0
        satirlar.append({"ad": adim.get("ad") or _adim_adi(adim), "model": _adim_adi(adim), **f})
    toplam = None if any(x.get("tutar") is None for x in satirlar) else round(sum(x["tutar"] for x in satirlar), 4)
    kredi = sum(x.get("kredi", 0) for x in satirlar)
    notlar = [n for x in satirlar for n in x.get("notlar", [])]
    fal_adimlar = [a for a in adimlar if a["tur"] == "fal"]
    son = fal_adimlar[-1] if fal_adimlar else adimlar[-1]
    tid = uuid.uuid4().hex
    _TEKLIF[tid] = {"adimlar": adimlar, "baslik": baslik, "ek": ek or {}, "tutar": toplam, "zaman": time.time()}
    for eski in [t for t, v in _TEKLIF.items() if time.time() - v["zaman"] > 3600]:
        _TEKLIF.pop(eski, None)
    tek = len(adimlar) == 1
    return {
        "teklif_id": tid, "baslik": baslik,
        "endpoint": son.get("endpoint", ""),
        "model_adi": satirlar[0]["model"] if tek else f"{len(adimlar)} adımlı zincir",
        "fiyat": {"tutar": toplam, "para": "USD", "notlar": notlar,
                  "detay": satirlar[0].get("detay", "") if tek else " + ".join(f"{dolar(x.get('tutar'))}" for x in satirlar),
                  "aciklama": satirlar[0].get("aciklama", "")},
        "adimlar": satirlar if not tek else [],
        "kredi": kredi, "kalan_kredi": el.kalan_kredi() if kredi else None,
        "ay_toplami": _ay_toplami(), "limit": ayar_oku().get("aylik_limit"),
        "ozet": {k: v for k, v in son.get("girdi", {}).items()
                 if not isinstance(v, (list, dict)) and k != "prompt" and not _yer_tutucu_mu(v)},
        "prompt": son.get("girdi", {}).get("prompt", ""), "atilan_alanlar": atilan_tum,
    }


def dolar(x):
    return "?" if x is None else f"${x:.3f}" if 0 < x < 0.1 else f"${x:.2f}"


def _teklif_olustur(endpoint, girdi, baslik, ek=None):
    return zincir_teklif(baslik, [{"tur": "fal", "endpoint": endpoint, "girdi": girdi}], ek)


def etiket_adi(ad):
    return re.sub(r"\s+", "_", (ad or "").strip())


def etiketli_karakterler(metin, secili=None):
    """Metindeki @Ad etiketlerini karakterlere çevirir ve seçili listeye ekler (sıra korunur)."""
    sonuc = list(secili or [])
    if not metin or "@" not in metin:
        return sonuc
    adlar = {etiket_adi(k["ad"]).casefold(): k["id"] for k in karakterler()}
    for m in re.finditer(r"@([^\s@,.;:!?()\[\]{}\"']+)", metin):
        kid = adlar.get(m.group(1).casefold())
        if kid and kid not in sonuc:
            sonuc.append(kid)
    return sonuc


def _karakter_enjekte(endpoint, girdi, karakter_idler, referanslar=None):
    """Kişileri (aynı kişinin 1-5 fotoğrafı = TEK kişi) ve rol verilmiş ek görselleri modelin referans alanına,
    numaralı bir tarifle koyar: "Images 1-3: identity photos of the SAME SINGLE person @Ayşe"."""
    if not karakter_idler and not referanslar:
        return girdi
    import yaratici as Y  # döngüsel içe aktarmayı önlemek için geç yükleme
    sema = {a["ad"]: a for a in fk.form_semasi(endpoint)["alanlar"]}
    for kid in karakter_idler or []:
        k = _karakter_oku(kid)
        if not k["gorseller"]:
            raise HTTPException(400, f"'{k['ad']}' karakterinin görseli yok.")
    if "image_urls" in sema:
        urller, tarif = Y.referanslar(karakter_idler, referanslar)
        mevcut = list(girdi.get("image_urls") or [])
        girdi["image_urls"] = urller + mevcut
        if mevcut:
            tarif += (f"\nImages {len(urller) + 1}-{len(urller) + len(mevcut)}" if len(mevcut) > 1 else
                      f"\nImage {len(urller) + 1}") + ": the user's own input image(s) for this request."
    else:
        tek = next((a for a in ("start_image_url", "image_url") if a in sema and not girdi.get(a)), None)
        if not tek:
            raise HTTPException(400, "Bu model karakter/referans görseli almıyor. 'Görsel düzenle' ya da "
                                     "'Referanslı video' modunda bir model seç.")
        ilk = _karakter_oku(karakter_idler[0])["gorseller"][0] if karakter_idler else referanslar[0]["yol"]
        girdi[tek] = ilk
        tarif = ""
        tanimlar = [f"@{etiket_adi(k['ad'])}: {k['tanim']}" for k in map(_karakter_oku, karakter_idler or []) if k.get("tanim")]
        if tanimlar:
            tarif = "Character reference (keep identity/face exactly): " + "; ".join(tanimlar)
    if tarif and girdi.get("prompt"):
        girdi["prompt"] = girdi["prompt"].rstrip() + "\n\n" + tarif
    return girdi


class UretIstek(BaseModel):
    endpoint: str
    girdi: dict
    karakterler: list[str] = []
    kamera: str | None = None
    baslik: str | None = None
    referanslar: list[dict] = []     # [{"yol","rol"}] rol: nesne | stil | sahne | kimlik


def _kamera_ekle(girdi, kamera_id):
    if not kamera_id:
        return girdi
    hareket = next((h for h in json.loads((TARIF / "kamera.json").read_text()) if h["id"] == kamera_id), None)
    if hareket:
        girdi["prompt"] = (girdi.get("prompt", "").rstrip() + ". Camera: " + hareket["prompt"]).strip(". ")
    return girdi


BASLANGIC_ALANLARI = ("start_image_url", "image_url", "first_frame_url", "first_frame_image")


def _seffaf_mi(yol):
    try:
        from PIL import Image
        with Image.open(yol) as im:
            if im.mode not in ("RGBA", "LA", "PA") and "transparency" not in im.info:
                return False
            a = im.convert("RGBA").getchannel("A")
            kucuk = a.resize((64, 64))
            return sum(1 for v in kucuk.getdata() if v < 250) > 64 * 64 * 0.02   # %2'den fazlası şeffaf
    except Exception:
        return False


def _seffafi_duzlestir(girdi, endpoint):
    """Arka planı şeffaf (kesilmiş) resim videonun ilk karesi olursa model satranç deseni / boşluk üretir →
    beyaz zemine oturt. Döndürür: (girdi, not)"""
    if "video" not in endpoint:
        return girdi, None
    for alan in BASLANGIC_ALANLARI:
        url = girdi.get(alan)
        yol = _yerel_yol(url) if isinstance(url, str) else None
        if not yol or not yol.exists() or yol.suffix.lower() not in (".png", ".webp") or not _seffaf_mi(yol):
            continue
        from PIL import Image
        hedef = YUKLEME / f"{yol.stem}_zeminli.png"
        if not hedef.exists():
            with Image.open(yol) as im:
                rgba = im.convert("RGBA")
                zemin = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
                zemin.alpha_composite(rgba)
                zemin.convert("RGB").save(hedef)
        girdi = {**girdi, alan: f"/veri/yuklemeler/{hedef.name}"}
        return girdi, "Başlangıç resminin arka planı şeffaftı; videoda boşluk çıkmasın diye beyaz zemine oturttuk."
    return girdi, None


@app.post("/api/teklif")
def teklif(istek: UretIstek):
    if istek.endpoint == CODEX_EP:
        return _codex_teklif(istek)
    girdi = dict(istek.girdi)
    girdi = _kamera_ekle(girdi, istek.kamera)
    girdi, seffaf_notu = _seffafi_duzlestir(girdi, istek.endpoint)
    kisiler = etiketli_karakterler(girdi.get("prompt"), istek.karakterler)
    girdi = _karakter_enjekte(istek.endpoint, girdi, kisiler, istek.referanslar)
    t = _teklif_olustur(istek.endpoint, girdi, istek.baslik or "Serbest üretim")
    if seffaf_notu:
        t.setdefault("fiyat", {}).setdefault("notlar", []).append(seffaf_notu)
    return t


def _codex_teklif(istek):
    import codex
    import yaratici as Y
    g = istek.girdi
    prompt = str(g.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "Ne çizileceğini yaz.")
    gorseller = list(g.get("image_urls") or [])
    kisiler = etiketli_karakterler(prompt, istek.karakterler)
    if kisiler:   # kayıtlı kişiler: fotoğrafları referans olarak eklenir, numaralı açıklama prompt'un başına
        urller, metin = Y.referanslar(kisiler, [], bas=len(gorseller), foto_siniri=3)
        gorseller += urller
        prompt = metin + "\n\n" + prompt
    adet = max(1, min(4, int(g.get("num_images") or 1)))
    return zincir_teklif(istek.baslik or "Serbest üretim · ChatGPT", [codex.adim(prompt, g.get("aspect_ratio") or "1:1", gorseller, adet)])


def _is_ekle(adimlar, tutar, baslik, ek):
    iid = uuid.uuid4().hex[:12]
    ilk = next((a for a in adimlar if a["tur"] in ("fal", "wavespeed")), adimlar[0])
    zincir = {"adimlar": adimlar, "aktif": 0, "ciktilar": []}
    _sql("INSERT INTO isler (id,endpoint,request_id,durum,girdi,tutar,baslik,ek,olusturma,dosyalar,zincir) "
         "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
         (iid, ilk.get("endpoint", "yerel"), None, "kuyrukta", json.dumps(ilk.get("girdi") or _yerel_girdi(ilk), ensure_ascii=False),
          tutar or 0, baslik, json.dumps(ek, ensure_ascii=False),
          datetime.datetime.now().isoformat(timespec="seconds"), "[]", json.dumps(zincir, ensure_ascii=False)))
    try:  # ilk adımı hemen başlat: yükleme/anahtar hataları anında görünsün
        _ilerle(_sql("SELECT * FROM isler WHERE id=?", (iid,), tek=True))
    except (httpx.TransportError, ConnectionError, TimeoutError):
        pass  # geçici ağ sorunu: takipçi yeniden dener
    except Exception as e:
        _hata_yaz(iid, e)
    return iid


@app.post("/api/onayla/{tid}")
def onayla(tid: str):
    t = _TEKLIF.get(tid)
    if not t:
        raise HTTPException(410, "Teklifin süresi doldu, tekrar fiyat al.")
    limit = ayar_oku().get("aylik_limit")
    if limit and (t["tutar"] or 0) + _ay_toplami() > limit:
        raise HTTPException(402, f"Aylık harcama limiti ({dolar(limit)}) aşılır: bu ay {dolar(_ay_toplami())} harcandı, "
                                 f"bu iş {dolar(t['tutar'])}. Limiti Ayarlar'dan yükseltebilirsin.")
    _TEKLIF.pop(tid, None)
    if "isler" in t:
        grup = uuid.uuid4().hex[:8]
        idler = [_is_ekle(i["adimlar"], i["tutar"], i["baslik"], {**t["ek"], **i.get("ek", {}), "grup": grup})
                 for i in t["isler"]]
        return {"is_id": idler[0], "is_idler": idler, "grup": grup}
    return {"is_id": _is_ekle(t["adimlar"], t["tutar"], t["baslik"], t["ek"])}


def coklu_teklif(baslik, isler, ek=None):
    """Birden çok bağımsız işi (paralel çalışır) tek teklifte toplar. isler: [{"baslik", "adimlar", "ek"?}]"""
    satirlar, kayit = [], []
    for i in isler:
        alt = zincir_teklif(i["baslik"], i["adimlar"])
        _TEKLIF.pop(alt["teklif_id"], None)
        kayit.append({"baslik": i["baslik"], "adimlar": i["adimlar"], "tutar": alt["fiyat"]["tutar"], "ek": i.get("ek", {})})
        satirlar.append({"ad": i["baslik"], "tutar": alt["fiyat"]["tutar"],
                         "detay": alt["fiyat"]["detay"] or alt["model_adi"], "notlar": alt["fiyat"]["notlar"]})
    toplam = None if any(x["tutar"] is None for x in satirlar) else round(sum(x["tutar"] for x in satirlar), 4)
    tid = uuid.uuid4().hex
    _TEKLIF[tid] = {"isler": kayit, "baslik": baslik, "ek": ek or {}, "tutar": toplam, "zaman": time.time()}
    son = isler[-1]["adimlar"][-1]
    notlar = list(dict.fromkeys(n for x in satirlar for n in x["notlar"]))
    return {"teklif_id": tid, "baslik": baslik, "endpoint": son.get("endpoint", ""),
            "model_adi": f"{len(isler)} iş (paralel)",
            "fiyat": {"tutar": toplam, "para": "USD", "notlar": notlar, "detay": f"{len(isler)} iş", "aciklama": ""},
            "adimlar": satirlar, "kredi": 0, "kalan_kredi": None, "ay_toplami": _ay_toplami(),
            "limit": ayar_oku().get("aylik_limit"),
            "ozet": {}, "prompt": "\n\n".join(f"[{i['baslik']}] {i['adimlar'][-1].get('girdi', {}).get('prompt', '')}"
                                               for i in isler), "atilan_alanlar": []}


# --- Ayarlar -------------------------------------------------------------------
AYAR = VERI / "ayarlar.json"
AYAR_VARSAYILAN = {"metin_modeli": "anthropic/claude-opus-5.5", "aylik_limit": None, "metin_kaynagi": "abonelik",
                   "sohbet_saglayici": "claude", "sohbet_modeli": "sonnet"}


def ayar_oku():
    try:
        return {**AYAR_VARSAYILAN, **json.loads(AYAR.read_text())}
    except Exception:
        return dict(AYAR_VARSAYILAN)


@app.get("/api/ayarlar")
def ayarlar():
    return ayar_oku()


@app.post("/api/ayarlar")
def ayar_kaydet(yeni: dict):
    a = ayar_oku()
    for k in AYAR_VARSAYILAN:
        if k in yeni:
            a[k] = yeni[k]
    if a.get("metin_kaynagi") not in ("abonelik", "fal"):
        a["metin_kaynagi"] = "abonelik"
    if a["aylik_limit"] in ("", 0):
        a["aylik_limit"] = None
    if a["aylik_limit"] is not None:
        a["aylik_limit"] = float(a["aylik_limit"])
    AYAR.write_text(json.dumps(a, ensure_ascii=False, indent=1))
    return a


def _medya_alani(ad):
    return ad.endswith(("_url", "_urls"))


# --- Tarifler -------------------------------------------------------------------
def _tarifler():
    liste = []
    for f in sorted(TARIF.glob("*.json")):
        if f.name == "kamera.json":
            continue
        t = json.loads(f.read_text())
        t["id"] = f.stem
        for alan in t["alanlar"]:
            if alan.get("kaynak") == "kamera":
                alan["secenekler"] = [h for h in json.loads((TARIF / "kamera.json").read_text()) if h["id"] != "yok"]
        liste.append(t)
    return liste


@app.get("/api/tarifler")
def tarifler():
    return _tarifler()


@app.get("/api/kamera")
def kamera():
    return json.loads((TARIF / "kamera.json").read_text())


class TarifIstek(BaseModel):
    degerler: dict


@app.post("/api/tarifler/{tid}/teklif")
def tarif_teklif(tid: str, istek: TarifIstek):
    t = next((x for x in _tarifler() if x["id"] == tid), None)
    if not t:
        raise HTTPException(404, "Tarif yok")
    d = istek.degerler
    girdi = dict(t.get("sabit", {}))
    metinler, karakterler = {}, []
    for alan in t["alanlar"]:
        v = d.get(alan["ad"])
        if alan.get("zorunlu", True) and v in (None, "", []):
            raise HTTPException(400, f"'{alan['etiket']}' boş olamaz.")
        if alan["tur"] == "karakter":
            if v:
                karakterler.append(v)
        elif alan["tur"] in ("gorsel", "video", "ses"):
            if v:
                hedef = alan["hedef"]
                if hedef.endswith("_urls"):
                    girdi.setdefault(hedef, []).append(v)
                else:
                    girdi[hedef] = v
        elif alan["tur"] == "secim":
            sec = next((s for s in alan["secenekler"] if s["id"] == v), alan["secenekler"][0])
            metinler[alan["ad"]] = sec["prompt"]
            if "girdi" in sec:
                girdi.update(sec["girdi"])
        else:
            metinler[alan["ad"]] = v or alan.get("varsayilan", "")
    tanim = ""
    if karakterler:
        k = _karakter_oku(karakterler[0])
        tanim = k.get("tanim") or "the person in the reference image"
    metinler["karakter"] = tanim
    girdi["prompt"] = t["prompt"].format_map(_Bos(metinler))
    # karakter görselleri: tarifin hedef alanına, en başa
    if karakterler:
        hedef = next(a.get("hedef", "image_urls") for a in t["alanlar"] if a["tur"] == "karakter")
        gorseller = []
        for kid in karakterler:
            gorseller += _karakter_oku(kid)["gorseller"][:3]
        if not gorseller:
            raise HTTPException(400, "Seçilen karakterin görseli yok.")
        if hedef.endswith("_urls"):
            girdi[hedef] = gorseller + girdi.get(hedef, [])
        else:
            girdi[hedef] = gorseller[0]
    return _teklif_olustur(t["endpoint"], girdi, t["ad"], {"tarif": tid, **t.get("ek", {})})


class _Bos(dict):
    def __missing__(self, k):
        return ""


# --- Karakter: AI ile oluşturma ve açı seti --------------------------------------
class AiKarakter(BaseModel):
    ad: str
    tanim: str
    adet: int = 4
    endpoint: str = "fal-ai/nano-banana"


@app.post("/api/karakterler/ai-teklif")
def ai_karakter_teklif(a: AiKarakter):
    prompt = (f"Photorealistic studio portrait of {a.tanim}. Front-facing, looking at camera, "
              "full face clearly visible, shoulders up, neutral light-grey background, soft even "
              "lighting, natural skin texture, sharp focus, no text.")
    girdi = {"prompt": prompt, "num_images": max(1, min(a.adet, 4)), "aspect_ratio": "3:4"}
    sema = {x["ad"] for x in fk.form_semasi(a.endpoint)["alanlar"]}
    girdi = {k: v for k, v in girdi.items() if k in sema}
    return _teklif_olustur(a.endpoint, girdi, f"Karakter adayı: {a.ad}",
                           {"karakter_taslak": {"ad": a.ad, "tanim": a.tanim}})


# Farklı açılar için seçilebilir modeller (Basit'te kart olarak görünür). "codex" = ChatGPT planı, ücretsiz.
ACI_MODELLERI = [
    {"id": "ucretsiz", "endpoint": "codex/gpt-image", "simge": "🆓", "ad": "Ücretsiz", "alt": "ChatGPT planından · ~2 dk"},
    {"id": "hizli", "endpoint": "fal-ai/nano-banana/edit", "simge": "⚡", "ad": "Hızlı", "alt": "Birkaç saniye"},
    {"id": "dengeli", "endpoint": "fal-ai/nano-banana-2/edit", "simge": "🌟", "ad": "Dengeli", "alt": "Yüz daha benzer"},
    {"id": "pro", "endpoint": "fal-ai/nano-banana-pro/edit", "simge": "💎", "ad": "En benzer yüz", "alt": "Yavaş ama en sadık"},
    {"id": "seedream", "endpoint": "bytedance/seedream/v5.5/edit", "simge": "📸", "ad": "Fotoğraf gibi", "alt": "Keskin, gerçekçi doku"},
    {"id": "gpt", "endpoint": "openai/gpt-image-2/edit", "simge": "🎯", "ad": "GPT Image", "alt": "Talimata en sadık"},
]
ACI_GORUNUMLER = {
    "sayfa": ("Three views side by side on a plain light-grey background: front view, three-quarter view, side profile.", 1),
    "ayri": (None, 3),   # her görünüm ayrı resim: referans olarak daha iyi
}
ACI_AYRI = ["front view, facing the camera", "three-quarter view, head turned about 45 degrees to the left",
            "side profile facing left"]


class AciIstek(BaseModel):
    model: str = "hizli"          # ACI_MODELLERI id'si ya da doğrudan endpoint (Pro)
    gorunum: str = "sayfa"        # sayfa (tek resimde 3 görünüm) | ayri (3 ayrı resim)


def _aci_prompt(k, gorunum_metni):
    return ("Show EXACTLY the same person from the reference image (identical face, hair, skin tone and features). "
            + gorunum_metni + " Plain light-grey background, same clothing, even studio lighting, photorealistic."
            + (f" Person: {k['tanim']}." if k.get("tanim") else ""))


def _aci_adimlari(k, endpoint, gorunum):
    import codex
    gorseller = k["gorseller"][:3]
    if gorunum == "ayri":
        istemler = [_aci_prompt(k, f"Single portrait, {v}, head and shoulders.") for v in ACI_AYRI]
    else:
        istemler = [_aci_prompt(k, "Create a character reference sheet. " + ACI_GORUNUMLER["sayfa"][0])]
    oran = "3:4" if gorunum == "ayri" else "16:9"
    adimlar = []
    for n, pr in enumerate(istemler):
        if endpoint == CODEX_EP:
            a = codex.adim(pr, oran, gorseller, 1)
        else:
            sema = {x["ad"]: x for x in fk.form_semasi(endpoint)["alanlar"]}
            g = {"prompt": pr, "num_images": 1}
            ref = next((a_ for a_ in ("image_urls", "reference_image_urls", "image_url") if a_ in sema), "image_urls")
            g[ref] = gorseller if ref.endswith("urls") else gorseller[0]
            if "aspect_ratio" in sema:
                ss = sema["aspect_ratio"].get("secenekler") or []
                if not ss or oran in ss:
                    g["aspect_ratio"] = oran
            a = {"tur": "fal", "endpoint": endpoint, "girdi": {kk: v for kk, v in g.items() if kk in sema or kk == ref}}
        a["ad_ek"] = ["Önden", "Çaprazdan", "Yandan"][n] if gorunum == "ayri" else "Açı sayfası"
        adimlar.append(a)
    if len(adimlar) > 1:
        adimlar.append({"tur": "yerel", "islem": "aci_topla", "ad": "Görünümleri topla (ücretsiz)", "adet": len(adimlar)})
    return adimlar


def _aci_topla(iid, adim, ciktilar):
    return [d for c in ciktilar[:adim["adet"]] for d in c if (d.get("tip") or "").startswith("image")]


def _aci_endpoint(model):
    m = next((x for x in ACI_MODELLERI if x["id"] == model), None)
    return m["endpoint"] if m else model


@app.post("/api/karakterler/{kid}/aci-teklif")
def aci_seti_teklif(kid: str, istek: AciIstek | None = None, endpoint: str | None = None):
    istek = istek or AciIstek()
    k = _karakter_oku(kid)
    if not k["gorseller"]:
        raise HTTPException(400, "Önce bir görsel ekle.")
    ep = endpoint or _aci_endpoint(istek.model)
    if ep == CODEX_EP and not _codex_model():
        raise HTTPException(400, "Ücretsiz çizim için ChatGPT bağlantısı hazır değil; başka bir model seç.")
    adimlar = _aci_adimlari(k, ep, istek.gorunum)
    ek = {"karaktere_ekle": kid}
    if len(adimlar) == 1 and adimlar[0]["tur"] == "fal":
        return _teklif_olustur(ep, adimlar[0]["girdi"], f"Açı seti: {k['ad']}", ek)
    return zincir_teklif(f"Açı seti: {k['ad']}", adimlar, ek)


@app.post("/api/karakterler/{kid}/aci-fiyatlar")
def aci_fiyatlar(kid: str, istek: AciIstek | None = None):
    """Model kartları için tahmini fiyat (teklif oluşturmaz)."""
    istek = istek or AciIstek()
    k = _karakter_oku(kid)
    k = {**k, "gorseller": k["gorseller"] or ["/veri/x.png"]}
    codex_hazir = bool(_codex_model())
    sonuc = []
    for m in ACI_MODELLERI:
        x = {**m, "hazir": codex_hazir if m["endpoint"] == CODEX_EP else True}
        try:
            x["tutar"] = 0 if m["endpoint"] == CODEX_EP else round(sum(
                fk.fiyat_tahmin(a["endpoint"], a["girdi"]).get("tutar") or 0 for a in _aci_adimlari(k, m["endpoint"], istek.gorunum) if a["tur"] == "fal"), 3)
            x["model"] = "GPT Image · ChatGPT planı" if m["endpoint"] == CODEX_EP else fk.model_bilgileri([m["endpoint"]]).get(m["endpoint"], {}).get("ad", "")
        except Exception as e:
            x["tutar"] = None; x["hata"] = str(e)[:120]
        sonuc.append(x)
    return sonuc


# --- Modeller / şema -------------------------------------------------------------
CODEX_EP = "codex/gpt-image"   # Pro'da ücretsiz ChatGPT planı görseli (fal değil; zincirde yerel codex adımı olur)
CODEX_SEMA = {"endpoint": CODEX_EP, "alanlar": [
    {"ad": "prompt", "tur": "uzun_metin", "varsayilan": None, "secenekler": None, "zorunlu": True, "onemli": True, "min": None, "max": None,
     "aciklama": "Ne çizilsin? Türkçe yazabilirsin."},
    {"ad": "aspect_ratio", "tur": "secim", "varsayilan": "1:1", "secenekler": ["1:1", "9:16", "16:9", "3:4", "4:3"], "zorunlu": False,
     "onemli": True, "min": None, "max": None, "aciklama": "En-boy oranı"},
    {"ad": "num_images", "tur": "sayi", "varsayilan": 1, "secenekler": None, "zorunlu": False, "onemli": True, "min": 1, "max": 4,
     "aciklama": "Görsel başına ~1 dk sürer"},
    {"ad": "image_urls", "tur": "gorseller", "varsayilan": None, "secenekler": None, "zorunlu": False, "onemli": True, "min": None,
     "max": None, "aciklama": "İsteğe bağlı referans / düzenlenecek görseller"}]}


def _codex_model():
    import codex
    d = codex.durum()
    return {"endpoint": CODEX_EP, "ad": "GPT Image · ChatGPT planı (ücretsiz)", "kategori": "text-to-image",
            "aciklama": "Aboneliğinden çizer, para harcamaz. Görsel başına ~1 dk." + ("" if d.get("hazir") else " — " + d.get("mesaj", "")),
            "fiyat": {"birim": "images", "birim_fiyat": 0}} if d.get("hazir") else None


@app.get("/api/modeller")
def modeller(mod: str):
    liste = fk.one_cikanlar(mod)
    if mod in ("gorsel", "gorsel-duzenle") and (cm := _codex_model()):
        liste = [*liste, cm]   # en sonda: görünür ama Pro varsayılanı değil (~1 dk sürer)
    return liste


@app.get("/api/ara")
def ara(q: str, mod: str | None = None):
    return fk.katalog_ara(q, mod)


@app.get("/api/sema")
def sema(endpoint: str):
    if endpoint == CODEX_EP:
        return {**CODEX_SEMA, "fiyat": {"birim": "images", "birim_fiyat": 0}, "bilgi": _codex_model()}
    s = fk.form_semasi(endpoint)
    f = fk.fiyat_listesi([endpoint]).get(endpoint)
    s["fiyat"] = {k: v for k, v in f.items() if not k.startswith("_")} if f else None
    s["bilgi"] = fk.model_bilgileri([endpoint]).get(endpoint)
    return s


# --- Yükleme --------------------------------------------------------------------
@app.post("/api/yukle")
async def yukle(dosya: UploadFile = File(...)):
    ad = f"{uuid.uuid4().hex[:10]}{pathlib.Path(dosya.filename or '').suffix.lower()}"
    (YUKLEME / ad).write_bytes(await dosya.read())
    ad = _tarayici_uyumlu(YUKLEME / ad).name
    return {"yol": f"/veri/yuklemeler/{ad}"}


# --- İşler ----------------------------------------------------------------------
def _medya_turu(d):
    tip, yol = d.get("tip") or "", d.get("yol") or ""
    if d.get("metin"):
        return "metin"
    if tip.startswith("video") or re.search(r"\.(mp4|mov|webm)$", yol, re.I):
        return "video"
    if tip.startswith("audio") or re.search(r"\.(mp3|wav|m4a)$", yol, re.I):
        return "ses"
    return "gorsel" if yol else None


@app.get("/api/isler")
def isler(limit: int = 100, q: str = "", klasor: str | None = None, favori: bool = False, tur: str = "",
          durum: str = ""):
    """Galeri: arama (başlık + prompt), klasör ('-' = klasörsüz), favori, medya türü, durum."""
    kosul, arg = [], []
    if q.strip():
        for kelime in q.split()[:6]:
            kosul.append("(baslik LIKE ? OR girdi LIKE ? OR endpoint LIKE ?)")
            arg += [f"%{kelime}%"] * 3
    if klasor == "-":
        kosul.append("(klasor IS NULL OR klasor = '')")
    elif klasor:
        kosul.append("klasor = ?")
        arg.append(klasor)
    if favori:
        kosul.append("favori = 1")
    if durum:
        kosul.append("durum = ?")
        arg.append(durum)
    sorgu = "SELECT * FROM isler" + (" WHERE " + " AND ".join(kosul) if kosul else "") + " ORDER BY olusturma DESC"
    satirlar = _sql(sorgu + ("" if tur else " LIMIT ?"), tuple(arg) + (() if tur else (limit,)))
    sonuc = [_is_json(r) for r in satirlar]
    if tur:
        sonuc = [r for r in sonuc if any(_medya_turu(d) == tur for d in r["dosyalar"])][:limit]
    return sonuc


@app.get("/api/isler/{iid}")
def is_detay(iid: str):
    r = _sql("SELECT * FROM isler WHERE id=?", (iid,), tek=True)
    if not r:
        raise HTTPException(404, "İş bulunamadı.")
    d = _is_json(r)
    z = json.loads(r["zincir"] or "null")
    d["adimlar"] = [{k: v for k, v in a.items() if k not in ("girdi",) and not k.startswith("_")} |
                    {"girdi": a.get("girdi")} for a in (z or {}).get("adimlar", [])]
    if r.get("bitis") and r.get("olusturma"):
        try:
            d["sure_sn"] = round((datetime.datetime.fromisoformat(r["bitis"]) -
                                  datetime.datetime.fromisoformat(r["olusturma"])).total_seconds())
        except ValueError:
            pass
    return d


def _is_guncelle(iid, govde):
    alan, arg = [], []
    if "klasor" in govde:
        k = (govde["klasor"] or "").strip()[:40]
        alan.append("klasor=?")
        arg.append(k or None)
    if "favori" in govde:
        alan.append("favori=?")
        arg.append(1 if govde["favori"] else 0)
    if alan:
        _sql(f"UPDATE isler SET {', '.join(alan)} WHERE id=?", (*arg, iid))


@app.patch("/api/isler/{iid}")
def is_guncelle(iid: str, govde: dict):
    if not _sql("SELECT id FROM isler WHERE id=?", (iid,), tek=True):
        raise HTTPException(404, "İş bulunamadı.")
    _is_guncelle(iid, govde)
    return _is_json(_sql("SELECT * FROM isler WHERE id=?", (iid,), tek=True))


@app.post("/api/isler/toplu")
def isler_toplu(govde: dict):
    idler = [str(x) for x in (govde.get("idler") or [])][:500]
    if not idler:
        raise HTTPException(400, "Önce iş seç.")
    if govde.get("sil"):
        for iid in idler:
            try:
                is_sil(iid)
            except HTTPException:
                pass
        return {"ok": True, "silinen": len(idler)}
    for iid in idler:
        _is_guncelle(iid, govde)
    return {"ok": True, "guncellenen": len(idler)}


@app.get("/api/klasorler")
def klasorler():
    r = _sql("SELECT klasor, COUNT(*) n FROM isler WHERE klasor IS NOT NULL AND klasor != '' GROUP BY klasor ORDER BY klasor")
    fav = _sql("SELECT COUNT(*) n FROM isler WHERE favori = 1", tek=True)["n"]
    return {"klasorler": [{"ad": x["klasor"], "adet": x["n"]} for x in r], "favori": fav}


@app.post("/api/zip")
def zip_indir(govde: dict):
    """Seçili dosyaları tek zip olarak indirir (yalnızca veri/ altındaki dosyalar)."""
    import io
    import zipfile
    from fastapi.responses import Response
    yollar = [y for y in (govde.get("yollar") or []) if isinstance(y, str)][:300]
    tampon, adlar = io.BytesIO(), set()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_STORED) as z:
        for y in yollar:
            yerel = _yerel_yol(y)
            if not yerel or not yerel.exists() or VERI.resolve() not in yerel.resolve().parents:
                continue
            ad = yerel.name
            while ad in adlar:
                ad = "_" + ad
            adlar.add(ad)
            z.write(yerel, ad)
    if not adlar:
        raise HTTPException(400, "İndirilecek dosya yok.")
    return Response(tampon.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="fabrika_{len(adlar)}_dosya.zip"'})


class TamamlaIstek(BaseModel):
    cozunurluk: str = "1080p"


@app.post("/api/isler/{iid}/tamamla-teklif")
def tamamla_teklif(iid: str, istek: TamamlaIstek):
    """Beğenilen 480p taslağı aynı videonun 1080p/4K sürümüne tamamlar (yeniden üretim yok). Önce fiyat onayı."""
    r = _sql("SELECT * FROM isler WHERE id=?", (iid,), tek=True)
    if not r:
        raise HTTPException(404, "İş bulunamadı.")
    taslak = next((d.get("draft_id") for d in json.loads(r["dosyalar"] or "[]") if d.get("draft_id")), None)
    if not taslak:
        raise HTTPException(400, "Bu iş yükseltilebilir bir taslak değil.")
    cz = istek.cozunurluk if istek.cozunurluk in ("1080p", "4k") else "1080p"
    girdi = json.loads(r["girdi"] or "{}")
    sn = str(girdi.get("duration") or "5")
    sn = int(sn) if sn.isdigit() else 5
    adim = {"tur": "fal", "endpoint": TASLAK_TAMAMLA, "girdi": {"draft_id": taslak, "resolution": cz},
            "fiyat_girdi": {"duration": sn, "resolution": cz}, "ad": f"Taslağı {cz} yap"}
    return zincir_teklif(f"{r['baslik'] or 'Video'} → {cz}", [adim], {"kaynak_is": iid})


@app.delete("/api/isler/{iid}")
def is_sil(iid: str):
    r = _sql("SELECT * FROM isler WHERE id=?", (iid,), tek=True)
    if not r:
        raise HTTPException(404)
    for d in json.loads(r["dosyalar"] or "[]"):
        y = _yerel_yol(d["yol"])
        if y and y.exists():
            y.unlink()
    _sql("DELETE FROM isler WHERE id=?", (iid,))
    return {"ok": True}


# --- Şablonlarım ----------------------------------------------------------------
SABLON = VERI / "sablonlar.json"


def _sablonlar():
    return json.loads(SABLON.read_text()) if SABLON.exists() else []


@app.get("/api/sablonlar")
def sablonlar():
    return _sablonlar()


@app.post("/api/sablonlar")
def sablon_kaydet(govde: dict):
    ad = str(govde.get("ad") or "").strip()[:60]
    if not ad or not govde.get("endpoint"):
        raise HTTPException(400, "Şablon adı ve model gerekli.")
    liste = [x for x in _sablonlar() if x["ad"] != ad]  # aynı ad = üzerine yaz
    yeni = {"id": uuid.uuid4().hex[:10], "ad": ad, "mod": govde.get("mod") or "gorsel", "endpoint": govde["endpoint"],
            "girdi": govde.get("girdi") or {}, "karakterler": govde.get("karakterler") or [],
            "referanslar": govde.get("referanslar") or [], "kamera": govde.get("kamera"), "olusturma": _simdi()}
    liste.insert(0, yeni)
    SABLON.write_text(json.dumps(liste[:200], ensure_ascii=False, indent=1))
    return yeni


@app.delete("/api/sablonlar/{sid}")
def sablon_sil(sid: str):
    liste = _sablonlar()
    kalan = [x for x in liste if x["id"] != sid]
    if len(kalan) == len(liste):
        raise HTTPException(404, "Şablon yok.")
    SABLON.write_text(json.dumps(kalan, ensure_ascii=False, indent=1))
    return {"ok": True}


@app.get("/api/ozet")
def ozet():
    return {"ay_toplami": _ay_toplami(), "limit": ayar_oku().get("aylik_limit"), "sahte": fk.SAHTE, "elevenlabs": el.var_mi(),
            "sahte_gonderim": len(fk._SAHTE_ISLER) if fk.SAHTE else None,
            "toplam": round(_sql("SELECT COALESCE(SUM(tutar),0) t FROM isler", tek=True)["t"], 4)}


def _indir(url, hedef_on):
    with httpx.stream("GET", url, timeout=300, follow_redirects=True) as r:
        r.raise_for_status()
        uzanti = pathlib.Path(url.split("?")[0]).suffix
        if not uzanti or len(uzanti) > 6:
            uzanti = mimetypes.guess_extension(r.headers.get("content-type", "").split(";")[0]) or ".bin"
        hedef = hedef_on.with_suffix(uzanti)
        with open(hedef, "wb") as f:
            for parca in r.iter_bytes():
                f.write(parca)
    return hedef


def _simdi():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _hata_yaz(iid, e):
    mesaj = str(e)
    yanit = getattr(e, "response", None)
    if yanit is not None:
        try:
            mesaj = yanit.text[:600]
        except Exception:
            pass
    harcanan = 0
    r = _sql("SELECT zincir FROM isler WHERE id=?", (iid,), tek=True)
    if r and r["zincir"]:
        z = json.loads(r["zincir"])
        harcanan = sum(a.get("_tutar", 0) for a, c in zip(z["adimlar"], z["ciktilar"])
                       if not (c and isinstance(c[0], dict) and c[0].get("kosul")))
        aktif = z["adimlar"][z["aktif"]] if z["aktif"] < len(z["adimlar"]) else {}
        if aktif.get("islem") == "paralel_fal":   # paralel adımda gönderilmiş alt işler ücretlenmiş sayılır
            pf = VERI / "onbellek" / "paralel" / f"{iid}_{z['aktif']}.json"
            try:
                rid = json.loads(pf.read_text())["rid"]
                harcanan += sum(a.get("_tutar", 0) for a, r_ in zip(aktif["alt"], rid) if r_)
            except Exception:
                pass
    _sql("UPDATE isler SET durum='hata', hata=?, bitis=?, tutar=? WHERE id=?",
         (mesaj[:900], _simdi(), round(harcanan, 4), iid))
    traceback.print_exc()


def _cikti_sec(ciktilar, ref):
    """'@1.video' / '@0.gorsel.2' / '@2.metin' → önceki adımın çıktısı."""
    parca = ref[1:].split(".")
    i, tur, n = int(parca[0]), parca[1], int(parca[2]) if len(parca) > 2 else 0
    onek = {"gorsel": "image", "video": "video", "ses": "audio", "metin": "text"}[tur]
    adaylar = [d for d in ciktilar[i] if (d.get("tip") or "").startswith(onek)]
    if not adaylar:
        raise RuntimeError(f"{i + 1}. adımın '{tur}' çıktısı yok.")
    d = adaylar[min(n, len(adaylar) - 1)]
    if tur == "metin":
        return d["metin"]
    return d.get("url") or d["yol"]


def _yer_tutucu_coz(deger, ciktilar):
    if isinstance(deger, str):
        if re.fullmatch(r"@\d+\.(gorsel|video|ses|metin)(\.\d+)?", deger):
            return _cikti_sec(ciktilar, deger)
        return re.sub(r"\{\{(@\d+\.metin(?:\.\d+)?)\}\}", lambda m: _cikti_sec(ciktilar, m.group(1)), deger)
    if isinstance(deger, list):
        return [_yer_tutucu_coz(x, ciktilar) for x in deger]
    if isinstance(deger, dict):
        return {k: _yer_tutucu_coz(v, ciktilar) for k, v in deger.items()}
    return deger


def _sonuc_dosyalari(iid, adim_no, sonuc):
    """Sonuçtaki dosyaları indirir. Bazı modeller (ör. Layerize) aynı dosyayı iki alanda döndürür: tekrarlar atlanır."""
    import hashlib
    dosyalar, gorulen_url, gorulen_icerik = [], set(), set()
    for u in fk.urlleri_bul(sonuc):
        if u["url"] in gorulen_url:
            continue
        gorulen_url.add(u["url"])
        hedef = _indir(u["url"], CIKTI / f"{iid}_{adim_no}_{len(dosyalar)}")
        ozet = hashlib.md5(hedef.read_bytes()).hexdigest()
        if ozet in gorulen_icerik:
            hedef.unlink()
            continue
        gorulen_icerik.add(ozet)
        tip = mimetypes.guess_type(hedef.name)[0] or u["tip"]
        dosyalar.append({"yol": f"/veri/ciktilar/{hedef.name}", "tip": tip, "url": u["url"]})
    metin = sonuc.get("output") if isinstance(sonuc, dict) else None
    if isinstance(metin, str):
        dosyalar.append({"tip": "text/plain", "metin": metin})
    return dosyalar


_IS_KILITLERI = {}
_KILIT_KILIDI = threading.Lock()
_AG_HATALARI = {}


def _ilerle(r):
    """Aynı iş iki iş parçacığında aynı anda ilerletilmesin (çift gönderim = çift ücret)."""
    with _KILIT_KILIDI:
        kilit = _IS_KILITLERI.setdefault(r["id"], threading.Lock())
    if not kilit.acquire(blocking=False):
        return
    try:
        # kilidi aldıktan sonra güncel satırı oku (başka iş parçacığı az önce ilerletmiş olabilir)
        guncel = _sql("SELECT * FROM isler WHERE id=?", (r["id"],), tek=True)
        if guncel and guncel["durum"] in ("kuyrukta", "isleniyor"):
            _ilerle_kilitli(guncel)
    finally:
        kilit.release()


TASLAK_TAMAMLA = "bytedance/seedance-2.5/us/draft/complete"


def _taslak_isaretle(adim, ham, dosyalar):
    """Seedance 2.5 draft=true → 480p önizleme + draft_id (14 gün geçerli). Kimlik dosyalara yazılır; galeri 'tamamla' düğmesi bunu kullanır."""
    taslak = ham.get("draft_id") if isinstance(ham, dict) else None
    if not taslak and fk.SAHTE and (adim.get("girdi") or {}).get("draft"):
        taslak = "sahte-taslak-" + uuid.uuid4().hex[:6]
    if taslak:
        for x in dosyalar:
            x["draft_id"] = taslak
    return dosyalar


def _fal_adimi(iid, i, adim, z, rid):
    """Tek fal adımı: gönderilmemişse gönder (None), bitmemişse None, bittiyse dosyalar."""
    if not rid:
        girdi = _yer_tutucu_coz(adim["girdi"], z["ciktilar"])
        girdi = {k: fal_url(v) if (isinstance(v, (str, list)) and _medya_alani(k)) else v for k, v in girdi.items()}
        rid = fk.gonder(adim["endpoint"], girdi)
        _sql("UPDATE isler SET request_id=?, endpoint=?, durum='kuyrukta' WHERE id=?", (rid, adim["endpoint"], iid))
        return None
    d, bilgi = fk.durum(adim["endpoint"], rid)
    if d != "bitti":
        _sql("UPDATE isler SET durum=?, sira=? WHERE id=?", ("isleniyor" if d == "isleniyor" else "kuyrukta", bilgi.get("sira"), iid))
        return None
    dosyalar = _taslak_isaretle(adim, _ham := fk.sonuc(adim["endpoint"], rid), _sonuc_dosyalari(iid, i, _ham))
    if not dosyalar:
        raise RuntimeError("Model sonuç döndürdü ama içinde dosya yok.")
    return dosyalar


def _ilerle_kilitli(r):
    """Bir işi bir adım ilerletir. Fal adımı bitmemişse sadece durumu günceller."""
    iid = r["id"]
    z = json.loads(r["zincir"]) if r.get("zincir") else {
        "adimlar": [{"tur": "fal", "endpoint": r["endpoint"], "girdi": {}}], "aktif": 0, "ciktilar": []}
    rid = r["request_id"]
    while z["aktif"] < len(z["adimlar"]):
        i = z["aktif"]
        adim = z["adimlar"][i]
        if adim.get("kosul") is not None and any(d.get("gecti") for d in z["ciktilar"][adim["kosul"]]):
            # koşullu adım (ör. kare denetimden geçtiyse yeniden çizim): çalıştırma, ücret sayma
            dosyalar = [{"atlandi": True, "kosul": True}]
        elif adim["tur"] == "fal" and adim.get("atlanabilir"):
            # isteğe bağlı adım (ör. dudak senkronu): hata verirse işi düşürme, boş çıktıyla devam et
            try:
                sonuc = _fal_adimi(iid, i, adim, z, rid)
            except Exception as e:
                print(f"[{iid}] atlanabilir adım {i + 1} atlandı: {e}")
                sonuc = [{"atlandi": True, "hata": str(e)[:200]}]
            if sonuc is None:
                return
            dosyalar = sonuc
        elif adim["tur"] == "fal":
            if not rid:
                girdi = _yer_tutucu_coz(adim["girdi"], z["ciktilar"])
                girdi = {k: fal_url(v) if (isinstance(v, (str, list)) and _medya_alani(k)) else v
                         for k, v in girdi.items()}
                rid = fk.gonder(adim["endpoint"], girdi)
                _sql("UPDATE isler SET request_id=?, endpoint=?, durum='kuyrukta' WHERE id=?",
                     (rid, adim["endpoint"], iid))
                return
            d, bilgi = fk.durum(adim["endpoint"], rid)
            if d != "bitti":
                _sql("UPDATE isler SET durum=?, sira=? WHERE id=?",
                     ("isleniyor" if d == "isleniyor" else "kuyrukta", bilgi.get("sira"), iid))
                return
            dosyalar = _taslak_isaretle(adim, _ham := fk.sonuc(adim["endpoint"], rid), _sonuc_dosyalari(iid, i, _ham))
            if not dosyalar:
                raise RuntimeError("Model sonuç döndürdü ama içinde dosya yok.")
        elif adim["tur"] == "wavespeed":
            dosyalar = _wavespeed_adimi(iid, i, adim, rid)
            if dosyalar is None:
                return
        elif adim["tur"] == "elevenlabs":
            _sql("UPDATE isler SET durum='isleniyor' WHERE id=?", (iid,))
            yol = el.seslendir(adim["metin"], adim["ses_id"], adim["model"], CIKTI)
            dosyalar = [{"yol": f"/veri/ciktilar/{yol.name}", "tip": "audio/mpeg"}]
        elif adim["tur"] == "yerel":
            _sql("UPDATE isler SET durum='isleniyor' WHERE id=?", (iid,))
            if adim["islem"] not in YEREL_ISLEMLER:   # modül henüz yüklenmedi: bekle, işi bozma
                return
            dosyalar = YEREL_ISLEMLER[adim["islem"]](iid, adim, z["ciktilar"])
            if dosyalar is None:  # arka planda sürüyor (ör. Codex); takipçi sonra tekrar sorar
                return
        else:
            raise RuntimeError(f"Bilinmeyen adım türü: {adim['tur']}")
        z["ciktilar"].append(dosyalar)
        z["aktif"] += 1
        rid = None
        _sql("UPDATE isler SET zincir=?, request_id=NULL WHERE id=?", (json.dumps(z, ensure_ascii=False), iid))
    # bitti
    son = z["ciktilar"][-1]
    _sql("UPDATE isler SET durum='tamamlandi', bitis=?, dosyalar=?, zincir=? WHERE id=?",
         (_simdi(), json.dumps(son), json.dumps(z, ensure_ascii=False), iid))
    if any(a.get("kosul") is not None for a in z["adimlar"]):   # atlanan koşullu adımlar harcamadan düşer
        gercek = sum(a.get("_tutar", 0) for a, c in zip(z["adimlar"], z["ciktilar"])
                     if not (c and isinstance(c[0], dict) and c[0].get("kosul")))
        _sql("UPDATE isler SET tutar=? WHERE id=?", (round(gercek, 4), iid))
    ek = json.loads(r["ek"] or "{}")
    if ek.get("karaktere_ekle"):
        for d in son:
            if (d.get("tip") or "").startswith("image"):
                _karakter_gorsel_ekle(ek["karaktere_ekle"], _yerel_yol(d["yol"]))


def _wavespeed_adimi(iid, i, adim, rid):
    """WaveSpeed adımı (MAGI-2): gönderilmemişse gönder, bitmemişse None, bittiyse dosyalar.
    Gönderim asla otomatik tekrarlanmaz: kimlik kaydedilmeden kesilen gönderim işi durdurur (çift ücret yok)."""
    import wavespeed as ws
    isaret = VERI / "onbellek" / "wavespeed" / f"{iid}_{i}.txt"
    if not rid:
        if isaret.exists():
            raise RuntimeError("WaveSpeed'e gönderim yarıda kesildi; ikinci kez ücret ödememek için otomatik tekrar "
                               "gönderilmedi. WaveSpeed geçmişine bak; iş orada yoksa yeniden fiyat al.")
        g = dict(adim["girdi"])
        yerel = _yerel_yol(g["image"]) if isinstance(g.get("image"), str) else None
        if not yerel or not yerel.exists():
            raise RuntimeError("Başlangıç karesi bulunamadı.")
        g["image"] = ws.yukle(yerel)
        isaret.parent.mkdir(parents=True, exist_ok=True)
        isaret.write_text(_simdi())
        rid = ws.gonder(adim["model"], g)
        _sql("UPDATE isler SET request_id=?, endpoint=?, durum='kuyrukta' WHERE id=?", (rid, adim["endpoint"], iid))
        return None
    d, bilgi = ws.sorgula(rid)
    if d == "hata":
        raise RuntimeError(bilgi["hata"])
    if d != "bitti":
        _sql("UPDATE isler SET durum=? WHERE id=?", ("isleniyor" if d == "isleniyor" else "kuyrukta", iid))
        return None
    dosyalar = []
    for n, u in enumerate(bilgi.get("cikti") or []):
        h = ws.indir(u, CIKTI / f"{iid}_{i}_{n}.mp4")
        dosyalar.append({"yol": f"/veri/ciktilar/{h.name}", "tip": "video/mp4", "url": u})
    if not dosyalar:
        raise RuntimeError("WaveSpeed sonuç döndürdü ama içinde video yok.")
    isaret.unlink(missing_ok=True)
    return dosyalar


YEREL_ISLEMLER = {}  # ad -> fonksiyon(iid, adim, ciktilar) -> dosyalar
YEREL_ISLEMLER["aci_topla"] = lambda iid, adim, ciktilar: _aci_topla(iid, adim, ciktilar)


def _takipci():
    while True:
        try:
            for r in _sql("SELECT * FROM isler WHERE durum IN ('kuyrukta','isleniyor')"):
                try:
                    _ilerle(r)
                    _AG_HATALARI.pop(r["id"], None)
                except (httpx.TransportError, ConnectionError, TimeoutError) as e:
                    # geçici ağ sorunu: hemen hata deme, 10 kez dene (~30 sn)
                    n = _AG_HATALARI[r["id"]] = _AG_HATALARI.get(r["id"], 0) + 1
                    print(f"[takip] {r['id']} ağ hatası ({n}/10): {e}")
                    if n >= 10:
                        _hata_yaz(r["id"], e)
                except Exception as e:  # model hatası, NSFW vb.
                    _hata_yaz(r["id"], e)
        except Exception:
            traceback.print_exc()
        time.sleep(1 if fk.SAHTE else 3)


@app.on_event("startup")
def _takipciyi_baslat():
    # yalnız sunucu ayağa kalkınca: bütün modüller (hikaye, donustur…) YEREL_ISLEMLER'e kaydolmuş olur.
    # Betikten `import sunucu` yapmak yarım işleri ellemez.
    threading.Thread(target=_takipci, daemon=True).start()

# --- Statik ---------------------------------------------------------------------
app.mount("/veri", StaticFiles(directory=VERI), name="veri")
app.mount("/arayuz", StaticFiles(directory=KOK / "arayuz"), name="arayuz")


@app.get("/")
def ana():
    return FileResponse(KOK / "arayuz" / "index.html")


# --- Aşama modülleri ---------------------------------------------------------------
import degistir  # noqa: E402
import yaratici  # noqa: E402
import duzenle  # noqa: E402
import youtube  # noqa: E402
import codex  # noqa: E402
import abonelik  # noqa: E402
import taslak  # noqa: E402
import ugc  # noqa: E402
import sahne_sohbet  # noqa: E402

app.include_router(degistir.router)
app.include_router(ugc.router)
app.include_router(taslak.router)
app.include_router(yaratici.router)
app.include_router(duzenle.router)
app.include_router(youtube.router)
app.include_router(codex.router)
app.include_router(abonelik.router)
import donustur  # noqa: E402
app.include_router(donustur.router)
app.include_router(sahne_sohbet.router)
import basit  # noqa: E402
app.include_router(basit.router)
import basit_b  # noqa: E402
app.include_router(basit_b.router)
import basit_c  # noqa: E402
app.include_router(basit_c.router)
import hikaye  # noqa: E402
app.include_router(hikaye.router)
import varlik  # noqa: E402
app.include_router(varlik.router)
import film  # noqa: E402
app.include_router(film.router)
import dizi  # noqa: E402
app.include_router(dizi.router)
import senaryo  # noqa: E402  (Stüdyo: PLAN_STUDYO.md)
app.include_router(senaryo.router)
import kapi  # noqa: E402
app.include_router(kapi.router)
import zincir  # noqa: E402
app.include_router(zincir.router)
