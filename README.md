# C5 • Linux Disk Temizleyici

BMU1301, proje 065. Arayüz Türkçe. Deneyler için normal kullanıcıyla açılmış Ubuntu 24.04 LTS oturumu ve yerel bir Linux dosya sistemi kullanın. Masaüstünde GNOME ve Wayland tercih edilir. Derleme ve ölçümü dosyaları çıkardığınız 1-Kod dizininde yapın.

## Kurulum

```sh
sudo apt update
sudo apt install gcc libc6-dev make python3 libglib2.0-bin strace time coreutils util-linux
make
```

## Canlı gösterim

```sh
LAB=$(mktemp -d "$HOME/c5.XXXXXX")
mkdir "$LAB/cache"
echo veri > "$LAB/cache/nesne"
echo günlük > "$LAB/oturum.log"
echo geçici > "$LAB/deneme.tmp"
echo kalıcı > "$LAB/belge.txt"
python3 temiz.py "$LAB"
python3 temiz.py "$LAB" --method getdents
python3 temiz.py "$LAB" --trash
ls -la "$LAB"
python3 demo.py
```

İlk iki komut tarama yapar. Üçüncü taramada **EVET** yazarsanız listelenen adayların tümü GIO aracılığıyla Çöp'e gider. Diğer yanıtlar işlemi iptal eder. GNOME Dosyalar içinde Çöp'ü açıp geri yükleyebilirsiniz. Aday seçimi yalnız ada dayanır. .tmp ve .log uzantıları ile cache veya .cache altındaki dosyaları yalnız size ait, içeriğini bildiğiniz, başka kullanıcıların değiştiremediği bir deney dizininde deneyin. Yeni bir önizleme için komutu tekrarlayın.

Tarayıcı sembolik bağlantıları izlemez. Dosya sayısına normal dosyalar girer. Ayrılmış bayt hesabı aynı cihaz ve inode çiftini bir kez sayar. Açık dosya bilgisi gözlem anıyla ve erişilebilen süreçlerle sınırlıdır. Taşıma öncesinde yol ve kimlik yeniden denetlenir. Bu denetim ve GIO çağrısı arasında eşzamanlı değişiklik hâlâ mümkündür. Toplu işlemde bir hata olursa daha önce taşınanlar Çöp'te kalır. Hata durumunda tekrar tarayın.

## Deneylerin tekrarı

```sh
make test
python3 demo.py
make measure
```

test.py geçici bir veri alanında Çöp işlemlerini sınar. demo.py iki ayrı 64 MiB deneyi için kendi dosyalarını oluşturur ve yalnız bunların adlarını kaldırır. du ve df çıktıları bayt cinsindendir. measure.py her yöntem için bir ısınma ve beş tekrar uygular. Tarama süresi, izleme ve CPU ölçümleri ayrı süreçlerde alınır. Yeniden çalıştırmak evidence içindeki aynı adlı ölçümleri günceller. İlk ölçümleri saklamak için bir kopyada çalışın.

## Kaynaklar ve üretken yapay zekâ

Linux man-pages, fts(3), getdents(2), unlink(2), proc_pid_fd(5), stat(2) ve GNOME GIO trash belgeleri. Tarama kodu glibc ve Linux sistem çağrılarını, arayüz Python standart kütüphanesi ve gio komutunu kullanır. BleachBit ve Stacer katalogda örnek olarak geçer.

OpenAI Codex kaynak kodu, deney düzeni, hata sınamaları, ölçüm analizi, rapor ve sunumun hazırlanmasında kullanıldı. DeepSeek ile denenen taslaklar tamamlanmadı ve projeye eklenmedi. Doğrulama için derleyici uyarıları, iki yöntemin kayıt eşitliği, geçici dizin testleri ve ham sistem çıktıları kullanılır. Ayrıntılı sonuçlar evidence dizininde ve rapordadır.
## Kırılma provası ve canlı çalışma

- bash show.sh ile yeni bir örnek dizin oluşturun. İlk bölümde adayları kontrol edin. EVET yanıtından sonra belge yerinde kalmalıdır. Enter tuşuyla dosya yaşam döngüsü deneyine geçin. Son bölüm teslimdeki beş koşunun özetini okur.
- python3 batch.py bir aktarım sırasında sadece kendi başlattığı temizleyiciyi SIGKILL ile sonlandırır. Çöp ve kaynakta bulunan adları ve içerikleri karşılaştırır.
- bash full.sh yalnız bir test VM’inde, anlık görüntü aldıktan sonra çalıştırılır. sudo izniyle yeni bir 2 MiB tmpfs bağlar, bu birimi doldurur, dosyanın korunduğunu denetler ve birimi ayırır. Temizleyici normal kullanıcı hesabında kalır.
- make test diğer izin, iptal ve geri alma kontrollerini çalıştırır. Canlı sunumdan önce pencereyi daraltın ve tekrar genişletin. /proc çıktısında PID ile FD'nin her çalıştırmada değişmesi doğaldır.
- Kod dosyaları aynı dizinde olmalıdır. Linux’ta derlenen scan dosyası paket içinde bulunmaz. Kaynak kodu değiştirdikten sonra make komutunu tekrar çalıştırın.
- KC4 için GNOME Shell 46, dbus-run-session ve wayland-info kurulu bir Ubuntu test VM’inde bash wayland.sh çalıştırın. Gerekli ek paketler gnome-shell, dbus-x11 ve wayland-utils. Ayrı Wayland oturumlarında önce bir, sonra iki sanal çıkış kurulur. evidence/wayland.txt dosyasında wl_output satırlarını ve aynı örnek adayın her iki önizlemede de bulunduğunu karşılaştırın. Test yalnızca sanal ekranları ve terminal uygulamasını kapsar.
- evidence/terminal.txt canlı gösterimin ayrı bir çalıştırmasıdır. Örnekte EVET yanıtı standart girdiden verilmiştir. Rapordaki kontrollü sayılar için demo.txt ve runs.csv dosyalarını kullanın.
## Web Arayüzü (Ön Yüz · Sıfır Bağımlılık)

```sh
make
python3 webui.py
# veya: make ui
```

Yerel sunucu yalnızca `127.0.0.1:8765` adresinde açılır ve harici kütüphane gerektirmez (`webui.py` + `ui/`). Linux oturumunda doğrudan `./scan` (`fts` ve `getdents64`), `/proc/*/fd` tutucu taraması, açık `EVET` onaylı `gio trash` ve `demo.py` akışıyla çalışır; Windows üzerinde ise `evidence/` kayıtlarını görselleştirir ve yalıtılmış deney dizininde önizleme, sabit bağlantı (`st_nlink`), açık dosya kilidi ve geri alınabilir Çöp akışını gösterir.

## Öneri ve gösterim belgeleri

TASARIM.md dokuz Heilmeier sorusunu, BES_HAFTA.md geriye dönük beş haftalık planı ve aynı günün gerçek geliştirme kayıtlarını içerir. 2-Rapor/C5-Heilmeier.pdf öneri, plan ve uygulama özetini birleştirir. 3-Sunum/C5-Demo.mp4, gerçek terminal kayıtlarının düzenlenmiş bir anlatımıdır. OpenAI Codex metin ve görsel düzen için, Microsoft Edge Ahmet yapay sesi Türkçe anlatım için kullanıldı. Ölçümler evidence/demo.txt ve evidence/runs.csv ile, örnek arayüz terminal.txt ile karşılaştırıldı.
