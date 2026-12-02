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


class ErrorIntegridad(Exception):
    """Violación de clave primaria, única, foránea o CHECK en SQL Server."""


def cadena_conexion(valor: str | None = None) -> str:
    """Cadena ODBC: argumento, variable de entorno o ``sqlserver/conexion.txt``."""
    backend = os.environ.get('HOSPITAL_DB_BACKEND', '').strip().lower()
    if backend and backend != 'sqlserver':
        raise RuntimeError('La aplicación ya solo funciona con SQL Server. Quita HOSPITAL_DB_BACKEND '
                           'o migra los datos con python -m sqlserver.migrar_desde_sqlite')
    if valor:
        return str(valor).strip()
    texto = os.environ.get(VARIABLE_CONEXION, '').strip()
    if not texto and ARCHIVO_CONEXION.is_file():
        lineas = [l.strip() for l in ARCHIVO_CONEXION.read_text(encoding='utf-8').splitlines()]
        texto = next((l for l in lineas if l and not l.startswith('#')), '')
    if not texto:
        raise RuntimeError(f'Falta la conexión a SQL Server: define {VARIABLE_CONEXION} '
                           'o crea sqlserver/conexion.txt (ver sqlserver/INSTRUCCIONES.md)')
    return texto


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
    try:
        import pyodbc
    except ImportError as exc:
        raise RuntimeError('Instala pyodbc (pip install -r requirements.txt) y '
                           'Microsoft ODBC Driver 18 for SQL Server') from exc
    raw = pyodbc.connect(cadena_conexion(cadena), autocommit=True, timeout=10)
    # Cualquier error dentro de una transacción la revierte completa.
    raw.execute('SET XACT_ABORT ON')
    return Conexion(raw)


def lotes_esquema(texto: str | None = None):
    """Divide schema.sql en lotes separados por líneas GO."""
    texto = ESQUEMA.read_text(encoding='utf-8') if texto is None else texto
    return [lote for lote in re.split(r'^\s*GO\s*$', texto, flags=re.M | re.I) if lote.strip()]


def preparar_esquema(cadena: str | None = None):
    """Crea las tablas que falten sin borrar tablas ni registros."""
    with conectar(cadena) as con:
        for lote in lotes_esquema():
            con.raw.execute(lote)
