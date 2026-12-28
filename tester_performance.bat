@echo off
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY set "PY=python"
set /p N=Nombre de documents fictifs (Entree = 10000) : 
if "%N%"=="" set "N=10000"
%PY% outils\benchmark.py %N%
pause
