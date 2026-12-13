# Basit mod: Pro ayarlarının karşılıkları

İlke: Basit modda hiçbir ayar yalnız yazıyla seçilmez; sonucu gösteren bir önizlemeyle seçilir.
Basit, Pro'nun aynı arka ucunu çağırır (`/api/basit/*` → `/api/teklif`). "⚙ Tüm ayarlar (Pro'da aç)" aynı
ayarlarla Pro formunu doldurur; Basit'te olmayan her teknik ayar orada.

## Üret (resim / video): `basit.py` + `arayuz/basit.js`
Envanter: öne çıkan modellerin şemalarında ~70 alan (6 üretim modu). Günlük kullanılanlar Basit'te soru oldu:

| Pro alanı | Basit soru | Seçim biçimi |
|---|---|---|
| `prompt` | "Ne görmek istiyorsun?" | düz cümle + tıklanınca dolan örnekler, 🎲, 🎤 konuşarak yaz |
| model (endpoint) | "Kalite" | Ücretsiz / Hızlı taslak / Dengeli / En iyi kartları, her birinde canlı fiyat ve model adı |
| mod (görsel / düzenle / video / görselden video / referanslı video) | otomatik | resim mi video mu + başlangıç resmi + kişi/ürün var mı → doğru mod |
| `aspect_ratio`, `image_size` | "Nerede paylaşacaksın?" | telefon / yatay / kare / dik gönderi çerçeveleri → şemadaki en yakın değer |
| `duration` | "Ne kadar uzun?" | saniye kutucukları + "≈ N cümle konuşma" → şemadaki en yakın değer |
| `resolution` | kalite kartının içinde | Hızlı 480p, Dengeli 720p, En iyi 1080p (şemada olan en yakını) |
| `num_images` | "Kaç tane?" | 1 / 2 / 4 kartı |
| `generate_audio`, `audio` | "Ses olsun mu?" | Sesli / Sessiz kartı |
| `image_url`, `start_image_url` | "Nereden başlasın?" | Sadece yazıdan / bu resimden |
| `image_urls`, karakter, referans | "İçinde belli biri ya da bir ürün olsun mu?" | Kişilerim + ürün/fotoğraf yükle (`@Ad` yazıda da olur) |
| kamera hareketi (12) | "Kamera ne yapsın?" | **hareketli 3D önizleme kartları** (Three.js kil sahne, ücretsiz) |
| (prompt tarifi) çekim boyutu | "Ne kadar yakından?" | aynı kil sahnenin 8 kamera mesafesinden kareleri |
| (prompt tarifi) stil | "Nasıl görünsün?" | aynı sahnenin o stilde örnek görseli (`arayuz/ornek/stil_*.jpg`) |
| (prompt tarifi) ışık | "Işık ve hava" | aynı sahnenin o ışıktaki örneği (`isik_*.jpg`) |

Pro'da kalanlar (Basit'ten "⚙ Tüm ayarlar" ile ulaşılır): `seed`, `negative_prompt`, `enable_safety_checker`,
`safety_tolerance`, `output_format`, `codec`, `bitrate_mode`, `quality`, `output_compression`, `num_inference_steps`,
`guidance_scale` / `cfg_scale`, `loras`, `elements`, `multi_prompt`, `end_image_url`, `middle_image_*`,
`reference_video_urls`, `reference_audio_urls`, `target_audio_url`, `background`, `hdr`, `watermark`,
`return_last_frame`, `camera_fixed`, `enable_prompt_expansion`, `prompt_optimizer`, katalog araması, şablonlarım.

