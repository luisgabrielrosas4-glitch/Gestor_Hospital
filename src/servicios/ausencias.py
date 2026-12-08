"""Ausencias: días en que un médico avisa que no atenderá."""
from __future__ import annotations

from .. import basedatos
from .. import validaciones as validar
from ..errores import ReglaNegocioError
from . import consultas as q


class Ausencias:
    def notificar_ausencia(self, doctor_id, fecha, motivo):
        """Registra la ausencia y cancela las citas programadas de ese día, avisando a cada paciente."""
        fecha = validar.fecha(fecha)
        self._exigir_no_pasado(fecha)
        motivo = str(motivo or '').strip()
        if not 5 <= len(motivo) <= 250:
            raise ReglaNegocioError('Escribe el motivo de ausencia (5 a 250 caracteres)')
        with self._conexion() as con, con.transaccion():
            q.exigir_doctor_activo(con, doctor_id)
            try:
                con.execute('INSERT INTO ausencias(doctor_id,fecha,motivo) VALUES (?,?,?)',
                            (doctor_id, fecha, motivo))
            except basedatos.ErrorIntegridad as exc:
                raise ReglaNegocioError('La ausencia de ese día ya está registrada') from exc
            afectadas = con.execute('''SELECT id,paciente_id FROM citas
                WHERE doctor_id=? AND fecha=? AND estado='programada' ''', (doctor_id, fecha)).fetchall()
            con.execute("""UPDATE citas SET estado='cancelada',cancelacion_motivo=N'Ausencia del médico'
                WHERE doctor_id=? AND fecha=? AND estado='programada'""", (doctor_id, fecha))
            for cita in afectadas:
                q.avisar(con, cita['paciente_id'], cita['id'], 'ausencia',
                         f'Cita #{cita["id"]} cancelada porque el médico no estará disponible el {fecha}.')
        return {'ok': True, 'doctor_id': doctor_id, 'fecha': fecha,
                'canceladas': [c['id'] for c in afectadas]}

    def listar_ausencias(self, doctor_id=None):
        sql = '''SELECT a.id,a.doctor_id,d.nombre AS doctor_nombre,a.fecha,a.motivo,a.creado_en
                 FROM ausencias a JOIN doctores d ON d.id=a.doctor_id'''
        argumentos = []
        if doctor_id:
            sql += ' WHERE a.doctor_id=?'
            argumentos.append(doctor_id)
        sql += ' ORDER BY a.fecha DESC,a.id DESC'
        with self._conexion() as con:
            return [dict(f) for f in con.execute(sql, argumentos)]

    def levantar_ausencia(self, ausencia_id):
        """Borra la ausencia. Las citas que se cancelaron por ella siguen canceladas."""
        ausencia_id = validar.entero(ausencia_id, 'ID de ausencia')
        with self._conexion() as con, con.transaccion():
            ausencia = con.execute('SELECT doctor_id,fecha FROM ausencias WHERE id=?',
                                   (ausencia_id,)).fetchone()
            if ausencia is None:
                raise ReglaNegocioError('Ausencia no encontrada')
            q.exigir_doctor_activo(con, ausencia['doctor_id'])
            con.execute('DELETE FROM ausencias WHERE id=?', (ausencia_id,))
        return {'ok': True, 'doctor_id': ausencia['doctor_id'], 'fecha': ausencia['fecha'],
                'mensaje': 'Médico disponible de nuevo; las citas canceladas no se restauraron'}
