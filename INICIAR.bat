@echo off
setlocal
cd /d "%~dp0"
title MedAgenda

rem Buscar Python 3
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto sin_python
%PY% --version >nul 2>nul || goto sin_python

rem Instalar pyodbc la primera vez
%PY% -c "import pyodbc" >nul 2>nul
if errorlevel 1 (
    echo Instalando pyodbc, el controlador de Python para SQL Server...
    %PY% -m pip install --disable-pip-version-check -r requirements.txt
    if errorlevel 1 goto error_pip
)

%PY% app.py
if errorlevel 3 if not errorlevel 4 goto ofrecer_instalacion
pause
exit /b

:ofrecer_instalacion
echo.
choice /c SN /m "Quieres instalar ahora SQL Server Express y el ODBC Driver 18"
if errorlevel 2 goto fin
call "%~dp0INSTALAR_SQLSERVER.bat" /desde-iniciar
if errorlevel 1 goto fin
echo.
echo Iniciando MedAgenda...
%PY% app.py
goto fin

:sin_python
echo No se encontro Python 3. Instala Python 3.10 o superior desde
echo https://www.python.org/downloads/ y marca "Add python.exe to PATH".
goto fin

:error_pip
echo No se pudo instalar pyodbc. Revisa tu conexion a internet y vuelve a abrir INICIAR.bat.

:fin
pause
