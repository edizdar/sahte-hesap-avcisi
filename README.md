# 🛡️ Sahte Hesap Avcısı / Impersonation Account Hunter (`v1.0.2`)

**[🇹🇷 Türkçe](#-türkçe)** | **[🇬🇧 English](#-english)** | **[📚 GitHub Wiki](https://github.com/edizdar/sahte-hesap-avcisi/wiki)** | **[⬇️ Android APK (v1.0.2)](https://github.com/edizdar/sahte-hesap-avcisi/releases/latest)** | **[⚖️ MIT License](LICENSE)**

> Sosyal medya platformlarında (**Instagram, Facebook, TikTok** ve isteğe bağlı diğer ağlar) sizin veya yakınlarınızın adına açılan **taklit, sahte, harf hileli (typosquatting) ve karalama amaçlı** hesapları tespit eden, **kendi gerçek hesaplarınızı hariç tutmanızı** sağlayan, **Windows, Linux ve Android** uyumlu açık kaynaklı güvenlik aracı.
>
> *Open-source security tool for **Windows, Linux, and Android** that detects impersonation, fake, typosquatted, and defamatory accounts across **Instagram, Facebook, TikTok** (and optional platforms) while letting you explicitly **exclude your own real accounts**.*

---

## 🇹🇷 Türkçe

### ✨ Öne Çıkan Özellikler (`v1.0.2`)
- **🔒 Gizlilik Öncelikli (Sıfır Kişisel Veri):** Depoda ve Android APK dosyasında hiçbir gerçek kişi adı, kullanıcı adı veya hesap linki yer almaz. İlk açılışta `config.example.yaml` otomatik olarak yerel `config.yaml` dosyasına kopyalanır ve `.gitignore` ile korunur.
- **🛡️ Kendi Hesaplarım (Hariç Tutulanlar):** Masaüstü arayüzünde ayrı sekme, Android uygulamasında özel alan. Eklediğiniz **tam profil URL'leri** (ör. `https://www.instagram.com/kullaniciadiniz/`) hiçbir zaman sahte/şüpheli uyarısı üretmez. Başka platformlarda aynı kullanıcı adını alan taklitçileri kaçırmamak için yalnızca **tam URL eşleşmesi** yapılır (Facebook `profile.php?id=...` ve `/people/<ad>/<id>` dahil).
- **🧠 Akıllı Varyasyon & Typosquatting Üretici:** Türkçe karakter normalizasyonu (`ç, ğ, ı, İ, ö, ş, ü`), harf çiftleme/eksiltme/yer değiştirme, araya `.`/`_`, baş/son `_`, plaka/sayı ve taklit ekleri (`quick` / `standard` / `deep`).
- **🔍 İsim, Biyografi & İftira Analizi:** Kullanıcı adı, profil başlığı **ve biyografi** içinde hedef ad-soyad ile karalama/iftira kelimelerini yakalar; Türkçe `İ/I/ı/i` büyük/küçük harf farklarına ve NFD Unicode dizilimlerine dayanıklıdır.
- **🌐 OSINT + Google Alerts RSS:** DuckDuckGo aramaları (anti-bot algılamalı) ve isteğe bağlı Google Alerts Atom/RSS desteği (`google.com` ve `google.com.tr` yönlendirmelerini otomatik çözer).
- **⚡ Son Tarama Ayrımı & Kalıcı Karar Kilidi (`user_marked`):** Her tarama kendi kimliğiyle (`last_scan_id`) etiketlenir. `Masum`, `Bana Ait`, `Şikayet Edildi` veya `Kapatıldı` butonlarıyla işaretlediğiniz hesaplar sonraki taramalarda **asla ezilmez ve tekrar uyarı üretmez**.
- **🧹 Otomatik Kapanan Hesap Temizliği:** Kapatılmış hesapları otomatik doğrular (`--temizle` veya arayüzdeki buton) ve `Kapatıldı` bölümüne taşır; dondurulup yeniden açılan hesapları yakalar.
- **📋 Kanıt Dökümü (Savcılık / Siber Suçlar):** Tek tıkla tarih-saat, URL, kullanıcı adı, görünen ad ve biyografi içeren `.txt` ve `.csv` dökümü üretir (Android'de Paylaşım Menüsü).
- **🔔 Çapraz Platform Bildirimler:** Windows (`NotifyIcon` + ses), Linux (`notify-send` + ses), Android (`WorkManager` + yüksek öncelikli sesli/titreşimli bildirim).
- **📸 Fotoğraf & Yüz Dedektifi:** Farklı isimle açılıp yalnızca fotoğrafınız kullanılan hesaplar için tek tıkla **FaceCheck.ID, PimEyes, Yandex Görsel, Google Lens** ve resmi şikayet formları.

### 📸 Ekran Görüntüleri
| Canlı Tarama & Kontrol | Kendi Hesaplarım (Hariç Tut) |
| :---: | :---: |
| ![Canlı Tarama Paneli](docs/screenshots/gui_tarama.png) | ![Kendi Hesaplarım](docs/screenshots/gui_haric_tutulanlar.png) |

| Hedef Kişi & Rumuz Tanımla | Tespit Edilen Hesaplar |
| :---: | :---: |
| ![Hedef Kişi Tanımla](docs/screenshots/gui_hedef.png) | ![Tespit Edilen Hesaplar](docs/screenshots/gui_tespitler.png) |

| Fotoğraf & Yüz Dedektifi |
| :---: |
| ![Fotoğraf ve Yüz Dedektifi](docs/screenshots/gui_yuz_radari.png) |

### 🚀 Adım Adım Kurulum ve Kullanım

#### 1. Windows
1. Repoyu indirin veya klonlayın:
   ```powershell
   git clone https://github.com/edizdar/sahte-hesap-avcisi.git
   cd sahte-hesap-avcisi
   ```
2. **`kurulum.bat`** dosyasına çift tıklayın (`.venv` oluşturur ve bağımlılıkları kurar).
3. **`baslat.bat`** ile masaüstü arayüzünü açın.
4. **`🎯 Hedef Kişi & Rumuz Tanımla`** sekmesinden taranacak ad-soyad ve ana rumuzları kaydedin.
5. **`🛡️ Kendi Hesaplarım (Hariç Tut)`** sekmesinden size ait gerçek hesapların **tam URL'lerini** ekleyin.
6. **`⚡ Canlı Tarama & Kontrol`** sekmesinden **`TARAMAYI BAŞLAT`** butonuna basın.
7. Akşam otomatik arka plan taraması için bir kez **`Otomatik_Tarama_Kur.bat`** çalıştırın (`config.yaml` → `settings.schedule_times`, varsayılan `19:00`, `20:30`, `22:00`, `23:30`). Kaldırmak için **`Otomatik_Tarama_Kaldir.bat`**.
8. Bildirim testi için **`test_bildirim.bat`** dosyasını kullanın.

#### 2. Linux (Ubuntu / Debian / Linux Mint)
```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-tk libnotify-bin
git clone https://github.com/edizdar/sahte-hesap-avcisi.git
cd sahte-hesap-avcisi
chmod +x linux/*.sh
./linux/kurulum.sh
./linux/baslat.sh
```
- Komut satırı taraması: `./linux/tara.sh` (`--temizle`, `--test-bildirim`)
- Otomatik akşam taraması (`crontab`): `./linux/otomatik_tarama_kur.sh`
- Kaldırmak için: `./linux/otomatik_tarama_kaldir.sh`

#### 3. Android (`SahteHesapAvcisi-v1.0.2.apk`)
1. **[Releases](https://github.com/edizdar/sahte-hesap-avcisi/releases/latest)** sayfasından `SahteHesapAvcisi-v1.0.2.apk` dosyasını indirip kurun (Android 8.0 / API 26+).
2. İlk açılışta **Bildirim İzni** verin (Android 13+).
3. **Hedefler** sekmesinden ad-soyad, rumuz ve **Hariç Tutulacak Tam Linklerinizi** ekleyip **KAYDET**'e basın.
4. **Tarama** sekmesinden **`TARAMAYI BAŞLAT`** butonuna dokunun.
5. İsterseniz **Arka planda otomatik tarama (2 saatte bir)** anahtarını açın.

#### 4. Google Alerts RSS Ekleme (İsteğe Bağlı)
1. [Google Alerts](https://www.google.com/alerts) üzerinde `"Ad Soyad" site:instagram.com`, `"Ad Soyad" site:facebook.com`, `"Ad Soyad" site:tiktok.com` aramalarını oluşturun.
2. Teslim yeri olarak **RSS feed** seçin.
3. Kopyaladığınız RSS bağlantılarını masaüstünde `config.yaml` (`settings.google_alerts_rss_urls`) veya Android'de **Hedefler → Google Alerts RSS Linkleri** alanına ekleyin.

#### 5. Kanıt Saklama ve Resmi Başvuru
- Bir hesabı şikayet etmeden önce profilin, URL'nin ve tarih-saatin göründüğü **ekran görüntüsünü** alın.
- Masaüstünde **📋 Kanıt Dökümü Al** butonu `.txt` ve `.csv` dosyası oluşturur; Android'de **Kanıt Paylaş** ile doğrudan paylaşabilirsiniz.
- Tekrarlayan ihlallerde bu kayıtlarla **Cumhuriyet Başsavcılığı**, **Siber Suçlarla Mücadele** veya **BTK İhbar** üzerinden başvurabilirsiniz.

---

## 🇬🇧 English

### ✨ Key Features (`v1.0.2`)
- **🔒 Privacy-First (Zero Personal Data):** Neither the repository nor the Android APK ships any real personal names, handles, or profile links. On first launch, `config.example.yaml` is automatically copied to a gitignored local `config.yaml`.
- **🛡️ My Accounts (Exclusions / Whitelist):** Dedicated tab on Desktop and dedicated URL list on Android. Only **exact canonical URLs** you add (e.g., `https://www.instagram.com/yourhandle/`, including Facebook `profile.php?id=...` and `/people/<name>/<id>`) are excluded, preventing impersonators who reuse the same handle on another platform from bypassing the filter.
- **🧠 Smart Permutation & Typosquatting Engine:** Turkish-to-ASCII transliteration (`ç, ğ, ı, İ, ö, ş, ü`), doubled/omitted/swapped characters, dot/underscore splits, leading/trailing `_`, plate/number suffixes, and impersonation affixes (`quick` / `standard` / `deep`).
- **🔍 Name, Bio & Defamation Matching:** Inspects username, display name, **and bio** for target names and defamation keywords with locale-independent Turkish casing (`İ/I/ı/i`) and NFD Unicode normalization.
- **🌐 OSINT + Google Alerts RSS:** DuckDuckGo dorking (with anti-bot anomaly detection) plus optional Google Alerts Atom/RSS feeds (unwrapping both `google.com` and `google.com.tr` redirects).
- **⚡ Fresh Scan Separation & Locked User Decisions (`user_marked`):** Every scan gets a `last_scan_id`. Accounts manually marked as `Innocent`, `Mine`, `Reported`, or `Taken Down` are permanently locked (`user_marked=True`) and never overwritten or re-alerted.
- **🧹 Automatic Closed-Account Cleanup:** Re-checks previously detected accounts (`--temizle` or the GUI cleanup button) and moves removed profiles to `Taken Down`, while alerting if an auto-closed account reactivates.
- **📋 Evidence Export:** One-click timestamped `.txt` and `.csv` export on Desktop (with CSV formula sanitization) and Android Share Sheet on mobile.
- **🔔 Cross-Platform Notifications:** Native Windows (`NotifyIcon` + sound), Linux (`notify-send` + optional sound), and Android (`WorkManager` + high-priority notification with sound/vibration).
- **📸 Photo & Face Radar:** One-click access to **FaceCheck.ID, PimEyes, Yandex Images, Google Lens**, and official impersonation complaint forms for accounts that steal only your photos.

### 📸 Screenshots
| Live Scan & Control | My Accounts (Exclusions) |
| :---: | :---: |
| ![Live Scan Panel](docs/screenshots/gui_tarama.png) | ![My Accounts](docs/screenshots/gui_haric_tutulanlar.png) |

| Target Person & Handles | Detected Accounts |
| :---: | :---: |
| ![Target Person Setup](docs/screenshots/gui_hedef.png) | ![Detected Accounts](docs/screenshots/gui_tespitler.png) |

| Photo & Face Radar |
| :---: |
| ![Photo and Face Radar](docs/screenshots/gui_yuz_radari.png) |

### 🚀 Step-by-Step Setup & Usage

#### 1. Windows
1. Clone or download the repository:
   ```powershell
   git clone https://github.com/edizdar/sahte-hesap-avcisi.git
   cd sahte-hesap-avcisi
   ```
2. Double-click **`kurulum.bat`** to create `.venv` and install dependencies.
3. Run **`baslat.bat`** to launch the desktop GUI.
4. Enter target full names and base handles under **`🎯 Hedef Kişi & Rumuz Tanımla`**.
5. Add your own **exact full profile URLs** under **`🛡️ Kendi Hesaplarım (Hariç Tut)`**.
6. Click **`TARAMAYI BAŞLAT`** on the Scan tab.
7. Optionally run **`Otomatik_Tarama_Kur.bat`** once to schedule evening background scans (`settings.schedule_times`, default `19:00`, `20:30`, `22:00`, `23:30`). Use **`Otomatik_Tarama_Kaldir.bat`** to remove the scheduled task.
8. Run **`test_bildirim.bat`** to verify desktop notifications.

#### 2. Linux (Ubuntu / Debian / Linux Mint)
```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-tk libnotify-bin
git clone https://github.com/edizdar/sahte-hesap-avcisi.git
cd sahte-hesap-avcisi
chmod +x linux/*.sh
./linux/kurulum.sh
./linux/baslat.sh
```
- CLI scan: `./linux/tara.sh` (`--temizle`, `--test-bildirim`)
- Cron evening scheduler: `./linux/otomatik_tarama_kur.sh` (remove with `./linux/otomatik_tarama_kaldir.sh`)

#### 3. Android (`SahteHesapAvcisi-v1.0.2.apk`)
1. Download and install `SahteHesapAvcisi-v1.0.2.apk` from [Releases](https://github.com/edizdar/sahte-hesap-avcisi/releases/latest) (Android 8.0 / API 26+).
2. Grant **Notification permission** on first launch (Android 13+).
3. Open **Hedefler**, enter your names, base handles, and **exact excluded profile URLs**, then tap **KAYDET**.
4. Open **Tarama** and tap **`TARAMAYI BAŞLAT`**.
5. Optionally enable the **2-hour periodic background scan** switch.

#### 4. Optional Google Alerts RSS Integration
1. Create alerts on [Google Alerts](https://www.google.com/alerts) such as `"Full Name" site:instagram.com`, `"Full Name" site:facebook.com`, and `"Full Name" site:tiktok.com`.
2. Choose **RSS feed** as the delivery method.
3. Paste the RSS URLs into `config.yaml` (`settings.google_alerts_rss_urls`) on Desktop or **Hedefler → Google Alerts RSS Linkleri** on Android.

#### 5. Evidence Preservation
- Capture timestamped screenshots showing the URL, username, and posts **before** reporting a fake account.
- Use **📋 Kanıt Dökümü Al** (Desktop) or **Kanıt Paylaş** (Android) to export structured evidence records.

---

## 📚 Documentation & License
- **GitHub Wiki (TR & EN):** https://github.com/edizdar/sahte-hesap-avcisi/wiki
- **License:** [MIT License](LICENSE) — © 2026 **Erol Dizdar**
