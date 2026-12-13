"""Arayüz testi — gerçek Chrome (headless) + SAHTE mod. Konsol/JS hatalarını yakalar, akışları tıklayarak dener,
her sekmenin ekran görüntüsünü alır.  Kullanım: .venv/bin/python testler/test_arayuz.py [ekran_klasoru]
"""
import os
import pathlib
import shutil
import subprocess
import sys
import time

import httpx
from playwright.sync_api import sync_playwright

KOK = pathlib.Path(__file__).resolve().parent.parent
PORT = int(os.environ.get("TEST_ARAYUZ_PORT", 8802))
URL = f"http://127.0.0.1:{PORT}"
VERI = pathlib.Path(os.environ.get("TEST_ARAYUZ_VERI", "/tmp/fabrika_arayuz_veri"))
EKRAN = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/fabrika_ekran")
SONUC = {"gecti": 0, "kaldi": 0}
HATALAR = []


def kontrol(ad, kosul, ek=""):
    SONUC["gecti" if kosul else "kaldi"] += 1
    print(("  ✓ " if kosul else "  ✗ ") + ad + ("" if kosul else f"  {ek}"))
    return kosul


def gorsel(yol, renk, boyut="600x800"):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={renk}:s={boyut}",
                    "-frames:v", "1", str(yol)], check=True)


