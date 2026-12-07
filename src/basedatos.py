"""Acceso a Microsoft SQL Server 2019+ mediante pyodbc y ODBC Driver 18.

La aplicación usa exclusivamente SQL Server. SQLite solo se lee al migrar
datos antiguos con ``python -m sqlserver.migrar_desde_sqlite``.
"""
from __future__ import annotations

import os
import re
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VARIABLE_CONEXION = 'HOSPITAL_SQLSERVER_CONNECTION_STRING'
ARCHIVO_CONEXION = ROOT / 'sqlserver' / 'conexion.txt'
ESQUEMA = ROOT / 'sqlserver' / 'schema.sql'
# Recurso de sp_getapplock: las operaciones que validan y escriben citas se
# ejecutan una a la vez para que dos peticiones no reserven el mismo horario.
BLOQUEO_ESCRITURA = 'medagenda_escritura'
ESPERA_BLOQUEO_MS = 10000


BASE_PREDETERMINADA = 'GestorHospital'
DRIVERS_ODBC = ('ODBC Driver 18 for SQL Server', 'ODBC Driver 17 for SQL Server')
# Instancias que se prueban si el registro de Windows no lista ninguna.
SERVIDORES_COMUNES = ('localhost\\SQLEXPRESS', 'localhost', '(localdb)\\MSSQLLocalDB')
CLAVE_INSTANCIAS = r'SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL'
ESPERA_DETECCION_S = 5
# Error 4060 de SQL Server: la base indicada en la conexión no existe.
ERROR_BASE_INEXISTENTE = '(4060)'
_servidor_detectado: tuple[str, str] | None = None


class ErrorIntegridad(Exception):
    """Violación de clave primaria, única, foránea o CHECK en SQL Server."""


class SinSqlServer(RuntimeError):
    """En esta computadora falta SQL Server, el ODBC Driver o pyodbc."""


def _leer_cadena(archivo: Path) -> str:
    if not archivo.is_file():
        return ''
    lineas = [l.strip() for l in archivo.read_text(encoding='utf-8-sig').splitlines()]
    return next((l for l in lineas if l and not l.startswith('#')), '')


def cadena_conexion(valor: str | None = None) -> str:
    """Cadena ODBC: argumento, variable de entorno, ``sqlserver/conexion.txt``
    o, si no hay ninguna, la instancia local de SQL Server que se detecte."""
    backend = os.environ.get('HOSPITAL_DB_BACKEND', '').strip().lower()
    if backend and backend != 'sqlserver':
        raise RuntimeError('La aplicación ya solo funciona con SQL Server. Quita HOSPITAL_DB_BACKEND '
                           'o migra los datos con python -m sqlserver.migrar_desde_sqlite')
    if valor:
        return str(valor).strip()
    texto = os.environ.get(VARIABLE_CONEXION, '').strip() or _leer_cadena(ARCHIVO_CONEXION)
    if texto:
        return texto
    texto = detectar_conexion()
    _guardar_conexion(texto)
    return texto


def cadena_para(driver: str, servidor: str, base: str) -> str:
    """Cadena para una instancia local con el usuario de Windows."""
    return (f'DRIVER={{{driver}}};SERVER={servidor};DATABASE={base};'
            'Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes;')


def servidores_locales() -> list[str]:
    """Instancias de SQL Server instaladas según el registro de Windows,
    seguidas de las ubicaciones habituales, sin repetir."""
    candidatos = []
    try:
        import winreg
    except ImportError:
        winreg = None
    if winreg is not None:
        for vista in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                clave = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CLAVE_INSTANCIAS, 0,
                                       winreg.KEY_READ | vista)
            except OSError:
                continue
            with clave:
                i = 0
                while True:
                    try:
                        nombre = winreg.EnumValue(clave, i)[0]
                    except OSError:
                        break
                    candidatos.append('localhost' if nombre.upper() == 'MSSQLSERVER'
                                      else f'localhost\\{nombre}')
                    i += 1
    candidatos.extend(SERVIDORES_COMUNES)
    vistos, unicos = set(), []
    for servidor in candidatos:
        if servidor.lower() not in vistos:
            vistos.add(servidor.lower())
            unicos.append(servidor)
    return unicos


