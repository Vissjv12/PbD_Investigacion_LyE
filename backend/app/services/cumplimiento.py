"""Cálculo del porcentaje de cumplimiento y del estado de aplicación (RF-09, RF-10).

Las reglas están en ``docs/adr/0002-reglas-calculo.md`` y los casos de prueba en ``docs/pruebas/casos.md``
(CP-CALC-01 a CP-CALC-21). Este módulo no conoce la base de datos ni FastAPI: recibe los valores de los ítems
y devuelve el resultado, para poder probarlo con Pytest sin levantar nada.

Dos decisiones del ADR 0002 explican la forma del código:

* El cálculo usa ``Fraction`` y no ``float``. Con ``float``, ``29 / 100 * 100`` da ``28.999999999999996`` y al
  truncar saldría un decimal menos. Con fracciones exactas, los límites 40, 80 y 100 no se mueven.
* El estado se calcula con el valor exacto y solo después el porcentaje se trunca a un decimal para entregarlo.
  Así nunca aparece «En inicio» junto a «40,0 %».
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import NamedTuple, Optional, Sequence

# Estados de aplicación (Tabla 4 de la guía y ADR 0002, sección 2).
NO_INICIADO = "No iniciado"
EN_INICIO = "En inicio"
EN_PROGRESO = "En progreso"
CASI_CONFORME = "Casi conforme"
CONFORME = "Conforme"
NO_APLICA = "No aplica"

# Valores que puede tener un ítem respondido. ``None`` significa «sin responder».
VALORES_VALIDOS = ("C", "P", "NC", "NA")

# Límites inferiores de cada estado, en porcentaje exacto (intervalos semiabiertos del ADR 0002, sección 2).
_LIMITE_EN_PROGRESO = Fraction(40)
_LIMITE_CASI_CONFORME = Fraction(80)
_LIMITE_CONFORME = Fraction(100)


@dataclass(frozen=True)
class ResultadoCumplimiento:
    """Resultado del cálculo para una lista de ítems o para una organización.

    ``porcentaje`` ya viene truncado a un decimal (ADR 0002, sección 5) y es ``None`` cuando el estado es
    «No aplica» (sección 6). Quien lo muestre no debe recalcularlo ni volver a redondearlo.
    """

    porcentaje: Optional[float]
    estado: str
    c: int = 0
    p: int = 0
    nc: int = 0
    na: int = 0
    sin_responder: int = 0


class _Evaluacion(NamedTuple):
    """Resultado interno de una lista de ítems, con el porcentaje todavía exacto."""

    conteos: tuple[int, int, int, int, int]  # C, P, NC, NA, sin responder
    exacto: Optional[Fraction]  # None si todos los ítems son NA
    hay_respuestas: bool


def _evaluar(valores: Sequence[Optional[str]]) -> _Evaluacion:
    """Cuenta los valores y calcula el porcentaje exacto: (C + 0,5·P) / (T − NA) × 100."""
    conteo = {"C": 0, "P": 0, "NC": 0, "NA": 0}
    sin_responder = 0
    for valor in valores:
        if valor is None:
            sin_responder += 1
        elif valor in conteo:
            conteo[valor] += 1
        else:
            raise ValueError(
                f"Valor de ítem no válido: {valor!r}. Debe ser uno de {VALORES_VALIDOS} o None (sin responder)."
            )

    total = len(valores)
    hay_respuestas = sin_responder < total
    denominador = total - conteo["NA"]
    if not hay_respuestas:
        # Sin ninguna respuesta el avance es 0 (ADR 0002, sección 2, orden 1). Se deja el 0 exacto para que,
        # a nivel organización, una norma «No iniciado» cuente como 0 en el promedio.
        exacto: Optional[Fraction] = Fraction(0)
    elif denominador == 0:
        exacto = None  # Todos los ítems son NA: no hay porcentaje.
    else:
        exacto = (conteo["C"] + Fraction(conteo["P"], 2)) / denominador * 100

    conteos = (conteo["C"], conteo["P"], conteo["NC"], conteo["NA"], sin_responder)
    return _Evaluacion(conteos, exacto, hay_respuestas)


def _clasificar(exacto: Fraction) -> str:
    """Estado según el porcentaje exacto, con intervalos semiabiertos (ADR 0002, sección 2)."""
    if exacto >= _LIMITE_CONFORME:
        return CONFORME
    if exacto >= _LIMITE_CASI_CONFORME:
        return CASI_CONFORME
    if exacto >= _LIMITE_EN_PROGRESO:
        return EN_PROGRESO
    return EN_INICIO


def _truncar(exacto: Fraction) -> float:
    """Trunca (no redondea) a un decimal: 39,96 pasa a 39,9 (ADR 0002, sección 5)."""
    return math.floor(exacto * 10) / 10


def _resultado(
    exacto: Optional[Fraction],
    hay_respuestas: bool,
    conteos: tuple[int, int, int, int, int],
) -> ResultadoCumplimiento:
    """Aplica en orden las condiciones del ADR 0002, sección 2, y arma el resultado."""
    if not hay_respuestas:
        return ResultadoCumplimiento(0.0, NO_INICIADO, *conteos)
    if exacto is None:
        return ResultadoCumplimiento(None, NO_APLICA, *conteos)
    return ResultadoCumplimiento(_truncar(exacto), _clasificar(exacto), *conteos)


def calcular_cumplimiento(valores: Sequence[Optional[str]]) -> ResultadoCumplimiento:
    """Calcula el cumplimiento de una lista de ítems (una norma o un apartado).

    ``valores`` trae un elemento por ítem: ``"C"``, ``"P"``, ``"NC"``, ``"NA"`` o ``None`` si no se respondió.
    Su longitud es T. Lanza ``ValueError`` si algún valor es distinto de los anteriores.
    """
    evaluacion = _evaluar(valores)
    return _resultado(evaluacion.exacto, evaluacion.hay_respuestas, evaluacion.conteos)


def calcular_cumplimiento_organizacion(
    listas_por_norma: Sequence[Sequence[Optional[str]]],
) -> ResultadoCumplimiento:
    """Calcula el cumplimiento de una organización a partir de sus normas evaluadas.

    Recibe una lista de valores por cada norma evaluada. Promedia los porcentajes exactos de las normas
    (ADR 0002, sección 4): una norma «No aplica» se excluye y una «No iniciado» cuenta como 0. Los conteos
    del resultado suman los de todas las normas, también las excluidas del promedio.
    """
    evaluaciones = [_evaluar(valores) for valores in listas_por_norma]
    conteos = tuple(sum(e.conteos[i] for e in evaluaciones) for i in range(5))

    if not evaluaciones:
        return _resultado(Fraction(0), False, conteos)

    promediadas = [e for e in evaluaciones if e.exacto is not None]
    if not promediadas:
        return _resultado(None, True, conteos)

    promedio = sum(e.exacto for e in promediadas) / len(promediadas)
    hay_respuestas = any(e.hay_respuestas for e in promediadas)
    return _resultado(promedio, hay_respuestas, conteos)
