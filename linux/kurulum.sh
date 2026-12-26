#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || realpath "${BASH_SOURCE[0]}" 2>/dev/null || printf '%s' "${BASH_SOURCE[0]}")"
APP_DIR="$(cd "$(dirname "$SCRIPT_PATH")/.." && pwd)"
cd "$APP_DIR"

echo "=== Sahte Hesap Avcısı - Linux Kurulum ==="

if ! command -v python3 >/dev/null 2>&1; then
    echo "Hata: python3 bulunamadı. Kurmak için: sudo apt install python3 python3-venv python3-tk"
    exit 1
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
    echo "Uyarı: python3-tk kurulu görünmüyor. GUI için: sudo apt install python3-tk"
fi

if ! command -v notify-send >/dev/null 2>&1; then
    echo "Uyarı: notify-send bulunamadı. Masaüstü bildirimi için: sudo apt install libnotify-bin"
fi

if [ ! -x ".venv/bin/python" ] || ! ".venv/bin/python" -m pip --version >/dev/null 2>&1; then
    if [ -d ".venv" ]; then
        echo "Uyarı: Mevcut .venv uyumsuz veya eksik, yeniden oluşturuluyor..."
        rm -rf ".venv"
    fi
    if ! python3 -m venv ".venv"; then
        rm -rf ".venv"
        echo "Hata: Sanal ortam (.venv) oluşturulamadı. Kurmak için: sudo apt install python3-venv"
        exit 1
    fi
fi

".venv/bin/python" -m pip install --upgrade pip || echo "Uyarı: pip güncellenemedi, mevcut sürümle devam ediliyor."
".venv/bin/python" -m pip install -r "requirements.txt"

mkdir -p "$APP_DIR/data" "$APP_DIR/reports"
chmod +x "$APP_DIR"/linux/*.sh

echo "Kurulum tamamlandı!"
echo "Arayüzü başlatmak için: ./linux/baslat.sh"
echo "Akşam otomatik tarama için: ./linux/otomatik_tarama_kur.sh"