## Diğer görevler
| Basit kartı | Pro karşılığı | Durum |
|---|---|---|
| 🪄 Resmimi değiştir | Galeri ✏ alan düzenleme, varyasyon | ✅ rehberli akış (`arayuz/basit_a.js`) |
| 🔮 Videomu dönüştür | Dönüştür | ✅ rehberli akış (`arayuz/basit_donustur.js`) |
| 🧑 Kişilerim | Karakterler | ✅ rehberli akış (`arayuz/basit_a.js`) |
| 🧱 Sahneyi kendim kurayım | 3D Taslak + sahne asistanı | ✅ rehberli akış (`arayuz/basit_sahne.js`) |
| 🛍️ Ürün videosu | UGC | ✅ rehberli akış (`arayuz/basit_urun.js`) |
| 📺 Kapak / fikir | Fikir + YouTube | ✅ rehberli akış (`arayuz/basit_kapak.js`) |
| 📚 Hazır tarifler | Tarifler | ✅ rehberli akış (`arayuz/basit_tarif.js`) |
| 🖼️ Albümüm | Galeri | ✅ rehberli akış (`arayuz/basit_a.js`) |

Rehberli akışı olmayan kart şimdilik aynı özelliği Pro ekranında açar (hiçbir özellik eksik kalmaz).

## Videomu dönüştür: `arayuz/basit_donustur.js` (+ `basit_b.py` kademeler)
Arka uç Pro'nunki: `/api/donustur/bilgi|link|kare|kisiler|oneri|stiller|teklif|buyut`; teklif gövdesi `DonusturIstek`in aynısı.

| Pro alanı | Basit soru | Seçim biçimi |
|---|---|---|
| kaynak sekmeleri (yükle / galeri / link / hareketlerim) | "Hangi video?" | 4 kart: Videomu yükle · Albümümden · Link yapıştır · Kayıtlı hareketlerim |
| `bas`, `son` (4–30 sn) | "Hangi kısmı?" | oynatıcı + iki tutamaklı çubuk (kapak karesi şerit); süre ve fiyat sürüklerken değişir |
| `mod` (hareket / nesne / stil / otomatik) | "Ne olsun?" | 4 kart, her biri **2 sn önce/sonra döngüsü** (gerçek dönüşüm çıktılarından `ornek/donustur_{stil,nesne,oto}.mp4`; kişi kartı canlı Three.js) |
| `stil` (22 hazır) | "Hangi tarz?" | aynı araba sahnesinin o tarzdaki örneği (`ornek/donustur_<stil>.jpg`, Codex $0, 22 görsel) |
| kendi stilin (3–5 görsel) | "🖌 Kendi tarzımı ekle" | resim yükle → `/api/donustur/stiller` (abonelik, ücretsiz); kartlarda kendi görseliyle |
| `hedef` (dikdörtgen / fırça / kişi kutusu) | "Neyi değiştirelim?" | ilk karede parmakla/fareyle çerçeve · "👤 Kişileri kendin bul" · ya da yazıyla (örnekli) |
| `referanslar` (rol: nesne) | "Elinde fotoğrafı var mı?" | ürün/eşya fotoğrafı yükle |
| `karakterler` (hareket aktar) | "Videodaki kişi kim olsun?" | kişilerim kartları (fotoğraflı) |
| `prompt` | her modda | şablon otomatik + "Eklemek istediğin bir şey var mı?" örnekli kutu + 🎤 |
| otomatik öneri | "Sen anla" | örnekli kutu → "✨ Ne yapacağını göster (ücretsiz)" → sade özet, tarif katlanır kutuda |
| `ses_koru` | "Ses" | Orijinal ses kalsın / Ses olmasın |
| `model` + `kalite` (tablo) | "Kalite" | Hızlı deneme (480p, en ucuz model) · Dengeli (720p, önerilen ya da "Sen anla"nın modeli) · En iyi (1080p, Kling 4/O3); her kartta canlı fiyat + model adı |
| sonuç: ⬆ yüksek kalite, 🔍 büyüt, ⇆ karşılaştır | "Hazır!" | önce/sonra kaydırıcı + yan yana, ⬆ Daha kaliteli yap, 🔍 Büyüt, ⛶ Tam ekran karşılaştır |

Pro'da kalanlar ("⚙ Tüm ayarlar" aynı istekle `window.donusturDoldur` üzerinden açar): model tablosunun tamamı (9 model, kaynak
sınırları, referans kapasitesi), fırça hedef, prompt iyileştir/şablon, referans rolleri, hareketi kütüphaneye kaydetme/silme.

