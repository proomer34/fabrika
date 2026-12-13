"""Abonelikle metin modeli: Claude Code (`claude -p`, Claude aboneliği) veya Codex (`codex exec`, ChatGPT planı).

fal'a / API'ye ücret gitmez; çağrılar aboneliğin kullanım limitinden düşer. Fabrika kimlik bilgisi okumaz:
kullanıcının kendi giriş yapmış CLI'larını çalıştırır. Claude'a giderken ANTHROPIC_API_KEY / AUTH_TOKEN ortamdan
çıkarılır (yanlışlıkla ücretli API'ye düşmesin). İstem stdin'den gider, kabuk kullanılmaz, araçlar kapalıdır.

Kullanım:
    import abonelik as A
    metin = A.sor(sistem="...", mesajlar=[{"rol": "user", "metin": "...", "gorseller": ["/veri/..png"]}],
                  saglayici=None, model=None, sahte=lambda: '{"islemler": []}')
"""
import base64
import json
import mimetypes
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException

import fal_katman as fk
import sunucu as S

router = APIRouter()
ZAMAN_ASIMI = 240

CLAUDE_MODELLERI = [{"id": "haiku", "ad": "Claude Haiku (en hızlı)"}, {"id": "sonnet", "ad": "Claude Sonnet (önerilen)"},
                    {"id": "opus", "ad": "Claude Opus (en güçlü)"}]
CODEX_MODELLERI = [{"id": "", "ad": "Codex varsayılan modeli"}]
VARSAYILAN = {"sohbet_saglayici": "claude", "sohbet_modeli": "sonnet"}


def _ikili(ad):
    for k in os.environ.get("PATH", "").split(os.pathsep) + ["/opt/homebrew/bin", "/usr/local/bin",
                                                               str(Path.home() / ".npm-global/bin"),
                                                               str(Path.home() / ".local/bin")]:
        p = Path(k) / ad
        if k and p.is_file():
            return str(p)
    return None


def durum():
    import codex as CX
    c = _ikili("claude")
    return {
        "sahte": fk.SAHTE,
        "claude": {"hazir": bool(c) or fk.SAHTE, "mesaj": "Claude Code kurulu (aboneliğinle giriş yapılmış olmalı)." if c
                   else "Claude Code bulunamadı (npm i -g @anthropic-ai/claude-code, sonra `claude` ile giriş)."},
        "codex": {"hazir": CX.durum()["hazir"], "mesaj": CX.durum()["mesaj"]},
        "modeller": {"claude": CLAUDE_MODELLERI, "codex": CODEX_MODELLERI},
        "secili": secim(),
    }


def secim(saglayici=None, model=None):
    a = S.ayar_oku()
    s = saglayici or a.get("sohbet_saglayici") or VARSAYILAN["sohbet_saglayici"]
    if s not in ("claude", "codex"):
        raise HTTPException(400, "Sohbet sağlayıcısı claude ya da codex olmalı.")
    m = model if model is not None else (a.get("sohbet_modeli") if a.get("sohbet_saglayici", s) == s else None)
    if s == "claude" and m not in {x["id"] for x in CLAUDE_MODELLERI}:
        m = VARSAYILAN["sohbet_modeli"]
    if s == "codex":
        m = m or ""
    return {"saglayici": s, "model": m}


def _yerel(yol):
    if isinstance(yol, str) and yol.startswith(("http://", "https://")):  # uzak görsel: önbelleğe indir
        import hashlib
        hedef_on = S.VERI / "onbellek" / "abonelik" / hashlib.md5(yol.encode()).hexdigest()
        hedef_on.parent.mkdir(parents=True, exist_ok=True)
        var = list(hedef_on.parent.glob(hedef_on.name + ".*"))
        return var[0] if var else S._indir(yol, hedef_on)
    p = S._yerel_yol(yol) if isinstance(yol, str) and yol.startswith("/veri/") else Path(yol)
    if not p or not p.exists():
        raise HTTPException(400, f"Görsel bulunamadı: {yol}")
    return p


