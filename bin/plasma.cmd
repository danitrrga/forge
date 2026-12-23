@echo off
rem plasma for cmd.exe and PowerShell, typed by a person: bin\plasma through `python`, or else the `py` launcher.
rem `python3` is not looked for (a stock Windows has none, or the Store's stub), and each candidate is probed
rem first, since the Store's `python` stub is on PATH and runs nothing. NoDefaultCurrentDirectoryInExePath: a
rem bare name is looked up on PATH only, never in the working folder (a python.bat there would run).
rem The arguments pass through cmd.exe's own parsing once (no `call` on the run lines, which would parse them
rem twice and expand %VAR% in them): an argument holding `"` together with & | < > ^ can still be read by cmd as
rem a command. A program that passes arguments it did not write runs `python bin\plasma ...` instead.
rem No parentheses around a run line, where %errorlevel% would be read before it.
setlocal
set NoDefaultCurrentDirectoryInExePath=1
call python -P -c "import sys, tarfile; tarfile.data_filter; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 goto py
python -P "%~dp0plasma" %*
exit /b %errorlevel%
:py
call py -3 -P -c "import sys, tarfile; tarfile.data_filter; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 goto none
py -3 -P "%~dp0plasma" %*
exit /b %errorlevel%
:none
echo plasma: neither python nor the py launcher runs Python 3.11.4 or newer; install it from https://www.python.org/downloads/ 1>&2
exit /b 1