def main():
    for d in (VERI, EKRAN):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    ortam = {**os.environ, "FABRIKA_SAHTE": "1", "FABRIKA_VERI": str(VERI), "FABRIKA_URL": URL}
    sunucu = subprocess.Popen([str(KOK / ".venv/bin/uvicorn"), "sunucu:app", "--port", str(PORT)], cwd=KOK, env=ortam,
                              stdout=open(VERI / "sunucu.log", "w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                httpx.get(URL + "/api/ozet", timeout=1)
                break
            except Exception:
                time.sleep(0.5)
        yuz = VERI / "yuz.png"
        gorsel(yuz, "0x996644")
        httpx.post(URL + "/api/karakterler", data={"ad": "Deneme Ayşe", "tanim": "genç kadın"},
                   files=[("dosyalar", ("yuz.png", yuz.read_bytes(), "image/png"))], timeout=30)
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome", headless=True, args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            pg = b.new_page(viewport={"width": 1400, "height": 950})
            pg.add_init_script("try { if (!sessionStorage.getItem(\"_ilk\")) { localStorage.setItem(\"fabrika_mod\", \"pro\"); sessionStorage.setItem(\"_ilk\", \"1\"); } } catch (e) {}")
            pg.on("console", lambda m: HATALAR.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            pg.on("pageerror", lambda e: HATALAR.append(f"pageerror: {e} @ {(getattr(e, 'stack', '') or '').splitlines()[1:3]}"))
            pg.on("response", lambda r: HATALAR.append(f"HTTP {r.status}: {r.request.method} {r.url}") if r.status >= 400 and "favicon" not in r.url else None)
            calistir(pg, yuz)
            b.close()
    finally:
        sunucu.terminate()
        sunucu.wait()
    # testin kasıtlı tetiklediği 4xx'ler yok; "Failed to load resource" satırı HTTP satırıyla eşleşir
    gercek = [h for h in HATALAR if "favicon" not in h]
    kontrol("tarayıcıda JS/konsol hatası yok", not gercek, "\n      " + "\n      ".join(gercek[:15]))
    print(f"\nSONUÇ: {SONUC['gecti']} geçti, {SONUC['kaldi']} kaldı · ekran görüntüleri: {EKRAN}")
    sys.exit(1 if SONUC["kaldi"] else 0)


ONAY_SAYAC = 0   # sayfa yeniden yüklenince sıfırlanır: bkz. sayac_sifirla


def basite_gec(pg):
    """Basit moda geç ve ana ekrana dön (Basit, en son açık görevi hatırlar)."""
    pg.click("#mod-anahtar button[data-mod=basit]")
    pg.wait_for_timeout(300)
    pg.evaluate("window.basitTest && basitTest.anaEkran(true)")
    pg.wait_for_selector("#basit .b-gorev", timeout=15000)


def onayla(pg, ad):
    pg.evaluate("document.querySelectorAll('#bildirim > *').forEach((e) => e.remove()); const b = document.querySelector('#bildirim'); if (b && !b.children.length) b.textContent = ''")
    global ONAY_SAYAC
    for n in range(300):   # ücretsiz işte pencere açılmaz: iş doğrudan başlar (uygulama __onaySayac'ı artırır)
        if pg.is_visible("#onay:not(.gizli)"):
            break
        sayac = pg.evaluate("window.__onaySayac || 0")
        if sayac > ONAY_SAYAC:
            ONAY_SAYAC = sayac
            kontrol(f"{ad}: ücretsiz iş onaysız başladı", True)
            return True
        pg.wait_for_timeout(100)
    else:
        kontrol(f"{ad}: onay penceresi açıldı", False, pg.inner_text("#bildirim")[:200])
        return False
    tutar = pg.inner_text(".tutar")
    kontrol(f"{ad}: onay penceresi ({tutar})", "$" in tutar)
    pg.screenshot(path=str(EKRAN / f"onay_{ad}.png"))
    pg.click("#onay-evet")
    pg.wait_for_selector("#onay.gizli", state="attached", timeout=15000)
    pg.wait_for_function(f"(window.__onaySayac || 0) > {ONAY_SAYAC}", timeout=15000)
    ONAY_SAYAC = pg.evaluate("window.__onaySayac || 0")
    return True


def calistir(pg, yuz):
    pg.goto(URL + "/#uret")   # açılış artık Stüdyo; Pro testleri Üret sekmesinden başlar
    pg.wait_for_selector(".model", timeout=30000)
    kontrol("sahte mod rozeti", pg.locator(".logo .rozet").count() == 1)
    pg.screenshot(path=str(EKRAN / "1_uret.png"))

    print("[Üret]")
    pg.wait_for_selector("#form textarea", timeout=20000)
    pg.fill("#form textarea", "bir kedi")
    pg.click("#fiyat-al")
    if onayla(pg, "uret"):
        pg.wait_for_selector("#galeri:not(.gizli)", timeout=10000)
        pg.wait_for_selector("#is-liste .durum.tamamlandi", timeout=30000)
        kontrol("galeride tamamlanan iş", pg.locator("#is-liste .durum.tamamlandi").count() >= 1)
        pg.screenshot(path=str(EKRAN / "5_galeri.png"))
    for mod, ekstra in [("Görsel düzenle", ".cip"), ("Video", "select"), ("Görselden video", "select"),
                        ("Referanslı video (karakter)", ".cip")]:
        pg.click("nav button[data-sekme=uret]")
        pg.click(f"#modlar button:text-is('{mod}')")
        try:
            pg.wait_for_selector(f"#ekstra {ekstra}", timeout=20000)
            ok = pg.locator("#form label").count() > 0
        except Exception:
            ok = False
        kontrol(f"mod formu + ekstra ({ekstra}): {mod}", ok)
    pg.click("#modlar button:text-is('Video düzenle / uzat')")
    try:
        pg.wait_for_selector("#modeller .model[data-endpoint*='extend']", timeout=20000)
        pg.wait_for_selector("#form .dosya-alan input[accept='video/*']", timeout=20000)
        ok = True
    except Exception:
        ok = False
    kontrol("Video düzenle / uzat modu: uzatma modeli + video yükleme alanı", ok)
    # hızlı mod değiştirme yarışı: son seçilen modun modeli görünmeli
    for mod in ["Görsel", "Video", "Görsel düzenle"]:
        pg.click(f"#modlar button:text-is('{mod}')")
    pg.wait_for_timeout(4000)
    kontrol("hızlı geçişte son modun formu kaldı", pg.locator("#modeller .model.secili").count() == 1 and
            "edit" in (pg.get_attribute("#modeller .model.secili", "data-endpoint") or ""))

    print("[@etiket + şablon]")
    pg.wait_for_selector("#ekstra .cip", timeout=20000)
    alan = pg.locator("#form textarea").first
    alan.click(); alan.fill("")
    alan.type("kafede oturan @Den", delay=20)
    pg.wait_for_selector(".etiket-liste:not(.gizli) .etiket-oge", timeout=5000)
    kontrol("@ yazınca kişi önerisi çıktı", "@Deneme_Ayşe" in pg.inner_text(".etiket-liste"))
    pg.keyboard.press("Enter")
    kontrol("öneri seçilince prompt'a @Deneme_Ayşe yazıldı", "@Deneme_Ayşe " in alan.input_value(), alan.input_value())
    kontrol("ve kişi çipi seçildi", pg.locator("#ekstra .cip.secili", has_text="Deneme Ayşe").count() == 1)
    pg.click("#sablon-kaydet")
    pg.fill("#sablon-ad", "UI şablonu")
    pg.click("#onay-evet")
    pg.wait_for_function("[...document.querySelectorAll('#sablon-sec option')].some(o => o.textContent === 'UI şablonu')", timeout=5000)
    kontrol("şablon kaydedildi ve listede", True)
    pg.click("#modlar button:text-is('Video')")
    pg.wait_for_timeout(2500)
    secenek = pg.locator("#sablon-sec option", has_text="UI şablonu").get_attribute("value")
    pg.select_option("#sablon-sec", secenek)
    pg.wait_for_function("document.querySelector('#form textarea') && document.querySelector('#form textarea').value.includes('@Deneme_Ayşe')", timeout=20000)
    pg.wait_for_timeout(500)
    kontrol("şablon yüklenince mod + prompt + kişi geri geldi",
            pg.locator("#modlar button.aktif").inner_text() == "Görsel düzenle" and pg.locator("#ekstra .cip.secili").count() == 1)
    pg.screenshot(path=str(EKRAN / "17_etiket_sablon.png"))
    pg.click("#fiyat-al")
    try:
        pg.wait_for_selector("#onay:not(.gizli)", timeout=15000)
        kontrol("@ ile seçilen kişi teklif prompt'unda numaralı",
                "SAME SINGLE person @Deneme_Ayşe" in (pg.text_content("#onay-icerik") or ""), (pg.text_content("#onay-icerik") or "")[-300:])
    except Exception as e:
        kontrol("@ teklif onay penceresi", False, str(e)[:200])
    pg.click("#onay-iptal")

    print("[Tarifler]")
    pg.click("nav button[data-sekme=tarifler]")
    pg.wait_for_selector("#tarif-liste .kart", timeout=10000)
    kontrol("tarif kartları", pg.locator("#tarif-liste .kart").count() >= 5)
    pg.screenshot(path=str(EKRAN / "2_tarifler.png"))
    pg.click("#tarif-liste .kart >> nth=1")  # karakteri sahneye koy
    pg.click("#tarif-form .cip >> nth=0")
    pg.click("#tarif-fiyat")
    onayla(pg, "tarif")

    print("[Karakterler]")
    pg.click("nav button[data-sekme=karakterler]")
    pg.wait_for_selector("#karakter-liste .kart", timeout=10000)
    kontrol("karakter kartı", pg.locator("#karakter-liste .kart").count() >= 1)
    pg.click("#yeni-karakter-ac")
    pg.fill("#yk-ad", "Yeni Ali")
    pg.fill("#yk-tanim", "30 yaşında sakallı adam")
    pg.click("[data-yk=ai]")
    pg.click("#yk-ai-uret")
    if onayla(pg, "ai_karakter"):
        pg.wait_for_selector("#adaylar img", timeout=30000)
        kontrol("AI adayları göründü", pg.locator("#adaylar img").count() >= 1)
        pg.click("#adaylar button.ana-buton >> nth=0")
        pg.wait_for_function("[...document.querySelectorAll('#karakter-liste h3')].some(e => e.textContent === 'Yeni Ali')", timeout=15000)
        kontrol("aday seçilince karakter oluştu", True)
    pg.screenshot(path=str(EKRAN / "3_karakterler.png"))

    print("[UGC]")
    pg.click("nav button[data-sekme=ugc]")
    pg.wait_for_selector("#ugc-1 .cip", timeout=15000)
    pg.click("#ugc-1 .cip >> nth=0")
    pg.fill("#ugc-urun-adi", "Lumi serum")
    pg.click("#ugc-2 button:text('Şablondan doldur (ücretsiz)')")
    pg.wait_for_function("document.querySelector('#ugc-senaryo').value.length > 10", timeout=10000)
    kontrol("şablon senaryo doldu", "Lumi" in pg.input_value("#ugc-senaryo"))
    pg.click("#ugc-3 button.ana-buton")
    if onayla(pg, "ugc_kare"):
        pg.wait_for_selector("#ugc-adaylar img", timeout=30000)
        kontrol("UGC kare adayları", pg.locator("#ugc-adaylar img").count() == 2)
    pg.wait_for_selector("#ugc-ses", timeout=20000)
    kontrol("ElevenLabs ses listesi yüklendi", pg.locator("#ugc-ses option").count() > 0)
    pg.screenshot(path=str(EKRAN / "4_ugc.png"), full_page=True)
    pg.click("#ugc-4 button.ana-buton")
    if onayla(pg, "ugc_video"):
        kontrol("UGC zincir teklifi onaylandı", True)

    print("[Değiştir]")
    vid = VERI / "kaynak.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=6:r=24",
                    "-pix_fmt", "yuv420p", str(vid)], check=True)
    pg.click("nav button[data-sekme=degistir]")
    pg.set_input_files("#dg-video-alan input[type=file]", str(vid))
    pg.wait_for_selector("#dg-video-alan video", timeout=15000)
    pg.click("#dg-analiz")
    pg.wait_for_selector("#dg-analiz-sonuc .kare-kutu img", timeout=30000)
    kontrol("analiz sonucu çizildi", True)
    pg.wait_for_selector("#dg-ayarlar .cip", timeout=15000)
    pg.click("#dg-ayarlar .cip >> nth=0")
    pg.click("#dg-ayarlar button.ana-buton")
    onayla(pg, "degistir")
    pg.screenshot(path=str(EKRAN / "6_degistir.png"), full_page=True)

    print("[Dönüştür]")
    dvid = VERI / "donustur_kaynak.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=720x1280:d=8:r=24",
                    "-f", "lavfi", "-i", "sine=f=440:d=8", "-shortest", "-pix_fmt", "yuv420p", str(dvid)], check=True)
    pg.click("nav button[data-sekme=donustur]")
    pg.wait_for_selector("#dn-modlar .dn-mod", timeout=15000)
    kontrol("Dönüştür: 4 mod kartı", pg.locator("#dn-modlar .dn-mod").count() == 4)
    pg.set_input_files("#dn-kaynak-alan input[type=file]", str(dvid))
    pg.wait_for_selector("#dn-video", timeout=15000)
    pg.wait_for_selector("#dn-tablo table tbody tr", timeout=30000)
    kontrol("Dönüştür: süre denetimi geçti (8 sn ✓)", "✓" in pg.inner_text("#dn-sure"))
    kontrol("Dönüştür: model tablosu + en ucuz + önerilen",
            pg.locator("#dn-tablo tbody tr").count() >= 3 and pg.locator("#dn-tablo .dn-etiket.ucuz").count() == 1
            and pg.locator("#dn-tablo .dn-etiket.oneri").count() == 1)
    pg.click("#dn-ayar .cip >> nth=0")
    pg.click("#dn-prompt-panel button:text('📋 Hazır şablon')")
    kontrol("Dönüştür: şablon seçili kişiyle doldu", "@Deneme_Ayşe" in pg.input_value("#dn-prompt"), pg.input_value("#dn-prompt"))
    pg.wait_for_timeout(800)
    pg.click("#dn-tablo tr[data-model=kling-o3]")
    kontrol("Dönüştür: satıra tıklayınca model seçildi", "secili" in (pg.get_attribute("#dn-tablo tr[data-model=kling-o3]", "class") or ""))
    kontrol("Dönüştür: referans kapasitesi yazıyor", "en fazla 4" in pg.inner_text("#dn-kapasite"), pg.inner_text("#dn-kapasite"))
    pg.click("#dn-tablo tr[data-model='wan-2.7']")
    kontrol("Dönüştür: tek referanslı modelde uyarı", "TEK" in pg.inner_text("#dn-kapasite"), pg.inner_text("#dn-kapasite"))
    pg.click("#dn-tablo tr[data-model=kling-o3]")
    pg.screenshot(path=str(EKRAN / "21_donustur.png"), full_page=True)
    pg.click("#dn-uret")
    if onayla(pg, "donustur"):
        pg.wait_for_selector("#dn-sonuc video", timeout=60000)
        kontrol("Dönüştür: sonuç videosu sekmede göründü", True)
        pg.screenshot(path=str(EKRAN / "22_donustur_sonuc.png"), full_page=True)
        pg.click("#dn-sonuc button:text('⇆ Kaynakla karşılaştır')")
        pg.wait_for_selector("#dn-karsi .dn-karsi-sahne video", timeout=10000)
        kontrol("karşılaştırma: kaynak + sonuç yan yana", pg.locator("#dn-karsi video").count() == 2)
        pg.wait_for_timeout(800)
        pg.click("#dn-karsi .dn-oynat")
        pg.wait_for_timeout(1500)
        zamanlar = pg.evaluate("[...document.querySelectorAll('#dn-karsi video')].map(v => [v.currentTime, v.paused])")
        kontrol(f"karşılaştırma: tek tuşla ikisi birlikte oynuyor ({zamanlar})",
                all(t > 0.2 and not p for t, p in zamanlar) and abs(zamanlar[0][0] - zamanlar[1][0]) < 0.35)
        pg.screenshot(path=str(EKRAN / "23_karsilastir_yan.png"))
        pg.click("#dn-karsi button[data-g=kaydir]")
        pg.wait_for_selector("#dn-karsi .dn-kaydirici", timeout=5000)
        kb = pg.locator("#dn-karsi .dn-kaydirici").bounding_box()
        pg.mouse.click(kb["x"] + kb["width"] * .3, kb["y"] + kb["height"] / 2)
        kontrol("karşılaştırma: video önce/sonra kaydırıcısı", "30" in (pg.get_attribute("#dn-karsi .kd-cizgi", "style") or ""))
        pg.screenshot(path=str(EKRAN / "24_karsilastir_kaydirici.png"))
        kontrol("karşılaştırma: yüksek kalite + büyüt düğmeleri", pg.locator("#dn-karsi button:text('⬆ Yüksek kalitede yeniden üret')").count() == 1
                and pg.locator("#dn-karsi button:text('🔍 Büyüt (daha ucuz)')").count() == 1)
        pg.click("#dn-karsi button:text('🔍 Büyüt (daha ucuz)')")
        if onayla(pg, "donustur_buyut"):
            kontrol("büyüt onaylandı, karşılaştırma kapandı", pg.locator("#dn-karsi").count() == 0)
            pg.wait_for_selector("#dn-sonuc video", timeout=60000)
    # stil (önce kişi seçimini kaldır: referanssız modeller uygun olsun)
    pg.click("#dn-ayar .cip.secili")
    pg.click(".dn-mod[data-mod=stil]")
    pg.wait_for_selector("#dn-stiller .dn-stil", timeout=10000)
    kontrol("stil kütüphanesi (≥20 hazır stil)", pg.locator("#dn-stiller .dn-stil").count() >= 20)
    pg.click(".dn-stil[data-stil=anime]")
    pg.wait_for_selector("#dn-tablo tr[data-model=omni-flash]", timeout=20000)
    kontrol("stil: tablo stil modellerine geçti", pg.locator("#dn-tablo tr[data-model=grok]").count() == 1
            and pg.locator("#dn-tablo tr[data-model=recast]").count() == 0)
    pg.wait_for_timeout(900)
    pg.click("#dn-tablo tr[data-model=omni-flash]")
    pg.select_option("#dn-kalite", "480p")
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(EKRAN / "25_donustur_stil.png"), full_page=True)
    pg.click("#dn-uret")
    try:
        pg.wait_for_selector("#onay:not(.gizli)", timeout=15000)
        kontrol("stil teklifi: anime prompt'ta", "anime" in (pg.text_content("#onay-icerik") or "").lower())
        pg.click("#onay-iptal")
    except Exception as e:
        kontrol("stil teklifi açıldı", False, pg.inner_text("#bildirim")[:200] + str(e)[:100])
    # nesne: hedef işaretle
    pg.click(".dn-mod[data-mod=nesne]")
    pg.click("#dn-hedef-ac")
    pg.wait_for_selector("#dn-hedef-sahne canvas", timeout=10000)
    pg.wait_for_timeout(600)
    kb = pg.locator("#dn-hedef-sahne canvas").bounding_box()
    pg.mouse.move(kb["x"] + kb["width"] * .3, kb["y"] + kb["height"] * .3); pg.mouse.down()
    pg.mouse.move(kb["x"] + kb["width"] * .7, kb["y"] + kb["height"] * .55, steps=5); pg.mouse.up()
    pg.wait_for_timeout(500)
    kontrol("nesne: hedef alanı işaretlendi", "1 alan işaretli" in pg.inner_text("#dn-ayar"))
    pg.screenshot(path=str(EKRAN / "26_donustur_hedef.png"), full_page=True)
    # otomatik
    pg.click(".dn-mod[data-mod=otomatik]")
    pg.fill("#dn-oneri-istek", "videoyu kil animasyonu stiline çevir")
    pg.click("#dn-ayar button:text('✨ Öner (ücretsiz)')")
    pg.wait_for_selector(".dn-oneri-kart", timeout=20000)
    pg.screenshot(path=str(EKRAN / "27_donustur_otomatik.png"), full_page=True)
    pg.click(".dn-oneri-kart button.ana-buton")
    pg.wait_for_timeout(1500)
    kontrol("otomatik: öneri uygulandı (stil modu + prompt)", "secili" in (pg.get_attribute(".dn-mod[data-mod=stil]", "class") or "")
            and "Sahte öneri" in pg.input_value("#dn-prompt"))
    # galeriden kaynak
    pg.click("#dn-kaynak button[data-kaynak=galeri]")
    pg.wait_for_selector("#dn-kaynak-alan .dn-galeri-oge", timeout=15000)
    pg.click("#dn-kaynak-alan .dn-galeri-oge >> nth=0")
    pg.wait_for_function("document.querySelector('#dn-video') && document.querySelector('#dn-video').src.includes('/veri/ciktilar/')", timeout=15000)
    kontrol("galeriden kaynak seçildi", True)
    # galeri kartından karşılaştırma
    pg.click("nav button[data-sekme=galeri]")
    pg.wait_for_selector("#is-liste button:text('⇆ Kaynakla karşılaştır')", timeout=20000)
    pg.locator("#is-liste button:text('⇆ Kaynakla karşılaştır')").first.click()
    pg.wait_for_selector("#dn-karsi video", timeout=10000)
    kontrol("galeri kartından kaynakla karşılaştırma açıldı", pg.locator("#dn-karsi video").count() == 2)
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(300)
    kontrol("Esc ile kapandı", pg.locator("#dn-karsi").count() == 0)

    print("[3D Taslak]")
    pg.click("nav button[data-sekme=taslak]")
    pg.wait_for_selector("#ts-tuval-kutu canvas", timeout=15000)
    pg.wait_for_timeout(1500)
    n = pg.evaluate("window.__taslak.nesneler.length")
    kontrol(f"örnek sahne yüklendi ({n} nesne)", n == 3)
    pg.click("#ts-araclar button:text('+ Araba')")
    kontrol("nesne eklendi", pg.evaluate("window.__taslak.nesneler.length") == 4)
    pg.screenshot(path=str(EKRAN / "7_taslak.png"))
    # kil kütüphanesi: JS geometrisi sunucunun boyut tablosuyla uyumlu (sohbet doğrulaması buna güveniyor)
    turler = httpx.get(URL + "/api/sahne/turler").json()["turler"]
    farkli = []
    for tr in turler:
        if tr["id"] in ("lamba",):          # kol çıkıntısı bilerek iz alanına sayılmıyor
            continue
        o = pg.evaluate(f"window.__taslakApi.olcu('{tr['id']}')")
        b, e = o["boyut"], tr["boyut"]
        ust = o["min"][1] + b[1]
        if not (abs(b[0] - e[0]) <= max(0.06, 0.1 * e[0]) and abs(b[2] - e[2]) <= max(0.06, 0.1 * e[2]) and abs(ust - e[1]) <= max(0.06, 0.1 * e[1])):
            farkli.append(f"{tr['id']} {[round(x, 2) for x in b]} ≠ {e}")
    kontrol(f"{len(turler)} kil türünün ölçüsü sunucu tablosuyla uyumlu", not farkli, "; ".join(farkli))
    print("[3D sohbet]")
    kontrol("sohbet paneli görünüyor", pg.locator("#ts-sohbet .ts-sohbet-bas").count() == 1 and pg.locator("#ts-sohbet-model option").count() == 4)
    pg.fill("#ts-sohbet-giris", "kafe kur, iki kişi masada")
    pg.press("#ts-sohbet-giris", "Enter")
    pg.wait_for_selector("#ts-mesajlar .ts-mesaj.asistan .ts-mesaj-geri", timeout=20000)
    n2 = pg.evaluate("window.__taslak.nesneler.length")
    kontrol(f"sohbetten sahne kuruldu (4 → {n2})", n2 == 15)
    kontrol("oturan iki kişi", pg.evaluate("window.__taslak.nesneler.filter(o => o.userData.poz === 'oturuyor').length") == 2)
    kontrol("mesajda süre + değişiklik sayısı", "değişiklik" in pg.inner_text("#ts-mesajlar .ts-mesaj.asistan .ts-meta"))
    pg.screenshot(path=str(EKRAN / "7c_sohbet_kafe.png"))
    pg.click("#ts-zaman button:text('Editör görünümü')")
    pg.wait_for_timeout(400)
    pg.screenshot(path=str(EKRAN / "7d_sohbet_kafe_editor.png"))
    pg.click("#ts-geri-al")
    kontrol("↺ geri al: eski sahneye döndü", pg.evaluate("window.__taslak.nesneler.length") == 4
            and pg.locator("#ts-mesajlar .geri-alindi").count() == 1)
    pg.select_option("#ts-diger", "sandalye")
    kontrol("yeni tür elle eklendi (sandalye)", pg.evaluate("window.__taslak.nesneler.length") == 5
            and pg.evaluate("window.__taslak.nesneler.at(-1).userData.tur") == "sandalye")
    pg.select_option("#ts-diger", "kopek")
    kontrol("köpek eklendi", pg.evaluate("window.__taslak.nesneler.at(-1).userData.tur") == "kopek")
    pg.evaluate("window.__taslakApi.sec('İnsan 1')")
    pg.wait_for_selector("#ts-poz", timeout=5000)
    pg.select_option("#ts-poz", "el_salliyor")
    kontrol("poz seçildi", pg.evaluate("window.__taslak.nesneler[0].userData.poz") == "el_salliyor")
    pg.wait_for_selector("#ts-ref-kisi option:nth-child(2)", state="attached", timeout=10000)
    pg.select_option("#ts-ref-kisi", index=1)
    pg.wait_for_timeout(300)
    kontrol("mankene karakter referansı atandı", pg.evaluate("!!window.__taslak.nesneler[0].userData.referans?.karakter"))
    kontrol("editörde referans rozeti görünüyor", pg.locator("#ts-rozetler .ts-rozet").count() == 1 and "@Deneme_Ayşe" in pg.inner_text("#ts-rozetler"))
    pg.evaluate("window.__taslakApi.sec('Masa 1')")
    pg.wait_for_selector(".ts-boyut", timeout=5000)
    pg.fill(".ts-boyut >> nth=0", "2.2")
    pg.press(".ts-boyut >> nth=0", "Enter")
    pg.wait_for_timeout(300)
    kontrol("masa boyutu değişti", pg.evaluate("window.__taslak.nesneler.find(o => o.userData.ad === 'Masa 1').userData.boyut[0]") == 2.2)
    pg.screenshot(path=str(EKRAN / "7e_referans_rozet.png"))
    pg.select_option("#ts-sablon", "sokak")
    pg.wait_for_function("window.__taslak.nesneler.length === 10", timeout=10000)
    kontrol("şablon menüsü: sokak yüklendi", True)
    pg.click("#ts-zaman button:text('Çekim kamerası')")
    pg.wait_for_timeout(400)
    pg.screenshot(path=str(EKRAN / "7f_sablon_sokak.png"))
    pg.click("#ts-mesajlar .ts-mesaj-geri >> nth=-1")
    kontrol("şablon da ↺ ile geri alındı", pg.evaluate("window.__taslak.nesneler.length") == 6)
    pg.fill("#ts-zaman input[type=number] >> nth=1", "2")
    pg.press("#ts-zaman input[type=number] >> nth=1", "Enter")
    pg.click("#ts-zaman button:text('Editör görünümü')")
    pg.wait_for_timeout(500)
    pg.screenshot(path=str(EKRAN / "7b_taslak_editor.png"))
    pg.click("#ts-video")
    pg.wait_for_selector("#ts-1 video", timeout=120000)
    kontrol("🎬 video üret → kil render videosu oluştu", True)
    pg.wait_for_selector("#ts-2:not(.kilitli)", timeout=10000)
    kontrol("sohbetin özet prompt'u forma geldi", pg.input_value("#ts-sahne").startswith("Two friends") and pg.input_value("#ts-aksiyon"))
    kontrol("anahtar kare panelinde referans özeti", pg.locator("#ts-2 .ts-ref-ozet").count() == 1)
    kontrol("kaydedilen sahnede referans + ekran konumu + sohbet", pg.evaluate(
        "fetch('/api/taslak/' + window.__taslak.taslak.id).then(r => r.json()).then(d => !!(d.sahne.nesneler[0].referans && d.sahne.nesneler[0].ekran && d.sohbet.length >= 2))"))
    pg.fill("#ts-sahne", "a woman walking in a cafe")
    pg.click("#ts-2 button.ana-buton")
    pg.wait_for_selector("#onay:not(.gizli)", timeout=30000)
    kontrol("anahtar kare prompt'unda nesne eşlemesi", "must become @Deneme_Ayşe" in pg.evaluate("document.querySelector('#onay .prompt-kutu').textContent"))
    if onayla(pg, "taslak_kare"):
        pg.wait_for_selector("#ts-adaylar img", timeout=30000)
        kontrol("taslak kare adayları", pg.locator("#ts-adaylar img").count() == 2)
    pg.fill("#ts-aksiyon", "she walks toward the camera")
    pg.click("#ts-3 button.ana-buton")
    onayla(pg, "taslak_video")
    pg.screenshot(path=str(EKRAN / "8_taslak_akis.png"), full_page=True)

    print("[İyileştir]")
    pg.click("nav button[data-sekme=uret]")
    pg.click("#modlar button:text-is('Video')")
    pg.wait_for_timeout(1500)
    pg.click("#modlar button:text-is('Görsel')")
    pg.wait_for_timeout(2500)
    pg.wait_for_selector(".iyilestir-cubugu", timeout=20000)
    pg.fill("#form textarea", "kafede kedi")
    pg.click(".iyilestir-cubugu button:text('✨ İyileştir')")
    if onayla(pg, "iyilestir"):
        pg.wait_for_function("document.querySelector('#form textarea').value.startsWith('Sahte iyileştirilmiş')", timeout=30000)
        kontrol("prompt kutusu iyileştirilmiş metinle doldu", True)
        pg.click(".iyilestir-cubugu button:text('↺ Geri al')")
        kontrol("geri al eski metne döndü", pg.input_value("#form textarea") == "kafede kedi")

    print("[Fikir]")
    pg.click("nav button[data-sekme=fikir]")
    pg.wait_for_selector("#fk-brief", timeout=15000)
    pg.fill("#fk-brief", "ehliyet videosu için kapak")
    pg.select_option("#fk-kategori", "youtube_thumbnail")
    pg.fill("#fk-sayi", "3")
    pg.fill("#fk-adet", "2")
    pg.select_option("#fk-model", "nano-banana")
    pg.click("#fk-1 .cip >> nth=0")
    pg.click("#fk-1 button.ana-buton")
    if onayla(pg, "fikir"):
        pg.wait_for_selector("#fk-2 .fikir-kart", timeout=30000)
        kontrol("3 fikir kartı", pg.locator("#fk-2 .fikir-kart").count() == 3)
        pg.click("#fk-2 .fikir-kart >> nth=2 >> input[type=checkbox]")
        kontrol("seçim sayacı 2 fikir", "2 fikir seçili" in pg.inner_text("#fk-alt"))
        pg.click("#fk-2 button.ana-buton")
        if onayla(pg, "fikir_gorsel"):
            pg.wait_for_function("document.querySelectorAll('#fk-sonuc .aday-izgara img').length === 4", timeout=40000)
            kontrol("2 fikir × 2 görsel sonuç ızgarası", True)
    pg.screenshot(path=str(EKRAN / "10_fikir.png"), full_page=True)

    print("[YouTube]")
    pg.click("#fk-yt summary")
    pg.fill("#fk-yt-url", "https://youtu.be/2s0cDTc_pSM")
    pg.click("#fk-yt button:text('Oku (ücretsiz)')")
    pg.wait_for_selector("#fk-yt-sonuc .yt-kareler img", timeout=30000)
    kontrol("video bilgisi + 6 kare", pg.locator("#fk-yt-sonuc .yt-kareler img").count() == 6)
    pg.check("#fk-yt-kanal")
    pg.wait_for_function("document.querySelectorAll('#fk-yt-sonuc .yt-kareler').length === 2", timeout=15000)
    kontrol("kanal kapakları eklendi", pg.locator("#fk-yt-sonuc .yt-kareler").nth(1).locator("img").count() == 6)
    pg.click("#fk-yt button:text('Brief çıkar')")
    if onayla(pg, "yt_brief"):
        pg.wait_for_function("document.querySelector('#fk-brief').value.includes('Ana vaat')", timeout=30000)
        kontrol("brief kutusu dolduruldu, tür = YouTube kapağı", pg.input_value("#fk-kategori") == "youtube_thumbnail")
    pg.screenshot(path=str(EKRAN / "15_youtube.png"), full_page=True)
    if pg.locator("#fk-sonuc button[title=\"YouTube'da nasıl görünür?\"]").count():
        pg.locator("#fk-sonuc button[title=\"YouTube'da nasıl görünür?\"]").first.click()
        pg.wait_for_selector(".yt-sayfa", timeout=5000)
        kontrol("YouTube önizleme: kapak + 6 kanal kapağı + küçük boy", pg.locator(".yt-izgara .yt-kart").count() == 6 and pg.locator(".yt-kucuk .yt-kart").count() == 1,
                str(pg.locator(".yt-izgara .yt-kart").count()))
        pg.screenshot(path=str(EKRAN / "16_yt_onizleme.png"))
        pg.click(".yt-ust button")

    print("[Ayarlar]")
    pg.click("#ayarlar-ac")
    pg.wait_for_selector("#onay:not(.gizli)")
    kontrol("metin işleri varsayılan: abonelik", pg.input_value("#ay-kaynak") == "abonelik" and pg.is_visible("#ay-ab-satir") and not pg.is_visible("#ay-fal-satir"))
    pg.click("#ay-ab-satir button:text('Bağlantıyı dene')")
    pg.wait_for_function("document.querySelector('#ay-ab-satir .ipucu').textContent.includes('çalışıyor')", timeout=10000)
    kontrol("bağlantıyı dene (sahte) çalışıyor", True)
    pg.select_option("#ay-saglayici", "codex")
    kontrol("Codex seçince model listesi değişti", "Codex" in pg.inner_text("#ay-ab-model"))
    pg.select_option("#ay-saglayici", "claude"); pg.select_option("#ay-ab-model", "haiku")
    pg.screenshot(path=str(EKRAN / "21_ayarlar.png"))
    pg.fill("#onay-icerik input[type=number]", "0.001")
    pg.click("#onay-evet")
    pg.wait_for_selector("#onay.gizli", state="attached")
    pg.click("nav button[data-sekme=uret]")
    pg.click("#modlar button:text-is('Görsel')")
    pg.wait_for_timeout(2500)
    pg.wait_for_selector("#form textarea", timeout=20000)
    pg.fill("#form textarea", "limit testi")
    pg.click("#fiyat-al")
    pg.wait_for_selector("#onay:not(.gizli)")
    kontrol("onayda limit aşımı uyarısı", "AŞILIYOR" in pg.inner_text("#onay-icerik"))
    pg.screenshot(path=str(EKRAN / "11_limit.png"))
    pg.click("#onay-iptal")
    pg.click("#ayarlar-ac")
    pg.wait_for_selector("#onay:not(.gizli)")
    pg.fill("#onay-icerik input[type=number]", "")
    pg.click("#onay-evet")
    pg.wait_for_selector("#onay.gizli", state="attached")

    print("[Galeri]")
    pg.click("nav button[data-sekme=galeri]")
    pg.wait_for_timeout(8000)
    pg.wait_for_function("document.querySelectorAll('#is-liste .durum.kuyrukta, #is-liste .durum.isleniyor').length === 0", timeout=30000)
    hata = pg.locator("#is-liste .durum.hata").count()
    kontrol("çoklu çıktı destesi (üst üste, üstüne gelince açılır)", pg.locator("#is-liste .deste").count() >= 1)
    d0 = pg.locator("#is-liste .deste").first
    d0.locator(".deste-yigin").hover(force=True); pg.wait_for_timeout(400)
    kontrol("deste üstüne gelince hepsi görünür", d0.locator(".deste-acik").is_visible() and d0.locator(".deste-izgara > *").count() >= 2)
    pg.mouse.move(2, 2); pg.wait_for_timeout(300)
    kontrol("galeride hatalı iş yok", hata == 0, pg.inner_text("#is-liste")[:500])
    pg.screenshot(path=str(EKRAN / "9_galeri_son.png"), full_page=True)
    kart = pg.locator("#is-liste .kart", has_text="bir kedi").first
    kart.locator("button:text('↻ Tekrar')").click()
    pg.wait_for_function("document.querySelector('#form textarea') && document.querySelector('#form textarea').value === 'bir kedi'", timeout=20000)
    kontrol("↻ Tekrar formu aynı prompt'la doldurdu", True)

    print("[Galeri düzeni]")
    pg.click("nav button[data-sekme=galeri]")
    pg.wait_for_selector("#galeri-ara", timeout=10000)
    toplam = pg.locator("#is-liste .kart").count()
    pg.fill("#galeri-ara", "kedi")
    pg.wait_for_timeout(1200)
    kediler = pg.locator("#is-liste .kart").count()
    kontrol("arama süzdü", 0 < kediler < toplam, f"{kediler}/{toplam}")
    pg.fill("#galeri-ara", "")
    pg.wait_for_timeout(1200)
    pg.click("#tur-filtre button[data-tur=video]")
    pg.wait_for_timeout(1200)
    kontrol("video filtresi: kartlarda yalnız video", pg.locator("#is-liste .kart").count() > 0 and pg.locator("#is-liste .kart").count() == pg.locator("#is-liste .kart:has(video)").count())
    pg.click("#tur-filtre button[data-tur='']")
    pg.wait_for_timeout(1200)
    kutular = pg.locator("#is-liste .secim-kutu:not(.deste-secim):visible")
    kutular.nth(0).check(); kutular.nth(1).check()
    pg.click("#secim-cubugu button:text('📁 Klasöre taşı')")
    pg.fill("#klasor-ad", "Test klasörü")
    pg.click("#onay-evet")
    pg.wait_for_function("[...document.querySelectorAll('#klasor-sec option')].some(o => o.textContent.includes('Test klasörü'))", timeout=8000)
    pg.select_option("#klasor-sec", "Test klasörü")
    pg.wait_for_timeout(1200)
    kontrol("klasöre taşındı ve klasör filtresi çalışıyor", 1 <= pg.locator("#is-liste .kart").count() <= 2 and pg.locator("#is-liste .klasor-etiket").count() >= 1)
    pg.locator("#is-liste .yildiz").first.click()
    pg.wait_for_timeout(800)
    pg.select_option("#klasor-sec", "__fav")
    pg.wait_for_timeout(1200)
    kontrol("favori + favoriler filtresi", pg.locator("#is-liste .kart").count() == 1 and pg.locator("#is-liste .yildiz.aktif").count() == 1)
    with pg.expect_download(timeout=10000) as indirme:
        pg.click("#secim-cubugu button:text('⬇ Zip indir')")
    kontrol("zip indirildi", indirme.value.suggested_filename.endswith(".zip"))
    pg.select_option("#klasor-sec", "")
    pg.wait_for_timeout(1200)
    pg.locator("#is-liste img.medya:visible").first.click()
    pg.wait_for_selector("#goruntuleyici", timeout=5000)
    ilk = pg.get_attribute("#goruntuleyici .goruntu-medya", "src")
    pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(200)
    kontrol("görüntüleyici → ile sonraki", pg.get_attribute("#goruntuleyici .goruntu-medya", "src") != ilk)
    pg.keyboard.press("ArrowLeft"); pg.wait_for_timeout(200)
    kontrol("← ile geri", pg.get_attribute("#goruntuleyici .goruntu-medya", "src") == ilk)
    pg.screenshot(path=str(EKRAN / "18_goruntuleyici.png"))
    pg.keyboard.press("i")
    pg.wait_for_selector("#onay:not(.gizli)", timeout=5000)
    kontrol("I: detay penceresi (parametreler)", "Adım 1" in pg.inner_text("#onay-icerik"))
    pg.screenshot(path=str(EKRAN / "19_detay.png"))
    pg.click("#onay-evet")
    pg.click("#secim-cubugu button:text('Seçimi temizle')")
    pg.screenshot(path=str(EKRAN / "20_galeri.png"))

    print("[Düzenle]")
    pg.click("nav button[data-sekme=galeri]")
    pg.wait_for_selector("#is-liste .medya-oge button[title='Alan seçip düzenle']:visible", timeout=15000)
    pg.locator("#is-liste .medya-oge button[title='Alan seçip düzenle']:visible").first.click()
    pg.wait_for_selector("#duzen:not(.gizli) .dz-tuval", timeout=10000)
    pg.wait_for_timeout(800)
    kutu = pg.locator(".dz-tuval").bounding_box()
    x0, y0, w, hh = kutu["x"], kutu["y"], kutu["width"], kutu["height"]
    pg.mouse.move(x0 + w * .1, y0 + hh * .1); pg.mouse.down(); pg.mouse.move(x0 + w * .4, y0 + hh * .4, steps=5); pg.mouse.up()
    pg.click("#dz-yan button:text('✎ Fırça (B)')")
    pg.mouse.move(x0 + w * .6, y0 + hh * .6); pg.mouse.down()
    for a, b in [(.8, .6), (.8, .85), (.6, .85), (.62, .62)]:
        pg.mouse.move(x0 + w * a, y0 + hh * b, steps=4)
    pg.mouse.up()
    try:
        pg.wait_for_function("document.querySelectorAll('#dz-yan .katman-cip').length === 2", timeout=5000)
    except Exception:
        pass
    kontrol("2 seçim katmanı (dikdörtgen + fırça)", pg.locator("#dz-yan .katman-cip").count() == 2, pg.inner_text("#dz-yan")[:200])
    pg.fill("#dz-talimat", "kediye şapka tak")
    pg.select_option("#dz-model", "nano-banana")
    pg.select_option("#dz-adet", "2")
    pg.screenshot(path=str(EKRAN / "12_duzenle.png"))
    pg.click("#dz-yan button:text('Fiyatı gör ve düzenle')")
    if onayla(pg, "duzenle"):
        pg.wait_for_selector("#dz-sahne .kaydirici", timeout=40000)
        kontrol("sonuç gelince önce/sonra kaydırıcısı açıldı", pg.locator("#dz-sonuclar .aday-izgara img").count() == 2)
        kb = pg.locator(".kaydirici").bounding_box()
        pg.mouse.click(kb["x"] + kb["width"] * .25, kb["y"] + kb["height"] / 2)
        kontrol("kaydırıcı sürüklenebiliyor", "25" in (pg.get_attribute(".kd-cizgi", "style") or ""))
        pg.screenshot(path=str(EKRAN / "13_once_sonra.png"))
    pg.click("#duzen .duzen-ust button")
    pg.click("nav button[data-sekme=galeri]")
    pg.wait_for_timeout(1500)
    kutular = pg.locator("#is-liste .secim-kutu:not(.deste-secim):visible")
    kutular.nth(0).check(); kutular.nth(1).check()
    pg.click("#galeri-arac button:text('Karşılaştır')")
    pg.wait_for_selector("#duzen:not(.gizli) .karsi-izgara", timeout=10000)
    kontrol("2 görsel yan yana karşılaştırma", pg.locator(".karsi-hucre").count() == 2)
    kb = pg.locator(".karsi-izgara").bounding_box()
    pg.mouse.move(kb["x"] + kb["width"] / 2, kb["y"] + kb["height"] / 2)
    pg.mouse.wheel(0, -400)
    pg.wait_for_timeout(300)
    kontrol("tekerlek hepsini birlikte yakınlaştırdı",
            all("scale(1." in (pg.locator(".karsi-hucre img").nth(i).get_attribute("style") or "") or "scale(2" in (pg.locator(".karsi-hucre img").nth(i).get_attribute("style") or "") for i in range(2)))
    pg.screenshot(path=str(EKRAN / "14_karsilastir.png"))
    pg.click("#duzen .duzen-ust button")

    print("[Basit mod]")
    basite_gec(pg)
    pg.wait_for_selector("#basit .b-gorev")
    kontrol("basit: üst menü gizli, 10 görev kartı", not pg.is_visible("nav") and pg.locator(".b-gorev").count() == 10)
    pg.screenshot(path=str(EKRAN / "30_basit_ana.png"))
    pg.click("[data-gorev=video]")
    pg.wait_for_selector("canvas[data-kamera]")
    pg.wait_for_timeout(1500)
    renk = pg.evaluate("""() => { const c = document.querySelector('canvas[data-kamera=orbit]'); const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
      const s = new Set(); for (let i = 0; i < d.length; i += 160) s.add(d[i] >> 3); return s.size; }""")
    kontrol("kamera kartında 3D önizleme çiziliyor", renk > 4, str(renk))
    a = pg.evaluate("() => document.querySelector('canvas[data-kamera=dolly-in]').toDataURL()")
    pg.wait_for_timeout(700)
    kontrol("kamera önizlemesi hareketli", a != pg.evaluate("() => document.querySelector('canvas[data-kamera=dolly-in]').toDataURL()"))
    kontrol("çekim kartları çizildi", pg.locator("canvas[data-cekim]").count() >= 8)
    pg.click(".b-cip >> nth=1")
    pg.click("[data-secim=kamera] .b-kart[data-id=orbit]")
    pg.click("[data-secim=stil] .b-kart[data-id=sinema]")
    pg.click("[data-secim=oran] .b-kart[data-id='16:9']")
    pg.wait_for_selector("#b-kalite .b-fiyat:has-text('$')", timeout=20000)
    pg.click("[data-secim=kalite] .b-kart[data-id=hizli]")
    kontrol("özet seçimleri sade dille gösteriyor", "Etrafında yarım tur" in pg.inner_text("#b-ozet") and "Yatay" in pg.inner_text("#b-ozet"))
    pg.screenshot(path=str(EKRAN / "31_basit_video.png"), full_page=True)
    pg.click("#b-yap")
    if onayla(pg, "basit_video"):
        pg.wait_for_selector(".b-sonuc video", timeout=60000)
        kontrol("basit: sonuç aynı ekranda", True)
        kontrol("basit: modele anlatım gösteriliyor", pg.locator(".b-anlatim").count() == 1)
        pg.click(".b-sonuc .b-cip:has-text('Daha aydınlık')")
        if onayla(pg, "basit_duzelt"):
            pg.wait_for_selector(".b-sonuc video", timeout=60000)
            kontrol("düzeltme çipi seçimlerde görünüyor", "daha aydınlık" in pg.inner_text("#b-ozet"))
        pg.screenshot(path=str(EKRAN / "32_basit_sonuc.png"), full_page=True)
    pg.click("button:has-text('Tüm ayarlar')")
    pg.wait_for_selector("#form textarea", timeout=20000)
    pg.wait_for_timeout(1500)
    kontrol("Pro'da aç: aynı ayarlar Pro formunda", pg.is_visible("nav") and "orbit" not in "" and "Deniz" in pg.input_value("#form textarea")
            and pg.locator("#modlar button.aktif").inner_text() == "Video")
    basite_gec(pg)
    pg.click("[data-gorev=resim]")
    pg.wait_for_selector("[data-secim=adet]")
    kontrol("resim akışında video soruları yok", pg.locator("canvas[data-kamera]").count() == 0)
    pg.click("[data-gorev]" if pg.locator("[data-gorev]").count() else "button:has-text('Ana ekran')")
    pg.click("#mod-anahtar button[data-mod=pro]")
    kontrol("Pro'ya dönüş", pg.is_visible("nav"))
    basit_b(pg)
    basit_a(pg, yuz)
    basit_film(pg)
    studyo(pg)   # en sonda: Stüdyo açılışı mod anahtarını gizler


