"""Pacientes y sus avisos (notificaciones)."""
from __future__ import annotations

from .. import validaciones as validar
from ..errores import ReglaNegocioError


class Pacientes:
    clave_paciente = staticmethod(validar.clave_paciente)

    def registrar_paciente(self, nombre, telefono='', correo=''):
        nombre, telefono, correo = validar.datos_paciente(nombre, telefono, correo)
        with self._conexion() as con:
            paciente_id = con.insertar('INSERT INTO pacientes(nombre,telefono,correo) '
                                       'OUTPUT INSERTED.id VALUES (?,?,?)', (nombre, telefono, correo))
        return {'ok': True, 'paciente': {'id': paciente_id, 'clave': validar.clave_paciente(paciente_id),
                                         'nombre': nombre, 'telefono': telefono, 'correo': correo}}

    def listar_pacientes(self):
        with self._conexion() as con:
            return [dict(f, clave=validar.clave_paciente(f['id'])) for f in
                    con.execute('SELECT id,nombre,telefono,correo FROM pacientes ORDER BY id')]

    def notificaciones(self, paciente_id):
        if paciente_id is None:
            return []
        with self._conexion() as con:
            return [dict(f) for f in con.execute(
                'SELECT id,cita_id,tipo,mensaje,creado_en,leida FROM notificaciones '
                'WHERE paciente_id=? ORDER BY id DESC', (paciente_id,))]

    def marcar_leida(self, paciente_id, id_notificacion):
        id_notificacion = validar.entero(id_notificacion, 'ID de notificación')
        with self._conexion() as con:
            resultado = con.execute('UPDATE notificaciones SET leida=1 WHERE id=? AND paciente_id=?',
                                    (id_notificacion, paciente_id))
            if resultado.rowcount != 1:  # no existe o es de otro paciente
                raise ReglaNegocioError('Notificación no encontrada')
        return {'ok': True}
