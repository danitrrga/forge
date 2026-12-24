@echo off
rem Why each line is as it is: tests\test_launchers.py. Under 990 bytes: an older plasma.cmd that an update replaces reads on in this one.
setlocal
set NoDefaultCurrentDirectoryInExePath=1
call python -P -c "import sys, tarfile; tarfile.data_filter; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 goto py
python -P "%~dp0plasma" %*& call exit /b %%errorlevel%%
exit /b %errorlevel%
:py
call py -3 -P -c "import sys, tarfile; tarfile.data_filter; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 goto none
py -3 -P "%~dp0plasma" %*& call exit /b %%errorlevel%%
exit /b %errorlevel%
:none
echo plasma: neither python nor the py launcher runs Python 3.11.4 or newer; install it from https://www.python.org/downloads/ 1>&2
exit /b 1
