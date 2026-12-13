"""3D Taslak sohbeti: kullanıcı yan panelde Claude/Codex (abonelik) ile konuşarak kil sahneyi kurdurur.

Model JSON "işlemler" döndürür; burada SIKI doğrulanır (bilinmeyen tür/ad atlanır, sayılar kırpılır, nesneler
zemine/üstündeki yüzeye oturtulur, iç içe giren nesneler en yakın boş yere kaydırılır) ve istemciye normalize
edilmiş işlemler gider. İstemci bunları uygular; her mesaj tek adımda geri alınabilir.

KOORDİNAT SÖZLEŞMESİ (taslak.js ile aynı): metre, y yukarı, zemin y=0. +x sağ, +z varsayılan kameraya doğru.
Her nesnenin orijini taban izdüşümünün merkezidir. yon_derece = dikey eksen etrafında dönüş: 0 → ön yüz +z'ye
(kameraya) bakar, 90 → +x (sağ), 180 → -z, -90 → -x. Three.js'te rotation.y = radyan(yon_derece).
"""
import base64
import json
import math
import pathlib
import re
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import abonelik as A
import fal_katman as fk
import sunucu as S
from ayikla import json_nesne

router = APIRouter()
KOK = pathlib.Path(__file__).resolve().parent
SABLON_DOSYA = KOK / "sahne_sablonlari.json"
SINIR = 30.0
POZLAR = ["ayakta", "oturuyor", "el_salliyor", "kosuyor", "telefon", "oturuyor_telefon", "telefonla_konusuyor", "comelmis",
          "isaret_ediyor", "eller_havada", "itiyor"]
DEVRIKLER = ["on", "arka", "sol", "sag"]
ROLLER = ["kimlik", "nesne", "stil", "sahne"]
ORANLAR = ["9:16", "16:9", "1:1"]

# tur: (Türkçe ad, İngilizce ad, varsayılan boyut [genişlik x, yükseklik y, derinlik z], taban y, sınıf, boyutlu?, not)
# sınıf: insan | mobilya | oturak | yuzey | yapi | duz | kucuk | arac | hayvan | bitki | genel
TURLER = {
    "insan": ("İnsan", "person mannequin", [0.6, 1.8, 0.35], 0, "insan", False, "mannequin; face (nose) and feet point to the front; poses below"),
    "kutu": ("Kutu", "box", [1, 1, 1], 0, "genel", True, "generic box, set boyut freely; may float with konum [x,y,z]"),
    "silindir": ("Silindir", "cylinder", [1, 1, 1], 0, "genel", True, "vertical cylinder, boyut [diameter_x, height, diameter_z]"),
    "kure": ("Küre", "sphere", [1, 1, 1], 0, "genel", True, "ellipsoid, boyut [x, y, z]"),
    "araba": ("Araba", "car", [1.95, 1.45, 4.2], 0, "arac", False, "front (headlights) at +z"),
    "duvar": ("Duvar", "wall", [4, 2.6, 0.2], 0, "yapi", True, "wall panel; length along x at yon 0; walls may touch each other"),
    "masa": ("Masa", "table", [1.4, 0.78, 0.8], 0, "yuzey", True, "table, top at boyut[1]"),
    "agac": ("Ağaç", "tree", [1.8, 3.7, 1.8], 0, "bitki", False, "tree; scale 0.4 = potted plant"),
    "sandalye": ("Sandalye", "chair", [0.45, 0.9, 0.45], 0, "oturak", False, "seat height 0.45, backrest at -z, sitter faces +z"),
    "kanepe": ("Kanepe", "sofa", [2.0, 0.85, 0.85], 0, "oturak", False, "sofa, backrest at -z, seat height 0.45"),
    "kapi": ("Kapı", "door", [1.0, 2.1, 0.12], 0, "yapi", False, "door with frame; put it at a wall's position and yon"),
    "pencere": ("Pencere", "window", [1.3, 2.1, 0.22], 0.9, "yapi", False, "window from y 0.9 to 2.1; put it in a wall (same z and yon)"),
    "yol": ("Yol", "road", [6, 0.02, 20], 0, "duz", True, "flat asphalt road strip with center line, length along z"),
    "kaldirim": ("Kaldırım", "sidewalk", [3, 0.12, 20], 0, "duz", True, "flat sidewalk slab; people/objects on it stand on top"),
    "bina": ("Bina", "building", [8, 10, 8], 0, "yapi", True, "building block, facade with windows and door at +z"),
    "lamba": ("Sokak lambası", "street lamp", [0.4, 4.2, 0.4], 0, "mobilya", False, "street lamp, arm reaches 0.8 m toward +z"),
    "kopek": ("Köpek", "dog", [0.28, 0.65, 0.9], 0, "hayvan", False, "dog, head at +z"),
    "kedi": ("Kedi", "cat", [0.15, 0.38, 0.47], 0, "hayvan", False, "cat, head at +z"),
    "tezgah": ("Tezgah", "counter", [2.0, 0.95, 0.6], 0, "yuzey", True, "kitchen/bar counter, top at boyut[1]; serving side +z"),
    "yatak": ("Yatak", "bed", [1.6, 1.0, 2.1], 0, "oturak", False, "bed, headboard at -z, mattress top 0.55"),
    "bisiklet": ("Bisiklet", "bicycle", [0.5, 1.05, 1.75], 0, "arac", False, "bicycle, front wheel at +z"),
    "merdiven": ("Merdiven", "staircase", [1.0, 1.8, 2.4], 0, "yapi", False, "solid stairs rising toward -z, top 1.8 m"),
    "telefon": ("Telefon", "smartphone", [0.075, 0.01, 0.15], 0, "kucuk", False, "phone lying flat (for a phone in hand use poz telefon)"),
    "fincan": ("Fincan", "coffee cup", [0.12, 0.1, 0.09], 0, "kucuk", False, "cup"),
    "laptop": ("Laptop", "laptop", [0.34, 0.24, 0.26], 0, "kucuk", False, "open laptop, screen at -z (user sits at +z)"),
    "kitap": ("Kitap", "book", [0.16, 0.03, 0.24], 0, "kucuk", False, "book lying flat"),
    "sise": ("Şişe", "bottle", [0.08, 0.3, 0.08], 0, "kucuk", False, "bottle"),
}
CANLI = {"insan", "kopek", "kedi", "araba", "bisiklet"}   # hareket edince yüzü gidiş yönüne döner


def _sayi(v, alt, ust, vars=0.0):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return vars
    if math.isnan(x) or math.isinf(x):
        return vars
    return max(alt, min(ust, x))


