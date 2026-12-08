"""Migración de bases SQLite de versiones anteriores hacia SQL Server."""
import hashlib
import json
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from src.autenticacion import AutenticacionService, SinSesion
from src.autenticacion import _hash as hash_contrasena
from src.servicios import HospitalService
from sqlserver.migrar_desde_sqlite import migrar
from tests.apoyo import base_de_prueba

DATA = Path(__file__).resolve().parents[1] / 'data' / 'medicos_iniciales.json'


@contextmanager
def abrir(ruta):
    con = sqlite3.connect(ruta)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def crear_sqlite_antigua(ruta, fecha_futura, con_motivo=True):
    """Reproduce una base de la primera etapa: sin especialidades, ausencias ni
    estado pendiente_reagendar, y con el perfil retirado personal_autorizado."""
    motivo = ", cancelacion_motivo TEXT NOT NULL DEFAULT ''" if con_motivo else ''
    with abrir(ruta) as con:
        con.executescript(f'''
            CREATE TABLE doctores (id TEXT PRIMARY KEY, nombre TEXT NOT NULL, especialidad TEXT NOT NULL);
            CREATE TABLE pacientes (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, telefono TEXT NOT NULL);
            CREATE TABLE citas (id INTEGER PRIMARY KEY AUTOINCREMENT,
                doctor_id TEXT NOT NULL REFERENCES doctores(id),
                paciente_id INTEGER NOT NULL REFERENCES pacientes(id),
                fecha TEXT NOT NULL, inicio INTEGER NOT NULL, duracion INTEGER NOT NULL,
                estado TEXT NOT NULL DEFAULT 'programada' CHECK (estado IN ('programada','cancelada')){motivo});
            CREATE TABLE usuarios (id INTEGER PRIMARY KEY AUTOINCREMENT, usuario TEXT NOT NULL UNIQUE,
                nombre TEXT NOT NULL, rol TEXT NOT NULL CHECK (rol IN
                ('administrador','doctor','paciente','recepcion','personal_autorizado')),
                salt BLOB NOT NULL, password_hash BLOB NOT NULL, doctor_id TEXT REFERENCES doctores(id),
                paciente_id INTEGER REFERENCES pacientes(id), activo INTEGER NOT NULL DEFAULT 1);
        ''')
        for d in json.loads(DATA.read_text(encoding='utf-8'))['doctores']:
            con.execute('INSERT INTO doctores VALUES (?,?,?)', (d['id'], d['nombre'], d['especialidad']))
        con.execute("INSERT INTO pacientes(id,nombre,telefono) VALUES (1,'Paciente Demo','5500000000')")
        con.execute("INSERT INTO pacientes(id,nombre,telefono) VALUES (5,'Lucía Pérez','5511111111')")
        con.execute('INSERT INTO citas(id,doctor_id,paciente_id,fecha,inicio,duracion) VALUES (7,?,5,?,540,30)',
                    ('MED001', fecha_futura))
        con.execute("INSERT INTO citas(id,doctor_id,paciente_id,fecha,inicio,duracion,estado) "
                    "VALUES (8,'MED002',1,'2025-01-10',600,30,'cancelada')")
        cuentas = [('admin', 'Administración', 'administrador', None, None),
                   ('doctora', 'Dra. Ana López', 'doctor', 'MED001', None),
                   ('paciente', 'Paciente Demo', 'paciente', None, 1),
                   ('recepcion', 'Personal de recepción', 'recepcion', None, None),
                   ('consulta', 'Personal autorizado', 'personal_autorizado', None, None)]
        for usuario, nombre, rol, doctor_id, paciente_id in cuentas:
            salt = secrets.token_bytes(16)
            con.execute('INSERT INTO usuarios(usuario,nombre,rol,salt,password_hash,doctor_id,paciente_id) '
                        'VALUES (?,?,?,?,?,?,?)', (usuario, nombre, rol, salt,
                        hash_contrasena('Demo2026!', salt), doctor_id, paciente_id))


class MigracionSqliteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cadena = base_de_prueba()
        self.origen = Path(self.tmp.name) / 'hospital.sqlite3'
        self.futura = (HospitalService.hoy() + timedelta(days=4)).isoformat()

    def test_migra_base_antigua_conserva_folios_claves_y_contrasenas(self):
        crear_sqlite_antigua(self.origen, self.futura)
        antes = hashlib.sha256(self.origen.read_bytes()).hexdigest()
        resumen = migrar(self.origen, self.cadena)
        self.assertEqual(hashlib.sha256(self.origen.read_bytes()).hexdigest(), antes)
        self.assertEqual(resumen['citas'], 2)
        self.assertEqual(resumen['usuarios'], 4)
        self.assertEqual(resumen['especialidades_hospital'], 12)

        svc = HospitalService(self.cadena, DATA)
        auth = AutenticacionService(self.cadena)
        cita = svc.confirmacion(7)
        self.assertEqual((cita['paciente_id'], cita['fecha'], cita['estado']), (5, self.futura, 'programada'))
        with svc._conexion() as con:
            self.assertEqual(con.execute('SELECT especialidad FROM citas WHERE id=7').fetchone()[0],
                             'Medicina general')
        self.assertEqual(auth.login('admin', 'Demo2026!')['usuario']['rol'], 'administrador')
        with self.assertRaises(SinSesion):
            auth.login('consulta', 'Demo2026!')
        # Las cuentas médicas nuevas se agregan al iniciar, sin tocar las migradas.
        self.assertEqual({u['usuario'] for u in auth.usuarios()},
                         {'admin', 'doctora', 'paciente', 'recepcion', 'doctor_carlos', 'doctora_sofia'})
        # IDENTITY continúa después de los folios migrados.
        nuevo = svc.registrar_paciente('Paciente Nuevo', '5522222222')['paciente']
        self.assertEqual(nuevo['clave'], 'PAC-000006')
        otra = svc.agendar('MED003', self.futura, 600, 30, paciente_id=5, especialidad='Pediatría')
        self.assertEqual(otra['id'], 9)

    def test_cancelacion_por_baja_queda_pendiente_de_reagendar(self):
        crear_sqlite_antigua(self.origen, self.futura)
        with abrir(self.origen) as con:
            con.execute("UPDATE citas SET estado='cancelada', cancelacion_motivo='Baja del médico' WHERE id=7")
            con.execute('''CREATE TABLE notificaciones (id INTEGER PRIMARY KEY AUTOINCREMENT,
                paciente_id INTEGER NOT NULL, cita_id INTEGER NOT NULL, tipo TEXT NOT NULL,
                mensaje TEXT NOT NULL, creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                leida INTEGER NOT NULL DEFAULT 0)''')
            con.execute("INSERT INTO notificaciones(paciente_id,cita_id,tipo,mensaje) VALUES (5,7,'baja_medico','Aviso')")
        migrar(self.origen, self.cadena)
        svc = HospitalService(self.cadena, DATA)
        self.assertEqual(svc.confirmacion(7)['estado'], 'pendiente_reagendar')
        avisos = svc.notificaciones(5)
        self.assertEqual(avisos[0]['mensaje'], 'Aviso')
        self.assertRegex(avisos[0]['creado_en'], r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')
        # Inicializar de nuevo no cambia nada.
        self.assertEqual(HospitalService(self.cadena, DATA).confirmacion(7)['estado'], 'pendiente_reagendar')

    def test_base_sin_columna_de_motivo(self):
        crear_sqlite_antigua(self.origen, self.futura, con_motivo=False)
        self.assertEqual(migrar(self.origen, self.cadena)['citas'], 2)

    def test_no_sobrescribe_una_base_con_datos(self):
        crear_sqlite_antigua(self.origen, self.futura)
        HospitalService(self.cadena, DATA)
        with self.assertRaisesRegex(RuntimeError, 'ya tiene datos'):
            migrar(self.origen, self.cadena)

    def test_verificacion_detecta_diferencias(self):
        crear_sqlite_antigua(self.origen, self.futura)
        migrar(self.origen, self.cadena)
        svc = HospitalService(self.cadena, DATA)
        with svc._conexion() as con:
            con.execute("UPDATE pacientes SET telefono='0000000000' WHERE id=5")
        with self.assertRaisesRegex(RuntimeError, 'No coinciden los registros de pacientes'):
            migrar(self.origen, self.cadena, solo_verificar=True)


if __name__ == '__main__':
    unittest.main()
