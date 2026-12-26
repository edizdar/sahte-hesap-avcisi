#!/usr/bin/env bash
set -euo pipefail

SCRIPT_PATH="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || realpath "${BASH_SOURCE[0]}" 2>/dev/null || printf '%s' "${BASH_SOURCE[0]}")"
APP_DIR="$(cd "$(dirname "$SCRIPT_PATH")/.." && pwd)"
cd "$APP_DIR"
export PYTHONIOENCODING=utf-8

if [ -x "$APP_DIR/.venv/bin/python" ]; then
    exec "$APP_DIR/.venv/bin/python" "$APP_DIR/run_scanner.py" "$@"
elif [ -x "$APP_DIR/.venv/bin/python3" ]; then
    exec "$APP_DIR/.venv/bin/python3" "$APP_DIR/run_scanner.py" "$@"
elif command -v python3 >/dev/null 2>&1; then
    exec python3 "$APP_DIR/run_scanner.py" "$@"
else
    echo "Hata: Python bulunamadı. Önce ./linux/kurulum.sh çalıştırın." >&2
    exit 1
fi
