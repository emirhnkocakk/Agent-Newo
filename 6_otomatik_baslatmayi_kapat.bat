@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "Remove-Item -ErrorAction SilentlyContinue (Join-Path ([Environment]::GetFolderPath('Startup')) 'OyunHaberAjani.lnk'); Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*.exe' -and $_.CommandLine -like '*ajan.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
echo Otomatik baslatma kapatildi ve calisan ajan durduruldu.
pause
