"""Alan düzenleme: teklif, rehber görsel, koruyucu birleştirme (seçim dışı piksel = kaynak)."""
import subprocess

import numpy as np
from PIL import Image


def calistir(c, kontrol, teklif_onay, bekle, ctx):
    veri = ctx["veri"]
    kaynak = veri / "_girdi" / "kaynak_duzen.png"
    kaynak.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=800x450",
                    "-frames:v", "1", str(kaynak)], check=True)
    yol = ctx["yukle"](kaynak)
    bolge = {"katmanlar": [
        {"tur": "dikdortgen", "x": 0.1, "y": 0.2, "w": 0.3, "h": 0.3},
        {"tur": "maske", "x": 0.6, "y": 0.5, "w": 0.3, "h": 0.4, "noktalar": [[0.6, 0.5], [0.9, 0.55], [0.75, 0.9]]},
    ]}
    t, is_ = teklif_onay(c, "/api/duzenle/teklif", {"kaynak": yol, "talimat": "sol kutuyu kırmızı top yap", "bolge": bolge,
                                                    "model": "nano-banana", "adet": 2, "karakterler": [ctx["kid"]]},
                         "alan düzenleme")
    if t:
        kontrol("2 adım: model + ücretsiz birleştirme", len(t["adimlar"]) == 2 and t["adimlar"][1]["tutar"] == 0, str(t["adimlar"]))
        kontrol("prompt: alan koordinatları + koruma + rehber",
                "Area 2" in t["prompt"] and "SOURCE PRESERVATION" in t["prompt"] and "red" in t["prompt"])
        kontrol("karakter referansı rehberden sonra numaralandı", "Image 3" in t["prompt"] or "Images 3-" in t["prompt"], t["prompt"][:600])
    if is_ and is_["durum"] == "tamamlandi":
        cikti = [d for d in is_["dosyalar"] if d.get("yol")]
        kontrol("2 birleştirilmiş çıktı", len(cikti) == 2)
        k = np.asarray(Image.open(kaynak).convert("RGB")).astype(int)
        o = np.asarray(Image.open(veri / cikti[0]["yol"][len("/veri/"):]).convert("RGB")).astype(int)
        kontrol("çıktı boyutu = kaynak boyutu", o.shape == k.shape, f"{o.shape} {k.shape}")
        disari = np.ones(k.shape[:2], bool)
        disari[int(0.2 * 450) - 1:int(0.5 * 450) + 1, int(0.1 * 800) - 1:int(0.4 * 800) + 1] = False
        disari[int(0.5 * 450) - 1:, int(0.6 * 800) - 1:int(0.9 * 800) + 1] = False
        kontrol("seçim dışındaki HER piksel kaynakla aynı", np.array_equal(k[disari], o[disari]),
                f"farklı piksel: {(k[disari] != o[disari]).any(axis=1).sum()}")
        ic = k[150:180, 150:250], o[150:180, 150:250]
        kontrol("seçim içi değişti", not np.array_equal(*ic))
        kontrol("ham model çıktısı da saklandı", all(d.get("ham") for d in cikti))
        kontrol("ek: düzenleme kaynağı kayıtlı (karşılaştırma için)", is_["ek"].get("duzenle", {}).get("kaynak") == yol)

    t = c.post("/api/duzenle/teklif", json={"kaynak": yol, "talimat": "renkleri sıcak yap", "model": "nano-banana"}).json()
    kontrol("bölgesiz = tek adım (bütün görsel)", len(t.get("adimlar") or []) == 0 and t["endpoint"].endswith("/edit"), str(t)[:200])
    r = c.post("/api/duzenle/teklif", json={"kaynak": yol, "talimat": "x", "model": "flux-schnell"})
    kontrol("düzenleme yapmayan model reddedildi", r.status_code == 400)
    r = c.post("/api/duzenle/teklif", json={"kaynak": "/veri/yok.png", "talimat": "x"})
    kontrol("olmayan kaynak reddedildi", r.status_code == 400)
    r = c.post("/api/duzenle/teklif", json={"kaynak": yol, "talimat": "x", "bolge": {"katmanlar": [{"tur": "maske", "x": 0}]}})
    kontrol("bozuk katman reddedildi", r.status_code == 400)
