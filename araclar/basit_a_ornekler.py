"""Basit mod "Resmimi değiştir" ve "Kişilerim" kartları için önce/sonra ve iyi/kötü fotoğraf örnekleri.
Codex (ChatGPT planı) ile, $0; fal'a hiçbir istek gitmez. Var olanları atlar.
Kullanım: .venv/bin/python araclar/basit_a_ornekler.py"""
import os, sys, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("FABRIKA_VERI", str(Path(__file__).resolve().parent.parent / "veri"))
import sunucu  # noqa: E402,F401  (önce sunucu: döngüsel içe aktarma)
import codex  # noqa: E402

HEDEF = Path(__file__).resolve().parent.parent / "arayuz" / "ornek"
HEDEF.mkdir(parents=True, exist_ok=True)
ONCE = HEDEF / "degistir_once.jpg"
KISI = HEDEF / "kisi_iyi.jpg"
SAHNE = ("A young woman in a yellow raincoat standing on a sunny cobblestone street, a red bicycle leaning on the wall "
         "to her right, a small potted plant on the left, colorful house facades behind her, photorealistic photo")
AYNI = "Use the attached image as the SOURCE. Keep everything else exactly the same (framing, person, lighting). "
ILK = [("degistir_once", SAHNE + ".", "3:2", []),
       ("kisi_iyi", "Photorealistic head-and-shoulders photo of a friendly 30 year old man with short dark hair, facing the "
        "camera, sharp focus, soft even daylight, plain light wall behind, single person.", "1:1", [])]
SONRA = [
    ("degistir_bolge", AYNI + "Only change the raincoat color from yellow to bright blue.", "3:2", [ONCE]),
    ("degistir_sil", AYNI + "Remove the red bicycle completely and fill the wall naturally.", "3:2", [ONCE]),
    ("degistir_ekle", AYNI + "Add a small golden retriever dog sitting next to her feet.", "3:2", [ONCE]),
    ("degistir_arkaplan", AYNI.replace("framing, person, lighting", "the woman, her pose and clothes") +
     "Replace only the background with a sunny sandy beach and the sea.", "3:2", [ONCE]),
    ("degistir_tarz", "Redraw the attached image as a soft watercolor painting, same composition.", "3:2", [ONCE]),
    ("degistir_benzer", "A new variation of the attached image: the same woman in the same yellow raincoat on the same "
     "street, but a different pose (walking, smiling, seen from a slightly different angle). Photorealistic.", "3:2", [ONCE]),
    ("degistir_kisi", AYNI + "Replace the woman with a middle-aged man with a grey beard wearing the same yellow raincoat.",
     "3:2", [ONCE]),
    ("kisi_bulanik", "The same man as the attached photo but the photo is very blurry and out of focus, motion blur.", "1:1", [KISI]),
    ("kisi_kalabalik", "A group photo of five friends at a party, the man from the attached photo is small among them, "
     "faces overlapping.", "1:1", [KISI]),
    ("kisi_karanlik", "The man from the attached photo standing in front of a bright window, strong backlight, his face "
     "almost completely dark silhouette.", "1:1", [KISI]),
    ("kisi_uzak", "The man from the attached photo seen from far away in a park, wearing big sunglasses and a cap, face "
     "tiny and hidden.", "1:1", [KISI]),
    ("kisi_aci", "Character reference sheet of exactly the same man from the attached photo: three views side by side on a "
     "light grey background - front view, three-quarter view, side profile. Photorealistic.", "3:2", [KISI]),
    ("kisi_ai", "Photorealistic studio portrait of a fictional 70 year old woman baker with white hair in a bun, warm smile, "
     "flour on her apron, front-facing, soft light, plain background.", "1:1", []),
]


def uret(ad, prompt, oran, girdi):
    hedef = HEDEF / f"{ad}.jpg"
    if hedef.exists():
        return f"var  {hedef.name}"
    with tempfile.TemporaryDirectory() as k:
        try:
            f = codex._bir_gorsel(codex.ikili(), prompt + " No text, no watermark.", oran, [str(g) for g in girdi], k)
        except Exception as e:
            return f"HATA {hedef.name}: {str(e)[:150]}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-vf", "scale=480:-2", "-q:v", "4", str(hedef)], check=True)
    return f"ok   {hedef.name}"


with ThreadPoolExecutor(2) as h:
    for r in h.map(lambda x: uret(*x), ILK):
        print(r, flush=True)
    for r in h.map(lambda x: uret(*x), SONRA):
        print(r, flush=True)
