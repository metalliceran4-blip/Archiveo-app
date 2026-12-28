@echo off
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY set "PY=python"
set ARCHIVEO_TEST_UI=1
%PY% -m unittest tests.test_interface_reelle -v
pause