def _yuvarla(x, n=3):
    return round(float(x), n)


def _aci(d):
    d = (float(d) + 180) % 360 - 180
    return _yuvarla(d, 1)


# ---------- sahne modeli (sunucu tarafı kopya) ----------
def _yaw_q(q):
    """Kuaterniyon [x,y,z,w] → dikey eksen etrafındaki açı (derece): ileri vektörün (0,0,1) yatay yönü."""
    x, y, z, w = (list(q) + [0, 0, 0, 1])[:4]
    fx = 2 * (x * z + w * y)
    fz = 1 - 2 * (x * x + y * y)
    return math.degrees(math.atan2(fx, fz))


def _q_yaw(d):
    r = math.radians(d) / 2
    return [0, _yuvarla(math.sin(r), 6), 0, _yuvarla(math.cos(r), 6)]


class Nesne:
    def __init__(self, tur, ad, p, yon=0.0, s=None, boyut=None, poz=None, B=None, yuru=False, referans=None, ekran=None, devrik=None):
        self.tur, self.ad, self.p, self.yon = tur, ad, [float(v) for v in p], float(yon)
        self.devrik = devrik if devrik in DEVRIKLER else None
        self.s = [float(v) for v in (s or [1, 1, 1])]
        self.boyut, self.poz, self.B, self.yuru, self.referans, self.ekran = boyut, poz, B, yuru, referans, ekran

    @property
    def bilgi(self):
        return TURLER[self.tur]

    @property
    def sinif(self):
        return self.bilgi[4]

    def olcu(self):
        b = self.boyut or self.bilgi[2]
        if self.tur == "insan" and str(self.poz or "").startswith("oturuyor"):
            b = [0.6, 1.35, 0.35]          # oturan kişi: kafa 1.35 m'de (araba tavanı, raf altı)
        elif self.tur == "insan" and self.poz == "comelmis":
            b = [0.6, 1.0, 0.6]
        if self.devrik in ("on", "arka"):
            b = [b[0], b[2], b[1]]         # yükseklik ↔ derinlik
        elif self.devrik in ("sol", "sag"):
            b = [b[1], b[0], b[2]]         # yükseklik ↔ genişlik
        return [b[0] * self.s[0], b[1] * self.s[1], b[2] * self.s[2]]

    def kutu(self, p=None):
        """Eksene hizalı kutu: (xmin, xmax, ymin, ymax, zmin, zmax)."""
        p = p or self.p
        g, y, d = self.olcu()
        r = math.radians(self.yon)
        ex = abs(math.cos(r)) * g / 2 + abs(math.sin(r)) * d / 2
        ez = abs(math.sin(r)) * g / 2 + abs(math.cos(r)) * d / 2
        y0 = p[1] + self.bilgi[3] * self.s[1]
        return (p[0] - ex, p[0] + ex, y0, p[1] + y, p[2] - ez, p[2] + ez)

    def ust(self):
        return self.p[1] + self.olcu()[1]

    def icerir(self, x, z):
        k = self.kutu()
        return k[0] <= x <= k[1] and k[4] <= z <= k[5]


def _oturan(n):
    return n.tur == "insan" and str(n.poz or "").startswith("oturuyor")


def _muaf(a, b):
    """Bu iki nesne iç içe girebilir mi? (yer kaplaması, küçük eşya, duvara gömülü kapı, sandalyedeki kişi…)"""
    for x, y in ((a, b), (b, a)):
        if x.sinif in ("duz", "kucuk"):
            return True
        if x.tur == "duvar" and y.tur in ("duvar", "kapi", "pencere"):
            return True
        if _oturan(x) and (y.sinif in ("oturak", "yuzey") or y.tur == "araba"):
            return True
    return False


def _kesisir(k1, k2, pay=0.02):
    return (k1[0] < k2[1] - pay and k2[0] < k1[1] - pay and k1[2] < k2[3] - pay and k2[2] < k1[3] - pay
            and k1[4] < k2[5] - pay and k2[4] < k1[5] - pay)


def _carpan(n, digerleri, p=None):
    k = n.kutu(p)
    for o in digerleri:
        if o is not n and not _muaf(n, o) and _kesisir(k, o.kutu()):
            return o
    return None


def _destek_y(n, x, z, digerleri, istenen_y=None):
    """Nesnenin oturacağı yükseklik: altındaki yüzeyin üstü (küçük eşya → masa/tezgah üstü; herkes → yol/kaldırım üstü)."""
    en = 0.0
    for o in digerleri:
        if o is n or not o.icerir(x, z):
            continue
        if o.sinif == "duz":
            en = max(en, o.ust())
        elif (n.sinif == "kucuk" or (istenen_y is not None and istenen_y > 0.05)) and o.sinif not in ("insan", "kucuk") \
                and o.ust() <= (istenen_y + 0.4 if istenen_y is not None else 2.0):
            en = max(en, o.ust())
    if n.sinif == "genel" and istenen_y is not None and istenen_y > en + 0.05:
        return min(istenen_y, 20.0)       # genel kutu/küre havada durabilir (tabela, tavan, raf)
    return en


def _bosa_kaydir(n, digerleri):
    """Çakışıyorsa en yakın boş yere kaydırır; kaydırma mesafesini döndürür."""
    if not _carpan(n, digerleri):
        return 0.0
    x0, z0 = n.p[0], n.p[2]
    for halka in range(1, 41):
        r = halka * 0.2
        adim = max(8, int(2 * math.pi * r / 0.2))
        for i in range(adim):
            a = 2 * math.pi * i / adim
            x, z = x0 + r * math.cos(a), z0 + r * math.sin(a)
            if abs(x) > SINIR or abs(z) > SINIR:
                continue
            p = [x, n.p[1], z]
            if not _carpan(n, digerleri, p):
                n.p = [_yuvarla(x), n.p[1], _yuvarla(z)]
                return r
    return 0.0


def sahne_oku(sahne):
    """İstemcinin sahneJson() çıktısını sunucu nesnelerine çevirir (eski taslaklar dahil)."""
    nesneler = []
    for n in (sahne or {}).get("nesneler") or []:
        tur = n.get("tur")
        if tur not in TURLER:
            continue
        Ad = n.get("A") or {"p": [0, 0, 0], "q": [0, 0, 0, 1], "s": [1, 1, 1]}
        nesneler.append(Nesne(tur, str(n.get("ad") or TURLER[tur][0]), Ad.get("p") or [0, 0, 0], _yaw_q(Ad.get("q") or [0, 0, 0, 1]),
                              Ad.get("s"), n.get("boyut"), n.get("poz"), n.get("B"), bool(n.get("yuru")), n.get("referans"),
                              n.get("ekran"), n.get("devrik")))
    return nesneler