def basit_film(pg):
    """Film planı v2 (2 Ara): 🪪 kimlik kartı + 🎬 sekans hikâye akışı (plan → denetim → varlıklar → stil → kareler → film → kalite)."""
    print("[Basit: kimlik kartı + sekans film]")

    def bekle_(secici, sure=60000):
        try:
            pg.wait_for_selector(secici, timeout=sure)
            return True
        except Exception:
            return False
    basite_gec(pg)
    pg.click("[data-gorev=kisi]")
    pg.wait_for_selector("#ba-ks-liste .ba-kisi", timeout=20000)
    pg.click("#ba-ks-liste .ba-kisi >> nth=0 >> .ba-kit-ac")
    kontrol("kimlik kartı paneli açıldı", bekle_(".ba-kit-panel", 10000))
    pg.click(".ba-kit-panel button:has-text('Fotoğraflardan')")
    pg.wait_for_function("document.querySelector('.ba-kit-panel .ba-kit-kimlik')?.value.length > 3", timeout=30000)
    kontrol("kimlik fotoğraflardan çıkarıldı (Türkçe alanlar dolu)", pg.input_value(".ba-kit-panel .ba-kit-kiyafet") != "")
    kontrol("cinsiyete göre 3 ses kartı", pg.locator(".ba-kit-panel .ba-kit-ses").count() == 3)
    pg.click(".ba-kit-panel .ba-kit-ses >> nth=1")
    pg.wait_for_selector(".ba-kit-panel .ba-kit-ses.secili", timeout=10000)
    pg.click(".ba-kit-panel button:has-text('Ses örneği yap')")
    kontrol("ses örneği oynatıcısı göründü", bekle_(".ba-kit-panel audio.ba-kit-ornek", 20000))
    pg.fill(".ba-kit-panel .ba-kit-kiyafet", "lacivert kot ceket, beyaz tişört")
    pg.click(".ba-kit-panel button:has-text('Kaydet')")
    pg.wait_for_timeout(800)
    pg.click(".ba-kit-panel [data-secim=kit_cizim] .b-kart[data-id=ucretsiz]")
    pg.click(".ba-kit-panel button:has-text('Karakter sayfası çiz')")
    onayla(pg, "kit_sayfa")
    kontrol("karakter sayfası panelde göründü", bekle_(".ba-kit-panel img.ba-kit-sayfa", 60000))
    pg.screenshot(path=str(EKRAN / "60_kimlik_karti.png"), full_page=True)
    kontrol("kişi kartında kimlik kartı ✓", "✓" in pg.inner_text("#ba-ks-liste .ba-kisi >> nth=0 >> .ba-kit-ac"))

    # --- Hikâye: sekans ---
    basite_gec(pg)
    pg.click("[data-gorev=hikaye]")
    pg.wait_for_selector("#hk-metin", timeout=20000)
    if pg.locator(".hk-yeni").count():
        pg.click(".hk-yeni"); pg.wait_for_timeout(300)
    kontrol("motor kartları: sekans varsayılan", pg.locator("[data-secim=hk_motor] .b-kart.secili[data-id=sekans]").count() == 1)
    pg.fill("#hk-metin", "Kafede oturuyoruz. Hırsız çantamı kapıyor. Peşinden koşup yakalıyorum.")
    pg.click("#basit .secim-cipler .cip >> nth=0")
    pg.once("dialog", lambda d: d.accept("Test Dizisi"))
    pg.select_option("#hk-dizi", "__yeni")
    pg.wait_for_function("document.querySelector('#hk-dizi').value.length > 5", timeout=10000)
    kontrol("yeni dizi oluşturuldu ve seçildi", "Test Dizisi" in pg.inner_text("#hk-dizi"))
    pg.click("#hk-bol")
    kontrol("parça kartları + çekimler", bekle_(".hk-parca .hk-cekim", 60000) and pg.locator(".hk-parca").count() >= 2)
    kontrol("parça süresi 6–30 sn seçilebilir", "30 sn" in pg.inner_text(".hk-parca >> nth=0 >> select"))
    kontrol("ilk parçada devam kutusu kapalı, sonrakilerde var", pg.is_disabled(".hk-parca >> nth=0 >> .hk-devam input"))
    pg.click("#hk-plan-denetle")
    kontrol("plan denetimi sonucu", bekle_("#hk-plan-denetim .hk-denetim", 30000))
    pg.click(".hk-parca >> nth=0 >> details summary")
    pg.wait_for_function("document.querySelector('.hk-parca details .prompt-kutu').textContent.includes('REFERENCES')", timeout=15000)
    kontrol("parçanın Seedance tarifi önizlenir (referans + çekimler)", "Shot 1" in pg.inner_text(".hk-parca >> nth=0 >> .prompt-kutu"))
    kontrol("varlıklar: mekân + eşya kartları", pg.locator("#hk-varliklar .hk-varlik").count() >= 2)
    pg.click("[data-secim=hk_kare] .b-kart[data-id=ucretsiz]")
    pg.click("#hk-varliklar .hk-varlik >> nth=0 >> button")
    onayla(pg, "mekan_karti")
    kontrol("mekân kartı çizildi", bekle_("#hk-varliklar .hk-varlik >> nth=0 >> img", 60000))
    pg.click("#hk-stil-testi")
    onayla(pg, "stil_testi")
    kontrol("stil testi: 4 seçenek", bekle_(".hk-stil-secenek .b-kart >> nth=3", 90000))
    pg.click(".hk-stil-secenek .b-kart >> nth=1")
    kontrol("stil seçildi", bekle_(".hk-stil-secenek .b-kart.secili", 10000))
    pg.screenshot(path=str(EKRAN / "61_sekans_plan.png"), full_page=True)
    pg.click("#hk-kareler")
    onayla(pg, "sekans_kareler")
    kontrol("bütün parça kareleri geldi", bekle_("#hk-film-yap", 120000))
    kontrol("ses yolu kartları (a/b)", pg.locator("[data-secim=hk_ses_yolu] .b-kart").count() == 2)
    pg.wait_for_selector("[data-secim=hk_film] .b-fiyat:has-text('$')", timeout=30000)
    kontrol("sekans kalite kartları (4) fiyatlı", pg.locator("[data-secim=hk_film] .b-kart").count() == 4)
    pg.click("[data-secim=hk_film] .b-kart[data-id=taslak]")
    pg.click("#hk-film-yap")
    onayla(pg, "sekans_film")
    kontrol("film hazır", bekle_("#hk-sonuc video.hk-film", 180000))
    kontrol("kalite raporu gösterildi", bekle_("#hk-kalite .hk-denetim", 20000))
    kontrol("1080p yükselt düğmesi", pg.locator("#hk-yukselt").count() == 1)
    pg.screenshot(path=str(EKRAN / "62_sekans_film.png"), full_page=True)
    pg.click("button:has-text('Diziye bölüm olarak ekle')")
    kontrol("diziye bölüm eklendi", bekle_("#bildirim:has-text('Diziye bölüm')", 15000))
    pg.set_viewport_size({"width": 390, "height": 844})
    pg.wait_for_timeout(500)
    tasma = pg.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
    kontrol("sekans ekranı telefonda yana taşmıyor", not tasma)
    pg.screenshot(path=str(EKRAN / "63_sekans_telefon.png"), full_page=True)
    pg.set_viewport_size({"width": 1280, "height": 900})


