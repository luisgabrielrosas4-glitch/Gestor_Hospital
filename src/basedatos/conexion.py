"""Cómo se habla con SQL Server: conexiones, consultas y transacciones.

Uso típico dentro de los servicios:

    with conectar(cadena) as con, con.transaccion():
        fila = con.execute('SELECT nombre FROM doctores WHERE id=?', ('MED001',)).fetchone()
        nuevo_id = con.insertar('INSERT INTO pacientes(nombre,telefono) '
                                'OUTPUT INSERTED.id VALUES (?,?)', ('Ana', ''))

Las filas se leen como diccionarios: fila['nombre'] (o fila[0]).
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from datetime import date, datetime

from .deteccion import ROOT, _base_de, _con_base, _crear_base_si_falta, _pyodbc, cadena_conexion

ESQUEMA = ROOT / 'sqlserver' / 'schema.sql'
# Recurso de sp_getapplock: las operaciones que validan y escriben citas se
# ejecutan una a la vez para que dos peticiones no reserven el mismo horario.
BLOQUEO_ESCRITURA = 'medagenda_escritura'
ESPERA_BLOQUEO_MS = 10000
# Error 4060 de SQL Server: la base indicada en la conexión no existe.
ERROR_BASE_INEXISTENTE = '(4060)'


class ErrorIntegridad(Exception):
    """Violación de clave primaria, única, foránea o CHECK en SQL Server."""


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
