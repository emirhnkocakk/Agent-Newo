@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===== 1/4 Kaynaklar =====
".venv\Scripts\python.exe" ajan.py test-kaynaklar
echo.
echo ===== 2/4 Claude (yapay zeka) =====
".venv\Scripts\python.exe" ajan.py test-yapay-zeka
echo.
echo ===== 3/4 Telegram =====
".venv\Scripts\python.exe" ajan.py test-telegram
echo.
echo ===== 4/4 E-posta =====
".venv\Scripts\python.exe" ajan.py test-eposta
echo.
echo Testler bitti. Bu penceredeki yaziyi kopyalayip Claude'a gonderebilirsiniz.
pause
