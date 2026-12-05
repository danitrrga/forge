@echo off
rem forge for cmd.exe and PowerShell: bin\forge through `python`, or else the `py` launcher. `python3` is not
rem looked for (a stock Windows has none, or the Store's stub), and each candidate is probed first, since the
rem Store's `python` stub is on PATH and runs nothing. `call`, so a `python.bat` shim returns here; no
rem parentheses around the run, where %errorlevel% would be read before it.
setlocal
call python -c "" >nul 2>nul
if errorlevel 1 goto py
call python "%~dp0forge" %*
exit /b %errorlevel%
:py
call py -3 -c "" >nul 2>nul
if errorlevel 1 goto none
call py -3 "%~dp0forge" %*
exit /b %errorlevel%
:none
echo forge: neither python nor the py launcher runs Python 3; install it from https://www.python.org/downloads/ 1>&2
exit /b 1
