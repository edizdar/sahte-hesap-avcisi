# 🛡️ Sahte Hesap Avcısı / Impersonation Account Hunter (`v1.0.2`)

**[🇹🇷 Türkçe](#-türkçe)** | **[🇬🇧 English](#-english)** | **[📚 GitHub Wiki](https://github.com/edizdar/sahte-hesap-avcisi/wiki)** | **[⬇️ Android APK (v1.0.2)](https://github.com/edizdar/sahte-hesap-avcisi/releases/latest)**

> Sosyal medya platformlarında (**Instagram, Facebook, TikTok** ve isteğe bağlı diğer ağlar) sizin veya yakınlarınızın adına açılan **taklit, sahte, harf hileli (typosquatting) ve karalama amaçlı** hesapları tespit eden, **kendi gerçek hesaplarınızı hariç tutmanızı** sağlayan, **Windows, Linux ve Android** uyumlu açık kaynaklı güvenlik aracı.
>
> *Open-source security tool for **Windows, Linux, and Android** that detects impersonation, fake, typosquatted, and defamatory accounts across **Instagram, Facebook, TikTok** (and optional platforms) while letting you explicitly **exclude your own real accounts**.*

---

## 🇹🇷 Türkçe

### ✨ Öne Çıkan Özellikler (`v1.0.2`)
- **Gizlilik Öncelikli (Sıfır Kişisel Veri):** Depoda ve APK içinde hiçbir gerçek kullanıcı adı, kişi adı veya hesap linki yer almaz. İlk çalıştırmada `config.example.yaml` otomatik olarak yerel `config.yaml` dosyasına kopyalanır (`.gitignore` ile korunur).
- **🛡️ Kendi Hesaplarım (Hariç Tutulanlar):** Masaüstü arayüzünde ayrı sekme, Android uygulamasında özel alan. Eklediğiniz **tam profil URL'leri** (ör. `https://www.instagram.com/kullaniciadiniz/`) hiçbir zaman sahte/şüpheli uyarısı üretmez; başka platformlarda aynı kullanıcı adını alan taklitçileri kaçırmamak için tam URL eşleşmesi yapılır (Facebook `profile.php?id=...` dahil).
- **Akıllı Varyasyon & Typosquatting Üretici:** Türkçe karakter normalizasyonu (`ç, ğ, ı, İ, ö, ş, ü`), harf çiftleme/eksiltme/yer değiştirme, araya `.`/`_`, baş/son `_`, plaka/sayı ve taklit ekleri (`quick` / `standard` / `deep`).
- **İsim, Biyografi & İftira Analizi:** Profil adı, kullanıcı adı **ve biyografi** içinde ad-soyad ve karalama/iftira kelimelerini yakalar; Türkçe `İ/I/ı/i` büyük/küçük harf farklarına dayanıklıdır.
- **OSINT + Google Alerts RSS:** DuckDuckGo aramaları ve isteğe bağlı Google Alerts Atom/RSS desteği (`google.com` / `google.com.tr` yönlendirmelerini otomatik çözer).
- **Son Tarama & Kalıcı Karar Kilidi (`user_marked`):** Her tarama kendi kimliğiyle (`last_scan_id`) ayrılır. `Masum`, `Bana Ait`, `Şikayet Edildi` veya `Kapatıldı` butonlarıyla işaretlediğiniz hesaplar sonraki taramalarda **asla ezilmez ve tekrar uyarı üretmez**.
- **Otomatik Kapanan Hesap Temizliği & Kanıt Dökümü:** Kapatılan hesapları otomatik düşürür (`--temizle`); Savcılık/Siber Suçlar başvurusu için tek tıkla `.txt`/`.csv` kanıt dökümü üretir (Android'de Paylaşım Menüsü).
- **Masaüstü ve Mobil Bildirimler:** Windows (`NotifyIcon` + ses), Linux (`notify-send`), Android (`WorkManager` + yüksek öncelikli sesli/titreşimli bildirim).
- **Fotoğraf & Yüz Dedektifi:** Yüz/görsel eşleştirme için tek tıkla **FaceCheck.ID, PimEyes, Yandex Görsel, Google Lens** ve resmi taklit şikayet formları.

### Ekran Görüntüleri
| Canlı Tarama Paneli | Kendi Hesaplarım (Hariç Tutulanlar) |
| :---: | :---: |
| ![Canlı Tarama Paneli](docs/screenshots/gui_tarama.png) | ![Kendi Hesaplarım](docs/screenshots/gui_haric_tutulanlar.png) |

### 🚀 Kurulum ve Kullanım

#### Windows
1. Repoyu indirin ve **`kurulum.bat`** dosyasına çift tıklayın (`.venv` ve bağımlılıkları kurar).
2. **`baslat.bat`** ile masaüstü arayüzünü açın.
3. **`🎯 Hedef Kişi & Rumuz Tanımla`** sekmesinden taranacak ad-soyad ve ana rumuzları kaydedin.
4. **`🛡️ Kendi Hesaplarım (Hariç Tut)`** sekmesinden size ait gerçek hesapların **tam URL'lerini** ekleyin.
5. **`⚡ Canlı Tarama & Kontrol`** sekmesinden **`TARAMAYI BAŞLAT`** butonuna basın.
6. Akşam otomatik arka plan taraması için bir kez **`Otomatik_Tarama_Kur.bat`** çalıştırın (`config.yaml` içindeki `settings.schedule_times` saatlerinde çalışır; kaldırmak için `Otomatik_Tarama_Kaldir.bat`).

#### Linux (Ubuntu / Debian / Mint)
```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-tk libnotify-bin
chmod +x linux/*.sh
./linux/kurulum.sh
./linux/baslat.sh
```
- Komut satırı taraması: `./linux/tara.sh` (`--temizle`, `--test-bildirim`)
- Otomatik akşam taraması (`crontab`): `./linux/otomatik_tarama_kur.sh` (kaldırmak için `./linux/otomatik_tarama_kaldir.sh`)

#### Android (`APK`)
1. **[Releases](https://github.com/edizdar/sahte-hesap-avcisi/releases/latest)** sayfasından `SahteHesapAvcisi-v1.0.2.apk` dosyasını indirip kurun (Android 8.0 / API 26+).
2. İlk açılışta **Bildirim İzni** verin.
3. **Hedefler** sekmesinden kendi ad-soyadınızı, rumuzlarınızı ve **Hariç Tutulacak Tam Linklerinizi** ekleyip **Kaydet**'e basın.
4. **Tarama** sekmesinden **`TARAMAYI BAŞLAT`** deyin ve isterseniz **Arka planda otomatik tarama** anahtarını açın.

---

## 🇬🇧 English

### ✨ Key Features (`v1.0.2`)
- **Privacy-First (Zero Personal Data):** Neither the repository nor the APK ships any real personal names, handles, or account links. On first launch, `config.example.yaml` is copied to a gitignored local `config.yaml`.
- **🛡️ My Accounts (Exclusions / Whitelist):** Dedicated tab on Desktop and dedicated URL list on Android. Only **exact canonical URLs** you add (e.g., `https://www.instagram.com/yourhandle/`, including Facebook `profile.php?id=...`) are excluded, preventing impersonators on other platforms from sneaking past the filter.
- **Smart Permutation & Typosquatting Engine:** Turkish-to-ASCII transliteration, doubled/omitted/swapped chars, dot/underscore splits, leading/trailing `_`, number suffixes (`quick` / `standard` / `deep`).
- **Name, Bio & Defamation Matching:** Inspects username, display name, **and bio** with locale-independent Turkish casing (`İ/I/ı/i`).
- **OSINT + Google Alerts RSS:** DuckDuckGo dorking plus optional Google Alerts Atom/RSS feed support.
- **Fresh Scan Separation & Locked User Decisions:** Every scan gets a `last_scan_id`. Accounts manually marked as `Innocent`, `Mine`, `Reported`, or `Taken Down` are locked (`user_marked=True`) and never overwritten or re-alerted.
- **Evidence Export & Notifications:** Automatic closed-account cleanup (`--temizle`), one-click `.txt`/`.csv` evidence export (Android Share Sheet on mobile), and native Windows/Linux/Android notifications.

### Quick Start
- **Windows:** Run `kurulum.bat`, then `baslat.bat` (optional scheduler: `Otomatik_Tarama_Kur.bat`).
- **Linux:** `sudo apt install python3 python3-venv python3-tk libnotify-bin && chmod +x linux/*.sh && ./linux/kurulum.sh && ./linux/baslat.sh`
- **Android:** Install `SahteHesapAvcisi-v1.0.2.apk` from [Releases](https://github.com/edizdar/sahte-hesap-avcisi/releases/latest), configure your names & excluded URLs in **Hedefler**, and tap **Taramayı Başlat**.

### Documentation & Wiki
- Detailed Turkish & English guides: **[GitHub Wiki](https://github.com/edizdar/sahte-hesap-avcisi/wiki)**
- License: **MIT** — © 2026 **Erol Dizdar** ([LICENSE](LICENSE))
