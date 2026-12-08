"""Consultas y comprobaciones que comparten varios servicios.

Todas reciben una conexión abierta (``con``) para poder usarse dentro de la
misma transacción que la operación que las llama.
"""
from __future__ import annotations

from ..errores import ReglaNegocioError
from ..horarios import Cita, formatear_hora

# Estados de una cita:
PROGRAMADA = 'programada'
CANCELADA = 'cancelada'
PENDIENTE_REAGENDAR = 'pendiente_reagendar'  # su médico fue dado de baja
VIGENTES = (PROGRAMADA, PENDIENTE_REAGENDAR)


# --- Médicos -------------------------------------------------------------------

def exigir_doctor_activo(con, doctor_id) -> None:
    doctor = con.execute('SELECT activo FROM doctores WHERE id=?', (doctor_id,)).fetchone()
    if doctor is None:
        raise ReglaNegocioError('Doctor no encontrado')
    if not doctor['activo']:
        raise ReglaNegocioError('El médico está dado de baja y no admite citas')


def especialidades_de(con, doctor_id) -> list[str]:
    return [fila['especialidad'] for fila in con.execute(
        'SELECT especialidad FROM doctor_especialidades WHERE doctor_id=? ORDER BY especialidad',
        (doctor_id,))]


def nombre_doctor(con, doctor_id) -> str:
    return con.execute('SELECT nombre FROM doctores WHERE id=?', (doctor_id,)).fetchone()['nombre']


def exigir_medico_presente(con, doctor_id, fecha) -> None:
    """Falla si el médico registró una ausencia ese día."""
    if con.execute('SELECT 1 FROM ausencias WHERE doctor_id=? AND fecha=?',
                   (doctor_id, fecha)).fetchone():
        raise ReglaNegocioError('El médico no estará disponible en esa fecha')


# --- Empalmes de horario -----------------------------------------------------------

def citas_del_doctor(con, doctor_id, fecha, excluir_id=None) -> tuple[Cita, ...]:
    """Citas programadas del médico ese día, ordenadas por hora."""
    sql = "SELECT inicio,duracion FROM citas WHERE doctor_id=? AND fecha=? AND estado='programada'"
    argumentos = [doctor_id, fecha]
    if excluir_id is not None:  # al reprogramar, la propia cita no cuenta como ocupada
        sql += ' AND id<>?'
        argumentos.append(excluir_id)
    sql += ' ORDER BY inicio'
    return tuple(Cita(f['inicio'], f['duracion']) for f in con.execute(sql, argumentos))


def citas_del_paciente(con, paciente_id, fecha, excluir_id=None) -> tuple[Cita, ...]:
    """Citas programadas del paciente ese día, con cualquier médico."""
    sql = "SELECT inicio,duracion FROM citas WHERE paciente_id=? AND fecha=? AND estado='programada'"
    argumentos = [paciente_id, fecha]
    if excluir_id is not None:
        sql += ' AND id<>?'
        argumentos.append(excluir_id)
    return tuple(Cita(f['inicio'], f['duracion']) for f in con.execute(sql, argumentos))


def se_empalma(citas, inicio: int, duracion: int) -> bool:
    """True si [inicio, inicio+duracion) se cruza con alguna cita (tocarse no cuenta)."""
    return any(inicio < c.inicio + c.duracion and c.inicio < inicio + duracion for c in citas)


def exigir_paciente_libre(con, paciente_id, fecha, inicio, duracion, excluir_id=None) -> None:
    if se_empalma(citas_del_paciente(con, paciente_id, fecha, excluir_id), inicio, duracion):
        raise ReglaNegocioError('El paciente ya tiene otra cita durante ese horario')


# --- Citas y avisos ------------------------------------------------------------------

def cita_vigente(con, cita_id):
    """La cita completa, si existe y no está cancelada."""
    cita = con.execute('SELECT * FROM citas WHERE id=?', (cita_id,)).fetchone()
    if cita is None:
        raise ReglaNegocioError('Cita no encontrada')
    if cita['estado'] not in VIGENTES:
        raise ReglaNegocioError('La cita ya está cancelada')
    return cita


def avisar(con, paciente_id, cita_id, tipo, mensaje) -> None:
    """Guarda un aviso para el paciente (confirmación, cancelación, baja del médico...)."""
    con.execute('INSERT INTO notificaciones(paciente_id,cita_id,tipo,mensaje) VALUES (?,?,?,?)',
                (paciente_id, cita_id, tipo, mensaje))


def texto_confirmacion(cita_id, paciente, medico, fecha, inicio, duracion, accion='registrada') -> str:
    return (f'Cita #{cita_id} {accion}. Paciente: {paciente}. Médico: {medico}. '
            f'Fecha: {fecha}. Horario: {formatear_hora(inicio)}–{formatear_hora(inicio + duracion)}.')
