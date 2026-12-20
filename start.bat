@echo off
setlocal EnableExtensions
chcp 65001 >nul
set "LOG=%TEMP%\obezlichka_start.log"
>"%LOG%" echo [start] %DATE% %TIME%

rem Рабочая папка на рабочем столе: ОБЕЗЛИЧКА (внутри INPUT и OUTPUT)
set "DESKTOP=%USERPROFILE%\Desktop"
if exist "%USERPROFILE%\OneDrive\Desktop" set "DESKTOP=%USERPROFILE%\OneDrive\Desktop"
if exist "%USERPROFILE%\OneDrive\Рабочий стол" set "DESKTOP=%USERPROFILE%\OneDrive\Рабочий стол"
if exist "%USERPROFILE%\Рабочий стол" set "DESKTOP=%USERPROFILE%\Рабочий стол"
set "WORKDIR=%DESKTOP%\ОБЕЗЛИЧКА"
rem Окружение с зависимостями — отдельно, в скрытой AppData
if defined LOCALAPPDATA (set "VENVDIR=%LOCALAPPDATA%\ОБЕЗЛИЧКА\venv") else (set "VENVDIR=%USERPROFILE%\AppData\Local\ОБЕЗЛИЧКА\venv")
echo [paths] WORKDIR=%WORKDIR% >> "%LOG%"
echo [paths] VENVDIR=%VENVDIR% >> "%LOG%"

if /i "%CD%"=="%WORKDIR%" goto in_workdir
if not exist "%WORKDIR%" mkdir "%WORKDIR%"
rem снять hidden перед копированием: copy /y не перезаписывает скрытые файлы
for %%f in (rules.py anonymize.py exceptions.txt requirements.txt VERSION start.bat README.md REPORT.md) do attrib -h "%WORKDIR%\%%f" >nul 2>&1
for %%f in (rules.py anonymize.py exceptions.txt requirements.txt VERSION start.bat README.md REPORT.md) do (
    if exist "%~dp0%%f" copy /y "%~dp0%%f" "%WORKDIR%\" >nul
)
cd /d "%WORKDIR%"

:in_workdir
echo [step] cwd=%CD% >> "%LOG%"
rem Обновление из свежераспакованного архива в Загрузках (папка anonymizer), если файлы там новее
for %%d in ("%USERPROFILE%\Downloads\anonymizer*" "%USERPROFILE%\Загрузки\anonymizer*" "%USERPROFILE%\OneDrive\Downloads\anonymizer*" "%USERPROFILE%\OneDrive\Загрузки\anonymizer*") do (
    if exist "%%~d\anonymize.py" call :update_from "%%~d"
)
if exist "%USERPROFILE%\Downloads\anonymize.py" call :update_from "%USERPROFILE%\Downloads"
if exist "%USERPROFILE%\Загрузки\anonymize.py" call :update_from "%USERPROFILE%\Загрузки"
rem Прячем служебные файлы: на виду остаются INPUT, OUTPUT, start.bat, README.md, exceptions.txt
attrib +h "%WORKDIR%\rules.py" >nul 2>&1
attrib +h "%WORKDIR%\anonymize.py" >nul 2>&1
attrib +h "%WORKDIR%\requirements.txt" >nul 2>&1
attrib +h "%WORKDIR%\REPORT.md" >nul 2>&1
attrib +h "%WORKDIR%\VERSION" >nul 2>&1
for %%f in (start.bat README.md exceptions.txt) do attrib -h "%WORKDIR%\%%f" >nul 2>&1
echo Рабочая папка: %WORKDIR%
if exist "%WORKDIR%\VERSION" type "%WORKDIR%\VERSION"
echo Входные файлы: %WORKDIR%\INPUT, результат: %WORKDIR%\OUTPUT
echo.

call :find_python
if defined PY goto has_python
echo Python 3.12 не найден.
set "ANS="
set /p "ANS=Скачать и установить Python 3.12.10 с python.org (около 25 МБ)? [y/n]: "
if /i not "%ANS%"=="y" goto no_python
call :install_python
call :find_python
if defined PY goto has_python
echo Не удалось установить Python. Поставьте вручную: https://www.python.org/downloads/
pause
exit /b 1

:no_python
echo Установите Python 3.12 вручную: https://www.python.org/downloads/ (отметьте "Add python.exe to PATH")
pause
exit /b 1

:has_python
echo Python: %PY%
echo [step] python=%PY% >> "%LOG%"
if exist "%VENVDIR%\Scripts\python.exe" goto run
echo Первый запуск: создаю окружение и ставлю зависимости (нужен интернет, несколько минут)...
if not exist "%VENVDIR%" mkdir "%VENVDIR%"
%PY% -m venv "%VENVDIR%"
if errorlevel 1 goto venv_fail
"%VENVDIR%\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto venv_fail
goto run