def _bul(ad, nesneler):
    if not isinstance(ad, str) or not ad.strip():
        return None
    a = ad.strip().casefold()
    for n in nesneler:
        if n.ad.casefold() == a:
            return n
    adaylar = [n for n in nesneler if n.ad.casefold().startswith(a) or a in n.ad.casefold()]
    return adaylar[0] if len(adaylar) == 1 else None


def _benzersiz(ad, nesneler):
    ad = re.sub(r"\s+", " ", str(ad or "").strip())[:40]
    if not ad:
        ad = "Nesne"
    if not _bul_tam(ad, nesneler):
        return ad
    taban = re.sub(r"\s*\d+$", "", ad) or ad
    for i in range(2, 200):
        if not _bul_tam(f"{taban} {i}", nesneler):
            return f"{taban} {i}"
    return ad + " " + uuid.uuid4().hex[:4]


def _bul_tam(ad, nesneler):
    return next((n for n in nesneler if n.ad.casefold() == ad.casefold()), None)


def _konum(v):
    """[x,z] veya [x,y,z] → (x, y|None, z), ±SINIR içinde."""
    if not isinstance(v, (list, tuple)) or len(v) not in (2, 3):
        return None
    if len(v) == 2:
        x, z, y = v[0], v[1], None
    else:
        x, y, z = v
        y = _sayi(y, 0, 20)
    return _sayi(x, -SINIR, SINIR), y, _sayi(z, -SINIR, SINIR)


def _olcek(v):
    if isinstance(v, (list, tuple)) and len(v) == 3:
        return [_sayi(x, 0.1, 10, 1) for x in v]
    s = _sayi(v, 0.1, 10, 1)
    return [s, s, s]


def _boyut(v, tur):
    if not TURLER[tur][5] or not isinstance(v, (list, tuple)) or len(v) != 3:
        return None
    return [_yuvarla(_sayi(x, 0.02, 60, 1)) for x in v]


def _bakis_yonu(n, hedef):
    dx, dz = hedef.p[0] - n.p[0], hedef.p[2] - n.p[2]
    if abs(dx) < 1e-6 and abs(dz) < 1e-6:
        return n.yon
    return math.degrees(math.atan2(dx, dz))


def _karakter_bul(deger):
    if not deger:
        return None
    d = str(deger).strip().lstrip("@")
    for k in S.karakterler():
        if k["id"] == d or S.etiket_adi(k["ad"]).casefold() == S.etiket_adi(d).casefold():
            return k
    return None


def _sablonlar():
    try:
        return json.loads(SABLON_DOSYA.read_text())
    except Exception:
        return {}


def _normalize_islem(x):
    """{"ekle": {...}} gibi kısaltılmış biçimi {"islem": "ekle", ...} biçimine çevirir."""
    if not isinstance(x, dict):
        return None
    if "islem" in x:
        return x
    if len(x) == 1:
        k, v = next(iter(x.items()))
        if isinstance(v, dict):
            return {"islem": k, **v}
    for k in ("op", "action", "type"):
        if x.get(k) in ISLEMLER:
            return {**x, "islem": x[k]}
    return None


def _nesne_cikti(n):
    return {"tur": n.tur, "ad": n.ad, "p": [_yuvarla(v) for v in n.p], "yon": _aci(n.yon),
            "s": [_yuvarla(v) for v in n.s], "boyut": n.boyut, "poz": n.poz, "devrik": n.devrik}


def uygula(sahne, islemler):
    """İşlemleri doğrular, sahnenin sunucu kopyasında uygular. Dönüş: (normalize işlemler, notlar, son durum)."""
    nesneler = sahne_oku(sahne)
    durum = {"sure": (sahne or {}).get("sure", 5), "oran": (sahne or {}).get("oran", "9:16"), "dokunulan": {}, "ref": {}}
    cikti, notlar = [], []
    kuyruk = list(islemler or [])[:200]
    i = 0
    while i < len(kuyruk):
        ham = kuyruk[i]
        i += 1
        x = _normalize_islem(ham)
        if not x or x.get("islem") not in ISLEMLER:
            notlar.append(f"Anlaşılmayan işlem atlandı: {json.dumps(ham, ensure_ascii=False)[:80]}")
            continue
        try:
            sonuc = ISLEMLER[x["islem"]](x, nesneler, durum, notlar)
        except (TypeError, ValueError, KeyError, IndexError) as e:
            notlar.append(f"'{x['islem']}' işlemi okunamadı, atlandı ({e.__class__.__name__}).")
            continue
        if isinstance(sonuc, dict) and "_genislet" in sonuc:      # şablon: temizle + ekle… işlemleri
            kuyruk[i:i] = sonuc["_genislet"]
            if sonuc.get("cikti"):
                cikti.append(sonuc["cikti"])
            continue
        if isinstance(sonuc, list):
            cikti += sonuc
        elif sonuc:
            cikti.append(sonuc)
    _cakismalari_coz(nesneler, durum, cikti, notlar)
    return cikti, notlar, nesneler


def _cakismalari_coz(nesneler, durum, cikti, notlar):
    """Çakışmalar EN SONDA çözülür: model bir grubu (masa + sandalyeler + kişiler) sırayla taşırken ara adımda
    oluşan geçici çakışma kimseyi yerinden oynatmasın."""
    for n, iy in reversed(list(durum["dokunulan"].values())):     # en son yerleştirilen yer değiştirsin
        if n not in nesneler:
            continue
        once = [_yuvarla(v) for v in n.p]
        eski, eski_kutu = list(n.p), n.kutu()
        n.p[1] = _destek_y(n, n.p[0], n.p[2], nesneler, iy)
        kayma = _bosa_kaydir(n, nesneler)
        if kayma:
            n.p[1] = _destek_y(n, n.p[0], n.p[2], nesneler, iy)
            notlar.append(f"'{n.ad}' başka bir nesneyle iç içe geçiyordu, {kayma:.1f} m kaydırıldı.")
        yeni = [_yuvarla(v) for v in n.p]
        if yeni != once:
            ref = durum["ref"].get(id(n))
            if ref is not None and "p" in ref:
                ref["p"] = yeni
            else:
                cikti.append({"islem": "tasi", "ad": n.ad, "p": yeni})
            _ustundekiler(n, eski, eski_kutu, nesneler, cikti, haric=set(durum["dokunulan"]))
    for n, iy in durum["dokunulan"].values():           # kaydırmalardan sonra küçük eşyaların yüzeyi yeniden bulunur
        if n in nesneler and n.sinif == "kucuk":
            y = _yuvarla(_destek_y(n, n.p[0], n.p[2], nesneler, iy))
            if y != _yuvarla(n.p[1]):
                n.p[1] = y
                ref = durum["ref"].get(id(n))
                if ref is not None and "p" in ref:
                    ref["p"] = [_yuvarla(v) for v in n.p]
                else:
                    cikti.append({"islem": "tasi", "ad": n.ad, "p": [_yuvarla(v) for v in n.p]})


