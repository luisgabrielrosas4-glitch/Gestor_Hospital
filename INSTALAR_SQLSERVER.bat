@echo off
setlocal
cd /d "%~dp0"
title Instalar SQL Server para MedAgenda
set "FALLO="

echo Este asistente instala lo que falte para MedAgenda:
echo   1. Microsoft ODBC Driver 18 for SQL Server
echo   2. Microsoft SQL Server 2022 Express
echo Windows puede pedir permiso de administrador. SQL Server tarda varios minutos.
echo.

where winget >nul 2>nul || goto sin_winget

echo [1/2] ODBC Driver for SQL Server
reg query "HKLM\SOFTWARE\ODBC\ODBCINST.INI\ODBC Driver 18 for SQL Server" >nul 2>nul
if not errorlevel 1 goto odbc_listo
reg query "HKLM\SOFTWARE\ODBC\ODBCINST.INI\ODBC Driver 17 for SQL Server" >nul 2>nul
if not errorlevel 1 goto odbc_listo
winget install -e --id Microsoft.msodbcsql.18 --accept-package-agreements --accept-source-agreements
if errorlevel 1 set "FALLO=1"
goto sqlserver
:odbc_listo
echo     Ya esta instalado.

:sqlserver
echo.
echo [2/2] SQL Server
reg query "HKLM\SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL" >nul 2>nul
if not errorlevel 1 goto sql_listo
winget install -e --id Microsoft.SQLServer.2022.Express --accept-package-agreements --accept-source-agreements
if errorlevel 1 set "FALLO=1"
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
echo Despues abre INICIAR.bat.
if /i not "%~1"=="/desde-iniciar" pause
exit /b 1