def medya_yuklu(pg, kok="#basit"):
    """Görünen her <img> yüklenmiş mi (naturalWidth > 0) ve <video>'lar hatasız mı."""
    return pg.evaluate(f"""() => {{ const k = document.querySelector('{kok}');
      const img = [...k.querySelectorAll('img')].filter(i => i.complete && i.naturalWidth === 0 && i.getAttribute('src'));
      const vid = [...k.querySelectorAll('video')].filter(v => v.error);
      return img.map(i => i.src).concat(vid.map(v => 'video:' + v.src)); }}""")


def tuval_dolu(pg, secici):
    return pg.evaluate(f"""() => {{ const c = document.querySelector('{secici}'); if (!c) return 0;
      const t = document.createElement('canvas'); t.width = 64; t.height = 40; const g = t.getContext('2d'); g.drawImage(c, 0, 0, 64, 40);
      const d = g.getImageData(0, 0, 64, 40).data; const s = new Set(); for (let i = 0; i < d.length; i += 4) s.add((d[i] >> 4) + '-' + (d[i + 1] >> 4) + '-' + (d[i + 2] >> 4)); return s.size; }}""")


def surukle(pg, secici, x_oran, kutu_secici):
    pg.locator(kutu_secici).scroll_into_view_if_needed()
    pg.wait_for_timeout(300)
    t = pg.locator(secici).bounding_box()
    r = pg.locator(kutu_secici).bounding_box()
    pg.mouse.move(t["x"] + t["width"] / 2, t["y"] + t["height"] / 2); pg.mouse.down()
    pg.mouse.move(r["x"] + r["width"] * x_oran, t["y"] + t["height"] / 2, steps=6); pg.mouse.up()