def _i_ekle(x, nesneler, durum, notlar):
    tur = str(x.get("tur") or "").strip().lower()
    if tur not in TURLER:
        notlar.append(f"Bilinmeyen nesne türü '{tur}' atlandı.")
        return None
    k = _konum(x.get("konum") if x.get("konum") is not None else [0, 0])
    if not k:
        notlar.append(f"'{x.get('ad') or tur}': konum okunamadı, atlandı.")
        return None
    poz = x.get("poz") if tur == "insan" and x.get("poz") in POZLAR else None
    n = Nesne(tur, _benzersiz(x.get("ad") or TURLER[tur][0], nesneler), [k[0], 0, k[2]], 0, _olcek(x.get("olcek", 1)),
              _boyut(x.get("boyut"), tur), poz)
    hedef = _bul(x.get("bak"), nesneler) if x.get("bak") else None
    n.yon = _bakis_yonu(n, hedef) if hedef else _sayi(x.get("yon_derece", 0), -720, 720)
    nesneler.append(n)
    _yerlestir(n, nesneler, durum, k[1])
    return _kaydet_ref(durum, n, {"islem": "ekle", **_nesne_cikti(n)})


def _kaydet_ref(durum, n, c):
    durum["ref"][id(n)] = c
    return c


def _hedef(x, nesneler, notlar):
    n = _bul(x.get("ad"), nesneler)
    if not n:
        notlar.append(f"'{x.get('ad')}' adlı nesne yok, '{x.get('islem')}' atlandı.")
    return n


def _yerlestir(n, nesneler, durum, istenen_y=None):
    """Zemine/yüzeye oturtur; çakışma çözümü toplu işlemin sonunda (_cakismalari_coz)."""
    n.p[1] = _destek_y(n, n.p[0], n.p[2], nesneler, istenen_y)
    durum["dokunulan"].pop(id(n), None)
    durum["dokunulan"][id(n)] = (n, istenen_y)


def _i_tasi(x, nesneler, durum, notlar):
    n = _hedef(x, nesneler, notlar)
    if not n:
        return None
    eski = list(n.p)
    eski_kutu = n.kutu()
    if x.get("konum") is not None:
        k = _konum(x["konum"])
        if not k:
            notlar.append(f"'{n.ad}': konum okunamadı.")
            return None
        n.p = [k[0], n.p[1], k[2]]
        iy = k[1]
    elif isinstance(x.get("kaydir"), (list, tuple)) and len(x["kaydir"]) == 2:
        n.p = [_sayi(n.p[0] + _sayi(x["kaydir"][0], -60, 60), -SINIR, SINIR), n.p[1],
               _sayi(n.p[2] + _sayi(x["kaydir"][1], -60, 60), -SINIR, SINIR)]
        iy = n.p[1] if n.sinif == "genel" and n.p[1] > 0.05 else None
    else:
        notlar.append(f"'{n.ad}': taşıma için konum ya da kaydir gerekli.")
        return None
    _yerlestir(n, nesneler, durum, iy)
    cikti = [_kaydet_ref(durum, n, {"islem": "tasi", "ad": n.ad, "p": [_yuvarla(v) for v in n.p]})]
    _ustundekiler(n, eski, eski_kutu, nesneler, cikti)
    return cikti


def _ustundekiler(n, eski, eski_kutu, nesneler, cikti, haric=()):
    """Masa/tezgah taşınınca ÜSTÜNDEKİ küçük eşyalar da birlikte gelsin."""
    if n.sinif in ("kucuk", "duz", "insan"):
        return
    dx, dz = n.p[0] - eski[0], n.p[2] - eski[2]
    eski_ust = eski[1] + n.olcu()[1]
    for o in nesneler:
        if o is not n and id(o) not in haric and o.sinif == "kucuk" and abs(o.p[1] - eski_ust) < 0.05 and eski_kutu[0] <= o.p[0] <= eski_kutu[1] \
                and eski_kutu[4] <= o.p[2] <= eski_kutu[5]:
            o.p = [o.p[0] + dx, n.p[1] + n.olcu()[1], o.p[2] + dz]
            cikti.append({"islem": "tasi", "ad": o.ad, "p": [_yuvarla(v) for v in o.p]})


def _i_dondur(x, nesneler, durum, notlar):
    n = _hedef(x, nesneler, notlar)
    if not n:
        return None
    hedef = _bul(x.get("bak"), nesneler) if x.get("bak") else None
    n.yon = _bakis_yonu(n, hedef) if hedef else _sayi(x.get("yon_derece", n.yon), -720, 720, n.yon)
    _yerlestir(n, nesneler, durum, n.p[1] if n.sinif == "genel" else None)
    return _kaydet_ref(durum, n, {"islem": "dondur", "ad": n.ad, "yon": _aci(n.yon), "p": [_yuvarla(v) for v in n.p]})


def _i_olcekle(x, nesneler, durum, notlar):
    n = _hedef(x, nesneler, notlar)
    if not n:
        return None
    if x.get("boyut") is not None and TURLER[n.tur][5]:
        n.boyut = _boyut(x["boyut"], n.tur)
    if x.get("olcek") is not None:
        n.s = _olcek(x["olcek"])
    _yerlestir(n, nesneler, durum, n.p[1] if n.sinif == "genel" else None)
    return _kaydet_ref(durum, n, {"islem": "olcekle", "ad": n.ad, "s": [_yuvarla(v) for v in n.s], "boyut": n.boyut,
                                  "p": [_yuvarla(v) for v in n.p]})


def _i_sil(x, nesneler, durum, notlar):
    n = _hedef(x, nesneler, notlar)
    if not n:
        return None
    nesneler.remove(n)
    return {"islem": "sil", "ad": n.ad}