def _pyodbc():
    try:
        import pyodbc
    except ImportError as exc:
        raise SinSqlServer('Falta el paquete pyodbc. Abre INICIAR.bat (lo instala solo) '
                           'o ejecuta: python -m pip install -r requirements.txt') from exc
    return pyodbc


def _crear_base_si_falta(raw, base: str):
    raw.execute("DECLARE @n sysname = ?; IF DB_ID(@n) IS NULL BEGIN "
                "DECLARE @s nvarchar(400) = N'CREATE DATABASE ' + QUOTENAME(@n); EXEC(@s); END", base)


def detectar_conexion(base: str = BASE_PREDETERMINADA) -> str:
    """Busca una instancia local de SQL Server, crea ``base`` si no existe y
    devuelve la cadena de conexión. Falla con :class:`SinSqlServer`."""
    global _servidor_detectado
    pyodbc = _pyodbc()
    if _servidor_detectado is None:
        instalados = set(pyodbc.drivers())
        driver = next((d for d in DRIVERS_ODBC if d in instalados), None)
        if driver is None:
            raise SinSqlServer('Falta Microsoft ODBC Driver 18 for SQL Server. '
                               'Ejecuta INSTALAR_SQLSERVER.bat para instalarlo.')
        probados = []
        for servidor in servidores_locales():
            try:
                raw = pyodbc.connect(cadena_para(driver, servidor, 'master'), autocommit=True,
                                     timeout=ESPERA_DETECCION_S)
            except pyodbc.Error:
                probados.append(servidor)
                continue
            raw.close()
            _servidor_detectado = (driver, servidor)
            break
        else:
            raise SinSqlServer('No se encontró SQL Server en esta computadora (se probó: '
                               + ', '.join(probados) + '). Ejecuta INSTALAR_SQLSERVER.bat; si ya '
                               'está instalado, revisa que su servicio esté iniciado o indica la '
                               f'conexión en sqlserver/conexion.txt o en {VARIABLE_CONEXION}.')
    driver, servidor = _servidor_detectado
    raw = pyodbc.connect(cadena_para(driver, servidor, 'master'), autocommit=True,
                         timeout=ESPERA_DETECCION_S)
    try:
        _crear_base_si_falta(raw, base)
    finally:
        raw.close()
    return cadena_para(driver, servidor, base)


def _guardar_conexion(texto: str):
    """Guarda la conexión detectada para que el próximo inicio sea inmediato."""
    try:
        ARCHIVO_CONEXION.write_text('# Generado automáticamente al iniciar. Bórralo para volver a '
                                    'detectar SQL Server.\n' + texto + '\n', encoding='utf-8')
    except OSError:
        pass


def _con_base(cadena: str, base: str) -> str:
    """La misma cadena apuntando a otra base de datos."""
    if re.search(r'(?i)(^|;)\s*(DATABASE|Initial Catalog)\s*=', cadena):
        return re.sub(r'(?i)((?:^|;)\s*(?:DATABASE|Initial Catalog)\s*=)[^;]*', r'\g<1>' + base, cadena)
    return cadena.rstrip(';') + f';DATABASE={base};'


def _base_de(cadena: str) -> str | None:
    m = re.search(r'(?i)(?:^|;)\s*(?:DATABASE|Initial Catalog)\s*=\s*([^;]*)', cadena)
    nombre = m.group(1).strip().strip('{}[]') if m else ''
    return nombre or None


class Fila(dict):
    """Fila accesible como r['campo'], r[0] y dict(r)."""

    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def _valor(value):
    # Mantener el mismo formato de texto que usa la API y el navegador.
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (bytearray, memoryview)):
        return bytes(value)
    return value


class Resultado:
    """Resultado leído por completo al ejecutar.

    SQL Server no permite abrir otra consulta en la misma conexión mientras
    quedan filas pendientes, así que las filas se descargan de inmediato.
    """

    def __init__(self, cursor):
        self.rowcount = cursor.rowcount
        campos = [c[0] for c in cursor.description] if cursor.description else []
        self._filas = [Fila(zip(campos, map(_valor, fila))) for fila in cursor.fetchall()] if campos else []
        self._pos = 0

    def fetchone(self):
        if self._pos >= len(self._filas):
            return None
        self._pos += 1
        return self._filas[self._pos - 1]

    def fetchall(self):
        filas, self._pos = self._filas[self._pos:], len(self._filas)
        return filas

    def __iter__(self):
        return iter(self.fetchall())


