"""Alan düzenleme: seçili alan(lar) dışındaki her piksel kaynaktan aynen korunur.

Yöntem Banana Studio'dan (MIT) uyarlandı: modele alanlar yazıyla (yüzde koordinat) anlatılır, sonuç gelince
yalnızca seçim içindeki pikseller, içe doğru yumuşatılmış kenarla orijinalin üstüne yapıştırılır. Ek olarak modele
seçimi kırmızı çerçeveyle gösteren bir rehber kopya gönderilir; çerçeve seçimin DIŞINDA olduğundan izi birleştirmede atılır.
"""
import json

import numpy as np
from fastapi import APIRouter, HTTPException
from PIL import Image, ImageDraw
from pydantic import BaseModel

import sunucu as S
import yaratici as Y
import codex

router = APIRouter()
EN_FAZLA_YUMUSAMA = 8
KATMAN_SINIRI = 32

KORU = ("Change only what the user requested. Do not change anything else. Keep unaffected people, clothing, objects, "
        "labels and arrows intact, with the original framing, camera angle, lighting, saturation, contrast, texture and "
        "sharpness. Match any replacement to the existing scene. Do not restyle, retouch or enhance the whole image.")
YUZ_KORU = ("For every face not explicitly targeted by the requested edit, preserve the face already present in the SOURCE: "
            "exact facial proportions, expression, gaze, age, hair, skin tone and texture. Do not beautify, smooth, relight "
            "or reconstruct those faces.")


# --- Bölge doğrulama ve maske ----------------------------------------------------------
def bolge_dogrula(bolge):
    """bolge = {"katmanlar": [{"tur": "dikdortgen"|"maske", "x","y","w","h" (0-1), "noktalar": [[x,y],...]}]}"""
    katmanlar = (bolge or {}).get("katmanlar") or []
    if not katmanlar:
        return []
    if len(katmanlar) > KATMAN_SINIRI:
        raise HTTPException(400, f"En fazla {KATMAN_SINIRI} katman.")
    temiz = []
    for k in katmanlar:
        try:
            x, y, w, hh = (float(k[a]) for a in ("x", "y", "w", "h"))
        except (KeyError, TypeError, ValueError):
            raise HTTPException(400, "Geçersiz seçim katmanı.")
        x, y = max(0.0, min(1.0, x)), max(0.0, min(1.0, y))
        w, hh = max(0.0, min(1.0 - x, w)), max(0.0, min(1.0 - y, hh))
        if w * hh < 1e-6:
            continue
        t = {"tur": "maske" if k.get("tur") == "maske" else "dikdortgen", "x": x, "y": y, "w": w, "h": hh}
        if t["tur"] == "maske":
            n = [[max(0.0, min(1.0, float(p[0]))), max(0.0, min(1.0, float(p[1])))] for p in (k.get("noktalar") or [])[:512]]
            if len(n) < 3:
                continue
            t["noktalar"] = n
        temiz.append(t)
    return temiz


