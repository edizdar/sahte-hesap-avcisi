@echo off
setlocal
chcp 65001 > nul
title Sahte Hesap Avcısı - Otomatik Tarama Kurulumu
cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0otomatik_tarama_kur.ps1"
set "EXIT_CODE=%errorlevel%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo [HATA] Otomatik tarama kurulamadı (Çıkış kodu: %EXIT_CODE%).
    echo Gerekirse bu dosyaya sağ tıklayıp "Yönetici olarak çalıştır" seçeneğini deneyin.
)
pause
exit /b %EXIT_CODE%
