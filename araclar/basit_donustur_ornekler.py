"""Basit mod "Videomu dönüştür" stil kartları: aynı araba sahnesinin 22 hazır stilde hâli. Codex (ChatGPT planı) ile, $0.
Kaynak kare: dönüştür örnek klibinin ilk karesi (araba, dağ yolu, gün batımı). Var olanları atlar.
Kullanım: .venv/bin/python araclar/basit_donustur_ornekler.py [kaynak_kare.jpg]"""
import json, os, sys, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
os.environ.setdefault("FABRIKA_VERI", str(KOK / "veri"))
import sunucu  # noqa: E402,F401  (önce sunucu: döngüsel içe aktarma)
import codex  # noqa: E402

HEDEF = KOK / "arayuz" / "ornek"
HEDEF.mkdir(parents=True, exist_ok=True)
KAYNAK = Path(sys.argv[1] if len(sys.argv) > 1 else KOK / "arayuz" / "ornek" / "donustur_kaynak.jpg")
SAHNE = ("Redraw Image 1 as the same scene with the same composition and camera angle: a small red car with suitcases on the "
         "roof driving away on a curvy mountain road at sunset, pine trees, a lake and mountains on the left.")
STILLER = json.loads((KOK / "tarifler" / "donustur" / "stiller.json").read_text())


def uret(s):
    hedef = HEDEF / f"donustur_{s['id']}.jpg"
    if hedef.exists():
        return f"var  {hedef.name}"
    with tempfile.TemporaryDirectory() as k:
        try:
            f = codex._bir_gorsel(codex.ikili(), f"{SAHNE} Render it fully in this style: {s['prompt']} Wide 16:10 framing, no text.",
                                  "16:10", [str(KAYNAK)], k)
        except Exception as e:
            return f"HATA {hedef.name}: {str(e)[:150]}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-vf", "scale=400:-2", "-q:v", "5", str(hedef)], check=True)
    return f"ok   {hedef.name}"


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as h:
        for r in h.map(uret, STILLER):
            print(r, flush=True)