def _i_poz(x, nesneler, durum, notlar):
    n = _hedef(x, nesneler, notlar)
    if not n:
        return None
    if n.tur != "insan" or x.get("poz") not in POZLAR:
        notlar.append(f"'{n.ad}' için poz '{x.get('poz')}' uygulanamadı (yalnız mankenler; {', '.join(POZLAR)}).")
        return None
    n.poz = x["poz"]
    return {"islem": "poz", "ad": n.ad, "poz": n.poz}


def _i_devir(x, nesneler, durum, notlar):
    n = _hedef(x, nesneler, notlar)
    if not n:
        return None
    d = x.get("devrik") or None
    if n.tur == "insan" or (d is not None and d not in DEVRIKLER):
        notlar.append(f"'{n.ad}' devrilemedi (yalnız eşyalar; {', '.join(DEVRIKLER)} ya da null).")
        return None
    n.devrik = d
    return {"islem": "devir", "ad": n.ad, "devrik": d}


def _i_hareket(x, nesneler, durum, notlar):
    n = _hedef(x, nesneler, notlar)
    if not n:
        return None
    if x.get("hedef") is None:
        n.B = None
        return {"islem": "hareket", "ad": n.ad, "B": None, "yuru": False}
    k = _konum(x["hedef"])
    if not k:
        notlar.append(f"'{n.ad}': hareket hedefi okunamadı.")
        return None
    dx, dz = k[0] - n.p[0], k[2] - n.p[2]
    yon = n.yon
    c = {"islem": "hareket", "ad": n.ad}
    if x.get("yon_derece") is not None:
        yon = _sayi(x["yon_derece"], -720, 720, n.yon)
    elif n.tur in CANLI and math.hypot(dx, dz) > 0.2:
        yon = math.degrees(math.atan2(dx, dz))
        n.yon = yon
        c["yonA"] = _aci(yon)                              # yürüyen kişi gittiği yöne baksın
    n.B = {"p": [k[0], n.p[1], k[2]], "yon": yon}
    n.yuru = bool(x.get("yuru", n.tur == "insan"))
    c.update({"B": {"p": [_yuvarla(v) for v in n.B["p"]], "yon": _aci(yon)}, "yuru": n.yuru})
    return c


def _kam(v):
    if not isinstance(v, dict):
        return None
    k = v.get("konum")
    b = v.get("bakis")
    if not (isinstance(k, (list, tuple)) and len(k) == 3 and isinstance(b, (list, tuple)) and len(b) == 3):
        return None
    p = [_sayi(k[0], -40, 40), _sayi(k[1], 0.1, 40, 1.6), _sayi(k[2], -40, 40)]
    t = [_sayi(b[0], -40, 40), _sayi(b[1], 0, 40), _sayi(b[2], -40, 40)]
    if math.dist(p, t) < 0.2:
        t[2] = p[2] - 1
    mm = _sayi(v.get("mm", 35), 12, 200, 35)
    fov = math.degrees(2 * math.atan(12 / mm))
    return {"p": [_yuvarla(a) for a in p], "t": [_yuvarla(a) for a in t], "fov": _yuvarla(fov, 2)}


def _i_kamera(x, nesneler, durum, notlar):
    a = _kam(x.get("A"))
    if not a:
        notlar.append("Kamera A için konum ve bakis [x,y,z] gerekli; kamera değişmedi.")
        return None
    b = _kam(x.get("B")) if x.get("B") else None
    return {"islem": "kamera", "A": a, "B": b}


def _i_sure(x, nesneler, durum, notlar):
    durum["sure"] = _yuvarla(round(_sayi(x.get("sn"), 1, 15, 5) * 2) / 2, 1)
    return {"islem": "sure", "sn": durum["sure"]}


def _i_oran(x, nesneler, durum, notlar):
    o = str(x.get("deger") or x.get("oran") or "")
    if o not in ORANLAR:
        notlar.append(f"Oran '{o}' geçersiz ({', '.join(ORANLAR)}).")
        return None
    durum["oran"] = o
    return {"islem": "oran", "deger": o}


def _i_temizle(x, nesneler, durum, notlar):
    nesneler.clear()
    return {"islem": "temizle"}


def _i_sablon(x, nesneler, durum, notlar):
    sb = _sablonlar()
    ad = str(x.get("ad") or "").strip().lower()
    if ad not in sb:
        notlar.append(f"'{ad}' adlı şablon yok ({', '.join(sb)}).")
        return None
    s = sb[ad]
    ek = [{"islem": "temizle"}] + [{"islem": "ekle", **n} for n in s["nesneler"]]
    if s.get("kamera"):
        ek.append({"islem": "kamera", **s["kamera"]})
    if s.get("oran"):
        ek.append({"islem": "oran", "deger": s["oran"]})
    return {"_genislet": ek}


def _i_referans(x, nesneler, durum, notlar):
    n = _hedef(x, nesneler, notlar)
    if not n:
        return None
    if not x.get("karakter") and not x.get("gorsel"):
        n.referans = None
        return {"islem": "referans", "ad": n.ad, "referans": None}
    if x.get("karakter"):
        k = _karakter_bul(x["karakter"])
        if not k:
            notlar.append(f"'{x['karakter']}' adlı karakter yok; referans atanmadı.")
            return None
        if not k.get("gorseller"):
            notlar.append(f"'{k['ad']}' karakterinin fotoğrafı yok; referans atanmadı.")
            return None
        rol = x.get("rol") if x.get("rol") in ROLLER else "kimlik"
        n.referans = {"karakter": k["id"], "ad": k["ad"], "gorsel": k["gorseller"][0], "rol": rol}
    else:
        g = str(x["gorsel"])
        yol = S._yerel_yol(g)
        if not yol or not yol.exists():
            notlar.append(f"Görsel bulunamadı: {g[:60]}; referans atanmadı.")
            return None
        rol = x.get("rol") if x.get("rol") in ROLLER else "nesne"
        n.referans = {"gorsel": g, "rol": rol}
    return {"islem": "referans", "ad": n.ad, "referans": n.referans}


ISLEMLER = {"ekle": _i_ekle, "tasi": _i_tasi, "dondur": _i_dondur, "olcekle": _i_olcekle, "sil": _i_sil,
            "poz": _i_poz, "devir": _i_devir, "hareket": _i_hareket, "kamera": _i_kamera, "sure": _i_sure, "oran": _i_oran,
            "temizle": _i_temizle, "sablon": _i_sablon, "referans": _i_referans}


