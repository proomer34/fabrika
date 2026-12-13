"""LLM çıktısı ayrıştırıcıları (bağımlılıksız, test edilebilir)."""
import json
import re


def fikirleri_ayikla(metin):
    """LLM çıktısından [{baslik, prompt}] listesi çıkarır (kod bloğu / fazladan yazıya dayanıklı)."""
    m = re.search(r"\[.*\]", metin or "", re.S)
    if not m:
        raise ValueError("Fikir listesi okunamadı.")
    veri = json.loads(m.group(0))
    sonuc = []
    for n, x in enumerate(veri):
        if isinstance(x, str):
            x = {"baslik": f"Fikir {n + 1}", "prompt": x}
        if isinstance(x, dict) and str(x.get("prompt", "")).strip():
            sonuc.append({"baslik": str(x.get("baslik") or f"Fikir {n + 1}")[:80], "prompt": str(x["prompt"]).strip()})
    if not sonuc:
        raise ValueError("Fikir listesi boş.")
    return sonuc


def json_nesne(metin):
    """LLM çıktısından ilk JSON nesnesini çıkarır (kod bloğu / fazladan yazıya dayanıklı)."""
    m = re.search(r"\{.*\}", metin or "", re.S)
    if not m:
        raise ValueError("JSON okunamadı.")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        raise ValueError("JSON bozuk.")
