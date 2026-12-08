"""Cuentas de usuario, inicio de sesión y permisos.

- Cada cuenta tiene un solo rol: administrador, doctor, paciente o recepcion.
- Una cuenta de doctor está ligada a un médico (doctor_id) y una de paciente a un
  paciente (paciente_id); así cada quien solo ve sus propias citas.
- Las contraseñas no se guardan: se guarda una sal aleatoria y el resultado de
  PBKDF2-HMAC-SHA256 (210 000 iteraciones).
- Las sesiones viven en memoria (se pierden al reiniciar el servidor) y duran 2 horas.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from dataclasses import asdict, dataclass

from . import basedatos
from . import validaciones as validar
from .errores import AccesoDenegado, ReglaNegocioError, SinSesion

ROLES = ('administrador', 'doctor', 'paciente', 'recepcion')
SESION_SEGUNDOS = 2 * 60 * 60
ITERACIONES = 210_000
CONTRASENA_DEMO = 'Demo2026!'


@dataclass(frozen=True)
class Usuario:
    """La cuenta que inició sesión, sin datos de contraseña."""
    id: int
    usuario: str
    nombre: str
    rol: str
    doctor_id: str | None
    paciente_id: int | None
    clave_paciente: str | None = None


def _hash(contrasena: str, sal: bytes) -> bytes:
    return hashlib.pbkdf2_hmac('sha256', contrasena.encode('utf-8'), sal, ITERACIONES)


def _usuario_de(fila) -> Usuario:
    pid = fila['paciente_id']
    return Usuario(fila['id'], fila['usuario'], fila['nombre'], fila['rol'], fila['doctor_id'], pid,
                   validar.clave_paciente(pid) if pid is not None else None)


class AutenticacionService:
    def __init__(self, cadena_conexion: str | None = None):
        self.cadena_conexion = basedatos.cadena_conexion(cadena_conexion)
        self._candado = threading.RLock()            # protege _sesiones entre hilos
        self._sesiones: dict[str, tuple[int, float]] = {}  # token -> (id de usuario, vence)
        self._crear_cuentas_demo()

    def _con(self):
        return basedatos.conectar(self.cadena_conexion)

    def _crear_cuentas_demo(self):
        """Cuentas de demostración, todas con la contraseña Demo2026!.

        Las cuatro primeras solo se crean si la tabla de usuarios está vacía. Las de
        doctor_carlos y doctora_sofia se agregan también a bases que ya tenían usuarios.
        No se cambia ninguna cuenta existente.
        """
        def insertar(con, login, nombre, rol, doctor_id=None, paciente_id=None):
            sal = secrets.token_bytes(16)
            con.execute('''INSERT INTO usuarios(usuario,nombre,rol,salt,password_hash,doctor_id,paciente_id)
                           VALUES (?,?,?,?,?,?,?)''',
                        (login, nombre, rol, sal, _hash(CONTRASENA_DEMO, sal), doctor_id, paciente_id))

        with self._con() as con, con.transaccion():
            if not con.execute('SELECT COUNT(*) FROM usuarios').fetchone()[0]:
                paciente_id = con.insertar('INSERT INTO pacientes(nombre,telefono) '
                                           'OUTPUT INSERTED.id VALUES (?,?)', ('Paciente Demo', '5500000000'))
                insertar(con, 'admin', 'Administración', 'administrador')
                insertar(con, 'doctora', 'Dra. Ana López', 'doctor', doctor_id='MED001')
                insertar(con, 'paciente', 'Paciente Demo', 'paciente', paciente_id=paciente_id)
                insertar(con, 'recepcion', 'Personal de recepción', 'recepcion')

            for login, doctor_id in (('doctor_carlos', 'MED002'), ('doctora_sofia', 'MED003')):
                if con.execute('SELECT 1 FROM usuarios WHERE usuario=?', (login,)).fetchone():
                    continue
                medico = con.execute('SELECT nombre FROM doctores WHERE id=?', (doctor_id,)).fetchone()
                if medico is not None:
                    insertar(con, login, medico['nombre'], 'doctor', doctor_id=doctor_id)

    # --- Sesiones -----------------------------------------------------------------------------

    def login(self, usuario: str | None, password: str, doctor_id: str | None = None):
        """Hay tres formas de entrar, siempre con contraseña:

        - usuario + contraseña (por ejemplo 'admin');
        - clave de paciente + contraseña (por ejemplo 'PAC-000001');
        - ID de médico + contraseña (por ejemplo 'MED001'), desde el botón "Doctor".
        """
        if not isinstance(password, str):
            raise SinSesion('Usuario o contraseña incorrectos')
        with self._con() as con:
            if doctor_id is not None:
                fila = self._cuenta_por_doctor(con, doctor_id)
            else:
                fila = self._cuenta_por_usuario_o_clave(con, usuario)
        # Mismo mensaje en todos los casos para no revelar qué cuentas existen.
        if (fila is None or fila['rol'] not in ROLES
                or not hmac.compare_digest(_hash(password, fila['salt']), fila['password_hash'])):
            raise SinSesion('Usuario o contraseña incorrectos')
        token = secrets.token_urlsafe(32)
        with self._candado:
            self._sesiones[token] = (fila['id'], time.monotonic() + SESION_SEGUNDOS)
        return {'ok': True, 'token': token, 'usuario': asdict(_usuario_de(fila))}

    @staticmethod
    def _cuenta_por_doctor(con, doctor_id):
        if not isinstance(doctor_id, str) or not doctor_id.strip():
            raise SinSesion('ID de médico o contraseña incorrectos')
        cuentas = con.execute('''SELECT u.* FROM usuarios u JOIN doctores d ON d.id=u.doctor_id
            WHERE u.rol='doctor' AND u.doctor_id=? AND u.activo=1 AND d.activo=1''',
                              (doctor_id.strip().upper(),)).fetchall()
        if len(cuentas) > 1:
            raise SinSesion('Este médico tiene varias cuentas: entra con tu usuario personal')
        return cuentas[0] if cuentas else None

    @staticmethod
    def _cuenta_por_usuario_o_clave(con, usuario):
        if not isinstance(usuario, str):
            raise SinSesion('Usuario o contraseña incorrectos')
        texto = usuario.strip().upper()
        if texto.startswith('PAC-') and texto[4:].isdigit():  # clave de paciente
            cuentas = con.execute('''SELECT * FROM usuarios WHERE rol='paciente'
                AND paciente_id=? AND activo=1''', (int(texto[4:]),)).fetchall()
            if len(cuentas) > 1:
                raise SinSesion('La clave corresponde a varias cuentas: entra con tu usuario personal')
            return cuentas[0] if cuentas else None
        return con.execute('SELECT * FROM usuarios WHERE usuario=? AND activo=1',
                           (usuario.strip().lower(),)).fetchone()

    def validar(self, token: str | None) -> Usuario:
        """La cuenta dueña del token; falla si no hay sesión, expiró o la cuenta se desactivó."""
        if not token:
            raise SinSesion('Inicia sesión para continuar')
        with self._candado:
            sesion = self._sesiones.get(token)
            if sesion is None:
                raise SinSesion('Sesión inválida; vuelve a iniciar sesión')
            usuario_id, vence = sesion
            if time.monotonic() >= vence:
                del self._sesiones[token]
                raise SinSesion('La sesión expiró; inicia sesión nuevamente')
        with self._con() as con:
            fila = con.execute('SELECT * FROM usuarios WHERE id=? AND activo=1', (usuario_id,)).fetchone()
        if fila is None or fila['rol'] not in ROLES:
            self.logout(token)
            raise SinSesion('Usuario desactivado')
        return _usuario_de(fila)

    def logout(self, token: str | None):
        with self._candado:
            self._sesiones.pop(token or '', None)
        return {'ok': True}

    def _cerrar_sesiones_de(self, usuario_id: int):
        with self._candado:
            self._sesiones = {t: s for t, s in self._sesiones.items() if s[0] != usuario_id}

    @staticmethod
    def exigir(usuario: Usuario, *roles: str):
        """Falla con AccesoDenegado si el rol de la cuenta no está en ``roles``."""
        if usuario.rol not in roles:
            raise AccesoDenegado('No tienes permiso para realizar esta operación')

    # --- Administración de cuentas -----------------------------------------------------------

    def usuarios(self):
        """Lista de cuentas, sin contraseñas ni tokens."""
        with self._con() as con:
            return [dict(f) for f in con.execute(
                'SELECT id,usuario,nombre,rol,doctor_id,paciente_id,activo FROM usuarios ORDER BY id')]

    @staticmethod
    def _datos_cuenta(usuario, nombre, rol, password, doctor_id=None, paciente_id=None,
                      exigir_contrasena=True):
        usuario = str(usuario or '').strip().lower()
        nombre = str(nombre or '').strip()
        rol = str(rol or '').strip()
        if not (3 <= len(usuario) <= 40) or not all(c.isalnum() or c in '._-' for c in usuario):
            raise ReglaNegocioError('Usuario: 3 a 40 caracteres, letras, números, puntos o guiones')
        if not 2 <= len(nombre) <= 100:
            raise ReglaNegocioError('Nombre: 2 a 100 caracteres')
        if rol not in ROLES:
            raise ReglaNegocioError('Rol no válido')
        if exigir_contrasena and not _contrasena_valida(password):
            raise ReglaNegocioError('La contraseña debe tener entre 8 y 128 caracteres')
        if rol == 'doctor' and not doctor_id:
            raise ReglaNegocioError('Selecciona el médico de esta cuenta')
        if rol == 'paciente' and paciente_id is None:
            raise ReglaNegocioError('Selecciona el paciente de esta cuenta')
        # Solo se guarda el vínculo que corresponde al rol.
        return (usuario, nombre, rol,
                doctor_id if rol == 'doctor' else None,
                paciente_id if rol == 'paciente' else None)

    def crear_usuario(self, usuario, nombre, rol, password, doctor_id=None, paciente_id=None):
        usuario, nombre, rol, doctor_id, paciente_id = self._datos_cuenta(
            usuario, nombre, rol, password, doctor_id, paciente_id)
        sal = secrets.token_bytes(16)
        try:
            with self._con() as con, con.transaccion():
                if rol == 'paciente' and con.execute('''SELECT 1 FROM usuarios
                        WHERE rol='paciente' AND paciente_id=? AND activo=1''', (paciente_id,)).fetchone():
                    raise ReglaNegocioError('Este paciente ya tiene una cuenta. Utiliza su clave de paciente')
                nuevo_id = con.insertar('''INSERT INTO usuarios(usuario,nombre,rol,salt,password_hash,
                                                                doctor_id,paciente_id)
                                           OUTPUT INSERTED.id VALUES (?,?,?,?,?,?,?)''',
                                        (usuario, nombre, rol, sal, _hash(password, sal), doctor_id, paciente_id))
        except basedatos.ErrorIntegridad as exc:
            raise ReglaNegocioError('Usuario repetido o médico/paciente inexistente') from exc
        return {'ok': True, 'id': nuevo_id}

    def actualizar_usuario(self, user_id, usuario, nombre, rol, password=None, doctor_id=None,
                           paciente_id=None):
        """Cambia los datos de la cuenta; la contraseña solo si se escribe una nueva."""
        user_id = _id_usuario(user_id)
        usuario, nombre, rol, doctor_id, paciente_id = self._datos_cuenta(
            usuario, nombre, rol, password, doctor_id, paciente_id, exigir_contrasena=False)
        if password not in (None, '') and not _contrasena_valida(password):
            raise ReglaNegocioError('La contraseña debe tener entre 8 y 128 caracteres')
        try:
            with self._con() as con, con.transaccion():
                anterior = con.execute('SELECT rol FROM usuarios WHERE id=?', (user_id,)).fetchone()
                if anterior is None:
                    raise ReglaNegocioError('Usuario no encontrado')
                if rol == 'paciente' and con.execute('''SELECT 1 FROM usuarios
                        WHERE rol='paciente' AND paciente_id=? AND activo=1 AND id<>?''',
                                                     (paciente_id, user_id)).fetchone():
                    raise ReglaNegocioError('Este paciente ya tiene otra cuenta asociada')
                if anterior['rol'] == 'administrador' and rol != 'administrador':
                    self._exigir_otro_administrador(con)
                con.execute('UPDATE usuarios SET usuario=?,nombre=?,rol=?,doctor_id=?,paciente_id=? WHERE id=?',
                            (usuario, nombre, rol, doctor_id, paciente_id, user_id))
                if password:
                    sal = secrets.token_bytes(16)
                    con.execute('UPDATE usuarios SET salt=?,password_hash=? WHERE id=?',
                                (sal, _hash(password, sal), user_id))
        except basedatos.ErrorIntegridad as exc:
            raise ReglaNegocioError('Usuario repetido o médico/paciente inexistente') from exc
        self._cerrar_sesiones_de(user_id)  # debe volver a entrar con sus datos nuevos
        return {'ok': True, 'id': user_id}

    def eliminar_usuario(self, user_id, solicitante_id=None):
        user_id = _id_usuario(user_id)
        if solicitante_id == user_id:
            raise ReglaNegocioError('No puedes eliminar tu propia cuenta')
        with self._con() as con, con.transaccion():
            fila = con.execute('SELECT rol FROM usuarios WHERE id=?', (user_id,)).fetchone()
            if fila is None:
                raise ReglaNegocioError('Usuario no encontrado')
            if fila['rol'] == 'administrador':
                self._exigir_otro_administrador(con)
            con.execute('DELETE FROM usuarios WHERE id=?', (user_id,))
        self._cerrar_sesiones_de(user_id)
        return {'ok': True, 'id': user_id}

    @staticmethod
    def _exigir_otro_administrador(con):
        activos = con.execute("SELECT COUNT(*) FROM usuarios WHERE rol='administrador' AND activo=1").fetchone()[0]
        if activos <= 1:
            raise ReglaNegocioError('Debe quedar al menos un administrador')


def _contrasena_valida(password) -> bool:
    return isinstance(password, str) and 8 <= len(password) <= 128


def _id_usuario(valor) -> int:
    try:
        return int(valor)
    except (ValueError, TypeError) as exc:
        raise ReglaNegocioError('ID de usuario inválido') from exc
