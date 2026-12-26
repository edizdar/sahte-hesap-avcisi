#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || realpath "${BASH_SOURCE[0]}" 2>/dev/null || printf '%s' "${BASH_SOURCE[0]}")"
APP_DIR="$(cd "$(dirname "$SCRIPT_PATH")/.." && pwd)"
RUNNER="$APP_DIR/run_scanner.py"

if ! command -v crontab >/dev/null 2>&1; then
    echo "Hata: crontab komutu bulunamadı. Kurmak için: sudo apt install cron" >&2
    exit 1
fi

if [ ! -f "$RUNNER" ]; then
    echo "Hata: Tarama betiği bulunamadı: $RUNNER" >&2
    exit 1
fi

PY_BIN=""
if [ -x "$APP_DIR/.venv/bin/python" ]; then
    PY_BIN="$APP_DIR/.venv/bin/python"
elif [ -x "$APP_DIR/.venv/bin/python3" ]; then
    PY_BIN="$APP_DIR/.venv/bin/python3"
elif command -v python3 >/dev/null 2>&1; then
    PY_BIN="$(command -v python3)"
else
    echo "Hata: Python bulunamadı. Önce ./linux/kurulum.sh çalıştırın." >&2
    exit 1
fi

MARKER="# SahteHesapAvcisi_AksamTarama"

TIMES="$("$PY_BIN" - "$APP_DIR/config.yaml" <<'PY'
import os, re, sys

defaults = ["19:00", "20:30", "22:00", "23:30"]
cfg_path = sys.argv[1]
times = defaults
if os.path.exists(cfg_path):
    try:
        import yaml
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        settings = cfg.get("settings") if isinstance(cfg, dict) else {}
        raw_times = settings.get("schedule_times") if isinstance(settings, dict) else None
        if isinstance(raw_times, list) and raw_times:
            times = raw_times
    except Exception as exc:
        sys.stderr.write(f"Uyarı: config.yaml okunamadı ({exc}); varsayılan saatler kullanılacak.\n")

valid = []
seen = set()
for t in times:
    s = str(t).strip()
    if re.match(r"^(?:[01]\d|2[0-3]):[0-5]\d$", s):
        if s not in seen:
            seen.add(s)
            valid.append(s)
if not valid:
    valid = defaults
print("\n".join(valid))
PY
)"

_cron_quote() {
    "$PY_BIN" -c 'import shlex, sys; print(shlex.quote(sys.argv[1]).replace("%", "\\%"), end="")' "$1"
}

mkdir -p "$APP_DIR/data"

UID_NUM="$(id -u)"
DISP="${DISPLAY:-:0}"
XDG_DIR="${XDG_RUNTIME_DIR:-/run/user/$UID_NUM}"
DBUS_ADDR="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_DIR/bus}"

Q_DIR="$(_cron_quote "$APP_DIR")"
Q_PY="$(_cron_quote "$PY_BIN")"
Q_RUNNER="$(_cron_quote "$RUNNER")"
Q_LOG="$(_cron_quote "$APP_DIR/data/cron.log")"
Q_DISP="$(_cron_quote "$DISP")"
Q_XDG="$(_cron_quote "$XDG_DIR")"
Q_DBUS="$(_cron_quote "$DBUS_ADDR")"

CURRENT_CRON="$(crontab -l 2>/dev/null | grep -vF -- "$MARKER" || true)"

NEW_ENTRIES=""
while IFS= read -r t; do
    t="${t%$'\r'}"
    [ -z "$t" ] && continue
    HH="${t%:*}"
    MM="${t#*:}"
    HH_NUM=$((10#$HH))
    MM_NUM=$((10#$MM))
    NEW_ENTRIES+="$MM_NUM $HH_NUM * * * cd $Q_DIR && DISPLAY=$Q_DISP XDG_RUNTIME_DIR=$Q_XDG DBUS_SESSION_BUS_ADDRESS=$Q_DBUS PYTHONIOENCODING=utf-8 $Q_PY $Q_RUNNER >> $Q_LOG 2>&1 $MARKER"$'\n'
done <<< "$TIMES"

if [ -z "$NEW_ENTRIES" ]; then
    echo "Hata: Geçerli tarama saati üretilemedi." >&2
    exit 1
fi

if [ -n "$CURRENT_CRON" ]; then
    printf '%s\n%s' "$CURRENT_CRON" "$NEW_ENTRIES" | crontab -
else
    printf '%s' "$NEW_ENTRIES" | crontab -
fi

echo "Otomatik akşam taraması crontab'a eklendi:"
echo "$TIMES"