# ---------- sistem istemi ----------
def sahne_metni(sahne):
    s = sahne or {}
    nesneler = sahne_oku(s)
    satir = [f"CURRENT SCENE (aspect {s.get('oran', '9:16')}, duration {s.get('sure', 5)} s, {len(nesneler)} objects)"]
    kam = s.get("kamera") or {}
    for m in ("A", "B"):
        k = kam.get(m)
        if k and k.get("p"):
            mm = 12 / math.tan(math.radians(k.get("fov", 40)) / 2)
            satir.append(f"camera {m}: konum {[round(v, 2) for v in k['p']]}, bakis {[round(v, 2) for v in k['t']]}, {mm:.0f} mm")
    if not kam.get("A"):
        satir.append("camera A: not set (editor default)")
    for n in nesneler:
        k = n.kutu()
        ek = []
        if n.boyut:
            ek.append(f"boyut {n.boyut}")
        if n.s != [1, 1, 1]:
            ek.append(f"olcek {[round(v, 2) for v in n.s]}")
        if n.poz:
            ek.append(f"poz {n.poz}")
        if n.devrik:
            ek.append(f"tipped over ({n.devrik})")
        if n.B:
            ek.append(f"moves to {[round(v, 2) for v in n.B['p']]}" + (" walking" if n.yuru else ""))
        if n.referans:
            ek.append("reference: " + (f"@{S.etiket_adi(n.referans.get('ad', ''))}" if n.referans.get("karakter")
                                        else f"image ({n.referans.get('rol')})"))
        satir.append(f'- "{n.ad}" {n.tur} at [{n.p[0]:.2f}, {n.p[1]:.2f}, {n.p[2]:.2f}] yon {_aci(n.yon):g}; '
                     f"footprint x[{k[0]:.2f},{k[1]:.2f}] z[{k[4]:.2f},{k[5]:.2f}], top {k[3]:.2f} m"
                     + ("; " + "; ".join(ek) if ek else ""))
    if not nesneler:
        satir.append("(empty)")
    return "\n".join(satir)


def sistem_istemi(sahne):
    turler = "\n".join(f"- {t}: {v[1]}, {v[2]} m" + (" (boyut adjustable)" if v[5] else "") + f" — {v[6]}"
                       for t, v in TURLER.items())
    sablonlar = "\n".join(
        f"- {k} ({v.get('baslik', k)}): " + "; ".join(
            f"{n['ad']}={n['tur']}@{n['konum']}" + (f" yon {n['yon_derece']}" if n.get("yon_derece") else "") +
            (f" {n['poz']}" if n.get("poz") else "") for n in v.get("nesneler", []))
        for k, v in _sablonlar().items())
    try:
        kisiler = ", ".join("@" + S.etiket_adi(k["ad"]) for k in S.karakterler()) or "(none)"
    except Exception:
        kisiler = "(none)"
    return f"""You are the set builder of a 3D "clay" previs editor. A Turkish user describes a scene; you build or edit it by returning JSON operations. The grey clay layout is later turned into a real photo (keyframe) and a video, so it must be physically plausible and readable from the camera.

COORDINATES (meters)
- y is up; the floor is y=0. +x = right, -x = left as seen from the default camera; +z = toward the default camera, -z = away (background). Default camera is near [0, 1.6, 7] looking toward -z.
- konum: [x, z] (preferred). y is computed: objects stand on the floor, on a road/sidewalk, and small props (telefon, fincan, laptop, kitap, sise) sit on the table/counter under them. Use [x, y, z] only for floating generic kutu/silindir/kure (sign, shelf, ceiling).
- yon_derece: rotation around the vertical axis. 0 = the object's FRONT faces +z (toward the default camera), 90 = faces +x (right), 180 = faces -z (away), -90 = faces -x (left). Fronts: a person's face/feet, a car's headlights, the open side of a chair/sofa/bed, an animal's head. Instead of yon_derece you may give "bak": "<object name>" to turn it to face another object.
- An object's origin is the center of its floor footprint. Sizes below are [width x, height y, depth z] at yon 0 and olcek 1; at yon 90/-90 width and depth swap.
- Stay within ±30 m. A room is typically 6x6 m, a street 7 m wide.

OBJECT TYPES (tur)
{turler}

POSES (insan only, "poz"): ayakta (default), oturuyor (sitting; place the person at the SAME konum and yon as the chair/sofa seat; legs reach 0.45 m forward), el_salliyor (waving), kosuyor (running), telefon (standing, looking at a phone in hand), oturuyor_telefon (sitting AND looking at a phone in hand — no separate telefon object needed), telefonla_konusuyor (phone at the ear, talking), comelmis (crouching / hiding, ~1 m tall — e.g. behind a tipped table), isaret_ediyor (pointing forward with the right arm), eller_havada (both hands up: surrender, cheering), itiyor (pushing forward with both arms: pushing a table over, a door, a car).

TIPPED OBJECTS: {{"islem":"devir","ad":"Masa","devrik":"on"}} lays a non-person object on its side ("on" = top falls toward its front, "arka" = backward, "sol"/"sag" = sideways; null = upright again). Its footprint changes (height ↔ depth or width): e.g. a tipped table becomes a low wall people can crouch behind.

HONESTY — WHAT THE CLAY SCENE CAN AND CANNOT SHOW
- The clay scene is ONE moment plus at most one straight A→B move per object and one camera move. It cannot show a sequence of events (car arrives, THEN men get out, THEN the table falls, THEN they run), fights, falling, facial expressions, liquids, explosions or crowds moving.
- Never claim you did something the operations above cannot represent. If the user asks for it: build the closest single moment, put the motion into "aksiyon_prompt" (the video model will animate it), and say so plainly in "cevap", e.g. "Masa devrilirken gösteremiyorum; devrik hâlini kurdum, devrilme hareketini videonun tarifine yazdım."
- If the user describes several events in a row (a story), tell them in "cevap" that one clip shows one moment and suggest "🎞️ Hikâyemi film yap" on the home screen, which splits a story into scenes; meanwhile build the most important single moment.
- If nothing moves (no hareket, no camera B, everyone in a static pose) and the user did not ask for a still, give the camera a gentle B move and describe natural motion in aksiyon_prompt so the video is not frozen.

OPERATIONS (key "islemler", applied in order; names are case-insensitive)
{{"islem":"ekle","tur":"masa","ad":"Masa","konum":[0,-1],"yon_derece":0,"olcek":1,"boyut":[1.4,0.78,0.8]}}  (boyut only for adjustable types; poz for insan)
{{"islem":"tasi","ad":"Masa","konum":[1.5,-1]}}  or  {{"islem":"tasi","ad":"Masa","kaydir":[dx,dz]}}  (props on a table move with it)
{{"islem":"dondur","ad":"Ayşe","yon_derece":90}}  or  {{"islem":"dondur","ad":"Ayşe","bak":"Masa"}}
{{"islem":"olcekle","ad":"Ağaç 1","olcek":0.5}}  (or "boyut":[g,y,d] for adjustable types)
{{"islem":"sil","ad":"Kutu 1"}}
{{"islem":"poz","ad":"Ayşe","poz":"el_salliyor"}}
{{"islem":"hareket","ad":"Ayşe","hedef":[0,2.5],"yuru":true}}  (moves from its position (A) to hedef (B) during the clip; people/cars turn to face the direction of travel; "hedef":null removes the motion)
{{"islem":"kamera","A":{{"konum":[0,1.6,6],"bakis":[0,1.1,0],"mm":35}},"B":{{"konum":[0,1.6,4.5],"bakis":[0,1.2,0],"mm":35}}}}  (B optional = camera move)
{{"islem":"sure","sn":5}}   {{"islem":"oran","deger":"9:16"}}  ("9:16" | "16:9" | "1:1")
{{"islem":"temizle"}}  (removes every object)
{{"islem":"sablon","ad":"kafe"}}  (replaces the whole scene with a ready-made set and its camera; you may edit its objects in the SAME reply using the names listed under TEMPLATES)
{{"islem":"referans","ad":"Ayşe","karakter":"@Ayşe"}}  (the clay object will become this saved person in the real photo/video; known people: {kisiler}; "karakter":null removes it)

TEMPLATES (name=type@[x,z]; chairs at yon 180 face -z)
{sablonlar}

LAYOUT RULES
- Nothing may interpenetrate: compare footprints. Keep 0.1 m gaps; people need about 0.6 x 0.4 m each.
- Standing at a table: put the person 0.25 m beyond the table edge and use "bak" toward the table. Seated: add a sandalye just outside the table edge, facing the table (bak), then the person at exactly the chair's konum with the same yon (or the same "bak") and poz oturuyor.
- Groups around a table: spread people around it (opposite sides / both ends), not on one spot.
- Doors/windows go into walls: same position line and the same yon as the wall.
- Give every new object a short, unique Turkish name (people: a role or first name, e.g. "Garson", "Ali"). Refer to existing objects by their exact names from CURRENT SCENE.
- Camera: when you build or substantially change the scene, set kamera so that every important object is in frame but the people are not tiny: usually 3–7 m from the main subject (never further than needed); eye level y≈1.5–1.7, bakis at the subjects' chest height. Inside a room keep the camera inside or just at the open side of the room. For 9:16 keep the subject group narrow or move the camera further back. Roughly: a 35 mm lens at distance d sees about 0.38·d m wide in 9:16 and 0.98·d m wide in 16:9.
- If an image of the current camera view is attached, check it: fix anything interpenetrating, floating or important that is cut off by the frame.
- Change only what the user asks; do not rebuild the scene unless asked (use sablon or temizle for a fresh scene). Small talk or a question → empty islemler.

REPLY FORMAT: return ONLY one JSON object, no markdown, no text around it:
{{"cevap": "<short Turkish reply to the user, 1–2 sentences>", "islemler": [ ... ], "ozet_prompt": "<English, 1–3 sentences describing what the final REAL photo should look like: setting, people, clothing, light, mood>", "aksiyon_prompt": "<English, 1–2 sentences: what moves during the clip, camera movement, ambient sounds>"}}

{sahne_metni(sahne)}"""


