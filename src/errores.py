"""Errores que el sistema muestra a quien lo usa.

El servidor convierte cada uno en una respuesta HTTP:

- ReglaNegocioError -> 400: los datos no cumplen una regla (horario ocupado, fecha inválida...).
- SinSesion         -> 401: falta iniciar sesión o la sesión expiró.
- AccesoDenegado    -> 403: la cuenta no tiene permiso para esa operación.
"""


class ReglaNegocioError(ValueError):
    """Los datos recibidos no cumplen una regla del hospital."""


class AccesoDenegado(PermissionError):
    """La cuenta no tiene permiso para realizar la operación."""


class SinSesion(AccesoDenegado):
    """No hay una sesión válida: falta iniciar sesión, expiró o la cuenta está desactivada."""
