"""Basit mod (ürün videosu / kapak / tarifler) kart örnek görselleri. Codex (ChatGPT planı) ile, $0.
Kullanım: .venv/bin/python araclar/basit_ornekler_c.py   (var olanları atlar)"""
import os, sys, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("FABRIKA_VERI", str(Path(__file__).resolve().parent.parent / "veri"))
import sunucu  # noqa: E402,F401  (önce sunucu: döngüsel içe aktarma)
import codex  # noqa: E402

HEDEF = Path(__file__).resolve().parent.parent / "arayuz" / "ornek"
HEDEF.mkdir(parents=True, exist_ok=True)
URUN = "a small amber glass serum bottle with a plain white label"
KISI = "a friendly woman in her late twenties with shoulder-length brown hair and a beige sweater"
SELFIE = f"Authentic smartphone selfie video frame, {KISI}"
isler = [
    # Ürün videosu: biçimler (ugc.py SABLONLAR)
    ("urun", "inceleme", f"{SELFIE} holding {URUN} up next to her face toward the camera, mid-sentence, natural smile, bright living room."),
    ("urun", "kutu", f"{SELFIE} opening a small cardboard delivery box and lifting out {URUN}, excited surprised face, tissue paper visible."),
    ("urun", "tavsiye", f"{SELFIE} sitting relaxed on a sofa, talking warmly to the camera like to a close friend, holding {URUN} at chest height."),
    ("urun", "ogretici", f"{SELFIE} demonstrating: putting one drop from {URUN} onto the back of her hand, the product clearly visible, explaining."),
    ("urun", "tepki", f"{SELFIE} with a surprised delighted expression, one hand on her cheek, holding {URUN}, mouth open in amazement."),
    # Ürün videosu: ortamlar
    ("ortam", "salon", f"{SELFIE} holding {URUN} in a cozy bright apartment living room with plants and a sofa."),
    ("ortam", "mutfak", f"{SELFIE} holding {URUN} in a clean modern home kitchen with morning window light."),
    ("ortam", "banyo", f"{SELFIE} holding {URUN} in front of a bathroom mirror with white tiles and soft light."),
    ("ortam", "araba", f"{SELFIE} holding {URUN} sitting in the driver's seat of a parked car, daylight through the windows."),
    ("ortam", "sokak", f"{SELFIE} holding {URUN} walking on a sunny city sidewalk with cafes behind her."),
    ("ortam", "ofis", f"{SELFIE} holding {URUN} at a desk in a bright modern office with a laptop."),
    # Kapak / fikir: ne için?
    ("amac", "youtube", "A finished YouTube thumbnail: a surprised young man pointing at a giant red question mark, bold yellow headline text 'BU NE?', high contrast, vivid colors."),
    ("amac", "instagram", "A stylish Instagram post photo: aesthetic flat lay of a latte, a croissant and a notebook on a pastel pink table, top-down, soft light."),
    ("amac", "reklam", "A premium advertising image: a white running sneaker floating above a wet black surface with dramatic rim lighting and splashes, studio product ad."),
    ("amac", "serbest", "A whimsical digital illustration of a small fox in an astronaut suit sitting on the moon looking at a colorful earth."),
    # Hazır tarifler
    ("tarif", "01-urun-elde-ugc", f"{SELFIE} holding {URUN} close to the camera, smiling, in a bright modern apartment kitchen, vertical selfie look."),
    ("tarif", "02-karakter-sahnede", f"Cinematic photo of {KISI} walking through a busy night market with neon lights, shallow depth of field, 35mm film look."),
    ("tarif", "04-urun-bullet-time", "A perfume bottle floating in mid-air with water splashes frozen around it, premium commercial lighting, dark background, motion-blur trails suggesting a 360 camera sweep."),
    ("tarif", "05-konusan-klip", "Smartphone selfie video frame of a cheerful young man with curly hair looking into the camera and talking, mouth open mid-word, casual room, natural light."),
]


def uret(tur, sid, prompt):
    hedef = HEDEF / f"{tur}_{sid}.jpg"
    if hedef.exists():
        return f"var  {hedef.name}"
    with tempfile.TemporaryDirectory() as k:
        try:
            f = codex._bir_gorsel(codex.ikili(), prompt + " Wide 16:10 framing, photorealistic unless stated otherwise, no watermark.", "16:10", [], k)
        except Exception as e:
            return f"HATA {hedef.name}: {str(e)[:150]}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-vf", "scale=480:-2", "-q:v", "4", str(hedef)], check=True)
    return f"ok   {hedef.name}"


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as h:
        for r in h.map(lambda x: uret(*x), isler):
            print(r, flush=True)
