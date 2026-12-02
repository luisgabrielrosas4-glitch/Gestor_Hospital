"""Copia verificable de una base SQLite anterior a SQL Server.

La aplicación ya solo usa SQL Server. Este script lee el archivo SQLite de
versiones anteriores (``data/hospital.sqlite3``), trabaja sobre una copia
temporal y nunca modifica ni borra el original.

Ejemplo (desde la raíz del proyecto, antes de iniciar la aplicación):
  python -m sqlserver.migrar_desde_sqlite --origen data/hospital.sqlite3
  python -m sqlserver.migrar_desde_sqlite --origen data/hospital.sqlite3 --verificar
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

from src import basedatos
from src.especialidades import ESPECIALIDADES_HOSPITAL, normalizar

# El orden respeta las claves foráneas.
TABLAS = (
    'doctores', 'pacientes', 'especialidades_hospital', 'doctor_especialidades',
    'citas', 'usuarios', 'ausencias', 'notificaciones', 'suspensiones_doctor',
)
# Tablas con IDENTITY en SQL Server: se conservan folios, claves de paciente y cuentas.
IDENTIDAD = {'pacientes', 'citas', 'usuarios', 'ausencias', 'notificaciones'}
COLUMNAS_FECHA = {'fecha'}
COLUMNAS_MARCA = {'creado_en'}
ROLES = ('administrador', 'doctor', 'paciente', 'recepcion')

# Estructura mínima de cada tabla en SQLite. Las bases de versiones anteriores
# pueden no tener algunas tablas o columnas; se completan solo en la copia.
TABLAS_SQLITE = {
    'doctores': 'id TEXT PRIMARY KEY, nombre TEXT NOT NULL, especialidad TEXT NOT NULL, '
                'activo INTEGER NOT NULL DEFAULT 1',
    'pacientes': "id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, telefono TEXT NOT NULL, "
                 "correo TEXT NOT NULL DEFAULT ''",
    'especialidades_hospital': 'nombre TEXT PRIMARY KEY',
    'doctor_especialidades': 'doctor_id TEXT NOT NULL, especialidad TEXT NOT NULL, '
                             'PRIMARY KEY(doctor_id, especialidad)',
    'citas': "id INTEGER PRIMARY KEY AUTOINCREMENT, doctor_id TEXT NOT NULL, paciente_id INTEGER NOT NULL, "
             "fecha TEXT NOT NULL, inicio INTEGER NOT NULL, duracion INTEGER NOT NULL, "
             "estado TEXT NOT NULL DEFAULT 'programada', cancelacion_motivo TEXT NOT NULL DEFAULT '', "
             "especialidad TEXT NOT NULL DEFAULT ''",
    'usuarios': 'id INTEGER PRIMARY KEY AUTOINCREMENT, usuario TEXT NOT NULL UNIQUE, nombre TEXT NOT NULL, '
                'rol TEXT NOT NULL, salt BLOB NOT NULL, password_hash BLOB NOT NULL, doctor_id TEXT, '
                'paciente_id INTEGER, activo INTEGER NOT NULL DEFAULT 1',
    'ausencias': 'id INTEGER PRIMARY KEY AUTOINCREMENT, doctor_id TEXT NOT NULL, fecha TEXT NOT NULL, '
                 'motivo TEXT NOT NULL, creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP',
    'notificaciones': 'id INTEGER PRIMARY KEY AUTOINCREMENT, paciente_id INTEGER NOT NULL, '
                      'cita_id INTEGER NOT NULL, tipo TEXT NOT NULL, mensaje TEXT NOT NULL, '
                      'creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, leida INTEGER NOT NULL DEFAULT 0',
    'suspensiones_doctor': 'doctor_id TEXT NOT NULL, usuario_id INTEGER NOT NULL, '
                           'PRIMARY KEY(doctor_id, usuario_id)',
}
COLUMNAS_AGREGADAS = {
    'doctores': [('activo', 'INTEGER NOT NULL DEFAULT 1')],
    'pacientes': [('correo', "TEXT NOT NULL DEFAULT ''")],
    'citas': [('cancelacion_motivo', "TEXT NOT NULL DEFAULT ''"), ('especialidad', "TEXT NOT NULL DEFAULT ''")],
}


def normalizar_valor(value):
    if value is None:
        return None
    if isinstance(value, (bytearray, memoryview)):
        return bytes(value)
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, date):
        return value.isoformat()
    return value


def columnas_sqlite(con, tabla):
    return [r[1] for r in con.execute(f'PRAGMA table_info("{tabla}")')]


def actualizar_copia(con):
    """Lleva una copia SQLite de cualquier versión anterior al esquema actual."""
    existentes = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for tabla in TABLAS:
        if tabla not in existentes:
            con.execute(f'CREATE TABLE "{tabla}" ({TABLAS_SQLITE[tabla]})')
    for tabla, columnas in COLUMNAS_AGREGADAS.items():
        actuales = set(columnas_sqlite(con, tabla))
        for nombre, definicion in columnas:
            if nombre not in actuales:
                con.execute(f'ALTER TABLE "{tabla}" ADD COLUMN {nombre} {definicion}')
    # La especialidad de la consulta pertenece a la cita.
    con.execute('''UPDATE citas SET especialidad=COALESCE(
        (SELECT d.especialidad FROM doctores d WHERE d.id=citas.doctor_id),'') WHERE especialidad=''
    ''')
    # Retirar cuentas de perfiles discontinuados (por ejemplo, personal_autorizado).
    marcas = ','.join('?' for _ in ROLES)
    con.execute(f'DELETE FROM usuarios WHERE rol NOT IN ({marcas})', ROLES)
    con.executemany('INSERT OR IGNORE INTO especialidades_hospital(nombre) VALUES (?)',
                    [(e,) for e in ESPECIALIDADES_HOSPITAL])
    for doctor_id, especialidad in con.execute('SELECT id,especialidad FROM doctores').fetchall():
        con.execute('INSERT OR IGNORE INTO doctor_especialidades(doctor_id,especialidad) VALUES (?,?)',
                    (doctor_id, normalizar(especialidad) or especialidad))
    con.commit()


def filas_sqlite(con, tabla, columnas):
    sel = ','.join('"' + c + '"' for c in columnas)
    rows = con.execute(f'SELECT {sel} FROM "{tabla}"').fetchall()
    return sorted((tuple(normalizar_valor(v) for v in row) for row in rows), key=repr)


def filas_servidor(con, tabla, columnas):
    sel = ','.join('[' + c + ']' for c in columnas)
    rows = con.execute(f'SELECT {sel} FROM dbo.[{tabla}]').fetchall()
    return sorted((tuple(normalizar_valor(row[c]) for c in columnas) for row in rows), key=repr)


def a_servidor(tabla, columnas, fila):
    """Convierte fechas de texto a DATE y DATETIME2 antes de insertarlas."""
    valores = []
    for columna, valor in zip(columnas, fila):
        try:
            if valor is not None and columna in COLUMNAS_FECHA:
                valor = date.fromisoformat(valor)
            elif valor is not None and columna in COLUMNAS_MARCA:
                valor = datetime.fromisoformat(valor)
        except (TypeError, ValueError) as exc:
            raise RuntimeError(f'Valor de fecha inválido en {tabla}.{columna}: {valor!r}') from exc
        valores.append(valor)
    return tuple(valores)


def inspeccionar(origen, con):
    """Compara el contenido completo de cada tabla, no solo la cantidad de filas."""
    fuente = sqlite3.connect(origen)
    try:
        resumen = {}
        for tabla in TABLAS:
            columnas = columnas_sqlite(fuente, tabla)
            esperado = filas_sqlite(fuente, tabla, columnas)
            obtenido = filas_servidor(con, tabla, columnas)
            if esperado != obtenido:
                raise RuntimeError(f'No coinciden los registros de {tabla} '
                                   f'(SQLite {len(esperado)}, SQL Server {len(obtenido)})')
            resumen[tabla] = len(esperado)
        return resumen
    finally:
        fuente.close()


def copiar(origen, con):
    # Solo hacia tablas vacías: nunca sobrescribir datos existentes.
    for tabla in TABLAS:
        if con.execute(f'SELECT COUNT(*) FROM dbo.[{tabla}]').fetchone()[0]:
            raise RuntimeError(f'La base destino ya tiene datos en {tabla}; se canceló sin sobrescribir. '
                               'Migra antes de iniciar la aplicación o usa una base vacía.')
    fuente = sqlite3.connect(origen)
    try:
        with con.transaccion():
            for tabla in TABLAS:
                columnas = columnas_sqlite(fuente, tabla)
                registros = filas_sqlite(fuente, tabla, columnas)
                if not registros:
                    continue
                lista = ','.join('[' + c + ']' for c in columnas)
                marcas = ','.join('?' for _ in columnas)
                sql = f'INSERT INTO dbo.[{tabla}] ({lista}) VALUES ({marcas})'
                if tabla in IDENTIDAD:
                    con.execute(f'SET IDENTITY_INSERT dbo.[{tabla}] ON')
                try:
                    for fila in registros:
                        con.execute(sql, a_servidor(tabla, columnas, fila))
                finally:
                    if tabla in IDENTIDAD:
                        con.execute(f'SET IDENTITY_INSERT dbo.[{tabla}] OFF')
            # Dentro de la misma transacción: no confirmar si falta un registro.
            inspeccionar(origen, con)
    finally:
        fuente.close()


def generar_copia(origen, destino):
    # backup() crea una copia consistente aunque el archivo esté en uso.
    fuente = sqlite3.connect(origen)
    try:
        with sqlite3.connect(destino) as replica:
            fuente.backup(replica)
        replica.close()
    finally:
        fuente.close()


def migrar(origen, cadena=None, solo_verificar=False):
    """Migra (o solo verifica) ``origen`` hacia la base SQL Server indicada."""
    origen = Path(origen)
    if not origen.is_file():
        raise FileNotFoundError(f'No existe la base SQLite {origen}')
    with tempfile.TemporaryDirectory(prefix='hospital_copia_') as directorio:
        copia = Path(directorio) / 'hospital.sqlite3'
        generar_copia(origen, copia)
        con = sqlite3.connect(copia)
        try:
            actualizar_copia(con)
        finally:
            con.close()
        basedatos.preparar_esquema(cadena)
        with basedatos.conectar(cadena) as servidor:
            if not solo_verificar:
                copiar(copia, servidor)
            # Releer desde el servidor después del COMMIT.
            return inspeccionar(copia, servidor)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--origen', type=Path, default=Path('data/hospital.sqlite3'))
    parser.add_argument('--verificar', action='store_true', help='Solo comparar todos los registros; no insertar')
    args = parser.parse_args(argv)
    if not args.origen.is_file():
        parser.error(f'La base SQLite {args.origen} no existe')
    try:
        resultado = migrar(args.origen, solo_verificar=args.verificar)
    except RuntimeError as exc:
        print('ERROR:', exc, file=sys.stderr)
        return 1
    print('VERIFICACIÓN COMPLETA' if args.verificar else 'MIGRACIÓN VERIFICADA')
    for tabla, n in resultado.items():
        print(f'{tabla}: {n} registros')
    print('Origen intacto:', args.origen.resolve())
    print('Conserva el archivo SQLite como respaldo hasta probar la aplicación con SQL Server.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
