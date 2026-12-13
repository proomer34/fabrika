"""YouTube referansı: videoyu oku (yt-dlp + ffmpeg, ücretsiz) → metin modeli brief çıkarır → beyin fırtınası.

Banana Studio bunu YouTube Data API + Gemini ile yapıyor; burada ek anahtar gerekmez: başlık/açıklama/altyazı ve birkaç
kare yerelde alınır, görsel okuyabilen metin modeli (fal openrouter/router/vision) özeti yazar.
"""
import json
import re
import shutil
import subprocess

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import fal_katman as fk
import sunucu as S
import yaratici as Y
from ayikla import json_nesne

router = APIRouter()
YT = S.VERI / "youtube"
KARE_SAYISI = 6
METIN_SINIRI = 9000
_ID = re.compile(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([A-Za-z0-9_-]{11})")


def video_id(url):
    m = _ID.search(url or "")
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", (url or "").strip()):
        return url.strip()
    raise HTTPException(400, "Geçerli bir YouTube video linki değil.")


def _calis(*args, zaman=90):
    r = subprocess.run(list(args), capture_output=True, text=True, timeout=zaman, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout)[-400:])
    return r.stdout


def _vtt_metin(yol):
    satir, son = [], ""
    for l in yol.read_text(errors="ignore").splitlines():
        if "-->" in l or l.startswith(("WEBVTT", "Kind:", "Language:")) or not l.strip():
            continue
        l = re.sub(r"<[^>]+>", "", l).strip()
        if l and l != son:
            satir.append(l)
            son = l
    return " ".join(satir)


def _sahte_oku(vid, klasor):
    for n in range(KARE_SAYISI):
        fk._ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=640x360", "-frames:v", "1", "-vf", f"hue=h={n * 50}",
                   str(klasor / f"kare_{n}.jpg"))
    shutil.copy(klasor / "kare_0.jpg", klasor / "kapak.jpg")
    return {"id": vid, "baslik": "Sahte video: ehliyet sınavı sırları", "kanal": "Sahte Kanal", "kanal_url": "",
            "sure": 600, "aciklama": "Sahte açıklama", "metin": "Merhaba arkadaşlar bugün ehliyet sınavını anlatıyorum.",
            "izlenme": 1000}


@router.post("/api/youtube/oku")
def oku(govde: dict):
    vid = video_id(govde.get("url"))
    klasor = YT / vid
    bilgi_yol = klasor / "bilgi.json"
    if bilgi_yol.exists() and not govde.get("yenile"):
        return json.loads(bilgi_yol.read_text())
    klasor.mkdir(parents=True, exist_ok=True)
    if fk.SAHTE:
        b = _sahte_oku(vid, klasor)
    else:
        url = f"https://www.youtube.com/watch?v={vid}"
        try:
            j = json.loads(_calis("yt-dlp", "--no-warnings", "--extractor-args", "youtube:lang=tr", "--skip-download", "-J", url))
        except Exception as e:
            raise HTTPException(502, f"Video bilgisi alınamadı: {str(e)[-200:]}")
        b = {"id": vid, "baslik": j.get("title", ""), "kanal": j.get("channel") or j.get("uploader", ""),
             "kanal_url": j.get("channel_url", ""), "sure": j.get("duration") or 0,
             "aciklama": (j.get("description") or "")[:3000], "izlenme": j.get("view_count"), "metin": ""}
        # altyazı: önce videonun dili, sonra tr, en (otomatik altyazı dahil); 429 olursa metinsiz devam
        dil = (j.get("language") or "tr").split("-")[0]
        for d in dict.fromkeys([dil, "tr", "en"]):
            try:
                _calis("yt-dlp", "--no-warnings", "--skip-download", "--write-subs", "--write-auto-subs",
                       "--sub-langs", f"{d}.*,{d}", "--sub-format", "vtt", "-o", str(klasor / "altyazi.%(ext)s"), url)
            except Exception:
                continue
            vtt = sorted(klasor.glob("altyazi*.vtt"))
            if vtt:
                b["metin"] = _vtt_metin(vtt[0])[:METIN_SINIRI]
                break
        # kapak
        kapak = j.get("thumbnail") or f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg"
        try:
            S._indir(kapak, klasor / "kapak_ham")
            ham = next(klasor.glob("kapak_ham.*"))
            fk._ffmpeg("-i", str(ham), str(klasor / "kapak.jpg"))
        except Exception:
            pass
        # kareler: videoyu indirmeden akış adresinden belirli anlara atla
        try:
            akis = _calis("yt-dlp", "--no-warnings", "-f", "bv*[height<=480]/b[height<=480]/worst", "-g", url).split("\n")[0]
            sure = b["sure"] or 60
            for n in range(KARE_SAYISI):
                t = sure * (n + 1) / (KARE_SAYISI + 1)
                fk._ffmpeg("-ss", f"{t:.1f}", "-i", akis, "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "4",
                           str(klasor / f"kare_{n}.jpg"))
        except Exception as e:
            b["uyari"] = f"Kareler alınamadı ({str(e)[-120:]}); analiz başlık/metin/kapak ile yapılır."
    b["kapak"] = f"/veri/youtube/{vid}/kapak.jpg" if (klasor / "kapak.jpg").exists() else None
    b["kareler"] = [f"/veri/youtube/{vid}/{f.name}" for f in sorted(klasor.glob("kare_*.jpg"))]
    b["metin_uzunlugu"] = len(b.get("metin") or "")
    bilgi_yol.write_text(json.dumps(b, ensure_ascii=False))
    return b