def _metin_dokumu(mesajlar):
    """Çok turlu geçmişi tek kullanıcı mesajına çevirir (CLI'lar oturumsuz çalışıyor)."""
    if len(mesajlar) == 1:
        return mesajlar[0]["metin"]
    satir = []
    for m in mesajlar[:-1]:
        satir.append(f"[{'KULLANICI' if m['rol'] == 'user' else 'ASİSTAN'}]\n{m['metin']}")
    return "ÖNCEKİ KONUŞMA:\n\n" + "\n\n".join(satir) + "\n\nŞİMDİKİ MESAJ:\n" + mesajlar[-1]["metin"]


def _claude(sistem, mesajlar, model, zaman):
    b = _ikili("claude")
    if not b:
        raise RuntimeError(durum()["claude"]["mesaj"])
    icerik = []
    for g in mesajlar[-1].get("gorseller") or []:
        p = _yerel(g)
        tip = mimetypes.guess_type(p.name)[0] or "image/png"
        icerik.append({"type": "image", "source": {"type": "base64", "media_type": tip,
                                                   "data": base64.b64encode(p.read_bytes()).decode()}})
    icerik.append({"type": "text", "text": _metin_dokumu(mesajlar)})
    giris = json.dumps({"type": "user", "message": {"role": "user", "content": icerik}}) + "\n"
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
                                                              "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")}
    with tempfile.TemporaryDirectory(prefix="fabrika-claude-") as klasor:
        arg = [b, "-p", "--model", model or "sonnet", "--input-format", "stream-json", "--output-format", "stream-json",
               "--verbose", "--tools", "", "--no-session-persistence", "--setting-sources", "",
               "--system-prompt", sistem]
        p = subprocess.run(arg, input=giris, capture_output=True, text=True, timeout=zaman, env=env, cwd=klasor)
    sonuc = None
    for l in p.stdout.splitlines():
        if l.strip().startswith("{"):
            try:
                o = json.loads(l)
            except ValueError:
                continue
            if o.get("type") == "result":
                sonuc = o
    if not sonuc:
        raise RuntimeError(f"Claude cevap vermedi: {(p.stderr or p.stdout)[-300:]}")
    if sonuc.get("is_error"):
        raise RuntimeError(f"Claude: {str(sonuc.get('result'))[:300]}")
    return sonuc.get("result") or ""


def _codex(sistem, mesajlar, model, zaman):
    import codex as CX
    b = CX.ikili()
    if not b or not CX.chatgpt_girisi():
        raise RuntimeError(CX.durum()["mesaj"])
    with tempfile.TemporaryDirectory(prefix="fabrika-codex-") as klasor:
        arg = [b, "exec", "--ignore-user-config", "--skip-git-repo-check", "--sandbox", "read-only", "--json",
               "--cd", klasor]
        if model:
            arg += ["-m", model]
        for i, g in enumerate(mesajlar[-1].get("gorseller") or []):
            p = _yerel(g)
            kopya = Path(klasor) / f"image-{i + 1}{p.suffix.lower() or '.png'}"
            shutil.copy(p, kopya)
            arg += ["--image", str(kopya)]
        arg.append("-")
        istem = ("Do not run commands, read or edit files, or use any tool. Answer directly.\n\n"
                 f"SYSTEM INSTRUCTIONS:\n{sistem}\n\n{_metin_dokumu(mesajlar)}")
        p = subprocess.run(arg, input=istem, capture_output=True, text=True, timeout=zaman, env=CX._ortam(b))
    mesaj, hata = "", ""
    for l in p.stdout.splitlines():
        try:
            o = json.loads(l)
        except ValueError:
            continue
        if o.get("type") == "item.completed" and (o.get("item") or {}).get("type") == "agent_message":
            mesaj = str(o["item"].get("text") or "")
        elif o.get("type") == "turn.failed":
            hata = str((o.get("error") or {}).get("message") or "")
    if hata:
        raise RuntimeError(f"Codex: {hata}")
    if p.returncode != 0 and not mesaj:
        raise RuntimeError(f"Codex çıkış kodu {p.returncode}: {p.stderr.strip()[-300:]}")
    return mesaj


