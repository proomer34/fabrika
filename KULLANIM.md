# Fabrika — kullanım

Kişisel, yerel AI üretim stüdyosu (fal.ai + ElevenLabs). Her üretimden önce "satın alma onayı" penceresi tahmini
maliyeti gösterir; onaylamadan hiçbir ücretli istek gönderilmez.

## Başlatma
```
~/fabrika/baslat.sh          # http://127.0.0.1:8800 açılır
```
Anahtarlar `~/fabrika/.env` içinde (FAL_KEY, ELEVENLABS_API_KEY). Bu dosyayı kimseyle paylaşma.

## Sekmeler
| Sekme | Ne yapar |
|---|---|
| **Üret** | Görsel / görsel düzenle / video / görselden video / referanslı video / **video düzenle-uzat** (H3 Max uzat-ekle-ışık-dudak senkronu, Gemini Omni Flash düzenle-uzat-büyüt). Form modelin şemasından çıkar. Prompt'ta **@Ad** yazınca kişi önerilir ve seçilir; ek referanslara rol verilir (ürün/stil/sahne). **✨ İyileştir / ↺ Geri al**. Üstte **Şablonlarım**: formu adıyla kaydet, tek tıkla geri yükle. |
| **Fikir** | Brief → metin modeli N fikir yazar (ucuz) → beğendiklerini seç/düzelt → fikir başına M görsel (tek onay, paralel). **▶ YouTube videosundan başla**: link → başlık/altyazı/kareler (ücretsiz) → brief; kanalın son kapakları stil referansı; **▶ YouTube önizleme** kapağı ana sayfa ızgarasında gösterir. |
| **Tarifler** | Hazır akışlar (ürün elde UGC, karakteri sahneye koy, kamera hareketi, bullet-time, konuşan klip). `tarifler/*.json` ile yenisi eklenir. |
| **UGC** | 4 adım: bilgiler → senaryo (şablon ücretsiz / AI ~$0.02) → anahtar kare adayları → video. Ses: ElevenLabs + konuşan avatar **veya** Veo'nun kendi sesi. Dil: TR / EN / RO. |
| **Değiştir** | Video yükle → kişileri bul (Mac Vision, ücretsiz) → kimi kiminle değiştireceğini seç → tüm karakter (Wan / Recast / Kling) veya sadece yüz (Recast). Kırpma ve orijinal sesi koruma otomatik. |
| **Dönüştür** | Video→video (Higgsfield Genjutsu mantığı): klibin hareketi, kamerası, zamanlaması korunur. 4 mod: **Hareket aktar** (yeni karakter/dünya), **Nesne değiştir** (ilk karede dikdörtgen/fırça ile hedef → kırmızı çerçeveli rehber kare), **Stil** (22 hazır stil + 3–5 görselden **kendi stilin**, abonelikle ücretsiz), **Otomatik** (kareler + isteğin → abonelik modeli mod/model/prompt önerir, ücretsiz). Kaynak: yükle / galeriden / **link** (yt-dlp) / **Hareketlerim**; 4–30 sn kırpma yerelde. **Model tablosu** bu klibin süresine göre fiyatları, "en ucuz" ve "önerilen"i gösterir; modelin süre sınırını aşan klip otomatik **parçalanır** (parça başına fiyat), sonda birleştirilir ve **orijinal ses** geri konur. Sonuçta ⬆ yüksek kalitede yeniden üret, 🔍 Büyüt (Omni/SeedVR), **⇆ Kaynakla karşılaştır** (senkron yan yana + kaydırıcı; galeride de var). |
| **3D Taslak** | Tarayıcıda basit 3D sahne kur, A=başlangıç B=bitiş konumları ver, kamera yolu çiz → kil render (ücretsiz) → anahtar kare (isteğe bağlı) → render-to-real video. 720p en fazla ~6 sn, 480p ~15 sn. **💬 Sahne asistanı**: yan panelde Claude/Codex'e yaz ("kafe kur, iki kişi masada otursun") → sahne anında kurulur; her cevap ↺ ile tek adımda geri alınır (abonelikten düşer, fal ücreti yok). 27 kil türü (sandalye, kanepe, kapı, pencere, yol, kaldırım, bina, sokak lambası, köpek, kedi, tezgah, yatak, bisiklet, merdiven, telefon, fincan, laptop…), manken pozları, 6 hazır mekân şablonu. Nesnelere **referans** (kişi `@Ad` ya da görsel) atanır: anahtar karede o kil nesne o kişiye/ürüne dönüşür. |
| **Karakterler** | Kendi fotoğraf / hazır görsel / AI ile sıfırdan. "Açı seti" ile aynı kişinin farklı açıları üretilir. |
| **Galeri** | Arama, klasör, ⭐ favori, tür filtresi. Kutularla seç → klasöre taşı / favori / **zip indir** / sil / **⇆ karşılaştır** (2–6, birlikte yakınlaşır). Görsele tıkla: tam ekran (← → gezin, F favori, E düzenle, D indir, I detay, Esc). ℹ: bütün parametreler. ✏: **alan düzenleme** — dikdörtgen/fırça ile katman katman seç, yalnız seçili alan değişir (geri kalan her piksel korunur); **⇆ Önce/sonra** kaydırıcısı. ↻ Tekrar, ✨ Varyasyon. |

