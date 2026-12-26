# Sahte Hesap Avcısı — Linux Kurulum ve Kullanım

## 1. Gereksinimler

Ubuntu / Debian / Linux Mint:
```bash
sudo apt update
sudo apt install python3 python3-venv python3-tk libnotify-bin
```

*(Bildirim sesi için isteğe bağlı: `sudo apt install libcanberra-gtk3-module` veya `pulseaudio-utils`)*

## 2. Kurulum

Proje klasöründe terminal açın:
```bash
chmod +x linux/*.sh
./linux/kurulum.sh
```

## 3. Çalıştırma

- **Görsel Arayüz (GUI):** `./linux/baslat.sh`
- **Tek Seferlik Komut Satırı Taraması:** `./linux/tara.sh`
- **Kapatılanları Temizleme:** `./linux/tara.sh --temizle`
- **Bildirim Testi:** `./linux/tara.sh --test-bildirim`

## 4. Akşam Otomatik Tarama (Crontab)

- **Kur:** `./linux/otomatik_tarama_kur.sh` (`config.yaml` içindeki `settings.schedule_times` saatlerini kullanır; varsayılan `19:00`, `20:30`, `22:00`, `23:30`).
- **Kaldır:** `./linux/otomatik_tarama_kaldir.sh`
- Günlük kayıtları: `data/cron.log`
