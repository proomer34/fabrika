"""Dönüştür: video→video (Higgsfield "Genjutsu" mantığı).

Kaynak klibin hareketi, kamerası ve zamanlaması korunur; karakter / nesne / mekân / stil değişir.
Modlar: hareket aktar · nesne değiştir · stil · otomatik (abonelik modeli mod/model/prompt önerir).

Akış: kaynak (yükle / galeri / link / hareket kütüphanesi) → kırp (yerel, ücretsiz) → mod + referans + prompt →
model karşılaştırma tablosu (ücretsiz fiyat hesabı) → TEKLİF → onay → zincir:
[fal parça 1..N] → [birleştir + orijinal sesi geri koy (yerel)].
Model süre sınırını aşan klip teklif anında yerelde parçalara bölünür; her parça ayrı bir fal adımıdır.
"""
import hashlib
import json
import math
import re
import shutil
import subprocess
import uuid

from fastapi import APIRouter, HTTPException
from PIL import Image
from pydantic import BaseModel

import abonelik as A
import degistir as DG
import duzenle as DZ
import fal_katman as fk
import sunucu as S
import yaratici as Y
from ayikla import json_nesne

router = APIRouter()
DON = S.VERI / "donustur"
HAREKET = S.VERI / "hareketler"
KULLANICI_STIL = S.VERI / "stiller_kullanici.json"
# tarifler/*.json tarif sayılır; stiller alt klasörde durur ki Tarifler sekmesine karışmasın
STIL_DOSYA = S.KOK / "tarifler" / "donustur" / "stiller.json"
EN_AZ, EN_FAZLA = 4.0, 30.0
for _d in (DON, HAREKET):
    _d.mkdir(parents=True, exist_ok=True)

MODLAR = {
    "hareket": {"ad": "Hareket aktar", "simge": "🕺",
                "aciklama": "Videodaki hareketi, kamerayı ve zamanlamayı al; yeni karakter / yeni dünya kur.",
                "koru": "Keep the exact body motion, gestures, timing, camera movement, framing and cuts of the source "
                        "video. Only the identity/appearance and the things the instruction asks for change."},
    "nesne": {"ad": "Nesne değiştir", "simge": "🎯",
              "aciklama": "Yalnız hedeflenen kişi / ürün / kıyafet / yazı değişir; geri kalan her şey aynı kalır.",
              "koru": "Change ONLY the targeted subject. Everything else - other people, background, lighting, colors, "
                      "camera, motion and timing - must stay exactly as in the source video."},
    "stil": {"ad": "Stil", "simge": "🎨",
             "aciklama": "Her kare seçilen stille yeniden çizilir; hareket ve kompozisyon korunur.",
             "koru": "Re-render every frame in the requested style while preserving the original motion, composition, "
                     "subjects, camera movement and timing. Keep it temporally consistent (no flicker)."},
    "otomatik": {"ad": "Otomatik", "simge": "✨",
                 "aciklama": "Ne istediğini yaz; mod, model ve prompt'u abonelik modelin önersin (ücretsiz).",
                 "koru": "Apply only the requested change. Keep the motion, timing, camera and everything not mentioned "
                         "unchanged."},
}

MODELLER = {
    "kling-o3": {
        "endpoint": "fal-ai/kling-video/o3/standard/video-to-video/edit", "ad": "Kling O3 Edit",
        "aciklama": "Dengeli kalite; referans görselle karakter/nesne/stil. 3–15 sn kaynak.",
        "modlar": ["hareket", "nesne", "stil"], "min": 3, "max": 15, "min_kenar": 720,
        "ref_alan": "image_urls", "ref_en_fazla": 4, "video_alan": "video_url", "video_etiket": "@Video1",
        "ses": {"keep_audio": True}, "sessiz": {"keep_audio": False}},
    "kling-v4": {
        "endpoint": "kling/v4/video-to-video/edit", "ad": "Kling 4.0 Edit",
        "aciklama": "En kaliteli Kling; 3–30 sn, 720p/1080p/4K. Kaynak en az 700×700 px (gerekirse yerelde büyütülür).",
        "modlar": ["hareket", "nesne", "stil"], "min": 3, "max": 30, "min_kenar": 700,
        "ref_alan": "image_urls", "ref_en_fazla": 4, "video_alan": "video_url", "video_etiket": "@Video1",
        "ses": {"keep_audio": True}, "sessiz": {"keep_audio": False}},
    "recast": {
        "endpoint": "minimax/h3-max/recast", "ad": "MiniMax H3 Recast",
        "aciklama": "Kişi değiştirme / hareket aktarma; karakter başına tek fotoğraf, soldan sağa eşler. 5–30 sn.",
        "modlar": ["hareket", "nesne"], "min": 5, "max": 30, "kisi_modu": True,
        "ref_alan": "reference_image_urls", "ref_en_fazla": 4, "video_alan": "video_url", "ses": {}, "sessiz": {}},
    "happy-horse": {
        "endpoint": "alibaba/happy-horse/video-edit", "ad": "HappyHorse Video Edit",
        "aciklama": "Yerel ya da genel düzenleme, 5'e kadar referans görsel. 3–30 sn.",
        "modlar": ["hareket", "nesne", "stil"], "min": 3, "max": 30,
        "ref_alan": "reference_image_urls", "ref_en_fazla": 5, "video_alan": "video_url",
        "ses": {"audio_setting": "origin"}, "sessiz": {"audio_setting": "auto"}},
    "wan-2.7": {
        "endpoint": "fal-ai/wan/v2.7/edit-video", "ad": "Wan 2.7 Edit",
        "aciklama": "Ekonomik düzenleme / stil; TEK referans görsel. En fazla 10 sn (uzun klip parçalanır).",
        "modlar": ["hareket", "nesne", "stil"], "min": 2, "max": 10,
        "ref_alan": "reference_image_url", "ref_en_fazla": 1, "video_alan": "video_url",
        "ses": {"audio_setting": "origin"}, "sessiz": {"audio_setting": "auto"}},
    "seedance-2.5": {
        "endpoint": "bytedance/seedance-2.5/flash/reference-to-video", "ad": "Seedance 2.5 Flash (düzenleme)",
        "aciklama": "Çok referanslı düzenleme (10 görsele kadar), 480p/720p; token fiyatlı, pahalı.",
        "modlar": ["hareket", "nesne", "stil"], "min": 2, "max": 30,
        "ref_alan": "image_urls", "ref_en_fazla": 9, "video_alan": "video_urls", "video_etiket": "@Video1",
        "sabit": {"task": "editing"}, "ses": {"generate_audio": False}, "sessiz": {}},
    "omni-flash": {
        "endpoint": "google/gemini-omni-flash/v1.2/edit", "ad": "Gemini Omni Flash Edit",
        "aciklama": "En ucuz; yalnız prompt (referans görsel almaz). En fazla 15 sn, 360p–4K.",
        "modlar": ["stil", "nesne"], "min": 1, "max": 15, "ref_en_fazla": 0, "video_alan": "video_url",
        "ses": {}, "sessiz": {}},
    "flux-3": {
        "endpoint": "blackforestlabs/flux-3/edit-video", "ad": "FLUX.3 Edit Video",
        "aciklama": "Ucuz stil / düzenleme; yalnız prompt. 15 sn'den kısa.",
        "modlar": ["stil"], "min": 1, "max": 14.5, "ref_en_fazla": 0, "video_alan": "video_url", "ses": {}, "sessiz": {}},
    "grok": {
        "endpoint": "xai/grok-imagine-video/edit-video", "ad": "Grok Imagine Edit",
        "aciklama": "Hızlı stil denemesi; 480p/720p, en fazla 8 sn (uzun klip parçalanır).",
        "modlar": ["stil"], "min": 1, "max": 8, "ref_en_fazla": 0, "video_alan": "video_url", "ses": {}, "sessiz": {}},
}
ONERILEN = {"hareket": "kling-o3", "nesne": "kling-o3", "stil": "omni-flash", "otomatik": "kling-o3"}
BUYUTME = {
    "omni": {"endpoint": "google/gemini-omni-flash/v1.2/upscale", "ad": "Gemini Omni Flash Upscale", "max": 15},
    "seedvr": {"endpoint": "fal-ai/seedvr/upscale/video", "ad": "SeedVR Upscale", "max": 600},
}
YAZI_UYARISI = ("Yazı ve logolar video modellerinin en zayıf noktası: harfler bozulabilir. Önemli yazıyı sonradan "
                "kurguda ekle.")


