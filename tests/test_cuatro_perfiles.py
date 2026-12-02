"""El perfil retirado no vuelve a aparecer en bases nuevas ni existentes."""
import tempfile
import unittest
from pathlib import Path
from datetime import timedelta

from src import basedatos
from src.autenticacion import AutenticacionService, SinSesion
from src.mvp import ReglaNegocioError
from src.operaciones_extra import HospitalService
from tests.apoyo import base_de_prueba

DATA = Path(__file__).resolve().parents[1] / 'data' / 'citas_ficticias.json'


class CuatroPerfilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = base_de_prueba()
        self.svc = HospitalService(self.db, DATA)
        self.auth = AutenticacionService(self.db)

    def test_solo_cuatro_perfiles_al_instalar(self):
        self.assertEqual({u['rol'] for u in self.auth.usuarios()},
                         {'administrador','doctor','paciente','recepcion'})
        self.assertEqual(len(self.auth.usuarios()), 6)
        with self.assertRaises(SinSesion):
            self.auth.login('consulta','Demo2026!')

    def test_no_se_puede_crear_perfil_eliminado(self):
        with self.assertRaisesRegex(ReglaNegocioError, 'Rol no válido'):
            self.auth.crear_usuario('consulta','Personal antiguo','personal_autorizado','Demo2026!')
        admin = next(u for u in self.auth.usuarios() if u['usuario']=='admin')
        with self.assertRaisesRegex(ReglaNegocioError,'Rol no válido'):
            self.auth.actualizar_usuario(admin['id'],'admin','Administrador','personal_autorizado')

    def test_base_rechaza_perfil_retirado(self):
        # Además de la validación en Python, el CHECK de SQL Server lo impide.
        with self.svc._conexion() as con:
            with self.assertRaises(basedatos.ErrorIntegridad):
                con.execute('''INSERT INTO usuarios(usuario,nombre,rol,salt,password_hash)
                    VALUES (?,?,?,?,?)''', ('consulta','Personal autorizado','personal_autorizado',b'1',b'2'))
        self.assertEqual(len(self.auth.usuarios()),6)

if __name__=='__main__': unittest.main()