# ---------- sahte mod (testler) ----------
def _sahte_cevap(metin):
    m = (metin or "").casefold()
    ops, cevap = [], "Tamam."
    if "kafe" in m:
        ops.append({"islem": "sablon", "ad": "kafe"})
        cevap = "Kafe kuruldu."
    if "masa" in m and "kafe" not in m:
        ops.append({"islem": "ekle", "tur": "masa", "ad": "Masa", "konum": [0, -1]})
    if "iki kişi" in m or "iki kisi" in m:
        if "kafe" in m:
            ops += [{"islem": "ekle", "tur": "insan", "ad": "Ayşe", "konum": [-1.3, 0.25], "yon_derece": 180, "poz": "oturuyor"},
                    {"islem": "ekle", "tur": "insan", "ad": "Ali", "konum": [-1.3, -1.05], "yon_derece": 0, "poz": "oturuyor"}]
        else:
            ops += [{"islem": "ekle", "tur": "insan", "ad": "Kişi", "konum": [-0.6, 0]},
                    {"islem": "ekle", "tur": "insan", "ad": "Kişi", "konum": [0.6, 0]}]
        cevap += " İki kişi eklendi."
    if "kamera" in m:
        ops.append({"islem": "kamera", "A": {"konum": [0, 1.6, 6], "bakis": [0, 1.1, 0], "mm": 35}})
    for et in re.findall(r"@([^\s@,.;:!?]+)", metin or ""):
        ops.append({"islem": "referans", "ad": "Ayşe", "karakter": "@" + et})
    return json.dumps({"cevap": cevap, "islemler": ops,
                       "ozet_prompt": "Two friends sitting at a small wooden table in a cozy cafe, warm morning light.",
                       "aksiyon_prompt": "They talk and laugh; soft cafe ambience."}, ensure_ascii=False)


def _cevap_ayikla(metin):
    j = json_nesne(metin)
    if not isinstance(j, dict) or not isinstance(j.get("islemler", []), list):
        raise ValueError("islemler listesi yok")
    return j


class SohbetIstek(BaseModel):
    sahne: dict = {}
    mesajlar: list[dict] = []       # [{"rol": "user"|"assistant", "metin": "..."}]
    ekran: str | None = None        # çekim kamerasından PNG/JPEG dataURL (isteğe bağlı)
    saglayici: str | None = None
    model: str | None = None
    sahte_cevap: list[str] | None = None   # yalnız SAHTE modda: sırayla döndürülecek ham cevaplar (testler)


def _ekran_kaydet(veri):
    m = re.match(r"data:image/(png|jpeg|jpg|webp);base64,(.+)$", veri or "", re.S)
    if not m:
        return None
    ham = base64.b64decode(m.group(2), validate=False)
    if len(ham) > 6_000_000:
        raise HTTPException(400, "Ekran görüntüsü çok büyük.")
    k = S.VERI / "taslak" / "_ekran"
    k.mkdir(parents=True, exist_ok=True)
    yol = k / f"{uuid.uuid4().hex[:12]}.{'jpg' if m.group(1) in ('jpeg', 'jpg') else m.group(1)}"
    yol.write_bytes(ham)
    return yol


