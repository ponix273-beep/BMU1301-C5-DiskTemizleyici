# C5 | Linux Disk Temizleyici

**Heilmeier proje önerisi · 13 Aralık 2026**  
BMU1301 İşletim Sistemleri, proje 065. Bireysel çalışmanın amacı, dosya adının silinmesi ile disk alanının serbest kalması arasındaki farkı ölçülebilir hale getirmektir.

## 1. Hangi sorunu çözüyoruz?

Kullanıcı bir günlük dosyasını sildiğinde beklediği kadar alan açılmayabilir. Araç geçici dosyaları, önbellekleri ve günlükleri listeler. Onaydan önce adayların ayrılmış alanını, işlemden sonra dosya sistemindeki boş alan değişimini gösterir.

## 2. Bugünkü yöntemlerin sınırı nedir?

Dosya yöneticisi adları, du dizin ağacından ulaşılabilen blokları, df tüm bölümdeki alanı gösterir. Aynı dosyanın iki adı varsa boyutları toplamak hatalıdır. Bir süreç son adı silinmiş dosyayı açık tuttuğunda dizin taraması tek başına o veriyi bulamaz.

## 3. Önerilen yaklaşım neden işe yarar?

Aygıt ve inode çifti, açık tanıtıcı ile dosya kaydını eşleştirir. Aynı anahtarın blokları bir kez sayılır. Program işlem öncesi kimliği yeniden denetler. Ayrı deneyde yardımcı süreç dosyayı açar ve silinen adın ardından /proc üzerinden saptanır. fts ile doğrudan getdents64 taraması aynı kayıt biçimini kullanır.

## 4. Kim yararlanır?

Linux kullanıcıları hangi dosyaların taşınacağını onaylar. Uygulama geliştiricileri, bir günlüğü açık tutan sürecin kimliğini ve tanıtıcısını görür. Öğrenciler, iki dizin tarama yolunun maliyetlerini aynı dosyalar üzerinde karşılaştırabilir.

## 5. Başarı neyi değiştirir?

Kullanıcı boş alan artmadığında başka dosyaları silmeden önce bağlantı sayısını, açık tanıtıcıları ve Çöp’ü inceleyebilir. Araç çalışan süreçleri kendiliğinden sonlandırmaz. Bu tercih, açık günlük üzerinde çalışan uygulamanın veri kaybetme riskini sınırlar.

## 6. Başlıca riskler ve B planı nedir?

Eksik taramada taşıma iptal edilir. Kimliği değişen dosya atlanır. Çöp bilgisi yazılamazsa kaynak korunur ve hata bildirilir. /proc izinleri kanıtı sınırlandırırsa aynı kullanıcıya ait yardımcı süreç kullanılır. Canlı gösterim aksarsa C5-ready anlık görüntüsüne ve ham ölçüm dosyalarına başvurulur.

## 7. Hangi kaynaklar gerekir?

Ubuntu LTS, üç sanal işlemci, 3.584 MiB bellek, 16 GiB sanal disk, GCC, Python, GIO, strace ve GNU time. Deneyler 64 MiB dosya ve ayrı bir 2 MiB tmpfs kullanır. GNOME Shell ve Wayland sanal ekran sınaması için gereklidir. Ek lisans maliyeti öngörülmez.

## 8. Ne kadar sürer?

Önerilen beş haftalık plan sırasıyla kapsamı, Linux ortamını, karşılaştırmalı ölçümü, dosya yaşam döngüsünü ve hata testleriyle teslimi kapsar. BES_HAFTA.md, ders takvimi ile 13 Aralık tarihli gerçek Git kayıtlarını ayrı gösterir.

## 9. Başarı nasıl sınanır?

İki tarayıcı aynı 2.000 kaydı üretmeli. Her yöntemde en az beş koşunun süresi ve çağrı sayısı kaydedilmeli. İptal dört dosyayı korumalı. Son ad kaldırıldığında açık tanıtıcı bulunmalı. Kesintiden sonra 24 dosyanın tamamı içerik denetiminden geçmeli. Ham veriler evidence dizinindedir.
