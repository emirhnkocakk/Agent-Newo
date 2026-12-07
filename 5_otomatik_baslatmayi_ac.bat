@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "AJAN_VBS=%~dp0arka_planda_baslat.vbs"
set "AJAN_KLASOR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$k=[Environment]::GetFolderPath('Startup'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $k 'OyunHaberAjani.lnk')); $s.TargetPath='wscript.exe'; $s.Arguments=[char]34+$env:AJAN_VBS+[char]34; $s.WorkingDirectory=$env:AJAN_KLASOR; $s.Save()"
if errorlevel 1 (
  echo [HATA] Baslangic kisayolu olusturulamadi.
  pause
  exit /b 1
)
echo Ajan artik bilgisayar her acildiginda arka planda (pencere olmadan) baslayacak.
echo Simdi de baslatiliyor...
wscript.exe "%AJAN_VBS%"
echo.
echo Calistigini gormek icin gunluk\ajan.log dosyasina bakin.
pause
