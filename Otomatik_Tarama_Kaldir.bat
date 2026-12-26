@echo off
setlocal
chcp 65001 > nul
title Sahte Hesap Avcısı - Otomatik Tarama Kaldırma
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; try { if (Get-ScheduledTask -TaskName 'SahteHesapAvcisi_AksamTarama' -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName 'SahteHesapAvcisi_AksamTarama' -Confirm:$false -ErrorAction Stop; Write-Host 'Otomatik tarama kaldirildi.' -ForegroundColor Yellow } else { Write-Host 'Kurulu otomatik tarama bulunamadi.' -ForegroundColor Gray } } catch { Write-Host ('Hata: ' + $_.Exception.Message) -ForegroundColor Red; exit 1 }"
set "EXIT_CODE=%errorlevel%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo [HATA] Otomatik tarama kaldırılamadı. Gerekirse "Yönetici olarak çalıştır" seçeneğini deneyin.
)
pause
exit /b %EXIT_CODE%
