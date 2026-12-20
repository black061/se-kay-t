# TYRISBON SES

Kişiye özel ses gönderme bağlantıları ve kullanıcıya özel gelen kutusu sunan Flask uygulaması.

## GitHub'a yükleme

1. ZIP'i çıkart.
2. GitHub'da yeni bir repository oluştur.
3. Klasörün içindeki dosyaları repository'nin ana dizinine yükle (`app.py`, `templates/`, `static/`, `render.yaml` vb.).
4. Repository'yi herkese açık veya özel tutabilirsin. Kod deposunun herkese açık olması, ses kayıtlarını herkese açık yapmaz.

## Canlıya alma (Render)

GitHub tek başına Flask uygulamasını çalıştırmaz. GitHub kaynak kodunu tutar; uygulama sunucusu için Render gibi bir servis gerekir.

1. Render hesabı aç ve GitHub hesabını bağla.
2. Render'da **New → Blueprint** seç.
3. Bu repository'yi seç. Render `render.yaml` dosyasını okuyacaktır.
4. Oluşturma işlemini tamamla ve dağıtımın bitmesini bekle.
5. Render'ın verdiği `https://...onrender.com` adresinden siteyi aç.

`render.yaml` bir web servisi, otomatik üretilen `SECRET_KEY` ve `/var/data` kalıcı diski tanımlar. Kalıcı diskli dağıtım için Render'ın güncel ücret/plan koşullarını kontrol et. Kalıcı disk olmadan yeniden başlatma veya yeniden dağıtımda SQLite veritabanı ve ses dosyaları kaybolabilir.

## Önemli canlıya alma notları

- Mikrofon kaydı için HTTPS gerekir; Render'ın `onrender.com` adresi HTTPS sağlar.
- Ses dosyaları `/var/data/audio` içinde, SQLite veritabanı `/var/data/tyrisbon.sqlite3` içinde tutulur.
- Kullanıcı kayıtları web üzerinden doğrudan dosya URL'si ile açılmaz; oynatma/indirme uçları oturum ve sahiplik kontrolü yapar.
- Bu ilk sürüm temel güvenlik kontrolleri içerir. Gerçek kullanıma açmadan önce e-posta doğrulaması, hız sınırlaması, spam/abuse önlemleri, yedekleme, gizlilik/saklama politikası ve güvenlik testi eklenmesi önerilir.
- Render kalıcı diskleri birden fazla web instance arasında paylaşılmamalıdır; bu yapı tek instance varsayar.
- Yönetici paneli hesabı ilk açılışta kayıt formundan oluşturulur. Her kullanıcı yalnızca kendi bağlantılarını ve kayıtlarını görür.

## Yerel geliştirme

```bash
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
set SECRET_KEY=uzun-rastgele-bir-deger
python app.py
```

Tarayıcı: `http://127.0.0.1:5000`


## GitHub + canlı yayın (Render)
1. ZIP'i çıkar ve içindeki proje dosyalarını GitHub'da yeni bir depoya yükle.
2. Render hesabında **New → Blueprint** seçip GitHub deponu bağla.
3. Depodaki `render.yaml` otomatik algılanır. Plan olarak kalıcı disk destekleyen Starter seçeneği tanımlıdır.
4. Deploy tamamlanınca Render sana `https://...onrender.com` biçiminde bir adres verir.
5. Siteye girip hesap oluştur. Panelden karışık/benzersiz bağlantılar üretip paylaş.

**Önemli:** GitHub Pages yalnızca statik dosya barındırır; bu uygulamanın Python sunucusunu, hesaplarını ve ses yüklemelerini çalıştıramaz. GitHub kod deposu olarak kullanılacak, Flask uygulaması Render üzerinde çalışacaktır. Ses dosyaları ve SQLite veritabanı Render kalıcı diskine yazılır. Ücretsiz statik hosting tek başına bu iş için yeterli değildir.


## Gizlilik metni
`/gizlilik` sayfası eklenmiştir. Kayıt formunda kabul zorunludur; kabul zamanı ve metin sürümü veritabanına kaydedilir. Yayına almadan önce `templates/privacy.html` içindeki işletmeci adı, e-posta, adres ve saklama süresi alanlarını doldurun. Hukukçu kontrolü gerekir.