### Görsel modelleri (Fikir / Düzenle)
**GPT Image · ChatGPT planı ($0)**: fal'a ödeme yok, ChatGPT aboneliğinin Codex hakkından düşer (~1 dk/görsel). Gerekirse terminalde `codex login` (ChatGPT ile). Diğerleri: FLUX schnell (test), Nano Banana / 2 / 2.1 / Pro, Seedream 5.5, GPT Image 2.5.

### 3D taslak kısayolları
W taşı · E döndür · R ölçekle · Del sil · Boşluk oynat. Nesne seçmek için "Editör görünümü"ne geç.
Hareket: **B bitiş** moduna geç, nesneyi taşı → A'dan B'ye kayar. Mankende "yürüsün" bacakları sallar.
Kamera: editörde açıyı ayarla → "📷 Kamerayı buraya ayarla" (A ve B için ayrı ayrı).
Sohbet: Enter gönder, Shift+Enter yeni satır, `@Ad` kişi önerir; "görüntü" kutusu açıksa çekim kamerasının küçük görüntüsü de gider.
Koordinat: metre, y yukarı, zemin 0; +x sağ, +z kameraya doğru; yön 0 = nesnenin önü kameraya bakar, 90 = sağa.
Referans: nesneyi seç → alttaki "Referans" satırından kişi ya da görsel+rol; editörde nesnenin üstünde rozet görünür.
"🎬 Bu sahneden video üret": sohbetin İngilizce özet prompt'unu forma koyar ve kil render'ı başlatır; fiyat onayı her zamanki gibi.

## Maliyet notları
- "Bu ay" sayacı: onaylanan işlerin tahmini toplamı. Hata veren işte sadece tamamlanmış adımlar sayılır.
- "değişken fiyat" / "Yaklaşık" yazan modeller (ör. Recast) fal'ın birim fiyatını açıklamıyor; geçmiş ortalama gösterilir.
- Aynı teklif iki kez onaylanamaz, aynı iş iki kez gönderilmez.
- Fal'da geçmiş verisi olmayan yeni modellerde liste fiyatıyla tahmin edilir ("tahmini" yazar); asla yanlışlıkla $0 gösterilmez.
- **Metin işleri aboneliğinden (varsayılan, $0):** İyileştir, Fikir, Varyasyon, YouTube brief, UGC senaryo bu bilgisayardaki
  `claude` (Claude aboneliği) ya da `codex` (ChatGPT planı) girişiyle çalışır; onayda "$0 · aboneliğinden düşer" yazar.
  ⚙ Ayarlar → "Metin işleri": abonelik / fal (ücretli), sağlayıcı (Claude/Codex), model (Haiku/Sonnet/Opus), "Bağlantıyı dene".
- UGC senaryo: konu/açı/hedef kitle + ürün fotoğrafı + karakter + rollü referans görselleri modele gider; model görselleri görüp yazar.
- ⚙ Ayarlar: fal metin modeli (yalnız fal seçiliyse) ve **aylık limit** — aşacak iş onaylanamaz, başlıkta "harcanan / limit" görünür.

## Testler (hiç para harcamaz — SAHTE mod)
```
cd ~/fabrika
.venv/bin/python testler/test_uctan_uca.py     # ~490 sunucu testi
.venv/bin/python testler/test_arayuz.py        # ~110 tarayıcı testi (gerçek Chrome, ekran görüntüleri /tmp/fabrika_ekran)
```
Elle sahte modda denemek için: `FABRIKA_SAHTE=1 FABRIKA_VERI=/tmp/fabrika_deneme .venv/bin/uvicorn sunucu:app --port 8801`
(başlıkta sarı "SAHTE MOD" rozeti görünür).