:venv_fail
echo Ошибка установки зависимостей. Проверьте интернет и запустите снова.
pause
exit /b 1

:run
call :need_libreoffice
echo [step] run anonymize.py >> "%LOG%"
"%VENVDIR%\Scripts\python.exe" anonymize.py
echo.
echo Результат: %WORKDIR%\OUTPUT
pause
exit /b 0

:update_from
if /i "%~1"=="%WORKDIR%" exit /b 0
for %%f in (rules.py anonymize.py exceptions.txt requirements.txt VERSION) do (
    attrib -h "%WORKDIR%\%%f" >nul 2>&1
    if exist "%~1\%%f" copy /y "%~1\%%f" "%WORKDIR%\" >nul 2>&1
)
echo [step] update from %~1 >> "%LOG%"
exit /b 0

:find_python
set "PY="
where py >nul 2>&1 && py -3.12 -c "import sys" >nul 2>&1 && set "PY=py -3.12"
if defined PY exit /b 0
where python >nul 2>&1 && python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)" >nul 2>&1 && set "PY=python"
if defined PY exit /b 0
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PY exit /b 0
if exist "%ProgramFiles%\Python312\python.exe" set "PY=%ProgramFiles%\Python312\python.exe"
exit /b 0

:install_python
echo Скачиваю python-3.12.10-amd64.exe...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; try { Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile \"$env:TEMP\python-3.12.10-amd64.exe\" -UseBasicParsing } catch { exit 1 }"
if errorlevel 1 exit /b 1
echo Устанавливаю Python 3.12.10 (тихо, с добавлением в PATH)...
start /wait "" "%TEMP%\python-3.12.10-amd64.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0 Include_doc=0 Include_launcher=1
exit /b 0

:find_soffice
set "SOFFICE="
where soffice >nul 2>&1 && set "SOFFICE=soffice"
if defined SOFFICE exit /b 0
if exist "%ProgramFiles%\LibreOffice\program\soffice.exe" set "SOFFICE=%ProgramFiles%\LibreOffice\program\soffice.exe"
if defined SOFFICE exit /b 0
if exist "%ProgramFiles(x86)%\LibreOffice\program\soffice.exe" set "SOFFICE=%ProgramFiles(x86)%\LibreOffice\program\soffice.exe"
if defined SOFFICE exit /b 0
if exist "%LOCALAPPDATA%\Programs\LibreOffice\program\soffice.exe" set "SOFFICE=%LOCALAPPDATA%\Programs\LibreOffice\program\soffice.exe"
exit /b 0

:need_libreoffice
set "HAS_DOC="
for %%f in (INPUT\*.doc) do if /i "%%~xf"==".doc" set "HAS_DOC=1"
if not defined HAS_DOC exit /b 0
call :find_soffice
if defined SOFFICE exit /b 0
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Winword.exe" >nul 2>&1 && exit /b 0
reg query "HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Winword.exe" >nul 2>&1 && exit /b 0

echo.
echo Найден файл .doc в INPUT, а MS Word и LibreOffice не установлены.
set "ANS2="
set /p "ANS2=Скачать и установить LibreOffice (только Writer, около 350 МБ)? [y/n]: "
if /i not "%ANS2%"=="y" exit /b 0
echo Скачиваю LibreOffice 26.8.3...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; try { Invoke-WebRequest -Uri 'https://download.documentfoundation.org/libreoffice/stable/26.8.3/win/x86_64/LibreOffice_26.8.3_Win_x86-64.msi' -OutFile \"$env:TEMP\LibreOffice.msi\" -UseBasicParsing } catch { exit 1 }"
if errorlevel 1 goto dl_lo_fail
echo Устанавливаю LibreOffice (только Writer, без ярлыков и ассоциаций файлов)...
msiexec /i "%TEMP%\LibreOffice.msi" /qn /norestart ALLUSERS=2 MSIINSTALLPERUSER=1 REMOVE=gm_p_Calc,gm_p_Base,gm_p_Math,gm_p_Impress,gm_p_Draw,gm_o_Onlineupdate CREATEDESKTOPLINK=0 REGISTER_ALL_MSO_TYPES=0 ISCHECKFORPRODUCTUPDATES=0
if errorlevel 1 goto lo_fail
echo LibreOffice установлен.
exit /b 0

:dl_lo_fail
echo Ошибка скачивания LibreOffice. Файлы .doc придётся сохранить как .docx вручную.
exit /b 0

:lo_fail
echo Не удалось установить LibreOffice. Запустите start.bat от имени администратора
echo или сохраните файлы .doc как .docx вручную.
exit /b 0