def basit_b(pg):
    print("[Basit: dönüştür/sahne]")
    basite_gec(pg)
    pg.click("[data-gorev=donustur]")
    pg.wait_for_selector(".bd-ne video", timeout=15000)
    pg.wait_for_timeout(2500)
    oynuyor = pg.evaluate("[...document.querySelectorAll('.bd-ne video')].map(v => v.readyState >= 2 && v.currentTime > 0 && !v.paused)")
    kontrol(f"dönüştür: 'Ne olsun?' kartlarında önce/sonra döngüleri oynuyor ({oynuyor})", len(oynuyor) == 3 and all(oynuyor))
    kontrol("dönüştür: 'kişiyi değiştir' kartında canlı 3D önce/sonra", tuval_dolu(pg, "canvas[data-bd-kisi]") > 6)
    etiketler = set()
    for _ in range(8):
        etiketler.add(pg.inner_text(".bd-ne .b-kart[data-id=stil] .bd-etiket")); pg.wait_for_timeout(250)
    kontrol(f"dönüştür: döngü etiketi Önce ↔ Sonra değişiyor ({etiketler})", etiketler == {"Önce", "Sonra"})
    pg.screenshot(path=str(EKRAN / "40_basit_donustur.png"), full_page=True)
    # kaynak: link (sahte modda test deseni)
    pg.click("[data-secim=dn_kaynak] .b-kart[data-id=link]")
    pg.fill("#bd-link", "https://example.com/dans.mp4")
    pg.click("#bd-link-indir")
    pg.wait_for_selector("#bd-tut-son", timeout=30000)
    pg.wait_for_timeout(800)
    kontrol("dönüştür: link → oynatıcı + iki tutamaklı kırpma çubuğu", pg.locator(".bd-ray .bd-tutamak").count() == 2 and "8 saniye seçili" in pg.inner_text("#bd-kirp-yazi"),
            pg.inner_text("#bd-kirp-yazi"))
    surukle(pg, "#bd-tut-son", 0.75, ".bd-ray")
    son = pg.evaluate("basitDonusturTest.D.son")
    kontrol(f"dönüştür: bitiş tutamağı sürüklendi (son={son})", 5.5 <= son <= 6.5 and "saniye seçili" in pg.inner_text("#bd-kirp-yazi"))
    # stil
    pg.click("[data-secim=dn_ne] .b-kart[data-id=stil]")
    pg.wait_for_selector(".bd-stiller .b-kart", timeout=10000)
    pg.wait_for_timeout(1500)
    yuklu = pg.evaluate("[...document.querySelectorAll('.bd-stiller img')].filter(i => i.naturalWidth > 0).length")
    kontrol(f"dönüştür: 22 stil kartı, her birinde aynı videonun o tarzdaki örneği ({yuklu})", pg.locator(".bd-stiller .b-kart").count() >= 22 and yuklu >= 22)
    pg.click(".bd-stiller .b-kart[data-id=suluboya]")
    pg.click("#bd-ne-ayar .b-cip >> nth=0")
    pg.wait_for_selector("#bd-kalite .b-fiyat:has-text('$')", timeout=30000)
    fiyatlar = pg.locator("#bd-kalite .b-fiyat").all_inner_texts()
    kontrol(f"dönüştür: 3 kalite kartı fiyatlı ({fiyatlar})", len(fiyatlar) == 3 and all("$" in f for f in fiyatlar))
    once = pg.inner_text("#bd-kalite [data-id=dengeli] .b-fiyat")
    kontrol("dönüştür: kırpma yazısında canlı fiyat", "fiyat ≈" in pg.inner_text("#bd-kirp-yazi"))
    surukle(pg, "#bd-tut-bas", 0.2, ".bd-ray")
    pg.wait_for_timeout(2500)
    sonra = pg.inner_text("#bd-kalite [data-id=dengeli] .b-fiyat")
    kontrol(f"dönüştür: kısım kısalınca fiyat değişti ({once} → {sonra})", once != sonra)
    pg.click("[data-secim=dn_kalite] .b-kart[data-id=hizli]")
    g = pg.evaluate("basitDonusturTest.govde()")
    kontrol("dönüştür: gövde = Pro isteği (stil + hızlı kademe 480p + seçili kısım)", g["mod"] == "stil" and g["stil"] == "suluboya" and g["kalite"] == "480p"
            and g["model"] and g["bas"] > 1, str(g)[:300])
    pg.screenshot(path=str(EKRAN / "41_basit_donustur_stil.png"), full_page=True)
    pg.click("#bd-yap")
    if onayla(pg, "basit_donustur"):
        pg.wait_for_selector("#bd-kaydirici video", timeout=60000)
        pg.locator("#bd-kaydirici").scroll_into_view_if_needed()
        pg.wait_for_timeout(500)
        kb = pg.locator("#bd-kaydirici").bounding_box()
        pg.mouse.click(kb["x"] + kb["width"] * .3, kb["y"] + kb["height"] / 2)
        kontrol("dönüştür: sonuç önce/sonra kaydırıcısı", "30" in (pg.get_attribute("#bd-kaydirici .kd-cizgi", "style") or ""))
        pg.click("#bd-sonuc button[data-g=yan]")
        kontrol("dönüştür: yan yana karşılaştırma", pg.locator("#bd-sonuc .bd-karsi.yan video").count() == 2)
        pg.screenshot(path=str(EKRAN / "42_basit_donustur_sonuc.png"), full_page=True)
    # nesne: ilk karede çerçevele
    pg.click("[data-secim=dn_ne] .b-kart[data-id=nesne]")
    pg.wait_for_selector(".bd-hedef-kutu canvas", timeout=15000)
    pg.locator(".bd-hedef-kutu").scroll_into_view_if_needed()
    pg.wait_for_timeout(800)
    kb = pg.locator(".bd-hedef-kutu canvas").bounding_box()
    pg.mouse.move(kb["x"] + kb["width"] * .3, kb["y"] + kb["height"] * .3); pg.mouse.down()
    pg.mouse.move(kb["x"] + kb["width"] * .7, kb["y"] + kb["height"] * .6, steps=5); pg.mouse.up()
    pg.wait_for_timeout(400)
    pg.locator("#bd-ne-ayar .b-cip", has_text="yeşil bir karavan").click()
    g = pg.evaluate("basitDonusturTest.govde()")
    kontrol("dönüştür: nesne — çerçeve çizildi, 'yerine ne gelsin' örnekten doldu", "1 yer işaretli" in pg.inner_text("#bd-hedef-yazi")
            and g["mod"] == "nesne" and len(g["hedef"]["katmanlar"]) == 1 and "karavan" in g["prompt"], str(g)[:300])
    pg.screenshot(path=str(EKRAN / "43_basit_donustur_nesne.png"), full_page=True)
    # kişi
    pg.click("[data-secim=dn_ne] .b-kart[data-id=kisi]")
    pg.click("[data-secim=dn_kisi] .b-kart >> nth=0")
    g = pg.evaluate("basitDonusturTest.govde()")
    kontrol("dönüştür: kişi — kişilerimden seçildi → hareket aktar", g["mod"] == "hareket" and len(g["karakterler"]) == 1 and "@Deneme_Ayşe" in g["prompt"], str(g)[:200])
    # sen anla
    pg.click("[data-secim=dn_ne] .b-kart[data-id=oto]")
    pg.click("#bd-ne-ayar .b-cip >> nth=0")
    pg.click("#bd-oner")
    pg.wait_for_selector(".bd-oneri-kart", timeout=30000)
    g = pg.evaluate("basitDonusturTest.govde()")
    kontrol("dönüştür: 'Sen anla' önerisi sade dille (ücretsiz)", "💡" in pg.inner_text(".bd-oneri-kart") and g["mod"] in ("stil", "nesne", "hareket") and g["prompt"])
    pg.wait_for_selector("#bd-kalite .b-fiyat:has-text('$')", timeout=30000)
    kontrol("dönüştür: medya yüklü (kırık görsel/video yok)", not medya_yuklu(pg), str(medya_yuklu(pg))[:300])
    pg.click("#basit button:has-text('Tüm ayarlar')")
    pg.wait_for_selector("#dn-video", timeout=20000)
    pg.wait_for_timeout(1500)
    kontrol("dönüştür: Pro'da aç — aynı mod, video ve tarif Pro formunda", pg.is_visible("nav") and pg.locator(f".dn-mod.secili[data-mod={g['mod']}]").count() == 1
            and pg.input_value("#dn-prompt") == g["prompt"] and abs(float(pg.input_value("#dn-bas")) - g["bas"]) < 0.11)

    print("[Basit: sahne]")
    basite_gec(pg)
    pg.click("[data-gorev=sahne]")
    pg.wait_for_selector("#bs-tuval canvas", timeout=20000)
    pg.wait_for_function("document.querySelectorAll('#bs-sablonlar img').length >= 6", timeout=20000)
    pg.wait_for_timeout(800)
    kontrol("sahne: canlı 3D görünüm Basit ekranında çiziliyor", tuval_dolu(pg, "#bs-tuval canvas") > 6)
    kontrol("sahne: 6 hazır mekân kil önizlemeli, 27 nesne resimli", pg.locator("#bs-sablonlar .b-kart").count() == 6
            and pg.locator("#bs-nesneler .bs-nesne img").count() == 27)
    pg.fill("#bs-giris", "kafe kur, iki kişi masada otursun")
    pg.click("#bs-gonder")
    pg.wait_for_selector("#bs-mesajlar .ts-mesaj.asistan:has-text('Kafe kuruldu')", timeout=30000)
    kontrol("sahne: sohbetle kuruldu, 'Kimler var?' 2 kişi", pg.locator("#bs-kimler .bs-kisi").count() == 2, pg.inner_text("#bs-kimler")[:200])
    kontrol("sahne: içerik özeti", "insan" in pg.inner_text("#bs-icerik").lower())
    pg.click("#bs-kimler .bs-kisi >> nth=0 >> [data-secim=sh_kisi_0] .b-kart >> nth=1")
    pg.click("#bs-kimler .bs-kisi >> nth=0 >> summary")
    pg.click("#bs-kimler .bs-kisi >> nth=0 >> [data-secim=sh_poz_0] .b-kart[data-id=el_salliyor]")
    ref = pg.evaluate("""() => { const k = __taslak.nesneler.filter(o => o.userData.tur === 'insan'); return k.map(o => [o.userData.referans && o.userData.referans.ad, o.userData.poz]); }""")
    kontrol(f"sahne: kil kişiye yüz + duruş atandı ({ref})", any(r[0] == "Deneme Ayşe" and r[1] == "el_salliyor" for r in ref))
    n = pg.evaluate("__taslak.nesneler.length")
    pg.click("#bs-nesneler .bs-nesne[data-tur=kedi]")
    kontrol("sahne: resimli karttan nesne eklendi", pg.evaluate("__taslak.nesneler.length") == n + 1)
    pg.click("[data-secim=sh_kamera] .b-kart[data-id=dolly-in]")
    kam = pg.evaluate("__taslak.kamera")
    kontrol("sahne: hareketli kamera kartı → çekim kamerası A→B", kam["A"] and kam["B"] and kam["A"]["p"] != kam["B"]["p"])
    kontrol("sahne: kamera kartları canlı önizlemeli", tuval_dolu(pg, "#basit canvas[data-kamera=orbit]") > 4)
    pg.wait_for_selector("#bs-kalite .b-fiyat:has-text('$')", timeout=20000)
    kontrol("sahne: kalite kartları fotoğraf + video fiyatlı", pg.locator("#bs-kalite .b-fiyat:has-text('🎬')").count() == 3)
    pg.screenshot(path=str(EKRAN / "44_basit_sahne.png"), full_page=True)
    pg.click("#bs-foto")
    if onayla(pg, "basit_sahne_foto"):
        pg.wait_for_selector("#bs-adaylar .bs-adaylar img", timeout=90000)
        kontrol("sahne: kil render + fotoğraf adayları", pg.locator("#bs-adaylar .bs-adaylar .b-kart").count() == 2 and pg.evaluate("!!__taslak.taslak"))
        pg.click("#bs-adaylar .bs-adaylar .b-kart >> nth=1")
        pg.click("#bs-video")
        if onayla(pg, "basit_sahne_video"):
            pg.wait_for_selector("#bs-sonuc video", timeout=60000)
            kontrol("sahne: video aynı ekranda", True)
    pg.screenshot(path=str(EKRAN / "45_basit_sahne_sonuc.png"), full_page=True)
    pg.locator("#bs-sablonlar .b-kart[data-sablon=sokak]").click()
    pg.wait_for_timeout(800)
    kontrol("sahne: hazır mekân kartı sahneyi kurdu", any("sokak" in (m.get("metin") or "") for m in pg.evaluate("__taslak.sohbet.map(m => ({metin: m.metin}))")))
    pg.click("#bs-geri")
    kontrol("sahne: ↺ geri al", pg.evaluate("__taslak.sohbet.some(m => m.geri)"))
    kontrol("sahne: medya yüklü (kırık görsel/video yok)", not medya_yuklu(pg), str(medya_yuklu(pg))[:300])
    n = pg.evaluate("__taslak.nesneler.length")
    pg.click("#basit button:has-text('Tüm ayarlar')")
    pg.wait_for_selector("#taslak:not(.gizli)", timeout=10000)
    pg.wait_for_timeout(800)
    kontrol("sahne: Pro'da aç — aynı sahne 3D Taslak'ta, tuval yerine döndü", pg.is_visible("nav") and pg.evaluate("__taslak.nesneler.length") == n
            and pg.locator("#ts-tuval-kutu canvas").count() == 1 and tuval_dolu(pg, "#ts-tuval-kutu canvas") > 4)
    pg.screenshot(path=str(EKRAN / "46_pro_taslak_basitten.png"))

    print("[Basit: telefon genişliği]")
    pg.set_viewport_size({"width": 390, "height": 844})
    basite_gec(pg)
    for gorev, bekle in (("donustur", ".bd-ne video"), ("sahne", "#bs-tuval canvas")):
        pg.click("button:has-text('Ana ekran')") if pg.locator("#basit button:has-text('Ana ekran')").count() else None
        pg.click(f"[data-gorev={gorev}]")
        pg.wait_for_selector(bekle, timeout=20000)
        pg.wait_for_timeout(1200)
        tasma = pg.evaluate("document.documentElement.scrollWidth")
        kontrol(f"telefon: {gorev} yatay taşma yok ({tasma}px)", tasma <= 392)
        pg.screenshot(path=str(EKRAN / f"47_telefon_{gorev}.png"), full_page=True)
    pg.click("#basit button:has-text('Ana ekran')")
    pg.set_viewport_size({"width": 1400, "height": 950})
    pg.click("#mod-anahtar button[data-mod=pro]")

    basit_c(pg)


def _resimler_yuklu(pg):
    return pg.evaluate("""() => [...document.querySelectorAll('#basit img')].filter(i => i.complete && i.src).every(i => i.naturalWidth > 0)""")


