@echo off
setlocal
chcp 65001 > nul
title Sahte Hesap Avcısı - Bildirim Testi
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"

if exist ".venv\Scripts\python.exe" goto :run_venv

python -c "import sys" > nul 2>&1
if not errorlevel 1 goto :run_python

py -3 -c "import sys" > nul 2>&1
if not errorlevel 1 goto :run_py3

echo [HATA] Python (.venv) bulunamadı! Lütfen önce kurulum.bat dosyasını çalıştırın.
pause
exit /b 1

:run_venv
".venv\Scripts\python.exe" "%~dp0run_scanner.py" --test-bildirim
set "EXIT_CODE=%errorlevel%"
goto :done

:run_python
python "%~dp0run_scanner.py" --test-bildirim
set "EXIT_CODE=%errorlevel%"
goto :done

:run_py3
py -3 "%~dp0run_scanner.py" --test-bildirim
set "EXIT_CODE=%errorlevel%"
goto :done

:done
if "%EXIT_CODE%"=="0" (
    echo [OK] Test bildirimi gönderildi.
) else (
    echo [HATA] Test bildirimi gönderilemedi (Çıkış kodu: %EXIT_CODE%).
)
pause
exit /b %EXIT_CODE%