@router.post("/api/youtube/kanal-kapaklari")
def kanal_kapaklari(govde: dict):
    """Kanalın son videolarının kapakları (stil referansı ve YouTube önizlemesi için). Ücretsiz."""
    kanal_url = govde.get("kanal_url") or ""
    adet = max(1, min(int(govde.get("adet") or 6), 12))
    if fk.SAHTE:
        sonuc = []
        for n in range(adet):
            y = YT / "_sahte_kanal" / f"k{n}.jpg"
            y.parent.mkdir(parents=True, exist_ok=True)
            if not y.exists():
                fk._ffmpeg("-f", "lavfi", "-i", "testsrc2=s=640x360", "-frames:v", "1", "-vf", f"hue=h={n * 60}", str(y))
            sonuc.append({"id": f"sahte{n}", "baslik": f"Sahte video {n + 1}", "kapak": f"/veri/youtube/_sahte_kanal/{y.name}"})
        return sonuc
    if not kanal_url.startswith("https://www.youtube.com/"):
        raise HTTPException(400, "Kanal adresi yok.")
    try:
        out = _calis("yt-dlp", "--no-warnings", "--extractor-args", "youtube:lang=tr", "--flat-playlist", "--playlist-end", str(adet), "-J",
                     kanal_url.rstrip("/") + "/videos")
    except Exception as e:
        raise HTTPException(502, f"Kanal okunamadı: {str(e)[-200:]}")
    sonuc = []
    for e in (json.loads(out).get("entries") or [])[:adet]:
        vid = e.get("id")
        if not vid:
            continue
        hedef = YT / "_kanal" / vid
        hedef.parent.mkdir(parents=True, exist_ok=True)
        if not list(hedef.parent.glob(vid + ".*")):
            try:
                S._indir(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", hedef)
            except Exception:
                continue
        dosya = next(hedef.parent.glob(vid + ".*"))
        sonuc.append({"id": vid, "baslik": e.get("title", ""), "kapak": f"/veri/youtube/_kanal/{dosya.name}"})
    return sonuc


class BriefIstek(BaseModel):
    id: str
    karakterler: list[str] = []
    notlar: str = ""
    metin_modeli: str | None = None


BRIEF_TALIMATI = """YOUTUBE BRIEF
You analyse one published YouTube episode to plan NEW thumbnail concepts for it. You receive the title, description, a transcript excerpt, the current cover and frames sampled across the video. Describe only what the evidence supports: do not invent results, winners, quotes, injuries or events. Separate the host from guests. Prices, counts and stakes must match the evidence.
Write in the language of the episode (Turkish if the episode is Turkish).
Return only valid JSON, no code fences:
{"ozet": "<2-3 sentence summary of the episode>",
 "vaat": "<the episode's main promise / hook in one sentence>",
 "kisiler": ["<role or name of each person who matters for the cover>"],
 "anlar": ["<3-5 visually strong moments from the frames/transcript>"],
 "brief": "<a ready-to-use brief for thumbnail brainstorming: the promise, who appears (use the @labels of the selected people if any), the visual hook options, and a short headline idea (max 4 words) in the episode language>"}"""


@router.post("/api/youtube/brief-teklif")
def brief_teklif(i: BriefIstek):
    i.karakterler = S.etiketli_karakterler(i.notlar, i.karakterler)
    b = oku({"url": i.id})
    gorseller = ([b["kapak"]] if b.get("kapak") else []) + b.get("kareler", [])
    satirlar = []
    if b.get("kapak"):
        satirlar.append("Image 1: the episode's CURRENT cover (context only).")
    if b.get("kareler"):
        bas = 2 if b.get("kapak") else 1
        satirlar.append(f"Images {bas}-{bas + len(b['kareler']) - 1}: frames sampled in order across the video.")
    ref_url, ref_metni = Y.referanslar(i.karakterler, [], bas=len(gorseller))
    kullanici = "\n\n".join(x for x in [
        "\n".join(satirlar),
        ref_metni if ref_url else "",
        f"TITLE: {b['baslik']}\nCHANNEL: {b['kanal']}\nDURATION: {int(b['sure'] or 0) // 60} min",
        f"DESCRIPTION:\n{(b.get('aciklama') or '')[:1500]}",
        f"TRANSCRIPT EXCERPT:\n{b.get('metin') or '(no transcript available)'}",
        f"USER NOTES: {i.notlar}" if i.notlar.strip() else "",
    ] if x)
    adim = Y._llm_adimi("YouTube brief", BRIEF_TALIMATI, kullanici, gorseller + ref_url, Y._metin_modeli(i.metin_modeli), 1500)
    return S.zincir_teklif(f"YouTube brief: {b['baslik'][:50]}", [adim], {"yaratici": "youtube", "video": b["id"]})


@router.get("/api/youtube/brief/{iid}")
def brief_oku(iid: str):
    r = S._sql("SELECT * FROM isler WHERE id=?", (iid,), tek=True)
    if not r:
        raise HTTPException(404, "İş bulunamadı.")
    metin = next((d.get("metin") for d in json.loads(r["dosyalar"] or "[]") if d.get("metin")), None)
    if not metin:
        raise HTTPException(409, "Brief henüz hazır değil.")
    try:
        return json_nesne(metin)
    except ValueError as e:
        raise HTTPException(502, f"{e} Ham çıktı: {metin[:300]}")
