@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ================================================
echo   Oyun Haber Ajani - EXE olusturucu
echo ================================================
echo Bu islem sadece BIR KEZ yapilir ve 3-5 dakika surer.
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo [HATA] Python bulunamadi. python.org adresinden kurun,
  echo kurulumda "Add python.exe to PATH" kutusunu isaretleyin.
  pause
  exit /b 1
)
if not exist ".venv" py -3 -m venv .venv
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto hata

set "ORTAK=--noconfirm --clean --onefile --collect-all trafilatura --collect-all justext --collect-all htmldate --collect-all courlan --collect-data docx --collect-data certifi --hidden-import lxml.etree --hidden-import lxml.html.clean"
".venv\Scripts\python.exe" -m PyInstaller %ORTAK% --icon simge\newo.ico --console --name OyunHaberAjani ajan.py
if errorlevel 1 goto hata
".venv\Scripts\python.exe" -m PyInstaller %ORTAK% --icon simge\newo.ico --noconsole --name OyunHaberAjani_arkaplan arkaplan.py
if errorlevel 1 goto hata

set "HEDEF=%~dp0OyunHaberAjani_EXE"
if not exist "%HEDEF%" mkdir "%HEDEF%"
copy /Y "dist\OyunHaberAjani.exe" "%HEDEF%\" >nul
copy /Y "dist\OyunHaberAjani_arkaplan.exe" "%HEDEF%\" >nul
if not exist "%HEDEF%\ayarlar.yaml" copy /Y "ayarlar.yaml" "%HEDEF%\" >nul
copy /Y ".env.ornek" "%HEDEF%\" >nul
copy /Y "KURULUM.md" "%HEDEF%\" >nul
if exist ".env" if not exist "%HEDEF%\.env" copy /Y ".env" "%HEDEF%\" >nul
rmdir /S /Q build >nul 2>nul
del /Q *.spec >nul 2>nul
echo.
echo ================================================
echo  TAMAM! EXE dosyalari su klasorde:
echo  %HEDEF%
echo.
echo  Bundan sonra sadece o klasoru kullanin:
echo  OyunHaberAjani.exe dosyasina cift tiklayin.
echo  (Klasoru istediginiz yere tasiyabilirsiniz.)
echo ================================================
explorer "%HEDEF%"
pause
exit /b 0

:hata
echo.
echo [HATA] EXE olusturulamadi. Penceredeki yaziyi Claude'a gonderin.
pause
exit /b 1
