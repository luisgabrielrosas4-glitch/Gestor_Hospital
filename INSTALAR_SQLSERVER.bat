@echo off
setlocal
cd /d "%~dp0"
title Instalar SQL Server para MedAgenda
set "FALLO="
set "D=%TEMP%\medagenda_sql"

echo Este asistente instala lo que falte para MedAgenda:
echo   1. Microsoft ODBC Driver 18 for SQL Server
echo   2. Microsoft SQL Server 2022 Express, instancia SQLEXPRESS
echo Windows pedira permiso de administrador. SQL Server tarda varios minutos.
echo.

where winget >nul 2>nul
if %errorlevel% neq 0 goto sin_winget

echo [1/2] ODBC Driver for SQL Server
reg query "HKLM\SOFTWARE\ODBC\ODBCINST.INI\ODBC Driver 18 for SQL Server" >nul 2>nul
if %errorlevel% equ 0 goto odbc_listo
reg query "HKLM\SOFTWARE\ODBC\ODBCINST.INI\ODBC Driver 17 for SQL Server" >nul 2>nul
if %errorlevel% equ 0 goto odbc_listo
winget install -e --id Microsoft.msodbcsql.18 --accept-package-agreements --accept-source-agreements
rem winget devuelve codigos negativos al fallar: comparar con 0, no con "errorlevel 1".
if %errorlevel% neq 0 set "FALLO=1"
goto sqlserver
:odbc_listo
echo     Ya esta instalado.

:sqlserver
echo.
echo [2/2] SQL Server
reg query "HKLM\SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL" >nul 2>nul
if %errorlevel% equ 0 goto sql_listo

rem El instalador en linea (SSEI) se detiene si el idioma de Windows y el
rem formato regional no coinciden (codigo 1009), aunque reciba /ENU. Por eso
rem solo se usa para descargar el paquete en ingles y despues se ejecuta su
rem SETUP.EXE con /ENU, que si instala la version en ingles en cualquier Windows.
if not exist "%D%" mkdir "%D%"
set "SSEI="
for %%f in ("%D%\*.exe") do set "SSEI=%%f"
if defined SSEI goto descargar_media
echo     Descargando el instalador de Microsoft...
winget download -e --id Microsoft.SQLServer.2022.Express -d "%D%" --accept-package-agreements --accept-source-agreements
for %%f in ("%D%\*.exe") do set "SSEI=%%f"
if not defined SSEI goto sql_fallo

:descargar_media
if exist "%D%\media\SQLEXPR_x64_ENU.exe" goto extraer
echo     Descargando SQL Server 2022 Express en ingles...
"%SSEI%" /ACTION=Download /MEDIAPATH="%D%\media" /MEDIATYPE=Core /LANGUAGE=en-US /QUIET
if not exist "%D%\media\SQLEXPR_x64_ENU.exe" goto sql_fallo

:extraer
echo     Preparando los archivos de instalacion...
if exist "%D%\setup" rmdir /s /q "%D%\setup"
"%D%\media\SQLEXPR_x64_ENU.exe" /q /x:"%D%\setup"
if not exist "%D%\setup\SETUP.EXE" goto sql_fallo

echo     Instalando. Acepta el permiso de administrador y espera a que termine...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$a = '/QS /ACTION=Install /ENU /IACCEPTSQLSERVERLICENSETERMS /FEATURES=SQLENGINE /INSTANCENAME=SQLEXPRESS /SQLSYSADMINACCOUNTS=\"%USERDOMAIN%\%USERNAME%\" /UPDATEENABLED=False /SUPPRESSPRIVACYSTATEMENTNOTICE'; try { $p = Start-Process -FilePath '%D%\setup\SETUP.EXE' -ArgumentList $a -Verb RunAs -Wait -PassThru; exit $p.ExitCode } catch { exit 1 }"
set "CODIGO=%errorlevel%"
rem 3010: instalado, Windows pide reiniciar mas tarde.
if "%CODIGO%"=="0" goto sql_instalado
if "%CODIGO%"=="3010" goto sql_instalado
echo     El instalador de SQL Server termino con el codigo %CODIGO%.
goto sql_fallo

:sql_instalado
reg query "HKLM\SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL" >nul 2>nul
if %errorlevel% neq 0 goto sql_fallo
echo     SQL Server instalado.
goto resultado

:sql_fallo
set "FALLO=1"
goto resultado

:sql_listo
echo     Ya hay una instancia de SQL Server instalada.

:resultado
echo.
if defined FALLO goto manual
echo Listo. MedAgenda detecta SQL Server y crea la base GestorHospital al iniciar.
if /i not "%~1"=="/desde-iniciar" (
    echo Ahora abre INICIAR.bat.
    pause
)
exit /b 0

:sin_winget
echo No se encontro winget, el instalador de paquetes de Windows.

:manual
echo.
echo No se pudo completar la instalacion automatica. Descarga e instala a mano:
echo   ODBC Driver 18: https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server
echo   SQL Server 2022 Express: https://www.microsoft.com/download/details.aspx?id=104781
echo   (en el instalador elige "Basica"; si pregunta por el idioma, acepta continuar en ingles)
echo Despues abre INICIAR.bat.
if /i not "%~1"=="/desde-iniciar" pause
exit /b 1