def basit_c(pg):
    print("[Basit: ürün/kapak/tarif]")
    urun = VERI / "urun_basit.png"
    gorsel(urun, "0x3366cc", "500x500")
    basite_gec(pg)
    pg.click("button:has-text('Ana ekran')") if pg.locator("#basit button:has-text('Ana ekran')").count() else None
    pg.wait_for_selector("[data-gorev=urun]")

    # --- Ürün videosu ---
    pg.click("[data-gorev=urun]")
    pg.wait_for_selector("#bu-senaryo", timeout=20000)
    pg.wait_for_timeout(1200)
    kontrol("ürün: 10 soru, biçim + ortam kartlarında örnek görsel", pg.locator("#basit .b-soru").count() == 10
            and pg.locator("[data-secim=format] .b-gorsel img").count() == 5 and pg.locator("[data-secim=ortam] .b-gorsel img").count() == 6
            and _resimler_yuklu(pg))
    kontrol("ürün: her biçim kartında örnek konuşma", pg.locator("[data-secim=format] .b-ornek-soz").count() == 5)
    pg.set_input_files("#basit .b-gorsel-sec input[type=file] >> nth=0", str(urun))
    pg.wait_for_selector("#basit .b-gorsel-sec .onizleme img")
    pg.click("#bu-ad ~ .b-cipler .b-cip >> nth=0")
    pg.click("#bu-acik ~ .b-cipler .b-cip >> nth=0")
    kontrol("ürün: örnek cümle tıklayınca kutu doldu", pg.input_value("#bu-ad") == "Lumi C vitamini serumu" and "aydınlatıyor" in pg.input_value("#bu-acik"))
    kontrol("ürün: kayıtlı kişi + yapay zekâ kişileri", pg.locator("[data-secim=kisi] .b-kart").count() >= 7
            and pg.locator("[data-secim=kisi] .b-kart.secili").count() == 1)
    pg.click("[data-secim=format] .b-kart[data-id=tepki]")
    pg.click("[data-secim=hedef] .b-kart[data-id='8']")
    pg.click("#bu-kalip")
    pg.wait_for_function("document.querySelector('#bu-senaryo').value.includes('Lumi')", timeout=10000)
    kontrol("ürün: hazır kalıp seçilen biçimle doldu", "gerçek mi" in pg.input_value("#bu-senaryo"))
    kontrol("ürün: konuşma süresi canlı", "saniye konuşma" in pg.inner_text("#bu-sure"))
    pg.click("#bu-yaz")
    if onayla(pg, "basit_urun_senaryo"):
        pg.wait_for_function("document.querySelector('#bu-senaryo').value.includes('Sahte senaryo')", timeout=30000)
        kontrol("ürün: yapay zekâ senaryosu kutuya yazıldı (abonelik, $0)", True)
    pg.wait_for_selector("[data-secim=sesSec] .b-kart", timeout=30000)
    sesli = pg.locator("[data-secim=sesSec] .b-kart").count() > 1
    kontrol("ürün: ses kartları (" + ("dinletili" if sesli else "kendi sesi") + ")",
            (pg.locator("[data-secim=sesSec] .b-dinle").count() > 0) if sesli else pg.locator("[data-secim=sesSec] .b-kart[data-id=veo]").count() == 1)
    pg.click("[data-secim=ortam] .b-kart[data-id=mutfak]")
    pg.wait_for_selector("#bu-canli .b-fiyat:has-text('$')", timeout=20000)
    pg.wait_for_selector("#bu-kare-kalite .b-fiyat:has-text('$')", timeout=20000)
    kontrol("ürün: canlılık kartlarında fiyat", pg.locator("#bu-canli .b-kart").count() >= 2)
    pg.click("[data-secim=kareKalite] .b-kart[data-id=hizli]")
    pg.click("#bu-kare-yap")
    if onayla(pg, "basit_urun_kare"):
        pg.wait_for_selector(".b-aday img", timeout=30000)
        kontrol("ürün: 2 ilk kare adayı, biri seçili", pg.locator(".b-aday").count() == 2 and pg.locator(".b-aday.secili").count() == 1)
        pg.click(".b-aday >> nth=1")
        kontrol("ürün: başka kare seçilebiliyor", "secili" in (pg.get_attribute(".b-aday >> nth=1", "class") or ""))
    pg.screenshot(path=str(EKRAN / "40_basit_urun.png"), full_page=True)
    pg.click("#bu-video-yap")
    if onayla(pg, "basit_urun_video"):
        pg.wait_for_selector("#bu-sonuc video", timeout=60000)
        kontrol("ürün: konuşan video aynı ekranda", True)
    pg.click("#basit button:has-text('Tüm ayarlar')")
    pg.wait_for_selector("#ugc-urun-adi", timeout=20000)
    pg.wait_for_timeout(800)
    kontrol("ürün → Pro'da aç: UGC formu aynı değerlerle", pg.is_visible("nav") and pg.input_value("#ugc-urun-adi") == "Lumi C vitamini serumu"
            and pg.input_value("#ugc-sablon") == "tepki" and "Sahte senaryo" in pg.input_value("#ugc-senaryo")
            and pg.locator("#ugc-1 .secim-cipler .cip.secili").count() == 1)

    # --- Kapak / fikir ---
    basite_gec(pg)
    pg.click("[data-gorev=kapak]")
    pg.wait_for_selector("[data-secim=amac] .b-kart", timeout=20000)
    pg.wait_for_timeout(800)
    kontrol("kapak: 4 amaç kartı örnek görselli", pg.locator("[data-secim=amac] .b-gorsel img").count() == 4 and _resimler_yuklu(pg))
    pg.click("[data-secim=amac] .b-kart[data-id=instagram]")
    kontrol("kapak: amaç değişince şekil + örnekler değişti", "secili" in pg.get_attribute("[data-secim=oran] .b-kart[data-id='1:1']", "class")
            and "latte" in pg.inner_text("#bk-konu ~ .b-cipler") and pg.locator("#bk-yt-url").count() == 0)
    pg.click("[data-secim=amac] .b-kart[data-id=youtube]")
    pg.click("#bk-konu ~ .b-cipler .b-cip >> nth=0")
    pg.fill("#bk-yt-url", "https://youtu.be/dQw4w9WgXcQ")
    pg.click("#bk-yt-oku")
    pg.wait_for_selector(".b-yt .yt-bilgi", timeout=20000)
    pg.click("[data-secim=kanal] .b-kart[data-id=evet]")
    pg.wait_for_selector("#bk-kanal img", timeout=20000)
    kontrol("kapak: kanalın kapakları stil örneği olarak göründü", pg.locator("#bk-kanal img").count() >= 3)
    pg.click("#bk-yt-brief")
    if onayla(pg, "basit_kapak_brief"):
        pg.wait_for_function("document.querySelector('#bk-konu').value.includes('fake')", timeout=30000)
        kontrol("kapak: videodan konu çıkarıldı (ücretsiz)", True)
    pg.click("[data-secim=sayi] .b-kart[data-id='3']")
    pg.click("[data-secim=adet] .b-kart[data-id='1']")
    pg.click("[data-secim=kalite] .b-kart[data-id=nano-banana]")
    kontrol("kapak: kalite kartında toplam fiyat", "$" in pg.inner_text("[data-kalite-fiyat=nano-banana]"))
    pg.click("#bk-fikir")
    if onayla(pg, "basit_kapak_fikir"):
        pg.wait_for_selector(".b-fikir", timeout=30000)
        kontrol("kapak: 3 fikir kartı", pg.locator(".b-fikir").count() == 3)
        kontrol("kapak: varsayılan olarak yalnız 2 fikir seçili", pg.locator(".b-fikir.secili").count() == 2)
        pg.click(".b-fikir-ust >> nth=1")
        pg.click(".b-fikir-ust >> nth=2")
        kontrol("kapak: fikir işareti kaldırılıp eklenebiliyor", "2 fikir seçili" in pg.inner_text("#bk-alt") and pg.locator(".b-fikir.secili").count() == 2
                and "secili" not in pg.get_attribute(".b-fikir >> nth=1", "class"))
    pg.screenshot(path=str(EKRAN / "41_basit_kapak.png"), full_page=True)
    pg.click("#bk-ciz")
    if onayla(pg, "basit_kapak_ciz"):
        pg.wait_for_selector("#bk-sonuc h3:has-text('Hazır')", timeout=60000)
        kontrol("kapak: 2 fikrin resimleri geldi", pg.locator("#bk-sonuc .b-sonuc-oge img").count() == 2)
        pg.click("#bk-sonuc button:has-text('YouTube') >> nth=0")
        try:
            pg.wait_for_selector(".yt-perde", timeout=15000)
        except Exception:
            pass
        kontrol("kapak: YouTube'da nasıl görünür önizlemesi", pg.is_visible(".yt-perde"))
        pg.click(".yt-perde button:has-text('Kapat')")
    pg.click("#basit button:has-text('Tüm ayarlar')")
    pg.wait_for_selector("#fk-brief", timeout=20000)
    pg.wait_for_timeout(500)
    kontrol("kapak → Pro'da aç: Fikir formu aynı değerlerle", "fake" in pg.input_value("#fk-brief") and pg.input_value("#fk-sayi") == "3"
            and pg.input_value("#fk-kategori") == "youtube_thumbnail" and pg.input_value("#fk-model") == "nano-banana")

    # --- Hazır tarifler ---
    basite_gec(pg)
    kontrol("ana ekranda ayrı Tarifler kartı yok, Hikâye kartı var", pg.locator("[data-gorev=tarif]").count() == 0
            and pg.locator("[data-gorev=hikaye]").count() == 1)
    pg.click("[data-gorev=resim]")
    pg.click(".b-tarif-ac")
    pg.wait_for_selector(".b-tarif-pencere .b-tarif-kart", timeout=20000)
    kontrol("resim ekranı tarif penceresi: yalnız resim tarifleri", pg.locator(".b-tarif-pencere .b-tarif-kart").count() == 2)
    pg.keyboard.press("Escape")
    basite_gec(pg)
    pg.click("[data-gorev=video]")
    pg.click(".b-tarif-ac")
    pg.wait_for_selector(".b-tarif-pencere .b-tarif-kart", timeout=20000)
    pg.wait_for_selector(".b-tarif-pencere [data-tarif-fiyat]:has-text('$')", timeout=20000)
    pg.wait_for_timeout(800)
    kontrol("video ekranı tarif penceresi: video tarifleri, örnek görsel + kamera önizlemesi + fiyat",
            pg.locator(".b-tarif-pencere .b-tarif-kart").count() == 3
            and pg.locator(".b-tarif-pencere .b-gorsel img").count() >= 2 and pg.locator(".b-tarif-pencere canvas[data-kamera]").count() >= 1 and _resimler_yuklu(pg))
    pg.screenshot(path=str(EKRAN / "42_basit_tarifler.png"))
    pg.click("[data-tarif='03-gorsele-kamera-hareketi']")
    pg.wait_for_selector("[data-secim=tarif_hareket] canvas[data-kamera]", timeout=20000)
    pg.wait_for_timeout(1200)
    a = pg.evaluate("() => document.querySelector('[data-secim=tarif_hareket] canvas[data-kamera=dolly-in]').toDataURL()")
    pg.wait_for_timeout(700)
    kontrol("tarif: kamera hareketi canlı kartlarla seçiliyor", pg.locator("[data-secim=tarif_hareket] .b-kart").count() >= 10
            and a != pg.evaluate("() => document.querySelector('[data-secim=tarif_hareket] canvas[data-kamera=dolly-in]').toDataURL()"))
    pg.click("#basit .b-gorsel-sec button:has-text('Albümümden')")
    pg.wait_for_selector("#basit .b-album img", timeout=10000)
    pg.click("#basit .b-album img >> nth=0")
    kontrol("tarif: albümden resim seçildi", pg.locator("#basit .b-gorsel-sec .onizleme img").count() == 1)
    pg.click("[data-secim=tarif_hareket] .b-kart[data-id=orbit]")
    pg.click("#bt-aksiyon ~ .b-cipler .b-cip >> nth=0")
    pg.click("#bt-yap")
    if onayla(pg, "basit_tarif_kamera"):
        pg.wait_for_selector("#bt-sonuc video", timeout=60000)
        kontrol("tarif: video aynı ekranda", True)
    pg.click("#basit button:has-text('← Video')")
    pg.wait_for_selector("#b-ne", timeout=15000)
    kontrol("tarif geri tuşu Video ekranına döner", pg.locator(".b-tarif-ac").count() == 1)
    basite_gec(pg)
    pg.click("[data-gorev=resim]")
    pg.click(".b-tarif-ac")
    pg.click(".b-tarif-pencere [data-tarif='02-karakter-sahnede']")
    pg.wait_for_selector("#basit .secim-cipler .cip")
    pg.click("#basit .secim-cipler .cip >> nth=0")
    pg.click("#bt-sahne ~ .b-cipler .b-cip >> nth=1")
    pg.click("[data-secim=tarif_oran] .b-kart[data-id=yatay]")
    pg.click("#bt-yap")
    if onayla(pg, "basit_tarif_sahne"):
        pg.wait_for_selector("#bt-sonuc img", timeout=60000)
        kontrol("tarif: resim aynı ekranda", True)
    pg.click("#basit button:has-text('Tüm ayarlar')")
    pg.wait_for_selector("#tarif-form-alan:not(.gizli) #tarif-form label", timeout=20000)
    kontrol("tarif → Pro'da aç: aynı tarif aynı değerlerle", "Karlı" in pg.input_value("#tarif-form textarea")
            and pg.input_value("#tarif-form select") == "yatay" and pg.locator("#tarif-form .cip.secili").count() == 1)

    # --- Filmlerim: kayıtlı film listede görünür, açılır ve yenilemeden sonra geri gelir ---
    basite_gec(pg)
    pid = pg.evaluate("""async () => (await (await fetch('/api/hikaye/projeler', {method: 'POST', headers: {'content-type': 'application/json'},
      body: JSON.stringify({metin: 'Test filmi', plan: {baslik: 'Test Filmi', oyuncular: [], sahneler: [
        {id: 't1', ozet: 'Bir', kare: 'a', hareket: 'b', kamera: 'yok', sure: 5}, {id: 't2', ozet: 'İki', kare: 'c', hareket: 'd', kamera: 'yok', sure: 5}]}})})).json()).id""")
    pg.click("#basit button:has-text('Ana ekran')") if pg.locator("#basit button:has-text('Ana ekran')").count() else None
    pg.click("[data-gorev=hikaye]")
    pg.wait_for_selector(f".hk-film-kart[data-proje='{pid}']", timeout=20000)
    pg.click(f".hk-film-kart[data-proje='{pid}']")
    pg.wait_for_function("document.querySelectorAll('.hk-sahne').length === 2", timeout=10000)
    pg.reload(); pg.wait_for_selector("#hk-metin", timeout=20000)
    pg.evaluate(f"window.__onaySayac = {ONAY_SAYAC}")   # yenileme sayacı sıfırlar; testin sayacıyla eşitle
    pg.wait_for_function("document.querySelectorAll('.hk-sahne').length === 2", timeout=10000)
    kontrol("Filmlerim: kayıtlı film açılır, yenileyince kaldığı yerden gelir", pg.input_value("#hk-metin") == "Test filmi")
    pg.click(".hk-yeni"); pg.wait_for_timeout(400)
    kontrol("Filmlerim: Yeni film boş ekran açar", pg.locator(".hk-sahne").count() == 0 and pg.input_value("#hk-metin") == "")
    pg.evaluate(f"fetch('/api/hikaye/projeler/{pid}', {{method: 'DELETE'}})")

    # --- Telefon genişliği ---
    pg.set_viewport_size({"width": 390, "height": 844})
    tasma = []
    for gorev, bekle_ in (("urun", "#bu-senaryo"), ("kapak", "[data-secim=amac]"), ("hikaye", "#hk-metin")):
        pg.click("#basit button:has-text('Ana ekran')") if pg.locator("#basit button:has-text('Ana ekran')").count() else None
        pg.click(f"[data-gorev={gorev}]")
        pg.wait_for_selector(bekle_, timeout=20000)
        pg.wait_for_timeout(600)
        pg.screenshot(path=str(EKRAN / f"43_telefon_{gorev}.png"), full_page=True)
        if pg.evaluate("() => document.documentElement.scrollWidth") > 392:
            tasma.append(gorev)
    kontrol("telefon (390 px): yatay taşma yok", not tasma, str(tasma))


