# C5 | Beş haftalık proje planı ve kanıt dizini

**Hazırlanma tarihi 13 Aralık 2026.** Bu belge, ders takvimindeki beş haftayı temel alan geriye dönük bir iş planıdır. Gerçek uygulama kayıtları aşağıdaki Git çizelgesinde yer alır. K1, K2 ve K3 için zamanında teslim kaydı bulunmuyor.

## 1. Hafta · 9–15 Kasım | Gereksinim ve kapsam

**K1 hedefi · 12 Kasım.** Kullanıcının tek bir dizin seçtiği akışı tanımla. Çöp’e taşıma ile son adın kaldırılmasını iki ayrı işlem olarak tasarla. İzin, yanlış seçim ve veri kaybı risklerine karşı önizleme, açık onay ve geçici test alanını belirle.

**Kabul ölçütü.** Dört örnek dosyadan üçü aday olmalı. İptal halinde dört dosya da korunmalı. Öneri, riskler ve B planı TASARIM.md içinde. Açık GitHub deposu henüz eksik.

## 2. Hafta · 16–22 Kasım | Linux ortamı ve tarama

Ubuntu LTS üzerinde derleyici ve ölçüm araçlarını kur. Dizin ağacını fts ile gez. Dosya adını NUL ile sonlandır. Sembolik bağlantı, Unicode, satır sonu ve okunamayan dizin için test oluştur.

**Kabul ölçütü.** Derleme uyarısız bitmeli. Tarayıcı döngüye girmemeli. Erişim reddedildiğinde eksik listeyle taşıma başlamamalı. Kanıtlar scan.c, test.py, evidence/environment.txt ve evidence/tests.txt dosyalarında.

## 3. Hafta · 23–29 Kasım | Kontrollü karşılaştırma

**K2 hedefi · 26 Kasım.** İkinci tarayıcıda getdents64 kullan. Aynı 20 dizinde 100’er dosya oluştur. Isınma turundan sonra işlem sırasını değiştirerek her yöntemle beş ölçüm al. Süre ve strace ölçümlerini ayrı çalıştır.

**Kabul ölçütü.** 2.000 kayıt eşit olmalı. Tüm ham değerler ve örnek standart sapmaları saklanmalı. Kanıtlar measure.py, evidence/runs.csv ve evidence/summary.txt dosyalarında.

## 4. Hafta · 30 Kasım–6 Aralık | Açık dosya ve sabit bağlantı

64 MiB ayır. Yardımcı sürecin dosyayı açtığını doğrula. Adı kaldır, açık tanıtıcıyı /proc üzerinden bul ve son kapanıştan sonra df değerini yeniden oku. İkinci deneyde st_nlink sayacının ikiden bire düşmesini izle.

**Kabul ölçütü.** du ve df farkı aynı bölümde ölçülmeli. İkinci ad ilk ad kaldırıldıktan sonra okunabilmeli. Kanıtlar demo.py ve evidence/demo.txt dosyalarında.

## 5. Hafta · 7–13 Aralık | Hata testleri, gösterim ve teslim

**K3 hedefi · 10 Aralık. K4 son tarihi · 13 Aralık 23.59.** Önizleme, onay ve Çöp akışını birleştir. KC1–KC6 testlerini çalıştır. Ekran çıkışlarını Wayland üzerinde karşılaştır. Rapor ile gösterimdeki sayıları aynı ölçüm kayıtlarından kontrol et.

**Kabul ölçütü.** Dolu diskte kaynak korunmalı. SIGKILL sonrasında 24 içeriğin tamamı doğrulanmalı. ZIP’ten temiz bir dizine açılan kaynaklar derlenmeli. Kanıtlar evidence/full.txt, evidence/batch.txt, evidence/wayland.txt ve show.sh dosyalarında.

## Gerçek geliştirme kaydı · 13 Aralık 2026, Türkiye saati

| Saat | Git | Doğrulanabilen değişiklik |
|---|---|---|
| 18.37 | 456d2dd | İki C tarayıcısı, Python önizleme ve Çöp akışı |
| 18.38 | 874ff48 | Ölçüm betiği ve dosya yaşam döngüsü deneyleri |
| 18.41 | 172f9b5 | İzin, kapasite ve kimlik testleri ile kullanım belgesi |
| 18.49 | 342e272 | Canlı gösterim, aktarım kesintisi testi ve tasarım kaydı |
| 19.00 | e2e490e | Ham Ubuntu çıktıları, sanal ekranlar ve doğrulama |

Kayıtların tamamı tek güne aittir. Sonraki belge değişiklikleri dahil tam zaman bilgisi teslim paketindeki git-log.txt dosyasındadır. Kod ve kanıtların hazırlanmasında OpenAI Codex kullanıldı.
