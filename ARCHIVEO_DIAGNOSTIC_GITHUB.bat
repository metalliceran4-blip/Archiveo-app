@echo off
setlocal enableextensions
cd /d "%~dp0"
title Archiveo - DIAGNOSTIC GITHUB
chcp 65001 >nul 2>nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python est absent : lancez d'abord ARCHIVEO_TOUT_AUTOMATIQUE.bat qui l'installe.
  pause
  exit /b 1
)
echo ============================================================
echo   ARCHIVEO : diagnostic GitHub (aucune modification)
echo ============================================================
%PY% "%~dp0outils\diagnostic_github.py"
echo.
echo Le rapport est dans Journal_Automatique\Diagnostic_GitHub.txt : joignez-le a votre message.
start "" notepad "%~dp0Journal_Automatique\Diagnostic_GitHub.txt" 2>nul
pause
exit /b 0
