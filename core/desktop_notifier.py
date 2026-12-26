"""Çapraz platform masaüstü bildirim modülü (Windows ve Linux)."""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
from typing import Iterable


_PS_CURLY_SINGLE_QUOTES = str.maketrans({
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u201b": "'",
})


def _ps_single_quote(value: str) -> str:
    """PowerShell 5.1 tek tırnak kaçışı: null byte temizler ve Unicode eğik tırnakları da kaçırır."""
    cleaned = str(value or "").replace("\x00", "").translate(_PS_CURLY_SINGLE_QUOTES)
    return "'" + cleaned.replace("'", "''") + "'"


def _send_linux_notification(title: str, message: str, sound: bool = True) -> bool:
    """Linux masaüstünde notify-send ile bildirim ve isteğe bağlı uyarı sesi çalar."""
    clean_title = str(title or "Sahte Hesap Avcısı").replace("\x00", "").strip() or "Sahte Hesap Avcısı"
    clean_msg = str(message or "").replace("\x00", "").strip() or "Yeni bildirim."

    notify_bin = shutil.which("notify-send")
    if not notify_bin:
        print(f"[BİLDİRİM] {clean_title} - {clean_msg}")
        return True
    try:
        subprocess.Popen(
            [notify_bin, "-u", "critical", "-i", "dialog-warning", "--", clean_title[:80], clean_msg[:300]],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if sound:
            canberra = shutil.which("canberra-gtk-play")
            paplay = shutil.which("paplay")
            sound_file = "/usr/share/sounds/freedesktop/stereo/dialog-warning.oga"
            if canberra:
                subprocess.Popen(
                    [canberra, "-i", "dialog-warning"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif paplay and os.path.exists(sound_file):
                subprocess.Popen(
                    [paplay, sound_file],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        return True
    except Exception as exc:
        print(f"[!] Linux masaüstü bildirimi gösterilemedi: {exc}")
        return False


def send_desktop_notification(title: str, message: str, sound: bool = True) -> bool:
    """Windows veya Linux masaüstünde sesli uyarı bildirimi gösterir."""
    safe_title_raw = str(title or "").replace("\x00", "").strip() or "Sahte Hesap Avcısı"
    safe_msg_raw = str(message or "").replace("\x00", "").strip() or "Yeni bildirim."

    if sys.platform.startswith("linux"):
        return _send_linux_notification(safe_title_raw, safe_msg_raw, sound=sound)

    if sys.platform != "win32":
        print(f"[BİLDİRİM] {safe_title_raw} - {safe_msg_raw}")
        return True

    safe_title = _ps_single_quote(safe_title_raw[:63])
    safe_msg = _ps_single_quote(safe_msg_raw[:250])
    sound_line = "[System.Media.SystemSounds]::Exclamation.Play()\n" if sound else ""
    script = (
        "Add-Type -AssemblyName System.Windows.Forms\n"
        "Add-Type -AssemblyName System.Drawing\n"
        "$ni = New-Object System.Windows.Forms.NotifyIcon\n"
        "$ni.Icon = [System.Drawing.SystemIcons]::Warning\n"
        "$ni.Visible = $true\n"
        f"{sound_line}"
        f"$ni.ShowBalloonTip(12000, {safe_title}, {safe_msg}, [System.Windows.Forms.ToolTipIcon]::Warning)\n"
        "Start-Sleep -Seconds 13\n"
        "$ni.Dispose()\n"
    )
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    ps_bin = shutil.which("powershell.exe") or "powershell.exe"
    cmd = [
        ps_bin,
        "-NoProfile",
        "-NonInteractive",
        "-WindowStyle",
        "Hidden",
        "-EncodedCommand",
        encoded,
    ]
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        return True
    except Exception as exc:
        print(f"[!] Masaüstü bildirimi gösterilemedi: {exc}")
        return False


def notify_new_accounts(accounts: Iterable[dict], sound: bool = True, opening_report: bool = True) -> bool:
    """Yeni tespit edilen şüpheli hesapları özetleyen masaüstü uyarısı gönderir."""
    acc_list = list(accounts)
    if not acc_list:
        return False
    count = len(acc_list)
    preview = []
    for a in acc_list[:3]:
        uname = str(a.get("username", "?"))
        handle = uname if uname.lower().startswith("profile.php") else f"@{uname}"
        preview.append(f"[{a.get('platform', '?')}] {handle}")
    extra = f" (+{count - 3} daha)" if count > 3 else ""
    title = f"Sahte Hesap Avcısı: {count} Yeni Şüpheli!"
    suffix = "\nRapor tarayıcıda açılıyor." if opening_report else "\nDetaylar son_tarama.html raporuna kaydedildi."
    message = ", ".join(preview) + extra + suffix
    return send_desktop_notification(title, message, sound=sound)
