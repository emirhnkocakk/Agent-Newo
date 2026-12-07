@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Oyun Haber Ajani
echo Ajan calisiyor. Bu pencere acik kaldikca calismaya devam eder.
echo Durdurmak icin pencereyi kapatin.
echo.
".venv\Scripts\python.exe" ajan.py calistir
pause