## Dosyalar
`sunucu.py` çekirdek (teklif/onay, zincir motoru, takipçi) · `fal_katman.py` fal API + fiyat · `elevenlabs.py` ·
`degistir.py` 2. aşama · `donustur.py` Dönüştür (video→video; stiller `tarifler/donustur/stiller.json`, kullanıcı stilleri `veri/stiller_kullanici.json`, hareketler `veri/hareketler/`) · `ugc.py` 3. aşama · `taslak.py` 4. aşama · `yaratici.py` iyileştir/fikir/varyasyon ·
`duzenle.py` alan düzenleme · `youtube.py` YouTube referansı · `codex.py` ChatGPT planı yolu · `ayikla.py` LLM çıktı ayrıştırma ·
`arayuz/` web arayüzü · `veri/` çıktılar (git dışı). Banana Studio'dan uyarlanan kısımlar: `UCUNCU_TARAF.md` (MIT).

## Basit mod: dönüştür ve sahne
- **🔮 Videomu dönüştür**: video seç (yükle / albüm / link / hareketlerim) → kırpma çubuğunun iki ucunu sürükle → "Ne olsun?"
  kartlarındaki önce/sonra döngülerinden birini seç (tarz / bir şeyi değiştir / kişiyi değiştir / sen anla) → kalite kartı
  (fiyat canlı) → onay → önce/sonra kaydırıcı. Stil örnek görselleri: `araclar/basit_donustur_ornekler.py` (Codex, $0; var olanı atlar).
- **🧱 Sahneyi kendim kurayım**: yazarak sahne kur (canlı 3D), hazır mekân / nesne / kişi / duruş / kamera kartları →
  "📸 Önce fotoğrafını göster" → aday seç → "🎬 Bunu videoya çevir". Sahne Pro'daki 3D Taslak ile ortaktır.
### Basit mod: ürün videosu, kapak, hazır tarifler
- **🛍️ Ürün videosu**: ürün fotoğrafı + adı → kim anlatsın (kişilerin ya da yapay zekâ) → biçim kartları (örnek cümleli) → ne desin
  (abonelikle ücretsiz yazdır, düzelt) → ses kartları (▶ dinle) → ortam → önce ilk kare (2 aday) → canlılık/fiyat → video.
- **📺 Kapak / fikir**: ne için (YouTube / Instagram / reklam / serbest) → konu (YouTube linkinden de çıkarılır, kanalın tarzı örnek alınabilir)
  → kaç fikir → fikirler ücretsiz yazılır, beğendiklerini işaretle → kaliteyi seç, çiz.
- **📚 Hazır tarifler**: örnek görselli büyük kartlar; tarifin alanları sade sorulara dönüşür.
Üçünde de "⚙ Tüm ayarlar (Pro'da aç)" aynı değerlerle Pro ekranını açar; her ücretli işte satın alma onayı çıkar.
### Basit mod: Resmimi değiştir · Kişilerim · Albümüm
- **🪄 Resmimi değiştir**: resmi seç (albüm ya da yükle) → ne yapacağını önce/sonra örnekli kartlardan seç → gerekiyorsa
  değişecek yeri fırçayla boya → ne olsun yaz (örneklere dokun) → kaç tane + kalite (fiyatlı) → satın alma onayı → sonuç
  önce/sonra kaydırıcısında. "⚙ Tüm ayarlar" aynı resmi, boyanan yeri ve isteği Pro düzenleme ekranında açar.
- **🧑 Kişilerim**: kendi fotoğraflarından (iyi/kötü fotoğraf örnekleriyle), yapay zekâya tarif ederek ya da albümdeki bir
  resimden kişi kaydet; "Farklı açılardan çoğalt" = açı seti. Kişi kartından "Bununla resim/video yap".
- **🖼️ Albümüm**: büyük küçük-resim ızgarası, arama, Hepsi/Resimler/Videolar/Sevdiklerim/klasör çipleri; her öğede Sevdim,
  İndir, Değiştir, Videoya çevir, Bir daha yap. "☑ Seç" ile klasöre koy, hepsini indir, karşılaştır, sil.
- Örnek görselleri yeniden üretmek ($0, Codex): `.venv/bin/python araclar/basit_a_ornekler.py`

