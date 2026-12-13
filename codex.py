"""GPT Image'i ChatGPT planından kullan: resmi Codex CLI (`codex exec`), kullanıcının kendi `codex login` oturumuyla.

Banana Studio'nun api/_lib/codexImage.ts dosyasının Python uyarlaması (MIT). fal'a ücret gitmez; planın Codex
kullanım hakkından düşer. Fabrika Codex kimlik bilgilerini okumaz/iletmez: yalnızca auth.json'daki auth_mode'a bakar,
codex ikilisini kendi oturumuyla çalıştırır. İstem stdin'den gider (kabuk yok); çocuk sürece yalnızca izinli ortam
değişkenleri geçer, böylece OPENAI_API_KEY gibi anahtarlarla sessizce ücretli API'ye geçemez.
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from fastapi import APIRouter

import fal_katman as fk
import sunucu as S

router = APIRouter()

ZAMAN_ASIMI = 600   # çok referanslı kareler (8 resim) 5 dk’yı aşabiliyor
AYNI_ANDA = 2  # planın hız sınırına takılmamak için aynı anda en çok 2 Codex süreci
_SEMAFOR = threading.Semaphore(AYNI_ANDA)
_CALISAN = {}  # anahtar -> {"bitti": bool, "dosyalar": [...], "hata": str}
_KILIT = threading.Lock()

IZINLI_ORTAM = ["HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "CODEX_HOME",
                "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy",
                "SSL_CERT_FILE", "SSL_CERT_DIR"]
ADAY_KLASORLER = ["/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local/bin"),
                  str(Path.home() / ".npm-global/bin"), str(Path.home() / ".bun/bin"), str(Path.home() / ".volta/bin")]


def _codex_ev():
    return Path(os.environ.get("CODEX_HOME", "").strip() or Path.home() / ".codex")


def ikili():
    for k in os.environ.get("PATH", "").split(os.pathsep) + ADAY_KLASORLER:
        p = Path(k) / "codex"
        if k and p.is_file():
            return str(p)
    return None


def chatgpt_girisi():
    """Yalnızca giriş türüne bakar; jeton/anahtar okunmaz."""
    try:
        return json.loads((_codex_ev() / "auth.json").read_text()).get("auth_mode") == "chatgpt"
    except Exception:
        return False


def durum():
    if fk.SAHTE:
        return {"hazir": True, "sahte": True, "mesaj": "Sahte mod: Codex çağrılmaz."}
    b = ikili()
    if not b:
        return {"hazir": False, "mesaj": "Codex CLI bulunamadı (npm i -g @openai/codex)."}
    if not chatgpt_girisi():
        return {"hazir": False, "mesaj": "Terminalde `codex login` ile ChatGPT hesabına gir."}
    return {"hazir": True, "mesaj": "ChatGPT planı bağlı."}


def _ortam(b):
    env = {k: os.environ[k] for k in IZINLI_ORTAM if os.environ.get(k)}
    # npm kurulumunda codex bir Node betiği: node da PATH'te olmalı
    node = shutil.which("node")
    env["PATH"] = os.pathsep.join(dict.fromkeys([str(Path(b).parent)] + ([str(Path(node).parent)] if node else [])
                                                + ADAY_KLASORLER + ["/usr/bin", "/bin"]))
    return env


def istem(prompt, oran, gorsel_sayisi):
    satirlar = [
        (f"Use your built-in image generation tool to create exactly one image. {gorsel_sayisi} image"
         f"{' is' if gorsel_sayisi == 1 else 's are'} attached in order as Image 1"
         f"{f'–Image {gorsel_sayisi}' if gorsel_sayisi > 1 else ''}; use them as the request describes.")
        if gorsel_sayisi else "Use your built-in image generation tool to create exactly one image.",
        "Do not write code, run commands, edit files or call any API. Generate the image with the tool, then reply with one short sentence.",
        f"Canvas: {oran} aspect ratio." if oran else "",
        "", "Image request:", prompt,
    ]
    return "\n".join(s for s in satirlar if s != "")


def _bir_gorsel(b, prompt, oran, gorseller, klasor):
    arg = [b, "exec", "--ignore-user-config", "--skip-git-repo-check", "--sandbox", "read-only", "--json",
           "--cd", klasor]
    for g in gorseller:
        arg += ["--image", g]
    arg.append("-")
    p = subprocess.run(arg, input=istem(prompt, oran, len(gorseller)), capture_output=True, text=True,
                       timeout=ZAMAN_ASIMI, env=_ortam(b))
    thread, mesaj, hata, son_hata = "", "", "", ""
    for satir in p.stdout.splitlines():
        try:
            o = json.loads(satir)
        except ValueError:
            continue
        if o.get("type") == "thread.started":
            thread = str(o.get("thread_id") or "")
        elif o.get("type") == "item.completed" and (o.get("item") or {}).get("type") == "agent_message":
            mesaj = str(o["item"].get("text") or "")
        elif o.get("type") == "turn.failed":
            hata = str((o.get("error") or {}).get("message") or "Codex hata bildirdi.")
        elif o.get("type") == "error":
            son_hata = str(o.get("message") or "")
    if hata:
        raise RuntimeError(f"Codex: {hata}")
    if p.returncode != 0:
        raise RuntimeError(f"Codex çıkış kodu {p.returncode}: {son_hata or p.stderr.strip()[-300:]}")
    if not thread.replace("-", "").isalnum():
        raise RuntimeError("Codex oturum bildirmedi.")
    cikti = _codex_ev() / "generated_images" / thread
    dosyalar = sorted([f for f in cikti.glob("*") if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")],
                      key=lambda f: f.stat().st_mtime, reverse=True) if cikti.exists() else []
    if not dosyalar:
        raise RuntimeError(f"Codex görsel üretmeden bitti. {mesaj}".strip())
    return dosyalar[0]


def _sahte_gorsel(hedef, n, oran=None):
    boyut = fk.sahte_boyut(oran or "", 768, "768x512")   # istenen orana uysun (dik film → dik kare)
    fk._ffmpeg("-f", "lavfi", "-i", f"color=c=0x{(0x2a6f97 + n * 0x203040) & 0xFFFFFF:06x}:s={boyut}", "-frames:v", "1",
               str(hedef))


def _calistir(anahtar, iid, adim):
    sonuc = {"bitti": False}
    try:
        with _SEMAFOR:
            dosyalar = []
            adim_no = anahtar.rsplit(":", 1)[-1]   # zincirde kaçıncı adım: her adım kendi dosyasına yazsın (üst üste yazmasın)
            for n in range(adim.get("adet", 1)):
                hedef = S.CIKTI / (f"{iid}_codex_{n}.png" if adim_no == "0" else f"{iid}_a{adim_no}_codex_{n}.png")
                if fk.SAHTE:
                    time.sleep(0.5)
                    _sahte_gorsel(hedef, n, adim.get("oran"))
                else:
                    b = ikili()
                    if not b or not chatgpt_girisi():
                        raise RuntimeError(durum()["mesaj"])
                    with tempfile.TemporaryDirectory(prefix="fabrika-codex-") as klasor:
                        gorseller = []
                        for i, y in enumerate(adim.get("gorseller") or []):
                            kaynak = S._yerel_yol(y)
                            if not kaynak or not kaynak.exists():
                                raise RuntimeError(f"Referans görsel bulunamadı: {y}")
                            kopya = Path(klasor) / f"image-{i + 1}{kaynak.suffix.lower() or '.png'}"
                            shutil.copy(kaynak, kopya)
                            gorseller.append(str(kopya))
                        uretilen = _bir_gorsel(b, adim["prompt"], adim.get("oran"), gorseller, klasor)
                        hedef = hedef.with_suffix(uretilen.suffix.lower())
                        shutil.copy(uretilen, hedef)
                tip = "image/jpeg" if hedef.suffix in (".jpg", ".jpeg") else f"image/{hedef.suffix[1:]}"
                dosyalar.append({"yol": f"/veri/ciktilar/{hedef.name}", "tip": tip})
            sonuc["dosyalar"] = dosyalar
    except subprocess.TimeoutExpired:
        sonuc["hata"] = f"Codex {ZAMAN_ASIMI} sn içinde bitiremedi."
    except Exception as e:
        sonuc["hata"] = str(e)[:500]
    sonuc["bitti"] = True
    with _KILIT:
        _CALISAN[anahtar] = sonuc


def codex_gorsel(iid, adim, ciktilar):
    """Yerel adım: ilk çağrıda arka planda başlatır, bitene kadar None döner (takipçi donmaz)."""
    anahtar = f"{iid}:{len(ciktilar)}"
    with _KILIT:
        d = _CALISAN.get(anahtar)
        if d is None:
            _CALISAN[anahtar] = {"bitti": False}
            threading.Thread(target=_calistir, args=(anahtar, iid, adim), daemon=True).start()
            return None
        if not d["bitti"]:
            return None
        _CALISAN.pop(anahtar)
    if d.get("hata"):
        raise RuntimeError(d["hata"])
    return d["dosyalar"]


def adim(prompt, oran, gorseller, adet):
    return {"tur": "yerel", "islem": "codex_gorsel", "ad": "GPT Image · ChatGPT planı (fal ücreti yok)",
            "prompt": prompt, "oran": oran, "gorseller": list(gorseller or []), "adet": max(1, min(int(adet or 1), 4))}


S.YEREL_ISLEMLER["codex_gorsel"] = codex_gorsel


@router.get("/api/codex/durum")
def durum_api():
    return durum()
