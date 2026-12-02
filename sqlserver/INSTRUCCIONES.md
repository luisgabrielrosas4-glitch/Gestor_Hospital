# Configuración de SQL Server

MedAgenda guarda toda la información en Microsoft SQL Server 2019 o posterior. Ya no usa SQLite: el archivo `data/hospital.sqlite3` de versiones anteriores solo se lee una vez para migrar sus datos.

## 1. Preparar SQL Server

1. Instala **SQL Server 2019+** (la edición Express gratuita es suficiente) o usa una instancia existente.
2. Instala **Microsoft ODBC Driver 18 for SQL Server**.
3. En SQL Server Management Studio (SSMS) crea dos bases vacías:

   ```sql
   CREATE DATABASE GestorHospital;
   CREATE DATABASE GestorHospital_Pruebas;
   ```

   La segunda es solo para las pruebas automatizadas, que borran y recrean sus tablas.

4. Desde la raíz del proyecto instala el controlador de Python:

   ```powershell
   python -m pip install -r requirements.txt
   ```

## 2. Indicar la conexión

Elige una de estas dos opciones. **No subas contraseñas a GitHub.**

**Opción A, archivo local** (recomendada para usar `INICIAR.bat`): copia `sqlserver/conexion.ejemplo.txt` como `sqlserver/conexion.txt` y deja una sola línea con tu cadena. El archivo está en `.gitignore`.

**Opción B, variable de entorno** (PowerShell, solo para esa terminal):

```powershell
$env:HOSPITAL_SQLSERVER_CONNECTION_STRING = "DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost\SQLEXPRESS;DATABASE=GestorHospital;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;"
```

La variable tiene prioridad sobre el archivo.

- `Trusted_Connection=yes` usa tu usuario de Windows. Para un usuario de SQL Server, cámbialo por `UID=...;PWD=...;`.
- `TrustServerCertificate=yes` es necesario en una instalación local, cuyo certificado es autofirmado. En un servidor remoto o de producción usa `TrustServerCertificate=no` y un certificado TLS válido.

## 3. Migrar datos de la versión SQLite (opcional)

Si tienes un `data/hospital.sqlite3` con información que quieras conservar, migra **antes de iniciar la aplicación por primera vez**, porque el migrador solo escribe en tablas vacías:

```powershell
python -m sqlserver.migrar_desde_sqlite --origen data/hospital.sqlite3
python -m sqlserver.migrar_desde_sqlite --origen data/hospital.sqlite3 --verificar
```

- Trabaja sobre una copia: el archivo original no se modifica ni se borra.
- Acepta bases de cualquier versión anterior: agrega columnas y tablas faltantes y retira las cuentas del perfil eliminado `personal_autorizado`.
- Conserva los folios de citas, las claves de paciente (`PAC-000001`), las cuentas y sus contraseñas.
- Compara el contenido completo de todas las tablas antes de confirmar. Si algo no coincide, no guarda nada.

Si no tienes datos previos, omite este paso: la aplicación crea las tablas y las cuentas de demostración al iniciar.

## 4. Iniciar

```powershell
python app.py
```

O doble clic en `INICIAR.bat`. Al iniciar se ejecuta `sqlserver/schema.sql`, que crea solo las tablas que falten y nunca borra datos. Si la conexión falla, la aplicación muestra el error y no abre el navegador.

## 5. Pruebas automatizadas

Indica la base de pruebas con `HOSPITAL_SQLSERVER_TEST_CONNECTION_STRING` o con el archivo `sqlserver/conexion_pruebas.txt` (mismo formato, con `DATABASE=GestorHospital_Pruebas`). Después:

```powershell
python -m unittest discover -s tests -v
```

Por seguridad, las pruebas se niegan a usar una base cuyo nombre no contenga `prueba` o `test`. Sin esa configuración, las pruebas que usan la base se omiten y solo se ejecutan las demás.

## Notas

- `schema.sql` contiene las tablas `doctores`, `pacientes`, `especialidades_hospital`, `doctor_especialidades`, `citas`, `usuarios`, `ausencias`, `notificaciones` y `suspensiones_doctor`. Las fechas usan `DATE` y las marcas de tiempo `DATETIME2` en UTC.
- Las operaciones que validan horarios y escriben se ejecutan en transacciones con un bloqueo de aplicación (`sp_getapplock`), así que dos personas no pueden reservar el mismo horario al mismo tiempo.
- El catálogo institucional está en `src/especialidades.py` y su copia en la tabla `especialidades_hospital`.