# --- Yardımcılar ---------------------------------------------------------------------
def _calistir(*args, zaman=300):
    r = subprocess.run(list(args), capture_output=True, text=True, timeout=zaman, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-400:] or "komut başarısız")
    return r.stdout


def _yerel(yol, ne="Video"):
    p = S._yerel_yol(yol or "")
    if not p or not p.exists():
        raise HTTPException(400, f"{ne} bulunamadı: {yol}")
    return p


def _veri_yolu(p):
    return "/veri/" + str(p.relative_to(S.VERI))


def _ozet(*parcalar):
    return hashlib.sha1("|".join(map(str, parcalar)).encode()).hexdigest()[:12]


def _ses_var(p):
    s = _calistir("ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(p), zaman=30)
    return "audio" in s


def _fps(p):
    try:
        s = _calistir("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate",
                      "-of", "csv=p=0", str(p), zaman=30).strip()
        a, b = s.split("/") if "/" in s else (s, "1")
        f = float(a) / float(b)
        return f if 5 <= f <= 120 else 24.0
    except Exception:
        return 24.0


def _boyut(p):
    s = _calistir("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                  "-of", "csv=p=0:s=x", str(p), zaman=30).strip().split("\n")[0]
    w, h = s.split("x")[:2]
    return int(w), int(h)


def _kes(kaynak, bas, sure, hedef, min_kenar=0, bilgi=None):
    """Kaynaktan [bas, bas+sure] aralığını yeniden kodlayarak keser; kısa kenar min_kenar'dan küçükse büyütür."""
    if hedef.exists() and hedef.stat().st_size > 0:
        return hedef
    hedef.parent.mkdir(parents=True, exist_ok=True)
    vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    if bilgi and min_kenar and min(bilgi["genislik"], bilgi["yukseklik"]) < min_kenar:
        if bilgi["genislik"] <= bilgi["yukseklik"]:
            vf = f"scale={min_kenar}:-2"
        else:
            vf = f"scale=-2:{min_kenar}"
    gecici = hedef.with_suffix(".tmp.mp4")
    _calistir("ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", f"{bas:.3f}", "-t", f"{sure:.3f}", "-i", str(kaynak),
              "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
              "-c:a", "aac", "-movflags", "+faststart", str(gecici))
    gecici.replace(hedef)
    return hedef


def _kare(video, zaman, hedef):
    if not (hedef.exists() and hedef.stat().st_size):
        hedef.parent.mkdir(parents=True, exist_ok=True)
        _calistir("ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", f"{max(0.0, zaman):.3f}", "-i", str(video),
                  "-frames:v", "1", "-q:v", "3", str(hedef), zaman=60)
    if not hedef.exists():
        raise HTTPException(400, "Videodan kare çıkarılamadı.")
    return hedef


def _aralik(bilgi, bas, son):
    bas = max(0.0, float(bas or 0.0))
    son = min(bilgi["sure"], float(son) if son else bilgi["sure"])
    if son - bas < 0.5:
        raise HTTPException(400, "Kırpma aralığı çok kısa.")
    sure = round(son - bas, 2)
    if sure < EN_AZ:
        raise HTTPException(400, f"Kaynak klip en az {EN_AZ:g} sn olmalı (şu an {sure:g} sn).")
    if sure > EN_FAZLA + 0.05:
        raise HTTPException(400, f"Kaynak klip en fazla {EN_FAZLA:g} sn olabilir (şu an {sure:g} sn). Başlangıç/bitişi kırp.")
    return bas, son, sure


def _parcalar(sure, m):
    """Model sınırını aşan klibi eşit parçalara böler: [(baslangic_ofseti, sure), ...]."""
    n = max(1, math.ceil(sure / m["max"] - 1e-6))
    d = sure / n
    if d < m["min"] - 1e-6:
        raise HTTPException(400, f"{m['ad']} parça başına en az {m['min']} sn ister; bu klip bölünemiyor.")
    return [(round(k * d, 3), round(d if k < n - 1 else sure - k * d, 3)) for k in range(n)]


def _cozunurluk(endpoint, kalite):
    """Kalite (480p/720p/1080p) → modelin en yakın çözünürlük seçeneği (yoksa None)."""
    alan = next((a for a in fk.form_semasi(endpoint)["alanlar"] if a["ad"] in ("resolution",)), None)
    if not alan or not alan["secenekler"]:
        return None
    hedef = int(re.sub(r"\D", "", kalite) or 720)

    def yukseklik(s):
        s = str(s).lower()
        if s in ("4k", "2160p"):
            return 2160
        m = re.search(r"\d+", s)
        return int(m.group()) if m else None
    adaylar = [(abs(yukseklik(s) - hedef), yukseklik(s), s) for s in alan["secenekler"] if yukseklik(s)]
    return min(adaylar)[2] if adaylar else None


def _stiller():
    hazir = json.loads(STIL_DOSYA.read_text()) if STIL_DOSYA.exists() else []
    kullanici = json.loads(KULLANICI_STIL.read_text()) if KULLANICI_STIL.exists() else []
    return hazir, kullanici


def _stil_bul(sid):
    hazir, kullanici = _stiller()
    s = next((x for x in hazir + kullanici if x["id"] == sid), None)
    if not s:
        raise HTTPException(400, "Stil bulunamadı.")
    return s


# --- Kaynak video ----------------------------------------------------------------------
class VideoIstek(BaseModel):
    video: str


@router.post("/api/donustur/bilgi")
def bilgi(i: VideoIstek):
    p = _yerel(i.video)
    b = DG.video_bilgi(p)
    kare = _kare(p, min(0.5, b["sure"] / 4), DON / "kareler" / f"{_ozet(p, p.stat().st_mtime)}_on.jpg")
    uyarilar = []
    if b["sure"] > EN_FAZLA:
        uyarilar.append(f"Video {b['sure']:g} sn: en fazla {EN_FAZLA:g} sn kullanılabilir, başlangıç/bitişi kırp.")
    if b["sure"] < EN_AZ:
        uyarilar.append(f"Video {b['sure']:g} sn: en az {EN_AZ:g} sn gerekli.")
    return {**b, "video": i.video, "kapak": _veri_yolu(kare), "uyarilar": uyarilar}


class KareIstek(BaseModel):
    video: str
    zaman: float = 0.0


@router.post("/api/donustur/kare")
def kare(i: KareIstek):
    """Hedef seçimi için kare (kırpmanın ilk karesi). Rehber kare de bu görselden çizilir."""
    p = _yerel(i.video)
    k = _kare(p, i.zaman, DON / "kareler" / f"{_ozet(p, p.stat().st_mtime, round(i.zaman, 2))}.jpg")
    w, h = Image.open(k).size
    return {"kare": _veri_yolu(k), "genislik": w, "yukseklik": h}


@router.post("/api/donustur/kisiler")
def kisiler(govde: dict):
    """Karedeki kişileri bulur (Mac Vision, ücretsiz) → hedef seçimi için kutular."""
    k = _yerel(govde.get("kare"), "Kare")
    if not DG.DEDEKTOR.exists():
        return {"kisiler": [], "uyari": "Kişi dedektörü derlenmemiş (araclar/insan_bul)."}
    try:
        tespit = json.loads(DG._calistir(str(DG.DEDEKTOR), str(k)))
    except Exception as e:
        return {"kisiler": [], "uyari": f"Kişi tespiti çalışmadı: {e}"}
    kutular = DG._kisileri_birlestir(tespit[0]) if tespit else []
    etiket = DG._konum_etiketleri(len(kutular)) if kutular else []
    return {"kisiler": [{"no": n, "kutu": {a: round(p[a], 4) for a in ("x", "y", "w", "h")}, "konum_en": e[0], "konum_tr": e[1]}
                        for n, (p, e) in enumerate(zip(kutular, etiket))]}


NESNE_TALIMATI = """Look at this video frame. List the distinct, clearly visible things a person might want to REPLACE in the
video (vehicles, products, clothing items, furniture, animals, signs, food, buildings, people…). Max 8, biggest/most
important first. For each give an approximate bounding box as fractions of the image (x, y = top-left, w, h; 0..1, be
generous so the whole object is inside) and 3 short, fun, concrete replacement ideas in Turkish.
Return ONLY JSON: [{"ad": "Turkish name with article-free noun, e.g. 'kırmızı araba'", "en": "English name",
"kutu": {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.25}, "oneriler": ["...", "...", "..."]}]"""


@router.post("/api/donustur/nesneler")
def nesneler(govde: dict):
    """Karedeki değiştirilebilir nesneleri bulur (abonelik görme, ücretsiz) → dokununca hedef + öneriler."""
    import abonelik
    k = _yerel(govde.get("kare"), "Kare")
    if abonelik.kaynak() != "abonelik":
        return {"nesneler": [], "uyari": "Nesne bulma için Ayarlar'da 'Aboneliğimden' seçili olmalı."}
    sahte = json.dumps([{"ad": "kırmızı araba", "en": "red car", "kutu": {"x": 0.3, "y": 0.45, "w": 0.3, "h": 0.25},
                         "oneriler": ["eski bir karavan", "sarı okul otobüsü", "at arabası"]},
                        {"ad": "ağaç", "en": "tree", "kutu": {"x": 0.0, "y": 0.0, "w": 0.2, "h": 0.6},
                         "oneriler": ["pembe kiraz ağacı", "palmiye", "dev mantar"]}], ensure_ascii=False)
    sec = abonelik.secim()
    try:
        r = abonelik.sor(NESNE_TALIMATI, [{"rol": "user", "metin": "Find replaceable objects.", "gorseller": [govde.get("kare")]}],
                         sec["saglayici"], "sonnet" if sec["saglayici"] == "claude" else sec["model"], sahte=lambda: sahte, zaman=120)
    except HTTPException as e:
        return {"nesneler": [], "uyari": f"Nesneler bulunamadı: {e.detail}"}
    m = re.search(r"\[.*\]", r["metin"], re.S)
    try:
        liste = json.loads(m.group(0)) if m else []
    except json.JSONDecodeError:
        liste = []
    temiz = []
    for n in liste[:8]:
        try:
            kutu = {a: max(0.0, min(1.0, float(n["kutu"][a]))) for a in ("x", "y", "w", "h")}
        except (KeyError, TypeError, ValueError):
            continue
        kutu["w"], kutu["h"] = min(kutu["w"], 1 - kutu["x"]), min(kutu["h"], 1 - kutu["y"])
        if kutu["w"] < 0.02 or kutu["h"] < 0.02:
            continue
        temiz.append({"ad": str(n.get("ad") or "nesne")[:40], "en": str(n.get("en") or "")[:40], "kutu": kutu,
                      "oneriler": [str(o)[:40] for o in (n.get("oneriler") or [])][:3]})
    return {"nesneler": temiz, "uyari": None if temiz else "Değiştirilebilir bir şey bulunamadı; istersen kendin çerçevele."}


_URL = re.compile(r"^https?://[^\s/$.?#][^\s]*\.[^\s]+$", re.I)


@router.post("/api/donustur/link")
def link(govde: dict):
    """Linkten video indirir (yt-dlp, ücretsiz). Sahte modda test deseni üretir."""
    url = str(govde.get("url") or "").strip()
    if not _URL.match(url) or re.search(r"^https?://(localhost|127\.|0\.0\.0\.0|\[::1\])", url, re.I):
        raise HTTPException(400, "Geçerli bir video linki değil (http/https ile başlayan bir adres yapıştır).")
    ad = uuid.uuid4().hex[:10]
    hedef = S.YUKLEME / f"link_{ad}.mp4"
    if fk.SAHTE:
        fk._ffmpeg("-f", "lavfi", "-i", "testsrc2=s=720x1280:d=8:r=24", "-f", "lavfi", "-i", "sine=f=440:d=8",
                   "-shortest", "-pix_fmt", "yuv420p", "-c:a", "aac", str(hedef))
    else:
        if not shutil.which("yt-dlp"):
            raise HTTPException(500, "yt-dlp kurulu değil (brew install yt-dlp).")
        try:
            _calistir("yt-dlp", "--no-warnings", "--no-playlist", "--max-filesize", "300M",
                      "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b", "--merge-output-format", "mp4",
                      "-o", str(S.YUKLEME / f"link_{ad}.%(ext)s"), url, zaman=600)
        except Exception as e:
            raise HTTPException(502, f"Video indirilemedi: {str(e)[-240:]}")
        bulunan = sorted(S.YUKLEME.glob(f"link_{ad}.*"))
        if not bulunan:
            raise HTTPException(502, "Video indirilemedi (dosya oluşmadı).")
        hedef = bulunan[0]
    return bilgi(VideoIstek(video=_veri_yolu(hedef)))


# --- Plan: kırp → parçala → girdi + prompt ----------------------------------------------
class DonusturIstek(BaseModel):
    mod: str = "hareket"
    model: str | None = None
    video: str
    bas: float | None = None
    son: float | None = None
    prompt: str = ""
    karakterler: list[str] = []
    referanslar: list[dict] = []       # [{"yol","rol","ad"?}]
    stil: str | None = None
    hedef: dict | None = None           # {"kare": "/veri/..jpg", "katmanlar": [...], "aciklama": "the man in red"}
    kalite: str = "720p"
    ses_koru: bool = True
    baslik: str | None = None           # Albüm'de görünecek kısa Türkçe ad (Basit mod verir)


def _model(i):
    if i.mod not in MODLAR:
        raise HTTPException(400, "Bilinmeyen mod.")
    mid = i.model or ONERILEN[i.mod]
    m = MODELLER.get(mid)
    if not m:
        raise HTTPException(400, "Bilinmeyen model.")
    if i.mod != "otomatik" and i.mod not in m["modlar"]:
        raise HTTPException(400, f"{m['ad']} '{MODLAR[i.mod]['ad']}' modunda kullanılmıyor; tablodan uygun bir model seç.")
    return mid, m


def _referans_plani(i, m, rehber_yol, katmanlar):
    """Modelin referans alanına gidecek görseller + numaralı tarif. Dönüş: (urller, tarif, notlar)."""
    notlar = []
    kisiler = S.etiketli_karakterler(i.prompt, i.karakterler)
    for kid in kisiler:
        if not S._karakter_oku(kid)["gorseller"]:
            raise HTTPException(400, f"'{S._karakter_oku(kid)['ad']}' karakterinin görseli yok.")
    ekler = [r for r in (i.referanslar or []) if r.get("yol")]
    if i.stil:
        s = _stil_bul(i.stil)
        ekler += [{"yol": g, "rol": "stil", "ad": None} for g in (s.get("gorseller") or [])[:2]]
    kap = m["ref_en_fazla"]
    alan_metni = DZ.alan_tarifi(katmanlar).replace("SOURCE image", "the FIRST FRAME of the source video") if katmanlar else ""
    if m.get("kisi_modu"):  # Recast: kişi başına tek fotoğraf, soldan sağa eşler
        if not kisiler:
            raise HTTPException(400, f"{m['ad']} için en az bir kişi (karakter) seç.")
        if len(kisiler) > kap:
            raise HTTPException(400, f"{m['ad']} en fazla {kap} kişi alır.")
        if ekler:
            notlar.append(f"{m['ad']} yalnız kişi fotoğrafı alır; ek referans görselleri gönderilmedi.")
        if rehber_yol:
            notlar.append(f"{m['ad']} rehber kare almaz; hedef yalnız yazıyla tarif edildi.")
        urller, satir = [], []
        for n, kid in enumerate(kisiler, 1):
            k = S._karakter_oku(kid)
            urller.append(k["gorseller"][0])
            satir.append(f"Reference photo {n}: @{S.etiket_adi(k['ad'])}" + (f" ({k['tanim']})" if k.get("tanim") else ""))
        return urller, "REFERENCES (in order)\n" + "\n".join(satir) + ("\n\n" + alan_metni if alan_metni else ""), notlar
    if kap == 0:
        if kisiler or ekler:
            raise HTTPException(400, f"{m['ad']} referans görsel almaz. Referansları kaldır ya da referans alan bir "
                                     "model seç (ör. Kling O3).")
        return [], alan_metni, notlar
    if kap == 1:
        ilk = (S._karakter_oku(kisiler[0])["gorseller"][0] if kisiler else ekler[0]["yol"]) if (kisiler or ekler) else None
        toplam = sum(1 for _ in kisiler) + len(ekler)
        if toplam > 1:
            notlar.append(f"{m['ad']} tek referans görsel alır; yalnız ilki gönderildi.")
        if not ilk:
            if rehber_yol:  # tek hak rehber kareye kalır
                return [rehber_yol], ("Reference image: GUIDE frame = the first frame of the source video. The target to "
                                      "change is outlined in red; never draw the outline in the output."), notlar
            return [], alan_metni, notlar
        if kisiler:
            k = S._karakter_oku(kisiler[0])
            tarif = f"Reference image: identity photo of @{S.etiket_adi(k['ad'])}" + (f" ({k['tanim']})" if k.get("tanim") else "") + "."
        else:
            tarif = f"Reference image: {Y.ROL_ADI.get(ekler[0].get('rol'), 'reference')}."
        if rehber_yol:
            notlar.append("Rehber kare tek referans hakkına sığmadı; hedef koordinatla tarif edildi.")
        return [ilk], tarif + ("\n\n" + alan_metni if alan_metni else ""), notlar
    rehber_n = 1 if rehber_yol else 0
    sinir = None
    for k in (5, 4, 3, 2, 1):
        adet = rehber_n + len(ekler) + sum(min(k, len(S._karakter_oku(x)["gorseller"])) for x in kisiler)
        if adet <= kap:
            sinir = k
            break
    if sinir is None:
        raise HTTPException(400, f"{m['ad']} en fazla {kap} referans görsel alır; seçimin "
                                 f"{rehber_n + len(ekler) + len(kisiler)} görsel. Kişi/referans sayısını azalt.")
    if sinir < 5 and any(len(S._karakter_oku(x)["gorseller"]) > sinir for x in kisiler):
        notlar.append(f"{m['ad']} en fazla {kap} referans aldığı için kişi başına {sinir} fotoğraf gönderildi.")
    urller, satir = [], []
    if rehber_yol:
        urller.append(rehber_yol)
        satir.append("Image 1: GUIDE frame = the first frame of the source video. The target to change is the object "
                     "outlined in red (with a thin white edge) in this guide image. The outline is only a guide: never "
                     "draw a red outline or any marks in the output video.")
    ref_url, ref_metni = Y.referanslar(kisiler, ekler, bas=len(urller), foto_siniri=sinir)
    ref_metni = ref_metni.replace("\nUse the @ labels in the returned prompt. Do not regroup or renumber images by person.", "")
    urller += ref_url
    if ref_url:
        satir.append(ref_metni)
    elif satir:
        satir.insert(0, "REFERENCES (in order)")
    return urller, "\n".join(satir), notlar


def _prompt(i, m, ref_tarifi):
    parca = []
    kullanici = i.prompt.strip()
    if kullanici:
        parca.append("REQUEST\n" + kullanici)
    if i.stil:
        parca.append("STYLE\n" + _stil_bul(i.stil)["prompt"])
    if (i.hedef or {}).get("aciklama"):
        parca.append("TARGET\nThe subject to change: " + str(i.hedef["aciklama"]).strip()[:300])
    if not parca:
        raise HTTPException(400, "Ne değişsin? Prompt yaz ya da bir stil seç.")
    if m.get("video_etiket"):
        parca.append(f"SOURCE VIDEO\nThe input video is {m['video_etiket']}.")
    if ref_tarifi:
        parca.append(ref_tarifi)
    parca.append("PRESERVE\n" + MODLAR[i.mod]["koru"] + " Do not add subtitles, watermarks or new text.")
    return "\n\n".join(parca)


def _plan(i: DonusturIstek):
    mid, m = _model(i)
    p = _yerel(i.video)
    b = DG.video_bilgi(p)
    bas, son, sure = _aralik(b, i.bas, i.son)
    if sure < m["min"]:
        raise HTTPException(400, f"{m['ad']} en az {m['min']} sn kaynak ister (şu an {sure:g} sn).")
    notlar = []
    kirp = bas > 0.05 or son < b["sure"] - 0.05
    kucuk = m.get("min_kenar") and min(b["genislik"], b["yukseklik"]) < m["min_kenar"]
    anahtar = _ozet(p, p.stat().st_mtime, round(bas, 2), round(son, 2), m.get("min_kenar") if kucuk else 0)
    if kirp or kucuk:
        klip = _kes(p, bas, sure, DON / "klipler" / f"{anahtar}.mp4", m.get("min_kenar", 0) if kucuk else 0, b)
        if kucuk:
            notlar.append(f"Kaynak küçük olduğu için {m['ad']} sınırına ({m['min_kenar']} px) yerelde büyütüldü (ücretsiz).")
    else:
        klip = p
    klip_yol = _veri_yolu(klip)
    ses_var = _ses_var(klip)
    parcalar = _parcalar(sure, m)
    parca_yollari = []
    if len(parcalar) == 1:
        parca_yollari = [klip_yol]
    else:
        for n, (ofset, d) in enumerate(parcalar):
            hedef = DON / "parcalar" / f"{anahtar}_{len(parcalar)}_{n}.mp4"
            parca_yollari.append(_veri_yolu(_kes(klip, ofset, d, hedef)))
    # hedef rehber kare
    katmanlar, rehber_yol = [], None
    if i.hedef and (i.hedef.get("katmanlar") or []):
        katmanlar = DZ.bolge_dogrula({"katmanlar": i.hedef["katmanlar"]})
        if katmanlar:
            kare_p = _yerel(i.hedef.get("kare"), "Hedef karesi")
            rehber = DZ.rehber(Image.open(kare_p).convert("RGB"), katmanlar)
            r = DON / "rehber" / f"{_ozet(kare_p, json.dumps(katmanlar))}.png"
            r.parent.mkdir(parents=True, exist_ok=True)
            rehber.save(r)
            rehber_yol = _veri_yolu(r)
    urller, ref_tarifi, ref_notlar = _referans_plani(i, m, rehber_yol, katmanlar)
    notlar += ref_notlar
    prompt = _prompt(i, m, ref_tarifi)
    girdi_taban = {"prompt": prompt, **m.get("sabit", {}), **(m["ses"] if i.ses_koru else m["sessiz"])}
    cz = _cozunurluk(m["endpoint"], i.kalite)
    if cz:
        girdi_taban["resolution"] = cz
    if urller:
        girdi_taban[m["ref_alan"]] = urller if m["ref_alan"].endswith("_urls") else urller[0]
    adimlar = []
    for n, ((ofset, d), yol) in enumerate(zip(parcalar, parca_yollari)):
        g = dict(girdi_taban)
        g[m["video_alan"]] = [yol] if m["video_alan"].endswith("_urls") else yol
        ad = m["ad"] + (f" · parça {n + 1}/{len(parcalar)} ({d:g} sn)" if len(parcalar) > 1 else f" ({d:g} sn)")
        adimlar.append({"tur": "fal", "endpoint": m["endpoint"], "girdi": g, "ad": ad, "fiyat_girdi": {"duration": d}})
    if len(parcalar) > 1 or (i.ses_koru and ses_var):
        ne = []
        if len(parcalar) > 1:
            ne.append(f"{len(parcalar)} parçayı birleştir")
        if i.ses_koru and ses_var:
            ne.append("orijinal sesi geri koy")
        adimlar.append({"tur": "yerel", "islem": "donustur_son", "ad": " + ".join(ne).capitalize() + " (ücretsiz)",
                        "parcalar": list(range(len(parcalar))), "sureler": [d for _, d in parcalar],
                        "kaynak": klip_yol, "ses": bool(i.ses_koru and ses_var)})
    if len(parcalar) > 1:
        notlar.append(f"{m['ad']} en fazla {m['max']:g} sn aldığı için klip {len(parcalar)} parçaya bölündü; "
                      "parça geçişlerinde küçük farklar olabilir.")
    return {"model_id": mid, "m": m, "adimlar": adimlar, "notlar": notlar, "klip": klip_yol, "sure": sure,
            "parca": len(parcalar), "ses_var": ses_var}


@router.post("/api/donustur/teklif")
def teklif(i: DonusturIstek):
    pl = _plan(i)
    baslik = (f"Dönüştür · {i.baslik.strip()}"[:70] if (i.baslik or "").strip() else
              f"Dönüştür · {MODLAR[i.mod]['ad']}: " + (i.prompt.strip() or (_stil_bul(i.stil)["ad"] if i.stil else ""))[:48])
    istek = i.model_dump()
    istek["model"] = pl["model_id"]
    t = S.zincir_teklif(baslik, pl["adimlar"], {"donustur": {
        "kaynak": pl["klip"], "mod": i.mod, "model": pl["model_id"], "parca": pl["parca"], "sure": pl["sure"],
        "istek": istek}})
    t["fiyat"]["notlar"] = pl["notlar"] + t["fiyat"]["notlar"]
    t["donustur"] = {"parca": pl["parca"], "sure": pl["sure"], "kaynak": pl["klip"], "model": pl["model_id"]}
    return t


@router.post("/api/donustur/tablo")
def tablo(i: DonusturIstek):
    """Bu klibin süresine göre moda uygun her modelin tahmini fiyatı (ücretsiz hesap; teklif oluşturmaz)."""
    p = _yerel(i.video)
    b = DG.video_bilgi(p)
    bas, son, sure = _aralik(b, i.bas, i.son)
    adaylar = [(mid, m) for mid, m in MODELLER.items() if i.mod == "otomatik" or i.mod in m["modlar"]]
    kisiler = S.etiketli_karakterler(i.prompt, i.karakterler)
    ref_sayisi = len(kisiler) + len(i.referanslar or [])
    try:  # bütün fiyatları tek istekte önbelleğe al (fal fiyat ucu yavaş / hız sınırlı)
        fk.fiyat_listesi([m["endpoint"] for _, m in adaylar])
    except Exception:
        pass

    def satir(mid, m):
        s = {"id": mid, "ad": m["ad"], "aciklama": m["aciklama"], "endpoint": m["endpoint"], "min": m["min"],
             "max": m["max"], "ref_kapasite": m["ref_en_fazla"], "kisi_modu": bool(m.get("kisi_modu")),
             "uygun": True, "neden": "", "tutar": None, "parca": 1, "detay": ""}
        if sure < m["min"]:
            s.update(uygun=False, neden=f"en az {m['min']} sn ister")
        elif m["ref_en_fazla"] == 0 and ref_sayisi:
            s.update(uygun=False, neden="referans görsel almaz")
        elif m.get("kisi_modu") and not kisiler:
            s.update(neden="kişi (karakter) seçilmeli")
        try:
            parcalar = _parcalar(sure, m)
            d = parcalar[0][1]
            g = {**m.get("sabit", {}), "duration": d}
            cz = _cozunurluk(m["endpoint"], i.kalite)
            if cz:
                g["resolution"] = cz
            f = fk.fiyat_tahmin(m["endpoint"], g)
            if f.get("tutar") is not None:
                s["tutar"] = round(sum(fk.fiyat_tahmin(m["endpoint"], {**g, "duration": pd})["tutar"] for _, pd in parcalar), 4) \
                    if len(parcalar) > 1 else f["tutar"]
            s["parca"] = len(parcalar)
            s["detay"] = (f"{len(parcalar)} parça × ~{d:g} sn · " if len(parcalar) > 1 else "") + (f.get("detay") or "")
            s["cozunurluk"] = cz
            s["notlar"] = f.get("notlar", [])
        except HTTPException as e:
            s.update(uygun=False, neden=e.detail)
        except Exception as e:
            s["neden"] = s["neden"] or f"fiyat alınamadı: {str(e)[:80]}"
        return s

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=6) as havuz:
        satirlar = list(havuz.map(lambda x: satir(*x), adaylar))
    uygunlar = [s for s in satirlar if s["uygun"] and s["tutar"] is not None]
    if uygunlar:
        min(uygunlar, key=lambda s: s["tutar"])["en_ucuz"] = True
    oneri = ONERILEN.get(i.mod)
    for s in satirlar:
        if s["id"] == oneri and s["uygun"]:
            s["onerilen"] = True
    if not any(s.get("onerilen") for s in satirlar):
        ilk = next((s for s in satirlar if s["uygun"] and s["ref_kapasite"] >= min(ref_sayisi, 1)), None)
        if ilk:
            ilk["onerilen"] = True
    return {"sure": sure, "bas": bas, "son": son, "satirlar": satirlar}


@router.get("/api/donustur/secenekler")
def secenekler():
    hazir, kullanici = _stiller()
    return {"modlar": [{"id": k, **{a: v[a] for a in ("ad", "simge", "aciklama")}} for k, v in MODLAR.items()],
            "modeller": [{"id": k, **{a: v.get(a) for a in ("ad", "aciklama", "modlar", "min", "max", "ref_en_fazla",
                                                             "kisi_modu", "endpoint")}} for k, v in MODELLER.items()],
            "onerilen": ONERILEN, "en_az": EN_AZ, "en_fazla": EN_FAZLA, "yazi_uyarisi": YAZI_UYARISI,
            "stiller": hazir, "kullanici_stilleri": kullanici}


# --- Yerel son adım: parçaları birleştir + kaynak sesi geri koy ---------------------------
def _son(iid, adim, ciktilar):
    videolar = [DG._yerel_dosya(f"@{n}.video", ciktilar) for n in adim["parcalar"]]
    sureler = adim["sureler"]
    kaynak = S._yerel_yol(adim["kaynak"])
    ses = bool(adim.get("ses")) and kaynak and kaynak.exists() and _ses_var(kaynak)
    W, H = _boyut(videolar[0])
    W, H = W - W % 2, H - H % 2
    fps = _fps(videolar[0])
    toplam = round(sum(sureler), 3)
    model_sesi = not ses and all(_ses_var(v) for v in videolar)
    girdiler, filtre, etiket = [], [], []
    for n, (v, d) in enumerate(zip(videolar, sureler)):
        girdiler += ["-i", str(v)]
        # her parça kaynak parçanın süresine hizalanır (kısa gelirse son kare uzatılır): ses senkronu korunur
        filtre.append(f"[{n}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,"
                      f"setsar=1,fps={fps:.3f},tpad=stop_mode=clone:stop_duration={d:.3f},trim=duration={d:.3f},"
                      f"setpts=PTS-STARTPTS[v{n}]")
        etiket.append(f"[v{n}]")
        if model_sesi:
            filtre.append(f"[{n}:a]aresample=48000,apad,atrim=duration={d:.3f},asetpts=PTS-STARTPTS[a{n}]")
            etiket.append(f"[a{n}]")
    filtre.append("".join(etiket) + f"concat=n={len(videolar)}:v=1:a={1 if model_sesi else 0}" +
                  ("[v][a]" if model_sesi else "[v]"))
    hedef = S.CIKTI / f"{iid}_donustur.mp4"
    arg = ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", *girdiler]
    if ses:
        arg += ["-i", str(kaynak)]
    arg += ["-filter_complex", ";".join(filtre), "-map", "[v]"]
    if ses:
        arg += ["-map", f"{len(videolar)}:a:0", "-c:a", "aac", "-b:a", "192k"]
    elif model_sesi:
        arg += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    arg += ["-t", f"{toplam:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(hedef)]
    _calistir(*arg, zaman=900)
    return [{"yol": f"/veri/ciktilar/{hedef.name}", "tip": "video/mp4"}]


S.YEREL_ISLEMLER["donustur_son"] = _son


# --- Kalite: büyüt (daha ucuz) -------------------------------------------------------------
class BuyutIstek(BaseModel):
    is_id: str
    model: str = "ucuz"      # ucuz | omni | seedvr
    cozunurluk: str = "1080p"


@router.post("/api/donustur/buyut")
def buyut(i: BuyutIstek):
    r = S._sql("SELECT * FROM isler WHERE id=?", (i.is_id,), tek=True)
    if not r or r["durum"] != "tamamlandi":
        raise HTTPException(400, "Büyütülecek tamamlanmış iş bulunamadı.")
    video = next((d["yol"] for d in json.loads(r["dosyalar"] or "[]") if (d.get("tip") or "").startswith("video")), None)
    if not video:
        raise HTTPException(400, "Bu işte video yok.")
    p = _yerel(video)
    b = DG.video_bilgi(p)
    ses = _ses_var(p)
    cz = i.cozunurluk if i.cozunurluk in ("720p", "1080p", "1440p", "2160p", "4k") else "1080p"
    adaylar = []
    for mid, m in BUYUTME.items():
        if i.model not in ("ucuz", mid) or b["sure"] > m["max"]:
            continue
        if mid == "omni":
            g = {"video_url": video, "resolution": "4k" if cz in ("2160p", "4k", "1440p") else cz}
        else:
            g = {"video_url": video, "upscale_mode": "target", "target_resolution": "2160p" if cz == "4k" else cz}
        f = fk.fiyat_tahmin(m["endpoint"], {**g, "resolution": cz if mid == "seedvr" else g["resolution"], "duration": b["sure"]})
        adaylar.append((f.get("tutar") if f.get("tutar") is not None else 9e9, mid, m, g))
    if not adaylar:
        raise HTTPException(400, "Bu video için uygun büyütme modeli yok (Omni en fazla 15 sn).")
    _, mid, m, g = min(adaylar, key=lambda x: x[0])
    adimlar = [{"tur": "fal", "endpoint": m["endpoint"], "girdi": g, "ad": f"{m['ad']} → {cz}",
                "fiyat_girdi": {"duration": b["sure"], "resolution": cz}}]
    if ses:
        adimlar.append({"tur": "yerel", "islem": "donustur_son", "ad": "Sesi geri koy (ücretsiz)", "parcalar": [0],
                        "sureler": [b["sure"]], "kaynak": video, "ses": True})
    ek = json.loads(r["ek"] or "{}").get("donustur") or {}
    return S.zincir_teklif(f"Büyüt ({cz}): {r['baslik'] or ''}"[:80], adimlar, {"donustur": {
        **ek, "kaynak": ek.get("kaynak") or video, "mod": "buyut", "onceki": i.is_id}})


# --- Stil kütüphanesi -----------------------------------------------------------------------
@router.get("/api/donustur/stiller")
def stiller():
    hazir, kullanici = _stiller()
    return {"hazir": hazir, "kullanici": kullanici}


STIL_SISTEM = """You are a visual style analyst for video restyling. Study the attached reference images and describe their SHARED visual style so a video model can re-render any footage in that style.
Write ONE English style description of 40-80 words: medium and rendering technique, line / brush / texture quality, color palette, lighting and contrast, level of detail and any distinctive treatment. Never describe the subjects, people, objects or story in the images - only the look.
Return ONLY JSON: {"prompt": "<english style description>", "ozet": "<max 12 words in Turkish>"}"""


class StilIstek(BaseModel):
    ad: str
    gorseller: list[str]


@router.post("/api/donustur/stiller")
def stil_olustur(i: StilIstek):
    ad = i.ad.strip()[:40]
    if not ad:
        raise HTTPException(400, "Stile bir ad ver.")
    if not 3 <= len(i.gorseller) <= 5:
        raise HTTPException(400, "Kendi stilin için 3–5 görsel yükle.")
    for g in i.gorseller:
        _yerel(g, "Görsel")
    sahte = json.dumps({"prompt": f"Sahte stil tarifi ({len(i.gorseller)} görsel): hand-crafted illustration look, warm "
                                  "muted palette, soft grain, visible brush texture, gentle rim light.",
                        "ozet": "Sahte: sıcak tonlu el yapımı illüstrasyon"}, ensure_ascii=False)
    r = A.sor(STIL_SISTEM, [{"rol": "user", "metin": f"Style name: {ad}. Describe the shared style of these "
                                                     f"{len(i.gorseller)} images.", "gorseller": i.gorseller}],
              sahte=lambda: sahte)
    try:
        j = json_nesne(r["metin"])
        prompt, ozet = str(j.get("prompt") or "").strip(), str(j.get("ozet") or "").strip()
    except ValueError:
        prompt, ozet = r["metin"].strip(), ""
    if len(prompt) < 10:
        raise HTTPException(502, "Abonelik modeli stil tarifi yazamadı, tekrar dene.")
    _, kullanici = _stiller()
    yeni = {"id": "k-" + uuid.uuid4().hex[:8], "ad": ad, "prompt": prompt[:900], "aciklama": ozet[:120] or "Kendi stilin",
            "gorseller": i.gorseller, "kullanici": True, "simge": "🖌", "olusturma": S._simdi(),
            "saglayici": f"{r['saglayici']}/{r['model']}"}
    kullanici = [x for x in kullanici if x["ad"] != ad]
    kullanici.insert(0, yeni)
    KULLANICI_STIL.write_text(json.dumps(kullanici, ensure_ascii=False, indent=1))
    return yeni


@router.delete("/api/donustur/stiller/{sid}")
def stil_sil(sid: str):
    _, kullanici = _stiller()
    kalan = [x for x in kullanici if x["id"] != sid]
    if len(kalan) == len(kullanici):
        raise HTTPException(404, "Stil yok (hazır stiller silinemez).")
    KULLANICI_STIL.write_text(json.dumps(kalan, ensure_ascii=False, indent=1))
    return {"ok": True}


# --- Otomatik: abonelik modeli mod/model/prompt önerir (ücretsiz) ---------------------------------
ONERI_SISTEM = """You plan video-to-video transformations (like Higgsfield Genjutsu). The user gives frames of a SOURCE video clip, optional reference images and a short wish (often Turkish).
Choose ONE mode:
- "hareket": motion transfer - keep the motion/camera/timing, build a new character and/or a new world.
- "nesne": object swap - change only one targeted person / product / clothing / text, everything else identical.
- "stil": restyle every frame (anime, clay, watercolor...), motion and composition unchanged.
Then choose ONE model id from this list (must support the mode, respect duration and reference limits):
{modeller}
Write the production prompt in English (keep @labels like @Ayse exactly as written). Say explicitly what changes and what must stay identical (motion, camera, timing, other people, background). Keep it under 90 words.
Return ONLY JSON: {{"mod": "...", "model": "...", "prompt": "...", "gerekce": "<1-2 short Turkish sentences why>"}}"""


class OneriIstek(BaseModel):
    video: str
    bas: float | None = None
    son: float | None = None
    istek: str
    karakterler: list[str] = []
    referanslar: list[dict] = []


@router.post("/api/donustur/oneri")
def oneri(i: OneriIstek):
    if not i.istek.strip():
        raise HTTPException(400, "Ne istediğini kısaca yaz.")
    p = _yerel(i.video)
    b = DG.video_bilgi(p)
    bas, son, sure = _aralik(b, i.bas, i.son)
    kareler = []
    for n in range(5):
        z = bas + sure * (n + 0.5) / 5
        kareler.append(_veri_yolu(_kare(p, z, DON / "kareler" / f"{_ozet(p, p.stat().st_mtime, round(z, 2))}.jpg")))
    kisiler = S.etiketli_karakterler(i.istek, i.karakterler)
    ref_gorsel, ref_satir = [], []
    for kid in kisiler[:3]:
        k = S._karakter_oku(kid)
        if k["gorseller"]:
            ref_gorsel.append(k["gorseller"][0])
            ref_satir.append(f"Image {len(kareler) + len(ref_gorsel)}: identity photo of @{S.etiket_adi(k['ad'])}")
    for r in (i.referanslar or [])[:3]:
        ref_gorsel.append(r["yol"])
        ref_satir.append(f"Image {len(kareler) + len(ref_gorsel)}: {Y.ROL_ADI.get(r.get('rol'), 'reference')}")
    modeller = "\n".join(f"- {mid}: {m['ad']}; modes={','.join(m['modlar'])}; source {m['min']}-{m['max']:g}s "
                         f"(longer clips are split automatically); reference images: {m['ref_en_fazla']}"
                         + ("; one identity photo per person, replaces people only" if m.get("kisi_modu") else "")
                         for mid, m in MODELLER.items())
    metin = (f"Source clip: {sure:g} s, {b['genislik']}x{b['yukseklik']}. Images 1-{len(kareler)}: frames of the source clip "
             "in time order.\n" + "\n".join(ref_satir) + f"\n\nUser wish: {i.istek.strip()}")

    def sahte():
        mod = "stil" if re.search(r"stil|anime|çizgi|cizgi|kil|suluboya|style", i.istek, re.I) else (
            "hareket" if kisiler else "nesne")
        return json.dumps({"mod": mod, "model": ONERILEN[mod],
                           "prompt": f"Sahte öneri: {i.istek.strip()[:120]}. Keep the motion, camera and timing identical.",
                           "gerekce": "Sahte mod: anahtar kelimeye göre seçildi."}, ensure_ascii=False)
    r = A.sor(ONERI_SISTEM.format(modeller=modeller), [{"rol": "user", "metin": metin, "gorseller": kareler + ref_gorsel}],
              sahte=sahte)
    try:
        j = json_nesne(r["metin"])
    except ValueError:
        raise HTTPException(502, "Abonelik modelinin cevabı okunamadı, tekrar dene.")
    mod = j.get("mod") if j.get("mod") in ("hareket", "nesne", "stil") else "nesne"
    model = j.get("model") if j.get("model") in MODELLER and mod in MODELLER[j.get("model")]["modlar"] else ONERILEN[mod]
    m = MODELLER[model]
    if (m["ref_en_fazla"] == 0 and ref_gorsel) or sure < m["min"]:
        model = ONERILEN[mod]
    return {"mod": mod, "model": model, "prompt": str(j.get("prompt") or i.istek).strip(),
            "gerekce": str(j.get("gerekce") or "").strip(), "kareler": kareler,
            "saglayici": f"{r['saglayici']}/{r['model']}", "sure_sn": r["sure_sn"]}


# --- Hareket kütüphanem ---------------------------------------------------------------------------
HAREKET_LISTE = HAREKET / "hareketler.json"


def _hareketler():
    return json.loads(HAREKET_LISTE.read_text()) if HAREKET_LISTE.exists() else []


@router.get("/api/donustur/hareketler")
def hareketler():
    return _hareketler()


class HareketIstek(BaseModel):
    ad: str
    video: str
    bas: float | None = None
    son: float | None = None


@router.post("/api/donustur/hareketler")
def hareket_kaydet(i: HareketIstek):
    ad = i.ad.strip()[:50]
    if not ad:
        raise HTTPException(400, "Harekete bir ad ver.")
    p = _yerel(i.video)
    b = DG.video_bilgi(p)
    bas, son, sure = _aralik(b, i.bas, i.son)
    hid = uuid.uuid4().hex[:10]
    v = _kes(p, bas, sure, HAREKET / f"{hid}.mp4")
    k = _kare(v, min(0.5, sure / 3), HAREKET / f"{hid}.jpg")
    yeni = {"id": hid, "ad": ad, "video": _veri_yolu(v), "kapak": _veri_yolu(k), "sure": sure, "olusturma": S._simdi()}
    liste = _hareketler()
    liste.insert(0, yeni)
    HAREKET_LISTE.write_text(json.dumps(liste, ensure_ascii=False, indent=1))
    return yeni


@router.delete("/api/donustur/hareketler/{hid}")
def hareket_sil(hid: str):
    liste = _hareketler()
    x = next((h for h in liste if h["id"] == hid), None)
    if not x:
        raise HTTPException(404, "Hareket yok.")
    for alan in ("video", "kapak"):
        y = S._yerel_yol(x[alan])
        if y and y.exists():
            y.unlink()
    HAREKET_LISTE.write_text(json.dumps([h for h in liste if h["id"] != hid], ensure_ascii=False, indent=1))
    return {"ok": True}