def basit_a(pg, yuz):
    """Basit mod: 🪄 Resmimi değiştir · 🧑 Kişilerim · 🖼️ Albümüm (kart → seçimler → onay → sonuç)."""
    print("[Basit: değiştir/kişi/albüm]")
    def gorseller_tamam(ad):
        bozuk = pg.evaluate("""() => [...document.querySelectorAll('#basit img')].filter(i => i.complete && !i.naturalWidth).map(i => i.src)""")
        kontrol(f"{ad}: bütün görseller yüklendi", not bozuk, str(bozuk[:3]))
    def bildirim_bekle(metin, sure=40000):
        try:
            pg.wait_for_function(f"document.querySelector('#bildirim').textContent.includes({metin!r})", timeout=sure)
            return True
        except Exception:
            return False
    basite_gec(pg)
    pg.wait_for_selector("#basit .b-gorev")

    # ---- Albümüm ----
    pg.click("[data-gorev='album']")
    try:
        pg.wait_for_selector("#ba-al-izgara .ba-oge img", timeout=15000)
        ok = True
    except Exception:
        ok = False
    kontrol("albüm: rehberli ekran açıldı (Pro'ya atmadı), küçük resim ızgarası", ok and pg.is_visible("#basit") and not pg.is_visible("nav"))
    kontrol("albüm: filtre çipleri (Hepsi/Resimler/Videolar/Sevdiklerim)", pg.locator("#ba-al-filtre .b-cip").count() >= 4)
    pg.wait_for_timeout(800)
    gorseller_tamam("albüm")
    pg.screenshot(path=str(EKRAN / "40_basit_album.png"), full_page=True)
    toplam = pg.locator("#ba-al-izgara .ba-oge").count()
    pg.click("#ba-al-filtre [data-filtre=video]")
    pg.wait_for_timeout(1200)
    n_video = pg.locator("#ba-al-izgara .ba-oge").count()
    kontrol("albüm: Videolar çipi yalnız video gösteriyor", n_video > 0 and n_video == pg.locator("#ba-al-izgara .ba-oge video").count(), f"{n_video}")
    pg.click("#ba-al-filtre [data-filtre=resim]")
    pg.wait_for_timeout(1200)
    n_resim = pg.locator("#ba-al-izgara .ba-oge").count()
    kontrol("albüm: Resimler çipi yalnız resim gösteriyor", n_resim > 0 and pg.locator("#ba-al-izgara .ba-oge video").count() == 0)
    pg.click("#ba-al-filtre [data-filtre=hepsi]")
    pg.fill("#ba-al-ara", "kedi")
    pg.wait_for_timeout(1300)
    kediler = pg.locator("#ba-al-izgara .ba-oge").count()
    kontrol("albüm: arama süzdü", 0 < kediler < toplam, f"{kediler}/{toplam}")
    pg.fill("#ba-al-ara", "")
    pg.wait_for_timeout(1300)
    fav_once = pg.inner_text("#ba-al-filtre [data-filtre=fav]")
    pg.locator("#ba-al-izgara .ba-oge [data-dugme=sev]").first.click()
    pg.wait_for_function(f"document.querySelector('#ba-al-filtre [data-filtre=fav]').textContent !== {fav_once!r}", timeout=8000)
    pg.click("#ba-al-filtre [data-filtre=fav]")
    pg.wait_for_timeout(1200)
    kontrol("albüm: ❤️ Sevdim + Sevdiklerim çipi", pg.locator("#ba-al-izgara .ba-oge").count() >= 1 and pg.locator("#ba-al-izgara .ba-oge-kalp").count() >= 1)
    pg.click("#ba-al-filtre [data-filtre=hepsi]")
    pg.wait_for_timeout(1200)
    # tam ekran görüntüleyici
    pg.locator("#ba-al-izgara .ba-oge .ba-oge-medya img").first.click()
    pg.wait_for_selector("#goruntuleyici", timeout=5000)
    kontrol("albüm: dokununca tam ekran görüntüleyici", pg.locator("#goruntuleyici .goruntu-medya").count() == 1)
    pg.keyboard.press("Escape")
    # çoklu seçim
    pg.click("#ba-al-sec")
    resimler = pg.locator("#ba-al-izgara .ba-oge:has(img) .ba-oge-medya")
    resimler.nth(0).click(); resimler.nth(1).click()
    kontrol("albüm: Seç modu, 2 seçili", "2 seçili" in pg.inner_text("#ba-al-cubuk"))
    pg.screenshot(path=str(EKRAN / "41_basit_album_sec.png"))
    pg.click("#ba-al-cubuk button:has-text('Karşılaştır')")
    pg.wait_for_selector("#duzen:not(.gizli) .karsi-izgara", timeout=8000)
    kontrol("albüm: Karşılaştır (yan yana)", pg.locator(".karsi-hucre").count() == 2)
    pg.click("#duzen .duzen-ust button")
    with pg.expect_download(timeout=10000) as indirme:
        pg.click("#ba-al-cubuk button:has-text('Hepsini indir')")
    kontrol("albüm: Hepsini indir (zip)", indirme.value.suggested_filename.endswith(".zip"))
    pg.click("#ba-al-cubuk button:has-text('Klasöre koy')")
    pg.wait_for_selector("#onay:not(.gizli) #ba-klasor-ad")
    pg.fill("#ba-klasor-ad", "Basit klasör")
    pg.click("#onay-evet")
    try:
        pg.wait_for_selector("#ba-al-filtre .b-cip:has-text('Basit klasör')", timeout=8000)
        ok = True
    except Exception:
        ok = False
    kontrol("albüm: Klasöre koy → klasör çipi", ok)
    pg.click("#ba-al-filtre .b-cip:has-text('Basit klasör')")
    pg.wait_for_timeout(1200)
    kontrol("albüm: klasör çipi süzüyor", 1 <= pg.locator("#ba-al-izgara .ba-oge").count() <= 2)
    pg.click("#ba-al-filtre [data-filtre=hepsi]")
    pg.wait_for_timeout(1200)
    once = pg.locator("#ba-al-izgara .ba-oge").count()
    pg.locator("#ba-al-izgara .ba-oge:has(img) .ba-oge-medya").last.click()
    pg.click("#ba-al-cubuk button:has-text('Sil')")
    kontrol("albüm: silmek için ikinci dokunuş isteniyor", "tekrar tıkla" in pg.inner_text("#bildirim"))
    pg.click("#ba-al-cubuk button:has-text('Sil')")
    pg.wait_for_timeout(1500)
    kontrol("albüm: seçilen silindi", pg.locator("#ba-al-izgara .ba-oge").count() < once)
    pg.click("#ba-al-sec")
    # bir daha yap (aynı ayarlarla, satın alma onayıyla)
    tekrar = pg.locator("#ba-al-izgara .ba-oge [data-dugme=tekrar]:visible")
    if kontrol("albüm: 'Bir daha yap' düğmesi", tekrar.count() >= 1):
        tekrar.first.click()
        if onayla(pg, "basit_bir_daha"):
            kontrol("albüm: bir daha yap başladı", bildirim_bekle("albümde", 8000))
    pg.wait_for_timeout(2500)
    # videoya çevir → Video yap, başlangıç resmi hazır
    pg.locator("#ba-al-izgara .ba-oge [data-dugme=video]").first.click()
    pg.wait_for_selector("#b-ne", timeout=15000)
    kontrol("albüm: Videoya çevir → video ekranı + başlangıç resmi", pg.locator("canvas[data-kamera]").count() > 0
            and pg.locator(".b-soru:has-text('Nereden başlasın') .dosya-alan img").count() == 1)

    # ---- Resmimi değiştir (albümden) ----
    pg.click("button:has-text('Ana ekran')")
    pg.click("[data-gorev='album']")
    pg.wait_for_selector("#ba-al-izgara [data-dugme=degistir]", timeout=15000)
    pg.locator("#ba-al-izgara [data-dugme=degistir]").first.click()
    pg.wait_for_selector("#ba-dg-kaynak .ba-secilen img", timeout=15000)
    kontrol("değiştir: albümden seçilen resim hazır", True)
    kontrol("değiştir: 7 iş kartı, her birinde önce/sonra örneği", pg.locator("[data-secim=dg_eylem] .b-kart").count() == 7
            and pg.locator("[data-secim=dg_eylem] .ba-os img").count() == 14)
    pg.wait_for_timeout(1000)
    gorseller_tamam("değiştir")
    pg.screenshot(path=str(EKRAN / "42_basit_degistir.png"), full_page=True)
    pg.click("[data-secim=dg_eylem] .b-kart[data-id=sil]")
    pg.wait_for_selector(".ba-tuval")
    pg.click("#ba-dg-yap")
    kontrol("değiştir: boyamadan silinmiyor (sade uyarı)", "boya" in pg.inner_text("#bildirim") and not pg.is_visible("#onay"))
    pg.click("[data-secim=dg_eylem] .b-kart[data-id=bolge]")
    pg.wait_for_selector(".ba-tuval")
    pg.wait_for_timeout(500)
    pg.locator(".ba-tuval").scroll_into_view_if_needed()
    pg.wait_for_timeout(300)
    kb = pg.locator(".ba-tuval").bounding_box()
    x0, y0, w, hh = kb["x"], kb["y"], kb["width"], kb["height"]
    pg.mouse.move(x0 + w * .3, y0 + hh * .3); pg.mouse.down()
    for a, b in [(.45, .35), (.5, .5), (.35, .55)]:
        pg.mouse.move(x0 + w * a, y0 + hh * b, steps=5)
    pg.mouse.up()
    kontrol("değiştir: fırçayla boyandı (1 yer)", "1 yer" in pg.inner_text("#ba-boya-bilgi"))
    pg.click(".b-soru:has-text('Ne olsun') .b-cip >> nth=0")
    pg.click("[data-secim=dg_kalite] .b-kart[data-id=nano-banana]")
    kontrol("değiştir: kalite kartlarında fiyat", "$" in pg.inner_text("#ba-dg-kalite"))
    pg.screenshot(path=str(EKRAN / "43_basit_degistir_boya.png"), full_page=True)
    pg.click("#ba-dg-yap")
    if onayla(pg, "basit_degistir"):
        try:
            pg.wait_for_selector("#ba-dg-sonuc .ba-kaydirici", timeout=40000)
            ok = True
        except Exception:
            ok = False
        kontrol("değiştir: sonuç önce/sonra kaydırıcısıyla", ok, pg.inner_text("#ba-dg-sonuc")[:200])
        if ok:
            pg.locator(".ba-kaydirici").scroll_into_view_if_needed()
            pg.wait_for_timeout(400)
            kb = pg.locator(".ba-kaydirici").bounding_box()
            pg.mouse.click(kb["x"] + kb["width"] * .25, kb["y"] + kb["height"] / 2)
            kontrol("değiştir: kaydırıcı sürüklenebiliyor", "25" in (pg.get_attribute(".ba-kaydirici .kd-cizgi", "style") or ""))
            pg.locator("#ba-dg-sonuc").scroll_into_view_if_needed()
            pg.screenshot(path=str(EKRAN / "44_basit_degistir_sonuc.png"))
    # Pro'da aç: aynı resim + boyanan yer + talimat
    pg.click("#ba-dg-adimlar button:has-text('Tüm ayarlar')")
    try:
        pg.wait_for_function("document.querySelector('#dz-talimat') && document.querySelector('#dz-talimat').value.length > 3", timeout=10000)
        ok = pg.locator("#dz-yan .katman-cip").count() == 1
    except Exception:
        ok = False
    kontrol("değiştir: Pro'da aç → aynı resim, boyanan yer ve istek", ok)
    pg.click("#duzen .duzen-ust button")
    basite_gec(pg)
    pg.click("[data-gorev=degistir]")
    pg.wait_for_selector("#ba-dg-kaynak", state="attached")
    pg.locator(".b-soru:has-text('Hangi resmi') .ba-kucuk").first.click()
    pg.click("[data-secim=dg_eylem] .b-kart[data-id=tarz]")
    pg.wait_for_selector("[data-secim=dg_stil] .b-kart")
    pg.click("[data-secim=dg_stil] .b-kart[data-id=suluboya]")
    pg.click("[data-secim=dg_adet] .b-kart[data-id='2']")
    pg.click("[data-secim=dg_kalite] .b-kart[data-id=nano-banana]")
    pg.click("#ba-dg-yap")
    if onayla(pg, "basit_tarz"):
        try:
            pg.wait_for_selector("#ba-dg-sonuc .ba-sonuc-sec .ba-kucuk", timeout=40000)
            ok = pg.locator("#ba-dg-sonuc .ba-sonuc-sec .ba-kucuk").count() == 2
        except Exception:
            ok = False
        kontrol("değiştir: tarz (suluboya) × 2 sonuç, aralarından seçilir", ok)
    pg.click("[data-secim=dg_eylem] .b-kart[data-id=kisi]")
    pg.wait_for_selector(".b-soru:has-text('Kim olsun') .cip")
    if pg.locator(".b-soru:has-text('Kim olsun') .cip.secili").count() == 0:
        pg.locator(".b-soru:has-text('Kim olsun') .cip").first.click()
    pg.click("[data-secim=dg_adet] .b-kart[data-id='1']")
    pg.click("#ba-dg-yap")
    if onayla(pg, "basit_kisi_degistir"):
        try:
            pg.wait_for_selector("#ba-dg-sonuc .ba-kaydirici", timeout=40000)
            ok = True
        except Exception:
            ok = False
        kontrol("değiştir: kişiyi değiştir (kayıtlı kişiyle) bitti", ok)
    pg.click("[data-secim=dg_eylem] .b-kart[data-id=benzer]")
    pg.click("#ba-dg-yap")
    kontrol("değiştir: benzerlerini yap yazı istemeden teklif veriyor", onayla(pg, "basit_benzer"))
    pg.wait_for_timeout(1500)

    # ---- Kişilerim ----
    pg.click("button:has-text('Ana ekran')")
    pg.click("[data-gorev=kisi]")
    pg.wait_for_selector("#ba-ks-liste .ba-kisi", timeout=15000)
    kisi0 = pg.locator("#ba-ks-liste .ba-kisi").count()
    kontrol("kişi: rehberli ekran + kayıtlı kişilerin büyük kartları", kisi0 >= 1 and not pg.is_visible("nav"))
    pg.screenshot(path=str(EKRAN / "45_basit_kisi.png"), full_page=True)
    pg.click("[data-secim=ks_yol] .b-kart[data-id=foto]")
    pg.wait_for_selector(".ba-ipucu-kart")
    pg.wait_for_timeout(800)
    kontrol("kişi: iyi/kötü fotoğraf örnekleri (5)", pg.locator(".ba-ipucu-kart img").count() == 5)
    gorseller_tamam("kişi")
    pg.screenshot(path=str(EKRAN / "46_basit_kisi_foto.png"), full_page=True)
    pg.set_input_files("#ba-ks-dosya", str(yuz))
    pg.fill("#ba-ks-ad", "Basit Ali")
    pg.click("#ba-ks-kaydet")
    try:
        pg.wait_for_selector(".ba-kaydedildi", timeout=10000)
        ok = pg.locator("#ba-ks-liste .ba-kisi").count() == kisi0 + 1
    except Exception:
        ok = False
    kontrol("kişi: fotoğraftan kaydedildi", ok)
    pg.click("#ba-ks-aci")
    pg.wait_for_selector(".ba-aci-panel [data-secim=aci_model] .b-kart", timeout=15000)   # önce model + görünüm seçilir
    pg.click("#ba-aci-basla")
    if onayla(pg, "basit_aci_seti"):
        kontrol("kişi: farklı açılardan çoğaltıldı ve kişiye eklendi", bildirim_bekle("açılar eklendi"))
    pg.click("[data-secim=ks_yol] .b-kart[data-id=ai]")
    pg.wait_for_selector("#ba-ks-tanim")
    pg.click(".b-soru:has-text('Nasıl biri') .b-cip >> nth=2")
    pg.fill("#ba-ks-ad", "Basit Teyze")
    pg.click("[data-secim=ks_adet] .b-kart[data-id='2']")
    kontrol("kişi: AI kalite kartlarında fiyat", "$" in pg.inner_text("[data-secim=ks_kalite]"))
    pg.screenshot(path=str(EKRAN / "47_basit_kisi_ai.png"), full_page=True)
    pg.click("#ba-ks-ai")
    if onayla(pg, "basit_kisi_ai"):
        try:
            pg.wait_for_selector(".ba-aday-kart", timeout=40000)
            ok = pg.locator(".ba-aday-kart").count() == 2
        except Exception:
            ok = False
        kontrol("kişi: 2 yüz seçeneği geldi", ok)
        if ok:
            pg.locator(".ba-aday-kart").first.click()
            try:
                pg.wait_for_selector(".ba-kaydedildi:has-text('Basit Teyze')", timeout=10000)
                ok = True
            except Exception:
                ok = False
            kontrol("kişi: seçilen yüzle kaydedildi", ok)
    pg.click("[data-secim=ks_yol] .b-kart[data-id=album]")
    pg.wait_for_selector("#ba-ks-album .ba-kucuk", timeout=10000)
    pg.locator("#ba-ks-album .ba-kucuk").first.click()
    pg.fill("#ba-ks-ad", "Albümden Biri")
    pg.click("#ba-ks-albumden")
    try:
        pg.wait_for_selector(".ba-kaydedildi:has-text('Albümden Biri')", timeout=10000)
        ok = True
    except Exception:
        ok = False
    kontrol("kişi: albümdeki resimden kaydedildi", ok)
    pg.locator(".ba-kisi:has-text('Basit Ali') button:has-text('Bununla video yap')").click()
    pg.wait_for_selector("#b-ne", timeout=15000)
    pg.wait_for_timeout(500)
    kontrol("kişi: Bununla video yap → kişi seçili", pg.locator(".b-soru:has-text('İçinde belli biri') .cip.secili").count() == 1
            and "Basit Ali" in pg.inner_text(".b-soru:has-text('İçinde belli biri') .cip.secili"))

    # ---- Telefon genişliği ----
    pg.set_viewport_size({"width": 390, "height": 844})
    pg.click("button:has-text('Ana ekran')")
    for gorev, ad, bekle in [("album", "48_tel_album", "#ba-al-izgara .ba-oge"), ("degistir", "49_tel_degistir", "[data-secim=dg_eylem] .b-kart"),
                             ("kisi", "50_tel_kisi", "#ba-ks-liste .ba-kisi")]:
        pg.click(f"[data-gorev='{gorev}']")
        pg.wait_for_selector(bekle, timeout=15000)
        pg.wait_for_timeout(900)
        tasma = pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        kontrol(f"telefon ({gorev}): yatay taşma yok", tasma <= 1, str(tasma))
        pg.screenshot(path=str(EKRAN / f"{ad}.png"), full_page=True)
        pg.click("button:has-text('Ana ekran')")
    pg.set_viewport_size({"width": 1400, "height": 950})
    pg.click("#mod-anahtar button[data-mod=pro]")