## Sahneyi kendim kurayım: `arayuz/basit_sahne.js`
Sahne durumu Pro'yla ortak (`window.__taslak`); canlı görünüm taslak.js'in tuvali (`__taslakApi.tuvalTasi`), sohbet
`__sahneSohbet`. Ücretli adımlar `/api/taslak/kare-teklif` ve `/api/taslak/video-teklif` (onaylı); fiyatlar `/api/basit/sahne/fiyatlar`.

| Pro alanı | Basit soru | Seçim biçimi |
|---|---|---|
| 💬 sahne asistanı | "Sahneni anlat" | büyük kutu + örnek cümleler + 🎤, yanında canlı 3D çekim görünümü, ↺ Geri al |
| ▦ şablon (6) | "Hazır mekânlar" | her şablonun kil önizleme karesi |
| + nesne (27 kil türü) | "Bir şey ekle" | her türün kil resmi |
| nesne referansı (kişi) | "Kimler var?" | sahnedeki her kil kişi (soldan sağa) için kişilerim kartları |
| manken pozu (6) | "Kimler var? → Duruşu" | her pozun kil resmi |
| kamera A/B | "Kamera ne yapsın?" | hareketli 3D kartlar → sahnenin merkezine göre A→B kamera (+ videoya giden kamera cümlesi) |
| süre, oran | "Nerede paylaşacaksın, ne kadar uzun?" | çerçeve kartları + saniye kaydırıcısı (6 sn üstü otomatik 480p) |
| anahtar kare: stil, model, aday | "Beğendim → gerçeğe çevir" | stil + ışık örnek görselleri, tarif kutusu (örnekli), kalite kartları (📸 + 🎬 fiyatı), 2 aday kartı |
| render-to-real: aksiyon, çözünürlük, detay | aynı adım | aksiyon kutusu (örnekli), kalite kartı: Hızlı 480p · Dengeli 720p · En iyi 720p + detay |

Pro'da kalanlar: nesneyi elle taşıma/döndürme/ölçekleme (W/E/R), A/B hareket konumları, "yürüsün", odak uzaklığı (mm),
boyut alanları, görsel referans + rol, sohbet modeli seçimi, yoğunluk, kayıtlı taslaklar. "⚙ Tüm ayarlar" aynı sahneyi açar.

