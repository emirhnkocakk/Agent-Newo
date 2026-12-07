@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Once Telegram'da kendi botunuza /start yazdiginizdan emin olun.
echo.
".venv\Scripts\python.exe" ajan.py telegram-kimlik
echo.
echo Yukaridaki TELEGRAM_CHAT_ID=... satirini .env dosyasina yapistirin.
pause
