"""Detección automática de SQL Server y creación de la base al iniciar."""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from src import basedatos
from src.basedatos import conexion, deteccion

DRIVER18 = 'ODBC Driver 18 for SQL Server'


class _ErrorOdbc(Exception):
    pass


class _ConexionFalsa:
    def __init__(self, cadena, registro):
        self.cadena = cadena
        self.registro = registro
        self.cerrada = False

    def execute(self, sql, *params):
        self.registro.append((self.cadena, sql, params))

    def close(self):
        self.cerrada = True


def pyodbc_falso(drivers=(DRIVER18,), disponibles=()):
    """Módulo pyodbc mínimo: solo responden los servidores en ``disponibles``."""
    registro, conexiones = [], []
    modulo = types.ModuleType('pyodbc')
    modulo.Error = _ErrorOdbc
    modulo.drivers = lambda: list(drivers)

    def connect(cadena, autocommit=False, timeout=0):
        servidor = cadena.split('SERVER=', 1)[1].split(';', 1)[0]
        if servidor not in disponibles:
            raise _ErrorOdbc(f'No se pudo conectar a {servidor}')
        con = _ConexionFalsa(cadena, registro)
        conexiones.append(con)
        return con

    modulo.connect = connect
    modulo.registro = registro
    modulo.conexiones = conexiones
    return modulo


class DeteccionTests(unittest.TestCase):
    def setUp(self):
        deteccion._servidor_detectado = None
        self.addCleanup(setattr, deteccion, '_servidor_detectado', None)

    def detectar(self, modulo, servidores, base='GestorHospital'):
        with patch.dict(sys.modules, {'pyodbc': modulo}), \
             patch.object(deteccion, 'servidores_locales', return_value=list(servidores)):
            return deteccion.detectar_conexion(base)

    def test_usa_la_primera_instancia_que_responde_y_crea_la_base(self):
        modulo = pyodbc_falso(disponibles=('localhost',))
        cadena = self.detectar(modulo, ['localhost\\SQLEXPRESS', 'localhost'])
        self.assertEqual(cadena, basedatos.cadena_para(DRIVER18, 'localhost', 'GestorHospital'))
        self.assertIn('Trusted_Connection=yes', cadena)
        creaciones = [r for r in modulo.registro if 'CREATE DATABASE' in r[1]]
        self.assertEqual(len(creaciones), 1)
        self.assertIn('DATABASE=master', creaciones[0][0])
        self.assertEqual(creaciones[0][2], ('GestorHospital',))
        self.assertTrue(all(c.cerrada for c in modulo.conexiones))

    def test_recuerda_la_instancia_para_otra_base(self):
        modulo = pyodbc_falso(disponibles=('localhost\\SQLEXPRESS',))
        self.detectar(modulo, ['localhost\\SQLEXPRESS'])
        cadena = self.detectar(modulo, [], base='GestorHospital_Pruebas')
        self.assertIn('SERVER=localhost\\SQLEXPRESS;DATABASE=GestorHospital_Pruebas;', cadena)

    def test_usa_driver_17_si_no_hay_18(self):
        modulo = pyodbc_falso(drivers=('SQL Server', 'ODBC Driver 17 for SQL Server'),
                              disponibles=('localhost',))
        self.assertIn('DRIVER={ODBC Driver 17 for SQL Server}', self.detectar(modulo, ['localhost']))

    def test_sin_driver_odbc_pide_instalarlo(self):
        modulo = pyodbc_falso(drivers=('SQL Server',), disponibles=('localhost',))
        with self.assertRaisesRegex(basedatos.SinSqlServer, 'INSTALAR_SQLSERVER.bat'):
            self.detectar(modulo, ['localhost'])

    def test_sin_servidor_indica_que_se_probo(self):
        modulo = pyodbc_falso()
        with self.assertRaisesRegex(basedatos.SinSqlServer, r'localhost\\SQLEXPRESS, localhost'):
            self.detectar(modulo, ['localhost\\SQLEXPRESS', 'localhost'])

    def test_sin_pyodbc_es_falta_de_sql_server(self):
        with patch.dict(sys.modules, {'pyodbc': None}):
            with self.assertRaisesRegex(basedatos.SinSqlServer, 'pyodbc'):
                deteccion.detectar_conexion()

    def test_la_conexion_detectada_se_guarda_y_se_reutiliza(self):
        with tempfile.TemporaryDirectory() as tmp:
            archivo = Path(tmp) / 'conexion.txt'
            with patch.dict(os.environ, {}, clear=True), \
                 patch.object(deteccion, 'ARCHIVO_CONEXION', archivo), \
                 patch.object(deteccion, 'detectar_conexion', return_value='DRIVER={x};SERVER=y') as detectar:
                self.assertEqual(deteccion.cadena_conexion(), 'DRIVER={x};SERVER=y')
                self.assertEqual(deteccion.cadena_conexion(), 'DRIVER={x};SERVER=y')
            self.assertEqual(detectar.call_count, 1)
            self.assertTrue(archivo.read_text(encoding='utf-8').startswith('# '))

    def test_la_configuracion_explicita_no_detecta(self):
        with patch.dict(os.environ, {basedatos.VARIABLE_CONEXION: 'DRIVER={x};SERVER=z'}, clear=True), \
             patch.object(deteccion, 'detectar_conexion') as detectar:
            self.assertEqual(deteccion.cadena_conexion(), 'DRIVER={x};SERVER=z')
        detectar.assert_not_called()


