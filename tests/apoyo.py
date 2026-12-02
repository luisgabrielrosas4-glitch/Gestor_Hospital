"""Base de datos de pruebas en SQL Server.

Las pruebas que guardan datos necesitan una base de SQL Server dedicada a
pruebas, indicada en HOSPITAL_SQLSERVER_TEST_CONNECTION_STRING o en
sqlserver/conexion_pruebas.txt. Su nombre debe contener "prueba" o "test",
porque cada prueba borra y recrea todas las tablas. Sin esa configuración,
esas pruebas se omiten.
"""
import os
import unittest

from src import basedatos

VARIABLE = 'HOSPITAL_SQLSERVER_TEST_CONNECTION_STRING'
ARCHIVO = basedatos.ROOT / 'sqlserver' / 'conexion_pruebas.txt'
# Orden inverso a las claves foráneas.
TABLAS = ('notificaciones', 'suspensiones_doctor', 'ausencias', 'usuarios', 'citas',
          'doctor_especialidades', 'especialidades_hospital', 'pacientes', 'doctores')


def cadena_prueba():
    cadena = os.environ.get(VARIABLE, '').strip()
    if not cadena and ARCHIVO.is_file():
        lineas = [l.strip() for l in ARCHIVO.read_text(encoding='utf-8').splitlines()]
        cadena = next((l for l in lineas if l and not l.startswith('#')), '')
    if not cadena:
        raise unittest.SkipTest(f'Define {VARIABLE} o crea sqlserver/conexion_pruebas.txt')
    return cadena


def base_de_prueba():
    """Devuelve la cadena de conexión de la base de pruebas, sin tablas."""
    cadena = cadena_prueba()
    with basedatos.conectar(cadena) as con:
        nombre = str(con.execute('SELECT DB_NAME() AS nombre').fetchone()[0] or '')
        if 'prueba' not in nombre.lower() and 'test' not in nombre.lower():
            raise RuntimeError(f'La base "{nombre}" no parece de pruebas; las pruebas borran todas '
                               'sus tablas. Usa una base cuyo nombre contenga "prueba" o "test".')
        for tabla in TABLAS:
            con.execute(f'DROP TABLE IF EXISTS dbo.{tabla}')
    return cadena
