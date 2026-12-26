#!/usr/bin/env bash
set -euo pipefail

if ! command -v crontab >/dev/null 2>&1; then
    echo "Hata: crontab komutu bulunamadı." >&2
    exit 1
fi

MARKER="# SahteHesapAvcisi_AksamTarama"
CURRENT_CRON="$(crontab -l 2>/dev/null || true)"

if printf '%s\n' "$CURRENT_CRON" | grep -qF -- "$MARKER"; then
    REMAINING="$(printf '%s\n' "$CURRENT_CRON" | grep -vF -- "$MARKER" || true)"
    if [ -n "$REMAINING" ]; then
        printf '%s\n' "$REMAINING" | crontab -
    else
        crontab -r 2>/dev/null || printf '' | crontab -
    fi
    echo "Otomatik akşam taraması crontab'dan kaldırıldı."
else
    echo "Kurulu otomatik tarama bulunamadı."
fi
