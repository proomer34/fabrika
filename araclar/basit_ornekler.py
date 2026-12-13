"""Basit mod kartları için örnek görseller: aynı sahne, her stilde / her ışıkta. Codex (ChatGPT planı) ile, $0.
Kullanım: .venv/bin/python araclar/basit_ornekler.py   (var olanları atlar)"""
import os, sys, shutil, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("FABRIKA_VERI", str(Path(__file__).resolve().parent.parent / "veri"))
import sunucu  # noqa: E402,F401  (önce sunucu: döngüsel içe aktarma)
import basit, codex  # noqa: E402

HEDEF = Path(__file__).resolve().parent.parent / "arayuz" / "ornek"
HEDEF.mkdir(parents=True, exist_ok=True)
SAHNE = "A young woman with a red scarf sitting at a small cafe table by a big window, holding a cup of coffee, a bicycle visible outside"
isler = [("stil", s["id"], f"{SAHNE}. Style: {s['ek']}.") for s in basit.STILLER]
isler += [("isik", s["id"], f"{SAHNE}. Photorealistic photo. Lighting: {s['ek']}.") for s in basit.ISIKLAR]


def uret(tur, sid, prompt):
    hedef = HEDEF / f"{tur}_{sid}.jpg"
    if hedef.exists():
        return f"var  {hedef.name}"
    with tempfile.TemporaryDirectory() as k:
        try:
            f = codex._bir_gorsel(codex.ikili(), prompt + " Wide 16:10 framing, no text.", "16:10", [], k)
        except Exception as e:
            return f"HATA {hedef.name}: {str(e)[:150]}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-vf", "scale=480:-2", "-q:v", "4", str(hedef)], check=True)
    return f"ok   {hedef.name}"


with ThreadPoolExecutor(2) as h:
    for r in h.map(lambda x: uret(*x), isler):
        print(r, flush=True)
