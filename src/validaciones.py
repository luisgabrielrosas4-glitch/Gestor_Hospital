"""Revisión de los datos que llegan desde el navegador.

Cada función recibe un valor, lo limpia y lo devuelve listo para usar, o lanza
ReglaNegocioError con un mensaje que se muestra tal cual en la pantalla.
"""
from __future__ import annotations

from datetime import date, datetime

from .errores import ReglaNegocioError
from .horarios import HORARIO_LABORAL


def fecha(valor) -> str:
    """Acepta solo fechas reales con formato AAAA-MM-DD ('2026-02-30' no pasa)."""
    if not isinstance(valor, str):
        raise ReglaNegocioError('La fecha debe tener formato AAAA-MM-DD')
    try:
        convertida = date.fromisoformat(valor)
    except ValueError as exc:
        raise ReglaNegocioError('Fecha inválida; utiliza AAAA-MM-DD') from exc
    if convertida.isoformat() != valor:  # por ejemplo '2026-11-9' en lugar de '2026-11-09'
        raise ReglaNegocioError('La fecha debe tener formato AAAA-MM-DD')
    return valor


def entero(valor, nombre: str) -> int:
    """Convierte 30 o '30' en 30. Rechaza True, '30.5', 'abc' y similares."""
    mensaje = f'{nombre} debe ser un número entero'
    if isinstance(valor, bool):
        raise ReglaNegocioError(mensaje)
    try:
        numero = int(valor)
    except (ValueError, TypeError) as exc:
        raise ReglaNegocioError(mensaje) from exc
    if str(valor).strip() != str(numero):
        raise ReglaNegocioError(mensaje)
    return numero


def horario(inicio: int, duracion: int) -> None:
    """La cita debe caber completa dentro de la jornada (08:00 a 14:00)."""
    if duracion <= 0 or duracion > HORARIO_LABORAL.fin - HORARIO_LABORAL.inicio:
        raise ReglaNegocioError('Duración fuera del horario laboral')
    if inicio < HORARIO_LABORAL.inicio or inicio + duracion > HORARIO_LABORAL.fin:
        raise ReglaNegocioError('La cita debe estar entre 08:00 y 14:00')


def no_es_pasado(fecha_cita: str, inicio: int | None, ahora: datetime) -> None:
    """Rechaza días anteriores a hoy y, si la cita es hoy, horas que ya pasaron."""
    elegida = date.fromisoformat(fecha_cita)
    if elegida < ahora.date():
        raise ReglaNegocioError('No se pueden agendar citas para fechas anteriores a hoy')
    if elegida == ahora.date() and inicio is not None:
        minuto_actual = ahora.hour * 60 + ahora.minute
        if inicio <= minuto_actual:
            raise ReglaNegocioError('No se pueden agendar citas en horarios que ya pasaron')


def datos_paciente(nombre, telefono='', correo='') -> tuple[str, str, str]:
    nombre = str(nombre or '').strip()
    telefono = str(telefono or '').strip()
    correo = str(correo or '').strip().lower()
    if not 2 <= len(nombre) <= 120:
        raise ReglaNegocioError('Nombre del paciente: 2 a 120 caracteres')
    if len(telefono) > 30:
        raise ReglaNegocioError('El teléfono no puede superar 30 caracteres')
    if correo and not _correo_valido(correo):
        raise ReglaNegocioError('Correo electrónico inválido')
    return nombre, telefono, correo


def _correo_valido(correo: str) -> bool:
    return (len(correo) <= 254 and '@' in correo and ' ' not in correo
            and not correo.startswith('@') and not correo.endswith('@'))


def clave_paciente(paciente_id: int) -> str:
    """Clave visible del paciente: 7 -> 'PAC-000007'. Sirve para identificarlo, no es contraseña."""
    return f'PAC-{int(paciente_id):06d}'