@router.post("/api/taslak/sohbet")
def sohbet(i: SohbetIstek):
    mesajlar = []
    for m in i.mesajlar[-14:]:
        metin = str(m.get("metin") or "").strip()[:3000]
        if metin:
            mesajlar.append({"rol": "assistant" if m.get("rol") == "assistant" else "user", "metin": metin})
    if not mesajlar or mesajlar[-1]["rol"] != "user":
        raise HTTPException(400, "Bir mesaj yaz.")
    ekran = _ekran_kaydet(i.ekran) if i.ekran else None
    if ekran:
        mesajlar[-1]["gorseller"] = [str(ekran)]
        mesajlar[-1]["metin"] += "\n\n(Attached: the current camera view of the clay scene.)"
    sistem = sistem_istemi(i.sahne)
    hazir = list(i.sahte_cevap or []) if fk.SAHTE else []
    son = mesajlar[-1]["metin"]

    def sahte():
        return hazir.pop(0) if hazir else _sahte_cevap(son)

    try:
        r = A.sor(sistem, mesajlar, i.saglayici, i.model, sahte=sahte)
        sure = r["sure_sn"]
        try:
            j = _cevap_ayikla(r["metin"])
        except ValueError:
            tekrar = [{"rol": m["rol"], "metin": m["metin"]} for m in mesajlar] + [
                {"rol": "assistant", "metin": r["metin"][:2000]},
                {"rol": "user", "metin": "Your previous reply was not valid JSON. Reply again with ONLY the JSON object "
                                         "{\"cevap\", \"islemler\", \"ozet_prompt\", \"aksiyon_prompt\"} — no markdown, no other text."}]
            r = A.sor(sistem, tekrar, i.saglayici, i.model, sahte=sahte)
            sure += r["sure_sn"]
            try:
                j = _cevap_ayikla(r["metin"])
            except ValueError:
                raise HTTPException(502, "Model iki denemede de geçerli işlem listesi (JSON) döndürmedi. Mesajı daha "
                                         "açık yazıp tekrar dene ya da başka model seç.")
    finally:
        if ekran:
            ekran.unlink(missing_ok=True)
    islemler, notlar, _ = uygula(i.sahne, j.get("islemler") or [])
    return {"cevap": str(j.get("cevap") or "").strip()[:1500] or "Tamam.", "islemler": islemler, "notlar": notlar,
            "ozet_prompt": str(j.get("ozet_prompt") or "").strip()[:1500],
            "aksiyon_prompt": str(j.get("aksiyon_prompt") or "").strip()[:1000],
            "saglayici": r["saglayici"], "model": r["model"], "sure_sn": round(sure, 1)}


class IslemIstek(BaseModel):
    sahne: dict = {}
    islemler: list = []


@router.post("/api/taslak/islemler")
def islemler_api(i: IslemIstek):
    """Model olmadan doğrulama (şablon yükleme, elle ekleme)."""
    c, notlar, _ = uygula(i.sahne, i.islemler)
    return {"islemler": c, "notlar": notlar}


@router.get("/api/sahne/turler")   # /api/taslak/{tid} ile çakışmasın
def turler():
    return {"turler": [{"id": t, "ad": v[0], "en": v[1], "boyut": v[2], "taban": v[3], "sinif": v[4], "boyutlu": v[5]}
                       for t, v in TURLER.items()], "pozlar": POZLAR,
            "sablonlar": [{"id": k, "baslik": v.get("baslik", k), "nesne": len(v.get("nesneler", []))}
                          for k, v in _sablonlar().items()]}


# ---------- referanslar → anahtar kare / video ----------
def _ekran_tarifi(n):
    e = n.get("ekran") or {}
    if not e:
        return ""
    if not e.get("gorunur", True):
        return "outside the first frame"
    x = e.get("x", 0.5)
    yatay = "left side" if x < 0.36 else "right side" if x > 0.64 else "center"
    uz = e.get("uzaklik")
    return f"{yatay} of the frame" + (f", about {uz:.1f} m from the camera" if isinstance(uz, (int, float)) else "")


def sahne_referanslari(sahne):
    """Sahnede referans atanmış nesneler: [(nesne_json, referans)] — ekranda soldan sağa sıralı."""
    out = []
    for n in (sahne or {}).get("nesneler") or []:
        r = n.get("referans")
        if isinstance(r, dict) and (r.get("karakter") or r.get("gorsel")) and n.get("tur") in TURLER:
            if r.get("karakter"):
                try:
                    k = S._karakter_oku(r["karakter"])
                except HTTPException:
                    continue
                if not k.get("gorseller"):
                    continue
            out.append((n, r))
    out.sort(key=lambda t: (t[0].get("ekran") or {}).get("x", 0.5))
    return out


def referans_paketi(sahne, bas=1):
    """Numaralı referans görselleri + tarif + nesne eşleme cümleleri. Dönüş: (urller, metin, karakter_idler)."""
    import yaratici as Y
    refs = sahne_referanslari(sahne)
    if not refs:
        return [], "", []
    karakterler, ekler, esleme = [], [], []
    for n, r in refs:
        tur_en = TURLER[n["tur"]][1]
        yer = _ekran_tarifi(n)
        tanim = f"the clay {tur_en} '{n.get('ad')}'" + (f" ({yer})" if yer else "")
        if r.get("karakter"):
            k = S._karakter_oku(r["karakter"])
            if r["karakter"] not in karakterler:
                karakterler.append(r["karakter"])
            esleme.append(f"- {tanim} must become @{S.etiket_adi(k['ad'])}: same face, hair and likeness; keep the "
                          "mannequin's exact position, pose and size.")
        else:
            etiket = S.etiket_adi(n.get("ad") or "nesne")
            ekler.append({"yol": r["gorsel"], "rol": r.get("rol") or "nesne", "ad": etiket})
            if r.get("rol") == "stil":
                esleme.append(f"- render {tanim} in the style shown as @{etiket}.")
            else:
                esleme.append(f"- {tanim} must become the {'person' if r.get('rol') == 'kimlik' else 'object'} shown as "
                              f"@{etiket}; keep its exact position, size and silhouette.")
    urller, tarif = Y.referanslar(karakterler, ekler, bas)
    return urller, tarif + "\nOBJECT MAPPING (clay → reference)\n" + "\n".join(esleme), karakterler
