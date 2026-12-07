@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ================================================
echo   Oyun Haber Ajani - Kurulum
echo ================================================
where py >nul 2>nul
if errorlevel 1 (
  echo.
  echo [HATA] Python bulunamadi.
  echo python.org adresinden Python 3.12 veya ustunu kurun.
  echo Kurulumda "Add python.exe to PATH" kutusunu isaretleyin.
  pause
  exit /b 1
)
if not exist ".venv" (
  echo Sanal ortam olusturuluyor...
  py -3 -m venv .venv
)
echo Gerekli paketler yukleniyor (birkac dakika surebilir)...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo [HATA] Paketler yuklenemedi. Internet baglantinizi kontrol edin.
  pause
  exit /b 1
)
if not exist ".env" copy ".env.ornek" ".env" >nul
echo.
echo Kurulum tamam! Simdi .env dosyasi Not Defteri ile acilacak.
echo KURULUM.md dosyasindaki adimlara gore doldurup kaydedin.
start notepad ".env"
pause
