"""Cálculo de horarios libres con programación funcional.

Este módulo es el ejemplo del paradigma funcional del proyecto:

- Los datos son inmutables (``@dataclass(frozen=True)``).
- Las funciones son puras: no leen la base de datos ni cambian nada fuera de ellas.
- El resultado se devuelve como ``Exito`` o ``Error`` en lugar de lanzar excepciones.
- El cálculo se arma encadenando funciones pequeñas con ``map``, ``filter`` y ``reduce``.

Las horas se manejan como minutos desde la medianoche: 480 = 08:00 y 840 = 14:00.

Ejemplo: con citas de 09:00 a 09:30 y de 10:00 a 11:00, y consultas de 30 minutos,
los pasos de ``buscar_disponibilidad`` son:

1. Citas -> intervalos ocupados:  [09:00-09:30, 10:00-11:00]
2. Ordenar y fusionar empalmes:   [09:00-09:30, 10:00-11:00]
3. Huecos dentro de la jornada:   [08:00-09:00, 09:30-10:00, 11:00-14:00]
4. Partir cada hueco en espacios: [08:00-08:30, 08:30-09:00, 09:30-10:00, 11:00-11:30, ...]
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import reduce
from itertools import chain
from typing import Callable, Sequence, Tuple, Union


@dataclass(frozen=True)
class Cita:
    """Una cita ya registrada: minuto de inicio y duración en minutos."""
    inicio: int
    duracion: int


@dataclass(frozen=True)
class Intervalo:
    """Un tramo de tiempo [inicio, fin) en minutos."""
    inicio: int
    fin: int


@dataclass(frozen=True)
class Exito:
    valor: object


@dataclass(frozen=True)
class Error:
    mensaje: str


Resultado = Union[Exito, Error]

# Jornada de consultas: de 08:00 a 14:00.
HORARIO_LABORAL = Intervalo(480, 840)


def formatear_hora(minutos: int) -> str:
    """540 -> '09:00'."""
    horas, resto = divmod(minutos, 60)
    return f'{horas:02d}:{resto:02d}'


def calcular_fin(cita: Cita) -> int:
    return cita.inicio + cita.duracion


def validar_cita(cita: Cita, horario: Intervalo) -> Resultado:
    if cita.duracion <= 0:
        return Error('Duracion invalida')
    if cita.inicio < horario.inicio or calcular_fin(cita) > horario.fin:
        return Error('Cita fuera del horario laboral')
    return Exito(cita)


def cita_a_intervalo(cita: Cita) -> Intervalo:
    return Intervalo(cita.inicio, calcular_fin(cita))


def ordenar_por_inicio(intervalos: Sequence[Intervalo]) -> Tuple[Intervalo, ...]:
    return tuple(sorted(intervalos, key=lambda intervalo: intervalo.inicio))


def fusionar(intervalos: Sequence[Intervalo]) -> Tuple[Intervalo, ...]:
    """Une los intervalos que se tocan o se empalman. Deben venir ordenados por inicio."""
    def agregar(acumulados: Tuple[Intervalo, ...], actual: Intervalo) -> Tuple[Intervalo, ...]:
        if not acumulados:
            return (actual,)
        ultimo = acumulados[-1]
        if actual.inicio <= ultimo.fin:
            unido = Intervalo(ultimo.inicio, max(ultimo.fin, actual.fin))
            return acumulados[:-1] + (unido,)
        return acumulados + (actual,)
    return reduce(agregar, intervalos, ())


def calcular_huecos(ocupados: Sequence[Intervalo], horario: Intervalo) -> Tuple[Intervalo, ...]:
    """Tramos libres de la jornada entre los intervalos ocupados (ya fusionados)."""
    # Se agregan dos marcas de duración cero: el inicio y el fin de la jornada.
    marcas = (Intervalo(horario.inicio, horario.inicio), *ocupados,
              Intervalo(horario.fin, horario.fin))
    entre_marcas = map(lambda par: Intervalo(par[0].fin, par[1].inicio), zip(marcas, marcas[1:]))
    return tuple(filter(lambda hueco: hueco.fin > hueco.inicio, entre_marcas))


def dividir_hueco(hueco: Intervalo, duracion: int) -> Tuple[Intervalo, ...]:
    """Parte un hueco en espacios consecutivos de ``duracion`` minutos."""
    cantidad = (hueco.fin - hueco.inicio) // duracion
    return tuple(map(lambda k: Intervalo(hueco.inicio + k * duracion,
                                         hueco.inicio + (k + 1) * duracion),
                     range(cantidad)))


def componer(*funciones: Callable) -> Callable:
    """componer(f, g, h)(x) == h(g(f(x))): aplica las funciones en orden."""
    return lambda valor: reduce(lambda actual, funcion: funcion(actual), funciones, valor)


def buscar_disponibilidad(citas: Sequence[Cita], horario: Intervalo, duracion: int) -> Resultado:
    """Espacios libres de ``duracion`` minutos dentro de ``horario``."""
    if duracion <= 0:
        return Error('Duracion invalida')
    if duracion > horario.fin - horario.inicio:
        return Error('La duracion excede el horario laboral')
    errores = tuple(filter(lambda r: isinstance(r, Error),
                           map(lambda cita: validar_cita(cita, horario), citas)))
    if errores:
        return errores[0]

    calcular = componer(
        lambda cs: tuple(map(cita_a_intervalo, cs)),          # 1. citas -> intervalos
        ordenar_por_inicio,                                     # 2. ordenar...
        fusionar,                                               #    ...y unir empalmes
        lambda ocupados: calcular_huecos(ocupados, horario),   # 3. huecos libres
        lambda huecos: tuple(chain.from_iterable(               # 4. espacios del tamaño pedido
            map(lambda hueco: dividir_hueco(hueco, duracion), huecos))),
    )
    return Exito(calcular(tuple(citas)))