class InstanciasTests(unittest.TestCase):
    def test_sin_registro_usa_ubicaciones_comunes(self):
        with patch.dict(sys.modules, {'winreg': None}):
            self.assertEqual(deteccion.servidores_locales(), list(deteccion.SERVIDORES_COMUNES))

    def test_instancias_del_registro_primero_y_sin_repetir(self):
        winreg = types.ModuleType('winreg')
        winreg.HKEY_LOCAL_MACHINE, winreg.KEY_READ = 1, 2
        winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY = 4, 8
        nombres = ['SQLEXPRESS', 'MSSQLSERVER', 'ESCUELA']

        class Clave:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def abrir(raiz, ruta, reservado, acceso):
            if acceso & winreg.KEY_WOW64_32KEY:
                raise OSError('sin vista de 32 bits')
            return Clave()

        def enumerar(clave, i):
            if i >= len(nombres):
                raise OSError('no hay más valores')
            return nombres[i], nombres[i], 1

        winreg.OpenKey, winreg.EnumValue = abrir, enumerar
        with patch.dict(sys.modules, {'winreg': winreg}):
            self.assertEqual(deteccion.servidores_locales(),
                             ['localhost\\SQLEXPRESS', 'localhost', 'localhost\\ESCUELA',
                              '(localdb)\\MSSQLLocalDB'])


class CadenasTests(unittest.TestCase):
    def test_cambiar_y_leer_la_base(self):
        cadena = 'DRIVER={ODBC Driver 18 for SQL Server};SERVER=x;DATABASE=GestorHospital;UID=a;'
        self.assertEqual(basedatos._base_de(cadena), 'GestorHospital')
        otra = basedatos._con_base(cadena, 'master')
        self.assertIn(';DATABASE=master;UID=a;', otra)
        self.assertEqual(basedatos._base_de('SERVER=x;Initial Catalog={Mi Base}'), 'Mi Base')
        self.assertIsNone(basedatos._base_de('SERVER=x'))
        self.assertEqual(basedatos._con_base('SERVER=x', 'master'), 'SERVER=x;DATABASE=master;')


class BaseInexistenteTests(unittest.TestCase):
    def test_preparar_esquema_crea_la_base_si_no_existe(self):
        class ConFalsa:
            def __init__(self):
                self.raw = types.SimpleNamespace(execute=lambda lote: None)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        error = Exception('Cannot open database "GestorHospital" requested by the login. (4060)')
        with patch.object(conexion, 'conectar', side_effect=[error, ConFalsa()]) as conectar, \
             patch.object(conexion, 'crear_base_si_falta') as crear:
            conexion.preparar_esquema('SERVER=x;DATABASE=GestorHospital')
        crear.assert_called_once_with('SERVER=x;DATABASE=GestorHospital')
        self.assertEqual(conectar.call_count, 2)

    def test_otros_errores_no_crean_la_base(self):
        with patch.object(conexion, 'conectar', side_effect=Exception('Login failed (18456)')), \
             patch.object(conexion, 'crear_base_si_falta') as crear:
            with self.assertRaisesRegex(Exception, '18456'):
                conexion.preparar_esquema('SERVER=x;DATABASE=GestorHospital')
        crear.assert_not_called()


if __name__ == '__main__':
    unittest.main()