def maske_ve_sinir(katmanlar, W, H):
    """Seçim birleşimi (bool) + her pikselin yumuşatma böleni (katmanın kendi boyutundan)."""
    secim = np.zeros((H, W), bool)
    sinir = np.ones((H, W), np.float32)
    for k in katmanlar:
        m = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(m)
        if k["tur"] == "maske":
            d.polygon([(p[0] * W, p[1] * H) for p in k["noktalar"]], fill=255)
        else:
            d.rectangle([k["x"] * W, k["y"] * H, (k["x"] + k["w"]) * W - 1, (k["y"] + k["h"]) * H - 1], fill=255)
        a = np.asarray(m) > 127
        cap = min(EN_FAZLA_YUMUSAMA, int(min(k["w"] * W, k["h"] * H) // 12)) + 1
        sinir = np.where(a, np.maximum(sinir, cap), sinir)
        secim |= a
    return secim, sinir


def _asindir(secim, adim):
    """Seçim içindeki her pikselin seçim dışına (ve tuval kenarına) uzaklığı, en fazla `adim`."""
    mesafe = np.zeros(secim.shape, np.float32)
    simdiki = secim.copy()
    for n in range(1, adim + 1):
        mesafe[simdiki] = n
        p = np.pad(simdiki, 1, constant_values=False)
        simdiki = simdiki & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
        if not simdiki.any():
            break
    return mesafe


def birlestir(kaynak: Image.Image, cikti: Image.Image, katmanlar):
    """Seçim dışı = kaynak; seçim içi = çıktı (kenarda içe doğru yumuşak geçiş)."""
    W, H = kaynak.size
    secim, sinir = maske_ve_sinir(katmanlar, W, H)
    alfa = np.minimum(1.0, _asindir(secim, EN_FAZLA_YUMUSAMA + 1) / sinir)[..., None]
    k = np.asarray(kaynak.convert("RGB"), np.float32)
    c = np.asarray(cikti.convert("RGB").resize((W, H), Image.LANCZOS), np.float32)
    return Image.fromarray(np.clip(k * (1 - alfa) + c * alfa + 0.5, 0, 255).astype(np.uint8))


def rehber(kaynak: Image.Image, katmanlar):
    """Seçimin hemen DIŞINA kırmızı çerçeve çizilmiş kopya (modele hangi alanın düzenleneceğini gösterir)."""
    W, H = kaynak.size
    secim, _ = maske_ve_sinir(katmanlar, W, H)
    kalinlik = max(3, min(12, round(min(W, H) / 200)))
    katlar, genis = [], secim.copy()
    for _ in range(kalinlik + max(2, kalinlik // 2)):
        p = np.pad(genis, 1, constant_values=False)
        genis = genis | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
        katlar.append(genis.copy())
    kirmizi = katlar[kalinlik - 1] & ~secim
    beyaz = katlar[-1] & ~katlar[kalinlik - 1]   # kırmızının dışında beyaz kenar: kırmızı zeminde de görünsün
    r = np.asarray(kaynak.convert("RGB")).copy()
    r[beyaz] = (255, 255, 255)
    r[kirmizi] = (255, 0, 0)
    return Image.fromarray(r)


def alan_tarifi(katmanlar):
    yuzde = lambda v: f"{v * 100:.1f}%"
    satir = []
    for n, k in enumerate(katmanlar, 1):
        s = f"Area {n}: x={yuzde(k['x'])}, y={yuzde(k['y'])}, width={yuzde(k['w'])}, height={yuzde(k['h'])}."
        if k["tur"] == "maske":
            m = min(12, len(k["noktalar"]))
            orn = [k["noktalar"][i * len(k["noktalar"]) // m] for i in range(m)]
            s += " Object outline: " + ", ".join(f"({yuzde(p[0])},{yuzde(p[1])})" for p in orn) + "."
        satir.append(s)
    return ("EDIT AREAS\nEdit only the union of the following selected objects. Coordinates are percentages of SOURCE "
            "image width and height. Keep gaps, faces and everything outside these selections unchanged; preserve source "
            "alignment; do not move, scale or crop the scene.\n" + "\n".join(satir))


# --- Teklif ve yerel adım ----------------------------------------------------------------
class DuzenleIstek(BaseModel):
    kaynak: str                      # /veri/... görsel
    talimat: str
    bolge: dict | None = None        # yoksa bütün görsel düzenlenir
    model: str = "nano-banana-pro"
    adet: int = 1
    rehber: bool = True
    karakterler: list[str] = []
    referanslar: list[dict] = []     # [{"yol","rol","ad"}]


@router.post("/api/duzenle/teklif")
def duzenle_teklif(i: DuzenleIstek):
    i.karakterler = S.etiketli_karakterler(i.talimat, i.karakterler)
    yol = S._yerel_yol(i.kaynak)
    if not yol or not yol.exists():
        raise HTTPException(400, "Kaynak görsel bulunamadı.")
    if not i.talimat.strip():
        raise HTTPException(400, "Ne değişsin? Talimat yaz.")
    m = next((x for x in Y.GORSEL_MODELLERI if x["id"] == i.model), None)
    if not m or not m["duzenle"]:
        raise HTTPException(400, "Bu model düzenleme yapmıyor; başka model seç.")
    katmanlar = bolge_dogrula(i.bolge)
    kaynak = Image.open(yol)
    W, H = kaynak.size
    urller = [i.kaynak]
    satirlar = ["Image 1: SOURCE image to edit."]
    if katmanlar and i.rehber:
        r = rehber(kaynak, katmanlar)
        ad = f"{yol.stem}_rehber_{abs(hash(json.dumps(katmanlar))) % 10**8}.png"
        r.save(S.YUKLEME / ad)
        urller.append(f"/veri/yuklemeler/{ad}")
        satirlar.append(f"Image 2: a GUIDE copy of the SOURCE where the edit areas are outlined in red (with a thin white edge). The outline is a "
                        "guide, not content: do not draw it and leave no red marks. Generate the edited SOURCE, not the guide.")
    ref_url, ref_metni = Y.referanslar(i.karakterler, i.referanslar, bas=len(urller))
    if ref_url:
        urller += ref_url
        satirlar.append(ref_metni)
    prompt = "\n\n".join(x for x in [
        "LOCAL IMAGE EDIT\n" + "\n".join(satirlar) + "\nOther inputs are references only, not replacement compositions.",
        alan_tarifi(katmanlar) if katmanlar else "",
        "REQUESTED EDIT\n" + i.talimat.strip(),
        "SOURCE PRESERVATION\n" + KORU + "\n" + YUZ_KORU,
        f"Output the full edited image at the SOURCE size and aspect ratio ({W}x{H}).",
    ] if x)
    oran = _en_yakin_oran(W, H)
    if m.get("codex"):
        adimlar = [codex.adim(prompt, oran, urller, i.adet)]
    else:
        adimlar = [{"tur": "fal", "endpoint": m["duzenle"], "ad": "Düzenleme",
                    "girdi": {"prompt": prompt, "image_urls": urller, "num_images": max(1, min(i.adet, 4)),
                              "aspect_ratio": oran, "image_size": Y.ORAN_BOYUT.get(oran, "auto")}}]
    if katmanlar:
        adimlar.append({"tur": "yerel", "islem": "alan_birlestir", "ad": "Koruyucu birleştirme (ücretsiz)",
                        "kaynak": i.kaynak, "katmanlar": katmanlar})
    return S.zincir_teklif(f"Düzenle: {i.talimat.strip()[:50]}", adimlar,
                           {"duzenle": {"kaynak": i.kaynak, "bolge": {"katmanlar": katmanlar}, "talimat": i.talimat}})


def _en_yakin_oran(W, H):
    secenek = {"1:1": 1, "16:9": 16 / 9, "9:16": 9 / 16, "4:3": 4 / 3, "3:4": 3 / 4, "3:2": 1.5, "2:3": 2 / 3,
               "21:9": 21 / 9, "4:5": 0.8, "5:4": 1.25}
    r = W / H
    return min(secenek, key=lambda k: abs(secenek[k] - r))


def _alan_birlestir(iid, adim, ciktilar):
    kaynak = Image.open(S._yerel_yol(adim["kaynak"]))
    sonuc = []
    for n, d in enumerate(x for x in ciktilar[-1] if (x.get("tip") or "").startswith("image")):
        cikti = Image.open(S._yerel_yol(d["yol"]))
        uyari = None
        ko, co = kaynak.width / kaynak.height, cikti.width / cikti.height
        if abs(ko - co) / ko > 0.03:  # model farklı oranda döndürdü: ortadan kırp, sonra hizala
            if co > ko:
                yeni = int(cikti.height * ko)
                cikti = cikti.crop(((cikti.width - yeni) // 2, 0, (cikti.width + yeni) // 2, cikti.height))
            else:
                yeni = int(cikti.width / ko)
                cikti = cikti.crop((0, (cikti.height - yeni) // 2, cikti.width, (cikti.height + yeni) // 2))
            uyari = "Model farklı oranda görsel döndürdü; ortadan kırpılarak hizalandı."
        hedef = S.CIKTI / f"{iid}_duzen_{n}.png"
        birlestir(kaynak, cikti, adim["katmanlar"]).save(hedef)
        kayit = {"yol": f"/veri/ciktilar/{hedef.name}", "tip": "image/png", "ham": d["yol"]}
        if uyari:
            kayit["uyari"] = uyari
        sonuc.append(kayit)
    if not sonuc:
        raise RuntimeError("Düzenleme modeli görsel döndürmedi.")
    return sonuc


S.YEREL_ISLEMLER["alan_birlestir"] = _alan_birlestir
