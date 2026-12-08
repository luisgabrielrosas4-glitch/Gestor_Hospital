"""Citas: horarios libres, agendar, cancelar, reprogramar y consultar."""
from __future__ import annotations

from datetime import date

from .. import correo
from .. import validaciones as validar
from ..errores import ReglaNegocioError
from ..especialidades import normalizar
from ..horarios import HORARIO_LABORAL, Error, buscar_disponibilidad, formatear_hora
from . import consultas as q


class Citas:
    # --- Horarios libres ---------------------------------------------------------------------

    def disponibilidad(self, doctor_id, fecha, duracion):
        """Espacios libres del médico ese día, con la duración pedida."""
        fecha = validar.fecha(fecha)
        with self._conexion() as con:
            q.exigir_doctor_activo(con, doctor_id)
            ausencia = con.execute('SELECT motivo FROM ausencias WHERE doctor_id=? AND fecha=?',
                                   (doctor_id, fecha)).fetchone()
            duracion = validar.entero(duracion, 'Duración')
            validar.horario(HORARIO_LABORAL.inicio, duracion)
            ocupadas = () if ausencia else q.citas_del_doctor(con, doctor_id, fecha)

        if ausencia:  # el médico avisó que no vendrá: ningún espacio libre
            return {'ok': True, 'doctor_id': doctor_id, 'fecha': fecha, 'duracion': duracion,
                    'intervalos': [], 'citas_ocupadas': [], 'ausencia': True,
                    'motivo': ausencia['motivo']}

        resultado = buscar_disponibilidad(ocupadas, HORARIO_LABORAL, duracion)  # cálculo funcional
        if isinstance(resultado, Error):
            raise ReglaNegocioError(resultado.mensaje)
        libres = resultado.valor
        if date.fromisoformat(fecha) == self.hoy():  # hoy solo se ofrecen horas que no han pasado
            ahora = self.ahora()
            minuto_actual = ahora.hour * 60 + ahora.minute
            libres = [i for i in libres if i.inicio > minuto_actual]
        return {
            'ok': True, 'doctor_id': doctor_id, 'fecha': fecha, 'duracion': duracion,
            'intervalos': [{'inicio': i.inicio, 'fin': i.fin,
                            'texto': f'{formatear_hora(i.inicio)} - {formatear_hora(i.fin)}'}
                           for i in libres],
            'citas_ocupadas': [{'inicio': c.inicio, 'fin': c.inicio + c.duracion} for c in ocupadas],
            'ausencia': False,
        }

    # --- Agendar --------------------------------------------------------------------------------

    def agendar(self, doctor_id, fecha, inicio, duracion, paciente_nombre='', paciente_telefono='',
                paciente_id=None, paciente_correo='', especialidad=None):
        """Registra una cita. Si no se da ``paciente_id``, se registra un paciente nuevo.

        Se rechaza si: la fecha u hora ya pasaron, no cabe en la jornada, el médico está
        de baja, ausente o no atiende la especialidad, el médico ya tiene una cita a esa hora,
        o el paciente ya tiene otra cita a esa hora con cualquier médico.
        """
        fecha = validar.fecha(fecha)
        inicio = validar.entero(inicio, 'Inicio')
        self._exigir_no_pasado(fecha, inicio)
        duracion = validar.entero(duracion, 'Duración')
        validar.horario(inicio, duracion)
        if paciente_id is None:
            nombre, telefono, email = validar.datos_paciente(paciente_nombre, paciente_telefono,
                                                             paciente_correo)
        else:
            paciente_id = validar.entero(paciente_id, 'Paciente')

        with self._conexion() as con, con.transaccion():
            q.exigir_doctor_activo(con, doctor_id)
            especialidad = self._especialidad_de_la_cita(con, doctor_id, especialidad)
            q.exigir_medico_presente(con, doctor_id, fecha)
            if q.se_empalma(q.citas_del_doctor(con, doctor_id, fecha), inicio, duracion):
                raise ReglaNegocioError('Ese horario ya está ocupado')

            if paciente_id is None:
                paciente_id = con.insertar('INSERT INTO pacientes(nombre,telefono,correo) '
                                           'OUTPUT INSERTED.id VALUES (?,?,?)', (nombre, telefono, email))
            else:
                paciente = con.execute('SELECT nombre,correo FROM pacientes WHERE id=?',
                                       (paciente_id,)).fetchone()
                if paciente is None:
                    raise ReglaNegocioError('Paciente no encontrado')
                nombre, email = paciente['nombre'], paciente['correo']
            q.exigir_paciente_libre(con, paciente_id, fecha, inicio, duracion)

            cita_id = con.insertar('''INSERT INTO citas(doctor_id,paciente_id,fecha,inicio,duracion,especialidad)
                                      OUTPUT INSERTED.id VALUES (?,?,?,?,?,?)''',
                                   (doctor_id, paciente_id, fecha, inicio, duracion, especialidad))
            mensaje = q.texto_confirmacion(cita_id, nombre, q.nombre_doctor(con, doctor_id),
                                           fecha, inicio, duracion)
            q.avisar(con, paciente_id, cita_id, 'confirmacion', mensaje)

        envio = correo.enviar(email, 'Confirmación de cita', mensaje)
        return {'ok': True, 'id': cita_id, 'paciente_id': paciente_id,
                'clave_paciente': validar.clave_paciente(paciente_id), 'estado': 'programada',
                'confirmacion': mensaje, 'correo': envio}

    @staticmethod
    def _especialidad_de_la_cita(con, doctor_id, pedida) -> str:
        """La especialidad pedida (o la principal del médico) si el médico la atiende."""
        if pedida:
            especialidad = normalizar(pedida) or str(pedida).strip()
        else:  # clientes que no envían especialidad: se usa la principal del médico
            principal = con.execute('SELECT especialidad FROM doctores WHERE id=?',
                                    (doctor_id,)).fetchone()['especialidad']
            especialidad = normalizar(principal) or principal
        if especialidad not in q.especialidades_de(con, doctor_id):
            raise ReglaNegocioError('El médico no atiende esa especialidad')
        return especialidad

    # --- Cancelar y reprogramar ---------------------------------------------------------------

    def cancelar(self, cita_id, motivo='Cancelada por recepción'):
        cita_id = validar.entero(cita_id, 'ID de cita')
        motivo = str(motivo or '').strip()[:250]
        with self._conexion() as con, con.transaccion():
            cita = q.cita_vigente(con, cita_id)
            con.execute("UPDATE citas SET estado='cancelada',cancelacion_motivo=? WHERE id=?",
                        (motivo, cita_id))
            mensaje = f'Cita #{cita_id} cancelada. {motivo}'
            q.avisar(con, cita['paciente_id'], cita_id, 'cancelacion', mensaje)
            email = con.execute('SELECT correo FROM pacientes WHERE id=?',
                                (cita['paciente_id'],)).fetchone()['correo']
        correo.enviar(email, 'Cita cancelada', mensaje)
        return {'ok': True, 'id': cita_id, 'estado': 'cancelada', 'confirmacion': mensaje}

    def medicos_para_reagendar(self, cita_id):
        """Médicos activos que atienden la especialidad de la cita."""
        cita_id = validar.entero(cita_id, 'ID de cita')
        with self._conexion() as con:
            cita = con.execute('SELECT especialidad FROM citas WHERE id=?', (cita_id,)).fetchone()
            if cita is None:
                raise ReglaNegocioError('Cita no encontrada')
            especialidad = normalizar(cita['especialidad']) or cita['especialidad']
            medicos = []
            for m in con.execute('SELECT id,nombre,especialidad FROM doctores '
                                 'WHERE activo=1 ORDER BY nombre').fetchall():
                especialidades = q.especialidades_de(con, m['id'])
                if especialidad in especialidades:
                    medicos.append(dict(m, especialidades=especialidades))
        return {'ok': True, 'especialidad': especialidad, 'doctores': medicos}

    def reprogramar(self, cita_id, doctor_id, fecha, inicio, duracion):
        """Cambia médico, fecha u hora de la cita conservando su folio y su paciente.

        También sirve para reagendar citas 'pendiente_reagendar' con otro médico, que
        debe atender la misma especialidad.
        """
        cita_id = validar.entero(cita_id, 'ID de cita')
        fecha = validar.fecha(fecha)
        inicio = validar.entero(inicio, 'Inicio')
        self._exigir_no_pasado(fecha, inicio)
        duracion = validar.entero(duracion, 'Duración')
        validar.horario(inicio, duracion)
        with self._conexion() as con, con.transaccion():
            cita = q.cita_vigente(con, cita_id)
            q.exigir_doctor_activo(con, doctor_id)
            especialidad = normalizar(cita['especialidad']) or cita['especialidad']
            if especialidad not in q.especialidades_de(con, doctor_id):
                raise ReglaNegocioError('El médico destino no atiende la especialidad de esta cita')
            q.exigir_medico_presente(con, doctor_id, fecha)
            if q.se_empalma(q.citas_del_doctor(con, doctor_id, fecha, excluir_id=cita_id), inicio, duracion):
                raise ReglaNegocioError('El nuevo horario ya está ocupado')
            q.exigir_paciente_libre(con, cita['paciente_id'], fecha, inicio, duracion, excluir_id=cita_id)

            con.execute("""UPDATE citas SET doctor_id=?,fecha=?,inicio=?,duracion=?,
                                            estado='programada',cancelacion_motivo='' WHERE id=?""",
                        (doctor_id, fecha, inicio, duracion, cita_id))
            paciente = con.execute('SELECT nombre,correo FROM pacientes WHERE id=?',
                                   (cita['paciente_id'],)).fetchone()
            mensaje = q.texto_confirmacion(cita_id, paciente['nombre'], q.nombre_doctor(con, doctor_id),
                                           fecha, inicio, duracion, 'reprogramada')
            q.avisar(con, cita['paciente_id'], cita_id, 'reprogramacion', mensaje)
        envio = correo.enviar(paciente['correo'], 'Cita reprogramada', mensaje)
        return {'ok': True, 'id': cita_id, 'estado': 'programada', 'confirmacion': mensaje, 'correo': envio}

    # --- Consultas --------------------------------------------------------------------------------

    def listar_citas(self, fecha=None, doctor_id=None):
        """Agenda con nombres de médico y paciente; opcionalmente de un día o de un médico."""
        sql = '''SELECT c.id,c.fecha,c.inicio,c.duracion,c.estado,c.especialidad,c.doctor_id,
                        d.nombre AS doctor_nombre, p.id AS paciente_id,
                        p.nombre AS paciente_nombre, p.telefono AS paciente_telefono
                 FROM citas c JOIN doctores d ON d.id=c.doctor_id
                              JOIN pacientes p ON p.id=c.paciente_id WHERE 1=1'''
        argumentos = []
        if fecha is not None:
            sql += ' AND c.fecha=?'
            argumentos.append(validar.fecha(fecha))
        if doctor_id:
            sql += ' AND c.doctor_id=?'
            argumentos.append(doctor_id)
        sql += ' ORDER BY c.fecha,c.inicio,c.id'
        with self._conexion() as con:
            return [dict(f) for f in con.execute(sql, argumentos)]

    def proximas_citas(self, paciente_id):
        """Citas vigentes del paciente de hoy en adelante."""
        if paciente_id is None:
            return []
        hoy = self.hoy().isoformat()
        return [c for c in self.listar_citas()
                if c['paciente_id'] == paciente_id and c['estado'] in q.VIGENTES and c['fecha'] >= hoy]

    def confirmacion(self, cita_id):
        """Comprobante de una cita."""
        cita_id = validar.entero(cita_id, 'ID de cita')
        with self._conexion() as con:
            fila = con.execute('''SELECT c.id,c.fecha,c.inicio,c.duracion,c.estado,c.doctor_id,c.paciente_id,
                                         d.nombre medico, p.nombre paciente
                                  FROM citas c JOIN doctores d ON d.id=c.doctor_id
                                               JOIN pacientes p ON p.id=c.paciente_id
                                  WHERE c.id=?''', (cita_id,)).fetchone()
        if fila is None:
            raise ReglaNegocioError('Cita no encontrada')
        cita = dict(fila)
        cita['texto'] = q.texto_confirmacion(cita_id, cita['paciente'], cita['medico'], cita['fecha'],
                                             cita['inicio'], cita['duracion'], cita['estado'])
        return cita

    def resumen(self):
        """Totales para el panel de administración."""
        with self._conexion() as con:
            def contar(sql):
                return con.execute(sql).fetchone()[0]
            return {
                'doctores': contar('SELECT COUNT(*) FROM doctores'),
                'pacientes': contar('SELECT COUNT(*) FROM pacientes'),
                'citas_programadas': contar("SELECT COUNT(*) FROM citas WHERE estado='programada'"),
                'citas_canceladas': contar("SELECT COUNT(*) FROM citas WHERE estado='cancelada'"),
                'citas_pendientes_reagendar': contar(
                    "SELECT COUNT(*) FROM citas WHERE estado='pendiente_reagendar'"),
            }