def sor(sistem, mesajlar, saglayici=None, model=None, sahte=None, zaman=ZAMAN_ASIMI):
    """Aboneliğe bir soru sorar, metin döner. {"metin", "saglayici", "model", "sure_sn"}"""
    sec = secim(saglayici, model)
    t0 = time.time()
    if fk.SAHTE:
        metin = sahte() if callable(sahte) else (sahte or "Sahte abonelik cevabı.")
    else:
        try:
            metin = (_claude if sec["saglayici"] == "claude" else _codex)(sistem, mesajlar, sec["model"], zaman)
        except subprocess.TimeoutExpired:
            raise HTTPException(504, f"{sec['saglayici']} {zaman} sn içinde cevap vermedi.")
        except RuntimeError as e:
            raise HTTPException(502, str(e))
    return {"metin": metin, **sec, "sure_sn": round(time.time() - t0, 1)}


@router.get("/api/abonelik/durum")
def durum_api():
    return durum()


@router.post("/api/abonelik/secim")
def secim_kaydet(govde: dict):
    sec = secim(govde.get("saglayici"), govde.get("model"))
    a = S.ayar_oku()
    a.update({"sohbet_saglayici": sec["saglayici"], "sohbet_modeli": sec["model"]})
    S.AYAR.write_text(json.dumps(a, ensure_ascii=False, indent=1))
    return sec


@router.post("/api/abonelik/dene")
def dene(govde: dict):
    """Bağlantı denemesi: tek kısa soru (abonelik limitinden çok az düşer)."""
    r = sor("Reply with exactly: TAMAM", [{"rol": "user", "metin": "Bağlantı testi."}],
            govde.get("saglayici"), govde.get("model"), sahte="TAMAM", zaman=120)
    return {**r, "ok": "TAMAM" in r["metin"].upper()}


# --- Zincir motoru için abonelik metin adımı (fal LLM adımının ücretsiz karşılığı) ---------------------------
import threading  # noqa: E402

_CALISAN, _KILIT = {}, threading.Lock()


def metin_adimi(ad, sistem, kullanici, gorseller=None, saglayici=None, model=None):
    sec = secim(saglayici, model)
    return {"tur": "yerel", "islem": "abonelik_metin", "ad": ad, "sistem": sistem, "prompt": kullanici,
            "gorseller": list(gorseller or []), **sec}


def _calistir(anahtar, adim):
    sonuc = {"bitti": False}
    try:
        r = sor(adim["sistem"], [{"rol": "user", "metin": adim["prompt"], "gorseller": adim.get("gorseller") or []}],
                adim.get("saglayici"), adim.get("model"), sahte=lambda: fk.sahte_metin(adim["sistem"], adim["prompt"]))
        sonuc["dosyalar"] = [{"tip": "text/plain", "metin": r["metin"], "saglayici": r["saglayici"],
                              "model": r["model"], "sure_sn": r["sure_sn"]}]
    except HTTPException as e:
        sonuc["hata"] = str(e.detail)
    except Exception as e:
        sonuc["hata"] = str(e)[:500]
    sonuc["bitti"] = True
    with _KILIT:
        _CALISAN[anahtar] = sonuc


def abonelik_metin(iid, adim, ciktilar):
    """Arka planda çalışır; bitene kadar None döner (takipçi donmaz)."""
    anahtar = f"{iid}:{len(ciktilar)}"
    with _KILIT:
        d = _CALISAN.get(anahtar)
        if d is None:
            _CALISAN[anahtar] = {"bitti": False}
            threading.Thread(target=_calistir, args=(anahtar, adim), daemon=True).start()
            return None
        if not d["bitti"]:
            return None
        _CALISAN.pop(anahtar)
    if d.get("hata"):
        raise RuntimeError(d["hata"])
    if not (d["dosyalar"][0]["metin"] or "").strip():
        raise RuntimeError("Abonelik boş cevap döndürdü.")
    return d["dosyalar"]


def kaynak():
    """Metin işleri nereden: 'abonelik' (ücretsiz, limitten) ya da 'fal' (ücretli)."""
    return "fal" if S.ayar_oku().get("metin_kaynagi") == "fal" else "abonelik"


S.YEREL_ISLEMLER["abonelik_metin"] = abonelik_metin
