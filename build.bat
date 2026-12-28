@echo off
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
if not exist icon.ico (echo icon.ico introuvable : decompressez tout le zip. & goto :err)
%PY% -m venv .venv || goto :err
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt pyinstaller || goto :err
if exist build rmdir /s /q build
if exist XLink.spec del XLink.spec
pyinstaller --noconfirm --clean --onefile --noconsole --collect-all customtkinter --collect-all tkinterdnd2 --hidden-import pystray._win32 --hidden-import PIL._tkinter_finder --name XLink --icon "%~dp0icon.ico" --add-data "logo.png;." --add-data "icon.ico;." xlink.py || goto :err
ie4uinit.exe -show >nul 2>nul
call :sign dist\XLink.exe || goto :err

set "ISCC="
for %%P in (
  "%ProgramFiles%\Inno Setup 7\ISCC.exe"
  "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe"
  "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe"
  "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
  "%ProgramFiles%\Inno Setup 6\ISCC.exe"
  "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
) do if exist %%P set "ISCC=%%~P"
echo.
echo Application : dist\XLink.exe
if not defined ISCC goto :noinno
"%ISCC%" installer.iss || goto :err
call :sign dist\XLink-Setup.exe || goto :err
echo.
echo Termine. Installateur : dist\XLink-Setup.exe
pause
exit /b 0
:noinno
echo.
echo Pour creer l'installateur : installez Inno Setup (https://jrsoftware.org/isdl.php)
echo puis relancez build.bat.
pause
exit /b 0
:err
echo.
echo Echec. Fermez XLink, verifiez Python 3.10+ et votre connexion Internet.
pause
exit /b 1

rem Signature facultative : definissez SIGN_PFX (chemin du certificat) et SIGN_PASSWORD
:sign
if not defined SIGN_PFX exit /b 0
set "SIGNTOOL="
for /f "delims=" %%S in ('dir /b /s "%ProgramFiles(x86)%\Windows Kits\10\bin\signtool.exe" 2^>nul ^| findstr /i "x64"') do set "SIGNTOOL=%%S"
if not defined SIGNTOOL (echo signtool introuvable : installez le SDK Windows. & exit /b 1)
"%SIGNTOOL%" sign /f "%SIGN_PFX%" /p "%SIGN_PASSWORD%" /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 "%~1"
exit /b %errorlevel%
