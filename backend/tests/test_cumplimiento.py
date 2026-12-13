"""Pruebas del cálculo de cumplimiento: casos CP-CALC-01 a CP-CALC-21 de ``docs/pruebas/casos.md``.

Las reglas están en ``docs/adr/0002-reglas-calculo.md``. Los nombres de estado se escriben aquí como texto
literal, a propósito, para que las pruebas no dependan de las constantes del servicio.
"""

import pytest

from app.services.cumplimiento import (
    calcular_cumplimiento,
    calcular_cumplimiento_organizacion,
)


def lista(c=0, p=0, nc=0, na=0, sin=0):
    """Arma la lista de valores de una norma: un elemento por ítem, ``None`` si no se respondió."""
    return ["C"] * c + ["P"] * p + ["NC"] * nc + ["NA"] * na + [None] * sin


# --- Fórmula y estados (CP-CALC-01 a CP-CALC-07) ---------------------------------------------------------


def test_cp_calc_01_sin_respuestas_es_cero_y_no_iniciado():
    r = calcular_cumplimiento(lista(sin=10))
    assert r.porcentaje == 0.0
    assert r.estado == "No iniciado"


def test_cp_calc_02_todo_conforme_es_100_y_conforme():
    r = calcular_cumplimiento(lista(c=10))
    assert r.porcentaje == 100.0
    assert r.estado == "Conforme"


def test_cp_calc_03_parcial_pesa_la_mitad_y_na_sale_del_denominador():
    r = calcular_cumplimiento(lista(c=5, p=2, nc=1, na=2))
    assert r.porcentaje == 75.0
    assert r.estado == "En progreso"
    assert (r.c, r.p, r.nc, r.na, r.sin_responder) == (5, 2, 1, 2, 0)


def test_cp_calc_04_cuarenta_por_ciento_ya_es_en_progreso():
    r = calcular_cumplimiento(lista(c=4, nc=6))
    assert r.porcentaje == 40.0
    assert r.estado == "En progreso"


def test_cp_calc_05_ochenta_por_ciento_ya_es_casi_conforme():
    r = calcular_cumplimiento(lista(c=8, nc=2))
    assert r.porcentaje == 80.0
    assert r.estado == "Casi conforme"


def test_cp_calc_06_todo_na_no_tiene_porcentaje_y_es_no_aplica():
    r = calcular_cumplimiento(lista(na=5))
    assert r.porcentaje is None
    assert r.estado == "No aplica"


def test_cp_calc_07_todo_nc_es_cero_y_en_inicio():
    r = calcular_cumplimiento(lista(nc=10))
    assert r.porcentaje == 0.0
    assert r.estado == "En inicio"


# --- Límites, truncado y exactitud (CP-CALC-08 a CP-CALC-12) ---------------------------------------------


def test_cp_calc_08_39_9_sigue_en_inicio():
    r = calcular_cumplimiento(lista(c=399, nc=601))
    assert r.porcentaje == 39.9
    assert r.estado == "En inicio"


def test_cp_calc_09_39_95_se_entrega_truncado_y_no_se_ve_como_40():
    r = calcular_cumplimiento(lista(c=399, p=1, nc=600))
    assert r.porcentaje == 39.9
    assert r.estado == "En inicio"


def test_cp_calc_10_79_95_se_entrega_truncado_y_sigue_en_progreso():
    r = calcular_cumplimiento(lista(c=799, p=1, nc=200))
    assert r.porcentaje == 79.9
    assert r.estado == "En progreso"


def test_cp_calc_11_99_95_es_casi_conforme_y_no_conforme():
    r = calcular_cumplimiento(lista(c=999, p=1))
    assert r.porcentaje == 99.9
    assert r.estado == "Casi conforme"


@pytest.mark.parametrize(
    "c, nc, esperado",
    [(29, 71, 29.0), (57, 43, 57.0)],
    ids=["29-de-100", "57-de-100"],
)
def test_cp_calc_12_sin_error_de_coma_flotante(c, nc, esperado):
    # Con float, 29/100*100 da 28.999999999999996 y 57/100*100 da 56.99999999999999: al truncar saldría un
    # decimal menos. El cálculo debe usar fracciones exactas (ADR 0002, sección 5).
    r = calcular_cumplimiento(lista(c=c, nc=nc))
    assert r.porcentaje == esperado


# --- Casos que la guía no define (CP-CALC-13 a CP-CALC-15) -----------------------------------------------


def test_cp_calc_13_los_items_sin_responder_equivalen_a_nc():
    r = calcular_cumplimiento(lista(c=5, sin=5))
    assert r.porcentaje == 50.0
    assert r.estado == "En progreso"
    assert r.sin_responder == 5


def test_cp_calc_14_solo_na_respondido_y_el_resto_pendiente_es_en_inicio():
    r = calcular_cumplimiento(lista(na=1, sin=9))
    assert r.porcentaje == 0.0
    assert r.estado == "En inicio"


def test_cp_calc_15_un_valor_invalido_lanza_error_de_validacion():
    with pytest.raises(ValueError):
        calcular_cumplimiento(lista(c=9) + ["X"])


# --- Agregación a nivel organización (CP-CALC-16 a CP-CALC-21) -------------------------------------------


def test_cp_calc_16_la_organizacion_es_el_promedio_simple_de_las_normas():
    # Norma A: 2 ítems al 100 %. Norma B: 100 ítems al 50 %. Promedio simple = 75 %.
    # Si se sumaran los ítems de ambas normas daría 50,9 %: justo lo que el ADR 0002 descarta.
    r = calcular_cumplimiento_organizacion([lista(c=2), lista(c=50, nc=50)])
    assert r.porcentaje == 75.0
    assert r.estado == "En progreso"
    assert (r.c, r.nc) == (52, 50)


def test_cp_calc_17_una_norma_no_aplica_se_excluye_del_promedio():
    r = calcular_cumplimiento_organizacion([lista(c=10), lista(na=5)])
    assert r.porcentaje == 100.0
    assert r.estado == "Conforme"


def test_cp_calc_18_si_todas_las_normas_son_no_aplica_la_organizacion_tambien():
    r = calcular_cumplimiento_organizacion([lista(na=5), lista(na=3)])
    assert r.porcentaje is None
    assert r.estado == "No aplica"


def test_cp_calc_19_organizacion_sin_normas_evaluadas_es_cero_y_no_iniciado():
    r = calcular_cumplimiento_organizacion([])
    assert r.porcentaje == 0.0
    assert r.estado == "No iniciado"


def test_cp_calc_20_una_norma_no_iniciada_cuenta_como_cero_en_el_promedio():
    r = calcular_cumplimiento_organizacion([lista(c=10), lista(sin=10)])
    assert r.porcentaje == 50.0
    assert r.estado == "En progreso"


def test_cp_calc_21_si_ninguna_norma_tiene_respuestas_es_no_iniciado():
    r = calcular_cumplimiento_organizacion([lista(sin=10), lista(sin=5)])
    assert r.porcentaje == 0.0
    assert r.estado == "No iniciado"