## 🛍️ Ürün videosu: `arayuz/basit_urun.js` (Pro: UGC, aynı `/api/ugc/*`)
| Pro alanı | Basit soru | Seçim biçimi |
|---|---|---|
| ürün fotoğrafı, ürün adı, ne işe yarıyor | "Ürünün ne?" | yükle / 🖼 Albümümden seç + örnek cümleli kutular, 🎤 |
| karakter | "Kim anlatsın?" | kişilerim kartları (fotoğraflı) + 6 "yapay zekâ yaratsın" kişi kartı |
| şablon | "Nasıl bir video?" | 5 biçim kartı: her birinde örnek görsel (`urun_*.jpg`) + videonun ilk cümlesi |
| konu / açı / hedef kitle | "Kime anlatıyor, neyi öne çıkarsın?" | örnek cümleli kutu |
| dil | "Hangi dilde konuşsun?" | bayrak + o dilde örnek cümle |
| hedef süre, senaryo (şablon / AI) | "Ne desin?" | Kısa/Orta/Uzun çubuk kartları → ✍️ yapay zekâ yazsın (abonelikle $0) / 📋 hazır kalıp; metin düzenlenir, konuşma süresi canlı |
| ses yolu, ElevenLabs sesi | "Nasıl konuşsun?" | ses kartları + ▶ Dinle (ElevenLabs'ın kendi örnek dinletisi), Kadın/Erkek süzgeci, "videonun kendi sesi" kartı |
| ortam | "Nerede çekilmiş gibi?" | 6 ortam kartı, örnek görselli (`ortam_*.jpg`) |
| anahtar kare (aday sayısı, model) | "Önce ilk kareyi görelim" | Ücretsiz/Hızlı/Dengeli/En iyi fiyatlı kartlar → 2 aday, tıkla seç; ya da kendi fotoğrafın (`/api/basit/teklif`) |
| avatar / Veo modeli | "Ne kadar canlı olsun?" | Ekonomik / Dengeli / En canlı kartları, konuşma süresine göre canlı fiyat (`/api/basit/urun-fiyatlar`) |
Pro'da kalan: ses modeli (Multilingual/v3/Flash), ton, ek rollü referans görselleri → "⚙ Tüm ayarlar" UGC formunu aynı değerlerle açar.

## 📺 Kapak / fikir: `arayuz/basit_kapak.js` (Pro: Fikir + YouTube, aynı `/api/beyin/*`, `/api/youtube/*`)
| Pro alanı | Basit soru | Seçim biçimi |
|---|---|---|
| tür (kategori) + oran | "Ne için?" + "Şekli" | YouTube / Instagram / Reklam / Serbest kartları (örnek görselli `amac_*.jpg`); seçince şekil ve örnek cümleler değişir; çerçeve kartları |
| brief | "Konusu ne?" | örnek cümleli kutu, 🎤 |
| YouTube'dan başla, brief çıkar | (YouTube seçiliyse) "Linkini yapıştır, ben okuyayım" | Videoyu oku (ücretsiz) → 📝 Videodan konuyu çıkar (abonelikle $0) |
| kanal kapakları stil referansı | "Kanalının tarzını örnek alayım mı?" | Yeni tarz / Kanalımın tarzında kartı → kapaklar görünür |
| kişiler, ek referans + rol | "Resimde kim ya da ne olsun?" | kişilerim + fotoğraf ekle + Ürünüm / Tarzını örnek al / Arka plan kartları |
| görselde yazı olmasın | "Resimde yazı olsun mu?" | başlıklı / başlıksız küçük kapak önizlemesi |
| fikir sayısı, fikir başına görsel | "Kaç farklı fikir?" | 3/5/8 💡 ve 1/2/4 🖼 kartları |
| fikir seç / düzelt | "Fikirler" | ✓ işaretli kartlar, ✏️ Düzelt |
| görsel modeli | "Hangilerini çizelim?" | Ücretsiz / Hızlı / Dengeli / En iyi, seçili fikir × resim sayısına göre canlı toplam |
Sonuçta ⬇ İndir ve (YouTube'da) "▶ YouTube'da nasıl görünür?". Pro'da kalan: metin modeli seçimi → "⚙ Tüm ayarlar" Fikir formunu doldurur.

## 📚 Hazır tarifler: `arayuz/basit_tarif.js` (Pro: Tarifler, aynı `/api/tarifler/{id}/teklif`)
Her tarif büyük kart: örnek görsel (`tarif_*.jpg`; kamera tarifinde canlı 3D önizleme), tek cümlelik "bununla ne olur", tahmini fiyat
(`/api/basit/tarif-fiyatlar`). Alanlar türüne göre soruya çevrilir: `karakter` → kişilerim; `gorsel`/`video` → yükle / Albümümden seç;
`metin`/`uzun_metin` → örnek cümleli kutu; `secim` + `kaynak: kamera` → canlı kamera kartları; oranlı seçim → çerçeve kartı; diğer
seçimler → simgeli kart. Yeni `tarifler/*.json` eklenince Basit'te kendiliğinden görünür. "⚙ Tüm ayarlar" Pro'da aynı tarifi aynı değerlerle açar.

Örnek görseller: `araclar/basit_ornekler_c.py` (Codex / ChatGPT planı, $0; 19 görsel).

Rehberli akışı olmayan kart şimdilik aynı özelliği Pro ekranında açar (hiçbir özellik eksik kalmaz).

## Resmimi değiştir / Kişilerim / Albümüm: `arayuz/basit_a.js`
Arka uç kopyalanmadı: `/api/duzenle/teklif`, `/api/karakterler*`, `/api/isler*`, `/api/zip`, `/api/teklif` aynen çağrılır.
Örnek görseller `arayuz/ornek/degistir_*.jpg`, `kisi_*.jpg` (Codex, $0; `araclar/basit_a_ornekler.py`).

| Pro alanı | Basit soru | Seçim biçimi |
|---|---|---|
| Galeri ✏ kaynak görsel | "Hangi resmi değiştirelim?" | albümden küçük resim ızgarası ya da yükle |
| düzenleme türü (talimatın kendisi) | "Ne yapmak istiyorsun?" | 7 kart, her birinde kendiliğinden açılıp kapanan **önce/sonra örneği**: bir yerini değiştir, sil, ekle, arka plan, tarz, benzerlerini yap (= ✨ varyasyon), kişiyi değiştir |
| seçim katmanları (dikdörtgen/fırça) | "Değişecek yeri boya" | resmin üstüne fırçayla boya (İnce/Orta/Kalın nokta önizlemesi); her darbe bir katman, ↶ geri al |
| `talimat` | "Ne olsun?" | düz cümle + tıklanınca dolan örnekler + 🎤; İngilizce iskelet (sil/ekle/arka plan/tarz/varyasyon) otomatik eklenir |
| stil | "Hangi tarzda olsun?" | `stil_*.jpg` örnek görselli kartlar (Resim yap ile aynı) |
| karakter (`karakterler`) | "Kim olsun?" | Kişilerim çipleri (`@Ad` talimata eklenir) |
| referans görsel (rol: nesne) | "Eklenecek şeyin fotoğrafı var mı?" | yükle |
| `adet` | "Kaç tane?" | 1 / 2 / 4 kartı |
| model | "Kalite" | Ücretsiz (GPT Image) / Hızlı / Dengeli / En iyi, kartta canlı fiyat ve model adı |
| `rehber` | otomatik açık | — |
| ⇆ Önce/sonra | sonuç ekranı | sürüklenebilir kaydırıcı + birden çok sonuçtan seç, "Bunu da değiştir", "Videoya çevir" |
| Karakterler: fotoğraf / AI / galeriden | "Kimi kaydedelim?" | 📷 Kendi fotoğraflarım (iyi/kötü fotoğraf örnekleri) · ✨ Yapay zekâ yaratsın (tarif + örnekler, 1/2/4 yüz, kalite kartları, adaylardan seç) · 🖼️ Albümümdeki bir resimden |
| Açı seti | "Bu kişiyi farklı açılardan çoğaltalım mı?" | örnek görselli öneri + kişi kartında 🔄 |
| karakter kartı | kişi kartı | büyük fotoğraf, "Bununla resim yap / video yap" (kişi ön seçili açılır), ➕ fotoğraf, 🗑 sil (iki dokunuş) |
| Galeri arama / tür / ⭐ / klasör | üstte arama + çipler | Hepsi · Resimler · Videolar · ❤️ Sevdiklerim · 📁 klasörler |
| ⬇ ⭐ ✏ 🎬 ↻ ✨ | her öğede büyük düğmeler | Sevdim · İndir · Değiştir · Videoya çevir · Bir daha yap (ya da Benzerini yap); ⋯ menüsünde klasör, "Nasıl yapıldı?" (ℹ), sil |
| kutularla seç + toplu işlem | "☑ Seç" modu | dokunarak seç → Klasöre koy · Hepsini indir (zip) · Karşılaştır · Sevdim · Sil (iki dokunuş) |
| tam ekran görüntüleyici | resme dokun | Pro'nunkiyle aynı (← → gezin, F, D, I, Esc) |

Pro'da kalanlar ("⚙ Tüm ayarlar" ile, aynı resim + boyanan yer + istekle açılır): dikdörtgen aracı, rehber kopya kapama,
referans rolü (stil/sahne), tüm görsel modelleri, iyileştir; Karakterler'de tanım düzenleme, tek tek görsel silme.