def studyo(pg):
    """Stüdyo (tek kapı): açılış ekranı, kapılar ve 6 adım — sahne modunda (?ornek=1), sunucuya ücretli istek gitmez."""
    print("[Stüdyo]")
    pg.goto(URL + "/")
    pg.wait_for_selector("#studyo:not(.gizli) #st-metin", timeout=20000)
    kontrol("stüdyo: adres boşken açılış Stüdyo, üstte yalnız Filmlerim + Diğer araçlar",
            pg.is_visible("#st-filmlerim") and pg.is_visible("#st-diger") and not pg.is_visible("nav") and not pg.is_visible("#mod-anahtar"))
    kontrol("stüdyo: hikâye yazılmadan ana düğme kapalı", pg.is_disabled("#st-ana"))
    kontrol("stüdyo: ileri adımlar kilitli", pg.locator(".st-serit .st-kare.kilitli").count() == 5)
    pg.click("#st-diger")
    kontrol("stüdyo: Diğer araçlar menüsünde Basit görevleri ve 9 eski sekme",
            pg.locator("#st-menu [data-arac]").count() == 10 and pg.locator("#st-menu [data-arac-sekme]").count() == 9)
    pg.click("#st-menu [data-arac-sekme=galeri]")
    pg.wait_for_selector("#galeri:not(.gizli)", timeout=10000)
    kontrol("stüdyo: menüden eski sekme açılır, Stüdyo'ya dönüş düğmesi görünür", pg.is_visible("nav") and pg.is_visible("#st-don"))
    pg.click("#st-don")
    pg.wait_for_selector("#studyo:not(.gizli) #st-metin")

    # sahne modunun örnek dosyaları (gerçek veride paris20/magi50 altında; test verisinde yerine küçük kopyaları)
    m = VERI / "filmler/paris20/magi50"
    m.mkdir(parents=True, exist_ok=True)
    for ad in ["kare_1"] + [f"inc_{n}" for n in range(1, 6)]:
        gorsel(m / f"{ad}.jpg", "0x445566", "360x640")
    for ad in [f"magi_{n}" for n in range(1, 6)] + ["omer_paris_50sn"]:
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x334455:s=360x640:d=1",
                        "-pix_fmt", "yuv420p", str(m / f"{ad}.mp4")], check=True)
    # ?ornek=sorunlu: gerçek denemelerden alınmış veri (arayuz/studyo_ornek.json); ilk senaryoda ciddi boşluk, ilk kontrolde kırmızı
    pg.goto(URL + "/?ornek=sorunlu#studyo")
    pg.evaluate("localStorage.removeItem('fabrika_studyo_ornek')")
    pg.reload()
    pg.evaluate(f"window.__onaySayac = {ONAY_SAYAC}")
    pg.wait_for_selector("#st-metin", timeout=20000)
    pg.click(".st-fikir >> nth=0")
    kontrol("stüdyo ①: örnek fikir kutuyu doldurur, düğme açılır", len(pg.input_value("#st-metin")) > 20 and not pg.is_disabled("#st-ana"))
    pg.screenshot(path=str(EKRAN / "60_studyo_anlat.png"), full_page=True)
    pg.click("#st-ana")
    pg.wait_for_selector(".st-sayac", timeout=5000)
    kontrol("stüdyo ①: beklerken geçen süre sayacı + tahmin, ana düğme kapalı (çift istek yok)",
            "genelde" in pg.inner_text(".st-sayac") and pg.is_disabled("#st-ana"))
    pg.wait_for_selector(".st-sayfa", timeout=15000)
    kontrol("stüdyo ②: senaryo kartları (8 adım + olay no, neden tablosu, kurulum, olay altında 'çünkü')",
            pg.locator(".st-cember-adim").count() == 8 and pg.locator(".st-cember-adim .st-olay-no").count() == 8
            and pg.locator(".st-neden dt").count() >= 1 and pg.locator(".st-kurulum li").count() >= 1
            and pg.locator(".st-cunku").count() == pg.locator(".st-olaylar > li").count())
    kontrol("stüdyo ②: 'Senin yazdıkların filmde' listesi (her öğe ✓ ve olay no)",
            pg.locator(".st-fikir-ogeleri li.var").count() == 5 and "olay" in pg.inner_text(".st-fikir-ogeleri"))
    kontrol("stüdyo ②: ciddi boşluk kapıyı kapatır, ana eylem 'Sorunları düzelt'",
            pg.locator(".st-sorunlar .st-sorun").count() == 1 and "Sorunları düzelt" in pg.inner_text("#st-ana")
            and pg.locator(".st-kare.kilitli button[data-adim='3']").count() == 1)
    kontrol("stüdyo ②: küçük öneri engel değil, ayrı listede", pg.locator(".st-iyilestir .st-sorun").count() == 1)
    pg.click("#st-ana")
    pg.wait_for_function("!document.querySelector('.st-sorunlar') && !document.querySelector('.st-ust-bekle')", timeout=15000)
    kontrol("stüdyo ②: düzeltme sonrası geçti, küçük öneri kalsa da çekime geçilebilir",
            not pg.is_disabled("#st-ana") and "çekime hazırla" in pg.inner_text("#st-ana") and pg.locator(".st-iyilestir").count() == 1)
    pg.screenshot(path=str(EKRAN / "61_studyo_senaryo.png"), full_page=True)
    pg.click("#st-ana")
    pg.wait_for_selector(".st-asamalar", timeout=5000)
    kontrol("stüdyo ③: yalnız gerçek aşamalar (plan yazılıyor → kontrol) + sayaç", pg.locator(".st-asamalar li").count() == 2
            and pg.locator(".st-isik-kutu .st-sayac").count() == 1)
    pg.reload()   # kontrol sürerken sayfa yenilendi
    pg.evaluate(f"window.__onaySayac = {ONAY_SAYAC}")
    pg.wait_for_selector(".st-kontrol", timeout=15000)
    kontrol("stüdyo ③: yenilenince 'yarıda kaldı' + Tekrar dene (kendiliğinden yeni istek başlamaz)",
            "tamamlanamadı" in pg.inner_text(".st-isik-metin") and pg.locator(".st-isik-metin button:has-text('Tekrar dene')").count() == 1)
    pg.click(".st-isik-metin button:has-text('Tekrar dene')")
    pg.wait_for_selector(".st-trafik[data-renk=kirmizi] ~ .st-isik-metin .st-kalan", timeout=20000)
    kontrol("stüdyo ③: kırmızıda her sorunun seçenek düğmeleri", pg.locator("[data-secenek=cekimi_cikar]").count() == 2
            and pg.locator("[data-secenek=yine_de_onayla]").count() == 1)
    pg.click("[data-secenek=yine_de_onayla]")
    pg.wait_for_selector(".st-kontrol .st-hata", timeout=5000)
    kontrol("stüdyo ③: kesin kural varken 'Yine de onayla' reddedilir, sade açıklama", "kural" in pg.inner_text(".st-kontrol .st-hata"))
    pg.click(".st-kalan li[data-sorun='0'] [data-secenek=cekimi_cikar]")
    pg.wait_for_selector(".st-trafik[data-renk=yesil]", timeout=20000)
    kontrol("stüdyo ③: çekim çıkarılıp yeniden kontrol → yeşil, özet ('… sn sürdü, … düzelttim')",
            "sn sürdü" in pg.inner_text(".st-kontrol-not") and "düzelttim" in pg.inner_text(".st-kontrol-not")
            and "3 parça" in pg.inner_text(".st-hazir-ozet"))
    pg.click(".st-plan-katla summary")
    kontrol("stüdyo ③: çekim planı parça özeti + çekimler; İngilizce başlangıç hâli yalnız okunur (düzenlenemez)",
            pg.locator(".st-parca-ozet").count() == 3 and pg.locator(".st-durum-en").count() >= 1
            and pg.locator(".st-plan-katla textarea, .st-plan-katla input, .st-plan-katla [contenteditable]").count() == 0)
    pg.screenshot(path=str(EKRAN / "62_studyo_kontrol.png"), full_page=True)
    pg.click("#st-ana")
    pg.wait_for_selector(".st-kalite")
    kontrol("stüdyo ④: ücretsiz kare yolu öne çıkar ve seçili", pg.locator(".st-kalite .st-secim.secili[data-id=ucretsiz]").count() == 1)
    kontrol("stüdyo ④: ilk kare yokken çekim adımı kilitli", pg.locator(".st-kare.kilitli button[data-adim='5']").count() == 1)
    pg.click(".st-oranlar .st-secim[data-id='16:9']")   # dik kare + yatay film → çekimde 409
    pg.click("#st-ana")
    pg.wait_for_selector(".st-cerceve img", timeout=20000)
    pg.click("#st-ana")
    pg.wait_for_selector(".st-parca-cek", timeout=15000)
    pg.click(".st-parca-cek[data-parca='1']")
    pg.wait_for_selector(".st-cekim .st-hata", timeout=10000)
    kontrol("stüdyo ⑤: kare–film oranı çelişince sade mesaj + 'Kareyi yeniden çiz'",
            "şekline uymuyor" in pg.inner_text(".st-cekim .st-hata") and pg.locator(".st-cekim .st-hata button:has-text('Kareyi yeniden çiz')").count() == 1)
    pg.click(".st-cekim .st-hata button:has-text('Kareyi yeniden çiz')")
    pg.wait_for_selector(".st-kalite")
    pg.click(".st-oranlar .st-secim[data-id='9:16']")
    pg.click("#st-ana")
    pg.wait_for_selector(".st-cerceve img", timeout=20000)
    pg.fill("#st-kare-degistir", "Kız gülümsesin")
    pg.click("#st-kare-senaryoda")
    pg.wait_for_selector(".st-senaryo", timeout=5000)
    kontrol("stüdyo ④: kareyi değiştirme isteği senaryonun değiştir kutusuna gider (planı bozmadan)",
            "Kız gülümsesin" in pg.input_value("#st-degistir") and pg.evaluate("studyoTest.ST().adim") == 2)
    pg.click(".st-serit button[data-adim='4']")
    pg.wait_for_selector(".st-cerceve img", timeout=10000)
    pg.click("#st-ana")
    pg.wait_for_selector(".st-parca-cek", timeout=15000)
    kontrol("stüdyo ⑤: yalnız 1. parça çekilebilir, sonrakiler kilitli ve nedenini söylüyor",
            pg.locator(".st-parca-cek").count() == 1 and pg.locator(".st-kilit").count() == 2)
    kontrol("stüdyo ⑤: toplam tahmin ve harcanan görünür", "$" in pg.inner_text(".st-hesap"))
    pg.click(".st-parca-cek[data-parca='1']")
    pg.wait_for_selector("#onay:not(.gizli)", timeout=10000)
    kontrol("stüdyo ⑤: parça çekmeden önce fiyat onayı", "$" in pg.inner_text(".tutar"))
    pg.click("#onay-evet")
    pg.wait_for_selector("[data-onay='1']", timeout=20000)
    kontrol("stüdyo ⑤: parça bitince video + otomatik kontrol + onay düğmesi",
            pg.locator(".st-parca[data-parca='1'] video").count() == 1 and pg.locator(".st-parca[data-parca='1'] .st-kk").count() == 1)
    kontrol("stüdyo ⑤: 1. parça onaylanmadan 2. parça kilitli", pg.locator(".st-parca-cek[data-parca='2']").count() == 0)
    pg.click("[data-onay='1']")
    pg.wait_for_selector(".st-parca-cek[data-parca='2']", timeout=10000)
    pg.screenshot(path=str(EKRAN / "63_studyo_cekim.png"), full_page=True)
    pg.reload()
    pg.evaluate(f"window.__onaySayac = {ONAY_SAYAC}")
    pg.wait_for_selector(".st-parca-cek[data-parca='2']", timeout=15000)
    kontrol("stüdyo: yenileyince kaldığı adımda açılır", pg.evaluate("studyoTest.ST().adim") == 5)
    pg.click(".st-parca-cek[data-parca='2']")
    pg.wait_for_selector("#onay:not(.gizli)", timeout=10000)
    pg.click("#onay-evet")
    pg.wait_for_selector("[data-onay='2']", timeout=20000)
    p2 = ".st-parca[data-parca='2'] "
    kontrol("stüdyo ⑤: düğmeler sunucu seçeneklerinden; önerilen 'Yeniden çek' ana düğme",
            pg.locator(p2 + "[data-secenek-parca]").count() == 2 and pg.locator(p2 + ".st-onay[data-secenek-parca=yeniden_cek]").count() == 1)
    kontrol("stüdyo ⑤: uyuşmayan madde sade cümle, uyuşanlar katlanır 'N şey planla aynı'",
            "devrik olmalıydı" in pg.inner_text(p2 + ".st-kk") and "planla aynı" in pg.inner_text(p2 + ".st-uyan summary"))
    pg.click(p2 + "[data-secenek-parca=bu_haliyle_devam]")
    pg.wait_for_selector(".st-parca[data-parca='2'].onayli", timeout=10000)
    pg.click(".st-parca-cek[data-parca='3']")
    pg.wait_for_selector("#onay:not(.gizli)", timeout=10000)
    kontrol("stüdyo ⑤: 'Bu hâliyle devam' sonrası sonraki parçanın onayında başlangıç notu", "bu hâliyle" in pg.inner_text(".st-onay-not"))
    pg.click("#onay-evet")
    pg.wait_for_selector("[data-onay='3']", timeout=20000)
    pg.click("[data-onay='3']")
    pg.wait_for_selector(".st-parca[data-parca='3'].onayli", timeout=10000)
    pg.click("#st-ana")
    pg.wait_for_selector(".st-bitir")
    pg.click("#st-ana")
    pg.wait_for_selector("#onay:not(.gizli)", timeout=10000)
    pg.click("#onay-evet")
    pg.wait_for_selector(".st-film", timeout=20000)
    kontrol("stüdyo ⑥: film oynatıcı + İndir", pg.locator("a.st-ana[download]").count() == 1)
    pg.screenshot(path=str(EKRAN / "64_studyo_izle.png"), full_page=True)
    pg.set_viewport_size({"width": 390, "height": 844})
    pg.click(".st-serit button[data-adim='2']")
    pg.wait_for_timeout(500)
    tasma = pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    kontrol("stüdyo: telefonda yatay taşma yok", tasma <= 1, str(tasma))
    pg.screenshot(path=str(EKRAN / "65_studyo_tel_senaryo.png"), full_page=True)
    pg.set_viewport_size({"width": 1400, "height": 950})
    pg.evaluate("localStorage.removeItem('fabrika_studyo_ornek')")

if __name__ == "__main__":
    main()
