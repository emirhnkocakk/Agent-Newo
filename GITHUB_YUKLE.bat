@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ================================================
echo   Newo - GitHub'a yukle / guncelle
echo ================================================
echo Sifreler (.env) ve EXE klasoru YUKLENMEZ.
echo.
where git >nul 2>nul
if errorlevel 1 (
  echo [HATA] Git bulunamadi. https://git-scm.com adresinden kurun.
  pause
  exit /b 1
)

if not exist ".git" git init -b main >nul

git config user.name >nul 2>nul || git config user.name "Newo"
git config user.email >nul 2>nul || git config user.email "newo@users.noreply.github.com"

git remote get-url origin >nul 2>nul
if errorlevel 1 (
  echo GitHub'da olusturdugunuz BOS deponun adresini yapistirin.
  echo Ornek: https://github.com/kullaniciadi/newo.git
  set /p REPO=Depo adresi:
  call git remote add origin %%REPO%%
)

git add -A

rem --- Guvenlik: .env dosyasi hicbir sekilde yuklenmesin ---
set "ENVDOSYASI="
for /f "delims=" %%f in ('git ls-files --cached -- "*.env"') do set "ENVDOSYASI=%%f"
if defined ENVDOSYASI (
  echo [HATA] Bir .env dosyasi yuklenmek uzereydi, islem durduruldu.
  echo Claude'a bu mesaji gonderin.
  pause
  exit /b 1
)

git diff --cached --quiet
if errorlevel 1 git commit -m "Newo guncelleme" >nul

echo.
echo GitHub'a gonderiliyor. Ilk seferde tarayicida GitHub girisi istenebilir.
git push -u origin main
if errorlevel 1 (
  echo.
  echo [HATA] Gonderilemedi. Depo adresini ve GitHub girisini kontrol edin.
  pause
  exit /b 1
)
echo.
echo TAMAM! Newo GitHub'a yuklendi.
pause
