@echo off
setlocal
chcp 65001 > nul
title Sahte Hesap Avcısı - Otomatik Kurulum
cd /d "%~dp0"

set "NO_PAUSE=0"
if /i "%~1"=="--no-pause" set "NO_PAUSE=1"

echo ============================================================
echo   SAHTE HESAP AVCISI - OTOMATİK KURULUM ARACI
echo ============================================================
echo.

set "PY_CMD="
python -c "import sys" > nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=python"
) else (
    py -3 -c "import sys" > nul 2>&1
    if not errorlevel 1 (
        set "PY_CMD=py -3"
    )
)

if "%PY_CMD%"=="" (
    echo [HATA] Bilgisayarınızda Python kurulu değil!
    echo Lütfen https://www.python.org/ adresinden Python indirip kurun.
    echo (Kurulum yaparken 'Add Python to PATH' kutusunu işaretlemeyi unutmayın!)
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Python sanal ortamı (.venv) oluşturuluyor...
    %PY_CMD% -m venv ".venv"
    if errorlevel 1 (
        echo [HATA] Sanal ortam (.venv) oluşturulamadı!
        pause
        exit /b 1
    )
) else (
    echo [1/3] Mevcut Python sanal ortamı (.venv) kullanılıyor...
)

echo [2/3] Gerekli güvenlik ve tarama kütüphaneleri kuruluyor...
".venv\Scripts\python.exe" -m pip install -r "requirements.txt"
if errorlevel 1 (
    echo [HATA] Bağımlılıklar kurulamadı! İnternet bağlantınızı kontrol edin.
    pause
    exit /b 1
)

echo.
echo [3/3] Kurulum başarıyla tamamlandı!
echo.
echo Artık 'baslat.bat' dosyasına çift tıklayarak aracı kullanabilirsiniz.
echo ============================================================
if "%NO_PAUSE%"=="0" pause
exit /b 0