class Conexion:
    def __init__(self, raw):
        self.raw = raw
        self._en_transaccion = False

    def execute(self, sql, params=()):
        cursor = self.raw.cursor()
        try:
            cursor.execute(sql, *tuple(params or ()))
            return Resultado(cursor)
        except Exception as exc:
            if _es_error_integridad(exc):
                raise ErrorIntegridad('Restricción de integridad en SQL Server') from exc
            raise
        finally:
            cursor.close()

    def executemany(self, sql, filas):
        for fila in filas:
            self.execute(sql, fila)

    def insertar(self, sql, params=()):
        """Ejecuta un INSERT con ``OUTPUT INSERTED.id`` y devuelve el id generado."""
        fila = self.execute(sql, params).fetchone()
        if fila is None:
            raise RuntimeError('El INSERT debe incluir OUTPUT INSERTED.id')
        return int(fila[0])

    @contextmanager
    def transaccion(self):
        """Transacción con bloqueo exclusivo de escritura (equivale a BEGIN IMMEDIATE)."""
        if self._en_transaccion:
            yield self
            return
        self.raw.autocommit = False
        self._en_transaccion = True
        try:
            cursor = self.raw.cursor()
            try:
                # Con autocommit desactivado el driver usa transacciones implícitas y
                # EXEC no abre una; sp_getapplock(@LockOwner='Transaction') la necesita.
                cursor.execute('IF @@TRANCOUNT = 0 BEGIN TRANSACTION; '
                               'DECLARE @r INT; EXEC @r = sp_getapplock @Resource=?, @LockMode=?, '
                               '@LockOwner=?, @LockTimeout=?; SELECT @r AS resultado;',
                               BLOQUEO_ESCRITURA, 'Exclusive', 'Transaction', ESPERA_BLOQUEO_MS)
                while cursor.description is None:
                    if not cursor.nextset():
                        break
                estado = cursor.fetchone()[0] if cursor.description else -999
            finally:
                cursor.close()
            if estado < 0:
                raise RuntimeError('La base de datos está ocupada; intenta de nuevo')
            yield self
            self.raw.commit()
        except BaseException:
            try:
                self.raw.rollback()
            except Exception:
                pass  # Con XACT_ABORT el servidor pudo revertir antes.
            raise
        finally:
            self._en_transaccion = False
            self.raw.autocommit = True

    def close(self):
        self.raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


def _es_error_integridad(exc):
    try:
        import pyodbc
    except ImportError:
        return False
    return isinstance(exc, pyodbc.IntegrityError)


def conectar(cadena: str | None = None) -> Conexion:
    pyodbc = _pyodbc()
    raw = pyodbc.connect(cadena_conexion(cadena), autocommit=True, timeout=10)
    # Cualquier error dentro de una transacción la revierte completa.
    raw.execute('SET XACT_ABORT ON')
    return Conexion(raw)


def lotes_esquema(texto: str | None = None):
    """Divide schema.sql en lotes separados por líneas GO."""
    texto = ESQUEMA.read_text(encoding='utf-8') if texto is None else texto
    return [lote for lote in re.split(r'^\s*GO\s*$', texto, flags=re.M | re.I) if lote.strip()]


def crear_base_si_falta(cadena: str | None = None):
    """Crea la base de datos de la cadena si todavía no existe en el servidor."""
    cadena = cadena_conexion(cadena)
    base = _base_de(cadena)
    if not base or base.lower() == 'master':
        return
    pyodbc = _pyodbc()
    raw = pyodbc.connect(_con_base(cadena, 'master'), autocommit=True, timeout=10)
    try:
        _crear_base_si_falta(raw, base)
    finally:
        raw.close()


def preparar_esquema(cadena: str | None = None):
    """Crea la base si falta y las tablas que falten, sin borrar tablas ni registros."""
    try:
        con = conectar(cadena)
    except Exception as exc:
        if ERROR_BASE_INEXISTENTE not in str(exc):
            raise
        crear_base_si_falta(cadena)
        con = conectar(cadena)
    with con:
        for lote in lotes_esquema():
            con.raw.execute(lote)
